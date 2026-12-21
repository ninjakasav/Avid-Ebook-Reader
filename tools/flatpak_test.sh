#!/usr/bin/env bash
# Run the test suite inside the installed Flatpak (its PySide6 and Qt WebEngine), from
# this checkout. pytest and friends go to build/flatpak-test, outside the Flatpak.
#
#   tools/flatpak_test.sh [pytest args]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$ROOT/build/flatpak-test"
mkdir -p "$WORK/tmp"
[ -d "$WORK/pylib/pytest" ] || uv pip install -q --target "$WORK/pylib" --python-version 3.13 \
    pytest pytest-qt respx
cd "$ROOT"
exec flatpak run --command=python3 \
    --env=PYTHONPATH="$WORK/pylib:$ROOT" \
    --env=QT_QPA_PLATFORM=offscreen \
    --env=AVID_KEYRING=memory \
    --env=TMPDIR="$WORK/tmp" \
    --env=PYTHONDONTWRITEBYTECODE=1 \
    io.github.ninjakasav.Avid -m pytest -q -p no:cacheprovider "${@:-tests}"
