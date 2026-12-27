"""The reader: what QML binds to while a book is open, and the bridge to the web page.

Books open in ``WebReaderPage.qml``'s WebEngineView, which loads
``avid/web/reader.html`` (foliate-js). :class:`ReaderBridge` is the web channel object
that page talks to.

Progress is written a second after the reader settles on a page, and again on close.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

from avid.core.db import Database
from avid.core.kosync import Progress
from avid.core.reading import ReadingStore
from avid.ui.appearance import READER_THEMES
from avid.ui.fonts import BOOK, FONT_CHOICES, RENAMED_FAMILIES, css_stack, page_faces
from avid.ui.models import DictListModel
from avid.ui.notes import HIGHLIGHTS, NotesController
from avid.ui.shortcuts import page_keys, reader_shortcuts
from avid.ui.sync import XPOINTER_FORMATS, SyncController
from avid.ui.web import AvidSchemeHandler, book_url

log = logging.getLogger(__name__)

SAVE_DELAY_MS = 1000
MISSING_FILE = "The book's file is missing. Is its library's folder available?"

LAYOUTS = (("two", "Two pages"), ("single", "Single page"), ("scroll", "Continuous"))


# Paper matches the design's paper/* and ink/* tokens (tests check it against DesignTokens.qml).
# Each theme is a page colour, ink, a muted ink for running heads and folios, and a rule
# colour; the editor-inspired ones also colour links and the selection. `strip` (the
# page-turn strips) is only given where the default, the page a shade darker, would not
# show (pure black).
def _theme(label, page, ink, muted, rule, dark, link=None, selection=None, strip=None):
    theme = {"label": label, "page": page, "ink": ink, "muted": muted, "rule": rule}
    theme["dark"] = dark
    for key, value in (("link", link), ("selection", selection), ("strip", strip)):
        if value:
            theme[key] = value
    return theme


THEMES: dict[str, dict[str, Any]] = {
    # Avid's own
    "paper": _theme("Paper", "#E9E3D6", "#2B2723", "#5C5547", "#D5CDBE", False),
    "white": _theme("White", "#F7F6F2", "#1E1D1B", "#6A675F", "#E2DFD7", False),
    "sepia": _theme("Sepia", "#EFE0C2", "#3A2D1D", "#6E5B40", "#DCCBA8", False),
    "night": _theme("Night", "#262626", "#CFC8B8", "#8C8577", "#3A3A3A", True),
    # True black, for OLED screens: off pixels, and a soft grey ink against glare.
    "oled": _theme(
        "OLED",
        "#000000",
        "#BDBDBD",
        "#6B6B6B",
        "#262626",
        True,
        link="#8FB3E0",
        selection="rgba(143, 179, 224, .30)",
        strip="#111111",
    ),
    # After text-editor colour schemes; light first.
    "latte": _theme(
        "Latte",
        "#EFF1F5",
        "#4C4F69",
        "#6C6F85",
        "#CCD0DA",
        False,
        link="#1E66F5",
        selection="rgba(136, 57, 239, .20)",
    ),
    "ayuLight": _theme(
        "Ayu Light",
        "#FCFCFC",
        "#5C6166",
        "#8A9199",
        "#E7EAED",
        False,
        link="#2F8AD0",  # Ayu's #399EE6, darkened to read on near-white
        selection="rgba(3, 91, 214, .15)",
    ),
    "solarizedLight": _theme(
        "Solarized Light",
        "#FDF6E3",
        "#586E75",
        "#93A1A1",
        "#EEE8D5",
        False,
        link="#268BD2",
        selection="rgba(181, 137, 0, .22)",
    ),
    "mocha": _theme(
        "Mocha",
        "#1E1E2E",
        "#CDD6F4",
        "#A6ADC8",
        "#313244",
        True,
        link="#89B4FA",
        selection="rgba(203, 166, 247, .28)",
    ),
    "ayuDark": _theme(
        "Ayu Dark",
        "#0B0E14",
        "#BFBDB6",
        "#636A72",
        "#1E222A",
        True,
        link="#59C2FF",
        selection="rgba(64, 159, 255, .25)",
    ),
    "ayuMirage": _theme(
        "Ayu Mirage",
        "#1F2430",
        "#CCCAC2",
        "#707A8C",
        "#2D3340",
        True,
        link="#73D0FF",
        selection="rgba(64, 159, 255, .25)",
    ),
    "nightOwl": _theme(
        "Night Owl",
        "#011627",
        "#D6DEEB",
        "#637777",
        "#0E293F",
        True,
        link="#82AAFF",
        selection="rgba(29, 59, 83, .95)",
    ),
    "dracula": _theme(
        "Dracula",
        "#282A36",
        "#F8F8F2",
        "#6272A4",
        "#44475A",
        True,
        link="#8BE9FD",
        selection="rgba(68, 71, 90, .95)",
    ),
    "tokyoNight": _theme(
        "Tokyo Night",
        "#1A1B26",
        "#A9B1D6",
        "#565F89",
        "#292E42",
        True,
        link="#7AA2F7",
        selection="rgba(40, 52, 87, .95)",
    ),
    "oneDark": _theme(
        "One Dark",
        "#282C34",
        "#ABB2BF",
        "#5C6370",
        "#3E4451",
        True,
        link="#61AFEF",
        selection="rgba(62, 68, 81, .95)",
    ),
    "solarizedDark": _theme(
        "Solarized Dark",
        "#002B36",
        "#93A1A1",
        "#657B83",
        "#073642",
        True,
        link="#268BD2",
        selection="rgba(7, 54, 66, .95)",
    ),
}
# The page's surroundings and edge strips, from the interface's appearance (M7).
CHROME = {"window": "#1B1B1B", "chrome": "#8C8C8C", "accent": "#D9A03C"}

DEFAULT_FONT = {
    "family": BOOK,
    "size": 16.5,
    "lineHeight": 1.62,
    "override": False,
    "width": 720,  # px, of one column of text
}
FONT_SIZES = (12, 13, 14, 15, 16, 16.5, 17, 18, 19, 20, 22, 24, 26, 28)
LINE_HEIGHTS = (1.3, 1.4, 1.5, 1.62, 1.7, 1.8, 1.9, 2.0)
COLUMN_WIDTHS = (440, 480, 520, 560, 600, 640, 680, 720, 760, 800, 860, 920, 1000, 1100, 1200)


def bookmark_label(chapter: str, page: int) -> str:
    """'Chapter 3 · Page 41': the chapter (if any) and the page the bookmark is on."""
    parts = [chapter.strip()] if chapter.strip() else []
    if page > 0:
        parts.append(f"Page {page}")
    return " · ".join(parts)


def step(values: tuple, current: float, direction: int) -> float:
    """The next value up (direction 1) or down (-1) from `current` in `values`."""
    if direction > 0:
        return next((v for v in values if v > current + 1e-6), values[-1])
    return next((v for v in reversed(values) if v < current - 1e-6), values[0])


class TocModel(DictListModel):
    ROLES = ("label", "href", "depth", "current")


class BookmarkModel(DictListModel):
    ROLES = ("bookmarkId", "label", "fraction", "percent", "position")


class SearchModel(DictListModel):
    ROLES = ("target", "pre", "match", "post")


class ReaderBridge(QObject):
    """The web channel object (``bridge`` in reader.js)."""

    command = Signal(str, str)  # name, JSON arguments

    def __init__(self, reader: ReaderController) -> None:
        super().__init__(reader)
        self._reader = reader

    def send(self, name: str, args: dict[str, Any] | None = None) -> None:
        self.command.emit(name, json.dumps(args or {}))

    @Slot()
    def ready(self) -> None:
        self._reader._page_ready()

    @Slot(str)
    def opened(self, payload: str) -> None:
        self._reader._web_opened(_load(payload))

    @Slot(str)
    def relocated(self, payload: str) -> None:
        self._reader._web_relocated(_load(payload))

    @Slot(str)
    def resolved(self, payload: str) -> None:
        self._reader._web_resolved(_load(payload))

    @Slot(str)
    def searched(self, payload: str) -> None:
        self._reader._web_searched(_load(payload))

    @Slot(str)
    def failed(self, message: str) -> None:
        self._reader._set_error(message)

    @Slot(str)
    def key(self, combo: str) -> None:
        """A shortcut ("ctrl+b", see shortcuts.py), or a selection-menu key: h, n, tab."""
        if combo in ("h", "n"):
            self._reader.notes._key(combo)
            return
        action = "selectionMenu" if combo == "tab" else page_keys().get(combo)
        if action:
            self._reader.actionRequested.emit(action)

    @Slot(str)
    def selected(self, payload: str) -> None:
        self._reader.notes._selected(_load(payload))

    @Slot(str)
    def annotationClicked(self, payload: str) -> None:
        self._reader.notes._clicked(_load(payload))

    @Slot(str)
    def openExternal(self, href: str) -> None:
        url = QUrl(href)
        if url.scheme() in ("http", "https", "mailto"):
            QDesktopServices.openUrl(url)


def _load(payload: str) -> dict[str, Any]:
    try:
        data = json.loads(payload)
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


class ReaderController(QObject):
    changed = Signal()  # the open book, or the reader's settings
    locationChanged = Signal()
    bookmarksChanged = Signal()
    searchChanged = Signal()
    actionRequested = Signal(str)  # an action from shortcuts.py, or selectionMenu
    closed = Signal(int)  # book id
    progressSaved = Signal(int)
    remoteChanged = Signal()  # KOReader sync found this book elsewhere

    def __init__(self, db: Database, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.db = db
        self.reading = ReadingStore(db)
        self.bridge = ReaderBridge(self)
        self.handler: AvidSchemeHandler | None = None
        self._toc = TocModel(self)
        self._bookmarks = BookmarkModel(self)
        self._search = SearchModel(self)
        self.notes = NotesController(self)
        self._book: dict[str, Any] | None = None
        self._error = ""
        self._page_is_ready = False
        self._location: dict[str, Any] = {}
        self._sections: list[float] = []
        self._bookmark_here = 0
        self._search_query = ""
        self._search_done = True
        self.sync: SyncController | None = None  # set by AppController
        self._remote: dict[str, Any] | None = None  # another device's place in this book
        self._remote_token = 0
        self._save_timer = QTimer(self, singleShot=True, interval=SAVE_DELAY_MS)
        self._save_timer.timeout.connect(self._save)
        self._dirty = False
        self._layout = self._setting("reader.layout", "two", [k for k, _ in LAYOUTS])
        self._theme = self._setting("reader.theme", "paper", list(THEMES))
        self._chrome = dict(CHROME)
        self._font = dict(DEFAULT_FONT)
        family = db.get_setting("reader.font.family")
        family = RENAMED_FAMILIES.get(family or "", family)
        if family in dict(FONT_CHOICES):
            self._font["family"] = family
        self._font["size"] = self._float_setting("reader.font.size", DEFAULT_FONT["size"], 10, 40)
        self._font["lineHeight"] = self._float_setting(
            "reader.font.lineHeight", DEFAULT_FONT["lineHeight"], 1, 3
        )
        self._font["override"] = db.get_setting("reader.font.override") == "true"
        self._font["width"] = self._float_setting(
            "reader.font.width", DEFAULT_FONT["width"], COLUMN_WIDTHS[0], COLUMN_WIDTHS[-1]
        )

    def _setting(self, key: str, default: str, allowed: list[str]) -> str:
        value = self.db.get_setting(key, default)
        return value if value in allowed else default

    def _float_setting(self, key: str, default: float, low: float, high: float) -> float:
        try:
            value = float(self.db.get_setting(key, str(default)) or default)
        except ValueError:
            return default
        return value if low <= value <= high else default

    # -- properties ----------------------------------------------------------------------

    def _book_value(self, key: str, default: Any = "") -> Any:
        return self._book.get(key, default) if self._book else default

    def _get_active(self) -> bool:
        return self._book is not None

    def _get_book_id(self) -> int:
        return int(self._book_value("id", -1))

    def _get_title(self) -> str:
        return str(self._book_value("title"))

    def _get_authors(self) -> str:
        return str(self._book_value("authors"))

    def _get_format(self) -> str:
        return str(self._book_value("format"))

    def _get_error(self) -> str:
        return self._error

    def _get_layout(self) -> str:
        return self._layout

    def _get_theme_name(self) -> str:
        return self._theme

    def _get_theme(self) -> dict[str, Any]:
        return {**self._chrome, **THEMES[self._theme]}

    def _page_theme(self) -> dict[str, Any]:
        """The theme for the web page, with the highlight colours for this paper."""
        theme = self._get_theme()
        shade = 1 if theme["dark"] else 0
        return {**theme, "highlights": {name: c[shade] for name, c in HIGHLIGHTS.items()}}

    def _page_font(self) -> dict[str, Any]:
        """The text settings for the web page, with what it needs to load the fonts."""
        stack = css_stack(str(self._font["family"]))
        return {**self._font, "stack": stack, "faces": page_faces()}

    def _get_font_family(self) -> str:
        return str(self._font["family"])

    def _get_font_size(self) -> float:
        return float(self._font["size"])

    def _get_line_height(self) -> float:
        return float(self._font["lineHeight"])

    def _get_override_fonts(self) -> bool:
        return bool(self._font["override"])

    def _get_column_width(self) -> int:
        return round(self._font["width"])

    def _get_layout_choices(self) -> list[dict[str, str]]:
        return [{"value": k, "text": t} for k, t in LAYOUTS]

    def _get_theme_choices(self) -> list[dict[str, Any]]:
        return [{"value": k, "text": t["label"], **t} for k, t in THEMES.items()]

    def _get_font_choices(self) -> list[dict[str, str]]:
        return [{"value": k, "text": t} for k, t in FONT_CHOICES]

    def _get_shortcuts(self) -> list[dict[str, Any]]:
        return [{"action": a, "sequences": keys} for a, keys in reader_shortcuts()]

    def _loc(self, key: str, default: Any) -> Any:
        return self._location.get(key, default)

    def _get_page(self) -> int:
        return int(self._loc("page", 0))

    def _get_pages(self) -> int:
        return int(self._loc("pages", 0))

    def _get_fraction(self) -> float:
        return float(self._loc("fraction", 0.0))

    def _get_chapter(self) -> str:
        return str(self._loc("chapter", ""))

    def _get_at_start(self) -> bool:
        return bool(self._loc("atStart", False))

    def _get_at_end(self) -> bool:
        return bool(self._loc("atEnd", False))

    def _get_sections(self) -> list[float]:
        return self._sections

    def _get_chapter_index(self) -> int:
        return next((i for i, r in enumerate(self._toc.rows) if r["current"]), -1)

    def _get_bookmarked(self) -> bool:
        return self._bookmark_here > 0

    def _get_search_query(self) -> str:
        return self._search_query

    def _get_search_done(self) -> bool:
        return self._search_done

    def _get_toc(self) -> TocModel:
        return self._toc

    def _get_bookmarks(self) -> BookmarkModel:
        return self._bookmarks

    def _get_search_results(self) -> SearchModel:
        return self._search

    def _get_bridge(self) -> ReaderBridge:
        return self.bridge

    def _get_notes(self) -> NotesController:
        return self.notes

    active: bool = Property(bool, _get_active, notify=changed)  # type: ignore
    bookId: int = Property(int, _get_book_id, notify=changed)  # type: ignore
    title: str = Property(str, _get_title, notify=changed)  # type: ignore
    authors: str = Property(str, _get_authors, notify=changed)  # type: ignore
    format: str = Property(str, _get_format, notify=changed)  # type: ignore
    error: str = Property(str, _get_error, notify=changed)  # type: ignore
    layout: str = Property(str, _get_layout, notify=changed)  # type: ignore
    themeName: str = Property(str, _get_theme_name, notify=changed)  # type: ignore
    theme: dict = Property(dict, _get_theme, notify=changed)  # type: ignore
    fontFamily: str = Property(str, _get_font_family, notify=changed)  # type: ignore
    fontSize: float = Property(float, _get_font_size, notify=changed)  # type: ignore
    lineHeight: float = Property(float, _get_line_height, notify=changed)  # type: ignore
    overrideFonts: bool = Property(bool, _get_override_fonts, notify=changed)  # type: ignore
    columnWidth: int = Property(int, _get_column_width, notify=changed)  # type: ignore
    minColumnWidth: int = Property(int, lambda _: COLUMN_WIDTHS[0], constant=True)  # type: ignore
    maxColumnWidth: int = Property(int, lambda _: COLUMN_WIDTHS[-1], constant=True)  # type: ignore
    minFontSize: float = Property(float, lambda _: FONT_SIZES[0], constant=True)  # type: ignore
    maxFontSize: float = Property(float, lambda _: FONT_SIZES[-1], constant=True)  # type: ignore
    minLineHeight: float = Property(float, lambda _: LINE_HEIGHTS[0], constant=True)  # type: ignore
    maxLineHeight: float = Property(float, lambda _: LINE_HEIGHTS[-1], constant=True)  # type: ignore
    shortcuts: list = Property("QVariantList", _get_shortcuts, constant=True)  # type: ignore
    layoutChoices: list = Property("QVariantList", _get_layout_choices, constant=True)  # type: ignore
    themeChoices: list = Property("QVariantList", _get_theme_choices, constant=True)  # type: ignore
    fontChoices: list = Property("QVariantList", _get_font_choices, constant=True)  # type: ignore
    page: int = Property(int, _get_page, notify=locationChanged)  # type: ignore
    pages: int = Property(int, _get_pages, notify=locationChanged)  # type: ignore
    fraction: float = Property(float, _get_fraction, notify=locationChanged)  # type: ignore
    chapter: str = Property(str, _get_chapter, notify=locationChanged)  # type: ignore
    atStart: bool = Property(bool, _get_at_start, notify=locationChanged)  # type: ignore
    atEnd: bool = Property(bool, _get_at_end, notify=locationChanged)  # type: ignore
    bookmarked: bool = Property(bool, _get_bookmarked, notify=locationChanged)  # type: ignore
    chapterIndex: int = Property(int, _get_chapter_index, notify=locationChanged)  # type: ignore
    sections: list = Property("QVariantList", _get_sections, notify=changed)  # type: ignore
    searchQuery: str = Property(str, _get_search_query, notify=searchChanged)  # type: ignore
    searchDone: bool = Property(bool, _get_search_done, notify=searchChanged)  # type: ignore
    toc: TocModel = Property(QObject, _get_toc, constant=True)  # type: ignore
    bookmarks: BookmarkModel = Property(QObject, _get_bookmarks, constant=True)  # type: ignore
    searchResults: SearchModel = Property(QObject, _get_search_results, constant=True)  # type: ignore
    channel: ReaderBridge = Property(QObject, _get_bridge, constant=True)  # type: ignore
    notesController: NotesController = Property(QObject, _get_notes, constant=True)  # type: ignore

    # -- opening and closing -------------------------------------------------------------

    @Slot(int, result=bool)
    def openBook(self, book_id: int) -> bool:
        """Open a book file. Returns False (and sets `error`) if it cannot be opened."""
        if self._book is not None:
            self.close()
        rows = self.db.query(
            """
            SELECT b.id, b.title, b.authors, b.format, b.rel_path, b.identifier,
                   l.root_path, l.status
              FROM books b JOIN libraries l ON l.id = b.library_id
             WHERE b.id = ?
            """,
            (book_id,),
        )
        if not rows:
            return False
        r = rows[0]
        path = os.path.join(r["root_path"], r["rel_path"])
        state = self.reading.state(book_id)
        self._book = {
            "id": r["id"],
            "title": r["title"] or os.path.basename(path),
            "authors": (r["authors"] or "").replace(" & ", ", "),
            "format": r["format"],
            "identifier": r["identifier"] or "",
            "path": path,
            "source": book_url(book_id, path),
            "position": state.position if state else None,
            "fraction": state.fraction if state else 0.0,
        }
        self._error = "" if os.path.isfile(path) else MISSING_FILE
        self._location = {
            "fraction": self._book["fraction"],
            "position": self._book["position"],
        }
        self._sections = []
        self._toc.set_rows([])
        self._search.set_rows([])
        self._search_query = ""
        self._search_done = True
        self._bookmark_here = 0
        self._dirty = False
        self._remote = None
        if self.handler is not None:
            self.handler.allow_book(book_id, path)
        if not self._error:
            self.reading.mark_opened(book_id)
        self._reload_bookmarks()
        self.notes.load()
        self.changed.emit()
        self.locationChanged.emit()
        self.searchChanged.emit()
        if self._page_is_ready:
            self._send_book()
        return not self._error

    @Slot()
    def close(self) -> None:
        if self._book is None:
            return
        self._save_timer.stop()
        self._save()
        self._push(force=True)
        self.notes.flush()
        book_id = int(self._book["id"])
        self._remote = None
        if self.handler is not None:
            self.handler.forget_book(book_id)
        self._book = None
        self._location = {}
        self._error = ""
        self._page_is_ready = False
        self._toc.set_rows([])
        self._bookmarks.set_rows([])
        self._search.set_rows([])
        self.notes.clear()
        self.changed.emit()
        self.locationChanged.emit()
        self.closed.emit(book_id)

    @Slot()
    def pageUnloaded(self) -> None:
        """The web page went away (its view was destroyed); a new one must say ready."""
        self._page_is_ready = False

    # -- navigation ----------------------------------------------------------------------

    @Slot()
    def next(self) -> None:
        self.bridge.send("next")

    @Slot()
    def prev(self) -> None:
        self.bridge.send("prev")

    @Slot(int)
    def goToPage(self, page: int) -> None:
        self.bridge.send("goToPage", {"page": page})

    @Slot(float)
    def goToFraction(self, fraction: float) -> None:
        self.bridge.send("goToFraction", {"fraction": min(max(fraction, 0.0), 1.0)})

    @Slot(str)
    def goTo(self, target: str) -> None:
        if target:
            self.bridge.send("goTo", {"target": target})

    @Slot()
    def focusPage(self) -> None:
        self.bridge.send("focus")

    # -- bookmarks -----------------------------------------------------------------------

    @Slot()
    def toggleBookmark(self) -> None:
        if self._book is None:
            return
        if self._bookmark_here:
            self.removeBookmark(self._bookmark_here)
            return
        position = self._loc("start", "") or self._loc("position", "")
        if not position:
            return
        label = bookmark_label(self._get_chapter(), self._get_page())
        self._bookmark_here = self.reading.add_bookmark(
            int(self._book["id"]), position, self._get_fraction(), label
        )
        self._reload_bookmarks()
        self.locationChanged.emit()

    @Slot(int)
    def removeBookmark(self, bookmark_id: int) -> None:
        self.reading.remove_bookmark(bookmark_id)
        if self._bookmark_here == bookmark_id:
            self._bookmark_here = 0
        self._reload_bookmarks()
        self.locationChanged.emit()

    @Slot(int)
    def goToBookmark(self, bookmark_id: int) -> None:
        row = next((r for r in self._bookmarks.rows if r["bookmarkId"] == bookmark_id), None)
        if row is None:
            return
        self.goTo(row["position"])

    def _reload_bookmarks(self) -> None:
        if self._book is None:
            self._bookmarks.set_rows([])
            return
        marks = self.reading.bookmarks(int(self._book["id"]))
        self._bookmarks.set_rows(
            {
                "bookmarkId": b.id,
                "label": b.label,
                "fraction": b.fraction,
                "percent": f"{round(b.fraction * 100)}%",
                "position": b.position,
            }
            for b in marks
        )
        if self._page_is_ready:
            self.bridge.send(
                "bookmarks", {"items": [{"id": b.id, "cfi": b.position} for b in marks]}
            )
        self.bookmarksChanged.emit()

    # -- search --------------------------------------------------------------------------

    @Slot(str)
    def search(self, query: str) -> None:
        self._search_query = query.strip()
        self._search.set_rows([])
        self._search_done = not self._search_query
        self.searchChanged.emit()
        self.bridge.send("search", {"query": self._search_query})

    @Slot()
    def clearSearch(self) -> None:
        self._search_query = ""
        self._search_done = True
        self._search.set_rows([])
        self.searchChanged.emit()
        self.bridge.send("clearSearch")

    # -- settings ------------------------------------------------------------------------

    @Slot(str)
    def setLayout(self, layout: str) -> None:
        if layout not in dict(LAYOUTS) or layout == self._layout:
            return
        self._layout = layout
        self.db.set_setting("reader.layout", layout)
        self.bridge.send("layout", {"mode": layout})
        self.changed.emit()

    def follow_appearance(self, mode: str, colors: dict[str, str]) -> None:
        """The interface's mode or accent changed: recolour the page's surroundings, and
        follow the mode with the paper unless the user picked one."""
        self._chrome = {
            "window": colors["bgWindow"],
            "chrome": colors["textMuted"],
            "accent": colors["accent"],
        }
        if self.db.get_setting("reader.theme") not in THEMES:
            self._theme = READER_THEMES.get(mode, "paper")
        if self._page_is_ready:
            self.bridge.send("theme", self._page_theme())
        self.changed.emit()

    @Slot(str)
    def setTheme(self, name: str) -> None:
        if name not in THEMES:
            return
        # Saved even when it is already showing (the mode's default), so it stays put.
        self.db.set_setting("reader.theme", name)
        if name == self._theme:
            return
        self._theme = name
        self.bridge.send("theme", self._page_theme())
        self.changed.emit()

    @Slot(str)
    def setFontFamily(self, family: str) -> None:
        if family in dict(FONT_CHOICES):
            self._set_font("family", family)

    @Slot(float)
    def setFontSize(self, size: float) -> None:
        self._set_font("size", round(min(max(size, FONT_SIZES[0]), FONT_SIZES[-1]), 2))

    @Slot(int)
    def stepFontSize(self, direction: int) -> None:
        self.setFontSize(step(FONT_SIZES, self._get_font_size(), direction))

    @Slot()
    def resetFontSize(self) -> None:
        self.setFontSize(DEFAULT_FONT["size"])

    @Slot(float)
    def setLineHeight(self, value: float) -> None:
        self._set_font("lineHeight", round(min(max(value, LINE_HEIGHTS[0]), LINE_HEIGHTS[-1]), 2))

    @Slot(int)
    def stepLineHeight(self, direction: int) -> None:
        self.setLineHeight(step(LINE_HEIGHTS, self._get_line_height(), direction))

    @Slot(float)
    def setColumnWidth(self, width: float) -> None:
        self._set_font("width", round(min(max(width, COLUMN_WIDTHS[0]), COLUMN_WIDTHS[-1])))

    @Slot(int)
    def stepColumnWidth(self, direction: int) -> None:
        self.setColumnWidth(step(COLUMN_WIDTHS, self._font["width"], direction))

    @Slot(bool)
    def setOverrideFonts(self, on: bool) -> None:
        self._set_font("override", bool(on))

    def _set_font(self, key: str, value: Any) -> None:
        if self._font[key] == value:
            return
        self._font[key] = value
        stored = ("true" if value else "false") if isinstance(value, bool) else str(value)
        self.db.set_setting(f"reader.font.{key}", stored)
        self.bridge.send("font", self._page_font())
        self.changed.emit()

    # -- from the web page ---------------------------------------------------------------

    def _page_ready(self) -> None:
        self._page_is_ready = True
        self.bridge.send("theme", self._page_theme())
        self.bridge.send("font", self._page_font())
        self.bridge.send("layout", {"mode": self._layout})
        self.bridge.send("keys", {"items": list(page_keys())})
        if self._book is not None:
            self._send_book()

    def _send_book(self) -> None:
        assert self._book is not None
        if self._error:
            return
        marks = [{"id": r["bookmarkId"], "cfi": r["position"]} for r in self._bookmarks.rows]
        self.bridge.send("bookmarks", {"items": marks})
        self.bridge.send(
            "open",
            {
                "url": self._book["source"],
                "position": self._book["position"],
                "fraction": self._book["fraction"],
                "title": self._book["title"],
            },
        )
        self.notes._send()

    def _web_opened(self, data: dict[str, Any]) -> None:
        if self._book is None:
            return
        toc = data.get("toc") or []
        self._toc.set_rows(
            {
                "label": str(item.get("label", "")),
                "href": str(item.get("href", "")),
                "depth": int(item.get("depth", 0)),
                "current": False,
            }
            for item in toc
            if isinstance(item, dict)
        )
        sections = data.get("sections") or []
        self._sections = [float(x) for x in sections if isinstance(x, (int, float)) and 0 < x < 1]
        self.changed.emit()
        self.notes.syncNow()
        if self.sync is not None:
            book_id = int(self._book["id"])
            self.sync.pull(self._book["path"], lambda p: self._remote_progress(book_id, p))

    def _web_relocated(self, data: dict[str, Any]) -> None:
        if self._book is None:
            return
        position = str(data.get("cfi") or "")
        self._location = {
            "page": int(data.get("page") or 0),
            "pages": int(data.get("pages") or 0),
            "fraction": float(data.get("fraction") or 0),
            "chapter": str(data.get("chapter") or ""),
            "chapterHref": str(data.get("chapterHref") or ""),
            "position": position,
            "start": str(data.get("start") or ""),
            "atStart": bool(data.get("atStart")),
            "atEnd": bool(data.get("atEnd")),
            "xpointer": str(data.get("xpointer") or ""),
        }
        self._bookmark_here = int(data.get("bookmark") or 0)
        href = self._location["chapterHref"]
        if href and any(r["href"] == href for r in self._toc.rows):
            self._toc.set_rows({**r, "current": r["href"] == href} for r in self._toc.rows)
        self._changed_position()

    def _web_searched(self, data: dict[str, Any]) -> None:
        if data.get("query", "") != self._search_query:
            return
        self._search.set_rows(
            {
                "target": str(r.get("cfi", "")),
                "pre": str(r.get("pre", "")),
                "match": str(r.get("match", "")),
                "post": str(r.get("post", "")),
            }
            for r in data.get("results") or []
            if isinstance(r, dict)
        )
        self._search_done = bool(data.get("done"))
        self.searchChanged.emit()

    def _set_error(self, message: str) -> None:
        log.warning("reader: %s", message)
        self._error = message or "The book could not be opened."
        self.changed.emit()

    # -- saving --------------------------------------------------------------------------

    def _changed_position(self) -> None:
        self._dirty = True
        self._save_timer.start()
        self.locationChanged.emit()

    def _save(self) -> None:
        if self._book is None or not self._dirty:
            return
        position = self._loc("position", None) or None
        self.reading.save(int(self._book["id"]), position, self._get_fraction())
        self._book["position"] = position
        self._book["fraction"] = self._get_fraction()
        self._dirty = False
        self.progressSaved.emit(int(self._book["id"]))
        self._push()

    # -- KOReader sync ---------------------------------------------------------------------

    def _push(self, force: bool = False) -> None:
        if self.sync is None or self._book is None or self._error:
            return
        if self._book["format"] not in XPOINTER_FORMATS:
            return  # KOReader couldn't place it; these sync by percentage, pull only
        self.sync.push(
            self._book["path"], self._loc("xpointer", ""), self._get_fraction(), force=force
        )

    def save_now(self) -> None:
        """Save and push the open book's place (Avid is quitting)."""
        if self._book is not None:
            self._save_timer.stop()
            self._save()
            self._push(force=True)
            self.notes.flush()

    def _remote_progress(self, book_id: int, progress: Progress) -> None:
        if self._book is None or int(self._book["id"]) != book_id:
            return
        pages = int(self._loc("pages", 0))
        near = 1.5 / pages if pages else 0.005
        if abs(progress.percentage - self._get_fraction()) < near:
            return
        self._remote_token += 1
        self._remote = {
            "device": progress.device or "another device",
            "fraction": progress.percentage,
            "target": "",
            "token": self._remote_token,
        }
        if self._book["format"] in XPOINTER_FORMATS and progress.progress.startswith("/body/"):
            self.bridge.send(
                "resolveXPointer", {"xpointer": progress.progress, "id": self._remote_token}
            )
        self.remoteChanged.emit()

    def _web_resolved(self, data: dict[str, Any]) -> None:
        if self._remote is None or data.get("id") != self._remote["token"]:
            return
        self._remote["target"] = str(data.get("cfi") or "")

    # -- for notes -----------------------------------------------------------------------

    def here(self) -> str:
        """The start of the page being read, as a CFI."""
        return str(self._loc("start", "") or self._loc("position", "") or "")

    def here_xpointer(self) -> str:
        return str(self._loc("xpointer", "") or "")

    def book_info(self) -> dict[str, Any] | None:
        if self._book is None or self._error:
            return None
        b = self._book
        return {
            "id": int(b["id"]),
            "path": b["path"],
            "title": b["title"],
            "authors": b["authors"],
            "identifier": b["identifier"],
        }

    def _get_has_remote(self) -> bool:
        return self._remote is not None

    def _get_remote_device(self) -> str:
        return self._remote["device"] if self._remote else ""

    def _get_remote_percent(self) -> int:
        return round(self._remote["fraction"] * 100) if self._remote else 0

    hasRemote: bool = Property(bool, _get_has_remote, notify=remoteChanged)  # type: ignore
    remoteDevice: str = Property(str, _get_remote_device, notify=remoteChanged)  # type: ignore
    remotePercent: int = Property(int, _get_remote_percent, notify=remoteChanged)  # type: ignore

    @Slot()
    def goToRemote(self) -> None:
        if self._remote is None:
            return
        target, fraction = self._remote["target"], self._remote["fraction"]
        self._remote = None
        self.remoteChanged.emit()
        if target:
            self.bridge.send("goTo", {"target": target})
        else:
            self.bridge.send("goToFraction", {"fraction": fraction})

    @Slot()
    def dismissRemote(self) -> None:
        self._remote = None
        self.remoteChanged.emit()
