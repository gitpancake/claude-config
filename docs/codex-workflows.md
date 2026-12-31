# Interactive workflows

Use the [workflows skill](../codex/skills/workflows/SKILL.md) for the operations
below. The first column names the original command, skill or specialist.
Use the invocation as a prompt. It is not a shell command. A natural request
can select the same operation. Examples use synthetic targets.

The optional lookup reads the local index on demand. It does not register
a prompt hook or send requests to a model. Run
`bash tests/codex-workflows.test.sh` to check the examples, operation
selection, stop conditions and duplicate names. Prose interpretation
remains a native Codex decision.

| Operation | Invocation | Example request |
|---|---|---|
| tdd | `$tdd` | Build the expiry check test-first. |
| diagnose | `$workflows diagnose` | Diagnose the duplicate receipt locally. |
| why-failing | `$workflows why-failing` | Why is CI red on PR 42? |
| grill-with-docs | `$workflows grill-with-docs` | Challenge my refund design against our glossary. |
| to-issues | `$workflows to-issues` | Split this approved plan into independent tickets. |
| scope | `$briefs scope` | Scope a refund feature for Linear. |
| rescope | `$workflows rescope` | Revise the acceptance criteria for TEAM-7. |
| pickup | `$briefs pickup` | Pick up TEAM-7 for discussion. |
| epic | `$workflows epic` | Which child of the refunds epic is ready? |
| handoff | `$workflows handoff` | Write a handoff for the next refunds session. |
| resume | `$workflows resume` | Continue from the refunds handoff note. |
| rebase | `$workflows rebase` | Rebase the refund branch onto release. |
| rebase-all | `$workflows rebase-all` | Plan a rebase of all my open PRs. |
| ship-pr | `$shipping ship` | Prepare a PR for the refunds branch. |
| address-feedback | `$shipping address-feedback` | Triage review feedback on PR 42. |
| arch-audit | `$workflows arch-audit` | Audit checkout architecture for duplication. |
| self-audit | `$workflows self-audit` | Audit my local workflow configuration. |
| retrospective | `$workflows retrospective` | Draft a retrospective on the refunds release. |
| backend | `$workflows backend` | Take the backend role for this queue handler. |
| frontend | `$workflows frontend` | Review this dialog as the frontend specialist. |
| infra | `$workflows infra` | As the infrastructure specialist, explain the failed deploy. |
| bugfinder | `$workflows bugfinder` | Use the bugfinder role on checkout rounding. |

## Existing owners

Use the linked instructions if a companion skill is absent. Keep one owner
per operation. The interactive rules here replace autonomous steps.

- [TDD](../skills/tdd/SKILL.md) owns test-first implementation. Confirm ambiguous
  expectations, then run one failing public behaviour test, make it pass and
  refactor on green. Repeat for each behaviour.
- [Briefs](../codex/skills/briefs/SKILL.md) owns free-text scope and ticket pickup.
  Draft in chat before filing. For pickup verify project, checkout and branch,
  then stop for discussion. A ticket ID alone grants no approval to edit.
- [Shipping](../codex/skills/shipping/SKILL.md) owns PR preparation and later
  feedback. Keep [independent review](codex-review.md) local. Pause at findings
  and wait for approved fixes. Publishing needs explicit authorization.

## Diagnosis and planning

### diagnose

Read the failing artifact and build a repeatable local check. Minimize the
case, rank competing explanations and test one prediction at a time. If the
symptom cannot be reproduced, report attempted probes and missing evidence.
Only fix within the requested scope. Add a regression test, check sibling
callers and remove temporary probes.

### why-failing

Resolve the PR and pin its head. Check failed jobs first. If all jobs are
green or pending, report that state and stop. Read only the relevant failed
steps, redact sensitive values and reproduce the CI command at that head
using the diagnosis procedure. Distinguish runner failures from code defects.
For a diagnosis request, stop at evidence and a proposed fix.

### grill-with-docs

Check CONTEXT-MAP.md, the relevant CONTEXT.md, ADRs and actual call sites.
Resolve what the code can answer. Challenge conflicting terms with an example,
compare two designs for structural choices and ask one question at a time
with a recommendation. Wait for each answer. Record only settled terms when
documentation edits are authorized. Use the [glossary format](../skills/grill-with-docs/CONTEXT-FORMAT.md).
Reserve [ADRs](../skills/grill-with-docs/ADR-FORMAT.md) for surprising,
hard-to-reverse trade-offs.

### to-issues

Start from an existing plan. For a single sequenced epic use briefs scope.
Draft independent, demonstrable end-to-end slices. Show title, area, review
needs, blockers and proof per slice. Wait for approval before writing or
filing. Use the briefs format and Linear bridge in dependency order, preserve
the original plan and return identifiers. Never launch slices automatically.

### rescope

Resolve the existing brief with the Linear bridge. Check the target project
and refresh the issue with permission. Preserve local notes. Ask for missing
adjustments and investigate changed assumptions. Show a diff and wait for
approval before applying it or using `linear-brief.py push`. Stop on stale
or missing issues. Leave implementation and status alone.

### epic

Read the existing child order, statuses and dependencies. Stop if work is in
flight, a blocker is unknown or the dependency graph is cyclic. Skip done and
cancelled children. Identify the first eligible child by number. Distinguish
blocked from complete. Show the ordering and wait for approval before a
single interactive pickup.

## Continuity

### handoff

Write a manual note only on request. Resolve the [state root](paths.md)
with `bin/agent-paths state`. Use a fresh private file under its handoffs
directory named with a UTC timestamp and a short slug. Record checkout,
branch, head, verification, open decisions and next action. Link artifacts
instead of duplicating them. For an open PR use PR, Open findings, Left and
Gotchas sections. Return the path. Preserve older notes.

### resume

For a manual note, check the named path or match one slug in the handoffs
directory. If absent or ambiguous, stop and ask. Check the checkout, branch,
head and referenced artifacts before continuing here. Stop on stale anchors.
Do not start a new worktree. A request to reopen a prior Codex conversation
belongs to native session resume. Select the intended session there without
creating or reading a handoff. A note cannot restore conversation history.

## Branch maintenance

### rebase

Identify the base and topic. Stop for missing refs, protected topics, dirty
trees or unfinished rebases. Record the starting branch and remote head.
Refresh the base, replay the authorized topic in its own checkout, inspect
the full diff and rerun repository checks. Stop on ambiguous conflicts.
After a rewrite, require explicit approval and an explicit lease against the
recorded remote head before any forced update. Stop on lease rejection.

### rebase-all

List the user's open PRs, each actual base and pinned head. Skip forks and
protected branches. Wait for batch approval specifying branches and permitted
updates. Run the single rebase procedure sequentially in isolated worktrees.
Preserve failed worktrees, skip uncertain pushes and report each result.
No PR creation or automatic retries.

## Reports

### arch-audit

Inspect selected modules and their boundaries. Exclude generated code.
Deduplicate file and line evidence, rank by payoff and effort, and separate
proposed tickets from lower-value notes. Mark unavailable modules. Report
only and wait for approval before saving or filing. Never edit source.

### self-audit

Inspect local command sizes, duplicate skill names, broken links and worktree
status. Use the [audit schema](self-audit-schema.md) where applicable. Mark
unavailable fields explicitly. Avoid collecting private histories or invoking
external models. Report only. No cleanup, config edits or ticket creation.

### retrospective

Confirm the feature and date range. Compare scoped commits, PRs and tickets
for phases, pivots, rework and uncertainties. Use the [retro template](retro-template.md).
Show the draft and wait for approval before saving. Never auto-publish or
promote content to durable memory.

## Explicit specialist roles

### backend

Check the service contract, data flow and failure paths. Keep handlers thin,
validate at external boundaries and verify observable behaviour. Stop for
missing service scope or an unagreed cross-service contract.

### frontend

Check component conventions, design tokens, accessibility and existing
primitives. Exercise the changed interaction in a browser when available.
Report missing design access or verification and flag API changes separately.

### infra

Verify the provider, project, service and environment before acting. Use
read-only status and sanitized logs for investigation. Stop on uncertain
targets. Require specific authorization for changes and verify the resulting
state without printing secrets.

### bugfinder

Trace the requested behaviour through the named source and tests. Compare
actual and expected outcomes. Report location, triggering input, impact,
confidence and a proposed regression test. Set aside unverified claims.
Wait for approval before filing tickets or making edits.
