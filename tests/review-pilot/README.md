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
