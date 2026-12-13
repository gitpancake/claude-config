#!/usr/bin/env bash
# PreToolUse hook: block the tail-pipe hang recipes before they start.
#
# Why a hook and not prose: ~/.claude/CLAUDE.md (Shell Gotchas) and
# lane-protocol.md ban `cmd | tail -N` on long commands, and lanes keep
# writing it anyway. Permission rules can't match mid-command pipes
# (prefix-only), so this is the mechanical layer.
#
# Denies (not asks — lanes run --dangerously-skip-permissions, a prompt would
# hang them):
#   1. `tail -f` / `tail -F` / `--follow` anywhere — never exits, the Bash tool
#      can only time out on it. Read the file with tail -N in a bounded loop.
#   2. Any backgrounded command piped into tail/head — the exact hang: the
#      background wrapper holds the pipe's write end open, tail never sees EOF.
#   3. Any app-process runner (bun/bunx/node/npx/tsx/npm/pnpm/yarn, tsc,
#      vitest, jest, next) piped into tail/head — tail buffers until EOF, so
#      the lane sees nothing while the app boots, the timeout fires, the
#      command auto-backgrounds, and case 2 takes over.
#   4. A check/build command (bun test, type-check, tsc, vitest, jest, next
#      build) backgrounded at all — lane-protocol.md: checks run plain
#      foreground; big output goes to a file, then grep it.
#
# Fast CLIs (git, gh, ls, grep, jq …) piped into head/tail stay allowed.

set -u
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/_guard.sh"

strip_heredoc_bodies() {
  awk '
    skipUntil != "" { line = $0; sub(/^[ \t]+/, "", line); if (line == skipUntil) skipUntil = ""; next }
    {
      print
      opener = $0
      gsub(/<<</, "", opener)
      if (opener !~ /\(\(/ && match(opener, /<<-?[ \t]*["\x27]?[A-Za-z_][A-Za-z0-9_]*/)) {
        tag = substr(opener, RSTART, RLENGTH)
        sub(/^<<-?[ \t]*["\x27]?/, "", tag)
        skipUntil = tag
      }
    }
  ' <<<"$1"
}

join_continued_lines() {
  awk '
    buffered != "" { $0 = buffered $0 }
    /\\$/ { sub(/\\$/, ""); buffered = $0; next }
    /\|[ \t]*$/ && !/\|\|[ \t]*$/ { buffered = $0 " "; next }
    { buffered = ""; print }
    END { if (buffered != "") print buffered }
  ' <<<"$1"
}

strip_stage_prefix() {
  local stage=$1 previous
  local quote="'"
  local assignment="[A-Za-z_][A-Za-z0-9_]*=(\"[^\"]*\"|$quote[^$quote]*$quote|[^[:space:]]*)[[:space:]]+"
  local wrapper='(if|then|else|elif|do|while|until|!|time|env|nohup|exec|command|builtin|sudo|nice|xargs)[[:space:]]+(-[^[:space:]]+[[:space:]]+)*'
  stage=$(sed -E 's/^[[:space:](){]+//' <<<"$stage")
  while [[ "$stage" != "$previous" ]]; do
    previous=$stage
    stage=$(sed -E "s/^($assignment|$wrapper)//" <<<"$stage")
  done
  printf '%s' "$stage"
}

pipes_app_process_into_tail() {
  local pipeline stage firstWord runnerSeen
  local appRunner='^(bun|bunx|node|npx|tsx|npm|pnpm|yarn|tsc|vitest|jest|next)$'
  while IFS= read -r pipeline; do
    runnerSeen=false
    while IFS= read -r stage; do
      stage=$(strip_stage_prefix "$stage")
      firstWord=${stage%%[[:space:]]*}
      firstWord=${firstWord##*/}
      [[ "$runnerSeen" == "true" && "$firstWord" =~ ^(tail|head)$ ]] && return 0
      [[ "$firstWord" =~ $appRunner ]] && runnerSeen=true
      [[ "$firstWord" =~ ^(bash|sh|zsh|eval)$ && "$stage" =~ [[:space:]\'\"](bun|bunx|node|npx|tsx|npm|pnpm|yarn|tsc|vitest|jest|next)([[:space:]\'\"]|$) ]] && runnerSeen=true
    done < <(tr '|' '\n' <<<"$pipeline")
  done < <(sed -E 's/[0-9]*>&[0-9-]*//g; s/&>/>/g; s/\|&/|/g; s/&&|\|\||;|&/\n/g' <<<"$(join_continued_lines "$(strip_heredoc_bodies "$1")")")
  return 1
}

check_tail_pipe() {
  guard_is_bash || return 0
  local cmd=$GUARD_CMD

  if grep -Eq '(^|[[:space:];&|(])tail([[:space:]]+[^|;&]*)?[[:space:]]+(-[a-zA-Z]*[fF][a-zA-Z]*|--follow)([[:space:]=]|$)' <<<"$cmd"; then
    guard_deny "tail -f never exits, so the Bash tool can only time out on it (~/.claude/CLAUDE.md Shell Gotchas). Read the log with a bounded loop instead: for i in {1..N}; do tail -n 40 <file>; grep -q '<done marker>' <file> && break; sleep 10; done — or just tail -n 40 <file> once per check."
  fi

  local pipesToTail=false
  grep -Eq '\|[[:space:]]*(tail|head)([[:space:]]|$)' <<<"$cmd" && pipesToTail=true

  if [[ "$GUARD_IS_BACKGROUND" == "true" && "$pipesToTail" == "true" ]]; then
    guard_deny "Backgrounded pipe into tail/head hangs after the real command exits (pipe write end stays open, no EOF — Shell Gotchas, ~/.claude/CLAUDE.md). Background the bare command with no trailing pipe and read its output file, or redirect to a file and tail the file in a separate call."
  fi

  if pipes_app_process_into_tail "$cmd"; then
    guard_deny "Never pipe an app process (bun run script, bun test, node, …) into tail/head (Shell Gotchas, ~/.claude/CLAUDE.md): tail buffers until EOF so you see nothing while it runs, the timeout fires, the command auto-backgrounds, and the pipe hangs forever. Run it plain foreground; output too big → cmd > out.log 2>&1, then grep/tail the file in a separate call."
  fi

  local isCheckCmd=false
  grep -Eq 'bun +(run +)?(test|type-check|build)|tsc([[:space:]]|$)|vitest|jest([[:space:]]|$)|next +build' <<<"$cmd" && isCheckCmd=true
  if [[ "$isCheckCmd" == "true" && "$GUARD_IS_BACKGROUND" == "true" ]]; then
    guard_deny "Checks run plain foreground, never run_in_background (lane-protocol.md) — the spawn/poll scaffolding costs more wall-clock than the check itself. Run it as one foreground command."
  fi
}

[[ "${BASH_SOURCE[0]}" == "$0" ]] && guard_main check_tail_pipe
