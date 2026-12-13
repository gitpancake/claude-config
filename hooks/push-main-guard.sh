#!/usr/bin/env bash
# PreToolUse hook: no push lands on `main` or `master`, however it is spelled.
#
# settings.json denies the plain `git push origin main`; a prefix rule cannot
# match `HEAD:main`, `x:main`, `+HEAD:main` or `HEAD:refs/heads/main`. This
# guard reads each `git push` in the command and denies any argument whose
# destination (the part after the last `:`) is main or master.
#
# Denies (not asks — lanes run --dangerously-skip-permissions, a prompt would
# hang them). Applies in lanes and the cockpit. A repo whose default branch has
# another name is not covered.

set -u
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/_guard.sh"

check_push_main() {
  guard_is_bash || return 0

  local gitPush='git([[:space:]]+-C[[:space:]]+[^[:space:]]+)?[[:space:]]+push'
  local pushSegment pushArg destination
  while IFS= read -r pushSegment; do
    for pushArg in $pushSegment; do
      destination=${pushArg##*:}
      destination=${destination#+}
      destination=${destination#refs/heads/}
      if [[ "$destination" == main || "$destination" == master ]]; then
        guard_deny 'NOTHING in this command ran. Pushing to `main`/`master` is denied, whatever the spelling (`HEAD:main`, `x:main`, `+HEAD:main`, `refs/heads/main`). Everything lands branch → PR → squash merge. Push your branch (`git push -u origin HEAD`) and open the PR with /ship-pr.'
      fi
    done
  done < <(grep -Eo "(^|[;&|(])[[:space:]]*${gitPush}([[:space:]][^;&|)]*)?" <<<"$GUARD_CMD" | sed -E "s/^[;&|(]?[[:space:]]*${gitPush}//")
}

[[ "${BASH_SOURCE[0]}" == "$0" ]] && guard_main check_push_main
