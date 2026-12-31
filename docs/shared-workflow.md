# Working agreements

Check the relevant source and tests before relying on a path, API or setting.
When a brief exists, read its acceptance criteria and proof before editing.
Confirm the target repository and branch. Keep changes inside the intended
worktree and preserve unrelated edits.

Use the repository’s checks. Reproduce a bug before fixing it when feasible.
Report what you verified and what remains uncertain. Keep credentials and
private account notes out of source, prompts, logs and commits.

Before a GitHub push, check outgoing commits, metadata and PR text for secrets
and personal data. Run `python3 -B "$(agent-paths config)/scripts/github-preflight.py" OWNER/REPO`
separately in the target checkout. Stop if verification fails. Include the
account, destination, visibility, permission, branch, commit and scan result
in the push request. Recheck on changes. Write access alone is not consent.
