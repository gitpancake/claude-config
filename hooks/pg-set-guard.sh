#!/usr/bin/env bash
# PreToolUse hook: deny session-level SET through psql.
#
# Why: a pooler in transaction mode (PgBouncer, Neon's pooled endpoint) never
# resets session state. A session-level `SET` on a pooled URL stays on every
# backend the command touched, and the pool then hands those backends to the
# live app. `SET default_transaction_read_only=on` makes the app's writes fail.
#
# Denies (not asks — lanes run --dangerously-skip-permissions):
#   - `SET x = ...` / `SET x TO ...` / `SET SESSION x ...` in a psql command
#     (inline -c, heredoc, or a referenced .sql file)
#   - `ALTER ROLE|USER|DATABASE ... SET ...`
#   - `set_config(..., false)` (session scope)
#   - `PGOPTIONS=` on a psql invocation (startup-packet session settings)
#
# Allowed: `SET LOCAL` (transaction-scoped, safe under transaction pooling),
# psql client `\set`, bash `set -a`/`set -u`, and a command whose URL names a
# literal non-pooler Neon host (a direct connection owns its own backend).

set -u
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/_guard.sh"

check_pg_set() {
  guard_is_bash || return 0
  local cmd=$GUARD_CMD
  grep -Eq '(^|[[:space:];&|(])(psql|pgcli)([[:space:]]|$)' <<<"$cmd" || return 0

  local reason="Session-level SET is denied through psql (under transaction pooling a session setting leaks to the backends the live app is handed next). Use plain SELECTs. A read-only role is read-only at the role level and needs no SET. If a setting is truly required, wrap it as SET LOCAL inside an explicit BEGIN/COMMIT."

  if grep -Eq '@ep-[a-z0-9-]+\.(c-[0-9]+\.)?[a-z0-9-]+\.aws\.neon\.tech' <<<"$cmd" \
    && ! grep -Eq '@ep-[a-z0-9-]+-pooler\.' <<<"$cmd"; then
    return 0
  fi

  local sessionSet='(^|[;"'"'"'(]|-c)[[:space:]]*set[[:space:]]+(session[[:space:]]+)?[A-Za-z_][A-Za-z0-9_.]*[[:space:]]*(=|to[[:space:]])'
  local alterSet='(^|[^A-Za-z0-9_])alter[[:space:]]+(role|user|database)[[:space:]]+.*[[:space:]]set[[:space:]]'
  local setConfigSession='set_config[[:space:]]*\(.*,[[:space:]]*false[[:space:]]*\)'

  local text="$cmd" token path
  for token in $cmd; do
    case "$token" in
      *.sql) ;;
      *) continue ;;
    esac
    path="$token"
    [[ "$path" != /* ]] && path="$GUARD_CWD/$path"
    [[ -f "$path" ]] && text+=$'\n'"$(cat "$path")"
  done

  if grep -Eiq "$sessionSet" <<<"$text" || grep -Eiq "$alterSet" <<<"$text" || grep -Eiq "$setConfigSession" <<<"$text"; then
    guard_deny "$reason"
  fi
  if grep -Eq '(^|[[:space:];&(])PGOPTIONS=' <<<"$cmd"; then
    guard_deny "$reason"
  fi
}

[[ "${BASH_SOURCE[0]}" == "$0" ]] && guard_main check_pg_set
