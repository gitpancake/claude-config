"""Check a reviewed branch. Prepare evidence separately before authorized publication."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

from review import checked_candidates, git, pin

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import publication


def snapshot(args):
    branch = git("branch", "--show-current").strip()
    if not branch or branch in ("main", "master", args.base):
        raise SystemExit("Use a topic branch.")
    if git("rev-parse", "--show-prefix").strip() or git("status", "--porcelain"):
        raise SystemExit("Run at the root of a clean checkout.")
    if pin("HEAD") != args.head or pin("refs/remotes/origin/" + args.base) != args.base_sha:
        raise SystemExit("Snapshot changed. Recheck the full branch and repeat review.")
    return branch


def transition(ticket):
    bridge = [sys.executable, "-B", str(SCRIPTS / "linear-brief.py")]
    issues = subprocess.check_output([*bridge, "list", "--all"], text=True)
    states = [line.split("\t")[1] for line in issues.splitlines() if line.startswith(ticket + "\t")]
    if states == ["In Review"]:
        return
    if states != ["In Progress"]:
        raise SystemExit("Verify the linked issue and its current state.")
    subprocess.run([*bridge, "state", ticket, "in-review"], check=True)


def ship(args):
    branch = snapshot(args)
    if not git("diff", "--name-only", args.base_sha + "..." + args.head, "--"):
        raise SystemExit("No branch changes to ship.")
    if args.ticket and not re.fullmatch(r"[A-Za-z]+-\d+", args.ticket):
        raise SystemExit("Expected TEAM-N.")
    repo = args.plan or args.prepare or args.publish
    if repo is None:
        subprocess.run(args.check, check=True)
        snapshot(args)
        print("Checks passed. Stopped before publication.")
        return
    plan = publication.context(args, repo, branch, git)
    key = publication.digest(plan)
    if args.plan:
        print(key)
        return
    if not args.evidence:
        raise SystemExit("Supply an evidence path.")
    report = json.load(sys.stdin)
    pins = dict(base=args.base_sha, head=args.head, publication=key)
    if checked_candidates(report, pins):
        raise SystemExit("Review has candidates. Stop for discussion.")

    def refresh():
        if publication.context(args, repo, snapshot(args), git) != plan:
            raise SystemExit("Publication inputs changed.")
        return publication.remote(plan, git)

    if args.prepare:
        initial = publication.remote(plan, git)
        print(publication.prepare(plan, report, initial, args.evidence, refresh))
        return
    initial = publication.authorized(plan, report, args.evidence, args.approved)
    url = publication.publish(plan, initial, refresh, git)
    print(url, flush=True)
    if args.ticket:
        transition(args.ticket)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, help="actual origin branch name")
    parser.add_argument("--base-sha", required=True)
    parser.add_argument("--head", required=True)
    stage = parser.add_mutually_exclusive_group()
    for name in ("--plan", "--prepare", "--publish"):
        stage.add_argument(name, metavar="OWNER/REPO")
    parser.add_argument("--preflight", type=Path)
    parser.add_argument("--scan")
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--approved")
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
