"""Isolated metadata and Codex discovery checks. No credentials or remote MCP."""
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[1] / "codex/discovery.py"


def fixture_server():
    resource = {"uri": "fixture://guide", "name": "guide", "mimeType": "text/plain"}
    for line in sys.stdin:
        request = json.loads(line)
        if "id" not in request:
            continue
        method = request["method"]
        if method == "initialize":
            result = {"protocolVersion": request["params"]["protocolVersion"],
                      "capabilities": {"resources": {}, "tools": {}},
                      "serverInfo": {"name": "fixture", "version": "1"}}
        elif method == "resources/list":
            result = {"resources": [resource]}
        elif method == "resources/read" and request["params"]["uri"] == resource["uri"]:
            result = {"contents": [{"uri": resource["uri"], "text": "fixture only"}]}
        elif method == "resources/templates/list":
            result = {"resourceTemplates": []}
        elif method == "tools/list":
            result = {"tools": []}
        elif method == "ping":
            result = {}
        else:
            raise RuntimeError("Unexpected request")
        print(json.dumps({"id": request["id"], "jsonrpc": "2.0", "result": result}), flush=True)


class Discovery(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="offline discovery ")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.env = dict(HOME=str(self.home), CODEX_HOME=str(self.home / ".codex"), PATH=os.environ["PATH"])

    def save(self, relative, text):
        path = self.home / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text if isinstance(text, str) else json.dumps(text))
        return path

    def inspect_metadata(self):
        result = subprocess.run([sys.executable, "-B", TOOL, "--project", self.home],
                                cwd=self.home, env=self.env, text=True, capture_output=True)
        self.assertNotIn("private-marker", result.stdout + result.stderr)
        self.assertNotIn(str(self.home), result.stdout + result.stderr)
        return result

    def test_inventory(self):
        marker = "private-marker"
        launcher = {"command": marker, "args": ["example"]}
        self.save(".claude.json", {
            "mcpServers": {marker: launcher},
            "projects": {str(self.home): {"mcpServers": {marker: launcher}, "disabledMcpServers": [marker]}},
            "pluginUsage": {marker: {"usageCount": 1}}, "skillUsage": {"docx": {"usageCount": 1}}})
        self.save(".codex/config.toml", '[mcp_servers.private-marker]\ncommand="private-marker"\nargs=["example"]')
        cache = self.save(".claude/plugins/cache/source/fixture/v1/.mcp.json", {}).parent
        self.save(".claude/plugins/cache/source/fixture/v2/.mcp.json", {})
        self.save(".claude/plugins/installed_plugins.json", {
            "plugins": {marker: [{"scope": "user", "installPath": str(cache)}]}})
        self.save(".claude/settings.json", {"enabledPlugins": {marker: True, "missing": True}})
        self.save(".claude/settings.local.json", {"enabledPlugins": {marker: False}})
        self.save(".claude/skills/synced/A/docx/SKILL.md", marker)
        self.save(".claude/skills/synced/B/docx/SKILL.md", "different")
        self.save(".claude/skills/synced/A/private-marker/SKILL.md", marker)
        self.save(".agents/skills/docx/SKILL.md", marker)

        def snapshot():
            return {p: p.read_bytes() for p in self.home.rglob("*") if p.is_file()}

        before = snapshot()
        result = self.inspect_metadata()
        self.assertEqual(result.returncode, 0)
        self.assertEqual(before, snapshot())
        data = json.loads(result.stdout)
        self.assertEqual(data["mcp"]["matching_global_launchers"], 1)
        self.assertEqual(data["mcp"]["claude_project_disabled"], 1)
        self.assertEqual(data["project"]["local_plugin_flags"]["disabled"], 1)
        self.assertEqual(data["claude_plugins"], {
            "registered_by_scope": {"user": 1}, "cached_versions": 2, "unregistered_cached_versions": 1,
            "registered_cached_mcp_manifests": 1, "global_enabled": 2, "global_disabled": 0,
            "enabled_without_registry_entry": 1, "registered_with_usage_signal": 1})
        self.assertEqual(data["synced_skills"]["unclassified_names"], 1)
        self.assertEqual(data["synced_skills"]["by_name"]["docx"],
                         dict(synced=2, codex=1, identical_guides=1, usage_signal=True))

    def test_invalid_metadata(self):
        self.save(".codex/config.toml", "[private-marker")
        result = self.inspect_metadata()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(result.stdout)

    @unittest.skipUnless(shutil.which("codex"), "Codex CLI unavailable")
    def test_clean_discovery(self):
        self.save(".agents/skills/docx/SKILL.md", "---\nname: docx\ndescription: Fixture only\n---\n")
        self.save(".codex/config.toml", '[mcp_servers.fixture]\ncommand = ' + json.dumps(sys.executable)
                  + '\nargs = ' + json.dumps(["-B", str(Path(__file__).resolve()), "--fixture"]) + '\n')
        with subprocess.Popen(["codex", "app-server", "--listen", "stdio://"], env=self.env,
                              cwd=self.home, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, text=True) as server:
            def call(number, method, **params):
                request = dict(method=method, params=params)
                if number:
                    request["id"] = number
                print(json.dumps(request), file=server.stdin, flush=True)
                if number:
                    for line in server.stdout:
                        reply = json.loads(line)
                        if reply.get("id") == number:
                            self.assertNotIn("error", reply)
                            return reply["result"]
                    self.fail("No response")

            def timeout(*_):
                raise TimeoutError("Offline discovery timed out")

            previous = signal.signal(signal.SIGALRM, timeout)
            signal.alarm(25)
            try:
                call(1, "initialize", clientInfo={"name": "fixture", "version": "1"},
                     capabilities={"experimentalApi": True})
                call(None, "initialized")
                skills = call(2, "skills/list", cwds=[str(self.home)])["data"][0]["skills"]
                self.assertEqual(sum(item["name"] == "docx" and item["enabled"] for item in skills), 1)
                servers = call(3, "mcpServerStatus/list", serverName="fixture")["data"]
                self.assertEqual([item["name"] for item in servers], ["fixture"])
                result = call(4, "mcpServer/resource/read", server="fixture", uri="fixture://guide")
                self.assertEqual(result["contents"][0]["text"], "fixture only")
            finally:
                signal.alarm(0)
                signal.signal(signal.SIGALRM, previous)
                server.terminate()


if __name__ == "__main__":
    fixture_server() if "--fixture" in sys.argv else unittest.main()
