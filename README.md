# Avid

A desktop e-reader for the ebooks you keep in folders and the OPDS catalogs you read from.
Avid indexes your folders without moving or changing a file, opens EPUB, KEPUB, MOBI,
AZW3, FB2 and CBZ, and keeps your highlights and notes in a sidebar that can sync to a
note server.

![The library in dark mode](docs/screenshots/library-dark.png)

![Reading with highlights and the notes sidebar](docs/screenshots/reader-notes.png)

## Features

- **Libraries are folders.** Add as many as you like (a local folder, a second disk, a
  NAS mount). Avid groups the formats of one book together, shows shelves from folders,
  series or genres, searches titles, series and authors, and can watch a folder for changes.
- **A reader that stays out of the way.** Single-page, two-page or continuous layouts;
  sixteen paper themes from sepia to OLED black; search in the book; reading fonts including Literata, EB Garamond, Atkinson
  Hyperlegible and OpenDyslexic; bookmarks and a table of contents. Your place survives
  renaming and moving files.
- **Highlights and notes.** Select text to highlight it in one of four colours, add a
  Markdown note, or write a note on any page. The notes sidebar (Ctrl+Shift+N) lists them
  by chapter and takes you back to each one, and exports them as Markdown or plain text.
  With text selected, H highlights it and N adds a note.
- **Note sync with Blinko.** Each book's highlights and notes become one readable Markdown
  note on your [Blinko](https://github.com/blinko-space/blinko) server; edits on either side
  merge. The sync layer is pluggable, so other note services can follow.
- **KOReader sync.** Share your reading position with KOReader through a KOReader sync
  server.
- **Highlights on your e-reader.** With a [BookOrbit](https://github.com/bookorbit/bookorbit)
  server, an EPUB's highlights and notes sync with your other devices, such as a Kobo.
- **OPDS catalogs.** Browse OPDS 1.2 and 2.0 catalogs, search them, and download books
  straight into a library.
- **Your look.** Light, dark and OLED modes, or follow the system, with a choice of
  accent colour.
- **Keyboard first.** Every control is reachable with Tab, with visible focus and screen
  reader names.

## Install

### Flatpak (recommended)

Download `Avid-<version>.flatpak` from the
[latest release](https://github.com/ninjakasav/Avid-Ebook-Reader/releases/latest), then:

```bash
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
```

```bash
flatpak install --user Avid-0.3.0.flatpak
```

```bash
flatpak run io.github.ninjakasav.Avid
```

The first install also fetches the KDE runtime and the PySide6 base from Flathub
(about 700 MB). Avid then appears in your applications menu.

### From source

Needs Python 3.13 and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/ninjakasav/Avid-Ebook-Reader.git
```

```bash
cd Avid-Ebook-Reader && ./build.sh setup && ./build.sh run
```

## Setting up sync

All of these are optional and live in **Settings** (Ctrl+, or the sliders button at the bottom
of the sidebar).

- **KOReader sync:** enter your sync server (the default is KOReader's public server), a
  user name and password, and choose **Sign in** or **Register**. Positions match between
  devices that have the same EPUB file.
- **Highlights through BookOrbit:** sign in to your BookOrbit server under KOReader sync and
  turn on **Sync highlights and notes**. **Sync now** in the notes sidebar does it at any
  time. Deleting a highlight in Avid also deletes it on your other devices. For Avid's
  highlights to reach a Kobo, turn on "Sync BookOrbit highlights to Kobo" in BookOrbit, and
  read the KEPUB that the Kobo got from there.
- **Notes sync (Blinko):** in Blinko, create an access token in its settings. In Avid,
  enter your Blinko server's address and the token and choose **Connect**. Each book's
  note is tagged `#avid/books` (you can change the tag). A book gets a note on the server
  once it has a highlight or note.

Passwords and tokens are stored in your desktop's keyring, never in Avid's database.

## Data and privacy

Avid keeps its database in `$XDG_DATA_HOME/avid` and covers in `$XDG_CACHE_HOME/avid`
(inside `~/.var/app/io.github.ninjakasav.Avid/` for the Flatpak). It talks to the network
only for the catalogs and sync servers you add. Books open in a sandboxed web view that
can't run their scripts or reach the network.

## Development

`build.sh` covers the everyday tasks; `./build.sh` alone lists them.

```bash
./build.sh setup      # .venv with Avid and the development tools (needs uv)
./build.sh run        # start Avid from the source tree (--gallery: component gallery)
./build.sh check      # ruff, pyright, qmllint and the tests
./build.sh flatpak    # build and install the Flatpak for this user
./build.sh bundle     # build/Avid-<version>.flatpak, one file to share
./build.sh appimage   # build/Avid-<version>-<arch>.AppImage
```

Set `AVID_DATA_DIR` and `AVID_CACHE_DIR` to run against other folders, and
`AVID_KEYRING=memory` to keep test runs out of your keyring.

- **Architecture and plans:** [PLAN.md](PLAN.md) describes the design, the data model and
  each milestone, with what was built.
- **Packaging:** `packaging/` holds the desktop entry, AppStream metadata, icon, the
  Flatpak manifest (KDE 6.11 runtime with the PySide6 BaseApp) and the AppImage script.
  Python dependencies for the Flatpak are pinned in `packaging/flatpak/python3-deps.json`;
  regenerate it with `.venv/bin/python tools/flatpak_deps.py` after changing them.
  `tools/flatpak_test.sh` runs the tests inside the installed Flatpak.
- **Design tokens:** `avid/qml/Avid/DesignTokens.qml` is generated from the design file
  with `tools/export_tokens.py`; don't edit it by hand.
- **Fonts:** `tools/make_font_instances.py` cuts the static Inter and Avid Serif weights
  from the variable fonts in `tools/fonts-src/`.
- **Screenshots:** `tools/screenshot.py --demo library -o shot.png` renders the app on a
  demo library.

Continuous integration runs the checks on every push and pull request; pushing a tag
`v<version>` builds the Flatpak bundle and publishes a GitHub release.

## License

Avid is free software: you can redistribute it and/or modify it under the terms of the
[GNU General Public License](LICENSE), version 3 or (at your option) any later version.

It builds on foliate-js (MIT), Qt and PySide6 (LGPLv3), and fonts under the SIL Open Font
License, among others; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Avid Serif is
a modified version of Merriweather and is not endorsed by its authors.

## Warranty

This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY;
without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
See sections 15 and 16 of the [GNU General Public License](LICENSE) for the full disclaimer
of warranty and limitation of liability.
