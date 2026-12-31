"""Check a reviewed branch. Publication requires explicit --publish OWNER/REPO."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

from review import checked_candidates, git, pin

BRIDGE = Path(__file__).resolve().parents[1] / "scripts/linear-brief.py"


def snapshot(args):
    branch = git("branch", "--show-current").strip()
    if not branch or branch in ("main", "master", args.base):
        raise SystemExit("Use a topic branch.")
    if git("rev-parse", "--show-prefix").strip() or git("status", "--porcelain"):
        raise SystemExit("Run at the root of a clean checkout.")
    if pin("HEAD") != args.head or pin("refs/remotes/origin/" + args.base) != args.base_sha:
        raise SystemExit("Snapshot changed. Recheck the full branch and repeat review.")
    return branch


def preflight(args, branch):
    repo = args.publish
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise SystemExit("Expected OWNER/REPO.")
    urls = git("remote", "get-url", "--push", "--all", "origin").splitlines()
    if len(urls) != 1 or git("remote", "get-url", "origin").strip() != urls[0]:
        raise SystemExit("Expected one matching origin for fetch and push.")
    if urls[0].removesuffix(".git") not in (
            "git@github.com:" + repo, "https://github.com/" + repo, "ssh://git@github.com/" + repo):
        raise SystemExit("Verify the origin push destination before shipping.")
    prs = json.loads(subprocess.check_output([
        "gh", "pr", "list", "--repo", "github.com/" + repo, "--head", branch, "--state", "open",
        "--json", "baseRefName,headRefName,isCrossRepository,url",
    ]))
    if prs:
        if (len(prs) != 1 or prs[0]["isCrossRepository"] or prs[0]["headRefName"] != branch
                or prs[0]["baseRefName"] != args.base):
            raise SystemExit("Ambiguous PR or changed base. Inspect the PR before shipping.")
        return prs[0]["url"], None
    if not args.title or not args.body:
        raise SystemExit("Supply the approved title and body for a new PR.")
    body = args.body.read_text().strip()
    template = Path(".github/PULL_REQUEST_TEMPLATE.md")
    if template.is_file():
        for line in template.read_text().splitlines():
            if line.startswith("#") and line not in body.splitlines():
                raise SystemExit("Missing PR template heading.")
    if not body or (args.ticket and body.splitlines()[-1] != "Closes " + args.ticket):
        raise SystemExit("Check the PR body and closing ticket reference.")
    return None, body


def ship(args):
    branch = snapshot(args)
    if not git("diff", "--name-only", args.base_sha + "..." + args.head, "--"):
        raise SystemExit("No branch changes to ship.")
    if args.ticket and not re.fullmatch(r"[A-Za-z]+-\d+", args.ticket):
        raise SystemExit("Expected TEAM-N.")
    if args.publish:
        # The caller supplies the raw native review on stdin. Keep all candidates
        # visible for discussion, including those filtered by evidence checks.
        if checked_candidates(json.load(sys.stdin), dict(base=args.base_sha, head=args.head)):
            raise SystemExit("Review has candidates. Stop for discussion.")
    subprocess.run(args.check, check=True)
    if not args.publish:
        snapshot(args)
        print("Checks passed. Stopped before publication.")
        return
    url, body = preflight(args, branch)
    upstream = git("ls-remote", "--exit-code", "origin", "refs/heads/" + args.base).split()
    if upstream != [args.base_sha, "refs/heads/" + args.base] or snapshot(args) != branch:
        raise SystemExit("Branch or upstream changed. Refresh and repeat review.")
    subprocess.run(["git", "push", "origin", args.head + ":refs/heads/" + branch], check=True)
    if not url:
        url = subprocess.check_output([
            "gh", "pr", "create", "--repo", "github.com/" + args.publish, "--head", branch,
            "--base", args.base, "--title", args.title, "--body-file", "-",
        ], text=True, input=body).strip()
    print(url, flush=True)
    if args.ticket:
        result = subprocess.run([sys.executable, str(BRIDGE), "state", args.ticket, "in-review"])
        if result.returncode:
            raise SystemExit("PR exists. Verify its state and retry only the Linear transition.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, help="actual origin branch name")
    parser.add_argument("--base-sha", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--publish", metavar="OWNER/REPO")
    parser.add_argument("--ticket")
    parser.add_argument("--title")
    parser.add_argument("--body", type=Path)
    parser.add_argument("check", nargs="+", help="repository check command after --")
    try:
        ship(parser.parse_args())
    except (ValueError, KeyError, TypeError):
        raise SystemExit("Invalid review or PR response. Check pins and evidence before retrying.")
    except (subprocess.CalledProcessError, OSError):
        raise SystemExit("Shipping stopped. Verify checks, remote branch and PR before retrying.")


if __name__ == "__main__":
    main()
