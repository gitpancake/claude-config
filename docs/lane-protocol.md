# Lane Protocol — autonomous `wt` lanes

Single source of truth for the lane lifecycle: spawn → slices → pre-ship self-review →
`/ship` → review loop → done/handoff. Referenced by global CLAUDE.md and `/ship`, `/address-feedback`,
`/why-failing`, `/resume`. Read this when working in a lane (cwd under
`<repo>/.claude/worktrees/`) or spawning one.

## Semantics

`wt` = fire-and-forget. The lane owns its work end-to-end: read the brief, plan slices,
`/tdd` for behavior-changing slices, commit per layer, `/ship`, then the review loop below.
Feedback is NEVER deferred to a separate lane.

## Testing discipline

Test runs are SCOPED to the files your slice touches — never repo-wide. Never run a full
suite or suite-level script: bare `bun test`/`npm test` with no path, `test:all`, or
equivalents. A suite that calls a live model or a paid API burns real spend and wall-clock
for coverage CI already owns. Run only targeted
paths (`NUM_RUNS=1 NODE_ENV=test bun test <path/to/file>`); pre-existing failures outside
your slice are not yours to chase.

Never run a production build — `bun run build`, `next build`, or a stand-in for the CI
build check. CI owns that verdict on the PR. A local production build can take more memory
than the machine has, exhaust swap, and starve every sibling lane. `bun
type-check` is the local compile gate: cheap, required before ship, and sufficient.

Checks run FOREGROUND. `bun type-check` (seconds, not minutes) and
scoped tests run as one plain foreground Bash command. Never `run_in_background`, never
`cmd | tail -N` — the backgrounded pipe can hang forever after the check finishes,
and the spawn/poll scaffolding costs more wall-clock than the
check itself. Output too big → redirect to a file, then grep the file. Nothing in a lane
runs in the background.

Enforced mechanically: lanes run with background Bash tasks disabled and
a 10-minute foreground timeout (`claude-lane` env), and the `tail-pipe-guard` PreToolUse
hook denies any app process (`bun run script`, `bun test`, `node`, …) piped into tail/head,
checks backgrounded, and `tail -f` anywhere (it never exits; poll a file with `tail -n 40`
in a bounded loop). A denied call means fix the shape, not retry it.

Never kill build tools by a pattern match — `pkill -f "tsc --noEmit"` reaps sibling lanes'
in-flight checks and forces their re-runs; kill only PIDs you spawned.

A rebase or merge of main, conflicts resolved or not, needs NO local re-verify before the
push — push immediately with `--force-with-lease` (plain `git push` after a merge); CI's
`pr-checks` runs the same type-check on every push.

A lane's HEAD is its own branch, never `main`. The `main` ref is shared with the cockpit
and every sibling worktree: `git checkout main` in a lane parks it here, blocks checkout
everywhere else, and makes the next commit a commit on main. The `lane-main-guard` hook denies
`git checkout|switch main` in a lane. Need main's content? `git show origin/main:<path>`,
`git diff origin/main -- <path>`, or `git worktree add <scratch> --detach origin/main`.

## Dependencies are shared, read-only

`wt` links each lane's `node_modules` to the cockpit checkout's (`deps: linked -> …` on
spawn). One tree serves every lane, so a lane that changes it changes it for all of them.
Never run `bun install`, `bun add`, `bun remove`, `node-gyp`, a native-module rebuild, or
`rm -rf node_modules/<pkg>` from a lane, and never `cd` into the cockpit checkout to do it
there. A dependency change is a commit to `package.json` + `bun.lock` on your branch; the
cockpit installs it, once, when that merges.

A native module that crashes on load is not sibling contention and is not yours to rebuild.
A source-built native module can segfault the runtime on load and take down every lane
that shares the tree, where a clean install would never have built it.
Stop, say `native module crash: <module>` in your summary, and let the cockpit fix the
shared tree.

## Payload discipline

Context exhaustion — not difficulty — is why lanes hand off, and each handoff costs a full
respawn (brief + handoff re-read, ~20 min). Any command output that can exceed ~200 lines
goes to a FILE first (`> /tmp/<name>` or the scratchpad), then grep/head the file. Never
cat a data snapshot, JSON dump, query result, or full test log
into context. `Read` big files with `offset`/`limit` after a grep, never whole.

## Subagents in a lane: never `fork`

A `fork` inherits the lane's entire context, so parallel forks each start at the lane's
full size and grow from there. One can hit the turn cap mid-`git rebase` on the shared
worktree, another can run the PR review loop the parent already owns, and a fork that is
refused a nested fork spawns background agents instead.
Dispatch `general-purpose` / `Explore` / a layer specialist with a WRITTEN prompt that
carries the values it needs — never `subagent_type: "fork"`, never a `Workflow`. Parallel
agents on one worktree must own disjoint files; a shared file gets one agent, in sequence.
`WT_ULTRACODE` is off by default for the same reason: its "run a workflow for every task"
reminder is what licensed the fan-out, and its xhigh thinking is retained across the
lane's single mega-turn, where it is a large share of context growth.

An Agent result reading `[Request interrupted by user for tool use]` or `The user doesn't
want to proceed with this tool use` means the subagent was KILLED, not that it declined:
Esc in the lane pane ends every in-flight subagent at once, and a subagent that calls
`TaskStop` on itself gets the same text. Its edits are already on disk in the shared
worktree with no summary. Run `git status` + `git diff --stat`, read what landed, and
continue from there — never re-dispatch the same work blind, and never `TaskStop` your own
id. `Agent terminated early due to an API error … session limit / weekly limit` is a 429:
`lane-pause.sh external 'rate limited until <reset time>'` and stop; retrying burns the
budget the limit exists to protect. A `NOTE: this agent stopped at its 200-turn limit`
result is PARTIAL — the task was too big for one agent; split it, do not resume it.

## Manual testing: the lane produces the evidence

The brief's **Proof → Manual Tests** are the lane's to run — every step, before `/ship`.
The PR body carries the evidence, and any "tested" checkbox in the PR template is ticked
only when they ran. "Needs a human" is never a ship-time caveat: a step the lane truly
cannot reach pauses the lane (`WAITING:input`, below) BEFORE `/ship`, and everything else
runs. The capability is rarely missing, only the decision to use it.

**Run the whole manual test in ONE subagent, never inline.** A screenshot read back with
`Read` is large, and manual-test work is the most common open item when a lane hands off,
so doing it inline is what pushes a lane past its context budget after the PR is open.
Dispatch one `general-purpose` Agent with a written prompt that carries the PR URL, the
worktree path, the brief's Proof → Manual Tests steps, any ids the steps need, and an
absolute screenshot folder (`<your scratchpad>/manual-test`). It follows the repo's own
manual-testing doc end to end: it brings up the test environment, drives Playwright, reads
every PNG back, writes the manual-testing section and uploads the PNGs into the PR body
with `gh pr edit --body-file … --attach …`, then runs the repo's evidence check when it
has one. It returns at most 15 lines: the environment it used, each step marked pass or
fail with one line of what was seen, and the count of image references in the body that
are not `https://` URLs, which must be 0; `lane-done.sh` refuses a body with such a
reference. The lane never `Read`s a screenshot itself; the subagent only moves the work
out of the lane's context. A failed step is the lane's to fix: fix, push, re-dispatch it.

**Browser = the repo's Playwright, always.** Never Claude in Chrome (`mcp__claude-in-chrome__*`):
`claude-lane` launches with `--no-chrome`, and uploads go through `gh pr edit --attach`.
A `gh` too old for `--attach` → upgrade it, then retry; still failing → `lane-pause.sh
creds 'gh --attach unavailable'`.

The full procedure is the repo's own testing doc. What the subagent does:

1. Push, then bring up the repo's preview or dev environment for the branch.
2. Authenticate the way the testing doc says, as a test account.
3. Write a throwaway Playwright script at the worktree root: headless, screenshots into
   the scratchpad. Read every screenshot back. Delete the script; never commit it.
4. Put the evidence in the PR body itself, uploaded with GitHub's own attach. `pr-body.md`
   sits in the same folder as the PNGs, each step references its screenshot as
   `![alt](01-step.png)`, and `--body-file` plus every `--attach` go in ONE `gh pr edit`
   call. `--attach` rewires only a reference whose path resolves to the attached file;
   anything else stays a broken image and the upload lands as an orphan at the bottom,
   which counts as missing evidence. NEVER an evidence branch, never a blob link into the
   repo, never an image in the PR diff. Next to each screenshot, paste the outcome as text
   a reader can check: the API response, the database row, the rendered message.

Never the Playwright MCP (lanes have none), never a hand-rolled auth script. Anything
verifiable over HTTP without a browser, `curl` it and paste the output. Messaging steps
(chat, SMS, email) are NOT exemptions: drive the channel through a test channel or a
synthetic inbound event, verify the send or the denial in the dev database, and paste the
rows. The only exemption is a screen no script can reach — a third-party OAuth consent
page, a live voice call — and that is `lane-pause.sh` `WAITING:input:<what>` with the URL
in `## Local notes`, before `/ship`, never a note in the PR body.

## Pre-ship self-review

Every lane runs this after its last slice is committed and BEFORE `/ship-pr`. Four steps,
all done by you in this session. The review itself happens after the PR opens (§Review
loop).

1. **Simplify.** Run `/simplify` on your complete body of work: the whole branch diff
   (`origin/main...HEAD`), every slice, not only the last one. Apply what it finds. The
   pass covers all of these:
   - missed opportunities for simplicity;
   - code that makes sense to be shared, reused instead of copied;
   - code that is now dead, removed;
   - leftovers from previous attempts, removed;
   - shortcuts you took, done properly.

   Commit the pass on its own, then run step 2 on the result.
2. **Mechanical gates (and again before every push).** Run the checks CI runs, foreground,
   and fix every red first. They are the repo's own: its guard runner if it has one, then
   typecheck, lint, and the unit tests scoped to the touched paths — otherwise whatever its
   `.github/workflows/` runs under `pr-checks`.
3. **Hygiene pre-check.** Run the repo's own review checklist (`REVIEW.md`,
   `CONTRIBUTING.md`, or the PR template) against the diff: does it touch a persisted shape
   (→ the PR body must tell the migration story)? Does it change a user-facing surface
   (→ screenshots required: produce them per §Manual testing and put them in the PR body at
   open time)? Does the brief's Proof list manual tests (→ every one ran, evidence pasted in
   the body, checkbox ticked)? A persisted-shape change → write the finding into
   `## Local notes`, and `lane-pause.sh` with `WAITING:input:<what the human must supply>`
   right after the PR opens.
4. **Squash fix commits** into the slice commit each one corrects before `/ship-pr`
   (`git rebase -i` is unavailable; use `git reset --soft <slice-parent>` + recommit, or
   `git commit --fixup` + `GIT_SEQUENCE_EDITOR=true git rebase --autosquash`). Never squash
   after the PR is open.

Then `/ship-pr`. It fetches the base and rebases the branch onto it before the first push, so
`/code-review` sees the diff as it will merge; a conflict that is not trivial stops the lane
(`commands/rebase.md` §4).

## Review loop (after `/ship-pr`)

There is no review bot, no commit-status gate and nothing to poll: the lane reviews its own
work with **`/code-review`** on the branch diff, in-session, right after `/ship-pr` opens
the PR.

1. **Run it.** `/code-review` on `origin/main...HEAD`. Default effort; `high` when the diff
   crosses persistence, auth, money or a public interface.
2. **Judge every finding.** Blockers first, then nits. A finding you reject is rejected in
   writing in `## Local notes` with the evidence that makes it wrong — never silently.
3. **Fix on the PR branch**, commit per layer, push. Findings are never deferred to another
   lane and never left for the cockpit.
4. **Re-run `/code-review` once** after the fix pass when the fixes touched logic rather
   than prose. A third round means the lane is iterating on itself — stop and pause with
   `review` instead.
5. **CI still gates the head.** `lane-done.sh` refuses a red head, so wait for the
   check-runs on the final sha (`gh pr checks <PR> --watch` under Monitor, one call) before
   finishing.

Human comments can still land on the PR after the lane is done — those are the cockpit's
`/address-feedback` pass, not the lane's.

## Stop conditions

Every stop ends in exactly ONE of three final tool calls: `~/.claude/scripts/lane-done.sh`
(writes `DONE`, flashes the tab green), `~/.claude/scripts/lane-pause.sh <code> '<detail>'`
(codes in `~/.claude/agent-state-vocab.md`), or `~/.claude/scripts/lane-handoff.sh <doc>`.
A turn that ends with none of them shows on the cockpit as `stopped without a pause code`,
red, and counts as a breach. A lane stops ONLY on:

1. Every `/code-review` finding on the final sha judged, every valid blocking one fixed and
   pushed, plus every CI check-run on that sha green (`lane-done.sh` refuses a red head),
   + `lane-done.sh` run.
2. Genuine blocker: ambiguity not in the brief (`ambiguity`), repeated test failure on the
   same root cause (`test-loop`), missing credential (`creds`), a finding that is really a
   design change (`input`), or a second `/code-review` round that still leaves blockers
   (`review`, never a third round).
3. CI red on the final sha for a cause outside the diff (infrastructure, a flaky external
   dependency, a missing repo secret) after one honest attempt → `lane-pause.sh review
   'PR #<N>: <the red check> — <why it is not the diff>'`, without claiming done.
4. Ctx nudge with a full slice still remaining → handoff (below).

## Ctx nudge + handoff

`lane-ctx-nudge.sh` (PostToolUse, non-blocking) injects reminders at context tiers; your
kickoff prompt states the current numbers. There is one set
of tiers before the PR is open and a higher set after it (finish in place, then hand
off): most handoffs are written after the PR is open, and each one costs a respawn that
re-reads the baseline context to finish a review round. On nudge:

- **PR open, no slice left** (review rounds, finding fixes, manual-test subagent, rebase)
  → finish it in this session + `lane-done.sh` or a pause code. Hand off only at the
  last post-PR nudge.
- **Review-only remainder** (one status poll + one feedback pass) → finish it +
  `lane-done.sh`. A review-only remainder NEVER justifies a handoff.
- **Handing off with a PR open** → the short post-PR form of `/handoff` (PR URL,
  unpushed commits, open findings, what is left, gotchas). The resumed session trusts it
  and does not re-run type-check, tests or AC greps before its next action; CI verifies the
  next push.
- **Full slice remaining** → wrap + commit, `/handoff`, then
  `~/.claude/scripts/lane-handoff.sh <doc>` as the FINAL tool call — wt-lanes' lane-run.sh
  respawns a fresh session that `/resume`s the doc and continues the brief, incl. any
  pending review loop. A `/handoff` without the `lane-handoff.sh` state write strands the
  lane: nothing respawns.
- Never compact in a lane.

## Spawning a fix/feedback lane from the cockpit (existing PR branch)

Used by `/address-feedback` and `/why-failing` after their plan is written:

```bash
[[ "$PWD" == */.claude/worktrees/* ]] && IN_LANE=1 || IN_LANE=0
# cockpit (IN_LANE=0): plan already at ~/.claude/plans/PR-<N>-<purpose>.md, then:
wt --branch <headRefName> PR-<N>-<purpose>
```

`wt`'s pre-spawn `git fetch origin` makes `origin/<headRefName>` available; `--branch`
checks out the real PR branch (and reuses a worktree that already holds it — no
double-checkout error). The `PR-<N>-*` pseudo-ticket plan filename is what makes `wt`
auto-kick-off the autonomous loop. Already in a lane (`IN_LANE=1`) → don't recurse;
continue inline.

## tmux: `wt` owns lane windows, and every call names its target

`wt` is the only thing that creates a lane window. Never hand-roll `tmux new-window` for a
lane, and never `nohup` one — a detached process has no pane and loses its scrollback.

`wt` spawns the window into the dedicated `wt` session and links it into whatever session
the user is attached to, so it appears in their cockpit without anyone asking. The window
lives in both at once, so `wt:<label>` stays its stable address. Opt out with `WT_NO_LINK=1`.
Do not move a lane window between sessions: `tmux move-window` breaks that address.

Every tmux call from an agent takes an explicit `-t <session>:<window-name>` target. The
Bash tool runs outside tmux, where an untargeted command resolves to the *user's* active
window — `tmux rename-window "x"` renames the window they are sitting in. Address windows
by name, never by index: closing a window renumbers the rest, so a stale index can land on
a live lane.

Never send Esc, Ctrl-C, or a keystroke into a lane pane while the lane is mid-turn: Esc
kills every in-flight subagent and hands the lane a bare `[Request interrupted…]` result
in place of each one's summary. Read the pane; if the lane must stop, `lane-pause.sh` it.

