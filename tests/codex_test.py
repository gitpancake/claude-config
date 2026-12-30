import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Fixture(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="codex fixture ")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.codex = self.home / ".codex"
        self.codex.mkdir()
        self.skills = self.home / ".agents/skills"
        self.env = dict(PATH=os.environ["PATH"], HOME=str(self.home), CODEX_HOME=str(self.codex))

    def call(self, *args, data=None, status=0):
        r = subprocess.run(args, input=json.dumps(data), capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, status, r.stderr)
        return r.stdout

    def install(self, action, status=0):
        return self.call(sys.executable, ROOT / "codex/install.py", action, "--cohere", status=status)

    def test_lifecycle(self):
        self.skills.mkdir(parents=True)
        (self.skills / "other").mkdir()
        (self.home / ".claude").mkdir()
        (self.home / ".claude/CLAUDE.md").write_text("unchanged")
        (self.codex / "config.toml").write_text("# existing settings")
        hooks = self.codex / "hooks.json"
        existing = {"hooks": {"SessionStart": [{"hooks": []}], "PreToolUse": [{"hooks": []}]}}
        hooks.write_text(json.dumps(existing, indent=2) + "\n")
        agents = self.codex / "AGENTS.md"
        agents.write_text("My rules")

        def tree():
            return {p.relative_to(self.home): p.readlink() if p.is_symlink() else
                    p.read_bytes() if p.is_file() else None for p in self.home.rglob("*")}

        original = tree()
        self.install("preview")
        self.assertEqual(tree(), original)
        self.install("install")
        installed = tree()
        self.assertEqual(self.install("install").strip(), "No changes")
        self.assertEqual(tree(), installed)
        self.assertEqual(len(json.loads(hooks.read_text())["hooks"]["PreToolUse"]), 2)
        self.assertIn("My rules", agents.read_text())
        for name in ("cohere", "tdd"):
            self.assertTrue((self.skills / name / "SKILL.md").samefile(ROOT / "skills" / name / "SKILL.md"))
        agents.write_text(agents.read_text() + " with edits")
        original[agents.relative_to(self.home)] += b" with edits"
        self.install("uninstall")
        self.assertEqual(tree(), original)
        self.assertEqual(self.install("uninstall").strip(), "No changes")

    def test_partial_install_rolls_back(self):
        # An invalid instruction target must leave no partially installed skills.
        (self.codex / "AGENTS.md").mkdir()
        self.install("install", status=1)
        self.assertFalse((self.skills / "tdd").is_symlink())
        self.assertFalse((self.skills / "cohere").is_symlink())

    def test_foreign_files(self):
        (self.skills / "tdd").mkdir(parents=True)
        self.install("install", status=1)
        self.assertFalse((self.skills / "cohere").exists())
        (self.skills / "tdd").rmdir()
        self.install("install")
        path = self.codex / "AGENTS.md"
        path.write_text("custom edit")
        self.install("install", status=1)
        self.assertEqual(path.read_text(), "custom edit")
        self.assertFalse((self.home / ".claude").exists())

    @unittest.skipUnless(shutil.which("codex"), "Codex CLI unavailable")
    def test_discovery(self):
        self.install("install")
        requests = [
            {"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "fixture", "version": "1"},
             "capabilities": {"experimentalApi": True}}},
            {"method": "initialized", "params": {}},
            {"id": 2, "method": "skills/list", "params": {"cwds": [str(self.home)]}},
            {"id": 3, "method": "hooks/list", "params": {"cwds": [str(self.home)]}},
        ]
        with subprocess.Popen(["codex", "app-server", "--listen", "stdio://"], env=self.env, cwd=self.home,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              text=True) as server:
            def timeout(*_):
                raise TimeoutError("Codex app-server discovery timed out")

            previous = signal.signal(signal.SIGALRM, timeout)
            signal.alarm(25)
            try:
                for req in requests:
                    print(json.dumps(req), file=server.stdin, flush=True)
                    if "id" not in req:
                        continue
                    for line in server.stdout:
                        reply = json.loads(line)
                        if reply.get("id") == req["id"]:
                            break
                    else:
                        self.fail("Missing app-server response")
                    if req["id"] == 2:
                        items = reply["result"]["data"][0]["skills"]
                        for name in ("tdd", "cohere"):
                            self.assertEqual(sum(x["name"] == name and x["enabled"] for x in items), 1)
                    if req["id"] == 3:
                        hooks = reply["result"]["data"][0]["hooks"]
                        self.assertEqual(sum("codex/guard.py" in h["command"] for h in hooks), 1)
            finally:
                signal.alarm(0)
                signal.signal(signal.SIGALRM, previous)
                server.terminate()

    def test_guards(self):
        repo = self.home / "project"
        wt = repo / ".claude/worktrees/feature"
        other = self.home / "sibling"
        self.call("git", "init", "-q", "-b", "main", repo)
        self.call("git", "-C", repo, "-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
                  "commit", "-q", "--allow-empty", "-m", "fixture")
        for path in (wt, other):
            self.call("git", "-C", repo, "worktree", "add", "-q", "--detach", path)
        (wt / "escape").symlink_to(other)

        def guard(tool, cmd, status=0, cwd=wt):
            self.call(sys.executable, "-B", ROOT / "codex/guard.py",
                      data={"tool_name": tool, "cwd": str(cwd), "tool_input": {"command": cmd}}, status=status)

        def patch(body, status=0, cwd=wt):
            guard("apply_patch", "*** Begin Patch\n" + body + "\n*** End Patch", status, cwd)

        patch("*** Add File: safe file\n+ok")
        patch("*** Update File: old\n*** Move to: new\n@@\n-x\n+y")
        patch("*** Update File: old\n*** Move to: escape/bad", 2)
        patch("*** Add File: first\n+ok\n*** Delete File: " + str(repo / "bad"), 2)
        patch("*** Add File: " + str(wt / "bad") + "\n+bad", 2, repo)
        patch("*** Unknown: file", 2)
        guard("Write", "opaque", 2)
        guard("apply_patch", "broken", 2)
        guard("Bash", "git push origin HEAD:main", 2)
        guard("Bash", "git push", 2, repo)
        guard("Bash", "git push origin HEAD:feature")
        for target, status in [(wt / "ok", 0), (repo / "bad", 2), (other / "bad", 2)]:
            self.call("bash", ROOT / "hooks/worktree-write-guard.sh", status=status,
                      data={"cwd": str(wt), "tool_name": "Write", "tool_input": {"file_path": str(target)}})


if __name__ == "__main__":
    unittest.main()
