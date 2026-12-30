---
name: cohere
description: 'Call the Cohere API over REST — rerank documents against a query, embed text, chat, list models, read rate-limit headers. Trigger: "cohere"/rerank/reranker/relevance score/embed-v5/command-a/COHERE_API_KEY/order results by relevance/cross-encoder for search or RAG.'
---

# Cohere

A hosted model provider. Three endpoints matter here: **Rerank** (order
documents by relevance to a query), **Embed** (vectors for search) and **Chat**
(the Command models). There is no CLI in use; everything is plain REST. The
key is `COHERE_API_KEY` in the configured private `.env`. If present, read
`$(agent-paths config)/local/cohere.md` for account limits. Keep private
account details there. Send only material approved for this provider.

## Credentials

Run each API example inside this wrapper so the key stays in the child
process. Substitute the desired call for the model listing.

```bash
agent-with-settings cohere bash -s <<'BASH'
curl -sS -H "Authorization: Bearer $COHERE_API_KEY" \
  'https://api.cohere.com/v1/models?page_size=200'
BASH
```

Never echo the key, never pass it in a URL, never write it into a repo. A
project that needs it gets `COHERE_API_KEY` in its own gitignored `.env`.

## Base URL, versions and model ids

Base URL: `https://api.cohere.com`. Rerank, Embed and Chat are used at `/v2`.
The model list is at `/v1/models`. In v2 the `model` field is required.

List the live ids before using one, because the catalogue changes:

```bash
curl -sS -H "Authorization: Bearer $COHERE_API_KEY" \
  'https://api.cohere.com/v1/models?page_size=200' \
  | jq -r '.models[] | [.name, (.endpoints|join(",")), .context_length] | @tsv' | sort
```

Ids seen on 2026-12-21:

| use | id | context |
|---|---|---|
| rerank, best quality | `rerank-v5.0-pro` | 32,768 |
| rerank, faster | `rerank-v5.0-fast` | 32,768 |
| rerank, older | `rerank-v4.0-pro`, `rerank-v4.0-fast`, `rerank-v3.5` (4,096) | |
| embed | `embed-v5.0-pro`, `embed-v5.0-fast`, `embed-v4.0` | 8,192 |
| chat | `command-a-plus-05-2026`, `command-a-03-2025`, `command-a-reasoning-08-2025` | 288k–436k |

## Rerank

One query, many documents, one relevance number per document. Use it to order
a list that a cheaper step has already gathered. It does not write anything
and cannot apply a hard rule (a price floor, a location test); it only says
how closely a document reads like the query.

```bash
curl -sS https://api.cohere.com/v2/rerank \
  -H "Authorization: Bearer $COHERE_API_KEY" -H 'Content-Type: application/json' \
  -d '{"model":"rerank-v5.0-pro",
       "query":"senior backend engineer, TypeScript, remote in Canada",
       "documents":["title: Staff Backend Engineer\nlocation: Remote - Canada\ndescription: Node, Postgres",
                    "title: Retail Store Manager\nlocation: Toronto"],
       "top_n":2}'
```

```json
{"id":"…","results":[{"index":0,"relevance_score":0.58},{"index":1,"relevance_score":0.017}],
 "meta":{"api_version":{"version":"2"},"billed_units":{"input_tokens":72}}}
```

- `documents` is a list of **strings** in v2. `results[].index` points back
  into that list; the text is not returned. Results come sorted, best first.
- `top_n` is optional. Leave it out to get a score for every document.
- `relevance_score` runs 0 to 1. The v4 and v5 models return calibrated
  scores, so scores from separate requests with the same query can be merged
  and sorted together.
- Semi-structured records (a title, a place, a body) go in as a YAML string,
  one per document. That is Cohere's own advice for JSON, tables and records.
- The query and one document together must fit the model's context (32k tokens
  for v4 and v5). A longer document is cut into chunks and scored by its best
  chunk.
- Cohere recommends at most 1,000 documents a request. Split a larger list.
- `rerank-v5.0-pro` bills by `input_tokens` (see `meta.billed_units`). Older
  docs talk about "search units". Read `meta` on a real reply to see which
  applies, and read https://cohere.com/pricing for the price; it is not in the
  API docs.

## Embed

```bash
curl -sS https://api.cohere.com/v2/embed \
  -H "Authorization: Bearer $COHERE_API_KEY" -H 'Content-Type: application/json' \
  -d '{"model":"embed-v5.0-fast","input_type":"search_document",
       "embedding_types":["float"],"texts":["first text","second text"]}'
```

The vectors are at `.embeddings.float[]`, in input order. `embed-v5.0-fast`
returned 2,048 dimensions. `input_type` is required: `search_document` for
what is stored, `search_query` for what is asked. Mixing them up gives poor
matches and no error.

Pick Embed over Rerank when the list is too large to send every night, or when
the vectors will be stored and searched. Pick Rerank when the whole list fits
in a few requests: it reads the query and document together and orders better.

## Chat

```bash
curl -sS https://api.cohere.com/v2/chat \
  -H "Authorization: Bearer $COHERE_API_KEY" -H 'Content-Type: application/json' \
  -d '{"model":"command-a-03-2025","max_tokens":200,
       "messages":[{"role":"user","content":"hello"}]}'
```

The reply is not the OpenAI shape. The text is at `.message.content[].text`,
the stop reason is top-level `.finish_reason` (`COMPLETE`), and usage is under
`.usage.billed_units` and `.usage.tokens`.

## Errors and limits

Every error body is `{"id":"…","message":"…"}`.

| status | meaning |
|---|---|
| 401 | wrong key |
| 404 | unknown model id, or one the key cannot use |
| 429 | rate limit; back off and retry |

A trial key returns two headers on every call: `x-trial-endpoint-call-limit`
and `x-trial-endpoint-call-remaining`. Their presence is how to tell a trial
key from a production one. Trial limits in the docs on 2026-12-21: Rerank 10
requests a minute, Chat 20 a minute, Embed 2,000 inputs a minute, and 1,000
calls a month across everything. A production key gets 1,000 Rerank requests a
minute and no monthly cap.

Before putting a nightly job on a trial key, count its calls a month against
the 1,000 cap.

## Docs

Context7 library id `/llmstxt/cohere_llms_txt`. Its pages are mostly the v1
reference; trust a live call over them for the v2 shapes above.
