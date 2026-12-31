"""Check coverage without printing private audit text."""
from pathlib import Path
import string
import sys

counts = [30, 8, 39, 12, 16, 23, 39, 17, 65, 27]
if len(sys.argv) > 1:
    sections = Path(sys.argv[1]).read_text().split("\n## ")
    sizes = [sum(line.startswith("|") for line in s.splitlines()) - 2 for s in sections]
    if [n for n in sizes if n > 0] != counts:
        raise SystemExit("Audit changed. Reconcile the checklist.")

remaining = {(key, i) for key, size in zip(string.ascii_uppercase, counts)
             for i in range(1, size + 1)}
guide = Path(__file__).resolve().parents[1] / "docs/parity-checklist.md"
for line in guide.read_text().splitlines():
    if not line.startswith("| ") or line.startswith(("| Table ", "| ---")):
        continue
    key, rows, status, evidence = map(str.strip, line.strip("|").split("|"))
    if status not in {"pass", "fail", "deferred"} or not evidence:
        raise SystemExit(f"Missing result or evidence for {key} {rows}")
    for span in rows.split(","):
        first, _, last = span.partition("-")
        if int(first) > int(last or first):
            raise SystemExit("Invalid range")
        for i in range(int(first), int(last or first) + 1):
            if (key, i) not in remaining:
                raise SystemExit(f"Duplicate or unexpected row {key}{i}")
            remaining.remove((key, i))
if remaining:
    raise SystemExit(f"Uncovered rows {sorted(remaining)}")
print(f"Covered all {sum(counts)} inventory rows")
