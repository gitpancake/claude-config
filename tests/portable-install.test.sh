#!/usr/bin/env bash
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
tmp=$(cd "$tmp" && pwd -P)
export HOME="$tmp/new home" CODEX_HOME="$tmp/codex home" PYTHONDONTWRITEBYTECODE=1
export AGENT_CONFIG_ROOT="$tmp/config root" AGENT_STATE_ROOT="$tmp/state root" AGENT_TICKETS_ROOT="$tmp/ticket root"
export PATH="$HOME/.local/bin:$PATH" GIT_CONFIG_NOSYSTEM=1
checkout="$tmp/stable checkout"
mkdir -p "$HOME" "$checkout" "$AGENT_CONFIG_ROOT" "$AGENT_STATE_ROOT" "$AGENT_TICKETS_ROOT"
cp -R "$repo"/{agents,bin,codex,commands,docs,hooks,lane-bin,local.example,scripts,skills} "$checkout/"
cp "$repo"/*.sh "$repo"/*.json "$repo"/*.md "$repo/.env.example" "$checkout/"
cd "$checkout"

# Install both clients without using the developer's live paths or private settings.
bash install.sh >/dev/null
[[ $(agent-paths config) == "$AGENT_CONFIG_ROOT" && $(agent-paths state) == "$AGENT_STATE_ROOT" ]]
mkdir -p "$AGENT_TICKETS_ROOT/project/feature" "$HOME/.agents/skills/local-only"
printf '%s\n' --- 'linear: T-123' --- > "$AGENT_TICKETS_ROOT/project/feature/brief.md"
echo 'private fixture' > "$AGENT_CONFIG_ROOT/local/preferences.md"
echo 'private fixture' > "$HOME/.agents/skills/local-only/SKILL.md"
cp -R "$AGENT_CONFIG_ROOT" "$tmp/baseline"
cp -R "$HOME/.agents" "$tmp/skills baseline"
tool=(python3 codex/install.py)
if CODEX_HOME=relative "${tool[@]}" preview >/dev/null 2>&1; then exit 1; fi
if AGENT_STATE_ROOT="$tmp/missing" "${tool[@]}" preview >/dev/null 2>&1; then exit 1; fi
"${tool[@]}" preview --briefs >/dev/null
[[ ! -e "$CODEX_HOME" ]]
"${tool[@]}" install --briefs >/dev/null
[[ $("${tool[@]}" install) == "No changes" ]]
[[ -L "$HOME/.agents/skills/briefs" && -L "$HOME/.agents/skills/tdd" ]]

# An owned symlink alone is insufficient if the checkout lost its entry point.
mv codex/skills/briefs/SKILL.md "$tmp/guide"
if "${tool[@]}" install >/dev/null 2>&1; then exit 1; fi
mv "$tmp/guide" codex/skills/briefs/SKILL.md

# Upgrade a managed block while keeping edits to adjacent user-owned content.
echo "extra local rule" >> "$CODEX_HOME/AGENTS.md"
echo "updated fixture rule" >> docs/shared-workflow.md
bash install.sh >/dev/null
"${tool[@]}" install --shipping >/dev/null
grep -qx 'updated fixture rule' "$CODEX_HOME/AGENTS.md"
[[ -L "$HOME/.agents/skills/briefs" && -L "$HOME/.agents/skills/shipping" ]]
[[ $("${tool[@]}" install) == "No changes" ]]
cp "$CODEX_HOME/hooks.json" "$tmp/before conflict"
echo '{}' > "$CODEX_HOME/hooks.json"
cp -R "$CODEX_HOME" "$tmp/conflict"
if "${tool[@]}" uninstall >/dev/null 2>&1; then exit 1; fi
diff -r "$tmp/conflict" "$CODEX_HOME"
[[ -L "$HOME/.agents/skills/shipping" ]]
cp "$tmp/before conflict" "$CODEX_HOME/hooks.json"
"${tool[@]}" uninstall >/dev/null
mkdir "$tmp/expected"
echo "extra local rule" > "$tmp/expected/AGENTS.md"
diff -r "$tmp/expected" "$CODEX_HOME"
diff -r "$tmp/skills baseline" "$HOME/.agents"
diff -r "$tmp/baseline" "$AGENT_CONFIG_ROOT"
[[ $(agent-paths brief T-123) == "$AGENT_TICKETS_ROOT/project/feature/brief.md" ]]
[[ -x "$AGENT_CONFIG_ROOT/hooks/hook-dispatch.sh" ]]
jq -e '.hooks.PreToolUse' "$AGENT_CONFIG_ROOT/settings.json" >/dev/null
echo 'portable install and rollback passed'
