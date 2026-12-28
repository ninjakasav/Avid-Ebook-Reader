#!/usr/bin/env bash
# AppImage of Avid (PLAN M5's fallback to the Flatpak): a standalone CPython from uv
# with Avid and its PyPI wheels (PySide6 bundles its own Qt and Qt WebEngine), packed
# by appimagetool. Downloads CPython, the wheels and appimagetool when it runs.
#
#   packaging/appimage/build.sh            → build/Avid-<version>-x86_64.AppImage
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
BUILD="$ROOT/build/appimage"
APPDIR="$BUILD/Avid.AppDir"
ARCH="$(uname -m)"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/avid/__init__.py")"
PYTHON_VERSION=3.13
APPIMAGETOOL_URL="https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-$ARCH.AppImage"

rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr" "$BUILD/tools"

# 1. A relocatable CPython (python-build-standalone) in the AppDir.
uv python install "$PYTHON_VERSION"
PY_HOME="$(dirname "$(dirname "$(uv python find "$PYTHON_VERSION")")")"
cp -a "$PY_HOME" "$APPDIR/usr/python"
PY="$APPDIR/usr/python/bin/python3"

# 2. Avid and its dependencies, as pyproject.toml pins them.
"$PY" -m pip install --no-cache-dir --no-warn-script-location "$ROOT"
find "$APPDIR" -name __pycache__ -prune -exec rm -rf {} +

# 3. Desktop integration and the entry point.
install -Dm644 "$ROOT/packaging/io.github.ninjakasav.Avid.desktop" "$APPDIR/io.github.ninjakasav.Avid.desktop"
install -Dm644 "$ROOT/packaging/io.github.ninjakasav.Avid.svg" "$APPDIR/io.github.ninjakasav.Avid.svg"
install -Dm644 "$ROOT/packaging/io.github.ninjakasav.Avid.metainfo.xml" \
    "$APPDIR/usr/share/metainfo/io.github.ninjakasav.Avid.appdata.xml"
install -Dm644 -t "$APPDIR/usr/share/licenses/io.github.ninjakasav.Avid" \
    "$ROOT/LICENSE" "$ROOT/THIRD_PARTY_NOTICES.md"
cat > "$APPDIR/AppRun" <<'RUN'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/python/bin/python3" -P -m avid "$@"
RUN
chmod +x "$APPDIR/AppRun"

# 4. Pack it.
TOOL="$BUILD/tools/appimagetool-$ARCH.AppImage"
[ -x "$TOOL" ] || { curl -fL -o "$TOOL" "$APPIMAGETOOL_URL"; chmod +x "$TOOL"; }
ARCH="$ARCH" "$TOOL" --no-appstream "$APPDIR" "$ROOT/build/Avid-$VERSION-$ARCH.AppImage"
echo "built build/Avid-$VERSION-$ARCH.AppImage"
