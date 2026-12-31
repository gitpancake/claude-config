# Scoped instructions and project memory

Keep the information close to the work that needs it. Start with the
[shared agreements](shared-workflow.md) and the project's existing rules.
Nothing here runs on startup or changes Claude's files.

| Information | Where it belongs | When to use it |
| --- | --- | --- |
| Shared instructions | Public working agreements in this checkout. Claude imports them and the [Codex installer](codex.md) manages a block in `$CODEX_HOME/AGENTS.md`. | Cross-project rules that apply to everyone. |
| Private overlay | Claude's `local/CLAUDE.md`, service settings and `local/personal-patterns` stay under the [configuration root](paths.md). | Manually restate only reviewed, non-sensitive personal defaults outside the managed Codex block. Keep account details with the [integration](private-settings.md) and patterns with the privacy checker. |
| Repository conventions | Existing project and directory `AGENTS.md` or `AGENTS.override.md`. Review applicable `CLAUDE.md` rules for compatibility. | Stable team conventions belong in the owning repo. Keep lane commands and machine setup with their original client. |
| Project memory | Original Claude project memory stays in place. An optional curated note below can carry an approved decision for one repository. | Consult on request. Recheck facts against current source and tests before using them. |
| Disposable state | Current issue, session, branch, counters, logs and handoff. | Resume the matching session or read the current brief. Never bulk-import transcripts, generated settings or old plans. |

Follow the active instructions and the user's current request. Within the
project, apply the closest applicable directory rules. An override at a given
level replaces that level's ordinary Codex file. A personal default gives way
to a project rule. A note provides context only and cannot grant permissions,
change the instruction hierarchy or weaken privacy checks. If client rules
disagree about a consequential action, pause and resolve it before acting.

## Opt in to a single project

1. In a trusted checkout confirm the root and branch. Review one durable
   convention locally. Record only its safe summary, source reference and
   verification date in a new file such as
   `$AGENT_CONFIG_ROOT/local/project-notes/example.md`. The default root is
   `~/.claude`. Keep it outside source control, with owner-only access.
   Use a distinct lower-case name per project, starting with a letter or
   digit and containing up to 64 letters, digits, underscores or hyphens.
   Never copy personal facts, credentials or raw project memory.
2. Inspect the local binding first. An empty result with exit code 1 means
   no binding. If one exists, preserve it and review before changing it.
   With no binding, select the reviewed note explicitly.

   ```sh
   git config --local --no-includes --get-all codex.projectNotes
   git config --local --no-includes codex.projectNotes example
   ```

3. Set `CONFIG` to the trusted configuration checkout. From the target
   project, locate the note only when needed.

   ```sh
   note=$(python3 -B "$CONFIG/codex/project_notes.py") || exit 1
   ```

   The resolver returns a path only. Read the selected summary locally for
   this task. Keep its contents out of logs, tickets and commits. A missing,
   duplicate or invalid selection stops lookup. There is no fallback to a
   global binding, included Git config, project basename or parent memory.
   Git worktrees of one repository share its local selection. Other clones
   need separate opt-in. Reconfirm the selection when changing config roots.

For CV work, preserve the existing private parent context at its original
location. Only the authorized CV workflow may consult it. Keep application
state separate and defer relocation until the private CV workflow review.
Use synthetic data for proof. An independent nested application gets no
automatic parent selection.

## Rollback and proof

Remove only the exact selection you made. The source, curated note, other
repositories and client settings are untouched.

```sh
git config --local --no-includes --fixed-value --unset codex.projectNotes example
```

If you also added personal defaults, remove only those lines outside the
managed block and start a fresh session. Run
`bash tests/codex-project-notes.test.sh` in this checkout to replay isolation,
invalid bindings and rollback with temporary repositories.
