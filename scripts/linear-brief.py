#!/usr/bin/env python3
"""Bridge between Linear issues and the brief files lanes read.

A ticket is a Linear issue on the team named by LINEAR_TEAM_KEY. Its description is the brief. The file
under ~/.claude/tickets/<project>/<area>/<slug>.md is the working copy a lane
reads, tied to the issue by `linear: TEAM-N` in its frontmatter.

Settings: LINEAR_API_KEY and LINEAR_TEAM_KEY from env, then ~/.claude/.env. Bare key, no Bearer prefix.

Subcommands
  file <brief>...        Create an issue per brief that has no `linear:` id, then
                         write the id into its frontmatter. An epic's _epic.md
                         becomes the parent of its NN-<child>.md briefs.
                         --dry-run prints the issueCreate input instead.
  locate <TEAM-N>         Print the local brief path without contacting Linear.
  pull <TEAM-N|brief>     Refresh the working copy from the issue (title, body,
                         status). Creates the file when none carries the id;
                         that needs a project-scoped $TICKETS_DIR.
  pickup <TEAM-N>        Verify checkout and project before refreshing a brief.
  work-item <TEAM-N|brief>  Print the local v1 work item as JSON.
  approve <TEAM-N|brief>    Grant local implementation for the current scope.
  revoke <TEAM-N|brief>     Remove the local implementation grant.
  push <brief>           Overwrite the issue's title and description from the file.
  state <TEAM-N|brief> <draft|open|in-progress|in-review|done|cancelled>
                         Move the issue and mirror `status:` into the file.
  link <brief> <TEAM-N>   Record an existing issue's id in a brief. No API write.
  list [--all] [--project <name>]
                         Issues in this repo's Linear project (or the named one,
                         from any folder), with local slugs.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

# Some local clients load this hyphenated script via runpy.run_path.
if __name__ != "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import work_item
from agent_paths import TICKETS
from private_settings import ENV, setting

API_URL = "https://api.linear.app/graphql"
TICKETS_ROOT = TICKETS.resolve()
STATE_NAME_BY_STATUS = {
    "draft": "Backlog",
    "open": "Todo",
    "in-progress": "In Progress",
    "in-review": "In Review",
    "done": "Done",
    "cancelled": "Canceled",
}
STATUS_BY_STATE_NAME = {name: status for status, name in STATE_NAME_BY_STATUS.items()}
STATUS_BY_STATE_NAME["Duplicate"] = "cancelled"
ISSUE_ID_PATTERN = work_item.ISSUE_ID
ISSUE_FIELDS = "project { name } id identifier title description url state { name } labels { nodes { name } }"


def fail(message):
    sys.exit(f"linear-brief: {message}")


def read_setting(name):
    value = setting(name, (ENV,), last=True)
    if not value:
        fail(f"{name} missing from environment and configured .env")
    return value


def graphql(query, variables=None):
    request = urllib.request.Request(
        API_URL,
        data=json.dumps({"query": query, "variables": variables or {}}).encode(),
        headers={"Authorization": read_setting("LINEAR_API_KEY"), "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.load(response)
    if payload.get("errors"):
        fail(json.dumps(payload["errors"]))
    return payload["data"]


def normalized(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def split_frontmatter(text):
    if not text.startswith("---\n"):
        return [], text
    head, _, body = text[4:].partition("\n---\n")
    return head.splitlines(), body


def frontmatter_value(lines, key):
    for line in lines:
        name, _, value = line.partition(":")
        if name.strip() == key:
            return value.strip()
    return ""


def with_frontmatter_value(lines, key, value):
    entry = f"{key}: {value}"
    has_key = any(line.partition(":")[0].strip() == key for line in lines)
    if not has_key:
        return lines + [entry]
    return [entry if line.partition(":")[0].strip() == key else line for line in lines]


def split_body(body):
    marker = work_item.LOCAL_NOTES.search(body)
    scope, notes = (body[:marker.start()], body[marker.start():]) if marker else (body, "")
    title_match = re.search(r"^# (.+)$", scope, re.MULTILINE)
    if not title_match:
        fail("brief has no '# <title>' heading")
    description = scope[title_match.end():].strip()
    return title_match.group(1).strip(), description, notes.rstrip("\n")


def write_brief(path, lines, title, description, notes):
    sections = ["---\n" + "\n".join(lines) + "\n---", f"# {title}", description]
    if notes:
        sections.append(notes)
    path.write_text("\n\n".join(sections) + "\n")


def read_brief(path):
    lines, body = split_frontmatter(path.read_text())
    title, description, notes = split_body(body)
    return lines, title, description, notes


def project_and_area(path):
    try:
        parts = path.resolve().relative_to(TICKETS_ROOT).parts
    except ValueError:
        fail(f"{path} is not under {TICKETS_ROOT}")
    if len(parts) < 3:
        fail(f"{path} needs the shape <project>/<area>/<slug>.md")
    return parts[0], parts[1]


def team():
    data = graphql(
        "query($key: String!) { teams(filter: {key: {eq: $key}}) { nodes { id states { nodes { id name } } } } }",
        {"key": read_setting("LINEAR_TEAM_KEY")},
    )
    return data["teams"]["nodes"][0]


def state_id(status):
    if status not in STATE_NAME_BY_STATUS:
        fail(f"unknown status '{status}'; use one of {', '.join(STATE_NAME_BY_STATUS)}")
    states = {state["name"]: state["id"] for state in team()["states"]["nodes"]}
    return states[STATE_NAME_BY_STATUS[status]]


def find_project_id(project_name):
    nodes = graphql("{ projects(first: 250) { nodes { id name } } }")["projects"]["nodes"]
    return next((node["id"] for node in nodes if normalized(node["name"]) == normalized(project_name)), None)


def find_or_create_project_id(project_name, team_id):
    existing = find_project_id(project_name)
    if existing:
        return existing
    created = graphql(
        "mutation($i: ProjectCreateInput!) { projectCreate(input: $i) { project { id } } }",
        {"i": {"name": project_name, "teamIds": [team_id]}},
    )
    return created["projectCreate"]["project"]["id"]


def find_or_create_label_id(label_name):
    nodes = graphql("{ issueLabels(first: 250) { nodes { id name } } }")["issueLabels"]["nodes"]
    existing = next((node["id"] for node in nodes if normalized(node["name"]) == normalized(label_name)), None)
    if existing:
        return existing
    created = graphql(
        "mutation($i: IssueLabelCreateInput!) { issueLabelCreate(input: $i) { issueLabel { id } } }",
        {"i": {"name": label_name}},
    )
    return created["issueLabelCreate"]["issueLabel"]["id"]


def fetch_issue(identifier):
    return graphql(f"query($id: String!) {{ issue(id: $id) {{ {ISSUE_FIELDS} }} }}", {"id": identifier})["issue"]


def find_brief_by_issue(identifier):
    pattern = re.compile(rf"\s*linear\s*:\s*{re.escape(identifier)}\s*", re.IGNORECASE)
    found = None
    for path in TICKETS_ROOT.rglob("*.md"):
        with path.open(errors="ignore") as source:
            if source.readline() != "---\n":
                continue
            for line in source:
                if line == "---\n":
                    break
                if pattern.fullmatch(line):
                    if found is not None:
                        fail("ambiguous tracker ID across cached briefs")
                    found = path
                    break
    return found


def resolve_target(target):
    if ISSUE_ID_PATTERN.fullmatch(target):
        identifier = target.upper()
        return identifier, find_brief_by_issue(identifier)
    path = Path(target)
    identifier = frontmatter_value(split_frontmatter(path.read_text())[0], "linear")
    if not identifier:
        fail(f"{path} has no linear: id; run `linear-brief.py file {path}`")
    return identifier, path


def without_grant(lines):
    return [line for line in lines if line.partition(":")[0].strip().lower() != work_item.GRANT]


def local_item(target, command):
    identifier, path = resolve_target(target)
    if not path:
        fail("no cached brief")
    project, _ = project_and_area(path)
    lines, body = split_frontmatter(path.read_text())
    title, description, _ = split_body(body)
    if command == "revoke":
        path.write_text("---\n" + "\n".join(without_grant(lines)) + "\n---\n" + body)
        return
    if not ISSUE_ID_PATTERN.fullmatch(identifier):
        fail("invalid tracker ID")
    if not ISSUE_ID_PATTERN.fullmatch(target) and find_brief_by_issue(identifier) != path.resolve():
        fail("ambiguous tracker ID")
    try:
        item = work_item.project_item(project, lines, title, description)
    except ValueError as error:
        fail(str(error))
    if command == "approve":
        value = f"v{item['version']}:{item['scope_digest']}"
        lines = with_frontmatter_value(lines, work_item.GRANT, value)
        path.write_text("---\n" + "\n".join(lines) + "\n---\n" + body)
    else:
        print(json.dumps(item))


def parent_issue_id(path):
    epic_file = path.parent / "_epic.md"
    if path.name == "_epic.md" or not epic_file.exists():
        return None
    epic_identifier = frontmatter_value(split_frontmatter(epic_file.read_text())[0], "linear")
    if not epic_identifier:
        fail(f"file {epic_file} before its children")
    return fetch_issue(epic_identifier)["id"]


def epic_first(paths):
    return sorted(paths, key=lambda path: (path.name != "_epic.md", str(path)))


def file_brief(path, is_dry_run):
    lines, title, description, notes = read_brief(path)
    if frontmatter_value(lines, "linear"):
        print(f"{frontmatter_value(lines, 'linear')}  already filed  {path}")
        return
    project_name, area = project_and_area(path)
    issue_input = {"title": title, "description": description}
    priority = frontmatter_value(lines, "priority")
    if priority.isdigit():
        issue_input["priority"] = int(priority)
    if is_dry_run:
        print(json.dumps({"project": project_name, "label": area, "input": issue_input}, indent=2))
        return
    # Keep the receipt beside the private brief, outside the source checkout.
    receipt = path.with_name("." + path.name + ".filing")
    fingerprint = hashlib.sha256(path.read_bytes()).hexdigest()
    if receipt.exists():
        fields = receipt.read_text().splitlines()
        if len(fields) != 2 or fields[0] != fingerprint or not ISSUE_ID_PATTERN.fullmatch(fields[1]):
            fail("uncertain filing result or changed draft; reconcile in Linear before retrying")
        link(path, fields[1])
        receipt.unlink()
        return
    team_id = team()["id"]
    issue_input |= {
        "teamId": team_id,
        "projectId": find_or_create_project_id(project_name, team_id),
        "labelIds": [find_or_create_label_id(area)],
        "stateId": state_id(frontmatter_value(lines, "status") or "open"),
    }
    parent_id = parent_issue_id(path)
    if parent_id:
        issue_input["parentId"] = parent_id
    with receipt.open("x") as pending:
        pending.write(fingerprint + "\n")
    issue = graphql(
        "mutation($i: IssueCreateInput!) { issueCreate(input: $i) { issue { identifier url } } }",
        {"i": issue_input},
    )["issueCreate"]["issue"]
    with receipt.open("a") as pending:
        pending.write(issue["identifier"] + "\n")
    if hashlib.sha256(path.read_bytes()).hexdigest() != fingerprint:
        fail("draft changed during filing; reconcile in Linear")
    write_brief(path, with_frontmatter_value(lines, "linear", issue["identifier"]), title, description, notes)
    receipt.unlink()
    print(f"{issue['identifier']}  {issue['url']}  {path}")


def slug_from_title(title):
    without_prefix = re.sub(r"^(Feature|Fix|Improvement|Refactor):\s*", "", title)
    words = re.sub(r"[^a-z]+", "-", without_prefix.lower()).strip("-")
    return words[:50].rstrip("-")


def project_directory():
    value = os.environ.get("TICKETS_DIR")
    return Path(value).resolve() if value else Path()


def new_brief_path(issue):
    tickets_dir = project_directory()
    if tickets_dir.parent != TICKETS_ROOT:
        fail("no brief carries this id and $TICKETS_DIR is not project-scoped; cd into the repo first")
    tickets_dir.mkdir(parents=True, exist_ok=True)
    areas = {normalized(entry.name): entry for entry in tickets_dir.iterdir() if entry.is_dir()}
    labels = [normalized(label["name"]) for label in issue["labels"]["nodes"]]
    area_dir = next((areas[label] for label in labels if label in areas), tickets_dir / "inbox")
    if not area_dir.resolve().is_relative_to(tickets_dir):
        fail("area outside ticket project")
    area_dir.mkdir(parents=True, exist_ok=True)
    path = area_dir / f"{slug_from_title(issue['title'])}.md"
    if path.exists() or path.is_symlink():
        fail("brief filename already exists; resolve the collision before pulling")
    return path


def pull(target):
    identifier, path = resolve_target(target)
    issue = fetch_issue(identifier)
    if not issue or issue["identifier"] != identifier.upper():
        fail("mismatched tracker ID")
    return save_issue(issue, path)


def pickup(identifier):
    if not ISSUE_ID_PATTERN.fullmatch(identifier):
        fail("expected TEAM-N")
    issue = fetch_issue(identifier.upper())
    if not issue or issue["identifier"] != identifier.upper():
        fail("mismatched tracker ID")
    project = project_directory()
    if (project.parent != TICKETS_ROOT or not issue.get("project")
            or project.name != issue["project"]["name"]):
        fail("select the matching Linear project with TICKETS_DIR")
    root = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip())
    branch = subprocess.check_output(["git", "branch", "--show-current"], text=True).strip()
    try:
        target = work_item.repository(issue["description"] or "")
    except ValueError as error:
        fail(str(error))
    if target != root.name or not branch:
        fail("missing or mismatched repository declaration or detached branch")
    path = find_brief_by_issue(issue["identifier"])
    if path and not path.resolve().is_relative_to(project):
        fail("cached brief belongs to another project")
    print(f"Checkout {root} on {branch}")
    return save_issue(issue, path)


def save_issue(issue, path):
    status = STATUS_BY_STATE_NAME.get(issue["state"]["name"], "open")
    if work_item.LOCAL_NOTES.search(issue["description"] or ""):
        fail("remote description contains the reserved local notes heading")
    if path:
        lines, title, description, notes = read_brief(path)
        if lines != without_grant(lines):
            project, _ = project_and_area(path)
            try:
                current = work_item.project_item(project, lines, title, description)
                incoming = work_item.project_item(project, lines, issue["title"], issue["description"] or "")
                keep = (current["implementation_approved"] and incoming["implementation_approved"]
                        and current["tracker_id"] == issue["identifier"]
                        and (issue.get("project") or {}).get("name") == project)
            except ValueError:
                keep = False
            if not keep:
                lines = without_grant(lines)
    else:
        path = new_brief_path(issue)
        lines = [f"slug: {path.stem}", f"area: {path.parent.name}", "shape: single"]
        notes = ""
    lines = with_frontmatter_value(with_frontmatter_value(lines, "status", status), "linear", issue["identifier"])
    write_brief(path, lines, issue["title"], (issue["description"] or "").strip(), notes)
    print(f"{issue['identifier']}  {status}  {path}")
    return path


def push(target):
    identifier, path = resolve_target(target)
    _, title, description, _ = read_brief(path)
    issue = graphql(
        "mutation($id: String!, $i: IssueUpdateInput!) { issueUpdate(id: $id, input: $i) { issue { identifier url } } }",
        {"id": identifier, "i": {"title": title, "description": description}},
    )["issueUpdate"]["issue"]
    print(f"{issue['identifier']}  {issue['url']}  pushed")


def set_state(target, status):
    identifier, path = resolve_target(target)
    result = graphql(
        "mutation($id: String!, $i: IssueUpdateInput!) { issueUpdate(id: $id, input: $i) { success } }",
        {"id": identifier, "i": {"stateId": state_id(status)}},
    )
    if result["issueUpdate"]["success"] is not True:
        fail("Linear did not confirm the state transition")
    if path:
        lines, title, description, notes = read_brief(path)
        write_brief(path, with_frontmatter_value(lines, "status", status), title, description, notes)
    print(f"{identifier}  {status}")


def link(brief, identifier):
    path = Path(brief)
    lines, title, description, notes = read_brief(path)
    write_brief(path, with_frontmatter_value(without_grant(lines), "linear", identifier.upper()), title, description, notes)
    print(f"{identifier.upper()}  linked  {path}")


def project_name_for_list(project):
    if project:
        known_folders = sorted(entry.name for entry in TICKETS_ROOT.iterdir() if entry.is_dir()) if TICKETS_ROOT.is_dir() else []
        if project not in known_folders:
            known = ", ".join(known_folders)
            fail(f"no tickets folder '{project}' under {TICKETS_ROOT}; known: {known}")
        return project
    tickets_dir = project_directory()
    if tickets_dir.parent != TICKETS_ROOT:
        fail("$TICKETS_DIR is not project-scoped; cd into the repo first, or pass --project <name>")
    return tickets_dir.name


def list_issues(is_all, project):
    project_name = project_name_for_list(project)
    project_id = find_project_id(project_name)
    if not project_id:
        fail(f"no Linear project matches '{project_name}'")
    nodes = graphql(
        "query($id: String!) { project(id: $id) { issues(first: 250) { nodes { identifier title state { name type } } } } }",
        {"id": project_id},
    )["project"]["issues"]["nodes"]
    closed_types = {"completed", "canceled", "duplicate"}
    for node in sorted(nodes, key=lambda node: int(node["identifier"].split("-")[1])):
        if not is_all and node["state"]["type"] in closed_types:
            continue
        brief = find_brief_by_issue(node["identifier"])
        print(f"{node['identifier']}\t{node['state']['name']}\t{brief.stem if brief else '-'}\t{node['title']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    file_parser = commands.add_parser("file")
    file_parser.add_argument("briefs", nargs="+", type=Path)
    file_parser.add_argument("--dry-run", action="store_true")
    commands.add_parser("locate").add_argument("identifier")
    commands.add_parser("pickup").add_argument("identifier")
    commands.add_parser("pull").add_argument("target")
    for command in ("work-item", "approve", "revoke"):
        commands.add_parser(command).add_argument("target")
    commands.add_parser("push").add_argument("target")
    state_parser = commands.add_parser("state")
    state_parser.add_argument("target")
    state_parser.add_argument("status")
    link_parser = commands.add_parser("link")
    link_parser.add_argument("brief")
    link_parser.add_argument("identifier")
    list_parser = commands.add_parser("list")
    list_parser.add_argument("--all", action="store_true")
    list_parser.add_argument("--project")
    args = parser.parse_args()

    if args.command == "file":
        for path in epic_first(args.briefs):
            file_brief(path, args.dry_run)
    if args.command == "locate":
        if not ISSUE_ID_PATTERN.fullmatch(args.identifier):
            fail("expected TEAM-N")
        path = find_brief_by_issue(args.identifier.upper())
        if not path:
            fail(f"no cached brief for {args.identifier} under {TICKETS_ROOT}")
        print(path)
        return
    if args.command == "pickup":
        pickup(args.identifier)
    if args.command == "pull":
        pull(args.target)
    if args.command in ("work-item", "approve", "revoke"):
        local_item(args.target, args.command)
    if args.command == "push":
        push(args.target)
    if args.command == "state":
        set_state(args.target, args.status)
    if args.command == "link":
        link(args.brief, args.identifier)
    if args.command == "list":
        list_issues(args.all, args.project)


if __name__ == "__main__":
    main()
