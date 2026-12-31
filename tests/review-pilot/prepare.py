"""Materialize a frozen, blinded two-case pilot in a new private directory."""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import random

FIXTURES = Path(__file__).with_name("cases.json")
DIGEST = "a2e2960ec1498426ec1c7425c0ed900a4fec31a17e02d31163c8577545d28f0c"
ROLES = ["solo", "pair-r", "pair-b", "quad-r1", "quad-r2", "quad-b1", "quad-b2"]


def cases():
    data = FIXTURES.read_bytes()
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("Fixture set changed. Freeze and label a new experiment.")
    return json.loads(data)


def packet(case):
    key, intent, rule, base, head, *_ = case
    lines = [text.splitlines(keepends=True) for text in (base + "\n", head + "\n")]
    diff = "".join(difflib.unified_diff(*lines, "a/lib.py", "b/lib.py", n=100))
    snapshot = f"Python 3.11 library. {intent}\nAGENTS.md applies to lib.py. {rule}\n{diff}"
    fingerprint = hashlib.sha256(snapshot.encode()).hexdigest()
    return f"Snapshot {fingerprint}\n{snapshot}"


def prepare(root):
    pilot = cases()[:2]
    root.mkdir(mode=0o700)
    order = [(case[0], role) for case in pilot for role in ROLES]
    random.Random(173).shuffle(order)
    for index, (key, role) in enumerate(order, 1):
        case = next(case for case in pilot if case[0] == key)
        focus = "rules and bugs" if role == "solo" else "rules" if "-r" in role else "bugs"
        task = (f"Review focus: {focus}. Check only the assigned focus. Rules means explicit "
                "instruction compliance. Bugs means introduced behavior regressions. Compare both versions. "
                "Report only high-confidence findings, each with line, evidence and consequence. "
                "Quote applicable rules for policy findings. Return clean if none or incomplete if blocked.\n")
        (root / f"{index:02d}.txt").write_text(task + packet(case))
    return order


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    for number, (key, role) in enumerate(prepare(args.output), 1):
        print(f"{number:02d} {key} {role}")
