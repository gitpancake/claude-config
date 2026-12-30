---
name: fireworks
description: 'Call models hosted on Fireworks AI (GLM-5.3 and others) via its OpenAI-compatible API — list models, chat completions, tool calling, wiring into LangChain/LangGraph. Trigger: "fireworks"/"GLM"/glm-5p3/FIREWORKS_API_KEY/fw_ key/OpenAI-compatible base URL/cheap non-Anthropic model for an agent.'
---

# Fireworks AI

A hosted inference provider. It serves open-weight models (GLM, and many
others) behind an **OpenAI-compatible REST API**. There is no CLI in use here.
The key is `FIREWORKS_API_KEY` in `~/.claude/.env`; the examples use GLM-5.3.

## Credentials

```bash
agent-with-settings fireworks bash -s <<'BASH'
# Put the required helper definitions and API call here.
BASH
```

Plain bearer token:

```bash
curl -sS -H "Authorization: Bearer $FIREWORKS_API_KEY" \
  https://api.fireworks.ai/inference/v1/models
```

Never echo the key, never pass it in a URL, never write it into a repo. A
project that needs it gets `FIREWORKS_API_KEY` in its own gitignored
`.env.local`.

## Base URL and model ids

Base URL: `https://api.fireworks.ai/inference/v1`

Model ids are full paths, and the dot in a version is spelled `p`. "GLM-5.3"
is `accounts/fireworks/models/glm-5p3`. A short name like `glm-5.3` is not an
id. List the live ids before using one, because the catalogue changes:

```bash
curl -sS -H "Authorization: Bearer $FIREWORKS_API_KEY" \
  https://api.fireworks.ai/inference/v1/models \
  | jq -r '.data[] | select(.supports_chat) | "\(.id)\t\(.context_length)\ttools=\(.supports_tools)"'
```

GLM ids seen on 2026-12-02 (all chat, all tool-capable, 1,048,576 context):

| id | note |
|---|---|
| `accounts/fireworks/models/glm-5p3` | the default |
| `accounts/fireworks/models/glm-5p3-flash` | smaller; the only one with image input |
| `accounts/fireworks/routers/glm-5p3-fast` | router variant |
| `accounts/fireworks/routers/glm-5p3-flex` | router variant |
| `accounts/fireworks/routers/glm-5p3-spot` | router variant |
| `accounts/fireworks/routers/glm-5p3-flash-flex` | router variant |

What the `routers/*` variants trade off (price, latency, availability) was not
checked. Read the Fireworks docs before picking one over the plain model.

## Chat completions

```bash
curl -sS https://api.fireworks.ai/inference/v1/chat/completions \
  -H "Authorization: Bearer $FIREWORKS_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"model":"accounts/fireworks/models/glm-5p3","max_tokens":400,
       "messages":[{"role":"user","content":"hello"}]}'
```

The request and response follow the OpenAI chat shape, including `tools` and
`tool_calls`. Two things differ from a plain OpenAI reply:

- GLM-5.3 is a reasoning model. The reply carries
  `choices[].message.reasoning_content`, and reasoning tokens count against
  `max_tokens` (`usage.completion_tokens_details.reasoning_tokens`). A tiny
  `max_tokens` can be spent entirely on reasoning and leave `content` empty.
- On a tool call, `content` is `null` and `finish_reason` is `tool_calls`.

## LangChain / LangGraph

Any OpenAI-compatible client works when pointed at the base URL above with
`FIREWORKS_API_KEY` as the API key and the full model path as the model. On
npm there is `@langchain/openai` (set its base URL) and a dedicated
`@langchain/fireworks`. Read the installed package's types for the exact
constructor fields before writing them.
