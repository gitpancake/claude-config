"""Codex PreToolUse adapter. Exit 2 denies an unsupported or out-of-scope edit."""
import json
import re
import os
import sys
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[1] / "hooks"
sys.path.insert(0, str(HOOKS))
from interactive_policy import Command, Write, decide


def patch_paths(patch):
    lines = patch.strip().splitlines()
    if not lines or lines[0] != "*** Begin Patch" or lines[-1] != "*** End Patch":
        raise ValueError("Unsupported patch envelope")
    paths = []
    for line in lines[1:-1]:
        if not line.startswith("*** "):
            if not paths or not line.startswith((" ", "+", "-", "@@")):
                raise ValueError("Unsupported patch line")
            continue
        if line == "*** End of File":
            continue
        match = re.fullmatch(r"\*\*\* (?:Add File|Delete File|Update File|Move to): (.+)", line)
        if not match or not match[1].strip():
            raise ValueError("Unsupported patch target")
        paths.append(match[1].strip())
    if not paths:
        raise ValueError("No patch targets")
    return paths


def run(event):
    if not isinstance(event, dict) or event.get("hook_event_name", "PreToolUse") != "PreToolUse":
        raise ValueError("Unsupported event")
    tool = event["tool_name"]
    cwd = event["cwd"]
    command = event["tool_input"]["command"]
    if not isinstance(command, str) or not command or not Path(cwd).is_absolute():
        raise ValueError("Invalid tool arguments")
    if tool == "apply_patch":
        operation = Write(cwd, patch_paths(command), strict=True)
    elif tool == "Bash":
        operation = Command(cwd, command)
    else:
        raise ValueError("Unsupported write tool")
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    decision = decide(operation, home / "private-push.json")
    # This adapter cannot express an interactive approval request.
    if decision.action != "allow":
        raise ValueError(decision.reason)


if __name__ == "__main__":
    try:
        run(json.load(sys.stdin))
    except (KeyError, ValueError, TypeError, OSError, RuntimeError) as error:
        print("Workflow guard:", error if type(error) is ValueError else "Cannot verify the operation.", file=sys.stderr)
        sys.exit(2)
