---
description: Commit + push + open PR + review it with /code-review. Pass PR# for review-only.
model: sonnet
---

# /ship-pr $ARGUMENTS

Commit → push → PR → `/code-review` on the branch diff (see
`~/.claude/docs/lane-protocol.md` for the lane's review loop). Work lives in repo +
`$TICKETS_DIR`.

## 0. Pre-flight (parallel)

First `git fetch origin <base>` (`<base>` = `main`, or the parent for `*/slice-N`
branches), so `origin/<base>` is current. Then run in parallel and cache outputs — §2.5 +
§3 reuse, never re-run (§2 refreshes `LOG_LINES` + `DIFF_STAT` if it rebases):
- `git status --porcelain`
- `git branch --show-current`
- `git rev-parse --abbrev-ref --symbolic-full-name @{u}` (allow failure)
- `git log --oneline origin/<base>..HEAD` → `LOG_LINES`
- `git diff --stat origin/<base>...HEAD` → `DIFF_STAT`
- `gh pr view --json number,url,state,title 2>/dev/null`

**Stop conditions** (report, wait):
- On `main`/`master` → refuse.
- No commits ahead AND clean AND no PR → ask what was meant.

**Lane gate**: in a `wt` lane (cwd under `.claude/worktrees/`), /ship requires the
pre-ship self-review from `~/.claude/docs/lane-protocol.md` §Pre-ship self-review to have
run: hygiene pre-check done, ≤3 `/code-review` rounds, only `in-scope-blocking` findings fixed
(each with a failing test first), the rest logged, fix commits squashed into their slice.
Not run yet → run it now, then continue. `.claude/preship-rounds` > 3 → stop and report;
that is a protocol breach, not a reason to keep fixing. Cockpit sessions skip this.

## 1. Commit (only if dirty)

Conventional-commit subject ≤50 chars (`feat:`/`fix:`/`refactor:`/`chore:`/etc.). Body only
when "why" isn't obvious from the diff. Stage explicitly — never `git add -A` blind. Unsure
→ ask. Never bypass hooks. Pre-commit fails → fix root cause, new commit, no `--amend`.

Clean + commits ahead → skip to §2.

Branch has commits titled `Fix pre-ship review findings round N` (or any fix-of-a-fix
aimed at an unpushed slice) → squash them into the slice they correct first
(lane-protocol §Pre-ship step 4). Never squash commits that are already on the remote.

## 2. Push

**Rebase before the first push.** A squash merge can silently undo a change that merged
into the base while this branch was open (a whole-file rewrite merges "clean"), and only a
rebase puts the lost line in the diff `/code-review` reads.

1. No upstream (§0 `@{u}` empty), `<base>` is `main`, and the branch is behind
   `origin/main` → `git rebase origin/main`. Otherwise skip: a stacked `*/slice-N` branch
   would replay its parent's old commits, and a pushed branch is `/rebase-all`'s job.
2. Conflicts: resolve and escalate by the rules in `commands/rebase.md` §4 (trivial →
   resolve; anything else → stop, surface the files, do not push).
3. After a rebase, re-run the `LOG_LINES` and `DIFF_STAT` commands from §0. `/code-review`
   in §4 reviews the rebased diff. A clean replay needs no local re-verify.

**Before each push**, including retries and lane follow-ups, scan outgoing commits,
author metadata and PR text for secrets and personal data. Run the following as a
separate read-only step from the target checkout. Use the intended OWNER/REPO.

```sh
python3 -B "$(agent-paths config)/scripts/github-preflight.py" OWNER/REPO
```

Stop on failure. Include the returned account, repository, visibility, permission,
branch and commit plus the scan result when requesting approval. Check the
account against the intended owner or authorized collaborator. Access alone
does not authorize publication. Repeat after any change to the destination,
account or commit. Never combine this check with the push in one request.

Then `git push -u origin HEAD`. Branch already pushed → never force-push without the
confirmation `commands/rebase.md` §5 requires. Rejected → `git pull --rebase`, resolve,
push again. Surface conflicts; don't resolve silently.

## 3. PR body — repo template first, always

**If `.github/PULL_REQUEST_TEMPLATE.md` exists, the body MUST use its sections verbatim —
every heading present, genuinely filled in (`N/A` + one-line justification beats omitting a
section), none replaced or renamed.** Swapping template sections for ad-hoc headings is
what gets a PR bounced. Org-specific section notes: `~/.claude/org/<org>/preamble.md`. Depth inside the sections scales with diff size/risk.

**Either way, the body ends with `Closes TEAM-N`** when the brief carries a `linear:` id
(`grep -h '^linear:' "$(wt --print-brief <branch-slug>)"`). Linear's GitHub integration
links the PR from it and moves the issue to Done on merge.

**No template in the repo** → compose: the Linear issue URL, `## Summary` with `### Changed` +
`### Preserved` (blast-radius reassurance), tests (automated + manual verification for
non-trivial diffs). Scale depth to the diff — a platform/integration PR earns full
test/manual-steps detail; a small fix doesn't. Derive bullets from the **cached**
`LOG_LINES` + `DIFF_STAT` from §0 — don't re-run git. Abstract, don't restate.

**Prose style: Write Simply** (paulgraham.com/simply.html) — same doctrine as brief
content. Ordinary words, short sentences. The reviewer's energy should go to your
reasoning, not your prose. Keep exact technical names verbatim (paths, flags, table and
column names). Write it long, then cut: a first draft is mostly redundancy, and length
reads as thoroughness only to the person who wrote it.

**Cut repetition, never evidence.** Template headings, the counts a persisted-schema
change owes, and pasted output proving a manual test all survive any trim — evidence does
not compress into a claim. What goes: scaffolding, restatement of the diff, and the same
point made three times.

**Lead with the decision the reviewer must make, not with what you built.** State the
change's downside in full and in plain words, at the top. Shortening is never a reason to
soften the paragraph a reviewer most needs, and never write to talk an automated gate into
passing — a gate exists because someone should look.

Then `gh pr create`:
- `--title`: action-oriented, ≤70 chars, no id prefix — the id rides in the body's
  `Closes TEAM-N` line.
- `--body` from shape above via heredoc.
- `--base` usually `main`; for `*/slice-N` branches infer parent from `git log`, confirm
  if ambiguous.
- `--draft` only if obviously incomplete (TODO commits, failing local checks, or a
  manual test from the brief's Proof not yet run — a lane runs those itself, per
  `lane-protocol.md` §Manual testing, and never writes "needs a human" in the body).

Capture URL. Brief carries a `linear:` id → `~/.claude/scripts/linear-brief.py state TEAM-N in-review`.

## 4. Review

No review bot, no `@`-tag, nothing to poll: review is `/code-review` in this session on the
branch diff (`origin/main...HEAD`), or on `$PR_TARGET` when one was passed.

- **Cockpit run** — run it, report the findings, then stop (§6). No fixes without a "go".
- **`wt` lane** — run it, fix every finding (blockers → nits) on the PR branch, commit +
  push, then `lane-done.sh`. Mechanics and stop conditions: `lane-protocol.md`.

Human comments arriving on the PR later are a separate pass: `/address-feedback`.

## 5. Report — terse

```
PR: <url>
Review: <N findings from /code-review | clean>
```

Clean nothing-to-do → say so in one line.

## 6. Stop

Cockpit sessions only: do not auto-fix. Do not amend the PR description. Do not request
reviewers. User decides. Single-character blocker spotted (typo, obvious null guard) →
call out exact fix, still wait for "go" before editing.

In a `wt` lane, /ship-pr returning is NOT the end of the lane — the lane continues into the
review loop per `~/.claude/docs/lane-protocol.md`.
