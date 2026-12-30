#!/usr/bin/env python3
"""Read selected scalar settings without evaluating or exporting a whole file."""
import os
import sys
from pathlib import Path

from agent_paths import CONFIG

ENV = CONFIG / ".env"
LOCAL = CONFIG / ".env.local"
SHARED = (ENV, Path.home() / ".pi/.env")


def file_value(name, files, *, last=False):
    """Stop at the first file declaring the key, including an empty assignment."""
    for path in files:
        value = None
        try:
            with path.open(encoding="utf-8") as stream:
                for line in stream:
                    key, sep, raw = line.partition("=")
                    if not sep or key.strip().removeprefix("export ").strip() != name:
                        continue
                    value = raw.strip()
                    if "\0" in value:
                        raise SystemExit(f"Invalid setting for {name}")
                    if value.startswith(("'", '"')):
                        end = value.find(value[0], 1)
                        suffix = value[end + 1:].strip()
                        if end < 0 or (suffix and not suffix.startswith("#")):
                            raise SystemExit(f"Invalid quoted setting for {name}")
                        value = value[1:end]
                    else:
                        value = value.partition(" #")[0].rstrip()
                    if not last:
                        break
        except FileNotFoundError:
            continue
        except (OSError, UnicodeError):
            raise SystemExit(f"Cannot read settings for {name}") from None
        if value is not None:
            return value
    return None


def setting(name, files=SHARED, *, last=False):
    return os.environ.get(name) or file_value(name, files, last=last)


def file_or_environment(name, path):
    value = file_value(name, (path,), last=True)
    return os.environ.get(name) if value is None else value


# File, required names, optional names. Keep the parent shell unchanged.
SERVICES = {
    "backblaze": (LOCAL, "B2_KEY_ID B2_APPLICATION_KEY", "B2_REGION"),
    "cohere": (ENV, "COHERE_API_KEY", ""),
    "fireworks": (ENV, "FIREWORKS_API_KEY", ""),
    "linear": (ENV, "LINEAR_API_KEY", "LINEAR_TEAM_KEY"),
    "namecom": (ENV, "NAMECOM_USERNAME NAMECOM_API_TOKEN", ""),
    "pinecone": (ENV, "PINECONE_API_KEY", "PINECONE_INDEX"),
    "railway": (LOCAL, "RAILWAY_API_TOKEN", ""),
    "wise": (ENV, "WISE_API_TOKEN", "WISE_PROFILE_ID WISE_PERSONAL_PROFILE_ID"),
}


def service_settings(service):
    path, required, optional = SERVICES[service]
    result = {}
    for name in required.split() + optional.split():
        # These skills formerly sourced the file over the process environment.
        value = file_or_environment(name, path)
        if value:
            result[name] = value
        elif name in required.split():
            raise SystemExit(f"Missing {name} for {service}")
    return result


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in SERVICES:
        raise SystemExit("usage: agent-with-settings SERVICE COMMAND [ARG ...]")
    service, command = sys.argv[1], sys.argv[2:]
    settings = service_settings(service)
    env = os.environ.copy()
    for names in SERVICES[service][1:]:
        for name in names.split():
            env.pop(name, None)
    env.update(settings)
    os.execvpe(command[0], command, env)
