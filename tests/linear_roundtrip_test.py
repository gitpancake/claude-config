import contextlib
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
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
