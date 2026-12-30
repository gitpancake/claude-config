"""Only run from the shell fixture with a temporary HOME."""
import os
import subprocess
import sys
import unittest
from pathlib import Path

repo = Path(__file__).resolve().parents[1]
scripts = repo / "scripts"
sys.path.insert(0, str(scripts))


class SettingsTests(unittest.TestCase):
    def setUp(self):
        from tempfile import TemporaryDirectory
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.config = self.home / "settings here"
        self.config.mkdir()
        self.env = self.config / ".env"
        self.pi = self.home / ".pi" / ".env"
        self.pi.parent.mkdir()
        self.local = self.config / ".env.local"
        self.child = dict(HOME=str(self.home), AGENT_CONFIG_ROOT=str(self.config),
                          PYTHONDONTWRITEBYTECODE="1", PATH=os.environ["PATH"])

    def run_child(self, *args, ok=True, **env):
        r = subprocess.run(args, env={**self.child, **env}, text=True, capture_output=True)
        self.assertEqual(r.returncode == 0, ok, r.stderr if ok else "expected failure")
        return r

    def python(self, code, **kw):
        return self.run_child(sys.executable, "-c", "import sys; sys.path.insert(0, 'scripts'); " + code, **kw)

    def test_service_order(self):
        self.env.write_text("BUFFER_API_KEY=first\nexport BUFFER_API_KEY='last=value'\n"
                            "AXIOM_API_TOKEN=alias\nAXIOM_ORG_ID=org\n"
                            "GRANOLA_API_KEY=first\nGRANOLA_API_KEY=last\n"
                            "LANGSMITH_API_KEY=first\nLANGSMITH_API_KEY=last\n"
                            "LINEAR_TEAM_KEY=first\nexport LINEAR_TEAM_KEY=last\n")
        self.pi.write_text("BUFFER_API_KEY=backup\nAXIOM_TOKEN=preferred\n"
                           "LINEAR_API_KEY=wrong\nLANGSMITH_WORKSPACE_ID=tenant\n")
        self.python("""import buffer, granola, axiom, langsmith, runpy, os
assert buffer.load_api_key() == 'last=value'
assert granola.load_api_key() == 'first'
assert axiom.load_auth() == ('preferred', 'org')
assert langsmith._headers() == {'x-api-key':'first', 'X-Tenant-Id':'tenant'}
assert 'AXIOM_TOKEN' not in os.environ
assert runpy.run_path('scripts/linear-brief.py')['read_setting']('LINEAR_TEAM_KEY') == 'last'
""")
        self.python("import buffer; assert buffer.load_api_key() == 'process'", BUFFER_API_KEY="process")
        self.python("import axiom; assert axiom.load_auth()[0] == 'process'", AXIOM_API_TOKEN="process")
        self.python("import runpy; runpy.run_path('scripts/linear-brief.py')['read_setting']('LINEAR_API_KEY')", ok=False)
        self.env.unlink()
        self.python("import buffer; assert buffer.load_api_key() == 'backup'")

    def test_shell_scoping_and_rollback(self):
        tool = repo / "bin/agent-with-settings"
        marker = self.home / "executed"
        self.env.write_text(f'UNRELATED=$(touch "{marker}")\nLINEAR_API_KEY=fixture\nWISE_API_TOKEN=other\n')
        self.local.write_text("RAILWAY_API_TOKEN=local\n")
        self.run_child(tool, "linear", "bash", "-c",
                       '[[ $LINEAR_API_KEY == fixture && -z ${UNRELATED+x} && -z ${WISE_API_TOKEN+x} ]]',
                       LINEAR_API_KEY="process")
        self.run_child(tool, "railway", "bash", "-c", '[[ $RAILWAY_API_TOKEN == local ]]')
        self.assertFalse(marker.exists())
        default = self.home / ".claude"
        default.mkdir()
        (default / ".env").write_text("LINEAR_API_KEY=default\n")
        self.run_child(tool, "linear", "bash", "-c", '[[ $LINEAR_API_KEY == default ]]', AGENT_CONFIG_ROOT="")

    def test_cohere(self):
        tool = repo / "bin/agent-with-settings"
        self.run_child(tool, "cohere", "true", ok=False)
        self.env.write_text("COHERE_API_KEY=fixture\nUNRELATED=other\n")
        self.run_child(tool, "cohere", "bash", "-c",
                       '[[ $COHERE_API_KEY == fixture && -z ${UNRELATED+x} ]]')

    def test_missing_and_malformed(self):
        self.env.write_text("LINEAR_API_KEY='private-marker\n")
        tool = repo / "bin/agent-with-settings"
        for service in ("linear", "wise", "unknown"):
            result = self.run_child(tool, service, "true", ok=False)
            self.assertNotIn("private-marker", result.stdout + result.stderr)
            self.assertNotIn(str(self.home), result.stderr)
        self.env.write_text("BUFFER_API_KEY=\n")
        self.pi.write_text("BUFFER_API_KEY=wrong\n")
        self.python("import buffer; buffer.load_api_key()", ok=False)

    def test_publisher(self):
        self.env.write_text("PYPI_TOKEN=other\n")
        override = self.home / "override"
        override.write_text("PYPI_TOKEN_X=chosen\nUNRELATED=other\n")
        self.python("""import os, pypi_settings
from unittest.mock import patch
with patch('os.execvp') as publish:
    pypi_settings.main('PYPI_TOKEN_X', 'PYPI_TOKEN', 'example.whl')
    assert os.environ['TWINE_PASSWORD'] == 'chosen'
    assert 'UNRELATED' not in os.environ
    assert 'chosen' not in str(publish.call_args)
""", CLAUDE_ENV_FILE=str(override), PYPI_TOKEN_X="process")


if __name__ == "__main__":
    unittest.main()
