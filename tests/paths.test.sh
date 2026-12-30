#!/usr/bin/env bash
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
tmp=$(cd "$tmp" && pwd -P)
export HOME="$tmp/fake home" PYTHONDONTWRITEBYTECODE=1
export PATH="$HOME/.local/bin:$PATH"
unset AGENT_CONFIG_ROOT AGENT_TICKETS_ROOT AGENT_STATE_ROOT TICKETS_DIR
mkdir -p "$HOME" "$tmp/config root" "$tmp/ticket bank" "$tmp/state root"
# Never run the installer against the source checkout or touch its Git config.
checkout="$tmp/custom checkout"
mkdir "$checkout"
cp -R "$repo"/{agents,bin,commands,docs,hooks,lane-bin,local.example,scripts,skills} "$checkout/"
cp "$repo"/*.sh "$repo"/*.json "$repo"/*.md "$repo/.env.example" "$checkout/"
cd "$checkout"
bash install.sh >/dev/null
[[ $(agent-paths config) == "$HOME/.claude" ]]
export AGENT_CONFIG_ROOT='' AGENT_TICKETS_ROOT='' AGENT_STATE_ROOT=''
[[ $(agent-paths tickets) == "$HOME/.claude/tickets" ]]
mkdir -p "$HOME/.claude/tickets/legacy/work"
printf '%s\n' --- 'linear: TEST-1' --- > "$HOME/.claude/tickets/legacy/work/one.md"
[[ $(agent-paths brief TEST-1) == "$HOME/.claude/tickets/legacy/work/one.md" ]]

export AGENT_CONFIG_ROOT="$tmp/config root" AGENT_TICKETS_ROOT="$tmp/ticket bank" AGENT_STATE_ROOT="$tmp/state root"
bash install.sh >/dev/null
[[ -L "$HOME/.local/bin/agent-paths" && -L "$AGENT_CONFIG_ROOT/scripts/linear-brief.py" ]]
[[ $(agent-paths state) == "$AGENT_STATE_ROOT" && $(agent-paths tickets) == "$AGENT_TICKETS_ROOT" ]]
brief="$AGENT_TICKETS_ROOT/a project/work/two.md"
mkdir -p "$(dirname "$brief")" "$AGENT_STATE_ROOT/plans"
printf '%s\n' --- 'status: open' --- '' '# Test' > "$brief"
touch "$AGENT_STATE_ROOT/plans/TEST-2.md"
ln -s "$AGENT_TICKETS_ROOT" "$tmp/alias"
AGENT_TICKETS_ROOT="$tmp/alias" python3 "$AGENT_CONFIG_ROOT/scripts/linear-brief.py" file --dry-run "$brief" |
  jq -e '.project == "a project" and .label == "work"' >/dev/null
python3 "$AGENT_CONFIG_ROOT/scripts/linear-brief.py" link "$brief" TEST-2 >/dev/null
if agent-paths brief TEST-1 >/dev/null 2>&1; then exit 1; fi
# An actual second Git worktree, sharing one installation.
git init -q "$tmp/first tree"
git -C "$tmp/first tree" -c user.name=Test -c user.email=test@example.invalid commit -q --allow-empty -m fixture
git -C "$tmp/first tree" worktree add -q --detach "$tmp/second tree"
for tree in "$tmp/first tree" "$tmp/second tree"; do
  cd "$tree"
  [[ $(agent-paths brief test-2) == "$brief" ]]
  [[ $(python3 "$(agent-paths config)/scripts/linear-brief.py" locate TEST-2) == "$brief" ]]
  prompt=$(bash "$AGENT_CONFIG_ROOT/scripts/plan-lint.sh" TEST-2)
  [[ "$prompt" == *"$AGENT_STATE_ROOT/plans/TEST-2.md"* && "$prompt" != *"$HOME/.claude"* && "$prompt" != *"$checkout"* ]]
done
hook=$(jq -r '.hooks.UserPromptSubmit[].hooks[].command | select(contains("debug-router"))' "$AGENT_CONFIG_ROOT/settings.json")
echo '{"session_id":"fixture","prompt":"tests failing"}' | bash -c "$hook" >/dev/null
[[ -f "$AGENT_STATE_ROOT/state/turn-counters/session-fixture.warned" ]]
[[ ! -e "$AGENT_CONFIG_ROOT/state" ]]
if command -v bun >/dev/null; then
  output=$(CODE_DIR="$tmp/empty" bun "$AGENT_CONFIG_ROOT/scripts/self-audit.ts" fixture)
  [[ "$output" == "$AGENT_STATE_ROOT/audits/"* ]]
  jq -e '.filesystem.tickets.total == 1' "$output" >/dev/null
fi
if bash "$checkout/install.sh" --launchd >/dev/null 2>&1; then exit 1; fi
for name in AGENT_CONFIG_ROOT AGENT_TICKETS_ROOT AGENT_STATE_ROOT; do
  for bad in "$tmp/missing" relative; do
    if env "$name=$bad" bash "$checkout/install.sh" >/dev/null 2>&1; then exit 1; fi
    if env "$name=$bad" python3 "$checkout/scripts/linear-brief.py" link "$brief" TEST-3 >/dev/null 2>&1; then exit 1; fi
    if env "$name=$bad" agent-paths state >/dev/null 2>&1; then exit 1; fi
    grep -qx 'linear: TEST-2' "$brief"
    [[ ! -e "$tmp/missing" ]]
  done
done
unset AGENT_CONFIG_ROOT AGENT_TICKETS_ROOT AGENT_STATE_ROOT
[[ $(agent-paths brief TEST-1) == "$HOME/.claude/tickets/legacy/work/one.md" ]]
echo 'paths: all cases pass'
