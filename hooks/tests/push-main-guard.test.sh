#!/usr/bin/env bash
# Fixture for push-main-guard.sh. Run: bash hooks/tests/push-main-guard.test.sh
set -u
hook=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/../push-main-guard.sh
cockpit=$(mktemp -d)
lane=$cockpit/.claude/worktrees/some-lane
mkdir -p "$lane"
trap 'rm -rf "$cockpit"' EXIT
fails=0

run() {
  local want=$1 name=$2 cwd=$3 cmd=$4
  local out verdict
  out=$(jq -n --arg c "$cmd" --arg d "$cwd" '{tool_name:"Bash",tool_input:{command:$c},cwd:$d}' | WT_TYPE= bash "$hook")
  [[ -z "$out" ]] && out='{}'
  verdict=$(jq -r '.hookSpecificOutput.permissionDecision // "allow"' <<<"$out")
  if [[ "$verdict" == "$want" ]]; then echo "ok    $name"; else echo "FAIL  $name (want $want, got $verdict)"; fails=$((fails+1)); fi
}

for cwd in "$lane" "$cockpit"; do
  where=${cwd##*/}
  for branch in main master; do
    run deny  "$where HEAD:$branch"            "$cwd" "git push origin HEAD:$branch"
    run deny  "$where x:$branch"               "$cwd" "git push origin x:$branch"
    run deny  "$where +HEAD:$branch"           "$cwd" "git push origin +HEAD:$branch"
    run deny  "$where HEAD:refs/heads/$branch" "$cwd" "git push origin HEAD:refs/heads/$branch"
    run deny  "$where plain $branch"           "$cwd" "git push origin $branch"
    run deny  "$where flags before remote"     "$cwd" "git push --force-with-lease origin HEAD:$branch"
    run deny  "$where after &&"                "$cwd" "git fetch && git push origin HEAD:$branch"
    run deny  "$where git -C"                  "$cwd" "git -C /x push origin HEAD:$branch"
  done
  run allow "$where push -u origin HEAD"       "$cwd" 'git push -u origin HEAD'
  run allow "$where push feature"              "$cwd" 'git push origin feature/x'
  run allow "$where HEAD:feature/main-menu"    "$cwd" 'git push origin HEAD:feature/main-menu'
  run allow "$where branch named maintenance"  "$cwd" 'git push origin HEAD:maintenance'
  run allow "$where push tag"                  "$cwd" 'git push origin v1.0'
  run allow "$where non-push mention"          "$cwd" 'echo "git push origin HEAD:main is denied" > note.md'
  run allow "$where pull main"                 "$cwd" 'git pull origin main'
done

echo; [[ $fails -eq 0 ]] && echo "all passed" || { echo "$fails failed"; exit 1; }
