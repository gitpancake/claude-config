#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/agent-paths.sh" || exit 2
set -euo pipefail

ENV_FILE="${CLAUDE_ENV_FILE:-$agent_config/.env}"
PUBLISH_WAIT_SECONDS=90

usage() {
  cat >&2 <<'USAGE'
usage: pypi-publish.sh token-var   <project> [--test-index]
       pypi-publish.sh which-token <project> [--test-index]
       pypi-publish.sh check  [--repo DIR] [--test-index]
       pypi-publish.sh upload [--repo DIR] [--test-index] [--allow-untagged]
USAGE
  exit 2
}

die() {
  echo "pypi-publish: $*" >&2
  exit 1
}

accountTokenVar() {
  if [[ $1 == test ]]; then echo TESTPYPI_TOKEN; else echo PYPI_TOKEN; fi
}

projectTokenVar() {
  local index=$1 project=$2 suffix
  suffix=$(printf '%s' "$project" | tr '[:lower:]' '[:upper:]' | tr -c 'A-Z0-9' '_')
  printf '%s_%s\n' "$(accountTokenVar "$index")" "$suffix"
}

loadEnvFile() {
  [[ -f $ENV_FILE ]] || return 0
  set -a
  # shellcheck disable=SC1090
  . "$ENV_FILE"
  set +a
}

chosenTokenVar() {
  local index=$1 project=$2 scoped account
  scoped=$(projectTokenVar "$index" "$project")
  account=$(accountTokenVar "$index")
  if [[ -n ${!scoped:-} ]]; then
    echo "$scoped"
    return 0
  fi
  if [[ -n ${!account:-} ]]; then
    echo "$account"
    return 0
  fi
  die "no token for $project. Set $scoped (project-scoped) or $account (whole account) in $ENV_FILE"
}

indexJsonUrl() {
  local index=$1 project=$2 version=$3 host=pypi.org
  [[ $index == test ]] && host=test.pypi.org
  echo "https://$host/pypi/$project/$version/json"
}

isPublished() {
  local code
  code=$(curl -s -o /dev/null -w '%{http_code}' "$(indexJsonUrl "$@")")
  [[ $code == 200 ]]
}

buildDistributions() {
  local repo=$1 dist=$2
  pipx run build --outdir "$dist" "$repo" >&2
  pipx run twine check "$dist"/* >&2
}

wheelField() {
  local dist=$1 field=$2
  unzip -p "$dist"/*.whl '*.dist-info/METADATA' | sed -n "s/^$field: //p" | head -n 1
}

requireReleasedCommit() {
  local repo=$1 version=$2 tag
  [[ -z $(git -C "$repo" status --porcelain) ]] || die "$repo has uncommitted changes"
  tag=$(git -C "$repo" describe --tags --exact-match HEAD 2>/dev/null || true)
  [[ $tag == "v$version" || $tag == "$version" ]] ||
    die "HEAD is not tagged v$version (found '${tag:-no tag}'). Check out the release tag, or pass --allow-untagged"
}

waitUntilPublished() {
  local waited=0
  until isPublished "$@"; do
    ((waited >= PUBLISH_WAIT_SECONDS)) && return 1
    sleep 5
    waited=$((waited + 5))
  done
}

command=${1:-}
[[ -n $command ]] || usage
shift

index=live
repo=.
isUntaggedAllowed=false
positional=()
while (($# > 0)); do
  case $1 in
    --test-index) index=test ;;
    --allow-untagged) isUntaggedAllowed=true ;;
    --repo)
      shift
      repo=${1:-}
      [[ -n $repo ]] || usage
      ;;
    -*) usage ;;
    *) positional+=("$1") ;;
  esac
  shift
done

case $command in
  token-var)
    ((${#positional[@]} == 1)) || usage
    projectTokenVar "$index" "${positional[0]}"
    exit 0
    ;;
  which-token)
    ((${#positional[@]} == 1)) || usage
    loadEnvFile
    chosenTokenVar "$index" "${positional[0]}"
    exit 0
    ;;
  check | upload) ;;
  *) usage ;;
esac

loadEnvFile
dist=$(mktemp -d)
trap 'rm -rf "$dist"' EXIT

buildDistributions "$repo" "$dist"
project=$(wheelField "$dist" Name)
version=$(wheelField "$dist" Version)
[[ -n $project && -n $version ]] || die "could not read Name and Version from the built wheel"
tokenVar=$(chosenTokenVar "$index" "$project")

echo "project: $project"
echo "version: $version"
echo "index:   $index"
echo "token:   \$$tokenVar"
echo "files:   $(cd "$dist" && ls | tr '\n' ' ')"

if isPublished "$index" "$project" "$version"; then
  die "$project $version is already on the index. A version cannot be uploaded twice; bump it"
fi

if [[ $command == check ]]; then
  echo "check passed: $project $version is ready to upload"
  exit 0
fi

[[ $isUntaggedAllowed == true ]] || requireReleasedCommit "$repo" "$version"

uploadArgs=()
[[ $index == test ]] && uploadArgs+=(--repository testpypi)
TWINE_USERNAME=__token__ TWINE_PASSWORD=${!tokenVar} TWINE_NON_INTERACTIVE=1 \
  pipx run twine upload ${uploadArgs[@]+"${uploadArgs[@]}"} "$dist"/*

waitUntilPublished "$index" "$project" "$version" ||
  die "upload returned success but $(indexJsonUrl "$index" "$project" "$version") is not live after ${PUBLISH_WAIT_SECONDS}s"
echo "published: $project $version"
