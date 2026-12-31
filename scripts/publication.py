"""Client-independent publication evidence. No entry point grants permission."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def verified_destination(repo, preflight, branch, head):
    if not preflight:
        raise SystemExit("Run GitHub preflight separately and supply its output.")
    saved = json.loads(preflight.read_bytes())
    current = json.loads(subprocess.check_output([
        sys.executable, "-B", str(Path(__file__).with_name("github-preflight.py")), repo]))
    if saved != current or current["branch"] != branch or current["head"] != head:
        raise SystemExit("Preflight changed. Stop and verify the destination again.")
    return current


def context(args, repo, branch, git):
    if not args.title or not args.title.strip() or not args.body or not args.scan:
        raise SystemExit("Supply the exact PR title, body and trusted privacy scanner.")
    body = args.body.read_bytes().decode()
    template = Path(".github/PULL_REQUEST_TEMPLATE.md")
    if template.is_file():
        for line in template.read_text().splitlines():
            if line.startswith("#") and line not in body.splitlines():
                raise SystemExit("Missing PR template heading.")
    if not body.strip() or (args.ticket and body.rstrip().splitlines()[-1] != "Closes " + args.ticket):
        raise SystemExit("Check the PR body and closing ticket reference.")
    destination = verified_destination(repo, args.preflight, branch, args.head)
    outgoing = args.base_sha + ".." + args.head
    commits = git("rev-list", "--reverse", outgoing).splitlines()
    if not commits or git("replace", "-l").strip() or git("rev-parse", "--is-shallow-repository").strip() != "false":
        raise SystemExit("Require complete, unmodified outgoing history.")
    metadata = git("log", "--reverse", "--no-show-signature", "--format=raw", "-z", outgoing, "--")
    return dict(metadata=metadata.rstrip("\0").split("\0"), repo=repo, destination=destination, base=args.base_sha, baseBranch=args.base,
                head=args.head, branch=branch, commits=commits, title=args.title, body=body,
                ticket=args.ticket, check=args.check, scan=args.scan)


def remote(plan, git):
    base = "refs/heads/" + plan["baseBranch"]
    topic = "refs/heads/" + plan["branch"]
    refs = git("ls-remote", "--refs", "origin", base, topic).splitlines()
    heads = {ref: sha for sha, ref in (line.split() for line in refs)}
    if heads.get(base) != plan["base"] or len(heads) != len(refs):
        raise SystemExit("Upstream changed. Refresh and repeat review.")
    prs = json.loads(subprocess.check_output([
        "gh", "pr", "list", "--repo", "github.com/" + plan["repo"], "--head", plan["branch"],
        "--state", "all", "--json", "state,baseRefName,headRefName,headRefOid,isCrossRepository,url,title,body",
    ]))
    if prs == []:
        return dict(head=heads.get(topic), url=None)
    if not isinstance(prs, list) or len(prs) != 1 or topic not in heads:
        raise SystemExit("Ambiguous PR. Inspect before shipping.")
    pr = prs[0]
    expected = dict(state="OPEN", baseRefName=plan["baseBranch"], headRefName=plan["branch"],
                    headRefOid=heads[topic], isCrossRepository=False,
                    title=plan["title"], body=plan["body"])
    url = "https://github.com/" + plan["destination"]["nameWithOwner"] + "/pull/"
    if any(pr[k] != v for k, v in expected.items()) or not re.fullmatch(re.escape(url) + "[0-9]+", pr["url"]):
        raise SystemExit("PR changed. Repeat review.")
    return dict(head=heads[topic], url=pr["url"])


def evidence(plan, report, initial):
    return dict(publication=digest(plan), review=digest(report), checks="passed",
                privacy="passed", initial=initial)


def prepare(plan, report, initial, path, refresh):
    subprocess.run(plan["check"], check=True, stdout=sys.stderr)
    subprocess.run([plan["scan"]], check=True, input=json.dumps(plan).encode(),
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if refresh() != initial:
        raise SystemExit("Remote changed during checks.")
    record = evidence(plan, report, initial)
    with path.open("x") as output:
        json.dump(record, output)
    return digest(record)


def authorized(plan, report, path, approved):
    record = json.loads(path.read_bytes())
    if record != evidence(plan, report, record["initial"]) or digest(record) != approved:
        raise SystemExit("Missing approval or changed publication evidence.")
    return record["initial"]


def publish(plan, initial, refresh, git):
    current = refresh()
    head = plan["head"]
    if initial["url"] and current["url"] != initial["url"]:
        raise SystemExit("Approved PR changed or closed.")
    if current["head"] != head:
        if current != initial:
            raise SystemExit("Remote topic changed.")
        if current["head"]:
            git("merge-base", "--is-ancestor", current["head"], head)
        ref = "refs/heads/" + plan["branch"]
        lease = "--force-with-lease=" + ref + ":" + (current["head"] or "")
        subprocess.run(["git", "push", "--no-follow-tags", lease, "origin", head + ":" + ref], check=True)
        current = refresh()
        if current["head"] != head or current["url"] != initial["url"]:
            raise SystemExit("Verify the pushed branch and PR.")
    if current["url"]:
        return current["url"]
    url = subprocess.check_output([
        "gh", "pr", "create", "--repo", "github.com/" + plan["repo"], "--head", plan["branch"],
        "--base", plan["baseBranch"], "--title", plan["title"], "--body-file", "-",
    ], input=plan["body"].encode()).decode().strip()
    if refresh() != dict(head=head, url=url):
        raise SystemExit("Verify the created PR before updating the issue.")
    return url
