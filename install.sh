#!/usr/bin/env bash
set -euo pipefail

REPO_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
source "$REPO_DIR/scripts/agent-paths.sh"
CLAUDE_DIR="$agent_config"
LOCAL_DIR="$CLAUDE_DIR/local"
BIN_DIR="$HOME/.local/bin"
BACKUP_DIR="$agent_state/backups/claude-config-$(date +%Y%m%d-%H%M%S)"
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

# launchd runs without the invoking shell's overrides.
if $shouldInstallLaunchd && [[ "$agent_config" != "$HOME/.claude" || "$agent_state" != "$HOME/.claude" ]]; then
  echo "install.sh: --launchd requires default configuration and state paths" >&2
  exit 2
fi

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
    [[ -e "$entry" && "${entry##*/}" != __pycache__ ]] || continue
    link "$entry" "$targetDir/$(basename "$entry")"
  done
  pruneDanglingLinks "$sourceDir" "$targetDir"
}

pruneDanglingLinks() {
  local sourceDir=$1 targetDir=$2
  local staleLink
  for staleLink in "$targetDir"/*; do
    [[ -L "$staleLink" && ! -e "$staleLink" ]] || continue
    [[ "$(readlink "$staleLink")" == "$sourceDir"/* ]] || continue
    rm "$staleLink"
    note "removed dangling link $(basename "$staleLink")"
  done
}

hasSameJson() {
  jq -e -n --slurpfile first "$1" --slurpfile second "$2" '$first == $second' >/dev/null 2>&1
}

absorbFilter='
  def at($value; $path): $value | try getpath($path) catch null;
  def isStringArray: type == "array" and all(.[]; type == "string");
  def arrayPaths: [paths(type == "array") | select(all(.[]; type == "string"))];
  def changedSince($base):
    if type == "object" and ($base | type) == "object"
    then with_entries(
      .key as $key
      | select(($base | has($key) | not) or .value != $base[$key])
      | .value |= changedSince($base[$key]))
    else . end;
  .[0] as $base | .[1] as $live | .[2] as $overlay
  | ($live | changedSince($base)) as $changed
  | ($changed | delpaths(arrayPaths)) as $edits
  | [$edits | paths(scalars) | select(all(.[]; type == "string"))
     | select(. as $path | at($overlay; $path) != null
         and at($overlay; $path) != at($base; $path)
         and at($overlay; $path) != at($live; $path))] as $editConflicts
  | [$base | paths(scalars) | select(all(.[]; type == "string"))
     | select(. as $path | at($live; $path) == null)] as $removedPaths
  | [$removedPaths[] | select(. as $path | at($overlay; $path) != null and at($overlay; $path) != at($base; $path))] as $removalConflicts
  | ($removedPaths - $removalConflicts) as $removed
  | [($live | arrayPaths[]), ($base | arrayPaths[])] | unique as $listPaths
  | [$live | arrayPaths[] | select(. as $path | at($live; $path) | isStringArray | not)
     | select(. as $path | at($live; $path) != at($base; $path))] as $unabsorbed
  | ($overlay * ($edits | delpaths($editConflicts))
     | delpaths($removed)
     | reduce $listPaths[] as $path (.;
         (at($live; $path) // []) as $liveList
         | (at($base; $path) // []) as $baseList
         | if ($liveList | isStringArray) and ($baseList | isStringArray) then
             (($liveList - $baseList)) as $granted
             | (($baseList - $liveList)) as $revoked
             | if ($granted + $revoked | length) > 0
               then setpath($path; (((at(.; $path) // []) + $granted - $revoked) | unique))
               else . end
           else . end)) as $absorbed
  | {
      overlay: $absorbed,
      conflicts: [($editConflicts[] | {key: join("."), app: at($live; .), hand: at($overlay; .)}),
                  ($removalConflicts[] | {key: join("."), app: null, hand: at($overlay; .)})],
      unabsorbed: [$unabsorbed[] | join(".")]
    }
'

hasLostContent() {
  jq -e -s '
    .[0] as $base | .[1] as $live
    | ($live == {}) or (([$base | keys[] | select(. as $key | $live | has($key) | not)] | length) * 2 > ($base | length))
  ' "$1" "$2" >/dev/null 2>&1
}

absorbLiveEdits() {
  local live=$1 lastGenerated=$2 overlay=$3
  [[ -f "$live" && ! -L "$live" ]] || return 0
  [[ -f "$lastGenerated" ]] || return 1
  if hasLostContent "$lastGenerated" "$live"; then
    note "$(basename "$live") lost most of its content, so I left $overlay alone"
    return 1
  fi
  local report absorbed
  report=$(jq -s "$absorbFilter" "$lastGenerated" "$live" "$overlay" 2>/dev/null) || return 1
  absorbed=$(mktemp) || return 1
  if ! printf '%s' "$report" | jq '.overlay' > "$absorbed" 2>/dev/null; then
    rm -f "$absorbed"
    return 1
  fi
  local isFullyAbsorbed=true
  local unabsorbedPath conflictLine
  while IFS= read -r unabsorbedPath; do
    [[ -n "$unabsorbedPath" ]] || continue
    isFullyAbsorbed=false
    note "left $unabsorbedPath out of $overlay: it is a list of objects, so I cannot tell which entry you changed"
  done < <(printf '%s' "$report" | jq -r '.unabsorbed[]')
  while IFS= read -r conflictLine; do
    [[ -n "$conflictLine" ]] || continue
    isFullyAbsorbed=false
    note "$conflictLine"
  done < <(printf '%s' "$report" | jq -r '.conflicts[] | "kept your hand edit to \(.key) (Claude Code set \(.app | tojson), the overlay has \(.hand | tojson))"')
  if hasSameJson "$absorbed" "$overlay"; then
    rm -f "$absorbed"
    $isFullyAbsorbed
    return
  fi
  mkdir -p "$BACKUP_DIR" \
    && cp -p "$overlay" "$BACKUP_DIR/overlay-$(basename "$overlay")" \
    && cat "$absorbed" > "$overlay" || {
    rm -f "$absorbed"
    note "could not write $overlay, so I set your live $(basename "$live") aside instead"
    return 1
  }
  rm -f "$absorbed"
  note "moved the changes Claude Code made to $(basename "$live") into $overlay"
  $isFullyAbsorbed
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
    def arrayPaths: [paths(type == "array") | select(all(.[]; type == "string"))];
    def isStringArrayOrNull: . == null or (type == "array" and all(.[]; type == "string"));
    .[0] as $shared | .[1] as $overlay
    | ($shared * $overlay)
    | reduce (([$shared | arrayPaths[]] + [$overlay | arrayPaths[]]) | unique[]) as $path (.;
        ($shared | try getpath($path) catch null) as $sharedList
        | ($overlay | try getpath($path) catch null) as $overlayList
        | if ($sharedList | isStringArrayOrNull) and ($overlayList | isStringArrayOrNull)
          then setpath($path; ((($sharedList // []) + ($overlayList // [])) | unique))
          else . end)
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

mkdir -p "$CLAUDE_DIR" "$LOCAL_DIR" "$BIN_DIR" "$agent_state/handoffs" "$agent_state/logs"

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
