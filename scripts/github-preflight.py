#!/usr/bin/env python3
"""Read-only evidence for a GitHub push. Run separately before seeking approval."""
import argparse
import json
import re
import subprocess


def run(*args):
    return subprocess.check_output(args, text=True, stderr=subprocess.DEVNULL).strip()


def verify(repo):
    if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", repo) or repo.split("/")[1] in (".", ".."):
        raise SystemExit("Specify the intended GitHub destination as OWNER/REPO.")
    fetch = run("git", "remote", "get-url", "--all", "origin").splitlines()
    push = run("git", "remote", "get-url", "--push", "--all", "origin").splitlines()
    if len(push) != 1 or fetch != push:
        raise SystemExit("Expected one matching origin for fetch and push.")
    prefixes = ("https://github.com/", "git@github.com:", "ssh://git@github.com/")
    if not any(push[0].lower() in (p + repo.lower(), p + repo.lower() + ".git") for p in prefixes):
        raise SystemExit("Origin does not match the intended GitHub destination.")
    actor = run("gh", "api", "--hostname", "github.com", "user", "--jq", ".login")
    info = json.loads(run("gh", "repo", "view", "github.com/" + repo,
                          "--json", "nameWithOwner,visibility,viewerPermission"))
    if not re.fullmatch(r"[A-Za-z0-9-]+", actor):
        raise SystemExit("Could not verify the signed-in GitHub account.")
    if not isinstance(info, dict) or str(info.get("nameWithOwner")).lower() != repo.lower():
        raise SystemExit("GitHub returned a different repository. Check for a rename or transfer.")
    if info.get("visibility") not in ("PUBLIC", "PRIVATE", "INTERNAL"):
        raise SystemExit("Could not verify repository visibility.")
    if info.get("viewerPermission") not in ("ADMIN", "MAINTAIN", "WRITE"):
        raise SystemExit("GitHub did not confirm write access for the signed-in account.")
    branch = run("git", "branch", "--show-current")
    head = run("git", "rev-parse", "--verify", "HEAD")
    if not branch:
        raise SystemExit("Select a branch before requesting push approval.")
    print(json.dumps(dict(info, account=actor, accountIsOwner=actor.lower() == repo.split("/")[0].lower(),
                          branch=branch, head=head), sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", metavar="OWNER/REPO")
    try:
        verify(parser.parse_args().repo)
    except (OSError, subprocess.CalledProcessError, ValueError):
        raise SystemExit("Could not verify Git or GitHub metadata. Check origin, connectivity and gh authentication.")
