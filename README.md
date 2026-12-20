# Avid

A desktop e-reader for local ebook libraries and OPDS catalogs, built with Python, PySide6 and Qt Quick.

See [PLAN.md](PLAN.md) for the implementation plan.

## Run

```bash
uv venv .venv
uv pip install -e ".[dev]"
.venv/bin/python -m avid            # the app
.venv/bin/python -m avid --gallery  # component gallery
```

Avid keeps its database in `$XDG_DATA_HOME/avid` and covers in `$XDG_CACHE_HOME/avid`.
Set `AVID_DATA_DIR` and `AVID_CACHE_DIR` to use other folders.

PySide6 comes from the PyPI wheels (about 700 MB), so every machine and the Flatpak build use the same Qt.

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

`avid/qml/Avid/Theme.qml` is generated from the design file. Do not edit it by hand:

```bash
.venv/bin/python tools/export_tokens.py ../Designs/Avid.figcraft
```

## Fonts

Inter and Merriweather are bundled under the SIL Open Font License; see `avid/assets/fonts/`.
