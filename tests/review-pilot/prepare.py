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


def focus_for(role):
    return "rules and bugs" if role == "solo" else "rules" if "-r" in role else "bugs"


def prepare(root):
    pilot = cases()[:2]
    root.mkdir(mode=0o700)
    order = [(case[0], role) for case in pilot for role in ROLES]
    random.Random(173).shuffle(order)
    for index, (key, role) in enumerate(order, 1):
        case = next(case for case in pilot if case[0] == key)
        focus = focus_for(role)
        task = (f"Review focus: {focus}. Check only the assigned focus. Rules means explicit "
                "instruction compliance. Bugs means introduced behavior regressions. Compare both versions. "
                "Report only high-confidence findings, each with line, evidence and consequence. "
                "Quote applicable rules for policy findings. Return clean if none or incomplete if blocked.\n")
        (root / f"{index:02d}.txt").write_text(task + packet(case))
    return order


def expanded_packet(rows, focus):
    prompt = f"""Blind read-only review of ten independent synthetic Python PRs. No tools, no files, no external actions. Review focus: {focus}. Check only the assigned focus. Rules means explicit AGENTS.md compliance. Bugs means introduced behavior regressions. Compare both versions. Report only high-confidence findings with head line, evidence and consequence. Quote applicable rules for policy findings. Write exactly one short line per ID, starting with its B-number followed by clean, incomplete or findings. Under 400 words total.\n"""
    prompt += '\n'.join(row[0] + '\n' + packet(row) for row in rows)
    return prompt


def expand(root):
    rows = cases()[2:]
    roles = ROLES.copy()
    rng = random.Random(731)
    rng.shuffle(roles)
    root.mkdir(mode=0o700)
    assignments = []
    for number, role in enumerate(roles, 1):
        rng.shuffle(rows)
        task = expanded_packet(rows, focus_for(role))
        (root / f"{number:02d}.txt").write_text(task)
        assignments.append(("batch", role))
    return assignments


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--expand", action="store_true", help="Prepare the remaining ten cases after budget approval")
    args = parser.parse_args()
    generate = expand if args.expand else prepare
    for number, (key, role) in enumerate(generate(args.output), 1):
        print(f"{number:02d} {key} {role}")
