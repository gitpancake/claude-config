---
name: wise
description: 'Read Wise (TransferWise) balances, transactions and profiles via the v1/v4 API — spendable cash, activity feed, pending authorisations, statements. Trigger: "wise"/wise balance/wise transactions/what did I spend/cash position/activity feed/a currency balance/multi-currency account.'
---

# Wise

Read-only account access over the **v1/v4 REST API**. Plain bearer token, no
OAuth dance.

**This API can move money.** Transfers, conversions and payouts are all
reachable with the same token. Everything in this skill is a `GET`. Never call
a write endpoint unless the user asks for that specific action in that turn.

## Credentials

```bash
set -a; . ~/.claude/.env; set +a    # WISE_API_TOKEN, WISE_PROFILE_ID, WISE_PERSONAL_PROFILE_ID
curl -sS -H "Authorization: Bearer $WISE_API_TOKEN" -H "accept: application/json" \
  https://api.transferwise.com/v1/profiles
```

Production `https://api.transferwise.com` · sandbox `https://api.wise-sandbox.com`.
The token is a bare UUID from Settings → Integrations and tools → API tokens.
There is **no** `client_credentials` exchange and no 12-hour expiry, whatever
the API reference's OAuth section implies — that path is for platform
integrations, not personal tokens.

Expect `429` under repeated calls; back off rather than retrying tightly.

## Check every profile — the money may not be where you expect

An account can hold several profiles (personal, business), each with its own
balances. `GET /v1/profiles` lists them; `WISE_PROFILE_ID` and
`WISE_PERSONAL_PROFILE_ID` in `~/.claude/.env` name the two this skill reads.
Which profile holds the real balances and how money moves between them live in `~/.claude/local/wise.md`, outside this repo. Read that file first when it exists. When it does not, discover the facts with the read calls here and offer to record them there.

Sum across every profile when reporting a currency total; a figure taken from
one profile alone will be wrong.

## Endpoints that work without extra auth

| Want | Call |
| --- | --- |
| Profiles (PII — see warning) | `GET /v1/profiles` |
| Balances | `GET /v4/profiles/{profileId}/balances?types=STANDARD` |
| Balances **+ reserved + bank details** | `GET /v1/borderless-accounts?profileId={profileId}` |
| Transaction feed | `GET /v1/profiles/{profileId}/activities?size=50` |
| Next page | same, plus `&nextCursor=<cursor from the last response>` |

**Spendable cash is `amount − reservedAmount`**, not `amount`. `reservedAmount`
is pending card authorisations and only `borderless-accounts` returns it; the
`/v4/.../balances` endpoint does not. Prefer `borderless-accounts` for any cash
position.

Pagination asymmetry: the response field is **`cursor`**, the request parameter
is **`nextCursor`**. An empty `cursor` ends the walk.

### Statements need Strong Customer Authentication

```
GET /v1/profiles/{p}/balance-statements/{balanceId}/statement.json
  ?currency=USD&intervalStart=…&intervalEnd=…&type=COMPACT
→ 403   x-2fa-approval-result: REJECTED
        x-2fa-approval: <one-time-token>
```

Clearing it needs an RSA keypair with the public half uploaded to the Wise
account, then a retry carrying `x-2fa-approval` plus an `X-Signature` of that
token signed with the private half.

**Usually you do not need this.** The activities feed covers the same ground
without SCA. Reach for statements only when an authoritative, reconciled
history is the actual requirement.

### PII warning

`GET /v1/profiles` returns full name, **date of birth** and phone number.
`borderless-accounts` returns account number, institution code, SWIFT and the
branch address. Never commit these to a repo, paste them into an issue, or send
them to a third-party service. Redact before using any response as a test
fixture.

## Reading the activities feed — it is full of traps

Verified against 300 live rows. Every one of these was wrong on the first
attempt.

### There is no `<negative>` tag. Ever.

`primaryAmount` is an HTML string. Inflows are wrapped
`<positive>+ 1,250.00 USD</positive>`; **outflows are bare** — `12.08 USD`.
Direction is the presence of the wrapper, cross-checked against `type`:

| Type | `<positive>` | Description | Direction |
| --- | --- | --- | --- |
| `CARD_CASHBACK` | yes | (empty) | in |
| `CARD_PAYMENT` | yes | `Refunded` | **in** — a refund |
| `CARD_PAYMENT` | no | (empty) / `Spent by <name>` / `Pending` | out |
| `DIRECT_DEBIT_TRANSACTION` | no | `Sent` | out |
| `TRANSFER` | yes | (empty) | in |
| `TRANSFER` | no | `Sent` | out |
| `INTERBALANCE` | no | `Moved` | **neither — see below** |

"`CARD_PAYMENT` is always an outflow" is false; a refund breaks it.

### Filter before aggregating

- `status: CANCELLED` rows carry real-looking amounts for things that never
  happened. Drop them.
- `type: CARD_CHECK` is noise (0-value card verifications). Drop them.
- **`status` is not settlement.** `COMPLETED` coexists with
  `description: "Pending"`. Settlement lives in `description`.

### Amounts and titles

Parse `([\d,]+(?:\.\d+)?)\s*([A-Z]{3})` — values are not always two decimal
places (`5 USD`, `1,400 GBP`, `0.01 USD`), and the currency varies per row.
`title` is HTML-wrapped (`<strong>…</strong>`); strip tags.

### `secondaryAmount` — the debited leg

Present on `INTERBALANCE` and on ~20 other rows. Two shapes:

**A single amount** — this is what was actually **debited**, while
`primaryAmount` is what the merchant or recipient **received**. Take the
secondary, *including its currency*:

- `TRANSFER` 998.87 USD received ← **1,000 USD** debited (the fee)
- `CARD_PAYMENT` 45.00 USD charged ← **35.00 GBP** debited — never touches the USD balance

Using `primaryAmount` understates every outbound transfer by its fee, and
attributes foreign card charges to the wrong balance.

**A currency list** — literal `"USD, GBP"`, meaning the charge was funded from
two balances and **the split is not in the payload**. Fall back to
`primaryAmount`, but flag and count those rows; the currency attribution is a
guess. State the bound rather than hiding it.

### `INTERBALANCE` is a conversion, not a transaction

All such rows are untagged, so the sign tag is meaningless for them. One row is
the whole conversion: `primaryAmount` = destination credit,
`secondaryAmount` = source debit. No `secondaryAmount` means a same-currency
move between the user's own balances — net zero, exclude entirely.

**Keep spend and balance movement as separate numbers.** Burn excludes
`INTERBALANCE` both legs, because moving your own money between your own
currencies is not spending. A currency balance's movement *does* include its
leg, because it genuinely raises or lowers that balance.

## Working rules

1. `GET` only, unless the user explicitly asks to move money in that turn.
2. Walk the whole feed before quoting a total; the default page is small and a
   partial read silently understates.
3. Quote `amount − reservedAmount` when asked what is available.
4. Sum across every profile for any currency total.
5. Never present a figure derived from a single sampled page as a measured
   value — say how many rows and what date range it covers.
