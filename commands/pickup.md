---
description: Pickup a Linear ticket — pull its brief, sync base, fold context, spawn wt lane.
argument-hint: <TICKET> [BASE-BRANCH] [--fork] [extra context...]
---

# /pickup $ARGUMENTS

Wraps `wt` for the common pickup: pull the Linear issue into its working copy, sync the
cockpit to a base branch, fold in any extra context, spawn the lane. Do **not** edit project
source — this command only prepares and spawns.

## 1. Parse

`$ARGUMENTS` = `<TICKET> [BASE] [--fork] [context...]`:
- **token 1** — `TICKET` (required). A Linear id (`TEAM-N`), a brief slug, or an epic folder
  name. Empty → ask, stop.
- **token 2** — `BASE` (optional, default `main`). Base branch to spawn off (or land onto —
  see §4). `.` = use the cockpit's current branch as-is. Token 2 is BASE only when it's `.`
  or names a real branch (`git rev-parse --verify --quiet "origin/<token2>" ||
  git show-ref --verify --quiet "refs/heads/<token2>"`); anything else means BASE was
  omitted → `BASE=main`, and token 2 onward is context. `/pickup fix-auth-timeout` → `BASE=main`,
  synced to latest `origin/main` in §4.
- **`--fork`** (optional flag, anywhere after token 2) — force fork-off mode even when BASE
  is already checked out elsewhere. See §4.
- **rest** — `CONTEXT` (optional). Free-text notes for the lane.

## 2. Locate the brief

```bash
~/.claude/scripts/linear-brief.py pull "<TICKET>"        # only when TICKET is TEAM-N
BRIEF=$(wt --print-brief "<TICKET>")
~/.claude/scripts/linear-brief.py pull "$BRIEF"          # only when TICKET is a slug and BRIEF carries `linear:`
```

`pull` refreshes the working copy from the issue, and creates it when the issue was
written in Linear and has no file yet. `wt --print-brief` is the one resolver `wt` itself
uses (Linear id → slug → epic folder name) — don't re-implement the lookup. The lane reads
`BRIEF` on every resume and plans slices from it as-is.

- **Non-zero exit / no path printed** → no such ticket; tell the user to `/scope` it, stop.
- **`BRIEF` has no `linear:` id** → it was never filed. Run `~/.claude/scripts/linear-brief.py file "$BRIEF"` and
  continue.
- **`basename "$BRIEF"` == `_epic.md`** → it's an epic, wrong command. Stop and point at
  `/epic <TICKET> <BASE>`.
- **The brief is a child inside an epic folder** and the user seems to be working the whole
  epic → mention `/epic <epic-slug> <BASE>` confirms story order; proceed here only if they
  explicitly want this one child.

## 2.3. Staleness check — only when scope may have drifted

Scope drifts in meetings between /scope and /pickup. Gate on the brief itself: run the check
only when its frontmatter carries `evidence: grounded` OR the file's mtime is older than 5
days (`find "$BRIEF" -mtime +5`). Otherwise skip — the common fresh-ticket path spends
nothing here.

When gated in:

```bash
~/.claude/scripts/pocket.py search "<ticket title key terms>" --limit 5
```

A hit whose `recordingDate` postdates the issue's `updatedAt` and plausibly touches this
scope → surface it and ask:

> `<recordingTitle>` (`<date>`) discussed this after the brief was last edited —
> `/rescope <TICKET>` first, or proceed as scoped?

Wait for the answer. Misses, older hits, or gate not met → continue silently. This check
never edits the brief — that's `/rescope`'s job.

## 3. Fold in context — only if `CONTEXT` non-empty

Append to `BRIEF` under `## Local notes` (create that section at end of file if missing):

```
### Pickup note — <ISO-8601 date>
<CONTEXT>
```

It rides with the brief — the lane reads it, and it survives `/handoff`.

## 4. Resolve mode — fork-off vs onto

Two modes:

- **fork-off** (default for `main` / `master` / `develop` / `staging`, or when `--fork`
  passed): cockpit syncs to BASE, `wt` branches `<type>/<TICKET>` off BASE. Commits land on
  the new branch.
- **onto** (default for feature-branch BASE already checked out in another worktree):
  cockpit is untouched, `wt --branch <BASE> <TICKET>` reuses that worktree. Commits land on
  BASE itself — the right shape for "more commits on an open PR."

### Detect

```bash
existing_wt=$(git worktree list --porcelain \
  | awk -v b="refs/heads/<BASE>" '/^worktree /{w=substr($0,10)} /^branch /{if($2==b){print w; exit}}')
```

- `existing_wt` non-empty AND `--fork` not set AND BASE not in `main|master|develop|staging`
  → **onto mode**. Announce pivot:
  > BASE `<BASE>` checked out at `<existing_wt>` — landing commits onto BASE itself.
  > Override w/ `--fork` to branch off instead.
- Otherwise → **fork-off mode**. Continue below.

### Fork-off: sync the cockpit to BASE

Skip if `BASE` == `.`.

```bash
git fetch --quiet origin
git rev-parse --verify "origin/<BASE>"   # missing → stop, report
git checkout "<BASE>"
git merge --ff-only "origin/<BASE>"
```

ff-merge fails because BASE has local-only commits (diverged, clean tree) →
`git rebase "origin/<BASE>"` and continue; report the rebased commits in the final
message. Rebase hits conflicts → `git rebase --abort`, stop, surface. Dirty tree →
stop, surface. Never force-push, never discard local commits.

### Onto: skip cockpit sync

Cockpit ff-merge would fail anyway (git refuses to check out a branch held by another
worktree). Skip §4 sync entirely. Existing worktree is the source of truth; `wt` will
reuse it as-is.

## 5. Spawn the lane

Run via the Bash tool — opens a new tmux window w/ claude in autonomous mode.

- **fork-off**:
  ```bash
  wt --base <BASE> <TICKET>
  ```
  Branches `<type>/<TICKET>` off `BASE`, creates worktree + per-lane port. `--base` is
  required even after the cockpit sync — without it `wt` defaults to origin's default
  branch, not the cockpit HEAD. For `BASE` == `.` use `--base HEAD`. Branch type defaults
  to `feature/` — for `fix/` or `refactor/`, run `wt --type <prefix> --base <BASE> <TICKET>`
  directly.

- **onto**:
  ```bash
  wt --branch <BASE> <TICKET>
  ```
  Reuses existing worktree of `<BASE>` (line 296 of `wt` auto-detects). Lane reads `BRIEF`,
  commits land on `<BASE>`.

Then mark the ticket in flight: `~/.claude/scripts/linear-brief.py state "$BRIEF" in-progress`.

Report, then stop:

> Lane spawned (`<mode>`) on `<BASE>`. Autonomous dev loop running in new tmux window. This pane is done.

## Stop conditions

- Missing `TICKET` — ask, stop. (Missing `BASE` is not a stop — defaults to `main`.)
- No brief for `TICKET` — report, stop and point at `/scope`.
- Cockpit sync unrecoverable (fork-off mode): dirty tree, or rebase conflict after
  abort — surface, stop. (Clean divergence auto-rebases, not a stop.)
- After spawn — done. Don't follow the lane.
