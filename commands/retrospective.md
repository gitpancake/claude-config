---
description: Retro on completed integration/feature. GH PRs + git + local ticket tree → markdown retro.
argument-hint: <integration-name or free-text scope>
---

# /retrospective $ARGUMENTS

Data-driven retrospective on a completed feature or integration. Pulls from GitHub PRs, git commits, and the ticket briefs under `$TICKETS_DIR` (working copies of the Linear issues) to build a structured retro, then writes it to disk.

If `$ARGUMENTS` is empty, infer from conversation context — what integration or feature was just discussed, shipped, or closed. State the inferred scope in one sentence and proceed to §1. If no context either, ask and stop.

## §1. Scope

Parse `$ARGUMENTS` for:
- **Integration/feature name** (e.g., "Stripe checkout", "SSO") — required.
- **Date range** — if not given, default to last 3 weeks.
- **Repo path** — if not given, check `$PWD`, then scan `$CODE_DIR/`.

If name is missing or ambiguous, ask what's needed to pin it down and stop until answered. Don't proceed to §2 with a vague scope — the git and PR queries depend on having a concrete keyword set.

Print the resolved scope + date range before continuing:

```
Scope:  <name>
From:   <start-date>  To:  <end-date>
Repo:   <path>
```

## §2. Data collection (parallel)

Run all in parallel. Use the resolved name to build keyword search strings.

- `gh pr list --state all --limit 200 --json number,title,state,createdAt,mergedAt,headRefName,additions,deletions,closedAt,body --search "<keywords>"` — all PRs matching the integration name.
- `git log --all --since="<start>" --until="<end>" --oneline --decorate` — full commit timeline in window.
- `git log --all --since="<start>" --until="<end>" --format="%H %ad %s" --date=short | grep -iE "revert|rip|strip|drop|remove|undo|abandon"` — rework signals.
- `grep -rli "<keywords>" "${TICKETS_DIR:-$HOME/.claude/tickets}" --include='*.md'` — briefs and epics at every stage; read the strong matches in full.

Gracefully skip any source that's unavailable (no `gh` auth, no ticket tree, no git history). Note what was skipped.

## §3. Analysis

Compute from raw data. Don't infer what you can count.

### 3a. PR stats

Compute: total matched, merged, abandoned (closed-not-merged), still open, abandon rate,
median time-to-merge, total lines changed.

### 3b. Timeline phases

Group PRs by week or natural cluster (gaps > 5 days = phase boundary). Name each phase by its dominant theme — derive from PR titles and commit messages, not vibes.

### 3c. Architectural pivots

Identify abandon→replace chains: a PR that closes without merge, followed within 2 weeks by a new PR covering the same area with a different approach. Each chain = a "what went wrong" candidate. Name the pivot: "Abandoned X, replaced with Y."

### 3d. Rework signals

List every commit or PR matching the rework grep from §2. Cluster by affected area. High-density clusters signal a design that needed iteration.

### 3e. Mega PR detection

Flag any PR with:
- >1000 lines changed, OR
- >3 ticket IDs in title or body.

These are scope-creep or "we got scared to split this" signals.

### 3f. Author distribution

Group branches by prefix convention (e.g., `agent/`, `feature/`, `fix/`). There is no assignee data — derive ownership from branch prefix + commit author.

## §4. Draft retro

Structure per `~/.claude/docs/retro-template.md` — that file is the contract (sections,
evidence rules, tone).

Present the draft to the user. **Stop. Wait for feedback before writing it.**

## §5. Write the retro

After user explicitly approves (or says "ship it", "looks good", "go"):

1. Write the approved content to `~/Documents/retros/<slugified-name>-<YYYY-MM-DD>.md`
   (create `retros/` if needed), H1 `Retro: <Integration Name> — <YYYY-MM-DD>`.
2. Report the path.

Asked for a shareable page instead → publish it as an artifact and hand back the link.

## §6. Save to memory

After publishing, save a reference so future planning runs can find this:

```
Retro: <Integration Name>
Date:  <YYYY-MM-DD>
Path: <local path>
Key pivots: <1-2 sentence summary>
```

Write to `~/.claude/retros/<slugified-name>.md` (create `retros/` dir if needed). Note in the terminal: "Saved reference at ~/.claude/retros/<file>."

## Stop conditions

- §1: scope ambiguous → ask, stop, wait for answers.
- §4: after presenting draft → stop. Do not write it without explicit approval.
- Never auto-publish. Never skip the §4 draft review.
