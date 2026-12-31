# Local two-diff review pilot

Run `python3 -B tests/review-pilot/test_prepare.py` to check the freeze.
Run `python3 -B tests/review-pilot/prepare.py NEW_PRIVATE_DIRECTORY` once.
Keep the printed assignment key, this repository and expected outcomes
away from reviewers. Give each independent read-only reviewer only the
two packets for their role in ascending packet order. Shuffle is seeded.
The key suffixes r and b mean instruction compliance and behavior.
Use fresh sessions without peer history. Measure each packet separately.

Deduplicate within each configuration by cause and consequence. Have an
independent validator replay anonymous candidates against both snapshots.
Keep additional confirmed findings separate from the frozen labels.
Send disputed cases without model or role identifiers for human decision.
For each diff and configuration count unique confirmed findings, missed
labels, false positives and unresolved findings. Log elapsed seconds and
available usage. Exclude incomplete and skipped runs from clean counts.
Keep reports local. Agree a spend limit before expanding beyond two diffs.

## Optional expansion

After the pilot and budget approval, use
`python3 -B tests/review-pilot/prepare.py --expand NEW_PRIVATE_DIRECTORY`.
Each of seven files contains the same ten remaining snapshots in a
separately shuffled order. Give one file to each fresh read-only session.
Record usage including cached input and wall time per batch. If the client
has no per-case counters, report only batch measurements. Keep headroom
for the next batch and stop on missing usage or insufficient budget.
The generator makes no model calls and never publishes findings.
