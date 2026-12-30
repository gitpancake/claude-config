---
name: namecom
description: 'Operate name.com DNS and domains via the v4 API — list domains, read/create/update/delete DNS records, check nameservers. Trigger: "name.com"/namecom/DNS record/MX record/add a TXT record/DKIM/SPF/verify a sending domain/point a subdomain/nameservers.'
---

# name.com

The registrar and DNS host for every domain under this account. Everything is
the **v4 REST API** over HTTP Basic auth. There is no CLI.

Read the two gotchas below before the first call — both return `403` and
neither is a bad token.

## Credentials

```bash
agent-with-settings namecom bash -s <<'BASH'
# Put the required helper definitions and API call here.
BASH
```

Basic auth, username and token:

```bash
curl -sS -u "$NAMECOM_USERNAME:$NAMECOM_API_TOKEN" https://api.name.com/v4/domains
```

Never echo the token, never pass it in a URL, never write it into a repo. If a
value is missing from `~/.claude/.env`, ask — do not hunt for it in shell
history.

## Gotcha 1 — two-step verification blocks the API by default

```json
{"message":"Permission Denied",
 "details":"Authentication Error - Account Has Two Step Verification Enabled"}
```

This is an **account setting**, not a credential problem, and regenerating the
token will not fix it. The account owner must turn on API access explicitly:

> Account Settings → Two-Step Verification → scroll to the bottom → the
> **Name.com API** section → flip the red toggle to green.

It bypasses the 2FA device for API calls only; 2FA stays on for logins. Retest
after flipping it — the docs do not say whether it takes effect immediately.

## Gotcha 2 — three other ways to get a 403

- **Wrong environment.** Production is `https://api.name.com`. The sandbox is
  `https://api.dev.name.com`, and there the username needs `-test` appended.
  Credentials are not shared between them.
- **Missing content type.** Any `POST` or `PUT` without
  `-H 'Content-Type: application/json'` returns 403, not 400.
- **A trailing period in the hostname.** `api.name.com.` fails.

## Endpoints

Paths below are from name.com's published v4 spec. **Exercise a read before any
write** — it confirms auth, the exact response shape and the record ids, and
costs one call.

| Action | Call |
| --- | --- |
| List domains | `GET /v4/domains` |
| One domain | `GET /v4/domains/{domain}` |
| List DNS records | `GET /v4/domains/{domain}/records` |
| Create a record | `POST /v4/domains/{domain}/records` |
| Replace a record | `PUT /v4/domains/{domain}/records/{id}` |
| Delete a record | `DELETE /v4/domains/{domain}/records/{id}` |

A record body:

```json
{"host":"inbound","type":"MX","answer":"feedback-smtp.resend.com","priority":10,"ttl":300}
```

`host` is the subdomain **relative to the zone** — `""` or omitted for the
apex, `"inbound"` for `inbound.example.com`. Do not send the fully qualified
name; it ends up doubled as `inbound.example.com.example.com`.

## Working rules

1. **Read, diff, confirm, write.** Always `GET` the zone first, show the human
   the records that will be added, changed or removed, and get agreement before
   any `POST`/`PUT`/`DELETE`. DNS is outward-facing and a wrong record takes
   down mail or a site for everyone, not just the person asking.
2. **Never bulk-delete.** Operate on one record id at a time, each one read
   back from a listing in the same session.
3. **Mail records are the dangerous ones.** An apex `MX` change silently
   redirects every inbound message for the domain. Treat apex MX as read-only
   unless the human has said, in that turn, that they intend to move their
   email.
4. **Lower `priority` wins** on MX. A new MX with a smaller number than the
   incumbent takes over delivery even if the old record still exists.
5. **TTL low before a planned change** — set 300 ahead of a migration so a
   mistake is minutes to undo rather than hours.
6. Verify propagation with `dig +short <type> <name>` against the live zone, not
   against the API's own response. The API confirms what was stored; `dig`
   confirms what the world sees.

## Live zones — standing constraints

Each zone's nameservers, the records that must not be touched and why live in `~/.claude/local/namecom.md`, outside this repo. Read that file first when it exists. When it does not, discover the facts with the read calls here and offer to record them there.

Two constraints hold for any zone:

- A domain may have only one SPF TXT. If a new provider needs SPF on the apex,
  **merge into the existing record**; adding a second breaks both.
- A new mail receiver goes on a **subdomain** unless the user is moving their
  email. Sending-domain verification (SPF/DKIM TXT, a provider MX on a `send.`
  subdomain) adds records and touches no apex MX.
