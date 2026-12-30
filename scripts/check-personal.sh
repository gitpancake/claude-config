#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/agent-paths.sh" || exit 2
set -euo pipefail

REPO_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
PATTERNS_FILE="${PERSONAL_PATTERNS:-$agent_config/local/personal-patterns}"
HOME_PATH_PATTERN='/(Users|home)/[a-z0-9_.-]+/'
SECRET_PATTERN='(sk-[A-Za-z0-9_-]{20,}|lin_api_[A-Za-z0-9]{10,}|pcsk_[A-Za-z0-9_]{10,}|fw_[A-Za-z0-9]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|pypi-[A-Za-z0-9_-]{50,})'

cd "$REPO_DIR"
hits=""

appendHits() {
  local label=$1 found=$2
  [[ -n "$found" ]] || return 0
  hits+="== $label"$'\n'"$found"$'\n'
}

trackedFiles() { git ls-files -z; }
trackedFilesExceptLicense() { git ls-files -z -- . ':!LICENSE'; }

appendHits "absolute home paths" "$(trackedFiles | xargs -0 grep -InE "$HOME_PATH_PATTERN" 2>/dev/null || true)"
appendHits "things shaped like secrets" "$(trackedFiles | xargs -0 grep -InE "$SECRET_PATTERN" 2>/dev/null || true)"

if [[ -f "$PATTERNS_FILE" ]]; then
  activePatterns=$(mktemp)
  grep -vE '^[[:space:]]*(#|$)' "$PATTERNS_FILE" > "$activePatterns" || true
  if [[ -s "$activePatterns" ]]; then
    appendHits "your personal patterns ($PATTERNS_FILE)" "$(trackedFilesExceptLicense | xargs -0 grep -InEi -f "$activePatterns" 2>/dev/null || true)"
  fi
  rm -f "$activePatterns"
fi

if [[ -n "$hits" ]]; then
  printf '%s' "$hits" >&2
  echo "check-personal: private details found in tracked files. Move them to ~/.claude/.env or ~/.claude/local/." >&2
  exit 1
fi
echo "check-personal: clean"
