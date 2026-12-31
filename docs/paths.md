# Installation paths

See [portable setup and rollback](portable-install.md) for a complete two-client rehearsal.

The checkout holds the source. The installer links it into the configuration directory.
Keep the checkout in a stable location. Removing a temporary worktree breaks links to it.

| Override | Default | Used by |
|---|---|---|
| `AGENT_CONFIG_ROOT` | `$HOME/.claude` | Installer, launcher settings, scripts, private overlay and service configuration |
| `AGENT_TICKETS_ROOT` | `$AGENT_CONFIG_ROOT/tickets` | Linear and Granola ticket lookup, audit inventory |
| `AGENT_STATE_ROOT` | `$AGENT_CONFIG_ROOT` | Handoffs, session counters, plans, logs, install backups and audits |

Unset or empty overrides select the defaults. Each explicit root must already exist and
be absolute. Export the same overrides before installation and when invoking the tools.
Shell and Python validate them before writing. `TICKETS_DIR` still names one project
directory under the ticket root for new pulls. A project may have spaces in its name.

A shell or a Codex session with the same environment can find a cached ticket without
network access, starting a lane, or reading credentials.

```bash
agent-paths config
agent-paths tickets
agent-paths state
agent-paths brief TEAM-123
```

For a fresh machine, set the project directory before pulling a ticket for the first time.

```bash
export TICKETS_DIR="$(agent-paths tickets)/my project"
mkdir -p "$TICKETS_DIR"
python3 "$(agent-paths config)/scripts/linear-brief.py" pull TEAM-123
```

## Runtime inventory and boundaries

- `bin/` wrappers source the adjacent resolver. Hooks and shell scripts use the same
  helper. The Bun audit reads its values once. Python clients use a native resolver
  so ordinary script calls need no extra process. The paths test checks both.
- The plan lint prompt reports resolved plan and verdict paths. Generated hook
  commands defer expansion until invocation and quote paths. Existing Claude Markdown
  examples use the default layout. For custom roots, use the commands above when
  adapting those examples. A client must inherit the overrides. These variables do
  not change where Claude or Codex itself discovers settings or Markdown imports.
- Git watch retains its existing state file unless a state root is supplied.
  An explicit `GIT_WATCH_STATE` still wins. Granola review likewise keeps its
  historical directory until a state override is set. Per-service file overrides
  and provider fallback order are unchanged.
- Repository-local `.claude` directories, wt-lanes and the transcript cleanup tool
  retain their existing targets. Scheduled maintenance uses default paths because
  launchd does not inherit the shell environment. Use the default installation for
  scheduled jobs. The custom installer refuses that combination before writing.
- To revert, unset the three variables and restore any previous `TICKETS_DIR`.
  If you changed the source checkout, rerun its original installer to restore links.
  No command here migrates existing data.
