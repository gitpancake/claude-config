#!/usr/bin/env bash
set -euo pipefail

REPO_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
CLAUDE_DIR="$HOME/.claude"
LOCAL_DIR="$CLAUDE_DIR/local"
BIN_DIR="$HOME/.local/bin"
BACKUP_DIR="$CLAUDE_DIR/backups/claude-config-$(date +%Y%m%d-%H%M%S)"
shouldInstallLaunchd=false

for arg in "$@"; do
  case "$arg" in
    --launchd) shouldInstallLaunchd=true ;;
    -h|--help)
      echo "usage: install.sh [--launchd]"
      echo "  --launchd  also install the macOS LaunchAgents (they delete old transcripts and plans)"
      exit 0 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

note() { printf '  %s\n' "$*"; }

command -v jq >/dev/null 2>&1 || { echo "install.sh needs jq (brew install jq / apt install jq)" >&2; exit 1; }

setAside() {
  local target=$1
  [[ -e "$target" && ! -L "$target" ]] || return 0
  mkdir -p "$BACKUP_DIR"
  mv "$target" "$BACKUP_DIR/$(basename "$target")"
  note "kept your existing $(basename "$target") in $BACKUP_DIR"
}

link() {
  local source=$1 target=$2
  mkdir -p "$(dirname "$target")"
  setAside "$target"
  ln -sfn "$source" "$target"
}

linkEach() {
  local sourceDir=$1 targetDir=$2
  local entry
  for entry in "$sourceDir"/*; do
    [[ -e "$entry" ]] || continue
    link "$entry" "$targetDir/$(basename "$entry")"
  done
}

hasSameJson() {
  jq -e -n --slurpfile first "$1" --slurpfile second "$2" '$first == $second' >/dev/null 2>&1
}

absorbLiveEdits() {
  local live=$1 lastGenerated=$2 overlay=$3
  [[ -f "$live" && ! -L "$live" ]] || return 0
  [[ -f "$lastGenerated" ]] || return 1
  local absorbed
  absorbed=$(mktemp)
  if ! jq -s '
    def changedSince($base):
      if type == "object" and ($base | type) == "object"
      then with_entries(
        .key as $key
        | select(($base | has($key) | not) or .value != $base[$key])
        | .value |= changedSince($base[$key]))
      else . end;
    .[0] as $base | .[1] as $live | .[2] as $overlay
    | ($live | changedSince($base) | del(.permissions.allow, .permissions.deny)) as $edits
    | [$base | paths | select(all(.[]; type == "string"))
       | select(. as $path | ($live | try getpath($path) catch null) == null)] as $removed
    | ($overlay * $edits)
    | delpaths($removed)
    | reduce ("allow", "deny") as $list (.;
        (($live.permissions[$list] // []) - ($base.permissions[$list] // [])) as $granted
        | (($base.permissions[$list] // []) - ($live.permissions[$list] // [])) as $revoked
        | if ($granted + $revoked | length) > 0
          then .permissions[$list] = (((.permissions[$list] // []) + $granted - $revoked) | unique)
          else . end)
  ' "$lastGenerated" "$live" "$overlay" > "$absorbed" 2>/dev/null; then
    rm -f "$absorbed"
    return 1
  fi
  if hasSameJson "$absorbed" "$overlay"; then
    rm -f "$absorbed"
    return 0
  fi
  mv "$absorbed" "$overlay"
  note "moved the changes Claude Code made to $(basename "$live") into $overlay"
}

mergeWithOverlay() {
  local shared=$1 overlay=$2 target=$3
  if [[ ! -f "$overlay" ]]; then
    link "$shared" "$target"
    return
  fi
  local lastGenerated
  lastGenerated="$(dirname "$overlay")/.generated-$(basename "$target")"
  local hasUnsavedLiveEdits=false
  absorbLiveEdits "$target" "$lastGenerated" "$overlay" || hasUnsavedLiveEdits=true
  local merged
  merged=$(mktemp)
  jq -s '
    .[0] as $shared | .[1] as $overlay
    | ($shared * $overlay)
    | if ($shared.permissions or $overlay.permissions) then
        .permissions.allow = ((($shared.permissions.allow // []) + ($overlay.permissions.allow // [])) | unique)
        | .permissions.deny = ((($shared.permissions.deny // []) + ($overlay.permissions.deny // [])) | unique)
      else . end
  ' "$shared" "$overlay" > "$merged"
  if [[ -f "$target" && ! -L "$target" ]] && hasSameJson "$merged" "$target"; then
    rm -f "$merged"
  else
    if $hasUnsavedLiveEdits; then setAside "$target"; fi
    rm -f "$target"
    mv "$merged" "$target"
    note "wrote $(basename "$target") = repo copy + $overlay"
  fi
  cp "$target" "$lastGenerated"
}

copyIfMissing() {
  local source=$1 target=$2
  [[ -e "$target" ]] && return 0
  mkdir -p "$(dirname "$target")"
  cp "$source" "$target"
  note "created $target"
}

echo "claude-config: linking $REPO_DIR into $CLAUDE_DIR"

mkdir -p "$CLAUDE_DIR" "$LOCAL_DIR" "$BIN_DIR" "$CLAUDE_DIR/handoffs" "$CLAUDE_DIR/logs"

for name in CLAUDE.md mcp.lane.json statusline-command.sh transcript-costs.sh worktree-protocol.md docs lane-bin; do
  link "$REPO_DIR/$name" "$CLAUDE_DIR/$name"
done
for group in agents commands hooks scripts skills; do
  linkEach "$REPO_DIR/$group" "$CLAUDE_DIR/$group"
done
linkEach "$REPO_DIR/bin" "$BIN_DIR"
chmod +x "$REPO_DIR"/bin/* "$REPO_DIR"/lane-bin/* "$REPO_DIR"/hooks/*.sh "$REPO_DIR"/scripts/*.sh "$REPO_DIR"/scripts/*.py

for example in "$REPO_DIR"/local.example/*; do
  copyIfMissing "$example" "$LOCAL_DIR/$(basename "$example")"
done
if [[ ! -e "$CLAUDE_DIR/.env" ]]; then
  copyIfMissing "$REPO_DIR/.env.example" "$CLAUDE_DIR/.env"
  chmod 600 "$CLAUDE_DIR/.env"
fi

mergeWithOverlay "$REPO_DIR/settings.json" "$LOCAL_DIR/settings.json" "$CLAUDE_DIR/settings.json"
mergeWithOverlay "$REPO_DIR/lane-settings.json" "$LOCAL_DIR/lane-settings.json" "$CLAUDE_DIR/lane-settings.json"

if git -C "$REPO_DIR" rev-parse --git-dir >/dev/null 2>&1; then
  git -C "$REPO_DIR" config core.hooksPath .githooks
fi

if $shouldInstallLaunchd && [[ "$(uname)" == "Darwin" ]]; then
  agentsDir="$HOME/Library/LaunchAgents"
  mkdir -p "$agentsDir"
  for template in "$REPO_DIR"/launchd/*.plist; do
    installed="$agentsDir/$(basename "$template")"
    sed "s|REPO_DIR_PLACEHOLDER|$REPO_DIR|g" "$template" > "$installed"
    launchctl unload "$installed" 2>/dev/null || true
    launchctl load -w "$installed"
  done
  note "launchd agents loaded"
fi

command -v wt >/dev/null 2>&1 || note "wt not found: /pickup, /epic and the lane hooks need wt-lanes (see README)"
[[ ":$PATH:" == *":$BIN_DIR:"* ]] || note "add $BIN_DIR to PATH"

echo "done. Fill in $CLAUDE_DIR/.env and $LOCAL_DIR/, then restart Claude Code."
