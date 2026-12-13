#!/usr/bin/env bash
# Fixture for tail-pipe-guard.sh. Run: bash hooks/tests/tail-pipe-guard.test.sh
set -u
hook=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/../tail-pipe-guard.sh
fails=0

run() {
  local want=$1 name=$2 cmd=$3
  local out verdict
  out=$(jq -n --arg c "$cmd" '{tool_name:"Bash",tool_input:{command:$c},cwd:"/tmp"}' | WT_TYPE= bash "$hook")
  [[ -z "$out" ]] && out='{}'
  verdict=$(jq -r '.hookSpecificOutput.permissionDecision // "allow"' <<<"$out")
  if [[ "$verdict" == "$want" ]]; then echo "ok    $name"; else echo "FAIL  $name (want $want, got $verdict)"; fails=$((fails+1)); fi
}

run deny  "runner piped into tail"     'bun test | tail'
run deny  "node piped into head"       'node script.js | head -5'
run deny  "env-prefixed bunx"          'FOO=1 bunx x | tail'
run deny  "runner after &&"            'cd x && bun run build | tail -3'
run deny  "runner mid-pipeline"        'cat x | bun run y | tail'
run allow "runner as lsof argument"    'lsof -a -d cwd -c claude -c node -c pi | grep x | head'
run allow "runner as grep argument"    'grep node file | head'
run allow "runner in a later command"  'echo a | head; node -e 1'
run allow "heredoc body"               $'cat <<EOF\nbun test | tail\nEOF'
run allow "quoted heredoc body"        $'cat <<\'EOF\'\nbun test | tail\nEOF'
run deny  "tail -f unchanged"          'tail -f x.log'

exit $((fails > 0))
