"""Exercise the Codex entry points without contacting providers."""
import base64
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
CHECK = ROOT / "codex/skills/integrations/scripts/check.py"


class Integrations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(prefix="integration fixture ")
        cls.addClassCleanup(tmp.cleanup)
        cls.home = Path(tmp.name)
        cls.config = cls.home / "custom settings"
        (cls.config / "local").mkdir(parents=True)
        env = patch.dict(os.environ, HOME=str(cls.home), AGENT_CONFIG_ROOT=str(cls.config),
                         PATH=str(cls.home) + os.pathsep + os.environ["PATH"], clear=True)
        env.start()
        cls.addClassCleanup(env.stop)
        cls.check = staticmethod(runpy.run_path(str(CHECK))["main"])
        # Only the CLI clients leave this interpreter.
        for name in ("sentry", "railway"):
            stub = cls.home / name
            stub.write_text("""#!/bin/sh
case "${0##*/} $*" in
    "sentry issue list --limit 1") test -f "$HOME/login" ;;
    "railway status") test "$RAILWAY_API_TOKEN" = fixture ;;
    *) exit 1 ;;
esac
""")
            stub.chmod(0o755)

    def setUp(self):
        for name in (".env", ".env.local"):
            (self.config / name).write_text("")
        (self.home / "login").unlink(missing_ok=True)
        for target, attr in (("http.client.HTTPSConnection", "connection"), ("urllib.request.urlopen", "request")):
            mock = patch(target)
            setattr(self, attr, mock.start())
            self.addCleanup(mock.stop)

    def invoke(self, *args):
        with patch.object(sys, "argv", [str(CHECK), *args]), redirect_stdout(io.StringIO()) as out:
            self.check()
        self.assertNotIn("fixture", out.getvalue())

    def test_preview_and_no_write_interface(self):
        with patch("subprocess.run") as run, redirect_stderr(io.StringIO()):
            for service in ("backblaze", "cohere", "fireworks", "namecom", "pinecone", "wise",
                            "sentry", "railway", "buffer", "granola", "axiom", "langsmith"):
                self.invoke(service)
            for service, action in (("wise", "transfer"), ("namecom", "delete"), ("buffer", "schedule"),
                                    ("buffer", "--live"), ("pypi", "upload"), ("railway", "deploy")):
                with self.assertRaises(SystemExit):
                    self.invoke(service, action, "--read")
            run.assert_not_called()
        self.connection.assert_not_called()
        self.request.assert_not_called()

    def test_http_reads(self):
        basic = "Basic " + base64.b64encode(b"fixture:fixture").decode()
        cases = {
            "backblaze": ("B2_KEY_ID B2_APPLICATION_KEY", "api.backblazeb2.com", "/b2api/v4/b2_authorize_account", basic),
            "namecom": ("NAMECOM_USERNAME NAMECOM_API_TOKEN", "api.name.com", "/v4/domains", basic),
            "pinecone": ("PINECONE_API_KEY", "api.pinecone.io", "/indexes", None),
            "fireworks": ("FIREWORKS_API_KEY", "api.fireworks.ai", "/inference/v1/models", "Bearer fixture"),
            "wise": ("WISE_API_TOKEN", "api.transferwise.com", "/v1/profiles", "Bearer fixture"),
            "cohere": ("COHERE_API_KEY", "api.cohere.com", "/v1/models?page_size=200", "Bearer fixture"),
        }
        connection = self.connection.return_value
        connection.getresponse.return_value.status = 200
        for service, (names, host, path, auth) in cases.items():
            with self.subTest(service=service):
                self.connection.reset_mock()
                with self.assertRaisesRegex(SystemExit, "Missing"):
                    self.invoke(service, "--read")
                self.connection.assert_not_called()
                settings = self.config / (".env.local" if service == "backblaze" else ".env")
                settings.write_text("".join(f"{key}=fixture\n" for key in names.split()))
                self.invoke(service, "--read")
                self.connection.assert_called_once_with(host, timeout=20)
                headers = {"Authorization": auth} if auth else {"Api-Key": "fixture", "X-Pinecone-Api-Version": "2026-07"}
                connection.request.assert_called_once_with("GET", path, headers=headers)
                connection.close.assert_called_once()
        connection.getresponse.return_value.status = 302
        with self.assertRaisesRegex(SystemExit, "302"):
            self.invoke("cohere", "--read")

    def test_cli_and_package_lookup(self):
        for service in ("sentry", "railway"):
            with self.assertRaisesRegex(SystemExit, "read failed"):
                self.invoke(service, "--read")
        (self.home / "login").touch()
        (self.config / ".env.local").write_text("RAILWAY_API_TOKEN=fixture")
        for service in ("sentry", "railway"):
            self.invoke(service, "--read")
        command = [SCRIPTS / "pypi-publish.sh", "which-token", "example"]
        self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
        (self.config / ".env").write_text("PYPI_TOKEN_EXAMPLE=fixture")
        self.assertEqual(subprocess.check_output(command, text=True).strip(), "PYPI_TOKEN_EXAMPLE")

    def test_shared_client_reads(self):
        # Run the selected clients in-process to intercept their HTTP boundary.
        def client(command, **kwargs):
            self.assertEqual(command[0], sys.executable)
            with patch.object(sys, "argv", command[1:]), redirect_stdout(io.StringIO()):
                runpy.run_path(str(command[1]), run_name="__main__")

        cases = {
            "buffer": ("BUFFER_API_KEY", "https://api.buffer.com", {"data": {"account": {}}}),
            "granola": ("GRANOLA_API_KEY", "https://public-api.granola.ai/v1/notes", {"notes": []}),
            "axiom": ("AXIOM_TOKEN AXIOM_ORG_ID", "https://api.axiom.co/v1/datasets", []),
            "langsmith": ("LANGSMITH_API_KEY LANGSMITH_WORKSPACE_ID",
                          "https://api.smith.langchain.com/api/v1/sessions?limit=100", []),
        }
        with patch("subprocess.run", side_effect=client), redirect_stderr(io.StringIO()):
            for service, (names, url, reply) in cases.items():
                with self.subTest(service=service):
                    self.request.reset_mock()
                    with self.assertRaises(SystemExit):
                        self.invoke(service, "--read")
                    self.request.assert_not_called()
                    (self.config / ".env").write_text("".join(f"{key}=fixture\n" for key in names.split()))
                    self.request.return_value.__enter__.return_value.read.return_value = json.dumps(reply).encode()
                    self.invoke(service, "--read")
                    self.request.assert_called_once()
                    request = self.request.call_args.args[0]
                    self.assertEqual(request.full_url, url)
                    if service == "buffer":
                        self.assertNotIn("mutation", json.loads(request.data)["query"])
                    else:
                        self.assertEqual(request.get_method(), "GET")

    def test_buffer_draft(self):
        import buffer
        notes = self.config / "local/buffer.md"
        notes.write_text("Voice: one short sentence. Channel: sample.")
        config = subprocess.check_output([ROOT / "bin/agent-paths", "config"], text=True).strip()
        context = (Path(config) / "local/buffer.md").read_text()
        self.assertIn("one short sentence", context)
        channel = context.split("Channel: ")[1].rstrip(".")
        body = self.home / "draft.md"
        body.write_text("Rain starts tomorrow.\n")
        args = buffer.build_parser().parse_args(["create", "--channel", channel, "--text-file", str(body)])
        self.request.return_value.__enter__.return_value.read.return_value = json.dumps({
            "data": {"createPost": {"__typename": "PostActionSuccess", "post": {"status": "draft"}}}
        }).encode()
        self.assertEqual(buffer.cmd_create(args, "fixture"), {"status": "draft"})
        self.request.assert_called_once()
        payload = json.loads(self.request.call_args.args[0].data)
        self.assertEqual(payload["variables"]["input"], {
            "channelId": "sample", "text": "Rain starts tomorrow.", "schedulingType": "automatic",
            "saveToDraft": True, "assets": [], "mode": "addToQueue",
        })
        default = buffer.build_parser().parse_args(["create", "--text", "Draft"])
        with patch.object(buffer, "organization_id", return_value="org"), redirect_stderr(io.StringIO()):
            channels = [{"id": key, "service": "sample", "name": key} for key in ("one", "two")]
            with patch.object(buffer, "fetch_channels", return_value=channels):
                with self.assertRaises(SystemExit):
                    buffer.cmd_create(default, "fixture")
        self.request.assert_called_once()


if __name__ == "__main__":
    unittest.main()
