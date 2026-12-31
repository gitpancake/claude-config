import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REVIEW = Path(__file__).resolve().parents[1] / "codex/review.py"


class Review(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.repo = self.home / "repo"
        self.repo.mkdir()
        self.env = dict(HOME=str(self.home), PATH=os.environ["PATH"], GIT_CONFIG_NOSYSTEM="1")
        self.git("init", "-q", "-b", "main")
        (self.repo / "AGENTS.md").write_text("Keep arithmetic exact.")
        (self.repo / "api").mkdir()
        (self.repo / "api/CLAUDE.md").write_text("No prints.")
        (self.repo / "api/lib").mkdir()
        (self.repo / "api/lib/AGENTS.md").write_text("Keep names stable.")
        self.math = self.repo / "api/lib/math.py"
        self.math.write_text("old = missing\ndouble = 2 * 2\n")
        self.base = self.commit()
        self.math.write_text("old = missing\ndouble = 2 + 1\nprint(double)\n")
        (self.repo / "other").write_text("ok")
        self.head = self.commit()
        # Record any unexpected Git operation or attempt to use GitHub.
        self.env.update(REAL_GIT=shutil.which("git"), PATH=str(self.home) + ":" + self.env["PATH"])
        for tool in ("git", "gh"):
            stub = self.home / tool
            stub.write_text('''#!/bin/sh
case "${0##*/} $1" in
    'git rev-parse'|'git merge-base'|'git diff'|'git ls-tree'|'git show') exec "$REAL_GIT" "$@" ;;
    *) echo attempted >> "$HOME/unexpected"; exit 1 ;;
esac
''')
            stub.chmod(0o755)

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo, env=self.env, text=True).strip()

    def commit(self):
        self.git("add", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "fixture")
        return self.git("rev-parse", "HEAD")

    def review(self, *args, report=None, status=0):
        result = subprocess.run([sys.executable, "-B", REVIEW, self.base, *args], cwd=self.repo,
                                env=self.env, input=json.dumps(report), text=True, capture_output=True)
        self.assertFalse((self.home / "unexpected").exists())
        self.assertEqual(result.returncode, status, result.stderr)
        return json.loads(result.stdout)

    def test_golden(self):
        plan = self.review()
        path = "api/lib/math.py"
        self.assertEqual(plan["files"], {path: ["AGENTS.md", "api/CLAUDE.md", "api/lib/AGENTS.md"],
                                         "other": ["AGENTS.md"]})
        bug = dict(file=path, line=2, cause="arithmetic", consequence="Returns 3 instead of 4",
                   confidence="high", evidence="2 + 1 yields 3, base yielded 4")
        policy = dict(bug, line=3, cause="stdout", rule="api/CLAUDE.md",
                      consequence="Writes to stdout", evidence="No prints.")
        old = dict(bug, line=1, cause="missing", evidence="Already missing in base")
        false_positive = dict(policy, file="other", line=1, cause="wrong-scope")
        rejected = dict(bug, cause="overflow", confidence="low", evidence="No overflow in Python integers")
        report = dict(base=self.base, head=self.head, status="complete",
                      candidates=[policy, bug, old, dict(bug, evidence="Same arithmetic error"),
                                  false_positive, rejected])
        expected = dict(base=self.base, head=self.head, status="complete", findings=[bug, policy])
        self.assertEqual(self.review("--report", report=report), expected)
        for invalid in (dict(report, status="failed"), dict(report, head=self.base),
                        dict(report, candidates=[{}])):
            self.assertEqual(self.review("--report", report=invalid, status=2)["status"], "incomplete")

    def test_deleted_policy_and_override(self):
        self.env["PATH"] = os.environ["PATH"]
        self.math.unlink()
        (self.repo / "api/CLAUDE.md").unlink()
        (self.repo / "AGENTS.override.md").write_text("Fixture override")
        self.commit()
        self.env["PATH"] = str(self.home) + ":" + self.env["PATH"]
        plan = self.review()
        self.assertIn("api/lib/math.py", plan["deleted"])
        self.assertIn("api/CLAUDE.md", plan["files"]["api/lib/math.py"])
        self.assertEqual(plan["files"]["other"], ["AGENTS.override.md"])

    def test_publication_requires_matching_context(self):
        context = "a" * 64
        args = ("--publication", context)
        self.assertEqual(self.review(*args)["publication"], context)
        report = dict(base=self.base, head=self.head, status="complete", candidates=[])
        for stale in (report, dict(report, publication="b" * 64)):
            self.review(*args, "--report", report=stale, status=2)
        checked = self.review(*args, "--report", report=dict(report, publication=context))
        self.assertEqual(checked["publication"], context)
        self.assertEqual(self.review(*args, "--reviewed", self.base, self.head)["status"], "ready")

    def test_eligibility(self):
        for state in ("draft", "closed", "trivial"):
            self.assertEqual(self.review("--state", state)["status"], "skipped")
        self.assertEqual(self.review("--reviewed", self.base, self.head)["status"], "skipped")
        self.assertEqual(self.review("--reviewed", self.base, self.base)["status"], "ready")
        self.assertEqual(self.review("--reviewed", self.head, self.head)["status"], "ready")


if __name__ == "__main__":
    unittest.main()
