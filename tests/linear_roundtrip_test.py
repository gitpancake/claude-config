import contextlib
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

bridge = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/linear-brief.py"))
api = bridge["main"].__globals__


class RoundTrip(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.project = root / "tickets" / "Sample Project"
        self.path = self.project / "workflow" / "sample.md"
        self.path.parent.mkdir(parents=True)
        self.repo = root / "sample"
        subprocess.run(["git", "init", "-q", "-b", "topic", self.repo], check=True)
        self.calls = []
        self.issue = dict(identifier="T-1", title="Sample", description="**Repository** sample · pilot",
                          labels={"nodes": [{"name": "workflow"}]}, state={"name": "Todo"},
                          project={"name": self.project.name}, url="https://example.invalid")
        for mock in (patch.dict(os.environ, TICKETS_DIR=str(self.project), LINEAR_TEAM_KEY="T"),
                     patch.dict(api, TICKETS_ROOT=self.project.parent, graphql=self.graphql),
                     contextlib.chdir(self.repo), contextlib.redirect_stdout(io.StringIO())):
            mock.__enter__()
            self.addCleanup(mock.__exit__, None, None, None)

    def graphql(self, query, variables=None):
        responses = {
            "teams": {"nodes": [{"id": "t", "states": {"nodes": [{"id": "s", "name": "Todo"}]}}]},
            "projects": {"nodes": [{"id": "p", "name": self.project.name}]},
            "issueLabels": {"nodes": [{"id": "l", "name": "workflow"}]},
            "issueCreate": {"issue": self.issue},
            "issue": self.issue,
        }
        for key, value in responses.items():
            if " " + key + "(" in query:
                self.calls.append((key, variables))
                return {key: value}
        self.fail(query)

    def local(self, command, target="T-1"):
        output = io.StringIO()
        with patch.object(sys, "argv", ["linear-brief.py", command, str(target)]), contextlib.redirect_stdout(output):
            bridge["main"]()
        self.assertNotIn("private fixture", output.getvalue())
        if command == "work-item":
            return json.loads(output.getvalue())

    def test_grant_roundtrip(self):
        self.issue["description"] += "\n\n## Acceptance criteria\nKeep this."
        bridge["pickup"]("T-1")
        self.path.write_text(self.path.read_text().replace("status: open", "status: approved")
                             + "\n## Local notes\nprivate fixture\n")
        before = self.path.read_bytes()
        item = self.local("work-item")
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(item["version"], 1)
        self.assertEqual((item["tracker_id"], item["project"], item["repository"]),
                         ("T-1", self.project.name, "sample"))
        self.assertFalse(item["implementation_approved"])
        self.local("approve", self.path)
        self.assertEqual(len(self.calls), 1)
        self.path.write_text(self.path.read_text() + "another note\n")
        self.issue["description"] += "  \n"
        bridge["pull"]("T-1")
        item = self.local("work-item", self.path)
        self.assertEqual(item["status"], "open")
        self.assertTrue(item["implementation_approved"])
        self.assertIn("private fixture\nanother note", self.path.read_text())
        with patch.dict(api, state_id=lambda status: "review",
                        graphql=lambda *args: {"issueUpdate": {"success": True}}):
            bridge["set_state"]("T-1", "in-review")
        self.assertTrue(self.local("work-item")["implementation_approved"])
        bridge["pickup"]("T-1")
        self.assertTrue(self.local("work-item")["implementation_approved"])
        self.local("revoke")
        bridge["pull"]("T-1")
        self.assertFalse(self.local("work-item")["implementation_approved"])
        self.assertIn("private fixture", self.path.read_text())

    def test_scope_changes(self):
        original = self.issue["description"]
        bridge["pull"]("T-1")
        for section in ("Acceptance criteria", "Proof", "Limitations", "Dependencies", "Ownership"):
            with self.subTest(section=section):
                self.local("approve")
                self.issue["description"] = original + f"\n\n## {section}\nChanged"
                bridge["pull"]("T-1")
                self.assertFalse(self.local("work-item")["implementation_approved"])
                self.issue["description"] = original
                bridge["pull"]("T-1")
                self.assertFalse(self.local("work-item")["implementation_approved"])
        self.local("approve")
        self.path.write_text(self.path.read_text().replace("slug:", "touches: [other]\nslug:"))
        self.assertFalse(self.local("work-item")["implementation_approved"])
        self.local("approve")
        self.issue["project"] = {"name": "Other"}
        bridge["pull"]("T-1")
        self.assertFalse(self.local("work-item")["implementation_approved"])

    def test_local_edit_cannot_regain_approval_on_pull(self):
        bridge["pull"]("T-1")
        self.local("approve")
        self.path.write_text(self.path.read_text() + "\n## Proof\nChanged\n")
        self.assertFalse(self.local("work-item")["implementation_approved"])
        bridge["pull"]("T-1")
        self.assertFalse(self.local("work-item")["implementation_approved"])

    def test_remote_notes_cannot_replace_private_notes(self):
        bridge["pull"]("T-1")
        self.path.write_text(self.path.read_text() + "\n## Local notes\nprivate fixture\n")
        before = self.path.read_bytes()
        self.issue["description"] += "\n## Local notes\nUnexpected"
        with self.assertRaisesRegex(SystemExit, "reserved"):
            bridge["pull"]("T-1")
        self.assertEqual(self.path.read_bytes(), before)

    def test_ambiguous_identity(self):
        bridge["pickup"]("T-1")
        self.local("approve")
        approved = self.path.read_text()
        for modified in (approved.replace("linear:", "linear: T-2\nlinear:"),
                         approved + "**Repository** other\n"):
            self.path.write_text(modified)
            for command in ("approve", "work-item"):
                with self.assertRaisesRegex(SystemExit, "ambiguous"):
                    self.local(command)
        self.path.write_text(approved.replace("sample ·", "other ·"))
        self.assertFalse(self.local("work-item")["implementation_approved"])
        self.path.write_text(approved.replace("T-1", "T-2"))
        self.assertFalse(self.local("work-item", "T-2")["implementation_approved"])
        self.path.write_text(approved)
        self.path.with_name("duplicate.md").write_text(approved)
        with self.assertRaisesRegex(SystemExit, "ambiguous"):
            self.local("work-item", self.path)
        with self.assertRaisesRegex(SystemExit, "ambiguous"):
            bridge["pickup"]("T-1")

    def test_transition_only_mirrors_confirmed_success(self):
        original = "---\nlinear: T-1\nstatus: open\n---\n# Sample\n"
        self.path.write_text(original)
        with patch.dict(api, state_id=lambda status: "review",
                        graphql=lambda *args: {"issueUpdate": {"success": False}}):
            with self.assertRaisesRegex(SystemExit, "transition"):
                bridge["set_state"]("T-1", "in-review")
        self.assertEqual(self.path.read_text(), original)
        with patch.dict(api, state_id=lambda status: "review",
                        graphql=lambda *args: {"issueUpdate": {"success": True}}):
            bridge["set_state"]("T-1", "in-review")
        self.assertIn("status: in-review", self.path.read_text())

    def test_file_retry(self):
        original = "---\nstatus: open\n---\n# Sample\n\n**Repository** sample\n\n## Local notes\nprivate fixture"
        self.path.write_text(original)
        bridge["file_brief"](self.path, True)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.path.read_text(), original)
        with patch.dict(api, write_brief=unittest.mock.Mock(side_effect=OSError)):
            with self.assertRaises(OSError):
                bridge["file_brief"](self.path, False)
        bridge["file_brief"](self.path, False)
        bridge["file_brief"](self.path, False)
        self.assertEqual([op for op, _ in self.calls], ["teams", "projects", "issueLabels", "teams", "issueCreate"])
        self.assertNotIn("private fixture", json.dumps(self.calls))
        self.assertIn("linear: T-1", self.path.read_text())
        self.assertIn("private fixture", self.path.read_text())

    def test_unknown_create_result(self):
        self.path.write_text("# Sample\n\nBody")

        def interrupted(query, variables=None):
            result = self.graphql(query, variables)
            if "issueCreate" in result:
                raise TimeoutError
            return result

        with patch.dict(api, graphql=interrupted), self.assertRaises(TimeoutError):
            bridge["file_brief"](self.path, False)
        with self.assertRaisesRegex(SystemExit, "reconcile"):
            bridge["file_brief"](self.path, False)
        self.assertEqual(sum(op == "issueCreate" for op, _ in self.calls), 1)

    def test_wrong_project_and_collision(self):
        with patch.dict(os.environ, TICKETS_DIR=str(self.project.parent / "other")):
            with self.assertRaisesRegex(SystemExit, "project"):
                bridge["pickup"]("T-1")
        self.path.write_text("# Other draft\n\nlinear: T-1")
        with self.assertRaisesRegex(SystemExit, "already exists"):
            bridge["pickup"]("T-1")
        self.assertEqual(self.path.read_text(), "# Other draft\n\nlinear: T-1")

    def test_pickup(self):
        self.path.parent.rmdir()
        self.project.rmdir()
        self.issue["description"] = "**Repository** other"
        with self.assertRaisesRegex(SystemExit, "repository"):
            bridge["pickup"]("T-1")
        self.assertFalse(self.project.exists())
        self.issue["description"] = "**Repository** sample · pilot"
        path = bridge["pickup"]("T-1")
        self.assertEqual(path, self.project / "inbox/sample.md")
        self.assertEqual(bridge["find_brief_by_issue"]("T-1"), path)
        self.assertEqual(bridge["pickup"]("T-1"), path)
        self.assertEqual([op for op, _ in self.calls], ["issue"] * 3)
        self.assertEqual(list(self.repo.iterdir()), [self.repo / ".git"])


if __name__ == "__main__":
    unittest.main()
