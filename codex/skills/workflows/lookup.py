"""Read just the selected procedure. Codex interprets prose in the current session."""
import re
import sys
from pathlib import Path

INDEX = Path(__file__).resolve().parents[3] / "docs/codex-workflows.md"


def lookup(choices, guide):
    if len(choices) != 1:
        raise ValueError("Ask which workflow is intended before taking action.")
    key = choices[0]
    entries = re.findall(r"^\| ([\w-]+) \| `([^`]+)` \| (.+?) \|$", guide, re.M)
    matches = [(name, example) for op, name, example in entries if key in (op, name)]
    if len(matches) != 1:
        raise ValueError("Unknown or conflicting operation. Ask for clarification.")
    invocation, example = matches[0]
    if not invocation.startswith("$workflows "):
        return f"Use {invocation} in this session. For example, “{example}”"
    operation = invocation.split()[1]
    sections = re.findall(rf"^### {re.escape(operation)}\n(.*?)(?=^##|\Z)", guide, re.M | re.S)
    if len(sections) != 1:
        raise ValueError("Missing or ambiguous procedure. Check the workflow index.")
    return f"{invocation}\n{sections[0].strip()}"


if __name__ == "__main__":
    try:
        print(lookup(sys.argv[1:], INDEX.read_text()))
    except (ValueError, OSError) as error:
        sys.exit(str(error))
