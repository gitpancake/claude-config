#!/usr/bin/env bash
# Denies (not asks — lanes run --dangerously-skip-permissions, a prompt would
# hang them) any `git push` whose destination is main or master, however the
# refspec is spelled. settings.json only matches the plain prefix.

set -u
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/_guard.sh"

check_push_main() {
  guard_is_bash || return 0

  local pushDeniedReason='NOTHING in this command ran. Pushing to `main`/`master` is denied, whatever the spelling (`HEAD:main`, `x:main`, `+HEAD:main`, `refs/heads/main`). Everything lands branch → PR → squash merge. Switch to a topic branch before pushing HEAD, then open a pull request.'
  local gitPush='git([[:space:]]+(-[cC][[:space:]]+[^[:space:]]+|--[^[:space:]]+))*[[:space:]]+push'
  local commandStart='(^|[;&|(]|\<(then|do|else|sudo|env|xargs|exec|command|nohup|time)|-c[[:space:]]+["'"'"']|`)[[:space:]]*([A-Za-z_][A-Za-z0-9_]*=[^[:space:]]*[[:space:]]+)*'
  local pushSegment pushArg destination isRemote hasRefspec pushesHead currentBranch
  local shellQuoteChars='["'"'"'\\`]'
  set -f
  while IFS= read -r pushSegment; do
    isRemote=true
    hasRefspec=false
    pushesHead=false
    for pushArg in $pushSegment; do
      [[ "$pushArg" == --all || "$pushArg" == --mirror ]] && guard_deny "$pushDeniedReason"
      [[ "$pushArg" == -* ]] && continue
      if $isRemote; then isRemote=false; continue; fi
      hasRefspec=true
      destination=${pushArg//$shellQuoteChars/}
      # A standalone HEAD inherits the current branch, even alongside other refspecs.
      [[ "${destination#+}" == HEAD ]] && pushesHead=true
      destination=${destination##*:}
      destination=${destination#+}
      destination=${destination#refs/heads/}
      if [[ "$destination" == main || "$destination" == master ]]; then
        guard_deny "$pushDeniedReason"
      fi
    done
    if ! $hasRefspec || $pushesHead; then
      currentBranch=$(git -C "${GUARD_CWD:-.}" symbolic-ref --quiet HEAD 2>/dev/null)
      [[ "$currentBranch" == refs/heads/main || "$currentBranch" == refs/heads/master ]] && guard_deny "$pushDeniedReason"
    fi
  done < <(grep -Eo "${commandStart}${gitPush}([[:space:]][^;&|)]*)?" <<<"$GUARD_CMD" | sed -E "s/^.*${gitPush}//")
  set +f
}

[[ "${BASH_SOURCE[0]}" == "$0" ]] && guard_main check_push_main
