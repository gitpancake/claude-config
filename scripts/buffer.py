#!/usr/bin/env python3
"""Thin Buffer (buffer.com) GraphQL client.

Auth: resolves BUFFER_API_KEY from the environment, then ~/.claude/.env, then
~/.pi/.env. Bearer auth. One endpoint: POST https://api.buffer.com. Keys are minted at
publish.buffer.com/settings/api. BUFFER_ORGANIZATION_ID (same lookup) skips the
account round trip; without it the account's only organization is used.

Subcommands
  account                   Account and its organizations — sanity check for the key.
  limits                    Remaining requests in the 15m / 24h / 30d windows.
  channels                  Channels of the organization (ids posts publish from).
  posts [--status S ...] [--channel ID ...] [--limit N]
                            Cursor-paginated. Prints a JSON array. Statuses: draft, error,
                            needs_approval, scheduled, sending, sent.
  post <id>                 One post.
  create                    createPost. Needs --text or --text-file. --channel defaults to
                            the only channel. Lands as a DRAFT unless --live is passed.
                            Timing: --at T (custom time) | --next (front of queue) |
                            --now (publish immediately) | default: next free queue slot.
                            --image URL may repeat; --alt TEXT applies to every image.
  edit <id>                 editPost; --text/--text-file, --at, --image/--alt, all optional.
  schedule <id> [--at T]    Moves a draft out of drafts: to T, or to the next queue slot.
  unschedule <id>           Moves a scheduled post back to drafts.
  publish-now <id>          publishPostNow — sends the post immediately.
  delete <id>               deletePost. Does not remove an already-sent post from the network.
  ideas [--limit N]         Ideas board.
  idea-create --title T [--text X | --text-file F]
                            createIdea. The API has no idea update or delete.
  gql (--query Q | --query-file F) [--vars JSON | --vars-file F]
                            Arbitrary GraphQL document; prints the raw response.

--at accepts an ISO datetime. A naive value ("2026-12-15 09:00") is local time and is
converted to UTC before sending.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

from agent_paths import CONFIG

ENDPOINT = "https://api.buffer.com"
ENV_FILES = (str(CONFIG / ".env"), "~/.pi/.env")
PAGE_SIZE = 50

POST_FIELDS = """
  id status text dueAt sentAt createdAt updatedAt channelId channelService
  shareMode schedulingType externalLink
  error { message }
  assets { id mimeType }
"""
POST_ACTION_SELECTION = f"""
  __typename
  ... on PostActionSuccess {{ post {{ {POST_FIELDS} }} }}
  ... on MutationError {{ message }}
"""
IDEA_FIELDS = "id groupId createdAt content { title text date services }"


def read_setting(name):
    if os.environ.get(name):
        return os.environ[name]
    for path in ENV_FILES:
        try:
            with open(os.path.expanduser(path)) as fh:
                lines = [line.strip() for line in fh]
        except FileNotFoundError:
            continue
        matches = [line for line in lines if line.startswith(f"{name}=")]
        if matches:
            return matches[-1].split("=", 1)[1].strip().strip("'\"")
    return None


def load_api_key():
    key = read_setting("BUFFER_API_KEY")
    if key:
        return key
    print("BUFFER_API_KEY not found (env, configured .env, ~/.pi/.env)", file=sys.stderr)
    sys.exit(2)


def fail(message, code=1):
    print(message, file=sys.stderr)
    sys.exit(code)


def send(key, query, variables=None):
    payload = json.dumps({"query": query, "variables": variables or {}}).encode()
    request = urllib.request.Request(ENDPOINT, data=payload, method="POST", headers={
        "authorization": f"Bearer {key}",
        "content-type": "application/json",
        "accept": "application/json",
        "user-agent": "buffer-skill/1.0",
    })
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read()), response.headers
    except urllib.error.HTTPError as err:
        detail = err.read()[:600].decode("utf-8", "replace")
        retry_after = err.headers.get("Retry-After")
        hint = f" (Retry-After: {retry_after}s)" if retry_after else ""
        fail(f"HTTP {err.code}{hint}: {detail}")


def gql(key, query, variables=None):
    body, _ = send(key, query, variables)
    if body.get("errors"):
        fail(json.dumps(body["errors"], indent=2))
    return body["data"]


def mutate(key, query, variables, field, success_type):
    payload = gql(key, query, variables)[field]
    if payload.get("__typename") != success_type:
        fail(f"{field} failed: {json.dumps(payload)}")
    return payload


def to_utc_iso(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.astimezone()
    return parsed.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def read_text(args):
    if args.text_file:
        with open(args.text_file) as fh:
            return fh.read().rstrip("\n")
    return args.text


def fetch_account(key):
    return gql(key, "{ account { id email organizations { id name channelCount } } }")["account"]


def organization_id(key, requested):
    configured = requested or read_setting("BUFFER_ORGANIZATION_ID")
    if configured:
        return configured
    organizations = fetch_account(key)["organizations"]
    if len(organizations) != 1:
        names = ", ".join(f"{o['id']} ({o['name']})" for o in organizations) or "none"
        fail(f"need --org or BUFFER_ORGANIZATION_ID: organizations = {names}", 2)
    return organizations[0]["id"]


def fetch_channels(key, org):
    query = """query($input: ChannelsInput!) { channels(input: $input) {
      id name displayName service type timezone isLocked isDisconnected isQueuePaused
    } }"""
    return gql(key, query, {"input": {"organizationId": org}})["channels"]


def channel_id(key, args):
    if args.channel:
        return args.channel
    channels = fetch_channels(key, organization_id(key, args.org))
    if len(channels) != 1:
        names = ", ".join(f"{c['id']} ({c['service']}: {c['name']})" for c in channels) or "none"
        fail(f"need --channel: channels = {names}", 2)
    return channels[0]["id"]


def paginate(key, query, field, variables, limit):
    collected = []
    cursor = None
    while len(collected) < limit:
        page_variables = {**variables, "first": min(PAGE_SIZE, limit - len(collected)), "after": cursor}
        connection = gql(key, query, page_variables)[field]
        collected.extend(edge["node"] for edge in connection["edges"])
        if not connection["pageInfo"]["hasNextPage"]:
            break
        cursor = connection["pageInfo"]["endCursor"]
    return collected[:limit]


def cmd_limits(key):
    _, headers = send(key, "{ account { id } }")
    return {
        "remaining": headers.get_all("RateLimit") or [],
        "policy": headers.get_all("RateLimit-Policy") or [],
    }


def cmd_posts(args, key):
    filters = {}
    if args.status:
        filters["status"] = args.status
    if args.channel:
        filters["channelIds"] = args.channel
    query = f"""query($input: PostsInput!, $first: Int, $after: String) {{
      posts(input: $input, first: $first, after: $after) {{
        edges {{ node {{ {POST_FIELDS} }} }}
        pageInfo {{ hasNextPage endCursor }}
      }} }}"""
    posts_input = {"organizationId": organization_id(key, args.org), "filter": filters}
    return paginate(key, query, "posts", {"input": posts_input}, args.limit)


def cmd_post(args, key):
    query = f"query($input: PostInput!) {{ post(input: $input) {{ {POST_FIELDS} }} }}"
    return gql(key, query, {"input": {"id": args.id}})["post"]


def image_assets(args):
    if args.image and not args.alt:
        fail("--image needs --alt (the API requires alt text)", 2)
    return [{"image": {"url": url, "metadata": {"altText": args.alt}}} for url in args.image or []]


def timing(args):
    if args.at:
        return {"mode": "customScheduled", "dueAt": to_utc_iso(args.at)}
    if getattr(args, "now", False):
        return {"mode": "shareNow"}
    if getattr(args, "next", False):
        return {"mode": "shareNext"}
    return {"mode": "addToQueue"}


def post_action(key, mutation, input_type, post_input):
    query = f"mutation($input: {input_type}!) {{ {mutation}(input: $input) {{ {POST_ACTION_SELECTION} }} }}"
    return mutate(key, query, {"input": post_input}, mutation, "PostActionSuccess")["post"]


def cmd_create(args, key):
    text = read_text(args)
    if text is None:
        fail("create needs --text or --text-file", 2)
    post_input = {
        "channelId": channel_id(key, args),
        "text": text,
        "schedulingType": "automatic",
        "saveToDraft": not args.live,
        "assets": image_assets(args),
        **timing(args),
    }
    return post_action(key, "createPost", "CreatePostInput", post_input)


def cmd_edit(args, key):
    post_input = {"id": args.id}
    text = read_text(args)
    if text is not None:
        post_input["text"] = text
    if args.at:
        post_input.update(timing(args))
    if args.image:
        post_input["assets"] = image_assets(args)
    if len(post_input) == 1:
        fail("edit needs at least one of --text, --text-file, --at, --image", 2)
    return post_action(key, "editPost", "EditPostInput", post_input)


def cmd_schedule(args, key):
    return post_action(key, "editPost", "EditPostInput", {"id": args.id, "saveToDraft": False, **timing(args)})


def cmd_unschedule(args, key):
    return post_action(key, "editPost", "EditPostInput", {"id": args.id, "saveToDraft": True})


def cmd_publish_now(args, key):
    return post_action(key, "publishPostNow", "PublishPostNowInput", {"id": args.id})


def cmd_delete(args, key):
    query = """mutation($input: DeletePostInput!) { deletePost(input: $input) {
      __typename ... on DeletePostSuccess { id } ... on MutationError { message }
    } }"""
    return mutate(key, query, {"input": {"id": args.id}}, "deletePost", "DeletePostSuccess")


def cmd_ideas(args, key):
    query = f"""query($input: IdeasInput!, $first: Int, $after: String) {{
      ideas(input: $input, first: $first, after: $after) {{
        edges {{ node {{ {IDEA_FIELDS} }} }}
        pageInfo {{ hasNextPage endCursor }}
      }} }}"""
    ideas_input = {"organizationId": organization_id(key, args.org)}
    return paginate(key, query, "ideas", {"input": ideas_input}, args.limit)


def cmd_idea_create(args, key):
    content = {"title": args.title}
    text = read_text(args)
    if text is not None:
        content["text"] = text
    query = f"""mutation($input: CreateIdeaInput!) {{ createIdea(input: $input) {{
      __typename
      ... on Idea {{ {IDEA_FIELDS} }}
      ... on IdeaResponse {{ idea {{ {IDEA_FIELDS} }} }}
      ... on MutationError {{ message }}
    }} }}"""
    idea_input = {"organizationId": organization_id(key, args.org), "content": content}
    payload = gql(key, query, {"input": idea_input})["createIdea"]
    if payload.get("__typename") not in ("Idea", "IdeaResponse"):
        fail(f"createIdea failed: {json.dumps(payload)}")
    return payload.get("idea", payload)


def read_json_argument(inline, path):
    if path:
        with open(path) as fh:
            return json.load(fh)
    return json.loads(inline) if inline else None


def cmd_gql(args, key):
    query = args.query
    if args.query_file:
        with open(args.query_file) as fh:
            query = fh.read()
    body, _ = send(key, query, read_json_argument(args.vars, args.vars_file))
    return body


def add_text_flags(parser):
    parser.add_argument("--text")
    parser.add_argument("--text-file")


def add_image_flags(parser):
    parser.add_argument("--image", action="append")
    parser.add_argument("--alt")


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--org")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("account")
    sub.add_parser("limits")
    sub.add_parser("channels")
    posts = sub.add_parser("posts")
    posts.add_argument("--status", action="append",
                       choices=["draft", "error", "needs_approval", "scheduled", "sending", "sent"])
    posts.add_argument("--channel", action="append")
    posts.add_argument("--limit", type=int, default=50)
    sub.add_parser("post").add_argument("id")
    create = sub.add_parser("create")
    create.add_argument("--channel")
    create.add_argument("--live", action="store_true")
    add_text_flags(create)
    add_image_flags(create)
    when = create.add_mutually_exclusive_group()
    when.add_argument("--at")
    when.add_argument("--next", action="store_true")
    when.add_argument("--now", action="store_true")
    edit = sub.add_parser("edit")
    edit.add_argument("id")
    edit.add_argument("--at")
    add_text_flags(edit)
    add_image_flags(edit)
    schedule = sub.add_parser("schedule")
    schedule.add_argument("id")
    schedule.add_argument("--at")
    sub.add_parser("unschedule").add_argument("id")
    sub.add_parser("publish-now").add_argument("id")
    sub.add_parser("delete").add_argument("id")
    sub.add_parser("ideas").add_argument("--limit", type=int, default=50)
    idea = sub.add_parser("idea-create")
    idea.add_argument("--title", required=True)
    add_text_flags(idea)
    raw = sub.add_parser("gql")
    document = raw.add_mutually_exclusive_group(required=True)
    document.add_argument("--query")
    document.add_argument("--query-file")
    raw.add_argument("--vars")
    raw.add_argument("--vars-file")
    return parser


def main():
    args = build_parser().parse_args()
    key = load_api_key()
    handlers = {
        "account": lambda: fetch_account(key),
        "limits": lambda: cmd_limits(key),
        "channels": lambda: fetch_channels(key, organization_id(key, args.org)),
        "posts": lambda: cmd_posts(args, key),
        "post": lambda: cmd_post(args, key),
        "create": lambda: cmd_create(args, key),
        "edit": lambda: cmd_edit(args, key),
        "schedule": lambda: cmd_schedule(args, key),
        "unschedule": lambda: cmd_unschedule(args, key),
        "publish-now": lambda: cmd_publish_now(args, key),
        "delete": lambda: cmd_delete(args, key),
        "ideas": lambda: cmd_ideas(args, key),
        "idea-create": lambda: cmd_idea_create(args, key),
        "gql": lambda: cmd_gql(args, key),
    }
    print(json.dumps(handlers[args.command](), indent=2))


if __name__ == "__main__":
    main()
