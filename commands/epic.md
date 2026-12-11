---
description: Pickup epic — confirm story order, spawn next child as single lane.
argument-hint: <EPIC> <BASE-BRANCH> [extra context...]
---

# /epic $ARGUMENTS

Drives an epic as a sequence of single lanes.

An **epic** is a Linear parent issue with one sub-issue per story. Its working copy is a
folder under `$TICKETS_DIR`: `_epic.md` plus `NN-<child>.md` children
carrying per-story detail, and `_epic.md`'s `<!-- epic-stories -->` block is the
authoritative ordered list + dependency DAG (global CLAUDE.md §Ticket Lifecycle). `/epic`
reads that folder, confirms the next story with the user, then spawns it as a normal `wt`
single lane. Re-run `/epic` after each child's PR merges to spawn the next — the command is
resumable; each child's `status:` frontmatter is the progress marker.

Syncs the cockpit to a base branch, folds in any extra context, spawns one lane. Do **not**
edit project source — this command only prepares and spawns.

## 1. Parse

`$ARGUMENTS` = `<EPIC> <BASE> [context...]`:
- **token 1** — `EPIC` (required). An epic folder slug, a path to an `_epic.md`, or any
  child brief inside the folder. Empty → ask, stop.
- **token 2** — `BASE` (required). Base branch to spawn off. `.` = cockpit's current branch.
- **rest** — `CONTEXT` (optional). Free-text notes for the story about to spawn.

## 2. Resolve the epic

```bash
EPIC_FILE=$(wt --print-brief "<EPIC>")
```

`_epic.md` → that's the epic. A child brief → its parent folder's `_epic.md`. A bare slug
that resolves to a single flat brief → wrong command; redirect to `/pickup`. Nothing
resolves → report, stop, point at `/scope`.

Read `_epic.md`'s `<!-- epic-stories -->` block for the ordered story list + DAG, then read
each child's frontmatter (`status:`, `blocked-by:`) — one `grep` over the folder, not a read
per file. Refresh `status:` from Linear first, because a merged PR moves the issue to Done
without touching the file: `for f in <epic-folder>/*.md; do ~/.claude/scripts/linear-brief.py pull "$f"; done`.

## 3. Sync the cockpit to BASE

Skip if `BASE` == `.`.

```bash
git fetch --quiet origin
git rev-parse --verify "origin/<BASE>"   # missing → stop, report
git checkout "<BASE>"
git merge --ff-only "origin/<BASE>"
```

ff-merge fails (dirty tree / diverged) → stop, surface it. Never force.

## 4. Pick the next child + confirm

Classify every child by its `status:` frontmatter:

- `done` / `cancelled` → skip.
- `in-progress` → in flight. Stop and report — don't double-spawn a story.
- `open` / `draft` → candidate.

**NEXT** = the candidate whose blockers are all done/cancelled, lowest `NN` prefix. No
candidate and nothing in flight → epic done; say so, stop.

Print a terse numbered list — `NN  slug  title  status`, marking NEXT — and ask: spawn NEXT,
or stop so the user can re-order / `/rescope` children first? **Wait for "go".** The epic
block's DAG *is* the decomposition; never re-plan it here.

## 5. Fold in context — only if `CONTEXT` non-empty

After "go", `CONTEXT` rides with the child: append it under `## Local notes` in NEXT's brief
file, so the lane reads it on every resume.

## 6. Spawn

```bash
~/.claude/scripts/linear-brief.py state "<NEXT-BRIEF>" in-progress
wt <NEXT-SLUG>
```

The state change (Linear issue and `status:` together) is what marks the child in flight — §4's classification and the
one-story-at-a-time stop condition read it. Normal single lane off the now-current `BASE`:
the brief drives it end-to-end through `/ship-pr`. Branch type defaults to `feature/` —
override with `wt --type <prefix> <NEXT-SLUG>`.

## 7. Report, then stop

> Lane spawned for `<NEXT-SLUG>` (<k> of <N> stories complete) off `<BASE>`. Re-run
> `/epic <EPIC> <BASE>` after its PR merges to spawn the next story. This pane is done.

## Stop conditions

- Missing `EPIC` / `BASE`, or no epic folder found — ask or report, stop.
- Resolved to a single flat brief — stop; redirect to `/pickup`.
- ff-merge failure — surface, stop.
- A child is already `in-progress` — report it, stop. One story in flight at a time.
- User doesn't confirm NEXT — stop; they'll re-order or `/rescope` the child first.
- After spawn — done. Don't follow the lane.
