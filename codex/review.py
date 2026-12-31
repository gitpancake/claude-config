"""Prepare a read-only Codex review or check a local reviewer's evidence."""
import argparse
import json
import os
import re
import subprocess
import sys
from functools import lru_cache
from pathlib import PurePosixPath


def git(*args):
    return subprocess.check_output(["git", *args], stderr=subprocess.DEVNULL,
                                   env=dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_OPTIONAL_LOCKS="0")
                                   ).decode(errors="surrogateescape")


def pin(ref):
    return git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}").strip()


def diff(start, head, *args):
    return git("diff", "--no-ext-diff", "--no-textconv", "--no-renames", *args, start, head, "--")


def scopes(paths, revision):
    if not paths:
        return {}
    # Query only candidate policy files, even in a large monorepo.
    parents = {parent for path in paths for parent in PurePosixPath(path).parents}
    names = [str(parent / name) for parent in parents
             for name in ("AGENTS.override.md", "AGENTS.md", "CLAUDE.md")]
    available = set()
    for i in range(0, len(names), 64):
        available.update(git("ls-tree", "-z", "--name-only", "--full-tree",
                             revision, "--", *names[i:i + 64]).split("\0"))
    result = {}
    for path in paths:
        rules = []
        for parent in reversed(PurePosixPath(path).parents):
            override = str(parent / "AGENTS.override.md")
            for name in (override if override in available else str(parent / "AGENTS.md"),
                         str(parent / "CLAUDE.md")):
                if name in available:
                    rules.append(name)
        result[path] = rules
    return result


def checked_candidates(report, pins):
    if report["status"] != "complete" or any(report[k] != v for k, v in pins.items()):
        raise ValueError("Missing or stale review")
    if not isinstance(report["candidates"], list):
        raise ValueError("Missing candidates")

    return report["candidates"]


def validate(report, pins, start, files, deleted):
    @lru_cache(None)
    def hunks(path, removed):
        patch = git("diff", "--no-ext-diff", "--no-textconv", "--no-renames", "-U0",
                    start, pins["head"], "--", ":(literal)" + path)
        side = 0 if removed else 2
        matches = re.findall(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", patch, re.M)
        return [range(int(h[side]), int(h[side]) + int(h[side + 1] or 1)) for h in matches]

    unique = {}
    for item in checked_candidates(report, pins):
        fields = ("file", "cause", "consequence", "confidence", "evidence")
        if not all(isinstance(item[k], str) and item[k].strip() for k in fields):
            raise ValueError("Missing evidence")
        path, line = item["file"], item["line"]
        if type(line) is not int or item["confidence"] not in ("high", "medium", "low"):
            raise ValueError("Malformed candidate")
        removed = path in deleted or item.get("removed", False)
        if type(removed) is not bool:
            raise ValueError("Invalid side")
        if item["confidence"] != "high" or path not in files:
            continue
        if not any(line in h for h in hunks(path, removed)):
            continue
        if "rule" in item:
            rule = item["rule"]
            revision = start if path in deleted else pins["head"]
            if rule not in files[path] or item["evidence"] not in git("show", revision + ":" + rule):
                continue
        unique.setdefault((path, item["cause"]), item)
    return sorted(unique.values(), key=lambda entry: (entry["file"], entry["line"], entry["cause"]))


def review(args):
    if git("rev-parse", "--show-prefix").strip():
        raise ValueError("Run from the repository root")
    pins = dict(base=pin(args.base), head=pin(args.head))
    if args.publication is not None:
        if not re.fullmatch("[0-9a-f]{64}", args.publication):
            raise ValueError("Invalid publication digest")
        pins["publication"] = args.publication
    reviewed = args.publication is None and args.reviewed == [pins["base"], pins["head"]]
    if args.state in ("closed", "draft", "trivial") or reviewed:
        return dict(pins, status="skipped", reason=args.state if args.state != "open" else "reviewed")
    start = git("merge-base", pins["base"], pins["head"]).strip()
    paths = set(diff(start, pins["head"], "--name-only", "-z").split("\0")) - {""}
    if not paths:
        return dict(pins, status="skipped", reason="empty")
    deleted = set(diff(start, pins["head"], "--name-only", "-z", "--diff-filter=D").split("\0")) - {""}
    files = scopes(paths - deleted, pins["head"]) | scopes(deleted, start)
    if args.report:
        findings = validate(json.load(sys.stdin), pins, start, files, deleted)
        return dict(pins, status="complete", findings=findings)
    return dict(pins, status="ready", start=start, files=files, deleted=sorted(deleted))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("head", nargs="?", default="HEAD")
    parser.add_argument("--state", choices=["open", "draft", "closed", "trivial"], default="open")
    parser.add_argument("--reviewed", nargs=2, metavar=("BASE_SHA", "HEAD_SHA"))
    parser.add_argument("--publication", help="digest of the planned publication")
    parser.add_argument("--report", action="store_true", help="check JSON from stdin")
    try:
        print(json.dumps(review(parser.parse_args()), sort_keys=True, indent=2))
    except (subprocess.CalledProcessError, KeyError, ValueError, TypeError, OSError):
        print(json.dumps({"status": "incomplete"}))
        sys.exit(2)
