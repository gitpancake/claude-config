"""Interactive command checks, independent of the calling client's event."""
from collections import namedtuple
import json
import re
import subprocess
from pathlib import Path

from worktree_policy import check

Command = namedtuple("Command", "cwd text")
Write = namedtuple("Write", "cwd targets strict")
Decision = namedtuple("Decision", "action reason")
ALLOW = Decision("allow", "")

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


def decide(operation, policy):
    if isinstance(operation, Write):
        if not operation.targets:
            return Decision("deny", "Missing target")
        try:
            check(operation.cwd, operation.targets, strict=operation.strict)
        except (ValueError, OSError, RuntimeError):
            return Decision("deny", "Cannot verify write inside the permitted scope")
        return ALLOW
    if not isinstance(operation, Command):
        return Decision("deny", "Unsupported operation")
    cwd, command = operation
    if not command or not Path(cwd).is_absolute() or "\0" in cwd + command:
        return Decision("deny", "Invalid command input")
    if re.search(r"(?:^|[;&|(\n])\s*git\s+(?:reset\s+--hard|push\s+(?:-f|--force))(?=\s|$|[;&|])", command):
        return Decision("deny", "Hard reset or force push blocked.")
    if command == "git push origin HEAD:main" and private_push(cwd, policy):
        return ALLOW

    pending = ALLOW
    # Only start a shell for plausible matches. Reuse the standalone guards'
    # minimal input contract without forwarding transcript or session fields.
    for name, needed in (
        ("push-main", "push" in command),
        ("pg-set", "psql" in command or "pgcli" in command),
        ("tail-pipe", ("|" in command and ("tail" in command or "head" in command))
         or ("tail" in command and re.search(r"-[a-zA-Z]*[fF]|--follow", command))),
    ):
        if needed:
            rule = "check_" + name.replace("-", "_")
            result = subprocess.run(
                ["bash", "-c", 'source "$1"; guard_command "$2"', "guard",
                 str(HOOKS / f"{name}-guard.sh"), rule],
                input=cwd + "\0" + command + "\0", text=True, capture_output=True)
            action = result.stdout.strip()
            if result.returncode or result.stderr or action not in ("allow", "ask", "deny"):
                return Decision("deny", f"Cannot verify {name}")
            if action == "deny":
                return Decision("deny", f"Command blocked by {name}")
            if action == "ask":
                pending = Decision("ask", f"{name} requires approval")
    return pending
