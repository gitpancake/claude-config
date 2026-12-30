#!/usr/bin/env bash
set -euo pipefail

REPO_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
source "$REPO_DIR/scripts/agent-paths.sh"
CLAUDE_DIR="$agent_config"

removeLinksInto() {
  local searchDir=$1 depth=$2
  [[ -d "$searchDir" ]] || return 0
  find "$searchDir" -maxdepth "$depth" -type l | while read -r candidate; do
    case "$(readlink "$candidate")" in
      "$REPO_DIR"/*) rm "$candidate"; printf '  removed %s\n' "$candidate" ;;
    esac
  done
}

removeLinksInto "$CLAUDE_DIR" 2
removeLinksInto "$HOME/.local/bin" 1

if [[ "$(uname)" == "Darwin" ]]; then
  for template in "$REPO_DIR"/launchd/*.plist; do
    installed="$HOME/Library/LaunchAgents/$(basename "$template")"
    [[ -f "$installed" ]] || continue
    launchctl unload "$installed" 2>/dev/null || true
    rm "$installed"
    printf '  removed %s\n' "$installed"
  done
fi

echo "done. $CLAUDE_DIR/.env, $CLAUDE_DIR/local/ and any generated settings.json were left in place."
