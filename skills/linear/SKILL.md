---
name: linear
description: 'Operate Linear over its GraphQL API — list teams/labels/projects, create projects, issues and labels, update issue state. Trigger: "linear"/create a linear project/linear issue/a TEAM-N ticket id/mirror these steps to linear.'
---

# Linear

GraphQL only, no MCP and no CLI. Everything below was run against the live API
on 2026-12-03.

Linear is the source of truth for tickets (global CLAUDE.md §Ticket Lifecycle).
Ticket work — filing a brief, pulling one, pushing an edit, moving state — goes
through `~/.claude/scripts/linear-brief.py`, never hand-rolled GraphQL. Use the calls below for what that
script lacks: projects, labels, relations, ad-hoc queries.

## Auth

- Key: `LINEAR_API_KEY` in `~/.claude/.env` (mode 600). Load without printing:

  ```bash
  agent-with-settings linear bash -s <<'BASH'
  # Put the required helper definitions and API call here.
  BASH
  ```

- It is a personal API key (`lin_api_…`). The header is the bare key, no
  `Bearer` prefix: `Authorization: $LINEAR_API_KEY`.
- Never echo the key, never put it in a commit, brief, or log line.

## Calling

Endpoint `https://api.linear.app/graphql`. Build the body with `jq` so
descriptions with newlines and quotes survive; never round-trip JSON through
`echo` (zsh mangles escapes).

```bash
lin() { curl -s -m 30 https://api.linear.app/graphql \
  -H "Authorization: $LINEAR_API_KEY" -H 'Content-Type: application/json' \
  -d "$(jq -n --arg q "$1" --argjson v "${2:-null}" '{query:$q, variables:$v}')"; }
```

Errors come back as HTTP 200 with `.errors`; check it on every call:
`| jq -c '.errors // .data'`.

## Workspace

The team key is `LINEAR_TEAM_KEY` in `~/.claude/.env`; issue ids are
`<key>-<number>`, written `TEAM-N` in these docs. The organization name, team id and label ids live in `~/.claude/local/linear.md`, outside this repo. Read that file first when it exists. When it does not, discover the facts with the read calls here and offer to record them there.

- Default workflow states: Backlog, Todo, In Progress, In Review, Done,
  Canceled, Duplicate. Read the team's own before relying on one.
- Issue labels and project labels are separate types with separate ids. The
  same name can exist as both.

## Reads

```bash
lin '{ teams { nodes { id name key } } }'
lin '{ issueLabels(first: 100) { nodes { id name team { key } } } }'
lin '{ projects(first: 50) { nodes { id name url } } }'
lin '{ workflowStates(first: 50) { nodes { id name type team { key } } } }'
```

## Writes

Mutations take one `input` variable. Required fields are marked.

```bash
# issue label (workspace-level when teamId is omitted)
lin 'mutation($i: IssueLabelCreateInput!){ issueLabelCreate(input:$i){ success issueLabel { id name } } }' \
  '{"i":{"name":"<label>"}}'

# project label
lin 'mutation($i: ProjectLabelCreateInput!){ projectLabelCreate(input:$i){ success projectLabel { id name } } }' \
  '{"i":{"name":"<label>"}}'

# project: name! and teamIds! required; labelIds are PROJECT label ids;
# description is the short summary, content is the markdown body
lin 'mutation($i: ProjectCreateInput!){ projectCreate(input:$i){ success project { id name url } } }' "$V"

# issue: teamId! required; labelIds are ISSUE label ids; description is markdown
lin 'mutation($i: IssueCreateInput!){ issueCreate(input:$i){ success issue { identifier title url } } }' "$V"
```

Build `$V` with `jq -n --arg … '{i:{…}}'`. For multi-line markdown pass the
text through `--arg` from a `$'…'` string or a file.

Other mutations exist (`issueBatchCreate`, updates, relations) but are
untested here. Introspect before using one; do not guess field names:

```bash
lin '{ __type(name: "IssueUpdateInput") { inputFields { name type { kind name ofType { name } } } } }'
```

## Rules

- Filing tickets and moving their state is standing practice. Anything else
  that changes Linear (projects, labels, deleting or archiving) is done only
  when the user asked for that specific thing.
- Linear rewrites markdown on save (`-` bullets become `*`, `~` is escaped), so
  a description read back never byte-matches what was sent.
- Before creating a label or project, list the existing ones and reuse a match.
- Stop a batch on the first failed create; later ids depend on earlier ones.
- Report the project and issue URLs back to the user.
