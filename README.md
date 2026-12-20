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

PySide6 comes from the PyPI wheels (about 700 MB), so every machine and the Flatpak build use the same Qt.

## Checks

```bash
.venv/bin/pytest
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/pyright
tools/qmllint.sh
```

## Design tokens

`avid/qml/Avid/Theme.qml` is generated from the design file. Do not edit it by hand:

```bash
.venv/bin/python tools/export_tokens.py ../Designs/Avid.figcraft
```

## Fonts

Inter and Merriweather are bundled under the SIL Open Font License; see `avid/assets/fonts/`.
