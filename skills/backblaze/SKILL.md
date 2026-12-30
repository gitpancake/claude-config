---
name: backblaze
description: 'Operate Backblaze B2 object storage — authorize, create/inspect buckets, set lifecycle rules, mint scoped application keys, upload/download/list/delete objects, check usage. Trigger: "backblaze"/"b2"/bucket/lifecycle rule/object storage/image storage bill/scoped app key.'
---

# Backblaze B2

Two ways in. Use the **native API** for anything account-shaped — buckets,
lifecycle rules, application keys, usage. Use the **S3-compatible API** for
object I/O from application code, because that is what the AWS SDKs speak.

The two APIs do not accept the same credentials. Read the first gotcha
before anything else.

## Auth

Credentials live in `~/.claude/.env.local` (mode 600):

```bash
agent-with-settings backblaze bash -s <<'BASH'
# Put the required helper definitions and API call here.
BASH
```

Never echo either value, never paste one into a command the user will read
back, never commit one. Mask when you must show something: `${B2_KEY_ID:0:4}…`.

Authorize and cache the result — the token is good for 24 hours:

```bash
curl -s -u "$B2_KEY_ID:$B2_APPLICATION_KEY" \
  https://api.backblazeb2.com/b2api/v4/b2_authorize_account -o /tmp/b2auth.json
API=$(jq -r .apiInfo.storageApi.apiUrl       /tmp/b2auth.json)
S3=$( jq -r .apiInfo.storageApi.s3ApiUrl     /tmp/b2auth.json)
DL=$( jq -r .apiInfo.storageApi.downloadUrl  /tmp/b2auth.json)
TOK=$(jq -r .authorizationToken              /tmp/b2auth.json)
ACC=$(jq -r .accountId                       /tmp/b2auth.json)
```

Every later native call is `POST $API/b2api/v4/<endpoint>` with
`Authorization: $TOK` and a JSON body.

The account id, region, endpoints and which key is stored live in `~/.claude/local/backblaze.md`, outside this repo. Read that file first when it exists. When it does not, discover the facts with the read calls here and offer to record them there.
A master key is unrestricted: `allowed.buckets` and `allowed.namePrefix` are
both null and it carries every capability.

## Gotchas — all verified against a live account, not guessed

- **The master key does not work with the S3 API.** It returns
  `403 InvalidAccessKeyId: Malformed Access Key Id` on every S3 call. Only
  non-master application keys work there. Application code therefore always
  gets a scoped key; the master key stays on the admin machine.
- **Key shapes differ and that is how you tell them apart.** Master: 12-char
  hex ID, 42-char secret. Non-master: 25-char ID, 31-char secret beginning
  with `K`. If a "key ID" is 12 hex chars, it is the account ID and the key
  is a master key.
- **`b2_create_key` on v4 takes `bucketIds` (a list), not `bucketId`.** The
  singular form fails with `400 bad_request … deprecated in favor of
  bucketIds list`.
- **Capabilities are at `.apiInfo.storageApi.allowed.capabilities`**, not
  `.apiInfo.storageApi.capabilities`. The latter is null and will quietly
  break a jq pipeline.
- **A public bucket requires payment *history*, not a card on file.**
  `b2_create_bucket` with `"bucketType":"allPublic"` returns
  `401 no_payment_history` until an actual charge has settled — adding a
  payment method is not enough, and verified 2026-09-19 the error persists
  immediately after one is added. Create the bucket `allPrivate` to reserve
  the name and unblock everything else, then flip it with a single
  `b2_update_bucket` call once billing has cleared. Anonymous GETs against a
  private bucket return 401; the same URL with `Authorization: $TOK` returns
  200.
- **An S3 `DeleteObject` is a *hide*, which `writeFiles` allows.** A key with
  `writeFiles` and no `deleteFiles` can still make an object disappear over
  the S3 API, because B2 maps the call to `b2_hide_file`. Withholding
  `deleteFiles` therefore buys nothing on its own. If some prefix holds data
  that must not be destroyed, protect it with `namePrefix` on the key rather
  than by trimming capabilities.
- **Lifecycle day counts must be a positive integer or null, never 0.**
- **rclone calls CreateBucket before uploading**, which a bucket-scoped key
  is not entitled to do. Always pass `--s3-no-check-bucket`.

## Buckets and lifecycle

```bash
# list
curl -s -X POST "$API/b2api/v4/b2_list_buckets" -H "Authorization: $TOK" \
  -H 'Content-Type: application/json' -d "{\"accountId\":\"$ACC\"}" \
  | jq -r '.buckets[] | "\(.bucketName)\t\(.bucketType)\t\(.bucketId)"'

# create, with a rule expiring one prefix after a year
curl -s -X POST "$API/b2api/v4/b2_create_bucket" -H "Authorization: $TOK" \
  -H 'Content-Type: application/json' -d "{
    \"accountId\":\"$ACC\", \"bucketName\":\"NAME\", \"bucketType\":\"allPrivate\",
    \"lifecycleRules\":[{\"fileNamePrefix\":\"feed/\",
      \"daysFromUploadingToHiding\":365, \"daysFromHidingToDeleting\":1}]
  }" | jq -c '{bucketId, bucketType, lifecycleRules}'
```

`b2_update_bucket` takes the same `lifecycleRules` shape and **replaces** the
whole array, so read the current rules first and send the full set back. A
prefix with no rule never expires — that is how you get a permanent tier and
an expiring tier in one bucket.

## Scoped application keys

Mint one per application. Give it the narrowest capability set that works;
`listBuckets,listFiles,readFiles,writeFiles` covers a read/write client that
relies on lifecycle rules rather than explicit deletes.

```bash
curl -s -X POST "$API/b2api/v4/b2_create_key" -H "Authorization: $TOK" \
  -H 'Content-Type: application/json' -d "{
    \"accountId\":\"$ACC\", \"keyName\":\"my-app\",
    \"capabilities\":[\"listBuckets\",\"listFiles\",\"readFiles\",\"writeFiles\"],
    \"bucketIds\":[\"BUCKET_ID\"]
  }" -o /tmp/b2key.json && chmod 600 /tmp/b2key.json
```

Add `"namePrefix":"feed/"` to confine a key to one prefix. Verified
2026-09-19 that B2 enforces it on the S3 API too: a `feed/`-scoped key gets
`AccessDenied` writing or deleting under `keep/`, while an unscoped key on
the same bucket does both. This is the only real way to make one tier
untouchable by a high-volume writer.

The secret is returned **once**. Write it straight to its destination and do
not print it. `b2_list_keys` shows IDs and capabilities but never secrets;
`b2_delete_key` takes `applicationKeyId`.

## Objects

Native upload is two calls — get a URL, then POST to it. No SDK needed:

```bash
UP=$(curl -s -X POST "$API/b2api/v4/b2_get_upload_url" -H "Authorization: $TOK" \
  -H 'Content-Type: application/json' -d "{\"bucketId\":\"$BID\"}")
curl -s -X POST "$(jq -r .uploadUrl <<<"$UP")" \
  -H "Authorization: $(jq -r .authorizationToken <<<"$UP")" \
  -H "X-Bz-File-Name: feed/name.jpg" -H "Content-Type: image/jpeg" \
  -H "X-Bz-Content-Sha1: $(shasum -a 1 FILE | awk '{print $1}')" \
  --data-binary "@FILE" | jq -c '{fileName, fileId, contentLength}'
```

An upload URL is single-threaded and expires; fetch a fresh one per worker
and re-fetch on 503. Deleting needs both `fileName` and `fileId`, from
`b2_list_file_versions` — and every version must go before the bucket will
delete.

S3 side, with a scoped key:

```bash
export RCLONE_CONFIG_X_TYPE=s3 RCLONE_CONFIG_X_PROVIDER=Other \
       RCLONE_CONFIG_X_ENDPOINT="$S3" RCLONE_CONFIG_X_REGION="$B2_REGION" \
       RCLONE_CONFIG_X_ACCESS_KEY_ID=… RCLONE_CONFIG_X_SECRET_ACCESS_KEY=…
rclone lsl "X:BUCKET"
rclone copyto --s3-no-check-bucket FILE "X:BUCKET/keep/name.jpg"
```

From application code use `@aws-sdk/client-s3` pointed at `s3ApiUrl` with
`region` `$B2_REGION` and `forcePathStyle` left at its default.

Public object URL, once the bucket is public:
`${downloadUrl}/file/${bucketName}/${fileName}`.

## Cost shape

$6.95/TB/month, first 10 GB free. Egress is free up to 3x average monthly
stored bytes, then $0.01/GB, and free without limit through partner CDNs
including Cloudflare. For read-light workloads the 3x allowance is usually so
far above real traffic that no CDN is needed — check before adding one.
Transaction classes are billed separately; confirm current Class A/B/C rates
on the console rather than assuming, since Backblaze has changed them.
