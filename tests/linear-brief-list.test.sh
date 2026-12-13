#!/usr/bin/env bash

set -u

script="$(cd "$(dirname "$0")/.." && pwd)/scripts/linear-brief.py"
sandbox=$(mktemp -d)
trap 'rm -rf "$sandbox"' EXIT
mkdir -p "$sandbox/.claude/tickets/alpha" "$sandbox/.claude/tickets/beta"
failures=0

output=$(HOME="$sandbox" LINEAR_API_KEY=x LINEAR_TEAM_KEY=T TICKETS_DIR= python3 "$script" list --project gamma 2>&1)
if [[ $output == *"no tickets folder 'gamma'"* && $output == *alpha* && $output == *beta* ]]; then
  echo "ok - unknown project lists known folders"
else
  echo "not ok - unknown project: $output"
  failures=$((failures + 1))
fi

output=$(HOME="$sandbox" LINEAR_API_KEY=x LINEAR_TEAM_KEY=T TICKETS_DIR= python3 "$script" list --project .. 2>&1)
if [[ $output == *"no tickets folder '..'"* ]]; then
  echo "ok - path-like project name is rejected"
else
  echo "not ok - traversal: $output"
  failures=$((failures + 1))
fi

output=$(HOME="$sandbox" LINEAR_API_KEY=x LINEAR_TEAM_KEY=T TICKETS_DIR= python3 "$script" list 2>&1)
if [[ $output == *"not project-scoped"* ]]; then
  echo "ok - bare list still needs a project-scoped TICKETS_DIR"
else
  echo "not ok - bare list: $output"
  failures=$((failures + 1))
fi

exit "$failures"
