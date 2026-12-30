#!/usr/bin/env bash
# PreToolUse hook: block the wt-lane "cwd→main" write leak.
#
# Claude allows scratch paths outside the repository from a linked worktree.
# Codex passes strict=True to the same policy for patch operations.

set -u
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/_guard.sh"

check_worktree_write() {
  case "$GUARD_TOOL" in
    Edit|Write|NotebookEdit|MultiEdit) ;;
    *) return 0 ;;
  esac
  [[ -n "$GUARD_FILE_PATH" ]] || guard_block "Missing write target."

  local policy
  policy="$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/worktree_policy.py"
  python3 -B "$policy" "$GUARD_CWD" "$GUARD_FILE_PATH" 2>/dev/null ||
    guard_block "Worktree write blocked. Check the target against the current checkout."
}

[[ "${BASH_SOURCE[0]}" == "$0" ]] && guard_main check_worktree_write
