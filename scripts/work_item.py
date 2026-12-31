"""Read-only v1 projection of a local brief. No tracker or filesystem writes."""
import hashlib
import json
import re

VERSION = 1
GRANT = "implementation-grant"
ISSUE_ID = re.compile(r"[A-Za-z]+-\d+")
LOCAL_NOTES = re.compile(r"^[ \t]*##[ \t]+Local notes\b", re.I | re.M)
REPOSITORY = re.compile(r"^\*\*Repository\*\* +(?:`([^\s`]+)`|([^\s`]+))(?: +·.*)? *$")


def repository(description):
    declarations = [line for line in description.splitlines()
                    if re.match(r"^\s*\*\*Repository\b", line, re.I)]
    if len(declarations) == 1:
        match = REPOSITORY.fullmatch(declarations[0])
        if match:
            return match[1] or match[2]
    raise ValueError("missing or ambiguous repository declaration")


def normalized(text):
    return "\n".join(line.rstrip() for line in text.splitlines()).strip()


def project_item(project, lines, title, description):
    """Project public fields only. Bind all non-operational frontmatter to scope."""
    fields = {}
    scope = []
    for line in lines:
        name, sep, value = line.partition(":")
        key = name.strip().lower()
        if key in ("linear", "status", GRANT):
            if not sep or key in fields or name != key:
                raise ValueError("ambiguous brief metadata")
            fields[key] = value.strip()
        else:
            scope.append(line)
    identifier = fields.get("linear", "").upper()
    if not ISSUE_ID.fullmatch(identifier) or not project or not title.strip():
        raise ValueError("missing or invalid work item identity")
    description = normalized(LOCAL_NOTES.split(description, 1)[0])
    repo = repository(description)
    binding = [VERSION, identifier, project, repo, title.strip(), description, normalized("\n".join(scope))]
    digest = hashlib.sha256(json.dumps(binding, ensure_ascii=False).encode()).hexdigest()
    return {
        "version": VERSION, "tracker_id": identifier, "project": project, "repository": repo,
        "title": title.strip(), "description": description, "status": fields.get("status", ""),
        "scope_digest": digest, "implementation_approved": fields.get(GRANT) == f"v{VERSION}:{digest}",
    }
