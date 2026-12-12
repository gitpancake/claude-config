#!/usr/bin/env bash

set -u

root="$(cd "$(dirname "$0")/.." && pwd)"
launcher="$root/bin/claude-lane"
laneSettings="$root/lane-settings.json"
failures=0

fail() {
  failures=$((failures + 1))
  printf 'FAIL %s\n' "$1"
}

if grep -qE '^[[:space:]]*(export[[:space:]]+)?CLAUDE_CODE_DISABLE_BUNDLED_SKILLS=' "$launcher"; then
  fail "bin/claude-lane sets CLAUDE_CODE_DISABLE_BUNDLED_SKILLS, which removes the bundled code-review skill"
fi

for skill in code-review simplify; do
  override=$(jq -r --arg skill "$skill" '.skillOverrides[$skill] // empty' "$laneSettings")
  if [[ -n "$override" && "$override" != "on" ]]; then
    fail "lane-settings.json sets skillOverrides.$skill to \"$override\""
  fi
done

if ((failures > 0)); then
  exit 1
fi
echo "ok lane-code-review"
