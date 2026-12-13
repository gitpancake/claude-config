#!/usr/bin/env bash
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
run deny  "time wrapper"               'time bun test | tail'
run deny  "env wrapper"                'env FOO=1 bun test | tail'
run deny  "quoted assignment"          'FOO="a b" bunx x | tail'
run deny  "path runner"                './node_modules/.bin/vitest | tail'
run deny  "stderr merged"              'bun test 2>&1 | tail'
run deny  "trailing pipe continues"    $'bun test |\n  tail -20'
run deny  "backslash continuation"     $'bun test \\\n  | tail'
run deny  "here-string then runner"    $'cat <<<"foo"\nbun test | tail'
run deny  "dash heredoc ends"          $'cat <<-EOF\n\tx\n\tEOF\nbun test | tail'
run allow "background then unrelated"  'bun dev & echo hi | head'
run deny  "inside for loop"            'for i in 1 2; do bun test | tail; done'
run deny  "inside if"                  'if true; then bun test | tail; fi'
run deny  "negated"                    '! bun test | tail'
run deny  "bash -c wrapper"            "bash -c 'bun test' | tail"
run deny  "single-quoted assignment"   "FOO='a b' bun test | tail"
run deny  "xargs with flags"           'cat f | xargs -n1 node | tail'
run deny  "tail -f unchanged"          'tail -f x.log'

exit $((fails > 0))
