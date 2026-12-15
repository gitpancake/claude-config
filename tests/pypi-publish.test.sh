#!/usr/bin/env bash

set -u

root="$(cd "$(dirname "$0")/.." && pwd)"
publish="$root/scripts/pypi-publish.sh"
failures=0
workdir=$(mktemp -d)
trap 'rm -rf "$workdir"' EXIT

fail() {
  failures=$((failures + 1))
  printf 'FAIL %s\n' "$1"
}

expect() {
  local label=$1 want=$2 got=$3
  [[ "$got" == "$want" ]] || fail "$label: want '$want', got '$got'"
}

withEnv() {
  local envFile=$workdir/env
  printf '%s\n' "$1" > "$envFile"
  shift
  env -u PYPI_TOKEN -u PYPI_TOKEN_MY_PACKAGE -u TESTPYPI_TOKEN -u TESTPYPI_TOKEN_MY_PACKAGE \
    CLAUDE_ENV_FILE="$envFile" "$publish" "$@" 2>&1
}

expect "hyphenated project" "PYPI_TOKEN_MY_PACKAGE" "$("$publish" token-var my-package)"
expect "dots and case" "PYPI_TOKEN_ZOPE_INTERFACE" "$("$publish" token-var Zope.Interface)"
expect "test index" "TESTPYPI_TOKEN_MY_PACKAGE" "$("$publish" token-var my-package --test-index)"

expect "project token wins over the account token" "PYPI_TOKEN_MY_PACKAGE" \
  "$(withEnv $'PYPI_TOKEN=account\nPYPI_TOKEN_MY_PACKAGE=scoped' which-token my-package)"
expect "account token is the fallback" "PYPI_TOKEN" \
  "$(withEnv 'PYPI_TOKEN=account' which-token my-package)"
expect "another project's token is not used" "PYPI_TOKEN" \
  "$(withEnv $'PYPI_TOKEN=account\nPYPI_TOKEN_OTHER=scoped' which-token my-package)"
expect "a live token is not used for the test index" "TESTPYPI_TOKEN_MY_PACKAGE" \
  "$(withEnv $'PYPI_TOKEN_MY_PACKAGE=live\nTESTPYPI_TOKEN_MY_PACKAGE=test' which-token my-package --test-index)"

missing=$(withEnv 'UNRELATED=1' which-token my-package)
[[ $? -ne 0 ]] || fail "which-token must fail when no token is set"
[[ "$missing" == *PYPI_TOKEN_MY_PACKAGE* && "$missing" == *"PYPI_TOKEN "* ]] ||
  fail "the missing-token message must name both variables, got '$missing'"
[[ "$(withEnv 'PYPI_TOKEN_MY_PACKAGE=scoped-secret-value' which-token my-package)" != *scoped-secret-value* ]] ||
  fail "which-token must print the variable name, never the token"

if ((failures > 0)); then
  exit 1
fi
echo "ok pypi-publish"
