# Portable setup and rollback

Run from a trusted, permanent checkout of claude-config. Keep its current
name. Both clients use the files in place. An update there changes linked
code immediately. Do not install from a disposable branch checkout.

## Fresh home

Use Bash, Git, jq, Python 3.11 or newer for the full test suite, and a
`readlink` with `-f`. Put `$HOME/.local/bin` on PATH. Install the clients
you use separately. On a machine with existing configuration, first save
the affected files, symlink targets and modes to a private location outside
the repository. Include local settings and any custom hooks.

Keep the [default roots or set absolute overrides](paths.md) before both
installation and use. Explicit agent roots must be existing directories.
CODEX_HOME may be a new absolute path. Use a separate directory for each
client. Run these stages independently so a conflict can be resolved before
proceeding.

1. For Claude and the shared command-line tools run `bash install.sh`.
   It links the scripts, hooks, commands, agents and skills to their matching
   source directories under the configuration root. It links bin entries in
   `~/.local/bin` and merges the two settings overlays. Check `agent-paths config`,
   `agent-paths tickets` and `agent-paths state`. Populate only the
   [private settings](private-settings.md) required by the chosen tools.
2. For Codex run `python3 -B codex/install.py preview`, then
   `python3 -B codex/install.py install` with the same options. The default
   links TDD. Select other [skills](codex.md) explicitly on both commands.
   The installer validates the shared roots without installing Claude.
   For a Codex-only setup run shared scripts directly from the checkout.
3. Start a fresh session. Check skill discovery and review the hook in
   `/hooks`. Never copy approval state from a different machine. Check a
   cached brief with `agent-paths brief TEAM-123` if available. Use local
   fixtures before allowing external operations.

## Ownership and optional dependencies

- Codex uses `~/.agents/skills` links into `skills/` or `codex/skills/`,
  a managed AGENTS.md block, one PreToolUse hook pointing at codex/guard.py
  and a receipt in CODEX_HOME. Project skills, manually installed local
  skills and plugin caches stay separate. Inventory their original sources
  and reinstall only what is needed. Do not copy account files or secrets.
- GitHub publication needs an authenticated gh CLI. Only selected integrations
  need their provider CLIs or settings. Bun is optional for the audit.
  Interactive Codex does not need tmux or wt-lanes.
- No jobs run during Codex installation. The separate macOS Claude option
  `bash install.sh --launchd` loads transcript pruning, plan pruning and
  worktree garbage collection under default roots. Review those destructive
  maintenance policies before opting in. Do not run this option for a test.
- Claude lanes require tmux and a stable wt-lanes checkout. Both wt-gc
  and lane-sweeper source `~/.claude/log-rotate.sh` even with custom roots.
  For a new installation use the wt-lanes installer from its primary tree.
  To repair a dangling helper, preview
  `python3 -B codex/repair_rotation.py "$HOME/.wt-lanes"` and repeat with
  `--apply` after confirming the target. This resolves the primary worktree's
  share/log-rotate.sh. It leaves real files and working links alone and starts
  no maintenance jobs. This link belongs to wt-lanes and survives Codex removal.

## Upgrade or remove

Review the source diff and pending local edits before updating the stable
checkout. Rerun only the stages already selected. The Codex receipt retains
selected skills across upgrades. A missing guide, changed managed block or
hook, or unowned skill conflict stops planning before writes. Save any local
changes outside the managed region and restore the recorded block or hook
before retrying. Never discard an unrecognized local edit.

To remove Codex integration, run `python3 -B codex/install.py uninstall`
from the original checkout. Keep any unrelated user content, local skills
and empty parent directories. JSON formatting can change. Restore a prior
snapshot only after comparing edits made since installation. For a source
rollback, restore the previous revision in the same location and reinstall
the selected options. Remove new optional skills with the newer installer
before switching to a revision that does not recognize them.

Claude removal is a separate decision. Review `uninstall.sh` before running
it, particularly its macOS LaunchAgent removal. It removes checkout links
and leaves local data and generated settings. Restore previously displaced
files from the installer backup in the state root and restore earlier
symlinks and scheduled jobs from your own snapshot.

Rehearse with `bash tests/portable-install.test.sh` and
`bash tests/rotation-link.test.sh`. They use temporary paths containing
spaces, compare both client trees and remove disposable worktrees.
