---
description: Free-text problem → engineered ticket brief, filed as a Linear issue. Writes on "go".
argument-hint: <free-text problem statement>
---

# /scope $ARGUMENTS

User's standard ask: "scope this out, ready for engineering." Output is a **brief file**
(or, for an epic, an **epic folder with child briefs**) a `wt` lane can pick up without
redoing discovery — it carries the surface area, the mirror reference, the gotchas. Refine
the request, don't restate it.

Linear is the source of truth (global CLAUDE.md §Ticket Lifecycle). This command writes
the brief's working copy under `$TICKETS_DIR` and files it as a Linear issue in the same
step — plus the one `CONTEXT.md` docs-PR in §7 (a throwaway-worktree branch, never a
commit on the cockpit checkout).

If `$ARGUMENTS` is empty, infer the problem from conversation context — what was just
discussed, debugged, or decided. Summarize your interpretation in 1–2 sentences and proceed.
No relevant context either → ask for a problem statement and stop.

## 0. Evidence pass — before the grill

The brief's slots (Requirement / Context / Limitations / AC / Proof) get filled from
evidence, not the user's recollection.

**Discovery is automatic, not user-prompted.** Always run one semantic search of the
transcript corpus on the distilled problem statement — this catches the meeting the user
forgot discussed it:

```bash
~/.claude/scripts/pocket.py search "<problem statement key terms>" --limit 8
```

Results carry `recordingId`/`recordingTitle`/`relevanceScore` + speaker-labelled excerpts.
A relevant hit → pull that recording's detail. Then pull anything the user named or the
request traces to:

- **Granola** (`~/.claude/scripts/granola.py`): the meeting's note + action items. For who-said-what, use
  `granola.py transcript <id> --text` — the note detail's `transcript` field is null in
  practice; the transcript endpoint attributes each line (`me`/`them`, real names once
  speaker tags are set up).
- **Pocket** (`~/.claude/scripts/pocket.py`): the verbatim transcript — the throwaway constraints
  ("oh, and it has to…") live here, not in the summary. Also sweep
  `pocket.py actions` across the topic's window: items shaped "not doing / later / v2"
  are pre-cited Limitations candidates.
- **The originating thread**, wherever the request came in (chat, email, an issue): quote
  the ask in the requester's own words.

Distill an evidence pack:

- Candidate requirements — verbatim quote + speaker. Speaker attribution: named where the
  source names them; an anonymous diarized turn (`SPEAKER_NN`, Granola `them`) may be
  name-inferred from attendees/self-intros but the citation must say `(speaker inferred)`.
- Constraints + success criteria mentioned.
- **Explicitly-deferred items** — who deferred, when (the `actions` sweep feeds this).
- Contradictions: source vs source, or source vs `$ARGUMENTS`.

Search misses and no traceable source → skip silently; §1 grills from scratch as before.
Never fabricate a citation — an uncited AC line is honest, a fake quote is not.

PII: transcripts are raw conversation. The pack stays cockpit-side; only
distilled quotes reach the brief, contact details (emails, phones) stripped.

## 1. Clarify before exploring — grill cadence

If `$ARGUMENTS` is under ~15 words **or** missing any of the below, grill.

**Engine: the `grill-with-docs` skill is /scope's interview loop.** Invoke it here for the
clarification + glossary pass — it owns Design-it-twice cues, `CONTEXT.md` term-pinning, and
domain-vocab discipline. Lanes do not re-grill: this skill is /scope-owned, not lane-owned,
so the brief that ships into `wt` is already sharp.

**Evidence inverts the grill.** When §0 produced a pack, present extractions for
confirm/override instead of interviewing the user's memory:

> Q: Transcript <date> — <speaker>: "needs to work for the other channels too." In scope?
> Recommended: yes. Affirm or override.

One Q per candidate requirement, deferred item, and contradiction (batch the
uncontroversial ones). The user validates, they don't recall — this is what catches the
requirement they forgot they agreed to, before it becomes review round 2. The four
standing questions below still apply; ask only the ones the pack doesn't answer.

**One question at a time. Each Q ships w/ your recommended answer.** User affirms → next Q.
User overrides → record + next. Skip what you can already answer from context.

- **Who hits this**: customer / internal user / engineer?
- **End state** in one sentence.
- **Surface area hint**: workflow / vendor / UI / infra / prompt — even rough.
- **Epic or single ticket?**

Format per Q:
> Q: Who hits this?
> Recommended: internal user (you mentioned ops dashboard). Affirm or override.

Walk decision tree — resolve dependencies one branch at a time. Codebase-answerable Q → grep
instead of asking. Stop when above four resolved + no fuzzy terms remain.

## 2. Codebase exploration — the refinement

This is the part that makes the brief pickable rather than a wishlist.

### 2a. Mirror search (before grep)

A lot of work is "mirror an existing integration for a new vendor" shaped. Find
the structural twin first — name it, and for each layer it touches (workflow / route / model
/ UI / task / tool def) name the mirror's entry-point file, path + one-line reason. Vendor
work → check context7 / official docs for the vendor API; cite the doc section used or
note "no docs found."

### 2b. Surface area (grounded grep)

- Top **≤8 files** to start in, each with a one-line reason.
- Imports / callers of the affected types and functions.
- Project `CLAUDE.md` "Gotchas" entries that apply — quote them verbatim.

### 2c. Glossary check

Scan `CONTEXT.md` (root or per-context via `CONTEXT-MAP.md`) for terms in the request. Term
conflicts with existing definition → call out + resolve before drafting. Fuzzy/overloaded
term ("account" = Customer or User?) → propose canonical, get confirmation, update
`CONTEXT.md` inline. No `CONTEXT.md` yet → create lazily only when first term resolves.
Brief must not ship with terms that contradict glossary.

### 2d. Mechanism honesty

Env vars / secrets, external setup (vendor account, webhook, OAuth app), new infra (background
task, endpoint, collection) — list as prerequisites, flag anything unconfirmed. Never invent
paths, symbols, or env vars. "TBD — needs investigation" beats a guess.

### 2e. Design pass (POSD §11 + GoF) — only for structural choices

A structural decision — new data model, routing-key shape, service boundary, vendor
adapter, error-propagation strategy, a second variant of something that exists once — is
designed here, not in the lane. The lane builds a shape; it does not choose one. The
reference is `~/.claude/docs/design-principles.md` (§Design Patterns for the catalog).

1. **Design it twice.** Sketch ≥2 alternatives before writing the brief. Two bullets each:
   shape, cost, what it makes easy/hard. Pick one and say why. **Even when the answer
   feels obvious, force a second sketch.** First idea is rarely best for hard problems.
2. **Name the pattern, or name "none".** For each alternative, the catalog pattern it is
   (`GoF:Strategy`, `GoF:Adapter`, …) and the **force** that earns it: an axis that varies
   at ≥2 sites (Strategy / State), a construction with ordering rules (Builder), an
   interface we don't own (Adapter), a behavior layered on an unchanged core (Decorator),
   one emitter with listeners it must not know (Observer), a subsystem behind one call
   (Facade — usually the workflow that already exists). No force → no pattern → a plain
   function wins. A pattern the reader has to look up loses to code they can read. Most
   GoF shapes collapse in TypeScript to a function type, a discriminated union, or a
   `Record<Kind, …>` — the brief names that concrete shape, not the diagram.
3. **Maintainability gate** on the chosen shape. One line per item; the answers are the
   `## Design` section. An item you can't answer is a hole in the design, not in the brief.
   - **Reads without comments** (POSD §13 / §18). Every new module, fn, and type is named
     so its intent is the name. A spot where you'd want a comment is a rename or an
     extract, and the brief names it now. A comment is a failure of this gate, not a fix.
   - **Layer.** Read the `## Architecture` section of the repo's root `CLAUDE.md` now and
     quote the line that places this work — never recite a layering from memory. Which
     layer owns the logic, and what each hands the next. Where a repo separates use cases
     from legacy workflows, new logic goes behind the ports, and the legacy path is where
     code moves from, not where new code goes.
   - **Deep, not shallow** (POSD §4 / §5). The new surface's public interface in ≤3 lines,
     and the decision it hides so callers stop repeating it. A wide interface over a thin
     body is the wrong cut.
   - **One canonical home** (PP §11). The knowledge this introduces — a mapping, a rule, a
     format — lives in exactly one named place. Two places is a future drift bug.
   - **Extension point.** Where the next variant goes without editing the existing ones.
     No answer → the abstraction is wrong or premature; say which and pick the plain shape.
   - **Test seam** (PP §48). The unit the automated test drives through its public surface,
     and what it stubs at the edge. Needs a mock of an internal → the boundary is wrong.
   - **Smell sweep.** Adjacent code already showing the smell this shape fixes — the same
     `switch` on kind elsewhere, telescoping params, shotgun surgery across the mirror. In
     scope → cite the refactoring by its catalog name. Out of scope → Limitations, with why.

For reversibility (PP §14): if the chosen approach is hard to back out of (DB column we'd
have to migrate off, vendor we'd have to swap, public type shape), add a `## Reversibility`
section. State: what locks us in, what would force a change, rough escape cost. If the choice
deserves an ADR (hard to reverse + surprising + a real trade-off), say so — `/grill-with-docs`
will offer to write it.

Routine choices (which existing helper to call, which existing table to extend) — one line
in `## Surface area`: `Shape: extends <helper>; no new abstraction.` Skip the rest of §2e.
Reserve the pass for decisions that survive past the PR.

Apply the org's risk callouts where they fit — `~/.claude/org/<org>/preamble.md`.

## 3. Name it — title, area, shape

- **Title** — `Feature:`/`Fix:`/`Improvement:`/`Refactor:` prefix, action-oriented, derived
  from the end state. Never bake an id into the title.
- **Area** — the `<area>/` folder under `$TICKETS_DIR/<project>/` it lands in; reuse one the
  tree already has before inventing another. Ask only if genuinely ambiguous.
- **Shape** — single brief or epic folder, from §1.
- **Slug** — derived from the title per the slug rule (global CLAUDE.md): descriptors, no
  numbers. It is the filename, and the lane's branch name follows it.

## 4. Brief — house style

**Prose style: Write Simply** (paulgraham.com/simply.html). The brief is read by a lane
mid-task and by reviewers months later; reading friction compounds. Short sentences. Plain
words. One idea per sentence. Decode internal shorthand in place ("a tombstone revision,
so history survives"); keep exact technical names (paths, workflows, flags, env vars)
verbatim. Simple words are not less information — every concrete fact the lane needs
(file paths, mirror names, gotcha quotes, prerequisites, citations) stays. Cut only what
doesn't change what gets built. A sentence that needs rereading gets rewritten; a section
with nothing to say gets deleted, not padded. Fancy words that could be plain ones are
clumsy, not precise.

**Single issue** — the house template (global CLAUDE.md §Ticket Lifecycle) plus the three
/scope-only sections, in order:

- `## Requirement` — the user-facing outcome, 2–3 sentences.
- `## Context` — why: the refined problem, mirror reference, decisions from the grill,
  gotchas quoted from project CLAUDE.md.
- `## Surface area` — mirror / ≤8 starting files with one-line reasons / prerequisites +
  unconfirmed mechanisms from §2d. Routine shape → the one `Shape:` line. (/scope-only.)
- `## Design` — only when §2e ran. The chosen shape as concrete TypeScript (the fn type,
  the union, the `Record<Kind, …>`), its pattern name and the force that earns it, the
  rejected alternative and what was worse about it, and the seven gate answers. Name the
  modules and fns the lane will create, so the names are decided before the code. The
  lane builds this shape; `/code-review` holds the diff to it. (/scope-only.)
- `## Acceptance Criteria` — checkboxes, each a testable yes/no. Never "works correctly".
- `## Limitations` — out of scope, each item with its why (the why kills scope creep and
  relitigating).
- `## Proof` — defined now, before work starts. **Manual Tests**: concrete steps + the
  evidence each produces. A step that needs the running app names the environment the repo's
  testing doc uses, never a bare "local": a lane reads "local" as an order to boot a dev
  server on the cockpit machine. The lane produces the screenshots itself, so name the
  screen and the state each one must show.
  **Automated Tests**: the tests the lane will add. If you can't name what would prove
  it works, the AC aren't done — go back to §1.
- `## Signatures` — `@product` approves AC/Limitations/Proof, `@owner` confirms manual
  tests local+prod, `@eng` final. Real names when known, placeholder roles otherwise.
- `## Reversibility` — only when §2e produced one. (/scope-only.)

**Provenance rule** (single issue and epic children alike): an AC line or Limitations
item sourced from §0 carries its citation inline — `(per <speaker>, <date> call: "…")`. Limitations
items name who deferred it and when, so a later review finding that relitigates it gets an
evidence-backed dismissal instead of a judgment call. Uncited lines are fine; fake
citations are not.

**Epic** — a folder: `_epic.md` plus one `NN-<child>.md` per story:

- `_epic.md` = the same template at epic level: Requirement / Context / Acceptance
  Criteria / Limitations / Size & Order (phases, child-linked, fib estimates summing to the
  stated time budget), plus the `<!-- epic-stories -->` block carrying the ordered list and
  the dependency DAG. Design decisions, hazards, and reversibility fold into Context and
  Limitations — no extra sections.
- A child's Requirement and Limitations quote the part of the epic's that the story
  delivers.
- Children carry the deep per-story detail (same section shape as a single issue), sized to
  one context window each. A structural story carries its own `## Design`; a shape shared
  by several stories is decided once in the project Context and each child cites it, so no
  lane re-decides it.
- **Sweep rule**: a brief whose work is "do X across N tenants / N files / N skills" with N > ~5
  is NOT a single ticket — it's an epic with children batched to one context window each
  (a sweep shipped as one ticket exhausts context and respawns on a handoff chain, session
  after session). Slice by batch at scope
  time; never rely on the lane's respawn cap to absorb an oversized brief.
- **The `<!-- epic-stories -->` block IS the dependency DAG** — one `needs:` edge per child.
  `/epic` reads them to pick the next story, so they must be complete before any lane spawns.

## 5. Edit, then show the draft. Stop.

Draft fast, then make one cutting pass before rendering — this is where Write Simply
actually happens. Per sentence: can a plain word replace a fancy one? Can it be shorter
with nothing lost? Does it change what the lane builds? No → cut. Then check the other
direction: could a lane pick this up without asking a question? Missing fact → add it.
Then `## Design`: every pattern named points at its force and a site count; a pattern
named because it is familiar gets cut and the shape becomes a function. Every new name
in it is one a reader understands without a comment.

Last, the `/simplify` pass. It runs for a single ticket and for an epic, over the complete
scope: every brief together, not the one drafted last. Fix what it finds in the draft:

- **Missed simplicity.** A smaller change reaches the same Requirement → scope that one.
- **Reuse.** Code found in §2a or §2b already does part of the work → the brief names it as
  the thing to call. A helper two children would each write → one child owns it and the
  other `needs:` that child.
- **Dead code.** Whatever the change leaves unreachable is listed for deletion in
  Acceptance Criteria.
- **Leftovers.** Text from an approach the grill rejected, or a child, criterion or
  surface-area line the final shape no longer needs → cut.
- **Shortcuts.** A criterion that is not a yes/no test, a Proof step with no evidence, a
  surface-area path never grepped, a mechanism asserted without reading it (§2d) → do it
  properly now.

Render the full draft(s) — title, area, body(ies), and for an epic the story list + DAG.
**Stop.** Wait for "go" or edits. Do not write yet.

## 6. On "go": write the brief

Write `$TICKETS_DIR/<area>/<slug>.md` (single), or the epic folder
`$TICKETS_DIR/<area>/<epic-slug>/` with `_epic.md` + one `NN-<child>.md` per story. Every
file gets the frontmatter from global CLAUDE.md §Shapes & template: `slug`, `area`,
`status: open`, `shape`, and `created:` from one `date -u +%Y-%m-%dT%H:%M:%SZ` call reused
across the batch — run the command, never compose the timestamp yourself. §0 fed the brief →
also set `evidence: grounded`, so review rounds per PR can be compared against uncited
briefs. Re-read each file after writing to confirm the markdown survived.

Then file every file just written, in one call:

```bash
~/.claude/scripts/linear-brief.py file <path>...
```

It creates one issue per brief (project = the repo, label = the area, an epic's children
as sub-issues of `_epic.md`'s issue) and writes `linear: TEAM-N` into each frontmatter. A
create that fails → report the error and the unfiled paths; never report a ticket as
filed without its id. Return:

> `TEAM-N` filed — `<url>`. Run `/pickup TEAM-N <base>` to start a lane.

For an epic:

> `TEAM-N` filed with `<N>` sub-issues — `<url>`. Run `/epic <epic-slug> <base>` to
> review story order and spawn the first child lane.

## 7. Ship the glossary edit — if §2c touched `CONTEXT.md`

`CONTEXT.md` is a **project-repo file**, and a repo with a protected `main` rejects a
direct push — a commit on the cockpit's local `main` strands
as unpushable noise that lanes (branched off `origin/main`) never see and that wedges every
`wt`/`/pickup` fast-forward. **Never commit to the cockpit's checkout.** Land the pin on
origin via a docs-only PR from a throwaway worktree:

```bash
[ -n "$(git -C "$REPO" diff --name-only -- CONTEXT.md)" ] && {
  git -C "$REPO" fetch -q origin main
  BR="docs/pin-<first-term-slug>"   # slug from the pinned term, no ids
  TMP=$(mktemp -d)
  git -C "$REPO" worktree add -q "$TMP" -b "$BR" origin/main
  cp "$REPO/CONTEXT.md" "$TMP/CONTEXT.md"
  git -C "$TMP" add CONTEXT.md
  git -C "$TMP" commit -q -m "docs: pin <terms> in CONTEXT.md glossary"
  git -C "$TMP" push -qu origin "$BR"
  gh pr create -R <owner/repo> --head "$BR" \
    --title "docs: pin <terms> in CONTEXT.md glossary" \
    --body "Glossary-only: pins <terms> from a /scope grill. No code changes."
  gh pr merge -R <owner/repo> "$BR" --auto --squash
  git -C "$REPO" worktree remove -f "$TMP" && git -C "$REPO" branch -D "$BR"
  git -C "$REPO" checkout -- CONTEXT.md
}
```

- Copy the **whole file** — `CONTEXT.md` is glossary-only by contract, so every uncommitted
  line in it is a pin that belongs in the PR. Never stage anything else.
- The final `checkout -- CONTEXT.md` restores the cockpit tree clean (a dirty tracked file
  blocks the next fast-forward); the pin returns on the next `git pull` after the PR merges.
- Where auto-merge is enabled and repo checks are docs-tolerant, `--auto` lands it; if
  `--auto` errors, report the PR link and leave it — never bypass checks, never commit to
  `main` as a fallback.
- This docs-only PR needs no brief of its own — a glossary pin is not a ticket.
- No `CONTEXT.md` change this run → skip silently.

## Stop conditions

- After §1 clarifying questions — wait for answers.
- After §5 draft — wait for "go".
- After §6 write — done. The user runs `/pickup <id>` (or `/epic <project>`) next. The §7
  `CONTEXT.md` docs-PR is the only project-repo write; never edit code from this command.
