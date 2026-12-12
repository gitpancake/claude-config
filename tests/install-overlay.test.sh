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
  touch "$fakeRepo/bin/tool" "$fakeRepo/lane-bin/shim" "$fakeRepo/hooks/hook.sh" \
    "$fakeRepo/scripts/helper.sh" "$fakeRepo/scripts/helper.py" "$fakeRepo/.env.example" \
    "$fakeRepo/local.example/CLAUDE.md"
  echo '{"theme":"dark","model":"shared-model","permissions":{"allow":["Read"],"deny":["Bash(rm:*)"]}}' > "$shared"
  echo '{}' > "$fakeRepo/lane-settings.json"
  echo '{"env":{"TEAM":"mine"},"permissions":{"allow":["Bash(gh:*)"]}}' > "$overlay"
}

runInstall() {
  HOME="$fakeHome" bash "$fakeRepo/install.sh" >/dev/null 2>&1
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
expectJson "first install merges the overlay over the shared file" "$live" \
  '.theme == "dark" and .env.TEAM == "mine" and .permissions.allow == ["Bash(gh:*)","Read"]'

editJson "$live" '.model = "picked-in-app" | .permissions.allow += ["Bash(npm test:*)"]'
runInstall
expectJson "a setting changed in the app survives a reinstall" "$live" '.model == "picked-in-app"'
expectJson "a permission granted in the app survives a reinstall" "$live" '.permissions.allow | index("Bash(npm test:*)")'
expectJson "the changed setting lands in the overlay" "$overlay" '.model == "picked-in-app"'
expectJson "the granted permission lands in the overlay" "$overlay" '.permissions.allow == ["Bash(gh:*)","Bash(npm test:*)"]'
expectJson "shared values are not copied into the overlay" "$overlay" '(has("theme") | not) and (.permissions | has("deny") | not)'
if [[ "$(backupCount)" != "0" ]]; then
  failures=$((failures + 1))
  printf 'FAIL absorbing an app edit leaves no backup behind (found %s)\n' "$(backupCount)"
fi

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

if (( failures > 0 )); then
  printf '%s failing case(s)\n' "$failures"
  exit 1
fi
echo "install-overlay: all cases pass"
