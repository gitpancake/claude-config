---
description: Refine a ticket brief w/ the user's notes, then push it to Linear. Brief edit only.
argument-hint: <ticket> [free-text adjustments]
---

# /rescope $ARGUMENTS

`$ARGUMENTS` is `<ticket> [optional adjustments]`. First whitespace-separated token = the
ticket (a Linear id, a brief slug, or an epic child's path), rest = adjustment text.

The Linear issue's description is the brief (global CLAUDE.md §Ticket Lifecycle). This
command edits its working copy and pushes the result back to the issue, nothing else.

If only the ticket is given, show the brief then **ask** for adjustments and stop.

## 1. Locate + show

`BRIEF=$(wt --print-brief "<ticket>")`, then `~/.claude/scripts/linear-brief.py pull "$BRIEF"` so the edit starts from
what Linear holds now. A `TEAM-N` with no working copy yet → `pull "<ticket>"` first.
- **Not found** → tell the user to `/scope` it first, stop.
- **Found** → render the file verbatim so the user sees what changes.

## 2. Decide depth

- **Surface edit** — wording, acceptance-criteria additions, scope clarification. Skip §3.
- **Structural change** — new surface area (new vendor / layer / mechanism). Run §3.

Unsure → treat as structural.

## 2.5. Evidence refresh (on request, or when /pickup's staleness check sent you here)

When the user asks to refresh from meetings ("--evidence", "check the calls", or arriving
via /pickup §2.3), pull the delta since the brief was last edited:

```bash
~/.claude/scripts/pocket.py search "<ticket title key terms>" --limit 8
~/.claude/scripts/granola.py notes --since-days <days-since-brief-mtime> --limit 20
```

For each relevant hit newer than the brief's mtime, extract candidate scope changes
and present them /scope §1-style — one per Q, verbatim quote + speaker + recommended
disposition (add to AC / add to Limitations / ignore), affirm or override. Confirmed items
fold into §4's rewrite with inline citations per /scope's provenance rule (`(per <speaker>, <date>
call: "…")`; inferred speakers marked `(speaker inferred)`). No relevant hits → say so and
continue with the user's adjustments alone.

## 3. Codebase exploration (only if structural)

Run `/scope` §2's exploration pass (mirror search, surface area ≤8 files, mechanism honesty,
vendor docs via context7) and its §2e design pass — two sketches, pattern-or-none with the
force named, the maintainability gate; deeper stress-testing → the `grill-with-docs` skill. Never invent
paths/symbols/env vars — "TBD — needs investigation" beats a guess.

## 4. Compose the refined brief

Rewrite the `## Context` and `## Acceptance criteria` sections of the brief. If
structural, add or update `## Surface area` (Mirror / Files to start in / Gotchas) and
`## Design` (shape, pattern + force, rejected alternative, gate answers — per `/scope` §4).
Apply the org's risk callouts where they apply — `~/.claude/org/<org>/preamble.md`.

## 5. Show the diff. Stop.

Render a `-`/`+` diff of the changed lines (note a title change explicitly). **Stop.** Wait
for "go" or further edits. Don't write yet.

## 6. On "go": write the file

Write the refined sections back into `$BRIEF` in place, preserving its frontmatter and any
`## Local notes` (lane scratch, not scope). Re-read the file afterwards to confirm the
markdown survived, then `~/.claude/scripts/linear-brief.py push "$BRIEF"` and return the issue URL.

## 7. Stop conditions

- After §1 if no adjustments given — ask once, stop.
- After diff in §5 — wait for "go".
- After write + push in §6 — done. The ticket is ready for `/pickup <TEAM-N>`.
