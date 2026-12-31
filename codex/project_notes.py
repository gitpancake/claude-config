"""Locate one explicitly selected project note without reading its contents."""
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from agent_paths import CONFIG


def project_note():
    binding = subprocess.run(
        ["git", "config", "--local", "--no-includes", "--null", "--get-all", "codex.projectNotes"],
        capture_output=True,
    )
    if binding.returncode == 1 and not binding.stdout:
        raise SystemExit("No project notes selected.")
    # Require one literal name. Multiple values and paths are ambiguous.
    match = re.fullmatch(rb"([a-z0-9][a-z0-9_-]{0,63})\x00", binding.stdout)
    if binding.returncode or not match:
        raise SystemExit("Check the local repository and codex.projectNotes binding.")
    local = CONFIG / "local"
    directory = local / "project-notes"
    note = directory / (match[1].decode("ascii") + ".md")
    if any(path.is_symlink() for path in (local, directory, note)) or not note.is_file():
        raise SystemExit("Expected a local project note without symlinks.")
    return note


if __name__ == "__main__":
    print(project_note())
