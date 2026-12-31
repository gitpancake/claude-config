"""Repair only the shared wt-lanes log helper. Preview unless --apply is set."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile


def helper(checkout):
    listing = subprocess.check_output(
        ["git", "-C", checkout, "worktree", "list", "--porcelain", "-z"]
    )
    primary = listing.split(b"\0", 1)[0]
    if not primary.startswith(b"worktree "):
        raise SystemExit("Cannot identify the primary wt-lanes checkout.")
    root = Path(os.fsdecode(primary[len(b"worktree "):])).resolve(strict=True)
    source = root / "share/log-rotate.sh"
    if not source.is_file() or source.resolve() != source:
        raise SystemExit("Expected a regular log helper in the primary checkout.")
    for tool in ("lane-sweeper", "wt-gc"):
        path = root / "bin" / tool
        if 'source "$HOME/.claude/log-rotate.sh"' not in path.read_text():
            raise SystemExit(f"Check the log helper path in {tool} before repair.")
    return source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path, help="trusted wt-lanes checkout")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    source = helper(args.checkout)
    # Both maintenance commands use this fixed path, even with custom agent roots.
    link = Path.home() / ".claude/log-rotate.sh"
    if not link.is_symlink():
        raise SystemExit("No existing helper link. Use the wt-lanes installer for a new setup.")
    old = link.readlink()
    if (link.parent / old).resolve() == source:
        print("No changes")
        return
    if link.exists() or old.parts[-2:] != ("share", "log-rotate.sh"):
        raise SystemExit("Preserving an existing or unrelated log helper.")
    print(f"Repair {link} -> {source}")
    if args.apply:
        with tempfile.TemporaryDirectory(dir=link.parent) as tmp:
            replacement = Path(tmp) / link.name
            replacement.symlink_to(source)
            if not link.is_symlink() or link.readlink() != old:
                raise SystemExit("Helper changed during repair.")
            os.replace(replacement, link)


if __name__ == "__main__":
    main()
