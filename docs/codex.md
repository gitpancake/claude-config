# Interactive Codex setup

Use a stable checkout. The installer links skills directly to this repository.
Moving the checkout or removing a worktree breaks those links.

```bash
python3 codex/install.py preview --cohere
python3 codex/install.py install --cohere
```

Omit `--cohere` to install only TDD. Repeating the install retains previous
selections. Cohere's API examples also need the existing `agent-with-settings`
helper and private [settings](private-settings.md). No keys are copied.

Start a new Codex session. Use `/skills` to find the selected skills, or mention
`$tdd` or `$cohere`. Open `/hooks` to review the PreToolUse registration and its
script before trusting it. Until approved, Codex skips the hook. Review changes
to the checkout as well. Codex trusts the hook definition, which refers to a
script on disk.

The shared instructions live in [shared-workflow.md](shared-workflow.md).
Claude imports them. The Codex installer refreshes its managed section in
`$CODEX_HOME/AGENTS.md` (default `~/.codex`) and merges one hook into
`hooks.json`. Rerun after changing shared instructions. It never changes
`config.toml`, trust or sandbox settings. Avoid registering the same hook in
TOML. Skills go under `~/.agents/skills`.

## What the guards check

| Operation | Claude | Codex after hook approval |
|---|---|---|
| File edits | In a linked worktree, deny writes into another checkout of the same Git repository. Allow unrelated scratch paths. | For apply_patch, check every add, update, delete and move destination. Require the current worktree or, outside Git, the current directory. Reject unsupported patch formats. |
| Direct Git pushes | The existing dispatcher checks protected branch destinations unless disabled by project policy. | The Bash adapter uses the same push check. It does not inherit Claude exceptions. Use a topic branch and PR for protected branches. |
| Other tools | Existing Claude settings and lifecycle hooks still apply. | Sandbox and approval settings remain in force. No Claude lifecycle, database or pipe hooks are installed. |

This is an accidental-edit guard. It cannot inspect arbitrary shell writes,
aliases, indirect pushes, MCP tool effects, or tools that do not emit the
matched events. Keep the sandbox and repository branch protections enabled.

## Removal

Run `python3 codex/install.py uninstall` from the same checkout. A local
`workflow-install.json` receipt records owned links, the generated instruction
block and the hook entry. Unrelated settings and text outside the block remain.
A changed managed block or hook stops the operation before writes. Save your
edits separately and restore the managed section before retrying. Replaced
skill links are left alone. No Claude files are installed or removed.
