---
name: to-issues
description: 'Plan/PRD/spec → tracer-bullet vertical tickets filed in Linear. Trigger: convert plan/create tickets/break down work.'
---

# To Issues

Break a plan into independently-grabbable tickets using vertical slices (tracer bullets),
filed as sibling Linear issues, each with its brief under `$TICKETS_DIR` (global CLAUDE.md
§Ticket Lifecycle).

This is the *decomposition* job: take a plan that already exists (in conversation, or a
written brief) and split it into sibling slice tickets. It is distinct from `/scope`, which
engineers a single brief — or a whole project-epic — from free text. If the work is one
sequenced epic, use `/scope`'s epic mode instead; `to-issues` produces a flat set of sibling
briefs in one area.

## Process

### 1. Gather context

Work from whatever plan is already in the conversation context. If the user passes a ticket
reference (a slug or epic folder name) as an argument, read that brief first.

### 2. Explore the codebase (optional)

If you have not already explored the codebase, do so to understand the current state. Ticket
titles and descriptions should use the project's domain vocabulary and respect ADRs in the
area you're touching.

### 3. Draft vertical slices

Break the plan into **tracer bullet** tickets: each a thin vertical slice through ALL
integration layers end-to-end (schema, API, UI, tests) — never a horizontal slice of one
layer. A completed slice is demoable or verifiable on its own; prefer many thin slices
over few thick ones.

Slices may be 'HITL' or 'AFK'. HITL slices require human interaction — an architectural
decision, a design review. AFK slices can be implemented and merged without it. Prefer AFK
over HITL where possible. HITL/AFK maps onto how the slice gets picked up: an AFK slice is a
fire-and-forget `/pickup <id>` lane; a HITL slice is worked interactively.

### 4. Confirm the breakdown

Present the proposed breakdown as a numbered list — per slice: **Title**
(`Feature:`/`Fix:`/... prefix, action-oriented), **Area** (the `<area>/` folder it lands in),
**Type** (HITL/AFK), **Blocked by**. Flag anything you're genuinely unsure about
(granularity, dependency order, area) with your recommendation. Wait for approval before
writing.

### 5. Write the briefs

For each approved slice, write `$TICKETS_DIR/<area>/<slug>.md` with the frontmatter from
global CLAUDE.md §Shapes & template (`status: open`, `created:` from one `date -u` call
reused across the batch). Write in dependency order (blockers first) so each brief's
"Blocked by" line can name real sibling slugs.

Body sections: `## Requirement`, `## Context` (references the source plan it was decomposed
from), `## Acceptance criteria` (end-to-end behaviour, not layer-by-layer implementation;
avoid file paths / code snippets except a snippet that encodes a decision more precisely
than prose), `## Out of scope` (name the sibling slices that cover adjacent work). A one-line `Blocked by:` naming
sibling slugs carries the dependency.

Then file them in one call, `~/.claude/scripts/linear-brief.py file <path>...`, which creates one Linear issue per
brief and writes `linear: TEAM-N` into each frontmatter.

Do not modify the source plan or any parent brief. Report the issue ids and URLs.
