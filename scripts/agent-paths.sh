#!/usr/bin/env bash
# Source from scripts and hooks. No subprocess in the prompt hook's hot path.
resolve_agent_roots() {
  local name value
  for name in AGENT_CONFIG_ROOT AGENT_TICKETS_ROOT AGENT_STATE_ROOT; do
    value=${!name-}
    if [[ -n "$value" && ( "$value" != /* || ! -d "$value" ) ]]; then
      printf '%s must name an existing absolute directory: %s\n' "$name" "$value" >&2
      return 2
    fi
  done
  agent_config=${AGENT_CONFIG_ROOT:-"$HOME/.claude"}
  agent_tickets=${AGENT_TICKETS_ROOT:-"$agent_config/tickets"}
  agent_state=${AGENT_STATE_ROOT:-"$agent_config"}
}
resolve_agent_roots || { return 2 2>/dev/null || exit 2; }

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  case "${1:-}" in
    config) printf '%s\n' "$agent_config" ;;
    tickets) printf '%s\n' "$agent_tickets" ;;
    state) printf '%s\n' "$agent_state" ;;
    --print0) printf '%s\0' "$agent_config" "$agent_tickets" "$agent_state" ;;
    brief)
      [[ $# == 2 ]] || { echo 'usage: agent-paths brief TEAM-N' >&2; exit 2; }
      exec python3 "$agent_config/scripts/linear-brief.py" locate "$2" ;;
    *) echo 'usage: agent-paths config|tickets|state|brief TEAM-N' >&2; exit 2 ;;
  esac
fi
