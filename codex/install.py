#!/usr/bin/env python3
"""Plan by default. Only manage entries recorded by this installation."""
import argparse
import json
import os
import shlex
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = Path.home()
CODEX = Path(os.environ.get("CODEX_HOME") or HOME / ".codex")
SKILLS = HOME / ".agents/skills"
RECEIPT = CODEX / "workflow-install.json"
OPTIONAL = {
    "cohere": "Cohere",
    "briefs": "interactive scope and pickup",
    "shipping": "interactive shipping and feedback",
    "integrations": "on-demand service guides and read checks",
    "workflows": "interactive workflow procedures and specialist roles",
}


def read(path):
    if path.is_symlink():
        raise SystemExit(f"Refusing to replace symlink {path}")
    return path.read_bytes().decode() if path.exists() else ""


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    if text is None:
        path.unlink(missing_ok=True)
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(text.encode())
    try:
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def plan(remove, selected):
    old = json.loads(read(RECEIPT) or "{}")
    if old and old.get("root") != str(ROOT):
        raise SystemExit("Uninstall from the original checkout before switching sources.")
    if remove and not old:
        return []
    changes = []
    receipt = {"root": str(ROOT), "links": dict(old.get("links", {}))}
    for name in sorted(set(selected) | set(receipt["links"])):
        if name != "tdd" and name not in OPTIONAL:
            raise SystemExit("Unexpected skill in receipt")
        source = (ROOT if name in ("tdd", "cohere") else ROOT / "codex") / "skills" / name
        link = SKILLS / name
        if not remove and not (source / "SKILL.md").is_file():
            raise SystemExit(f"Missing skill {name}")
        owned = receipt["links"].get(name) == str(source)
        if link.is_symlink() or link.exists():
            if not owned or not link.is_symlink() or link.readlink() != source:
                if remove:
                    print(f"Preserving unowned skill {name}")
                    continue
                raise SystemExit(f"Skill conflict at {link}")
            if remove:
                changes.append((link, None))
        elif not remove:
            receipt["links"][name] = str(source)
            changes.append((link, source))

    agents = CODEX / "AGENTS.md"
    text = read(agents)
    previous = old.get("instructions", "")
    if previous and text.count(previous) != 1:
        raise SystemExit("Managed AGENTS.md section was edited. Preserving local changes.")
    if not previous and "<!-- shared-workflow -->" in text:
        raise SystemExit("Unowned workflow section in AGENTS.md")
    body = (ROOT / "docs/shared-workflow.md").read_text().rstrip()
    block = "<!-- shared-workflow -->\n" + body + "\n<!-- /shared-workflow -->\n"
    receipt["instructions"] = block
    receipt["agents_existed"] = old.get("agents_existed", agents.exists())
    new = text.replace(previous, "" if remove else block, 1) if previous else block + text
    if new != text:
        changes.append((agents, new if new or receipt["agents_existed"] else None))

    path = CODEX / "hooks.json"
    raw = read(path)
    data = json.loads(raw) if path.exists() else {}
    receipt["hooks_existed"] = old.get("hooks_existed", path.exists())
    receipt["had_hooks"] = old.get("had_hooks", "hooks" in data)
    groups = data.setdefault("hooks", {})
    receipt["had_pre"] = old.get("had_pre", "PreToolUse" in groups)
    pre = groups.setdefault("PreToolUse", [])
    entry = {"matcher": "^(Bash|apply_patch|Edit|Write|MultiEdit|NotebookEdit)$",
             "hooks": [{"type": "command", "command": shlex.join(["python3", "-B", str(ROOT / "codex/guard.py")])}]}
    prior = old.get("hook")
    if prior:
        if pre.count(prior) != 1:
            raise SystemExit("Managed hook changed. Preserving local hooks.")
        if remove:
            pre.remove(prior)
        else:
            pre[pre.index(prior)] = entry
    elif any("codex/guard.py" in json.dumps(group) for group in pre):
        raise SystemExit("Unowned workflow guard already registered")
    else:
        pre.append(entry)
    receipt["hook"] = entry
    if remove and not pre and not receipt["had_pre"]:
        del groups["PreToolUse"]
    if remove and not groups and not receipt["had_hooks"]:
        del data["hooks"]
    if data != json.loads(raw or "{}"):
        value = json.dumps(data, indent=2) + "\n" if data or receipt["hooks_existed"] else None
        changes.append((path, value))
    if remove or receipt != old:
        changes.append((RECEIPT, None if remove else json.dumps(receipt, indent=2) + "\n"))
    return changes


def apply(changes):
    # Restore the exact pre-install text and links if a later filesystem operation fails.
    undo = []
    try:
        for path, value in changes:
            if isinstance(value, Path):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.symlink_to(value)
                undo.append((path, None))
            elif path.is_symlink() and value is None:
                target = path.readlink()
                path.unlink()
                undo.append((path, target))
            else:
                previous = read(path) if path.exists() else None
                write(path, value)
                undo.append((path, previous))
    except (OSError, SystemExit):
        for path, value in reversed(undo):
            if isinstance(value, Path):
                path.symlink_to(value)
            else:
                write(path, value)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["preview", "install", "uninstall"], nargs="?", default="preview")
    for name, description in OPTIONAL.items():
        parser.add_argument("--" + name, action="store_true", help="include " + description)
    args = parser.parse_args()
    os.umask(0o077)
    if not CODEX.is_absolute():
        raise SystemExit("CODEX_HOME must be absolute")
    # Validate the same roots as Claude before planning writes. A missing
    # optional root must not prevent removal of the Codex installation.
    if args.action != "uninstall":
        check = subprocess.run(["bash", ROOT / "scripts/agent-paths.sh", "--print0"],
                               stdout=subprocess.DEVNULL)
        if check.returncode:
            raise SystemExit(check.returncode)
    selected = ["tdd"] + [name for name in OPTIONAL if getattr(args, name)]
    changes = plan(args.action == "uninstall", selected)
    for path, value in changes:
        print("remove" if value is None else "link" if isinstance(value, Path) else "write", path)
    if args.action != "preview":
        apply(changes)
    if not changes:
        print("No changes")


if __name__ == "__main__":
    main()
