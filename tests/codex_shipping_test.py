import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Shipping(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name)
        self.repo = home / "checkout"
        self.repo.mkdir()
        self.log = home / "operations"
        self.body = home / "body"
        self.body.write_text("## Proof\nTests passed\n\nCloses T-1\n")
        self.env = dict(HOME=str(home), PATH=os.environ["PATH"], GIT_CONFIG_NOSYSTEM="1",
                        GIT_ALLOW_PROTOCOL="file", REAL_GIT=shutil.which("git"))
        self.git("init", "-qb", "release")
        (self.repo / ".github").mkdir()
        (self.repo / ".github/PULL_REQUEST_TEMPLATE.md").write_text("## Proof\n")
        self.base = self.commit("starting point")
        self.git("update-ref", "refs/remotes/origin/release", self.base)
        self.git("switch", "-qc", "topic")
        self.head = self.commit("feature")
        self.git("remote", "add", "origin", "https://github.com/example/fixture.git")
        self.pr = dict(state="OPEN", baseRefName="release", headRefName="topic", headRefOid=self.head,
                       isCrossRepository=False, url="https://github.com/example/fixture/pull/1",
                       title="Test", body=self.body.read_text())
        self.env.update(BASE=self.base, HEAD_SHA=self.head, CREATED=json.dumps([self.pr]), PATH=str(home) + ":" + self.env["PATH"])
        for name in ("git", "gh", "checks", "scan"):
            stub = home / name
            stub.write_text("""#!/bin/sh
case "${0##*/} $1" in
  'git ls-remote')
    echo upstream >> "$HOME/operations"
    echo "$BASE refs/heads/release"
    if test -f "$HOME/topic"; then cat "$HOME/topic"; fi ;;
  'git push')
    echo push >> "$HOME/operations"
    echo "$HEAD_SHA refs/heads/topic" > "$HOME/topic" ;;
  'git '*) exec "$REAL_GIT" "$@" ;;
  'gh api') echo account >> "$HOME/operations"; echo example ;;
  'gh repo')
    echo destination >> "$HOME/operations"
    printf '{"nameWithOwner":"example/fixture","visibility":"PRIVATE","viewerPermission":"%s"}\\n' "${ROLE:-WRITE}" ;;
  'gh pr')
    echo "$2" >> "$HOME/operations"
    case "$2" in
      list)
        case "$*" in *"--state all"*) ;; *) exit 99 ;; esac
        if test -f "$HOME/pr"; then cat "$HOME/pr"; else echo '[]'; fi ;;
      create)
        cat > "$HOME/sent"
        if test "$INTERRUPT" = before; then exit 1; fi
        printf '%s' "$CREATED" > "$HOME/pr"
        if test "$INTERRUPT" = after; then exit 1; fi
        echo https://github.com/example/fixture/pull/1 ;;
      *) exit 99 ;;
    esac ;;
  'scan '*) cat > "$HOME/scanned"; echo scan >> "$HOME/operations"; exit "${SCAN_FAIL:-0}" ;;
  'checks '*) echo checks >> "$HOME/operations"; exit "${FAIL:-0}" ;;
  *) exit 99 ;;
esac
""")
            stub.chmod(0o755)
        # Copy only trusted entry points. Replace the Linear bridge with a recorder.
        self.tool = home / "codex/ship.py"
        self.tool.parent.mkdir()
        for name in ("ship.py", "review.py"):
            shutil.copy(ROOT / "codex" / name, self.tool.parent)
        bridge = home / "scripts/linear-brief.py"
        bridge.parent.mkdir()
        shutil.copy(ROOT / "scripts/github-preflight.py", bridge.parent)
        shutil.copy(ROOT / "scripts/publication.py", bridge.parent)
        self.preflight = home / "preflight"
        self.evidence = home / "evidence"
        bridge.write_text("""import os, sys
with open(os.environ['HOME'] + '/operations', 'a') as log:
    print(*sys.argv[1:], file=log)
if sys.argv[1] == "list":
    print("T-1", os.environ.get("STATE", "In Progress"), "-", "Fixture", sep=chr(9))
else:
    sys.exit(int(os.environ.get('LINEAR_FAIL', '0')))
""")

    def git(self, *args):
        return subprocess.check_output(["git", *args], text=True, env=self.env, cwd=self.repo).strip()

    def commit(self, value):
        (self.repo / "feature").write_text(value)
        self.git("add", ".")
        self.git("-c", "user.name=Fixture", "-c", "user.email=test@example.invalid", "commit", "-qm", value)
        return self.git("rev-parse", "HEAD")

    def command(self, *options, ok=True, report=None):
        self.log.write_text("")
        cmd = [sys.executable, "-B", self.tool, "--base", "release", "--base-sha", self.base,
               "--head", self.head, "--ticket", "T-1", *options, "--", "checks"]
        process = subprocess.run(cmd, env=self.env, cwd=self.repo, capture_output=True,
                                 text=True, input=json.dumps(report))
        self.assertEqual(process.returncode == 0, ok, process.stderr)
        self.operations = self.log.read_text().splitlines()
        return process.stdout.strip()

    def plan(self):
        self.preflight.write_bytes(subprocess.check_output([
            sys.executable, "-B", self.preflight.parent / "scripts/github-preflight.py",
            "example/fixture"], cwd=self.repo, env=self.env))
        self.options = ["example/fixture", "--title", "Test", "--body", self.body,
                        "--preflight", self.preflight, "--scan", "scan"]
        digest = self.command("--plan", *self.options)
        self.report = dict(base=self.base, head=self.head, status="complete",
                           publication=digest, candidates=[])

    def prepare(self, ok=True):
        self.approval = self.command("--prepare", *self.options, "--evidence", self.evidence,
                                     report=self.report, ok=ok)

    def publish(self, ok=True, approved=True):
        flags = ["--approved", self.approval] if approved else []
        self.command("--publish", *self.options, "--evidence", self.evidence, *flags,
                     report=self.report, ok=ok)
        return [op for op in self.operations if op in ("push", "create", "checks", "scan")
                or op.startswith("state ")]

    def test_interrupted_creation(self):
        self.plan()
        self.prepare()
        self.env["INTERRUPT"] = "before"
        self.assertEqual(self.publish(ok=False), ["push", "create"])
        self.env["INTERRUPT"] = "after"
        self.assertEqual(self.publish(ok=False), ["create"])
        self.assertEqual((self.body.parent / "sent").read_bytes(), self.body.read_bytes())
        self.env["LINEAR_FAIL"] = "1"
        self.assertEqual(self.publish(ok=False), ["state T-1 in-review"])
        self.env["LINEAR_FAIL"] = "0"
        self.assertEqual(self.publish(), ["state T-1 in-review"])
        self.env["STATE"] = "In Review"
        self.assertEqual(self.publish(), [])

    def test_refusal_and_missing_evidence(self):
        self.plan()
        self.prepare()
        self.env["PROFILE"] = "implementation"
        self.assertEqual(self.publish(ok=False, approved=False), [])
        approved = self.approval
        self.approval = "no"
        self.assertEqual(self.publish(ok=False), [])
        self.approval = approved
        record = json.loads(self.evidence.read_text())
        del record["privacy"]
        self.evidence.write_text(json.dumps(record))
        self.assertEqual(self.publish(ok=False), [])

    def test_review_and_check_blockers(self):
        self.plan()
        original = self.report
        for change in (dict(candidates=[{"line": 1}]), dict(status="failed"), dict(head=self.base),
                       dict(publication="a" * 64)):
            self.report = dict(original, **change)
            self.prepare(ok=False)
            self.assertNotIn("checks", self.operations)
        self.report = original
        self.env["FAIL"] = "1"
        self.prepare(ok=False)
        self.assertNotIn("scan", self.operations)
        self.env.update(FAIL="0", SCAN_FAIL="1")
        self.prepare(ok=False)
        self.assertIn("scan", self.operations)
        self.options = self.options[:-2]
        self.prepare(ok=False)
        self.assertFalse(self.evidence.exists())

    def test_invalidated_inputs(self):
        self.plan()
        self.prepare()
        self.body.write_text(self.pr["body"].rstrip())
        self.assertEqual(self.publish(ok=False), [])
        self.body.write_text(self.pr["body"])
        self.options[2] = "New title"
        self.assertEqual(self.publish(ok=False), [])
        self.options[2] = "Test"
        self.env["BASE"] = self.head
        self.assertEqual(self.publish(ok=False), [])
        self.env["BASE"] = self.base
        (self.body.parent / "topic").write_text(self.base + " refs/heads/topic")
        self.assertEqual(self.publish(ok=False), [])
        self.git("branch", "-m", "renamed")
        self.assertEqual(self.publish(ok=False), [])
        self.git("branch", "-m", "topic")
        self.git("update-ref", "refs/remotes/origin/release", self.head)
        self.assertEqual(self.publish(ok=False), [])

    def test_wrong_destination_and_access(self):
        self.plan()
        self.prepare()
        self.env["ROLE"] = "READ"
        self.assertEqual(self.publish(ok=False), [])
        self.env["ROLE"] = "ADMIN"
        self.assertEqual(self.publish(ok=False), [])
        self.env["ROLE"] = "WRITE"
        self.git("remote", "set-url", "--push", "origin", "https://github.com/example/other.git")
        self.assertEqual(self.publish(ok=False), [])
        self.assertNotIn("upstream", self.operations)

    def test_existing_pr_must_match(self):
        (self.body.parent / "topic").write_text(self.head + " refs/heads/topic")
        pr_file = self.body.parent / "pr"
        pr_file.write_text(json.dumps([self.pr]))
        self.plan()
        self.prepare()
        for change in (dict(body="changed"), dict(baseRefName="main"), dict(headRefOid=self.base),
                       dict(isCrossRepository=True), dict(url=self.pr["url"] + "2")):
            pr_file.write_text(json.dumps([dict(self.pr, **change)]))
            self.assertEqual(self.publish(ok=False), [])
        pr_file.write_text("[]")
        self.assertEqual(self.publish(ok=False), [])
        pr_file.write_text(json.dumps([self.pr]))
        self.assertEqual(self.publish(), ["state T-1 in-review"])

    def test_closed_after_interrupted_creation(self):
        self.plan()
        self.prepare()
        self.env["INTERRUPT"] = "after"
        self.assertEqual(self.publish(ok=False), ["push", "create"])
        for state in ("CLOSED", "MERGED"):
            (self.body.parent / "pr").write_text(json.dumps([dict(self.pr, state=state)]))
            self.assertEqual(self.publish(ok=False), [])

    def test_clean_and_simplified(self):
        self.plan()
        self.prepare()
        (self.repo / "feature").write_text("uncommitted edits")
        self.assertEqual(self.publish(ok=False), [])
        (self.repo / "feature").write_text("feature")
        self.git("-c", "user.name=Other", "-c", "user.email=other@example.invalid",
                 "commit", "--amend", "--reset-author", "--no-edit", "-q")
        self.assertEqual(self.git("rev-parse", "HEAD^{tree}"), self.git("rev-parse", self.head + "^{tree}"))
        self.assertEqual(self.publish(ok=False), [])
        self.head = self.git("rev-parse", "HEAD")
        self.assertEqual(self.publish(ok=False), [])

    def test_missing_preflight_and_template(self):
        self.plan()
        self.body.write_text("Closes T-1")
        self.prepare(ok=False)
        self.assertNotIn("checks", self.operations)
        self.body.write_text(self.pr["body"])
        self.preflight.write_text("{}")
        self.prepare(ok=False)
        self.assertNotIn("checks", self.operations)

    def test_prepare_only(self):
        self.command()
        self.assertEqual(self.operations, ["checks"])
        self.plan()
        self.prepare()
        self.assertRegex(self.approval, "^[0-9a-f]{64}$")
        self.assertTrue(self.evidence.is_file())
        self.assertIn("checks", self.operations)
        self.assertIn("scan", self.operations)
        scanned = json.loads((self.body.parent / "scanned").read_text())
        self.assertEqual(scanned["commits"], [self.head])
        self.assertEqual(scanned["body"], self.body.read_text())
        self.assertIn("Fixture <test@example.invalid>", scanned["metadata"][0])
        self.assertNotIn("test@example.invalid", self.evidence.read_text())
        self.assertFalse(any(op.startswith(("push", "create", "state")) for op in self.operations))


if __name__ == "__main__":
    unittest.main()
