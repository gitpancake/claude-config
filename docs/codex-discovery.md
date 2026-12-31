# Codex capability review

Keep Claude configuration intact. Use native Codex features and existing skills
first. Install nothing from cache automatically. Revisit a gap when a task
requires specific permissions or a missing capability.

## Repeat the review

Run `python3 -B codex/discovery.py --project .` with Python 3.11+ from a trusted
checkout. Omit `--project .` to skip repository files. This on-demand report
reads local metadata and compares guide bytes. It never starts configured
commands, queries providers or changes startup hooks. Only reviewed skill names
appear in output. Investigate any unclassified count privately before extending
the table. Missing files contribute zero. Malformed input can stop the report.

## Evidence from the reviewed machine

* Claude had 26 cached plugin versions. Four had no registration. Registry
  scope counts were 13 user, seven project and two local. Five registered
  cache directories contained MCP manifests. Those files alone establish
  neither activation nor working connections.
* Three global Claude flags requested enablement, including one missing
  registration. The prior CLI check confirmed Context7 enabled. Use official
  documentation search for reference lookups and repository type checks for
  TypeScript diagnostics. Interactive language service parity remains untested.
  Keep the missing provider unresolved until a concrete task needs it.
* Three registered plugin identifiers had positive historical counters.
  Context7 overlapped confirmed enablement. Caveman and Vercel had historical
  signals only. Keep style choices opt-in and require explicit deployment
  authority. Counters cannot establish current use or which project needs a
  provider. Codex had no explicit global plugin flags. Host-supplied skills
  and connectors can still appear in individual sessions.
* A refresh found one global MCP entry per client. Both had the same name,
  command and arguments. Keep that registration without duplicating it.
  Environment, credentials, health and account access remain unverified.
  The Claude client recorded eight project entries including two disabled.
  Preserve project boundaries and disabled choices. The lane manifest and
  reviewed checkout had no direct MCP entries. Recheck each target separately.

## Synced skill decisions

Two synced copies existed per name. The five overlapping names were available
in the reviewed Codex session. None of their synced guides matched a local
Codex guide byte for byte. Local comparison covers user and system guides
under the agent and Codex skill roots. A name match makes no guarantee about
supporting assets or behavior. Only docx and skill-creator had positive
same-name historical counters, which cannot identify the copy used.

| Synced name | Local name match | Decision and remaining gap |
| --- | --- | --- |
| `android-widget-builder` | No | Use project Android tooling. Validate rendering with the target runtime. |
| `built-in-browser` | No | Use web search for references and webapp-testing for local pages. Embedded browser control remains unverified. |
| `chrome-browser` | No | Use isolated browser tests. Existing Chrome session access requires separate approval. |
| `computer-use` | No | Prefer CLI and app tools. Desktop control remains unavailable in this review. |
| `deep-research` | No | Search and cite primary sources. Background research jobs remain unverified. |
| `docs` | No | Use connected Pages when available or docx for local files. Check remote format support first. |
| `docx` | Yes | Retain local docx and check rendering on sample documents. |
| `google-workspace` | No | Require an approved connector for the requested service and account. |
| `import-memory` | No | Use reviewed [project notes](project-notes.md) for selected context only. |
| `iphone-widget-builder` | No | Use project iOS tooling. Validate with the target simulator. |
| `morning` | No | Produce an on-demand summary from authorized sources. Schedule only on request. |
| `pdf` | Yes | Retain local pdf and verify extraction or rendering as needed. |
| `pptx` | Yes | Retain local pptx and inspect slide layout. |
| `skill-creator` | Yes | Use the host system guide. Check which version is selected when user and system copies coexist. |
| `xlsx` | Yes | Retain local xlsx and check formulas and formatting on representative files. |

## Offline proof

Run `bash tests/codex-discovery.test.sh`. With Codex CLI 0.180.0 the clean
temporary home advertised the synthetic docx guide and a single fixture MCP
server. The app server read a static resource from that server. Without Codex,
that test skips and metadata tests still run. Run
`bash tests/codex-integrations.test.sh` for adapter fixtures. These checks
leave live vendor availability and real document fidelity untested.
