"""Codex PreToolUse adapter. Exit 2 denies an unsupported or out-of-scope edit."""
import json
import re
import subprocess
import sys
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[1] / "hooks"
sys.path.insert(0, str(HOOKS))
from worktree_policy import check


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
    tool = event["tool_name"]
    cwd = event["cwd"]
    command = event["tool_input"]["command"]
    if not isinstance(command, str) or not command or not Path(cwd).is_absolute():
        raise ValueError("Invalid tool arguments")
    if tool == "apply_patch":
        check(cwd, patch_paths(command), strict=True)
    elif tool == "Bash":
        if "push" not in command:
            return
        # Reuse the push policy without passing session or transcript fields.
        request = {"cwd": cwd, "tool_name": "Bash", "tool_input": {"command": command}}
        result = subprocess.run(["bash", str(HOOKS / "push-main-guard.sh")],
                                input=json.dumps(request), text=True, capture_output=True)
        if result.returncode or result.stdout.strip() or result.stderr.strip():
            raise ValueError("Push guard declined the command. Push a topic branch and merge through a PR.")
    else:
        raise ValueError("Unsupported write tool")


if __name__ == "__main__":
    try:
        run(json.load(sys.stdin))
    except (KeyError, ValueError, TypeError, OSError, RuntimeError) as error:
        print("Workflow guard:", error if type(error) is ValueError else "Cannot verify the operation.", file=sys.stderr)
        sys.exit(2)
