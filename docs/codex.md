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
| Direct Git pushes | The dispatcher checks protected destinations unless disabled by project policy. | Reuse push-main with the local exception below. |
| Database and pipeline commands | pg-set and tail-pipe run through the dispatcher. | Reuse the standalone checks for psql, pgcli, follow mode and app pipelines. Claude background flags have no equivalent here. |

For a direct push from the current checkout, both adapters check the branch
when the refspec is omitted or includes standalone `HEAD`. On `main` or
`master`, use an explicit topic destination such as `HEAD:feature` or
switch to the topic branch before pushing. The private exception below
requires its exact command.

### Permission sources and fallback controls

- Claude's tracked settings allow Bash in auto mode and deny direct force pushes,
  main/master pushes and hard resets. Codex checks those direct command forms
  in PreToolUse. Native sandbox and approvals govern other access.
- Claude merges private global and lane overlays into generated settings.
  Review private denies locally for native Codex rules before using the same
  services. No generated files, local allow lists or plugin overrides are imported.
- Claude's guards.json and project CLAUDE_GUARDS_DISABLED control its dispatcher.
  Codex uses a fixed interactive subset. For a private checkout, optionally
  create `$CODEX_HOME/private-push.json` (default `~/.codex/private-push.json`)
  mapping its canonical absolute root to its single origin push URL.
  Use credential-free URLs only. For example,
  `{"/work/private": "git@example.invalid:team/private.git"}`.
  Only `git push origin HEAD:main` from that root qualifies. Missing or invalid
  entries grant nothing. The owner must verify repository visibility.
- Claude's PreToolUse lane-main and active state, Notification waiting state,
  Stop idle and precheck, SessionEnd handoff cleanup and reaper,
  PostToolUse context nudge and UserPromptSubmit active state stay with Claude.
  Use native interactive session status and context controls. For the remaining
  UserPromptSubmit debug router, request debugging explicitly in Codex.
- Unsupported events delivered to this adapter are blocked. Unmatched tools
  remain subject to native controls. Keep the Git pre-commit privacy check
  and CI enabled.

This is an accidental-edit guard. It cannot inspect arbitrary shell writes,
aliases, indirect pushes, MCP tool effects, or tools that do not emit the
matched events. Keep the sandbox and repository branch protections enabled.

## GitHub publication preflight

From the checkout you intend to publish, run
`python3 -B "$(agent-paths config)/scripts/github-preflight.py" OWNER/REPO`
as a separate read-only step before requesting a push. Use the repository
specified for the task. The shared scripts must be installed via `install.sh`,
or run the script directly from the configuration checkout.

The check accepts one matching GitHub.com fetch and push URL, verifies the
canonical repository, visibility and signed-in account’s write role, and
prints the current branch and full commit ID. It reports ownership separately
so a collaborator with write access is never presented as the owner. Confirm
that a collaborator is intended before proceeding. The GitHub CLI account
can differ from Git’s SSH identity. The check does not test an actual push,
override branch protections or grant approval. Keep all privacy checks.

## Removal

Run `python3 codex/install.py uninstall` from the same checkout. A local
`workflow-install.json` receipt records owned links, the generated instruction
block and the hook entry. Unrelated settings and text outside the block remain.
A changed managed block or hook stops the operation before writes. Save your
edits separately and restore the managed section before retrying. Replaced
skill links are left alone. No Claude files are installed or removed.

## Interactive briefs

Add `--briefs` to preview and install for the optional [briefs skill](../codex/skills/briefs/SKILL.md).
Try `$briefs scope this change` or `$briefs pick up TEAM-42`.
Use a separate line such as `**Repository** sample` in the Linear description.
Pickup requires a matching checkout directory, named branch and exact Linear
project in TICKETS_DIR. Confirm the remote identity during discussion.
Claude's /scope and /pickup remain available.

## Interactive shipping and feedback

Pass `--shipping` to preview and install for the optional [shipping skill](../codex/skills/shipping/SKILL.md).
Use `$shipping simplify this branch`, `$shipping prepare this PR` or
`$shipping address feedback on PR 42`. For review alone use the
[read-only review procedure](codex-review.md). Claude's ship-pr and
address-feedback commands remain unchanged.

The local check path runs only the supplied repository checks. Publication
requires an explicit GitHub destination, clean pinned review and named topic
branch. The helper supports one GitHub.com origin and an existing local
tracking ref for the base. Use the native tools for other host configurations.
Run `bash tests/codex-shipping.test.sh` for isolated replay with fake remotes.

## Optional integrations

Pass `--integrations` to preview and install for the [integration guide](../codex/skills/integrations/SKILL.md).
Use `$integrations draft a Buffer post locally` or ask for a specific service.
Only the selected guide is needed. The optional check helper previews by default.
Remote reads require `--read`. No additional Sentry installation is needed
where the existing CLI skill is already available.

## Additional workflows

Add `--workflows` to preview and install for the [workflow index](codex-workflows.md).
Use `$workflows diagnose` or `$workflows handoff` for one focused procedure.
TDD, brief and shipping operations retain their own entry points.

See the [capability review](codex-discovery.md) before adding providers.
See the [parity release checklist](parity-checklist.md) for coverage and remaining gaps.
