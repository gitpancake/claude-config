# Local work items

Run `python3 -B scripts/linear-brief.py work-item TEAM-1` to read a cached brief.
The command also accepts a brief path. It reads local files only. It prints
one JSON object on success and exits nonzero for missing or ambiguous identity.
Consumers must check the exit code, require version 1, match the tracker ID,
project and repository to their intended checkout, and require
`implementation_approved` to be true before relying on the grant.

Version 1 returns `version`, `tracker_id`, `project` (ticket directory name),
`repository` (the single **Repository** declaration), `title`, `description`,
`status`, `scope_digest` and `implementation_approved`. The description stops
at the Local notes heading. Private notes and raw frontmatter stay local.

After explicit implementation approval, run
`python3 -B scripts/linear-brief.py approve TEAM-1` for the reviewed copy.
Run `python3 -B scripts/linear-brief.py revoke TEAM-1` to remove the grant.
Neither command contacts Linear. A grant covers implementation only. Publishing,
pushing and merging require separate authorization.

The private brief stores `implementation-grant: v1:<sha256>` in frontmatter.
The digest covers identity, title, the full public description including
acceptance, proof, limitations, dependencies and ownership, and all other
frontmatter except status and the grant itself. Line endings and trailing
whitespace are normalized. An unchanged refresh preserves approval. Changed
scope or an unverified Linear project drops the grant on refresh. Local edits
are checked on every read. This is a local record of consent in trusted files.

Existing briefs start without a grant, including those with legacy
`status: approved`. Linear Todo still maps to `open`. Neither pickup nor a
state transition grants permission.
