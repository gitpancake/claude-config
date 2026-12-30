"""Compare canonical write targets with Git worktrees. No client payload parsing."""
import os
import subprocess
import sys
from pathlib import Path


def check(cwd, targets, *, strict):
    cwd = Path(cwd).resolve(strict=True)
    if not cwd.is_dir():
        raise ValueError("Missing working directory")
    result = subprocess.run(["git", "-C", cwd, "worktree", "list", "--porcelain", "-z"],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    if result.returncode:
        if not strict:
            return
        roots = [cwd]
    else:
        roots = [Path(os.fsdecode(field[9:])).resolve() for field in result.stdout.split(b"\0")
                 if field.startswith(b"worktree ")]
    current = max((root for root in roots if cwd.is_relative_to(root)), key=lambda p: len(p.parts), default=None)
    if current is None:
        raise ValueError("Cannot determine the current worktree")
    if not strict and current == roots[0]:
        return
    for target in targets:
        path = (cwd / target).resolve()
        owner = max((root for root in roots if path.is_relative_to(root)), key=lambda p: len(p.parts), default=None)
        if owner != current and (strict or owner is not None):
            raise ValueError("Write outside the current worktree. Use a path in the active checkout.")


if __name__ == "__main__":
    try:
        check(sys.argv[1], sys.argv[2:], strict=False)
    except (ValueError, OSError, RuntimeError):
        sys.exit("Cannot verify this write inside the current worktree.")
