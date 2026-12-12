---
name: buffer
description: 'Draft, schedule, list, edit, delete and publish social posts through Buffer (buffer.com) over its GraphQL API — no MCP. Trigger: "buffer", "schedule a post in buffer", "what''s queued in buffer", "add this to my buffer queue", "buffer drafts", "buffer ideas", BUFFER_API_KEY, any Buffer API work.'
---

# Buffer (GraphQL API, no MCP)

One thin passthrough — `~/.claude/scripts/buffer.py`. Stdlib Python, no install.
Which organization and channels the account has, and the voice rules for posts live in `~/.claude/local/buffer.md`, outside this repo. Read that file first when it exists. When it does not, discover the facts with the read calls here and offer to record them there.

## Ground rules

- **Drafts by default.** `create` lands a post as `draft`. A post only goes out through
  `schedule <id>`, `publish-now <id>`, or `create --live`. Never use those three unless
  the user said "publish" / "schedule it" for that specific post in that turn.
- **`--now` and `publish-now` are immediate and public.** There is no undo: `delete`
  removes the post from Buffer, not from LinkedIn.
- **Key:** `$BUFFER_API_KEY` in `~/.claude/.env` (the script loads it). Never echo it.
  `BUFFER_ORGANIZATION_ID` sits beside it and saves one request per call.
- **Budget is small** (Free plan): 150 requests / 15 min, 600 / 24 h, 1,000 / 30 days,
  shared by every key. Do not poll. `limits` shows what is left and itself costs one.
- Posts go out under the user's own name. Write Simply: short sentences, plain
  words, one idea per sentence, no hashtag walls.

## Running operations

```bash
B=~/.claude/scripts/buffer.py

"$B" account                                  # key sanity check
"$B" limits                                   # remaining requests per window
"$B" channels                                 # channel ids posts publish from
"$B" posts --status draft                     # drafts waiting on the user
"$B" posts --status scheduled                 # what is queued to go out
"$B" posts --status sent --limit 10           # history, with the LinkedIn URL
"$B" post <id>

# draft (does not publish)
"$B" create --text-file post.md
"$B" create --text-file post.md --image https://example.com/card.png --alt "What the image shows"

# move a draft out of drafts: at a time, or into the next free queue slot
"$B" schedule <id> --at "2026-12-15 09:00"
"$B" schedule <id>
"$B" unschedule <id>                          # back to drafts

"$B" edit <id> --text-file revised.md
"$B" edit <id> --at "2026-12-16 10:00"
"$B" delete <id>

# only on an explicit "publish"
"$B" create --live --at "2026-12-15 09:00" --text-file post.md
"$B" create --live --now --text-file post.md
"$B" publish-now <id>

"$B" ideas
"$B" idea-create --title "Agents that review each other" --text-file notes.md

# anything else
"$B" gql --query '{ account { organizations { id name } } }'
"$B" gql --query-file q.graphql --vars '{"input": {"id": "..."}}'
```

`--at` takes ISO; a naive value is the machine's local time and is sent as UTC. Read the
`dueAt` in the response back to the user in their timezone before calling a post scheduled.

`--channel <id>` and `--org <id>` (before the subcommand) are only needed once the
account has more than one of either; the script lists the choices when it cannot pick.

## API essentials (developers.buffer.com + live introspection, 2026-12-11)

- One endpoint: `POST https://api.buffer.com`, `Authorization: Bearer <key>`, body
  `{"query", "variables"}`. Introspection is on — `gql` with `__type(name: "...")` is the
  fastest way to check a field. Docs for agents: `developers.buffer.com/llms.txt`.
- **Errors come three ways.** HTTP `401`/`429` (`Retry-After` seconds). HTTP 200 with a
  top-level `errors[]` carrying `extensions.code` (`UNAUTHORIZED`, `FORBIDDEN`,
  `NOT_FOUND`, `RATE_LIMIT_EXCEEDED`, `GRAPHQL_VALIDATION_FAILED`). HTTP 200 with a typed
  error inside `data` — mutations return a union, so always select `__typename` and
  `... on MutationError { message }`. The script exits 1 on all three.
- Query guards: at most 30 aliases, depth 25, 15,000 tokens per document.
- `createPost(input: CreatePostInput!)` requires `channelId`, `mode`, `schedulingType`,
  `assets` (may be `[]`). `mode`: `addToQueue | customScheduled | shareNext | shareNow`;
  `customScheduled` needs `dueAt` (UTC ISO). `schedulingType`: `automatic | notification`
  — LinkedIn takes `automatic` only. `saveToDraft: true` → status `draft`.
- `editPost(input: EditPostInput!)` needs only `id`; omitted fields keep their value,
  `assets: []` clears media. `saveToDraft: false` + a `mode` turns a draft into a
  scheduled post; `saveToDraft: true` turns it back (the old `dueAt` stays on the draft).
- `posts(input: {organizationId, filter, sort}, first, after)` → `edges { node }` +
  `pageInfo { hasNextPage endCursor }`. Forward paging only. Filter keys: `status`,
  `channelIds`, `dueAt {start end}`, `createdAt {start end}`, `tags`, `postTypes`.
  `PostStatus`: `draft | error | needs_approval | scheduled | sending | sent`.
- Assets: each entry is exactly one of `image | video | document`, each by `url` or by an
  uploaded asset `id`. Images require `metadata.altText`. Sent posts return
  `assets.id: null`. File upload (tus, `uploads.buffer.com`) is not in the script — host
  the image at a public URL.
- Per-network options go in `metadata.<service>`; for LinkedIn: `firstComment`,
  `linkAttachment`, `annotations` (mentions, see the next bullet). Not in the script — use
  `gql`. `linkAttachment` and a non-empty `assets` array are mutually exclusive.
- **LinkedIn mentions (tags).** `@Name` typed into `text` publishes as plain text. A real
  mention is one `AnnotationInputLinkedIn` per tag in `metadata.linkedin.annotations`, and
  all seven fields are required: `id`, `entity`, `vanityName`, `localizedName`, `link`,
  `start`, `length`. Never guess an `id` or an `entity`, on a draft or a scheduled post: a
  wrong one tags a stranger under the user's name.
  - **The tagged words must be the page's name.** The text from `start` for `length` has to
    equal `localizedName`, so a possessive keeps its `'s` outside the tag. Buffer checks
    this and answers `InvalidInputError` ("text at position does not match") when it does
    not. Offsets were only exercised on text with no emoji, where characters and UTF-16
    units agree; with an emoji ahead of the name, compare the returned `indices` with what
    was meant before trusting the tag.
  - **A company page can be tagged from here.** The API has no lookup, but the page's own
    HTML carries the id: fetch `https://www.linkedin.com/company/<vanityName>/` with a
    browser user agent and read `data-semaphore-content-urn="urn:li:organization:<id>"`.
    `entity` is that urn, `id` is its digits, `link` is the page URL. Take the id only
    when the page's `<title>` is the company you meant and that one urn is the page's own
    (it repeats in `objectUrn`); a redirect, a login wall or no match means stop and ask.
  - **A person cannot be tagged from here.** A public profile exposes only
    `urn:li:member:<n>`, which is not the id a mention takes, and LinkedIn lets a personal
    profile tag only its own connections who allow mentions. The user tags a connection in
    the Buffer composer; anyone else stays plain text. Reusing a composer-made person tag
    through the API is not exercised.
  - **The list replaces, so send every mention each time.** An `editPost` that carries
    `metadata.linkedin.annotations` drops any mention not in the new list. Keep the input
    objects you sent: the read-back does not return all seven fields. It keeps the text,
    image, status, `dueAt` and `firstComment`.
  - **Annotations go on last.** A text-only `editPost` keeps the annotations but does not
    move them, so after a text change ahead of a tagged name, send the full list again
    with new offsets. `schedule`, `unschedule`, `edit --at` and `edit --image` are
    `editPost` calls too and are not exercised against a tagged post: read the annotations
    back after any of them.
  - **Read the response, not the exit code.** `gql` prints whatever Buffer returns and
    exits 0 on an error inside `data`, so select `__typename` and
    `... on MutationError { message }` on the mutation. Read back with `metadata { ... on
    LinkedInPostMetadata { firstComment annotations { type text url indices content } } }`:
    a mention's `content` is the `entity` urn that was stored, which is how to confirm who
    it points at. The list also holds one entry per URL in the text, which Buffer adds by
    itself and which is never sent back.
- Ideas: `createIdea` returns `Idea | IdeaResponse | <error>`; there is no update or
  delete mutation, so an idea created by mistake is removed in the Buffer UI.
- Also in the schema, reachable through `gql`: `aggregatedPostMetrics`, `post.metrics`,
  `dailyPostingLimits`, tags, snippets, content items, post templates,
  `movePostInQueue(position: top | bottom)`. Several are marked experimental.

## Verified live vs not

Exercised against the real account on 2026-12-11: `account`, `limits`, `channels`,
`posts`, `post`, `ideas`, `create` (draft), `edit --text`, `schedule --at`, `unschedule`,
`delete`. Not exercised, because each one publishes or leaves something that cannot be
deleted: `create --live`, `--now`, `--next`, `--image`, `publish-now`, `idea-create`.
Their input shapes match the introspected schema; treat the first run of each as a test
and read the response. Exercised on 2026-12-12 on scheduled posts: `edit --text-file` alone
keeps the image, `edit --image` keeps the text and `dueAt`, and company mentions sent through
`gql` are stored on the right words and show as links in the Buffer composer. Not yet seen:
how a mention sent this way renders on LinkedIn once the post is published.
