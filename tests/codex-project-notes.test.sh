#!/usr/bin/env bash
set -euo pipefail

resolver="$(cd "$(dirname "$0")/.." && pwd)/codex/project_notes.py"
sandbox=$(mktemp -d)
trap 'rm -rf "$sandbox"' EXIT
sandbox=$(cd "$sandbox" && pwd -P)
export HOME="$sandbox/home"
export AGENT_CONFIG_ROOT="$HOME/agent config"
unset AGENT_TICKETS_ROOT AGENT_STATE_ROOT GIT_DIR GIT_WORK_TREE
export GIT_CONFIG_NOSYSTEM=1
unset GIT_CONFIG_GLOBAL GIT_CONFIG_COUNT GIT_CONFIG_PARAMETERS
notes="$AGENT_CONFIG_ROOT/local/project-notes"
mkdir -p "$notes"
alpha="$sandbox/first/sample"
beta="$sandbox/second/sample"
for repo in "$alpha" "$beta"; do
  git init -q -b main "$repo"
done

lookup() { (cd "$1" && python3 -B "$resolver"); }
unbound() {
  if lookup "$1" >"$sandbox/result" 2>"$sandbox/error"; then
    echo "Unexpected project notes" >&2
    exit 1
  fi
  test ! -s "$sandbox/result"
  grep -Eq "^(No project notes selected|Check the local repository|Expected a local project note)" "$sandbox/error"
}

printf 'Use tabs.\n' > "$notes/alpha.md"
printf 'Use spaces.\n' > "$notes/beta.md"
mkdir -p "$AGENT_CONFIG_ROOT/projects/parent/memory"
printf 'Private overlay fixture.\n' > "$AGENT_CONFIG_ROOT/local/CLAUDE.md"
printf 'Parent CV fixture only.\n' > "$AGENT_CONFIG_ROOT/projects/parent/memory/MEMORY.md"
cp -R "$AGENT_CONFIG_ROOT" "$sandbox/before"

# Global defaults and a tracked file included by the checkout cannot opt it in.
git config --global codex.projectNotes beta
printf '[codex]\n projectNotes = beta\n' > "$alpha/tracked.ini"
git -C "$alpha" add tracked.ini
git -C "$alpha" -c user.name=Fixture -c user.email=test@example.invalid commit -qm fixture
git -C "$alpha" worktree add -q --detach "$sandbox/linked"
git -C "$alpha" config --local include.path "$alpha/tracked.ini"
unbound "$alpha"
unbound "$beta"
git -C "$alpha" config --local --no-includes codex.projectNotes alpha
git -C "$beta" config --local --no-includes codex.projectNotes beta
mkdir "$alpha/src"
test "$(lookup "$alpha/src")" = "$notes/alpha.md"
test "$(lookup "$sandbox/linked")" = "$notes/alpha.md"
test "$(lookup "$beta")" = "$notes/beta.md"
test "$(cat "$(lookup "$alpha")")" = 'Use tabs.'
test "$(cat "$(lookup "$beta")")" = 'Use spaces.'

# An independent nested application must not inherit parent project memory.
git init -q "$alpha/application"
unbound "$alpha/application"
git -C "$alpha" config --local --no-includes --fixed-value --unset codex.projectNotes alpha
unbound "$alpha"
unbound "$sandbox/linked"
test "$(lookup "$beta")" = "$notes/beta.md"
diff -r "$sandbox/before" "$AGENT_CONFIG_ROOT"

for bad in '../CLAUDE' 'missing' $'alpha\nbeta'; do
  git -C "$alpha" config --local --no-includes codex.projectNotes "$bad"
  unbound "$alpha"
done
git -C "$alpha" config --local --no-includes codex.projectNotes alpha
git -C "$alpha" config --local --no-includes --add codex.projectNotes beta
unbound "$alpha"
ln -s ../CLAUDE.md "$notes/link.md"
git -C "$beta" config --local codex.projectNotes link
unbound "$beta"
mv "$notes" "$sandbox/moved"
ln -s "$sandbox/moved" "$notes"
git -C "$beta" config --local codex.projectNotes beta
unbound "$beta"
echo 'ok - project notes stay local and reversible'
