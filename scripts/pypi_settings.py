#!/usr/bin/env python3
"""Select a token by name. Only the upload process receives the file value."""
import os
import re
import sys
from pathlib import Path

from private_settings import ENV, file_or_environment


def main(scoped, account, *artifacts):
    if account not in ("PYPI_TOKEN", "TESTPYPI_TOKEN") or not re.fullmatch(account + "_[A-Z0-9_]+", scoped):
        raise SystemExit("Invalid PyPI setting name")
    path = Path(os.environ.get("CLAUDE_ENV_FILE") or ENV)
    for name in (scoped, account):
        value = file_or_environment(name, path)
        if value:
            break
    else:
        raise SystemExit(f"pypi-publish: missing {scoped} or {account} in environment or configured file")
    if not artifacts:
        print(name)
        return
    args = ["pipx", "run", "twine", "upload"]
    if account == "TESTPYPI_TOKEN":
        args.extend(["--repository", "testpypi"])
    os.environ.update(TWINE_USERNAME="__token__", TWINE_PASSWORD=value, TWINE_NON_INTERACTIVE="1")
    os.execvp("pipx", args + list(artifacts))


if __name__ == "__main__":
    main(*sys.argv[1:])
