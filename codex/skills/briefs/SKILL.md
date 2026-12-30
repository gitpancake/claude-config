---
name: briefs
description: Scope a change for Linear or pick up a ticket for discussion in this Codex session.
---

Resolve this skill's real directory and use ../../../scripts/linear-brief.py
from there as BRIDGE. Run it from the target checkout. Confirm Git root,
origin identity without credentials, branch and status. Select TICKETS_DIR
under the configured tickets root using the exact Linear project name.
A project can span repositories. Ask if the mapping is ambiguous.

## Scope

Read the supplied evidence, relevant source, tests and existing tickets.
Clarify decisions the evidence cannot settle. Show a complete draft in chat.
Include the title, a line containing **Repository** followed by the checkout
directory name, requirement, context, limitations, testable acceptance criteria
and proof. Identify existing code to reuse and the smallest sufficient change.
Keep private notes out of the draft. Wait for filing approval before writing.

After approval write TICKETS_DIR/area/slug.md with frontmatter slug, area,
status (open), shape (single or epic) and created (UTC timestamp), then the
H1 title and body. For an epic use a subdirectory with _epic.md and numbered
children. Check the rendered files and preview with
`python3 "$BRIDGE" file --dry-run "$brief"`. File approved paths together
using file without --dry-run. Verify each linear field with locate.
Retry an unchanged draft after a local failure. If the result is uncertain,
check Linear and use link for an existing issue. Only clear a stale .filing
receipt after confirming no issue exists. Never blindly recreate an issue.

## Pickup

For a slug use wt --print-brief only when needed to resolve its Linear ID.
Run `python3 "$BRIDGE" pickup TEAM-N` with permission to read the live issue.
Read the returned file here. Stop on ambiguous or mismatched routing.
Show the checkout, branch, acceptance criteria, proof and open questions.
Confirm the checkout and branch with the user and pause for discussion.
Do not launch a lane, change branches, edit source or transition the issue.
After implementation is approved use the bridge's state command for
in-progress, in-review on PR creation and done after verified merge.
