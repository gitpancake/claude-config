# Parity release checklist

Each ID uses the inventory table letter and one-based data row in the frozen
private audit. Ranges are inclusive. Pass covers only the stated behavior.
Deferred means the stated dependency or proof is missing. No retirements
were approved. Claude remains available wherever behavior differs.

| Table | Rows | Result | Capability and evidence or blocker |
| --- | --- | --- | --- |
| A | 1-2,10,12-13,15-19,21-28,30 | deferred | Inactive project plugins need a confirmed use case and live fixture. |
| A | 3-9 | deferred | Client internals remain Claude-specific. |
| A | 11 | pass | Completed blind comparison on 12 synthetic diffs. See review-pilot for packet checks. |
| A | 14,20,29 | deferred | Documentation lookup, missing registration and type checking need project-specific replay. |
| B | 1-2 | deferred | Disabled project servers require owner opt-in. |
| B | 3-6 | deferred | Stale launcher paths need project repair. |
| B | 7-8 | deferred | Scoped servers need approved live fixtures. |
| C | 1-2,4-35,37-39 | deferred | Project notes stay isolated until individually reviewed. codex-project-notes tests isolation only. |
| C | 3,36 | pass | Project-local CV skill routes via the private replay below. |
| D | 1-6,10-11 | pass | Source links and executable discovery via paths and portable-install. |
| D | 7-9 | pass | Shared helper resolution via paths and rotation-link. |
| D | 12 | deferred | Background scheduling requires opt-in. |
| E | 1-3,5,9-13,16 | pass | Optional guide discovery and offline checks via codex-integrations. Live providers excluded. |
| E | 4,6-7,15 | pass | Diagnosis, planning, handoff and issue procedures via codex-workflows. |
| E | 8 | pass | Brief lookup via linear-roundtrip and read-only replay below. |
| E | 14 | deferred | Existing TDD skill needs a dedicated behavioral replay. |
| F | 1,12 | pass | Feedback and PR preparation via codex-shipping with fake remotes. |
| F | 2-3,5-9,11,13-17 | pass | Interactive procedures and explicit roles via codex-workflows. No automatic dispatch. |
| F | 4,10 | pass | Pickup and scope via linear-roundtrip. |
| F | 18-23 | pass | Shared context and five actions via the private replay below. |
| G | 1-3,5-12,14-23,39 | deferred | Plugin discovery does not establish runtime equivalence. Per-plugin fixtures required. |
| G | 4 | pass | Read-only review contract via codex-review. Reviewer count evaluated separately in A11. |
| G | 13 | deferred | Provider unavailable. |
| G | 24-38 | pass | Synced skill inventory via codex-discovery. Name collisions require explicit selection. |
| H | 1-6 | deferred | Client-specific permission settings cannot be imported wholesale. |
| H | 7-12,16 | deferred | Lifecycle and lane hooks remain Claude-only. |
| H | 13-15,17 | pass | Guard fixtures via codex and hook tests. Shell guards do not cover arbitrary tools. |
| I | 1-2,16,21 | pass | Optional integration guides via codex-integrations. No remote writes. |
| I | 3,25,56 | deferred | Local privacy and commit checks require separate installation proof on each host. |
| I | 4-5,8-15,37-39,48,51-55,57-63 | deferred | Lane automation, watchers and scheduling need separate supervised validation. |
| I | 6-7,22,34,46,64 | deferred | Private data utilities and local diagnostics lack portable fixtures. |
| I | 17 | pass | Linear helper via linear-roundtrip. |
| I | 18-20,23-24,47,49-50 | deferred | Interactive guides tested separately. Direct helper and template equivalence needs replay. |
| I | 26,35-36,40,42-45 | pass | Guard harness and command checks via codex and hook tests. |
| I | 27-33,41,65 | deferred | Session state and event handling require Claude lifecycle events. |
| J | 1-2,7,14 | deferred | Generated client state stays private and client-specific. |
| J | 3,10,19-21,27 | pass | Explicit project note isolation via codex-project-notes. No automatic memory import. |
| J | 4-6,8-9,11-13,15-18 | pass | Private overlay boundaries via private-settings and install-overlay. Credentials excluded. |
| J | 22-23 | pass | Install and rollback via portable-install and codex. |
| J | 24-26 | deferred | Status display, usage and protocol require client-specific support. |

## Replay

Run each named suite with `bash tests/NAME.test.sh` from the repository root.
Run hook fixtures with `for t in hooks/tests/*.test.sh; do bash "$t" || exit 1; done`.
The integration suite uses a local Buffer draft. The portable install suite
uses a disposable home. Keep live configuration untouched.
For inventory coverage run `python3 -B tests/parity_inventory.py` with an
optional private audit path. This checks row counts and coverage, not row
identity. Reconcile the mapping manually if the audit order changes.

In the private CV checkout run `python3 -B tests/codex_cv.py` and follow
the local raster inspection guide. Synthetic research, scan, letter, audit
and export produced two CV pages and one letter page without clipping.
Overflow, placeholder, unsupported claim and stale date checks rejected
bad inputs. Live model selection remains unverified.

The real feed retry change passed 31 tests at the merged tree. In that
project run `npm test -- GlobalFlashes.retry.test.tsx Feed.test.tsx FlashGrid.test.tsx`.
For Linear, run `python3 -B scripts/linear-brief.py locate ISSUE` with a
cached brief and compare its ID with an authorized read-only issue lookup.
Both resolved the same issue during replay. Keep private output local.
For A11, follow the [blind review procedure](../tests/review-pilot/README.md)
with fresh read-only sessions and a separately approved budget. The offline
suite checks packet generation only. Keep findings private. A small
synthetic sample cannot establish equivalence on real repositories.

Autonomous and mixed-client lanes are outside this checklist.
