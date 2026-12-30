#!/usr/bin/env bash

set -u

installer="$(cd "$(dirname "$0")/.." && pwd)/install.sh"
failures=0
sandbox=$(mktemp -d)
trap 'rm -rf "$sandbox"' EXIT

fakeRepo="$sandbox/repo"
fakeHome="$sandbox/home"
shared="$fakeRepo/settings.json"
overlay="$fakeHome/.claude/local/settings.json"
live="$fakeHome/.claude/settings.json"

resetSandbox() {
  rm -rf "$fakeRepo" "$fakeHome"
  mkdir -p "$fakeRepo"/{bin,lane-bin,hooks,scripts,local.example} "$fakeHome/.claude/local"
  cp "$installer" "$fakeRepo/install.sh"
  cp "$(dirname "$installer")/scripts/agent-paths.sh" "$fakeRepo/scripts/"
  touch "$fakeRepo/bin/tool" "$fakeRepo/lane-bin/shim" "$fakeRepo/hooks/hook.sh" \
    "$fakeRepo/scripts/helper.sh" "$fakeRepo/scripts/helper.py" "$fakeRepo/.env.example" \
    "$fakeRepo/local.example/CLAUDE.md"
  echo '{"theme":"dark","model":"shared-model","permissions":{"allow":["Read"],"deny":["Bash(rm:*)"]}}' > "$shared"
  echo '{}' > "$fakeRepo/lane-settings.json"
  echo '{"env":{"TEAM":"mine"},"permissions":{"allow":["Bash(gh:*)"]}}' > "$overlay"
}

runInstall() {
  HOME="$fakeHome" bash "$fakeRepo/install.sh" >"$sandbox/output.log" 2>&1
}

expectOutput() {
  local label=$1 text=$2
  if ! grep -qF -- "$text" "$sandbox/output.log"; then
    failures=$((failures + 1))
    printf 'FAIL %s\n  want output containing: %s\n  got: %s\n' "$label" "$text" "$(cat "$sandbox/output.log")"
  fi
}

expectNoOutput() {
  local label=$1 text=$2
  if grep -qF -- "$text" "$sandbox/output.log"; then
    failures=$((failures + 1))
    printf 'FAIL %s\n  unwanted output: %s\n' "$label" "$text"
  fi
}

expectCount() {
  local label=$1 want=$2 got=$3
  if [[ "$got" != "$want" ]]; then
    failures=$((failures + 1))
    printf 'FAIL %s (want %s, found %s)\n' "$label" "$want" "$got"
  fi
}

backedUp() {
  find "$fakeHome/.claude/backups" -type f -name "$1" 2>/dev/null
}

fileMode() {
  stat -f %Lp "$1" 2>/dev/null || stat -c %a "$1"
}

editJson() {
  local file=$1 filter=$2 edited
  edited=$(mktemp)
  jq "$filter" "$file" > "$edited" && mv "$edited" "$file"
}

expectJson() {
  local label=$1 file=$2 assertion=$3
  if ! jq -e "$assertion" "$file" >/dev/null 2>&1; then
    failures=$((failures + 1))
    printf 'FAIL %s\n  want: %s\n  in %s: %s\n' "$label" "$assertion" "$(basename "$(dirname "$file")")/$(basename "$file")" "$(jq -c . "$file" 2>&1)"
  fi
}

backupCount() {
  find "$fakeHome/.claude/backups" -type f 2>/dev/null | wc -l | tr -d ' '
}

resetSandbox
runInstall
python3 - "$fakeHome/.claude" <<'CHECK' || failures=$((failures + 1))
import pathlib, sys
root = pathlib.Path(sys.argv[1])
for name in [".env", "local/CLAUDE.md", "local/.generated-settings.json", "settings.json"]:
    assert (root / name).stat().st_mode & 0o077 == 0, name
CHECK
expectJson "first install merges the overlay over the shared file" "$live" \
  '.theme == "dark" and .env.TEAM == "mine" and .permissions.allow == ["Bash(gh:*)","Read"]'

editJson "$live" '.model = "picked-in-app" | .permissions.allow += ["Bash(npm test:*)"]'
runInstall
expectJson "a setting changed in the app survives a reinstall" "$live" '.model == "picked-in-app"'
expectJson "a permission granted in the app survives a reinstall" "$live" '.permissions.allow | index("Bash(npm test:*)")'
expectJson "the changed setting lands in the overlay" "$overlay" '.model == "picked-in-app"'
expectJson "the granted permission lands in the overlay" "$overlay" '.permissions.allow == ["Bash(gh:*)","Bash(npm test:*)"]'
expectJson "shared values are not copied into the overlay" "$overlay" '(has("theme") | not) and (.permissions | has("deny") | not)'
expectCount "absorbing an app edit keeps only a copy of the old overlay" 1 "$(backupCount)"
expectCount "the live file is not set aside when its edits were absorbed" 0 "$(backedUp settings.json | wc -l | tr -d ' ')"

resetSandbox
runInstall
editJson "$overlay" '.env.TEAM = "edited-by-hand"'
runInstall
expectJson "a hand edit to the overlay wins when the app changed nothing" "$live" '.env.TEAM == "edited-by-hand"'
expectJson "the hand edit stays in the overlay" "$overlay" '.env.TEAM == "edited-by-hand"'

resetSandbox
runInstall
editJson "$shared" '.theme = "light"'
runInstall
expectJson "a new shared value reaches the live file" "$live" '.theme == "light"'
expectJson "the old shared value is not pinned in the overlay" "$overlay" 'has("theme") | not'

resetSandbox
runInstall
editJson "$live" 'del(.env.TEAM) | .permissions.allow -= ["Bash(gh:*)"]'
runInstall
expectJson "a key removed in the app stays removed" "$live" '.env | has("TEAM") | not'
expectJson "a permission removed in the app stays removed" "$live" '.permissions.allow == ["Read"]'
expectJson "the removed key leaves the overlay" "$overlay" '(.env // {}) | has("TEAM") | not'

resetSandbox
runInstall
editJson "$live" '.model = "picked-in-app"'
editJson "$overlay" '.env.TEAM = "edited-by-hand"'
runInstall
expectJson "an app edit and a hand edit to different keys both survive" "$live" \
  '.model == "picked-in-app" and .env.TEAM == "edited-by-hand"'

resetSandbox
runInstall
echo 'not json' > "$live"
runInstall
expectJson "an unreadable live file is rebuilt from the shared file and the overlay" "$live" '.theme == "dark" and .env.TEAM == "mine"'
expectJson "an unreadable live file leaves the overlay alone" "$overlay" '.env.TEAM == "mine"'
if [[ "$(backupCount)" != "1" ]]; then
  failures=$((failures + 1))
  printf 'FAIL an unreadable live file is kept in the backup folder (found %s)\n' "$(backupCount)"
fi

resetSandbox
runInstall
cp "$overlay" "$sandbox/overlay.before"
echo '{}' > "$live"
runInstall
if ! cmp -s "$overlay" "$sandbox/overlay.before"; then
  failures=$((failures + 1))
  printf 'FAIL an emptied live file leaves the overlay byte-identical\n'
fi
expectCount "an emptied live file is kept in the backup folder" 1 "$(backupCount)"
expectJson "an emptied live file is rebuilt from the shared file and the overlay" "$live" '.theme == "dark" and .env.TEAM == "mine"'

resetSandbox
runInstall
editJson "$live" '.model = "picked-in-app"'
runInstall
expectJson "an absorb leaves a copy of the previous overlay in the backup folder" "$(backedUp overlay-settings.json | head -n 1)" \
  '.env.TEAM == "mine" and (has("model") | not)'

resetSandbox
runInstall
editJson "$live" '.model = "picked-in-app"'
chmod 444 "$overlay"
runInstall
exitCode=$?
chmod 644 "$overlay"
expectCount "a read-only overlay does not fail the install" 0 "$exitCode"
expectNoOutput "a failed absorb does not claim success" "moved the changes"
expectCount "a failed absorb keeps the live file in the backup folder" 1 "$(backedUp settings.json | wc -l | tr -d ' ')"
expectJson "a failed absorb still rebuilds the live file" "$live" '.theme == "dark" and .env.TEAM == "mine"'

resetSandbox
runInstall
editJson "$live" '.env.TEAM = "from-app"'
editJson "$overlay" '.env.TEAM = "by-hand"'
runInstall
expectJson "a hand edit beats an app edit to the same key in the overlay" "$overlay" '.env.TEAM == "by-hand"'
expectJson "a hand edit beats an app edit to the same key in the live file" "$live" '.env.TEAM == "by-hand"'
expectOutput "a same-key conflict names the key" "env.TEAM"
expectNoOutput "keep the app value private" "from-app"
expectNoOutput "keep the overlay value private" "by-hand"

resetSandbox
editJson "$shared" '.tags = ["a", "b"]'
runInstall
editJson "$live" '.tags += ["c"]'
runInstall
expectJson "only the added string of a plain-string array reaches the overlay" "$overlay" '.tags == ["c"]'
expectJson "the live file keeps the shared and the added strings" "$live" '.tags == ["a", "b", "c"]'

resetSandbox
editJson "$shared" '.hooks = {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "guard-a"}]}]}'
runInstall
editJson "$live" '.hooks.PreToolUse += [{"matcher": "Edit", "hooks": [{"type": "command", "command": "mine"}]}]'
runInstall
expectJson "a changed hook array is not absorbed" "$overlay" '(.hooks.PreToolUse? // null) == null'
expectCount "a changed hook array keeps the live file in the backup folder" 1 "$(backedUp settings.json | wc -l | tr -d ' ')"
expectOutput "a changed hook array is named" "hooks.PreToolUse"
editJson "$shared" '.hooks.PreToolUse += [{"matcher": "Bash", "hooks": [{"type": "command", "command": "guard-b"}]}]'
runInstall
expectJson "a guard added to the shared hooks reaches the live file" "$live" '[.hooks.PreToolUse[].hooks[].command] | index("guard-b")'

resetSandbox
realOverlay="$sandbox/real-overlay.json"
mv "$overlay" "$realOverlay"
chmod 640 "$realOverlay"
ln -s "$realOverlay" "$overlay"
runInstall
editJson "$live" '.model = "picked-in-app"'
runInstall
if [[ ! -L "$overlay" ]]; then
  failures=$((failures + 1))
  printf 'FAIL a symlinked overlay is still a symlink after an absorb\n'
fi
expectJson "the symlink target holds the absorbed change" "$realOverlay" '.model == "picked-in-app"'
expectCount "an absorb keeps the overlay's file mode" 640 "$(fileMode "$realOverlay")"

resetSandbox
runInstall
rm "$fakeRepo/scripts/helper.py"
runInstall
if [[ -L "$fakeHome/.claude/scripts/helper.py" ]]; then
  failures=$((failures + 1))
  printf 'FAIL a script deleted from the repo leaves no dangling link\n'
fi
if [[ ! -L "$fakeHome/.claude/scripts/helper.sh" ]]; then
  failures=$((failures + 1))
  printf 'FAIL a script still in the repo stays linked\n'
fi

if (( failures > 0 )); then
  printf '%s failing case(s)\n' "$failures"
  exit 1
fi
echo "install-overlay: all cases pass"
