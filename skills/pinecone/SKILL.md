---
name: pinecone
description: 'Operate Pinecone vector indexes over the REST API — list/describe/create/delete indexes, list namespaces, search, list, fetch, upsert and delete documents, list hosted embedding and rerank models. Trigger: "pinecone"/vector index/vector DB/semantic search/RAG store/PINECONE_API_KEY/pcsk_ key/what is in the index/re-ingest/embedding index.'
---

# Pinecone

A hosted vector database. Everything here is plain REST with `curl` and `jq`;
no CLI is installed. `PINECONE_API_KEY` and `PINECONE_INDEX` (the default index name) are in
`~/.claude/.env`. Every call below was run against a live account on
2026-12-03.

## Credentials

```bash
set -a; . ~/.claude/.env; set +a      # PINECONE_API_KEY (starts pcsk_), PINECONE_INDEX
H=(-H "Api-Key: $PINECONE_API_KEY" -H 'X-Pinecone-Api-Version: 2026-07' -H 'Content-Type: application/json')
```

The header is `Api-Key`, not a bearer token. Never echo the key, never put it
in a URL, never write it into a repo. A project that needs it gets
`PINECONE_API_KEY` in its own gitignored `.env.local`.

Always send `X-Pinecone-Api-Version`. The response shape depends on it:
`2026-07` returns an index's `schema` and `deployment`; `2025-10` returns the
older `spec`/`dimension` shape and hides the schema. `2026-07` is what
`@pinecone-database/pinecone` 9.2 sends.

## Two planes

- **Control plane**, `https://api.pinecone.io`: indexes and hosted models.
- **Data plane**, `https://<index host>`: everything inside one index. Each
  index has its own host. Read it first, do not guess it:

```bash
HOST=$(curl -sS https://api.pinecone.io/indexes/$PINECONE_INDEX "${H[@]}" | jq -r .host)
```

## Look around (read-only)

```bash
curl -sS https://api.pinecone.io/indexes "${H[@]}" | jq -r '.indexes[].name'
curl -sS https://api.pinecone.io/indexes/$PINECONE_INDEX "${H[@]}" | jq '{name, status, deployment, schema}'
curl -sS "https://$HOST/namespaces" "${H[@]}" | jq -c '.namespaces[]'          # name, record_count, size_bytes
curl -sS -X POST "https://$HOST/describe_index_stats" "${H[@]}" -d '{}' | jq .
curl -sS https://api.pinecone.io/models "${H[@]}" | jq -c '.models[] | {model, type, vector_type, default_dimension}'
```

`schema.fields` is the map of the index: which fields exist, which one carries
`embed` (and with which model), which have `full_text_search`. Read it before
searching, because a search names a field.

## Documents

Documents live in a namespace; `NS` below is its name. Bodies are snake_case. A document is flat JSON
with an `_id`; search matches come back flat too, with `_id`, `_score`, and the
fields asked for.

```bash
# semantic search on a field that has `embed` — Pinecone embeds the query text
curl -sS -X POST "https://$HOST/namespaces/$NS/documents/search" "${H[@]}" \
  -d '{"score_by":[{"type":"embed","field":"body","query":"<what to look for>"}],
       "top_k":5,"include_fields":["title","url"]}' \
  | jq -c '.matches[]'

# page through ids (returns only _id; follow .pagination.next)
curl -sS -X POST "https://$HOST/namespaces/$NS/documents/list" "${H[@]}" -d '{"limit":100}' \
  | jq -r '.documents[]._id'

# read specific documents
curl -sS -X POST "https://$HOST/namespaces/$NS/documents/fetch" "${H[@]}" \
  -d '{"ids":["<document id>"],"include_fields":["title","body"]}' | jq '.documents'
```

Leave `include_fields` off a search and matches carry only `_id` and `_score`.
Every response has `usage` (`read_units`, `embed_total_tokens`); that is what
is billed.

Writes use the same path family: `POST /namespaces/<ns>/documents/upsert`
(`{"documents":[{"_id":…, …}]}`, same `_id` overwrites),
`/documents/update`, `/documents/delete`. Those three were not run by hand
here — the upsert was exercised through the SDK only — so read the SDK types
for their exact bodies before the first use. Newly upserted documents can take
a moment to become searchable.

## Create and delete an index

Creating was done through the SDK (`pc.indexes.create`), which posts to
`POST https://api.pinecone.io/indexes`:

```ts
await pinecone.indexes.create({
  name: process.env.PINECONE_INDEX,
  schema: { fields: { body: { type: "string", embed: { model: "llama-text-embed-v2" } } } },
  deployment: { deploymentType: "managed", cloud: "aws", region: "us-east-1" },
  waitUntilReady: true,
  suppressConflicts: true,
});
```

`aws`/`us-east-1` with `llama-text-embed-v2` works on the Starter plan.
A string field with `embed` also gets full-text search and stores its text.

`DELETE https://api.pinecone.io/indexes/<name>` removes an index and all its
data, with no undo. Confirm with the user before running it, and the same for
deleting a namespace or documents.

## TypeScript SDK (`@pinecone-database/pinecone` 9.x)

`new Pinecone()` reads `PINECONE_API_KEY`.
`pinecone.index({ name, namespace }).documents.{upsert,search,fetch,list,update,delete}`
is the current API, with camelCase options (`scoreBy`, `topK`,
`includeFields`). `createForModel`, `upsertRecords` and `searchRecords` are the
legacy Records API; most examples online still show them. Check
`node_modules/@pinecone-database/pinecone/README.md` and `dist/**/*.d.ts`
before writing a call.

## What is in the account

The indexes, namespaces, their contents and what writes them live in `~/.claude/local/pinecone.md`, outside this repo. Read that file first when it exists. When it does not, discover the facts with the read calls here and offer to record them there.

List the live indexes before trusting it.
