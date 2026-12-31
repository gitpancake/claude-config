#!/usr/bin/env bash
set -euo pipefail
repair=$(cd "$(dirname "$0")/.." && pwd)/codex/repair_rotation.py
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
tmp=$(cd "$tmp" && pwd -P)
export HOME="$tmp/test home" GIT_CONFIG_NOSYSTEM=1
stable="$tmp/stable lanes"
tree="$tmp/short lived"
link="$HOME/.claude/log-rotate.sh"
mkdir -p "$HOME/.claude" "$stable/share" "$stable/bin"
git init -qb main "$stable"
echo 'rotate_log() { echo ok; }' > "$stable/share/log-rotate.sh"
for tool in lane-sweeper wt-gc; do
  printf '%s\n' 'source "$HOME/.claude/log-rotate.sh" 2>/dev/null || rotate_log() { :; }' 'rotate_log' > "$stable/bin/$tool"
done
git -C "$stable" add share bin
git -C "$stable" -c user.name=Test -c user.email=test@example.invalid commit -qm fixture
git -C "$stable" worktree add -q --detach "$tree"
ln -s "$tree/share/log-rotate.sh" "$link"
git -C "$stable" worktree remove "$tree"
[[ -L "$link" && ! -e "$link" ]]
[[ -z $(bash "$stable/bin/wt-gc") ]]
git -C "$stable" worktree add -q --detach "$tmp/another checkout"
python3 -B "$repair" "$tmp/another checkout"
[[ ! -e "$link" ]]
python3 -B "$repair" "$tmp/another checkout" --apply
git -C "$stable" worktree remove "$tmp/another checkout"
[[ $(readlink "$link") == "$stable/share/log-rotate.sh" ]]
for tool in lane-sweeper wt-gc; do
  [[ $(bash "$stable/bin/$tool") == ok ]]
done
[[ $(python3 -B "$repair" "$stable" --apply) == 'No changes' ]]
ln -sfn "$tmp/unrelated" "$link"
if python3 -B "$repair" "$stable" --apply 2>/dev/null; then exit 1; fi
[[ $(readlink "$link") == "$tmp/unrelated" ]]
unlink "$link"
echo custom > "$link"
if python3 -B "$repair" "$stable" --apply 2>/dev/null; then exit 1; fi
[[ $(cat "$link") == custom ]]
echo 'rotation link cases passed'
