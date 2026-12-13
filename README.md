# claude-config

A complete, opinionated setup for [Claude Code](https://claude.com/claude-code): global instructions, slash commands, skills, subagents, safety hooks and helper scripts, kept in one repo and symlinked into `~/.claude`.

It is built around one workflow. You write a ticket as a brief, a parallel agent picks it up in its own git worktree, and it carries the work through to a reviewed pull request while you do something else.

Nothing personal lives here. Keys, account ids and anything about you stay in two untracked places on your machine, and a pre-commit check refuses a commit that would leak them.

## Contents

- [What you get](#what-you-get)
- [Requirements](#requirements)
- [Install](#install)
- [How it is laid out](#how-it-is-laid-out)
- [Your private overlay](#your-private-overlay)
- [The workflow](#the-workflow)
- [Hooks](#hooks)
- [Skills](#skills)
- [Scripts](#scripts)
- [Making it yours](#making-it-yours)
- [Uninstall](#uninstall)
- [Related projects](#related-projects)
- [Contributing](#contributing)
- [License](#license)

## What you get

| Piece | Where | What it does |
| --- | --- | --- |
| Global instructions | `CLAUDE.md` | Rules loaded into every session: verify before stating, diagnose from evidence, code quality, cost discipline, git workflow. |
| Slash commands | `commands/` | 13 commands that run the ticket-to-PR workflow. |
| Skills | `skills/` | 13 skills: working methods (`tdd`, `diagnose`, `handoff`) and API guides for services with no good CLI. |
| Subagents | `agents/` | `backend`, `frontend`, `infra`, `bugfinder`. |
| Hooks | `hooks/` | Guards that block known-bad tool calls, plus context and handoff automation. |
| Scripts | `scripts/` | Thin API clients and maintenance scripts, called by the commands and skills. |
| Settings | `settings.json`, `lane-settings.json` | Hook registration, permissions, statusline; a slimmer profile for autonomous lanes. |
| Statusline | `statusline-command.sh` | Context-window bar and rate-limit warnings. |
| Docs | `docs/` | The lane protocol, design principles, retro template. |

## Requirements

- Claude Code
- `bash`, `git`, `jq`, `python3` (standard library only)
- `gh`, for the pull-request commands
- `tmux` and [wt-lanes](https://github.com/gitpancake/wt-lanes), for parallel lanes (`/pickup`, `/epic`, the lane hooks)
- `bun`, only for `/self-audit`

macOS and Linux both work. The LaunchAgents are macOS only and are off unless you ask for them.

## Install

```bash
git clone https://github.com/gitpancake/claude-config ~/.claude-config
~/.claude-config/install.sh
```

The repo can live anywhere; the installer links from wherever you cloned it.

`install.sh` is safe to run again, and it never deletes anything of yours. If a file it wants to link already exists as a real file, that file is moved to `~/.claude/backups/claude-config-<timestamp>/` first.

Then:

1. Fill in `~/.claude/.env`. The installer creates it from `.env.example`. Set only the services you use.
2. Fill in `~/.claude/local/CLAUDE.md` with your Linear team key and where your code lives.
3. List your own name, domains and project names in `~/.claude/local/personal-patterns`, if you plan to push changes anywhere.
4. Restart Claude Code.

Optional, macOS only:

```bash
~/.claude-config/install.sh --launchd
```

This installs three LaunchAgents. **One of them deletes session transcripts older than 14 days** from `~/.claude/projects/`, another prunes old plans, and the third reaps dead lanes. The plan pruner works on `~/.claude/plans/`; if that folder does not exist, `scripts/prune-plans.sh` prunes nothing and exits 0. Read `launchd/` before turning it on.

## How it is laid out

Claude Code reads and writes `~/.claude`. That folder also fills up with transcripts, memory, caches and session state, none of which belong in git. So this repo is not `~/.claude`. It sits beside it, and the installer links each tracked file into place:

```
~/.claude-config/            this repo
  CLAUDE.md             ->   ~/.claude/CLAUDE.md
  agents/*.md           ->   ~/.claude/agents/
  commands/*.md         ->   ~/.claude/commands/
  hooks/*               ->   ~/.claude/hooks/
  scripts/*             ->   ~/.claude/scripts/
  skills/<name>/        ->   ~/.claude/skills/<name>
  docs/, lane-bin/      ->   ~/.claude/docs, ~/.claude/lane-bin
  bin/*                 ->   ~/.local/bin/
  settings.json         ->   ~/.claude/settings.json

~/.claude/                   never tracked
  .env                       your keys and ids
  local/                     your private overlay
  projects/, sessions/ ...   Claude Code's own state
```

Everything refers to itself through `~/.claude/...`, never through the clone path. An edit in the repo is live at once; `CLAUDE.md` is read at session start, a hook on its next event, and `settings.json` after a restart.

## Your private overlay

Two places hold everything that is about you. Both are outside the repo.

**`~/.claude/.env`** holds keys and scalar settings. `.env.example` lists every name. Scripts read it themselves; skills load it with `set -a; . ~/.claude/.env; set +a`.

**`~/.claude/local/`** holds prose and overrides:

| File | Purpose |
| --- | --- |
| `CLAUDE.md` | Private instructions. The shared `CLAUDE.md` ends by importing it. |
| `<skill>.md` | Account facts for a skill: project ids, DNS zones that must not be touched, which profile holds what. The skill reads it first. |
| `settings.json` | Merged over the shared `settings.json`. Objects merge; any list of plain strings (such as `permissions.allow`) is joined. |
| `lane-settings.json` | The same, for lanes. |
| `personal-patterns` | Regexes that must never be committed. |

When `local/settings.json` exists, `~/.claude/settings.json` is a generated file and not a symlink. Claude Code writes to that file when you change a setting in the app or approve a permission. The next `install.sh` run moves those changes into `local/settings.json` before it rebuilds the file, so they survive. It knows what changed by comparing the live file with `local/.generated-settings.json`, the copy it saved on the previous run.

Safety rules. Before it rewrites the overlay, the installer copies the old one to the backup folder as `overlay-settings.json`. If you set the same key in the app and by hand in the overlay, your hand edit wins and the installer prints the key. A list of plain strings is absorbed as the strings you added or removed. Any other list, such as `hooks.PreToolUse`, is not absorbed: the installer prints its path and moves the live file to the backup folder. The same happens when the live file lost most of its keys, and the overlay is left alone. If the overlay cannot be written, the live file goes to the backup folder instead.

Three limits. A value you remove in the app comes back if the shared `settings.json` also sets it. A run with no saved copy to compare with cannot tell what changed, so if the live file differs from what it would write, it moves that file to the backup folder. An overlay that already holds a whole copied list keeps overriding the shared one.

### The leak check

`scripts/check-personal.sh` runs before every commit. It fails when a tracked file contains an absolute home path, something shaped like an API key, or a match for a line in your `personal-patterns`. `LICENSE` is exempt from your patterns, because it names the copyright holder. Run it by hand at any time:

```bash
~/.claude-config/scripts/check-personal.sh
```

## The workflow

Linear is the tracker. A ticket is one issue, and its description is the brief. Each issue has a working copy on disk under `~/.claude/tickets/<project>/<area>/<slug>.md`, which is what an agent reads. `scripts/linear-brief.py` moves briefs between the two.

| Command | What it does |
| --- | --- |
| `/scope <problem>` | Turns free text into an engineered brief and files it as an issue. Large work becomes an epic with child stories and a dependency order. |
| `/rescope` | Refines an existing brief with new notes and pushes it back. |
| `/pickup <ticket> <base>` | Pulls the brief, syncs the base branch, spawns an autonomous lane. |
| `/epic <epic> <base>` | Confirms the story order and spawns the next unblocked child. |
| `/ship-pr` | Commits, pushes, opens the PR from the repo's template, then reviews the diff. |
| `/address-feedback <PR>` | Triages review comments and spawns a lane on the PR's branch. |
| `/why-failing <PR>` | Reproduces failing CI locally and finds the cause. |
| `/rebase`, `/rebase-all` | Rebase one branch, or every open PR, onto its base. |
| `/resume` | Continues from the most recent handoff document. |
| `/retrospective` | Writes a retro from PRs, git history and tickets. |
| `/arch-audit` | Sweeps for architecture smells and proposes tickets. |
| `/self-audit` | Audits your own config and a week of sessions for waste. |

A lane is one Claude session in its own worktree and tmux window. It reads the brief, plans, writes tests first where behaviour changes, commits per layer, simplifies its whole change with `/simplify`, opens the PR, reviews its own diff with `/code-review`, fixes what it finds, and stops when CI is green. `docs/lane-protocol.md` is the contract a lane follows. Before its context fills, it writes a handoff document and a fresh session resumes from it.

To use a different tracker, replace `scripts/linear-brief.py` with a script that offers the same subcommands (`file`, `pull`, `push`, `state`, `link`, `list`).

## Hooks

Registered in `settings.json`. The four guards run through one dispatcher, `hook-dispatch.sh`, driven by `hooks/guards.json`, where each can be turned off.

| Hook | Event | What it does |
| --- | --- | --- |
| `tail-pipe-guard.sh` | PreToolUse | Blocks piping a long-running process into `tail` or `head`, which hangs. |
| `pg-set-guard.sh` | PreToolUse | Blocks session-level `SET` through `psql`; on a pooled connection it leaks into the live app. |
| `worktree-write-guard.sh` | PreToolUse | Blocks a lane writing outside its own worktree. |
| `lane-main-guard.sh` | PreToolUse | Stops a lane checking out `main`. |
| `push-main-guard.sh` | PreToolUse | Denies any `git push` whose destination is `main`/`master` (`HEAD:main`, `+x:main`, `refs/heads/main`), in lanes and the cockpit. |
| `debug-router.sh` | UserPromptSubmit | Routes "why is this failing" prompts to `/why-failing` or the `diagnose` skill. |
| `clear-handoff.sh` | SessionEnd | Writes a handoff document when you `/clear` a long session. |

`settings.json` also registers `agent-state-*.sh`, `precheck-stop.sh`, `lane-ctx-nudge.sh` and `lane-reaper.sh`. Those ship with [wt-lanes](https://github.com/gitpancake/wt-lanes), which links them into `~/.claude/hooks/`.

Tests for the guards are in `hooks/tests/`. Run each with `bash hooks/tests/<name>.test.sh`; they build their own fixtures. `guard-cases.sh`, the golden-output harness, still needs `GUARD_TEST_REPO` set to a repo that has a lane.

## Skills

**Methods**

| Skill | Use |
| --- | --- |
| `tdd` | Red, green, refactor. |
| `diagnose` | Reproduce, minimise, hypothesise, instrument, fix, add a regression test. |
| `grill-with-docs` | Stress-tests a plan against the domain model and records the decisions. |
| `to-issues` | Breaks a plan into thin vertical tickets. |
| `handoff` | Compacts a session into a document another agent can resume from. |

**Service guides.** Each records the auth quirks and response shapes that were found by running the calls, and each reads your account facts from `~/.claude/local/<skill>.md`.

| Skill | Service |
| --- | --- |
| `linear` | Linear, GraphQL |
| `railway` | Railway, CLI and GraphQL |
| `backblaze` | Backblaze B2, native and S3 APIs |
| `namecom` | name.com DNS |
| `pinecone` | Pinecone, REST |
| `fireworks` | Fireworks AI, OpenAI-compatible |
| `buffer` | Buffer, GraphQL |
| `wise` | Wise, read-only |

Several of these reach production systems or real money. Each skill states its own rule for writes, and the default is read first, then confirm.

## Scripts

| Script | What it does |
| --- | --- |
| `linear-brief.py` | The bridge between Linear issues and brief files. |
| `langsmith.py`, `axiom.py`, `granola.py`, `pocket.py`, `buffer.py` | Thin API clients, standard library only. |
| `granola-tix-review.py` | Reviews meeting transcripts against open tickets and suggests changes. |
| `git-watch.py` | A live pane of commits across your repos. |
| `redact_chatlogs.py` | **Destructive.** Redacts secrets in the `memory/` folders under `~/.claude/projects/` and **deletes every other file there**, transcripts included. Nothing calls it; read it before you run it. |
| `check-personal.sh` | The leak check. |
| `plan-lint.sh`, `prune-plans.sh`, `verify-clean.sh`, `self-audit.ts` | Maintenance, called by commands and LaunchAgents. |

`bin/claude-lane` is the launcher a lane runs under: no MCP servers, no background tasks, a hard timeout, and the slimmer `lane-settings.json`. `lane-bin/bun` wraps `bun` with a timeout inside lanes.

## Making it yours

`CLAUDE.md` is opinionated on purpose. It asks for terse replies, no code comments, and a specific git and ticket workflow. Read it before you install, and change what does not fit; it is the file that shapes every session.

- Drop a command, skill or agent by deleting it and running `uninstall.sh` then `install.sh`.
- Turn a guard off in `hooks/guards.json`.
- `settings.json` sets `permissions.defaultMode` to `auto`, allows all `Bash`, and skips the permission prompts. Tighten that if you are not comfortable with it.
- Keep private rules in `~/.claude/local/CLAUDE.md` so you can still pull updates.

## Uninstall

```bash
~/.claude-config/uninstall.sh
```

This removes every symlink that points into the repo and unloads the LaunchAgents. It leaves `~/.claude/.env`, `~/.claude/local/` and a generated `settings.json` alone. Files the installer set aside are still in `~/.claude/backups/`.

## Related projects

- [wt-lanes](https://github.com/gitpancake/wt-lanes): the worktree lane runner (`wt`, `wt-gc`, the agent board) these commands drive.
- [tix](https://github.com/gitpancake/tix): a terminal explorer for the ticket tree.

## Contributing

Issues and pull requests are welcome. Three rules:

1. No account-specific facts. A skill documents how a service behaves, never what is in someone's account.
2. Record only what you ran. If a call was not exercised, say so in the skill.
3. `scripts/check-personal.sh` must pass.

## License

[MIT](LICENSE)
