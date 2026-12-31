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
        self.env.update(BASE=self.base, PATH=str(home) + ":" + self.env["PATH"])
        for name in ("git", "gh", "checks"):
            stub = home / name
            stub.write_text("""#!/bin/sh
case "${0##*/} $1" in
  'git ls-remote') echo upstream >> "$HOME/operations"; printf '%s\\trefs/heads/release\\n' "$BASE" ;;
  'git push') echo "push $3" >> "$HOME/operations" ;;
  'git '*) exec "$REAL_GIT" "$@" ;;
  'gh api') echo account >> "$HOME/operations"; echo example ;;
  'gh repo')
    echo destination >> "$HOME/operations"
    printf '{"nameWithOwner":"example/fixture","visibility":"PRIVATE","viewerPermission":"%s"}\\n' "${ROLE:-WRITE}" ;;
  'gh pr')
    echo "$2" >> "$HOME/operations"
    case "$2" in
      list) echo "${PRS:-[]}" ;;
      create) echo https://example.invalid/pr/1 ;;
      *) exit 99 ;;
    esac ;;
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
        bridge.write_text("""import os, sys
with open(os.environ['HOME'] + '/operations', 'a') as log:
    print(*sys.argv[1:], file=log)
sys.exit(int(os.environ.get('LINEAR_FAIL', '0')))
""")

    def git(self, *args):
        return subprocess.check_output(["git", *args], text=True, env=self.env, cwd=self.repo).strip()

    def commit(self, value):
        (self.repo / "feature").write_text(value)
        self.git("add", ".")
        self.git("-c", "user.name=Fixture", "-c", "user.email=test@example.invalid", "commit", "-qm", value)
        return self.git("rev-parse", "HEAD")

    def run_ship(self, publish=True, ok=True, **overrides):
        self.log.write_text("")
        cmd = [sys.executable, "-B", self.tool, "--base", "release", "--base-sha", self.base,
               "--head", self.head, "--ticket", "T-1"]
        if publish:
            cmd += ["--publish", "example/fixture", "--title", "Test", "--body", self.body]
        report = dict(base=self.base, head=self.head, status="complete", candidates=[])
        report.update(overrides)
        result = subprocess.run(cmd + ["--", "checks"], env=self.env, cwd=self.repo,
                                capture_output=True, text=True, input=json.dumps(report))
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        return self.log.read_text().splitlines()

    def test_clean_and_simplified(self):
        self.assertEqual(self.run_ship(publish=False), ["checks"])
        self.assertEqual(self.git("rev-parse", "HEAD"), self.head)
        before = self.head
        simplified = self.commit("simplified")
        self.assertEqual(self.git("rev-parse", "HEAD^"), before)
        self.assertEqual(self.run_ship(ok=False), [])
        self.head = simplified
        self.assertEqual(self.run_ship(), ["checks", "account", "destination", "list", "upstream", f"push {simplified}:refs/heads/topic",
                                           "create", "state T-1 in-review"])

    def test_stop_at_findings(self):
        for overrides in (dict(status="failed"), dict(head=self.base), dict(candidates=[{"line": 1}])):
            self.assertEqual(self.run_ship(ok=False, **overrides), [])
        self.assertEqual(self.git("rev-parse", "HEAD"), self.head)

    def test_destination_and_dirty_checkout(self):
        self.git("remote", "set-url", "--push", "origin", "https://github.com/example/other.git")
        self.assertEqual(self.run_ship(ok=False), ["checks"])
        (self.repo / "feature").write_text("uncommitted edits")
        self.assertEqual(self.run_ship(ok=False), [])

    def test_no_write_without_verified_access(self):
        self.env["ROLE"] = "READ"
        self.assertEqual(self.run_ship(ok=False), ["checks", "account", "destination"])

    def test_blockers(self):
        self.env["FAIL"] = "1"
        self.assertEqual(self.run_ship(ok=False), ["checks"])
        self.env.update(FAIL="0", BASE=self.head)
        self.assertEqual(self.run_ship(ok=False), ["checks", "account", "destination", "list", "upstream"])
        self.env["BASE"] = self.base
        self.body.write_text("Closes T-1")
        self.assertEqual(self.run_ship(ok=False), ["checks", "account", "destination", "list"])
        self.git("update-ref", "refs/remotes/origin/release", self.head)
        self.assertEqual(self.run_ship(ok=False), [])

    def test_reuse_after_transition_failure(self):
        self.env["LINEAR_FAIL"] = "1"
        self.assertEqual(self.run_ship(ok=False)[-2:], ["create", "state T-1 in-review"])
        pr = dict(baseRefName="release", headRefName="topic", isCrossRepository=False,
                  url="https://example.invalid/pr/1")
        self.env.update(PRS=json.dumps([pr]), LINEAR_FAIL="0")
        self.assertEqual(self.run_ship(), ["checks", "account", "destination", "list", "upstream", f"push {self.head}:refs/heads/topic",
                                           "state T-1 in-review"])
        self.env["PRS"] = json.dumps([dict(pr, baseRefName="main")])
        self.assertEqual(self.run_ship(ok=False), ["checks", "account", "destination", "list"])


if __name__ == "__main__":
    unittest.main()
