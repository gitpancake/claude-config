#!/usr/bin/env bash
set -euo pipefail
tool=$(cd "$(dirname "$0")/../scripts" && pwd)/github-preflight.py
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" GIT_CONFIG_NOSYSTEM=1
cd "$tmp"
git init -qb topic
git -c user.name=Fixture -c user.email=test@example.invalid commit -qm fixture --allow-empty
git remote add origin git@github.com:example/project.git
cat > gh <<'STUB'
#!/bin/sh
case "$*" in
  "api --hostname github.com user --jq .login") echo "${ACTOR-example}" ;;
  "repo view github.com/example/project --json nameWithOwner,visibility,viewerPermission")
    if [ -n "$FAIL" ]; then echo private-marker >&2; exit 1; fi
    printf '{"nameWithOwner":"%s","visibility":"%s","viewerPermission":"%s"}\n' \
      "${REPO-example/project}" "${VIS-PUBLIC}" "${ROLE-ADMIN}" ;;
  *) exit 99 ;;
esac
STUB
chmod +x gh
export PATH="$tmp:$PATH"
check() { python3 "$tool" example/project; }
reject() {
  if check >out 2>&1; then echo 'Unexpected success' >&2; exit 1; fi
  if grep -q private-marker out; then exit 1; fi
}
check | jq -e --arg head "$(git rev-parse HEAD)" '.accountIsOwner and .branch=="topic" and .head==$head' >/dev/null
ACTOR=collaborator ROLE=WRITE VIS=PRIVATE check | jq -e '.accountIsOwner == false and .visibility=="PRIVATE"' >/dev/null
ACTOR='' reject
REPO=example/renamed reject
ROLE=READ reject
VIS=unknown reject
FAIL=yes reject
git remote set-url --push origin https://github.com/example/other.git
reject
git remote set-url --push --add origin https://github.com/example/project.git
reject
git config --unset-all remote.origin.pushurl
git remote set-url origin https://private-marker@github.com/example/project.git
reject
git remote set-url origin https://github.com/example/project.git
check >/dev/null
echo 'GitHub preflight passed'
