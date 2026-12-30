#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
env -i PATH="$PATH" HOME="$tmp" PYTHONDONTWRITEBYTECODE=1 python3 tests/private_settings_test.py
