"""Interactive command checks, independent of the calling client's event."""
import json
import re
import subprocess
from pathlib import Path

HOOKS = Path(__file__).resolve().parent


def private_push(cwd, policy):
    if not policy.is_file():
        return False
    entries = json.loads(policy.read_text())
    root = Path(cwd).resolve(strict=True)
    expected = entries.get(str(root)) if isinstance(entries, dict) else None
    if not isinstance(expected, str) or not expected or len(expected.splitlines()) != 1:
        return False

    def git(*args):
        result = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True)
        return result.stdout.splitlines() if result.returncode == 0 else []

    return (git("rev-parse", "--show-toplevel") == [str(root)]
            and git("remote", "get-url", "--push", "--all", "origin") == [expected])


def check_command(cwd, command, policy):
    if re.search(r"(?:^|[;&|(\n])\s*git\s+(?:reset\s+--hard|push\s+(?:-f|--force))(?=\s|$|[;&|])", command):
        raise ValueError("Hard reset or force push blocked.")
    if command == "git push origin HEAD:main" and private_push(cwd, policy):
        return

    # Only start a shell for plausible matches. Reuse the standalone guards'
    # minimal input contract without forwarding transcript or session fields.
    for name, needed in (
        ("push-main", "push" in command),
        ("pg-set", "psql" in command or "pgcli" in command),
        ("tail-pipe", ("|" in command and ("tail" in command or "head" in command))
         or ("tail" in command and re.search(r"-[a-zA-Z]*[fF]|--follow", command))),
    ):
        if needed:
            request = {"cwd": cwd, "tool_name": "Bash", "tool_input": {"command": command}}
            result = subprocess.run(["bash", str(HOOKS / f"{name}-guard.sh")],
                                    input=json.dumps(request), text=True, capture_output=True)
            if result.returncode or result.stdout.strip() or result.stderr.strip():
                raise ValueError(f"Command blocked by {name}. Check the interactive guard policy.")
