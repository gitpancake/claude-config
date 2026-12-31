"""Replay selected operations locally. Prose understanding stays with native Codex."""
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "codex/skills/workflows"
GUIDE = ROOT / "docs/codex-workflows.md"
LOOKUP = SKILL / "lookup.py"
lookup = runpy.run_path(str(LOOKUP))["lookup"]

# Each synthetic request has a single expected route, action and stop condition.
# Check delegation for operations owned by other skills.
FIXTURES = {
    "diagnose": ("duplicate receipt", "repeatable local check", "missing evidence"),
    "why-failing": ("CI red", "pin its head", "green or pending"),
    "grill-with-docs": ("glossary", "compare two designs", "wait for each answer"),
    "to-issues": ("independent tickets", "blockers and proof", "wait for approval"),
    "rescope": ("acceptance criteria", "show a diff", "wait for approval"),
    "epic": ("child", "first eligible child", "wait for approval"),
    "handoff": ("write a handoff", "fresh private file", "preserve older notes"),
    "resume": ("handoff note", "stale anchors", "absent or ambiguous"),
    "rebase": ("refund branch", "remote head", "explicit approval"),
    "rebase-all": ("all my open PRs", "sequentially", "batch approval"),
    "arch-audit": ("architecture", "rank by payoff", "wait for approval"),
    "self-audit": ("workflow configuration", "duplicate skill names", "report only"),
    "retrospective": ("retrospective", "retro template", "wait for approval"),
    "backend": ("queue handler", "service contract", "missing service scope"),
    "frontend": ("dialog", "accessibility", "missing design access"),
    "infra": ("failed deploy", "read-only status", "uncertain targets"),
    "bugfinder": ("rounding", "triggering input", "wait for approval"),
}
OWNERS = {
    "scope": "$briefs scope", "pickup": "$briefs pickup", "tdd": "$tdd",
    "ship-pr": "$shipping ship", "address-feedback": "$shipping address-feedback",
}


class Workflows(unittest.TestCase):
    def test_inventory(self):
        records = re.findall(r"^\| ([\w-]+) \| `([^`]+)` \| (.+?) \|$", GUIDE.read_text(), re.M)
        inventory = {p.stem for folder in ("commands", "agents") for p in (ROOT / folder).glob("*.md")}
        inventory.update(("diagnose", "grill-with-docs", "handoff", "tdd", "to-issues"))
        self.assertCountEqual([key for key, _, _ in records], inventory)
        self.assertEqual(set(FIXTURES) | set(OWNERS), inventory)
        for column in zip(*records):
            self.assertEqual(len(column), len(set(value.casefold() for value in column)))
        for path in (GUIDE, SKILL / "SKILL.md"):
            for target in re.findall(r"\]\(([^)]+)\)", path.read_text()):
                self.assertTrue((path.parent / target).is_file(), target)

    def test_procedures(self):
        guide = GUIDE.read_text()
        for operation, (request, action, stop) in FIXTURES.items():
            with self.subTest(operation=operation):
                matching = [line for line in guide.splitlines() if line.startswith("| ")
                            and request.casefold() in line.split("|")[-2].casefold()]
                self.assertEqual(len(matching), 1)
                explicit = matching[0].split("`")[1]
                self.assertEqual(explicit, "$workflows " + operation)
                result = lookup([explicit], guide)
                self.assertEqual(result, lookup([operation], guide))
                text = " ".join(result.lower().split())
                self.assertIn(action, text)
                self.assertIn(stop, text)
                self.assertNotIn("###", text)
        for operation, owner in OWNERS.items():
            skill = owner.split()[0].lstrip("$")
            source = ROOT / "skills" if skill == "tdd" else SKILL.parent
            self.assertIn(f"name: {skill}\n", (source / skill / "SKILL.md").read_text())
            self.assertTrue(lookup([operation], guide).startswith(f"Use {owner} in this session."))

    def test_conflicting_entries(self):
        guide = GUIDE.read_text()
        with self.assertRaises(ValueError):
            lookup(["rebase"], guide + guide)
        with self.assertRaises(ValueError):
            lookup(["rebase"], guide.replace("### rebase\n", "### absent\n"))

    def test_ambiguous_request(self):
        # "Continue checkout" could be a previous handoff or a new ticket.
        with tempfile.TemporaryDirectory(prefix="workflow fixture ") as temp:
            home = Path(temp)
            notes = home / "handoffs"
            notes.mkdir()
            prior = notes / "checkout.md"
            prior.write_text("Fixture only")
            env = dict(HOME=temp, AGENT_STATE_ROOT=temp, PATH=os.environ["PATH"])
            state = subprocess.check_output([ROOT / "bin/agent-paths", "state"], env=env, text=True)
            self.assertEqual(state.strip(), temp)
            for args in ([], ["unknown"], ["resume", "pickup"], ["handoff", "resume"], ["resume"]):
                result = subprocess.run([sys.executable, "-B", LOOKUP, *args], cwd=home,
                                        env=dict(env, PATH=""), capture_output=True, text=True)
                if args == ["resume"]:
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn("native session resume", result.stdout)
                else:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("ask", result.stderr.lower())
                    self.assertFalse(result.stdout)
            self.assertEqual(prior.read_text(), "Fixture only")
            self.assertEqual(set(home.rglob("*")), {notes, prior})


if __name__ == "__main__":
    unittest.main()
