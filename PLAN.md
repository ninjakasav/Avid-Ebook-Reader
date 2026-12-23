# Avid: implementation plan (Python + Qt Quick)

Avid is a desktop e-reader. The design is in `Avid.figcraft`, kept next to the repository in `../Designs/`. This plan covers how to build it with PySide6, QML, and Qt WebEngine for the reading view.

Scope, from the design and the requirements:

- **Libraries.** Several local libraries. Each library is one folder, and its subfolders become shelves.
- **OPDS catalogs.** Browse OPDS 1.2 and 2.0 catalogs, then download books into a chosen library.
- **Reader.** Three reading modes (two-page, single page, continuous), with progress, bookmarks and "Continue reading".

Out of scope for v1: DRM-protected books, sync between devices, editing metadata, annotations beyond bookmarks.

---

## 1. Stack

| Concern | Choice | Why |
|---|---|---|
| Language | Python 3.13+ (3.14 is installed) | Decided |
| UI | PySide6 ~= 6.12, Qt Quick / QML, Qt Quick Controls (Basic style, fully restyled) | Decided. Basic is the only style that is fully customisable. |
| Reading view (EPUB, MOBI, AZW3, FB2, CBZ) | Qt WebEngine `WebEngineView` + **foliate-js** (MIT), vendored at a pinned commit | Real HTML/CSS layout, pagination, CFI positions |
| Database | SQLite through `sqlite3` (stdlib), WAL mode, hand-written migrations | Small schema. No ORM needed. |
| Parsing XML from books and feeds | `defusedxml` | Books and feeds are untrusted (XXE, entity bombs) |
| HTTP | `httpx` (sync, run on worker threads) | Streaming downloads, timeouts, Basic auth, easy to test with `respx` |
| Passwords | `keyring` (Secret Service / KWallet on Linux) | Passwords never stored in the database |
| Watching folders | `watchdog` | Recursive watching. `QFileSystemWatcher` is not recursive. |
| Tests | `pytest`, `pytest-qt`, `respx` | |
| Code quality | `ruff`, `pyright`, `qmllint` | |

Fonts bundled with the app (all SIL OFL): **Inter** for the UI and **Merriweather** for reading and cover titles. Literata can be added later as a reading-font choice.

---

## 2. Architecture

```
┌──────────────────────────── QML (avid/qml) ─────────────────────────────┐
│  Main.qml · TitleBar · Sidebar · LibraryView · CatalogView · ReaderView │
│  Dialogs · DownloadsPopover · components/* · Theme (singleton)          │
└───────────────▲─────────────────────────────────────────▲───────────────┘
                │ properties / signals / models           │ QWebChannel
┌───────────────┴──────── Qt bridge (avid/ui) ────────────┴───────────────┐
│  AppController · LibraryModel · ShelfTreeModel · BookModel              │
│  CatalogModel · FeedModel · DownloadModel · ReaderController            │
│  CoverImageProvider (image://covers) · AvidSchemeHandler (avid://)      │
└───────────────▲─────────────────────────────────────────────────────────┘
                │ plain Python calls; results back as Qt signals
┌───────────────┴──────── core (avid/core) · no Qt imports ───────────────┐
│  db · libraries · scanner · metadata/{epub,fb2,cbz,mobi} · covers   │
│  opds/{client,parse_atom,parse_json,auth} · downloads · paths           │
└─────────────────────────────────────────────────────────────────────────┘
```

Rules:

- **The core never imports Qt.** It is unit-tested with plain pytest, and it is where the file-system and network logic lives.
- **Work runs off the GUI thread.** Scanning, metadata extraction, cover rendering, OPDS requests and downloads run on a `ThreadPoolExecutor`. The bridge wraps each job in a small `Job` QObject. Its signals (`progress`, `finished`, `failed`) are delivered to the GUI thread through queued connections. QML never blocks.
- **There is one database writer.** All writes go through a single writer thread with its own connection. Readers open their own connections, and WAL mode lets them read while it writes.
- **Models are `QAbstractListModel` subclasses with role names.** QML binds to roles, not to Python objects. Large lists, like the book grid, are filled in batches with `beginInsertRows`.

### Project layout

```
Avid/
  pyproject.toml
  avid/
    __main__.py            # python -m avid
    app.py                 # QGuiApplication, QtWebEngineQuick.initialize(), engine, singletons
    core/
      db.py  migrations/0001_init.sql
      libraries.py  scanner.py  watcher.py  paths.py
      metadata/ epub.py fb2.py cbz.py mobi.py  __init__.py (dispatch by format)
      covers.py            # extract, resize, cache thumbnails
      opds/ client.py atom.py json.py model.py opensearch.py
      downloads.py
    ui/
      controller.py  models/*.py  jobs.py  covers_provider.py  scheme.py  reader_bridge.py
    qml/Avid/              # one QML module "Avid", flat: qmldir, DesignTokens.qml (generated), Theme.qml,
                           # Main, Gallery, and one file per design component
      icons/*.svg          # exported from the design file, recoloured by image://icon
    assets/fonts/          # static Inter and Merriweather weights (OFL), cut from tools/fonts-src
    web/
      reader.html reader.js reader.css   # thin host page around foliate-js
      foliate/                           # vendored, pinned commit, LICENSE kept
  tools/
    export_tokens.py       # .figcraft → avid/qml/Avid/Theme.qml
    make_font_instances.py # variable fonts → static weights (Qt lists only a variable font's default)
    screenshot.py          # render a page offscreen to PNG, to compare with the design
    qmllint.sh
  tests/
    core/ ui/ fixtures/{books,feeds}/
```

Each QML component maps 1:1 to a component in the design file. Its variant properties become QML properties: Button `kind`/`size`, Library row `selected`/`status`, Catalog book `action`. That way the design file and the code use the same names.

---

## 3. Design tokens

`tools/export_tokens.py` reads `document.json` inside the `.figcraft` zip and writes `avid/qml/Avid/Theme.qml`, a `pragma Singleton` holding colours, text styles, spacing (4 px grid) and radii (4/8). Regenerate it whenever the design changes, and never edit `Theme.qml` by hand.

Current values (from the file):

| Token | Value | Token | Value |
|---|---|---|---|
| `bg/window` | `#1B1B1B` | `text/primary` | `#DEDEDE` |
| `bg/surface` | `#212121` | `text/secondary` | `#A8A8A8` |
| `bg/surface-hover` | `#262626` | `text/label` | `#9A9A9A` |
| `bg/track` | `#242424` | `text/muted` | `#8C8C8C` |
| `border/default` | `#2E2E2E` | `accent` | `#D9A03C` |
| `border/strong` | `#333333` | `status/error` | `#D9654C` |
| `border/subtle` | `#3A3A3A` | `status/success` | `#8FB573` |
| `border/marker` | `#4A4A4A` | `scrim` | `#0000008C` |
| `paper/page` | `#E9E3D6` | `ink/primary` | `#2B2723` |
| `paper/rule` | `#D5CDBE` | `ink/muted` | `#5C5547` |
| `cover/title` | `#EFEADF` | `cover/author` | `#CFC8B8` |

Text styles: UI/Display Inter SemiBold 20 · UI/Heading SemiBold 15 · UI/Body strong SemiBold 13 · UI/Body 13 · UI/Small 12 · UI/Caption 11 · UI/Note 11/150% · UI/Overline SemiBold 11 +1.2px · Reading/Body Merriweather 16.5/162% · Reading/Chapter heading Merriweather 22 · Cover/Title Merriweather 15/130%.

Paper and ink colours go to the reader as CSS variables (section 6), not only into QML.

The covers in the design are typographic: a colour block, a rule, the title and the author. `BookCard` draws that cover whenever a book has no cover image. It picks one of the 14 cover colour pairs from the design by hashing the title. A setting chooses between "Cover images" (default) and "Typographic covers".

---

## 4. Data model (SQLite)

```sql
libraries(id PK, name, root_path UNIQUE, use_shelves BOOL, watch BOOL,
          status TEXT CHECK(status IN ('ready','scanning','offline')),
          last_scan_at, created_at)

books(id PK, library_id FK, rel_path, format, size, mtime, fingerprint,
      title, sort_title, authors, series, series_index, language, identifier,
      publisher, description, cover_key, shelf_path, added_at,
      missing BOOL DEFAULT 0,
      UNIQUE(library_id, rel_path))
  -- index (library_id, shelf_path), (library_id, sort_title), (identifier)

reading_state(book_id PK FK, position TEXT,   -- EPUB CFI
              fraction REAL, last_opened_at, finished BOOL)
bookmarks(id PK, book_id FK, position, label, created_at)

annotations(id PK, book_id FK, uid TEXT UNIQUE,  -- uid: stable id shared with the note server
            kind TEXT CHECK(kind IN ('highlight','note')),
            cfi TEXT,            -- range CFI (highlight) or point CFI (note); NULL = not placed
            xpointer TEXT,       -- the same place for KOReader, EPUB/KEPUB only
            quote TEXT,          -- the highlighted passage
            body TEXT,           -- the note, Markdown
            color TEXT,          -- yellow | green | blue | pink
            chapter TEXT, page INT, fraction REAL,
            created_at, updated_at, deleted_at)   -- deleted_at: tombstone until synced

note_links(book_id PK FK, service TEXT, remote_id TEXT,
           remote_updated_at TEXT, base TEXT)     -- base: the last synced document, for merging

catalogs(id PK, name, url, version TEXT,      -- 'opds1' | 'opds2', detected
         auth TEXT,                           -- 'none' | 'basic'
         username, status, last_ok_at, sort_order)
         -- password: keyring service "avid", key "catalog:<id>"

downloads(id PK, catalog_id FK, entry_id, title, url, mime,
          library_id FK, dest_rel_path, state, bytes_done, bytes_total,
          error, created_at, updated_at)
          -- state: queued | active | failed | done | cancelled

scan_errors(library_id FK, rel_path, error, size, mtime)
          -- files the last scan couldn't read; retried only when size or mtime change

settings(key PK, value)
```

- **Shelves** are not stored as rows. `shelf_path` is the folder path relative to the library root (`Fiction/Science Fiction`). The shelf tree and its counts come from a `GROUP BY shelf_path` that is rolled up in Python. If `use_shelves` is off, the tree is hidden.
- **Identity across moves.** `fingerprint` = size + sha1 of the first and last 64 KiB. If a scan finds a new path whose fingerprint matches a book now marked `missing`, it updates that row's `rel_path` instead of inserting a new one. Reading progress and bookmarks survive renames and moves inside a library.
- **Offline libraries.** If the root path is unreachable, the library's `status` becomes `offline` and nothing is deleted (frame 09). Books in it are greyed out and can't be opened.
- **"In library" status in catalogs.** A catalog entry counts as in the library when its `dc:identifier` (urn:uuid or ISBN) matches `books.identifier`, or when a finished `downloads` row has the same `entry_id`. Otherwise it falls back to matching the normalised title and first author.

---

## 5. Libraries and scanning

**Adding a library** (frame 07):

1. The folder picker uses `FolderDialog` from `QtQuick.Dialogs`. The name defaults to the folder's name.
2. Once a folder is picked, a dry-run scan fills in the line "Found 86 books in 14 folders · CBZ, EPUB, FB2". It counts only and does not parse files.
3. Validation: reject a folder that is already a library, or that is inside or contains another library. Overlapping libraries would index the same books twice.

**Scanner** (`core/scanner.py`):

- Walks the tree with `os.scandir` and skips hidden folders and `.part` files.
- Supported extensions: `.epub .kepub .mobi .azw .azw3 .fb2 .fb2.zip .cbz`. PDF is not supported (dropped 2026-12-20).
- Each pass diffs disk against the database: new files are added; files with a changed size or mtime are re-extracted; files that are gone are marked `missing`, and are deleted only after a scan that has the library root reachable. Then the move detection from section 4 runs.
- Progress is reported as files done / total. It drives the scanning bar on the library row ("Scanning…", frame 13).
- Files that fail to parse are recorded, not dropped. They raise the "3 files couldn't be read" banner, and Show files lists them.

**Metadata** (`core/metadata/`), one module per format, each returning the same `BookMeta`:

| Format | Title, authors, identifier | Cover |
|---|---|---|
| EPUB | `META-INF/container.xml` → OPF (`dc:*`, `calibre:series`) | manifest `cover-image` property, EPUB2 `<meta name="cover">`, first image as last resort |
| FB2 / FB2.zip | `<title-info>` | `<coverpage>` binary |
| CBZ | `ComicInfo.xml` if present, else the file name | first image in natural sort order |
| MOBI / AZW3 | PalmDB + MOBI header + EXTH records 100/503/104 | EXTH 201 cover offset |

Covers are resized to 2× the card size (336×504), saved as WebP in `QStandardPaths.CacheLocation/covers/<fingerprint>.webp`, and served to QML through a `QQuickImageProvider` at `image://covers/<cover_key>`.

**Watching** (the "Watch the folder for changes" switch): a `watchdog` observer per library. Events are debounced (2 s) into a partial rescan of the affected folders. When the switch is off, Avid rescans on launch and when you press Refresh.

**Zip safety.** EPUB, CBZ and FB2.zip are untrusted zips. Read member by member, check the size of each before reading it, cap the total uncompressed size, and never extract to disk.

---

## 6. Reader

### EPUB, MOBI, AZW3, FB2, CBZ: `ReaderView.qml` (WebEngineView + foliate-js)

- **Scheme handler.** `app.py` registers an `avid://` URL scheme before the app object is created (`QWebEngineUrlScheme`), and calls `QtWebEngineQuick.initialize()` before `QGuiApplication`. `AvidSchemeHandler` serves two things:
  - `avid://app/…` serves `avid/web/*`: the host page, foliate-js and the fonts.
  - `avid://book/<id>` streams the book file from its library.

  The page never sees a `file://` path.
- **Locking the view down.** Only `avid://` loads. A `QWebEngineUrlRequestInterceptor` blocks `http(s)` and `file` requests from book content. `LocalContentCanAccessRemoteUrls` is false, JavaScript is allowed only for the host page, and foliate-js renders each section in a sandboxed iframe without `allow-scripts`.
- **Python–JavaScript bridge.** A `QWebChannel` connects `ReaderController` (Python) and `reader.js`.
  - Python to JS: `open(bookUrl, position)`, `goTo(target)`, `next()`, `prev()`, `setLayout(mode)`, `setTheme(vars)`, `setFont(family, size, lineHeight)`.
  - JS to Python: `relocated(cfi, fraction, chapterTitle, pageInChapter, pagesInChapter)`, `tocReady(json)`, `sectionFractions(json)` (chapter markers on the bottom bar), `error(msg)`.
- **Layout modes:**

  | Design frame | Mode | foliate-js settings |
  |---|---|---|
  | 04 | Two-page | `flow=paginated`, `max-column-count=2` |
  | 06 | Single page | `flow=paginated`, `max-column-count=1` |
  | 05 | Continuous | `flow=scrolled` |

  The page-turn peel in the design is drawn in QML over the WebEngineView, as decoration only.
- **Typography.** `reader.css` sets the paper and ink colours from `Theme` as CSS variables, and Merriweather 16.5/162% as the default font. The Fonts menu in the toolbar changes the family, size and line height. Publisher CSS is overridden for colours, and for fonts only when the user turns on "Override book fonts".
- **Progress.** On `relocated`, Avid writes `reading_state` on a short debounce (1 s) and again on close. "Continue reading" in the sidebar lists the 2 most recently opened books that are not finished.
- **Toolbar** (frame 04): page field, bookmarks, theme, zoom, fonts. **Bottom bar:** position text, progress track with chapter markers, current chapter.
- **Keyboard:** ←/→ and PgUp/PgDn turn pages, Home/End, `Ctrl+B` adds a bookmark, `Ctrl+=`/`Ctrl+-` change the font size, `F11` goes full screen, `Esc` returns to the library.

---

## 7. OPDS catalogs

**Adding a catalog** (frame 10). Fields: URL, name, "Requires sign-in", username, password.

- **Test connection** fetches the URL and detects the format: Atom with the OPDS namespace means OPDS 1.x, JSON with `metadata` and `navigation`/`publications` means OPDS 2.0.
- On success it shows "Connected · OPDS 1.2 · 1,204 books". The book count comes from `opensearch:totalResults` or `numberOfItems` when the feed gives one.
- A 401 response switches on "Requires sign-in" and focuses the username field.
- Sign-in sends the username and password over **HTTP Basic auth** only. The dialog warns when credentials would go over plain `http://` to a host outside the local network (`*.home.arpa`, `*.local`, RFC 1918 addresses).

**Client** (`core/opds/client.py`): `httpx.Client` per catalog with:

- timeouts of 10 s connect and 30 s read;
- `follow_redirects=True`, keeping auth only on the same origin;
- a `User-Agent` of `Avid/<version>`;
- an in-memory cache of feed pages with a 5-minute lifetime;
- conditional requests (ETag / Last-Modified).

**Parsers** turn both formats into one model:

```
Feed(title, kind: navigation|acquisition, entries, next_url, prev_url, search_template, facets)
NavEntry(title, summary, href, count)
Publication(id, title, authors, summary, cover_url, thumb_url, language, identifier,
            acquisitions: [Acquisition(href, rel, mime, size)])
```

- **Navigation feeds** become `NavRow` lists (frame 11). A feed may mix navigation and publications: the design shows a nav list followed by a "NEWEST" shelf. To build that shelf, CatalogView takes the first navigation link with `rel=…/sort/new` (or titled "Newest"/"Recent") and shows its first page as the shelf.
- **Acquisition feeds** become a grid of `CatalogBook`s (frame 12), with infinite scroll that follows `rel="next"`. Facets (sort and groups) feed the Sort menu, and the breadcrumb is built from the navigation path.
- **Search** reads the OpenSearch description (`rel="search"`, `application/opensearchdescription+xml`) or the OPDS 2 templated `search` link.

**Acquisition rules** decide which action a `CatalogBook` shows:

| Link | Action shown |
|---|---|
| `…/acquisition/open-access` or plain `…/acquisition` with a supported format | **Download** |
| Only `buy`, `borrow`, `subscribe`, or a `…/indirectAcquisition` to `application/vnd.adobe.adept+xml` (DRM) | **Purchase only** (Unavailable variant); opens the link in the browser |
| Several formats | EPUB > KEPUB > AZW3 > MOBI > FB2 > CBZ |

**Covers** in catalog views go through the same image provider with a separate HTTP cache (`image://opds/<catalog>/<hash>`). They are fetched with the catalog's auth.

---

## 8. Downloads

`core/downloads.py` is a persistent queue in the `downloads` table, with up to 2 downloads running at once.

1. **Queue.** The Download button resolves the library from the "Save to" menu (default: the library last used). Its destination is `<library>/OPDS/<catalog name>/<Author> - <Title>.<ext>`, so it shows up as an "OPDS › Standard Ebooks" shelf, as in the Done row of frame 12.
2. **Filename safety.** The name is built only from metadata, never from `Content-Disposition`. It is sanitised: no separators, no `..`, no control characters, length capped. A suffix ` (2)` is added on collision. The final path is checked to sit inside the library root.
3. **Stream.** The response streams into `<dest>.part`, with progress signals throttled to 10 Hz (`4.2 of 6.8 MB`). A failure leaves a failed row with the HTTP status or exception text ("Failed · server returned 404"). Retry resumes with `Range` when the server allows it.
4. **Verify, then index.** Check the content type and magic bytes (a zip for EPUB/CBZ, the BOOKMOBI header). Rename `.part` to the final name, then index that single file at once, so it appears in the library without a full rescan. The catalog card changes to "In library".
5. **On restart,** `active` rows go back to `queued`. Cancel deletes the `.part` file.

The **downloads popover** (frame 12) binds to `DownloadModel`. The footer button shows a dot while anything is queued, active or failed. "Clear finished" removes rows that are done or cancelled.

---

## 9. Window shell

- **Custom title bar.** The window is frameless (`Qt.FramelessWindowHint`) and draws the title bar from the design (frames 01–06), with its window controls.
  - Dragging calls `startSystemMove()`, and 6 px edge handles call `startSystemResize(edges)`. Both work on Wayland and X11.
  - Double-clicking the title bar toggles maximise.
- **Native decorations setting.** Some tiling and GNOME setups behave better with native decorations. Settings → "Use system title bar" switches to them and hides the custom bar.
- **Sidebar.** The sidebar is 280 px. Collapsing it to the rail (frame 02) is animated (`NumberAnimation` on width, 160 ms), and the state is saved in `settings`.
- **Saved state.** Window geometry and the last open view and book are restored at launch.

---

## 10. Milestones

Each milestone ends with a working app and with its design frames reproduced. Done means: tests pass, `ruff` and `pyright` are clean, `qmllint` is clean, and the listed frames match the design side by side at 1440×944.

### M0 · Skeleton (2–3 days) — done 2026-12-20
- `pyproject.toml`, `python -m avid`, dependency pins, `pytest`/`ruff`/`pyright` configuration, pre-commit.
- `tools/export_tokens.py` → `Theme.qml`. Icons exported from the design to SVG. Fonts bundled.
- Frameless window, title bar, empty sidebar and rail, main area. `QtWebEngineQuick.initialize()` wired up.
- Base components: Button, IconButton, TextField, Select, Switch, Banner, Scrim, Dialog, plus a hidden debug gallery page showing each component in every variant (the QML version of the Components page).
- **Done when:** the gallery matches the Forms and Catalog & downloads sections of the Components page.

### M1 · Libraries (1–1.5 weeks) — done 2026-12-20
- `db.py` + migration 0001, scanner, EPUB/FB2/CBZ metadata, cover cache and image provider. MOBI/AZW3 metadata in M5.
- LibraryModel, ShelfTreeModel, BookModel. Sidebar LIBRARIES section with the shelf tree. Book grid (GridView, `BookCard` with Opened/Unread/Hover and the dog-ear).
- Add-library dialog with dry-run count. Remove library, which removes the index only and never the files.
- Empty state (frame 08), offline detection and banner (frame 09), scanning row, "files couldn't be read" banner.
- **Done when:** frames 01, 02, 07, 08, 09, the hover and progress states on frame 03, and the library rows on frame 13 match. A 5,000-book test library scans in under 60 s cold and under 5 s warm. Renaming a folder keeps reading progress.
- **Result:** `tools/bench_scan.py` scans 5,000 EPUBs with covers in 16 s cold and 0.02 s warm (16 cores). `tools/screenshot.py --demo library|empty|offline|errors [--add-dialog]` renders each state from a demo data set for side-by-side checks. QML reaches Python through the `Backend` singleton (`Backend.app`), which `avid/app.py` fills before loading `Main`. MOBI/AZW3 are indexed by their PalmDB name until M5.

**Added after M1 (2026-12-20):** formats of one book are grouped into a *work* (by Calibre uuid, strong identifier, title + author, or same folder and file name) and show once, with their formats under the title. Each library has a preferred format (EPUB by default) and each book an "Open as" override. Shelves come from folders, series (sorted by series number) or genres (from EPUB `dc:subject`, FB2 genres, ComicInfo, PDF keywords; `Fiction/Fantasy` nests), or none, switched without a rescan. Calibre `metadata.opf` and `cover.jpg` sidecars override a file's own metadata. Migration 0002 adds `work_hint`, `work_key`, `book_tags`, `work_formats`, `shelf_source` and `preferred_format`. The reader in M2 opens `books()[...]["format"]`, the chosen file of a work, and stores progress against that file; the card shows the progress of whichever format was read last.

**Grouping and sorting (2026-12-20):** the book grid can be grouped by author (first author, by sort name), series, genre (a book appears in each of its genres) or language (codes like `en`, `eng` and `en-US` merge into one name), with collapsible group headers. It sorts by title, author, series (by series number), or year (newest or oldest first), grouped or not. Both are saved per library (migration 0003: `books.year`, `books.author_sort`, `libraries.group_by`, `libraries.sort_by`). Years come from `dc:date`, FB2 `<date>`/`<year>` and ComicInfo `Year`; Calibre's 0101-01-01 "no date" is ignored.

### M2 · Reader (1.5–2 weeks)
- Vendor foliate-js at a pinned commit, plus `reader.html`/`reader.js`/`reader.css`, the scheme handler, the request interceptor and the web channel.
- Two-page, single-page and continuous modes. Toolbar, bottom bar with chapter markers, page field, keyboard shortcuts.
- Reading state, Continue reading, bookmarks, theme and font popovers.
- **Done when:** frames 04, 05 and 06 match. Position is restored to the same page after a restart. A book with remote images and `<script>` makes no network request (checked in the request log).

**As built (2026-12-20):** foliate-js is vendored at 78914ae (`tools/vendor_foliate.sh`); the done-when checks pass in tests (`tests/ui/test_reader_page.py`). Notes:

- `avid://` is registered as a secure scheme with fetch allowed, but *not* as a local scheme: with file access off, Chromium gives local-scheme pages an opaque origin and refuses foliate's `blob:` section frames. Remote loads are stopped twice: the host page's content security policy (inherited by the `blob:` frames; it is also what stops a book's scripts, since foliate sandboxes sections with `allow-scripts`) and `RequestGuard`. The network test fails if either is removed.
- The host page and book frames share `color-scheme: normal`; when they differ, Chromium paints the frames opaque.
- All three layouts depart from frames 04–06 at the user's request (2026-12-20): no paper sheets or peel. The reading area is one seamless surface in the page colour; two-page is two columns, single page one column with page breaks, continuous one scrolling column. Book documents stay transparent.
- Reading fonts (bundled, all SIL OFL): Merriweather, Literata, EB Garamond, Inter, Atkinson Hyperlegible and OpenDyslexic, besides the book's own fonts (the default). Literata and EB Garamond are variable fonts.
- Column width is a reader setting (Text popover, 440–1200 px of text, default 720); in two-column layout each column is at most that wide. Book content is held inside the column (wide blocks, images, tables and `pre` shrink or wrap).
- Paged layouts do not slide between pages: a turn fades the book out and in (about 70 ms each way).
- In continuous layout foliate shows one section at a time, so the wheel at a section's end moves on to the next one.
- Full-height page-turn strips down both edges (36 px, a shade darker than the page), in every layout; the book is laid out between them. Not in the design.
- "Pages" are foliate's locations (about 1,500 characters each), stable across window sizes and fonts.
- Bookmarks store a CFI and the fraction (migration 0004) and are named "Chapter · Page N"; the page reports which bookmark falls inside the visible range.
- The book's own fonts are the default; Merriweather and Inter are choices.
- No PDF (dropped 2026-12-20: Avid is for OPDS and EPUB/KEPUB). The scanner skips PDFs.
- Themes: Paper (the design's paper/ink tokens; a test keeps them in step), White, Sepia, Night, OLED (true black, grey ink, lighter turn strips), and editor-inspired ones: Catppuccin Latte and Mocha, Ayu Light/Dark/Mirage, Night Owl, Dracula, Tokyo Night, One Dark, and Solarized (light and dark). The picker groups them as light and dark. A test checks every theme's ink against its page (WCAG 4.5:1) and links at 3:1; Ayu Light's link blue is darkened for that. The popovers, the back button and the contents list (click the chapter name) are not in the design.
- MOBI/AZW3 titles now come from the MOBI header's full name (scanner version 5) rather than the PalmDB name, which Calibre fills with an ID.

### M3 · OPDS browsing (1–1.5 weeks)
- Atom and JSON parsers with fixture feeds (Standard Ebooks, Project Gutenberg, Calibre content server, Kavita, Komga), recorded once and kept in `tests/fixtures/feeds/`.
- Add-catalog dialog with Test connection and keyring storage. Catalog rows in every state (frame 13).
- CatalogView: nav rows, NEWEST shelf, acquisition grid, infinite scroll, search, facets, breadcrumb.
- **Done when:** frames 10 and 11 match, and the five fixture servers browse correctly in tests. A wrong password shows "Sign-in required", and the Info banner offers Sign in….

**As built (2026-12-20):** `avid/core/opds/` (model, Atom, OPDS 2, client, catalogs, match), migration 0005, `avid/ui/catalogs.py`, and `CatalogView`, `AddCatalogDialog`, `SignInDialog`, `CatalogRow`, `NavRow`, `CatalogBookCard`. Tests: `tests/core/test_opds.py`, `tests/ui/test_catalogs.py`, `tests/ui/test_catalog_view.py`. Notes:

- The fixture feeds are hand-written in each server's shape, not recorded (no network in this step); `tests/fixtures/feeds/README.md` says what each one exercises. `python -m tests.fixtures.feeds.servers` serves them on ports 8461–8465 for trying the app (Calibre and Komga sign in as `reader` / `fixture-password`).
- XML goes through defusedxml. Basic credentials go only to the catalog's own origin (scheme, host, port), including on redirects. Responses are capped (16 MB feeds, 8 MB images). Feeds are cached 5 minutes and revalidated with ETag/Last-Modified.
- The version label is "OPDS 1.2" when link types carry `kind=`, else "OPDS 1"; "OPDS 2.0" for JSON. The book count comes from the feed's total or from a root link to a book list (`kind=acquisition`, or titled "All …"), so a count of libraries or authors isn't shown as books.
- NEWEST shelf: an OPDS 2 group with publications (titled as the server names it, e.g. KEEP READING), else the root's `sort/new` link or a link titled Newest/Recent/Latest.
- "In library" matches identifiers (urn:uuid, ISBN, `url:`, plain URLs) and then title (before `:` or `;`) plus the first author's surname.
- Covers come through `image://opds/<catalog>/<key>`, an async provider with its own threads, so a slow catalog never holds up library covers. A cover that fails falls back to the generated one.
- Facets show as one Select per facet group. The "Save to" select (frame 12) is M4.
- Download buttons are present but disabled until M4. `AVID_KEYRING=memory` keeps passwords out of the system keyring for scratch runs.

### M4 · Downloads (1 week)
- Download queue, `.part` streaming, verify, rename, index one file. "Save to" menu, popover, badge, retry and resume, cancel.
- **Done when:** frame 12 and the download rows on frame 13 match. Killing the app mid-download and restarting resumes the download. A malicious feed entry (title `../../x`, a huge file, a wrong MIME type) cannot write outside the library.

**As built (2026-12-20):** `avid/core/downloads.py` (names, checks, queue store), migration 0006, `OpdsClient.download` (streams with Range resume), `Scanner.index_file`, `avid/ui/downloads.py` (`DownloadController`), and `DownloadsPopover`, `ProgressLine`, the card states and the "Save to" select. Tests: `tests/core/test_downloads.py`, `tests/ui/test_downloads.py`, and a view test in `tests/ui/test_catalog_view.py`. Notes:
- Downloads use the catalog's own client, so credentials still go only to the catalog's origin. Two run at a time; progress reaches the UI at 10 Hz and the database every 2 s.
- Every part of the path comes from metadata. Words made only of dots are dropped (`../../x` → `x`), as are separators, control characters, leading dots and device names, and each part is capped. The final path, and the folder after `mkdir`, must resolve inside the library root (symlinks included). The `.part` is renamed with a hard link, so an existing file is never overwritten.
- What arrives is checked: an HTML/JSON/text content type, an empty file, a broken zip, an EPUB without `mimetype`, or a missing MOBI header fails the download and deletes the `.part`. FB2 may arrive zipped and is saved as `.fb2.zip`. Files over 1 GB are refused.
- Quitting leaves running rows `active` with their `.part`; the next start queues them again and resumes. Cancel deletes the `.part`. Removing a catalog keeps its download history (`catalog_id` becomes NULL, the name is kept).
- A finished download counts as "In library" by its entry id as long as the book is still in the library.
- The SidebarRail (collapsed sidebar) has no downloads button yet.

### M5 · Polish and packaging (1–2 weeks)
- MOBI/AZW3 metadata, watch folders, settings page, "Use system title bar", accessibility (`Accessible.name` and `role` on every control, full keyboard navigation, focus rings), HiDPI checks.
- Packaging: **Flatpak** on the KDE runtime with the PySide6 BaseApp (which includes QtWebEngine) as the main target, with an AppImage as a fallback.

**As built (2026-12-20):**
- **MOBI/AZW3:** `avid/core/metadata/mobi.py` reads the PalmDB record table, the MOBI header and EXTH: title (503, else the full name), authors, publisher, description, ISBN (else the ASIN; Calibre's uuid becomes `urn:uuid:` so its EPUB and MOBI copies group), subjects, date, language (524, else the header's locale) and the cover (201, else the thumbnail 202). Every offset and length is bounded; a hostile EXTH count or length is clamped. Scanner version 6 re-reads MOBI files. All 53 MOBI/AZW3 files in a real Calibre library read, 51 with covers.
- **Watch folders:** the watcher was already there; `setWatch` switches it per library after adding (from Settings or the library's menu), and switching it on rescans to catch up.
- **Settings** (`SettingsDialog`, Ctrl+, or the sliders button in the sidebar footer and rail; not in the design): "Use system title bar" (applied at once and remembered), each library's "Open as" and watching, "Save to" for downloads, and About with the licenses.
- **Accessibility:** sidebar rows, book cards and catalog navigation rows are Tab stops with roles and names ("Books, 2 books", "Solaris by Stanisław Lem", "Standard Ebooks catalog"); Return opens, the Menu key or Shift+F10 opens a row's menu, Left/Right fold tree rows; focus draws the accent ring. Clickable words (Retry, Purchase only, Clear finished, breadcrumbs, See all) are `TextLink` buttons. `tests/ui/test_accessibility.py` checks through Qt's accessibility API that every Tab stop has a name and that Tab and Return work.
- **HiDPI:** checked at QT_SCALE_FACTOR=2; icons render at the device pixel ratio and covers are cached at 2× the card.
- **Packaging:** `packaging/` (desktop entry, AppStream metadata, icon, Flatpak manifest, AppImage script); `tools/flatpak_deps.py` pins the Python dependencies as wheels with sha256s. Flathub's newest PySide6 BaseApp is 6.11, so the Flatpak runs Avid on PySide6 6.11 while development uses 6.12.
- **Flatpak built (2026-12-20):** 716 MB installed. Qt's base libraries come from the KDE runtime under /usr while Qt WebEngine comes from the BaseApp under /app, so the manifest points `QTWEBENGINEPROCESS_PATH`, `QTWEBENGINE_RESOURCES_PATH` and `QTWEBENGINE_LOCALES_PATH` at /app. The whole suite passes inside it on PySide6 6.11 (`tools/flatpak_test.sh`; only the qmllint test is skipped). The AppImage script has not been run yet.

### M6 · KOReader sync (1 week)
Reading position shared with KOReader through a KOReader sync server (`kosync`: the public sync.koreader.rocks or a self-hosted one), both ways.

- **Protocol:** `POST /users/create`, `GET /users/auth`, `PUT /syncs/progress`, `GET /syncs/progress/<document>`, with `x-auth-user` and `x-auth-key` (the MD5 of the password, as KOReader sends it) and `Accept: application/vnd.koreader.v1+json`. Progress is `{document, progress, percentage, device, device_id}`; the server adds `timestamp`.
- **Book identity:** KOReader's partial MD5 (1 KB samples at 256 B, 1 KB, 4 KB … 1 GB), so the same file matches on every device. Cached per file by size and mtime.
- **Position:** KOReader stores a CREngine XPointer (`/body/DocFragment[14]/body/div/p[3]/text().52`). `DocFragment[n]` is spine item n; the rest is an element path inside its `<body>` and a character offset. `reader.js` converts between it and foliate's CFI using the section's DOM: element indexes count same-named siblings and leave out `[1]` when alone; text nodes count non-blank text only. A path that doesn't resolve falls back to the deepest element that does, then to the percentage.
- **When:** pull on opening a book; if another device is ahead (newer timestamp, more than about one page away), the reader shows "KOReader on <device> is at 45% · Go there", never jumping on its own. Push after the reader rests on a page (at most every 30 s), on closing the book and on quit. Offline or failing servers never block reading; a failure shows once in Settings.
- **Settings:** Sync section with server (default sync.koreader.rocks), user name, password (kept in the keyring as its MD5), Register / Sign in / Sign out, this device's name, and "Sync automatically". KOReader's "Filename" document matching isn't supported; the binary match is KOReader's default.
- **Scope:** EPUB and KEPUB sync both ways with exact positions. MOBI/AZW3 and FB2 are split differently by KOReader's CREngine than by foliate, and CBZ positions are page numbers in KOReader, so those only offer another device's place, by percentage, and don't push.
- **Tests:** the partial MD5 against KOReader's algorithm on known files; the client against a fixture kosync server; XPointer ↔ CFI round trips on fixture books and on real KOReader strings.

**As built (2026-12-20):**
- `avid/core/kosync.py`: `partial_md5` (KOReader's sample offsets, including LuaJIT's first sample at 0), `KosyncClient` (register, authorize, get and update progress; plain http only for local hosts; answers capped at 64 KB) and `Progress`.
- `avid/web/xpointer.js`: `fromRange`, `parse`, `toRange`. `reader.js` adds `xpointer` to every relocation and resolves a remote XPointer to a CFI in its section's document (`resolveXPointer` → the bridge's `resolved`). Every text position of the test book round-trips, and KOReader-style strings (nested divs, `text()[2]`, inline elements, a missing step) land on the right words or the nearest element.
- `avid/ui/sync.py` (`app.sync`): the account, with the password's MD5 in the keyring (`kosync`), a device id made once, and pushes held to one per 30 s unless closing or quitting. The reader pulls when a book has loaded and shows "KOReader on <device> is at N% · Go there / Stay here" when that place is more than about a page away; it never moves on its own.
- **Settings → KOReader sync:** server (sync.koreader.rocks by default), user name and password with Sign in and Register, then Sign out, "Sync automatically" and the device name.
- **Not yet checked against a real KOReader device:** the hash and XPointer format follow KOReader's and CREngine's code; the first real sync is the check.

### M7 · Appearance (3–5 days)
Interface customization beyond the reader's paper themes.

- **Modes:** Dark (today's palette), OLED (true black window and surfaces, borders kept visible) and Light (a light counterpart of every `bg/*`, `text/*`, `border/*` and `scrollbar/*` token, designed in Avid.figcraft first), plus "Follow system" using the platform's colour scheme.
- **Accent colour:** a palette of 8 accents (amber as today, plus e.g. blue, teal, green, rose, violet, orange, graphite) and a custom colour picker; text on accent keeps WCAG AA contrast, picking a darker or lighter shade per mode when needed.
- **How:** `Theme.qml` keeps the generated tokens as the Dark mode; an `Appearance` singleton holds the mode and accent and exposes the live colours every component binds to (a mechanical rename from `Theme.bgWindow` to `Appearance.bgWindow`). Changes apply instantly without a restart, and the reader's default paper theme follows the mode (Light → Paper, Dark → Dark, OLED → OLED) unless the user picked one.
- **Settings:** an Appearance section with the mode as a segmented choice, accent swatches and the preview of a card and a button.
- **Tests:** every mode and accent meets contrast for text and focus rings; screenshots of the library in each mode.

**As built (2026-12-20):**
- `avid/ui/appearance.py` (`app.appearance`): Dark (the design's palette, checked against DesignTokens.qml), OLED (#000 window, surfaces lifted to #0B0B0B/#161616) and Light (warm off-white #F4F2EE, near-black text), plus Follow system through Qt's colour-scheme hint, live. Eight accents (amber, orange, rose, violet, blue, teal, green, graphite) and any custom colour from a colour dialog. Each accent is shaded per mode to 4.5:1 against the window and surfaces; `onAccent` (text on accent fills) is near-black or white, whichever reads better. Tests check every mode's text and every accent, including pure yellow and near-black customs.
- `DesignTokens.qml` is what `tools/export_tokens.py` generates now (colours writable); the hand-written `Theme.qml` singleton derives from it and binds the colours to `appearance.colors`, so no component changed except the three that drew text on the accent in `bgWindow` (Button, Switch, TextField selection), now `Theme.onAccent`.
- The reader's page surroundings take the mode's window, muted and accent colours, and its paper follows the mode (Light → Paper, Dark → Night, OLED → OLED) until one is picked.
- **Settings → Appearance:** mode as a segmented choice, accent swatches (Tab stops, radio buttons for screen readers) and Custom…. `tools/screenshot.py --mode --accent` for screenshots.
- Not in the design file: the Light and OLED palettes were made in code; adding them to Avid.figcraft as variable modes is left to do.

### M8 · Highlights, notes and note sync (2–2.5 weeks)
Highlight passages and write notes while reading, keep them in a notes sidebar, and sync them to a note server. Blinko is the first service; the sync layer is pluggable so others (Memos, Joplin, Obsidian via a folder, …) can be added without touching the reader.

**In the reader**
- **Highlighting:** selecting text opens a small selection menu above it: four highlight colours (yellow, green, blue, pink), Note, Copy. A highlight is drawn by foliate's overlayer (`draw-annotation` with `Overlayer.highlight`), its colour mixed per paper theme so it reads on Paper, Night and OLED alike. Clicking a highlight (`show-annotation`) opens the same menu to change the colour, add or edit its note, or remove it.
- **Notes:** a note is either attached to a highlight or stands alone at a place in the book ("Note on this page" from the sidebar, or Note in the selection menu with an empty selection). Notes are Markdown, written in plain text and shown rendered in the sidebar.
- **Positions:** each annotation keeps a range CFI, the chapter title, the page number shown in the reader (as bookmarks do) and the fraction, and for EPUB/KEPUB also the XPointer (`xpointer.js` from M6), so KOReader highlights can be exchanged later.
- **Notes sidebar:** a collapsible panel on the right of the reader (toolbar button and Ctrl+Shift+N; open or closed is remembered). The page reflows beside it rather than being covered. From top to bottom: a filter (All · Highlights · Notes) and a search field; a "New note on this page" composer; the entries in book order, grouped under chapter headings, each showing its colour bar, the quoted passage, the note and its page — clicking one goes to that place, as a bookmark does, and briefly flashes the highlight; editing happens in place (Edit / Delete on hover or focus, Ctrl+Return to save, Escape to cancel). At the bottom, the sync status ("Synced with Blinko · 2 min ago", "Offline — will sync later", or the error with "Sync now"). Empty state: how to highlight. Keyboard reachable throughout, like the bookmarks popover.
- **Library:** books with annotations show a small note count in the book's menu; "Export notes…" saves the same Markdown document to a file (it falls out of the serializer below).

**The per-book document**
One note on the server per book, readable as a normal note in Blinko and editable there:

```markdown
# Dune · Frank Herbert
#avid/books

## The Desert Planet · p. 42
> I must not fear. Fear is the mind-killer.

The litany as a breathing exercise — compare chapter 9.
<!-- avid:h 7f3c2a yellow epubcfi(/6/14!/4/2/10,/1:0,/1:41) 2026-12-21T10:04Z -->

## The Desert Planet · p. 57
A note on its own, at this page.
<!-- avid:n 91b0de epubcfi(/6/14!/4/2/38/1:0) 2026-12-21T10:12Z -->

<!-- avid:book md5=2c3e…f1 id=urn:isbn:9780441172719 v=1 -->
```

- Each entry ends with a marker comment carrying its uid, kind, colour, CFI and time; Markdown renderers hide it, and the visible text stays clean. The last line ties the note to the book: KOReader's partial MD5 (the same file on every device, from M6) and the book's identifier.
- `avid/core/notesync/document.py` renders and parses this format and knows nothing about any service. Parsing is forgiving: text edited in Blinko is taken back as the entry's note; text added by hand without a marker becomes a new unplaced note (listed under "Not placed" in the sidebar, given a uid on the next push); a marker whose CFI no longer resolves keeps the entry, unplaced.

**Sync**
- **Pluggable services:** `avid/core/notesync/base.py` defines `NoteService` — `check()` (sign-in test), `find(book_key)`, `get(remote_id)`, `put(remote_id | None, content, book_key) → RemoteNote(id, content, updated_at)` and `trashed(remote)` — plus `NoteSyncError(kind)` with the kinds M6 uses (`auth`, `offline`, `server`, `not_found`). Services register by name in `notesync/__init__.py`; Settings lists what is registered. Everything else (document, merge, scheduling) is shared.
- **Merging:** three-way, per entry, by uid: the local annotations, the remote document and `note_links.base` (the document as last synced). Changed on one side → take it; changed on both → keep the newer edit and put the other text under it as "(conflicting edit from <device>)", never dropping text; deleted on one side and untouched on the other → delete; deleted on one side and edited on the other → keep the edit. `avid/core/notesync/merge.py`, pure functions, tested on their own.
- **When:** pull when a book opens and when the sidebar opens; push a few seconds after an edit settles (at most every 30 s), on closing the book and on quit, as M6 does. "Sync now" in the sidebar. Offline or failing servers never block reading or editing; the sidebar shows the state, Settings shows the error once.
- **Finding the note:** `note_links` remembers the remote id. Without one (a new device, a reinstall) the service searches for the book marker before creating a note, so one book never gets two notes. A note trashed or archived on the server unlinks the book; the next edit creates a fresh one.
- **Scope:** bookmarks stay local (separate from notes) for now; reading position keeps going through KOReader sync.

**Blinko** (`avid/core/notesync/blinko.py`), from the API reference (blinko.apidocumentation.com, a tRPC API with an OpenAPI front):
- Base `<server>/api`, `Authorization: Bearer <access token>`. The user creates the token in Blinko's settings and pastes it in Avid; it is kept in the keyring (`notesync:blinko`). Avid never handles the Blinko password (`/v1/user/login` is not used).
- `POST /v1/note/upsert` `{content, type, id?, metadata}` creates or updates; `POST /v1/note/detail` `{id}` returns `content`, `metadata`, `updatedAt`, `isRecycle`, `isArchived`; `POST /v1/note/list` `{searchText, type, page, size}` finds the book's note by its marker; `GET /v1/tags/list` checks the tag exists.
- `metadata` mirrors the book marker (`{"avid": {"md5", "id", "v"}}`) where the server keeps it; the marker in the content stays the source of truth, so a service without metadata works the same.
- **To confirm on a real Blinko server before building on it** (the reference doesn't say): which `type` number is a "note" rather than a "blinko" flash note (0/1/2); what `upsert` returns (the schema shows `null`, so the id may have to be looked up after creating); whether `#avid/books` in the content becomes a tag, as Blinko's editor does; whether `metadata` is stored as given; any size limit on `content` (a book with 500 highlights is about 100 KB).
- Plain http only for local hosts, answers capped (2 MB), timeouts as in M6.

**Settings → Notes sync:** service (None or Blinko), server URL, access token, Connect (runs `check()`), Disconnect, the tag notes are filed under (default `avid/books`) and "Sync automatically".

**Design first:** frames in Avid.figcraft for the selection menu, the highlight menu, the notes sidebar (open, editing, empty, offline and error) and the Settings section, in all three modes.

**Tests:** the document format round-trips (render → parse → render is stable; hand edits, missing markers and unknown text parse as described); the merge table, case by case; `BlinkoService` against a fixture server like M6's (create, find by marker, update, trashed note, auth and offline errors); the reader: selecting text creates a highlight drawn on the page and listed in the sidebar, clicking an entry moves to its page, editing a note saves and schedules a push; screenshots of the sidebar in each mode.

**Order:** migration and annotation store → reader highlighting and the selection menu → notes sidebar → document format and merge → Blinko service and Settings → sync scheduling and status → export.

**As built (2026-12-21):**
- Design: frame 14 "Reader — Notes & highlights" in Avid.figcraft (the sidebar, the highlights on the page, the selection menu, the toolbar's Notes button) and the new `Icon/Notes`. The Settings section follows the KOReader one in code.
- `avid/core/annotations.py` (migration 0007: `annotations`, `note_links`), `avid/core/notesync/` (`document.py`, `merge.py`, `base.py`, `blinko.py`, a registry in `__init__.py`), `avid/ui/notes.py` (the open book's list, the menu, sync timing) and `avid/ui/notesync.py` (`app.noteSync`: the account and each book's sync on the job pool).
- Marker comments carry JSON (`<!-- avid {"u":…,"k":"h","c":…,"cfi":…,"ch":…,"p":…,"f":…,"t":…,"m":…} -->`, with "--" escaped), which survives any text in CFIs and chapter titles. A book with no annotations makes no note on the server.
- A sync running while the reader edits keeps those edits and runs again; a note deleted on the server stays deleted unless this device has new changes for it.
- Highlights are drawn with foliate's overlayer, multiplied into light paper and laid over dark paper. A page turn or resize closes the selection menu.
- First run against a real Blinko server (2026-12-21): Connect, then a book's first sync created one note (`upsert` with type 1 answered with the new id). Still to confirm there: the tag, an edit made in Blinko coming back, and a trashed note.

**As built, second part (2026-12-22):**
- **Export notes…** in a book's menu (when it has notes) and in the sidebar's header (`ExportNotesDialog.qml`, `AppController.exportNotes`). Markdown is the synced document, markers included; the "Plain text" choice (`.txt`) leaves out the markers and the tag. Needs no note service, and works while the book's file is away.
- **Counts in the library:** the book menu's "3 highlights · 2 notes" opens the book with the sidebar showing; a card with notes has a note mark above its progress bar. Notes belong to a file, so a book in several formats counts those of the one it opens in.
- **Find the place:** going to an entry blinks its highlight twice; a standalone note's first line gets an outline that blinks and goes away.
- **Highlight from the keyboard:** with text selected, `H` highlights in the last colour used (kept as `reader.notes.color`; the Note button uses it too) and `N` opens a note; Tab goes to the menu, Escape back to the page. With nothing selected `H` still turns back a page. A page turn or a click elsewhere now also closes the menu of a clicked highlight.
- **Sync on quit:** quitting waits up to 4 s for running note syncs, so the result is recorded here too (`NoteSyncController.wait`).

**Blinko, from its source (2026-12-22, main branch, `server/routerTrpc/note.ts`):**
- Type 1 is a note (0 a blinko, 2 a to-do); `upsert` returns the saved note and merges `metadata` into what is there.
- `upsert` files a note under every `#word` that has white space on both sides, outside code blocks, and `/` makes nested tags: `#avid/books` becomes `books` under `avid`. A highlight whose text has a `#word` therefore adds that tag too.
- Moving a note to the bin sets `isRecycle`; `detail` still returns it. Avid used to forget the link then, and made the note again the next time the book opened. Fixed: the link stays until something is edited here (a fresh note) or another device has made a fresh one (that one is used).
- Requests may be 50 MB. A 500-highlight document is about 270 KB; rendering, parsing and merging it take about 5 ms together, so the time is the network's and the server's. Blinko keeps the whole previous text as a version on every change.

**Checked by hand on the real server (2026-12-22):** reported working — the tag, an edit made in Blinko merging back, and a binned note staying away until an edit. A 500-highlight sync was not timed. M8 is complete.

Rough total: **6–9 weeks** for one developer up to M5, plus about two weeks for M6 and M7, and two to two and a half for M8.

---

## 11. Testing

- **core.** Unit tests on fixture books (small EPUB2/EPUB3/FB2/CBZ/MOBI files, including broken ones and a zip bomb) and fixture feeds. `respx` mocks HTTP, and the download tests use a local test server for Range and resume.
- **ui.** `pytest-qt` tests for the models (row counts, roles, signals) and the controllers.
- **QML.** `qmltestrunner` for component logic. Screenshot comparisons of the gallery and key screens against PNGs exported from the design file, with a tolerance; they are a review aid, not a hard gate.
- **Performance.** A generated 10,000-book library, with a test that fails if scan time or grid scroll frame time goes past its budget.

---

## 12. Risks and decisions to confirm

| Item | Risk / note | Default |
|---|---|---|
| foliate-js | No tagged releases; its API changes | Pin a commit, wrap it in `reader.js` so only one file touches its API, and re-check the API at the start of M2 |
| Frameless window on Wayland | Resizing and snapping differ between compositors | The "Use system title bar" setting is the escape hatch |
| PySide6 from PyPI vs Arch packages | The system package is 6.12.1. PyPI wheels bundle their own Qt. | Use a project venv with PyPI wheels, for the same Qt everywhere and in Flatpak |
| DRM books | Can't be opened | Shown as "Purchase only". Never downloaded as broken files. |
| Basic auth over http | Credentials sent in clear text | Allowed for local hosts with a warning; for public hosts, require confirmation |
| Very large CBZ | Memory use | Stream zip members |
| Blinko API | The reference is generated from tRPC and leaves the note `type` values, the `upsert` answer and `metadata` handling unsaid | Confirm on a real server first; keep everything Blinko-specific in `blinko.py` |
| Notes edited in two places | The same entry changed in Avid and in Blinko between syncs | Three-way merge per entry; keep both texts rather than drop one |

---

## 13. First steps

1. `git init`, add `pyproject.toml` and the layout above, and create a venv: `uv venv && uv pip install -e .[dev]`.
2. Write `tools/export_tokens.py` and generate `Theme.qml`.
3. Export the icons from the design file into `avid/qml/icons/`.
4. Build the frameless window, the title bar and the component gallery (M0).
