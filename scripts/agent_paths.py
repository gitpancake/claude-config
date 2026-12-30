"""Native Python counterpart of agent-paths.sh. Keep in sync via paths.test.sh."""
import os
from pathlib import Path


def root(name, default):
    value = os.environ.get(name)
    if not value:
        return default
    path = Path(value)
    if not path.is_absolute() or not path.is_dir():
        raise SystemExit(f"{name} must name an existing absolute directory: {value}")
    return path


CONFIG = root("AGENT_CONFIG_ROOT", Path.home() / ".claude")
TICKETS = root("AGENT_TICKETS_ROOT", CONFIG / "tickets")
STATE = root("AGENT_STATE_ROOT", CONFIG)
