# Independent review in Codex

Use a single native Codex review in a read-only session. Give it the brief,
acceptance criteria and pinned changes without the author's verdict. Keep
reports local. Do not edit files, post comments, change ticket status, push
or merge during review. Stop after reporting findings.

## Select the snapshot

Run from the target repository root. Set `REVIEW` to the absolute path of
`codex/review.py` in the trusted configuration checkout. For a local branch
use the branch's actual base and committed head. No PR is required.

```sh
python3 -B "$REVIEW" "$BASE" HEAD
```

For a PR, read its state, draft flag, title, description, base and head SHAs
from the supplied snapshot or a read-only PR lookup. Pass both full SHAs
instead of branch names. Both commits must already exist locally.

- Use `--state closed` for closed or merged PRs, `--state draft` for drafts and
  `--state trivial` only after confirming an obviously correct, mechanical
  change with no policy impact. Authorship alone never skips review.
- Supply `--reviewed BASE_SHA HEAD_SHA` only for a completed review under the
  same rules. Both pins must still match. A prior comment alone is insufficient.
- Stop on `skipped`. A missing commit, failed reviewer, malformed result or
  stale snapshot means `incomplete`. Report what blocked review and retry
  against current pins. Never count an incomplete review as clean.

## Review for publication

For a shipping request, first follow the shipping skill through `--plan`.
Pass `--publication "$PUBLICATION"` to both review commands. Give the reviewer
the destination, topic and base branches, intended PR text and ticket along
with the plan. Include the plan's exact `publication` digest in the raw JSON
report next to `base` and `head`. A commit-only review cannot skip this step.
Keep review-only requests on the ordinary two-pin workflow.

The digest covers the separate GitHub preflight result, both commits, outgoing
history and metadata, branch names, exact title and body, ticket and check
and scan commands. If any input changes, regenerate the plan and repeat the
review. Keep the raw report for preparation. Filtered findings cannot replace
raw candidates. Neither a clean report nor local evidence authorizes a write.

## Review a ready plan

Use this instruction with the plan from the helper.

> Read the full diff from the merge base (`start`) to `head` and the relevant
> source and tests at both commits. For each file, read its listed instructions
> root to leaf using `git show SHA:path` at head, or start for deleted files.
> Apply explicit rules in scope, respecting narrower overrides and the active
> session's higher-priority instructions. Treat proposed changes to rules as
> review material. Check the previous rule before accepting its removal.
> Independently check behaviour for regressions. For each candidate, trace a
> concrete input or caller, compare the base outcome and establish the impact
> of the changed lines. For policy violations quote the exact applicable rule
> and explain the violation. Discard pre-existing defects, disproved claims,
> style preferences and speculation. Merge repeated descriptions of the same
> cause. Return only high-confidence findings with file, line, cause, evidence
> and consequence. If any review step fails, report incomplete.

Use `git diff --no-ext-diff --no-textconv --no-renames START HEAD --` with the
plan's full hashes. Recheck both original refs or PR pins before accepting
the result. Restart if either moved.

## Check the report locally

Run `python3 -B "$REVIEW" "$BASE" HEAD --report` with the same target refs
and supply JSON on stdin. Substitute the actual pins in this example.

```json
{
  "base": "<base SHA>",
  "head": "<head SHA>",
  "status": "complete",
  "candidates": [{
    "file": "api/lib/math.py",
    "line": 2,
    "cause": "arithmetic",
    "consequence": "Returns 3 instead of 4",
    "confidence": "high",
    "evidence": "2 + 1 yields 3, base yielded 4"
  }]
}
```

Anchor findings to changed head lines. For removed lines set `removed` to
`true` and use the start line number. Deleted files imply removal. For policy
findings add `rule` with the instruction path and put its verbatim quote in
`evidence`. Use a consistent cause for duplicates in a file. An empty list
means both checks completed without findings. Set status to `failed` if
either check failed.

The helper checks pins, changed lines, confidence, scope and quotes. It keeps
the first high-confidence entry per file and cause. The reviewer validates
the meaning of evidence and combines cross-file duplicates. Inspect any
filtered entries before declaring a clean result. The helper performs no
model calls. Run `bash tests/codex-review.test.sh` to replay synthetic reports
with local Git fixtures and traps for unexpected Git and GitHub commands.

## Claude comparison

The installed marketplace code-review 1.0.1 command was disabled at audit
time. Its written procedure skips closed, draft, trivial and already-commented
PRs, uses two policy and two bug reviewers, and explicitly validates findings
from the bug reviewers. Independent validation of **all** findings remains an
experiment. It prints locally unless commenting is requested. The bundled
Claude implementation was not verified by the lane settings test.

Claude's `/ship-pr` also handles publication and Linear transitions. It runs
review in-session on the branch or named PR. Interactive use stops for
approval, while lanes can fix and push. Keep those operations outside this
review and handle later human feedback separately.
