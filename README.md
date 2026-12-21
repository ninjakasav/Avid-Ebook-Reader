# Avid

A desktop e-reader for local ebook libraries and OPDS catalogs, built with Python, PySide6 and Qt Quick.

See [PLAN.md](PLAN.md) for the implementation plan.

## Build and run

`build.sh` covers the everyday tasks; `./build.sh` alone lists them.

```bash
./build.sh setup      # .venv with Avid and the development tools (needs uv)
./build.sh run        # start Avid from the source tree (--gallery: component gallery)
./build.sh check      # ruff, pyright, qmllint and the tests
./build.sh flatpak    # build and install the Flatpak for this user
./build.sh bundle     # build/Avid-<version>.flatpak, one file to share
./build.sh appimage   # build/Avid-<version>-<arch>.AppImage
```

The same by hand:

```bash
uv venv .venv
uv pip install -e ".[dev]"
.venv/bin/python -m avid            # the app
.venv/bin/python -m avid --gallery  # component gallery
```

Avid keeps its database in `$XDG_DATA_HOME/avid` and covers in `$XDG_CACHE_HOME/avid`.
Set `AVID_DATA_DIR` and `AVID_CACHE_DIR` to use other folders.

PySide6 comes from the PyPI wheels (about 700 MB), so every machine and the Flatpak build use the same Qt.

## Packages

The app id is `io.github.ninjakasav.Avid` (`packaging/`: desktop entry, AppStream metadata, icon).

- **Flatpak** (main target): `packaging/flatpak/io.github.ninjakasav.Avid.yml`, on the KDE 6.11
  runtime with the PySide6 BaseApp. Other Python packages are pinned wheels in
  `python3-deps.json`; regenerate it with `.venv/bin/python tools/flatpak_deps.py` after
  changing dependencies.

  ```bash
  flatpak-builder --user --install --force-clean build/flatpak packaging/flatpak/io.github.ninjakasav.Avid.yml
  flatpak run io.github.ninjakasav.Avid
  ```

  `tools/flatpak_test.sh` runs the test suite inside the installed Flatpak.

- **AppImage** (fallback): `packaging/appimage/build.sh` bundles a standalone CPython and
  the PyPI wheels into `build/Avid-<version>-<arch>.AppImage`.

## Checks

```bash
.venv/bin/pytest
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/pyright
tools/qmllint.sh
```

## Screenshots and benchmarks

```bash
# Render a state from a demo data set (built under build/demo) to compare with the design
.venv/bin/python tools/screenshot.py --demo library -o screenshots/library.png
.venv/bin/python tools/screenshot.py --demo offline -o screenshots/offline.png
.venv/bin/python tools/screenshot.py --add-dialog -o screenshots/add.png

# Scan a generated 5,000-book library (budget: 60 s cold, 5 s warm)
.venv/bin/python tools/bench_scan.py
```

## Design tokens

`avid/qml/Avid/DesignTokens.qml` is generated from the design file (`Theme.qml` derives
from it and applies the appearance mode and accent). Do not edit it by hand:

```bash
.venv/bin/python tools/export_tokens.py ../Designs/Avid.figcraft
```

## Fonts

Inter and Merriweather are bundled under the SIL Open Font License; see `avid/assets/fonts/`.
