#!/bin/bash
source "$(dirname "${BASH_SOURCE[0]}")/agent-paths.sh" || exit 2
# Prunes Claude plan files older than 2 days from ~/.claude/plans/.

LOG="$agent_state/logs/plan-prune.log"

prune() {
  local dir="$1"
  local count
  count=$(find "$dir" -name "*.md" -mtime +2 2>/dev/null | wc -l | tr -d ' ')
  find "$dir" -name "*.md" -mtime +2 -delete 2>/dev/null
  echo "$count files pruned from $dir"
}

{
  date "+%Y-%m-%d %H:%M:%S plan-prune start"
  prune "$agent_state/plans"
  date "+%Y-%m-%d %H:%M:%S plan-prune complete"
} | tee -a "$LOG"
