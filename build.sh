#!/usr/bin/env bash
# Avid's everyday tasks in one place. Run ./build.sh with no arguments for the list.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

APP_ID=io.github.ninjakasav.Avid
MANIFEST=packaging/flatpak/$APP_ID.yml
VENV=.venv
PY=$VENV/bin/python
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' avid/__init__.py)"

say() { printf '\033[1m==> %s\033[0m\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || die "$1 is not installed. $2"; }
need_venv() { [ -x "$PY" ] || die "no $VENV yet: run ./build.sh setup first."; }

builder() {
    if command -v flatpak-builder >/dev/null 2>&1; then
        flatpak-builder "$@"
    elif flatpak info --user org.flatpak.Builder >/dev/null 2>&1 \
        || flatpak info org.flatpak.Builder >/dev/null 2>&1; then
        flatpak run org.flatpak.Builder "$@"
    else
        die "flatpak-builder is missing: flatpak install flathub org.flatpak.Builder"
    fi
}

cmd_setup() {
    need uv "See https://docs.astral.sh/uv/."
    say "Creating $VENV with Avid and its development tools"
    [ -d "$VENV" ] || uv venv "$VENV"
    uv pip install --python "$PY" -e ".[dev]"
}

cmd_run() {
    need_venv
    exec "$PY" -X faulthandler -m avid "$@"
}

cmd_check() {
    need_venv
    say "ruff format";  "$VENV/bin/ruff" format --check .
    say "ruff check";   "$VENV/bin/ruff" check .
    say "pyright";      "$VENV/bin/pyright"
    say "qmllint";      tools/qmllint.sh
    say "pytest";       "$VENV/bin/pytest" -q "$@"
}

cmd_test() {
    need_venv
    exec "$VENV/bin/pytest" -q "$@"
}

cmd_format() {
    need_venv
    "$VENV/bin/ruff" format .
    "$VENV/bin/ruff" check --fix .
}

cmd_flatpak() {
    need flatpak "Install Flatpak from your distribution."
    say "Building and installing the $APP_ID Flatpak (first run downloads the KDE SDK)"
    builder --user --install --install-deps-from=flathub --force-clean \
        --state-dir=build/flatpak-state build/flatpak "$MANIFEST"
    say "Installed. Run it with: flatpak run $APP_ID"
}

cmd_bundle() {
    need flatpak "Install Flatpak from your distribution."
    say "Building the Flatpak into a local repository"
    builder --user --install-deps-from=flathub --force-clean --repo=build/flatpak-repo \
        --state-dir=build/flatpak-state build/flatpak "$MANIFEST"
    local out="build/Avid-$VERSION.flatpak"
    flatpak build-bundle --runtime-repo=https://dl.flathub.org/repo/flathub.flatpakrepo \
        build/flatpak-repo "$out" "$APP_ID"
    say "Wrote $out (install with: flatpak install --user $out)"
}

cmd_flatpak_test() {
    exec tools/flatpak_test.sh "$@"
}

cmd_appimage() {
    need uv "See https://docs.astral.sh/uv/."
    exec packaging/appimage/build.sh
}

cmd_deps() {
    need_venv
    say "Re-pinning the Flatpak's Python wheels from $VENV"
    "$PY" tools/flatpak_deps.py
}

cmd_clean() {
    say "Removing build output"
    rm -rf build/flatpak build/flatpak-repo build/appimage build/*.AppImage build/*.flatpak
    find avid tests tools -name __pycache__ -prune -exec rm -rf {} +
}

usage() {
    cat <<EOF
Avid $VERSION build script

Usage: ./build.sh <command> [args]

  setup          create .venv with Avid and the development tools (uv)
  run [args]     start Avid from the source tree
  check          ruff, pyright, qmllint and the test suite
  test [args]    just the tests (arguments go to pytest)
  format         format the code and apply ruff's safe fixes

  flatpak        build and install the Flatpak for this user
  bundle         build a single-file build/Avid-$VERSION.flatpak to share
  flatpak-test   run the test suite inside the installed Flatpak
  appimage       build build/Avid-$VERSION-<arch>.AppImage
  deps           re-pin the Flatpak's Python wheels after changing dependencies

  clean          remove build output (keeps downloads and caches)
EOF
}

case "${1:-}" in
    setup)        shift; cmd_setup "$@" ;;
    run)          shift; cmd_run "$@" ;;
    check)        shift; cmd_check "$@" ;;
    test)         shift; cmd_test "$@" ;;
    format)       shift; cmd_format "$@" ;;
    flatpak)      shift; cmd_flatpak "$@" ;;
    bundle)       shift; cmd_bundle "$@" ;;
    flatpak-test) shift; cmd_flatpak_test "$@" ;;
    appimage)     shift; cmd_appimage "$@" ;;
    deps)         shift; cmd_deps "$@" ;;
    clean)        shift; cmd_clean "$@" ;;
    ""|-h|--help|help) usage ;;
    *) usage >&2; exit 2 ;;
esac
