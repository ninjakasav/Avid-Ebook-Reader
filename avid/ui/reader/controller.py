"""The open book: opening and closing it, its place and contents, and saving progress.

Books open in ``WebReaderPage.qml``'s WebEngineView, which loads ``avid/web/reader.html``
(foliate-js). Progress is written a second after the reader settles on a page, and again
on close.
"""

from __future__ import annotations

import logging
import os
from typing import Any

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from avid.core.db import Database
from avid.core.kosync import Progress
from avid.core.libraries import LibraryStore
from avid.core.reading import ReadingStore
from avid.ui.koreader import XPOINTER_FORMATS, KoreaderSyncController
from avid.ui.models import DictListModel
from avid.ui.notes import NotesController
from avid.ui.notesync import NoteSyncController
from avid.ui.reader.book import Location, OpenBook
from avid.ui.reader.bookmarks import Bookmarks
from avid.ui.reader.page import Contents, ReaderBridge, ReaderPage
from avid.ui.reader.remote import RemotePlace
from avid.ui.reader.search import BookSearch
from avid.ui.reader.settings import ReaderSettings
from avid.ui.shortcuts import page_keys, reader_shortcuts
from avid.ui.web import AvidSchemeHandler, book_url

log = logging.getLogger(__name__)

SAVE_DELAY_MS = 1000
MISSING_FILE = "The book's file is missing. Is its library's folder available?"


class TocModel(DictListModel):
    ROLES = ("label", "href", "depth", "current")


class ReaderController(QObject):
    changed = Signal()  # the open book
    locationChanged = Signal()
    actionRequested = Signal(str)  # an action from shortcuts.py, or selectionMenu
    closed = Signal(int)  # book id
    progressSaved = Signal(int)

    def __init__(
        self,
        db: Database,
        koreader: KoreaderSyncController | None = None,
        notesync: NoteSyncController | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.library = LibraryStore(db)
        self.reading = ReadingStore(db)
        self.koreader = koreader
        self.handler: AvidSchemeHandler | None = None  # set once Qt WebEngine is running
        self.web = ReaderPage(self)
        self.book: OpenBook | None = None
        self.location = Location()
        self._toc = TocModel(self)
        self._sections: list[float] = []
        self._settings = ReaderSettings(db, self.web, self)
        self._bookmarks = Bookmarks(self.reading, self.web, self)
        self._search = BookSearch(self.web, self)
        self._remote = RemotePlace(self.web, self)
        self.notes = NotesController(db, self, self.web, notesync, self)
        self._dirty = False
        self._save_timer = QTimer(self, singleShot=True, interval=SAVE_DELAY_MS)
        self._save_timer.timeout.connect(self._save)
        self.web.becameReady.connect(self._page_ready)
        self.web.opened.connect(self._opened)
        self.web.relocated.connect(self._relocated)
        self.web.failed.connect(self._failed)
        self.web.keyPressed.connect(self._key)

    # -- for QML ---------------------------------------------------------------------------

    @property
    def bridge(self) -> ReaderBridge:
        return self.web.bridge

    def _get_title(self) -> str:
        return self.book.info.title if self.book else ""

    def _get_chapter_index(self) -> int:
        return next((i for i, r in enumerate(self._toc.rows) if r["current"]), -1)

    def _get_shortcuts(self) -> list[dict[str, Any]]:
        return [{"action": a, "sequences": keys} for a, keys in reader_shortcuts()]

    active: bool = Property(bool, lambda self: self.book is not None, notify=changed)  # type: ignore
    bookId: int = Property(int, lambda self: self.book.id if self.book else -1, notify=changed)  # type: ignore
    title: str = Property(str, _get_title, notify=changed)  # type: ignore
    error: str = Property(str, lambda self: self.book.error if self.book else "", notify=changed)  # type: ignore
    sections: list = Property("QVariantList", lambda self: self._sections, notify=changed)  # type: ignore
    toc: TocModel = Property(QObject, lambda self: self._toc, constant=True)  # type: ignore

    page: int = Property(int, lambda self: self.location.page, notify=locationChanged)  # type: ignore
    pages: int = Property(int, lambda self: self.location.pages, notify=locationChanged)  # type: ignore
    fraction: float = Property(float, lambda self: self.location.fraction, notify=locationChanged)  # type: ignore
    chapter: str = Property(str, lambda self: self.location.chapter, notify=locationChanged)  # type: ignore
    chapterIndex: int = Property(int, _get_chapter_index, notify=locationChanged)  # type: ignore

    settings: ReaderSettings = Property(QObject, lambda self: self._settings, constant=True)  # type: ignore
    bookmarks: Bookmarks = Property(QObject, lambda self: self._bookmarks, constant=True)  # type: ignore
    search: BookSearch = Property(QObject, lambda self: self._search, constant=True)  # type: ignore
    remote: RemotePlace = Property(QObject, lambda self: self._remote, constant=True)  # type: ignore
    notesController: NotesController = Property(QObject, lambda self: self.notes, constant=True)  # type: ignore
    shortcuts: list = Property("QVariantList", _get_shortcuts, constant=True)  # type: ignore
    channel: ReaderBridge = Property(QObject, lambda self: self.bridge, constant=True)  # type: ignore

    # -- opening and closing ---------------------------------------------------------------

    @Slot(int, result=bool)
    def openBook(self, book_id: int) -> bool:
        """Open a book file. Returns False (and sets `error`) if it cannot be opened."""
        self.close()
        info = self.library.book_info(book_id)
        if info is None:
            return False
        state = self.reading.state(book_id)
        self.book = book = OpenBook(
            info=info,
            source=book_url(book_id, info.path),
            position=state.position if state else None,
            fraction=state.fraction if state else 0.0,
            error="" if os.path.isfile(info.path) else MISSING_FILE,
        )
        self.location = Location(position=book.position or "", fraction=book.fraction)
        self._dirty = False
        if self.handler is not None:
            self.handler.allow_book(book_id, info.path)
        if not book.error:
            self.reading.mark_opened(book_id)
        self._bookmarks.open(book_id, self.location)
        self._search.reset()
        self.notes.load()
        self.changed.emit()
        self.locationChanged.emit()
        if self.web.ready:
            self._send_book(book)
        return not book.error

    @Slot(int, result=bool)
    def openNotes(self, book_id: int) -> bool:
        """Open a book with its notes sidebar showing."""
        self.close()
        self.notes.setOpen(True)
        return self.openBook(book_id)

    @Slot()
    def close(self) -> None:
        book = self.book
        if book is None:
            return
        self.save_now()
        if self.handler is not None:
            self.handler.forget_book(book.id)
        self.book = None
        self.location = Location()
        self.web.ready = False
        self._toc.set_rows([])
        self._sections = []
        self._bookmarks.close()
        self._search.reset()
        self._remote.dismiss()
        self.notes.clear()
        self.changed.emit()
        self.locationChanged.emit()
        self.closed.emit(book.id)

    @Slot()
    def pageUnloaded(self) -> None:
        """The web page went away (its view was destroyed); a new one must say ready."""
        self.web.ready = False

    # -- navigation ------------------------------------------------------------------------

    @Slot()
    def next(self) -> None:
        self.web.send("next")

    @Slot()
    def prev(self) -> None:
        self.web.send("prev")

    @Slot(int)
    def goToPage(self, page: int) -> None:
        self.web.send("goToPage", {"page": page})

    @Slot(float)
    def goToFraction(self, fraction: float) -> None:
        self.web.send("goToFraction", {"fraction": min(max(fraction, 0.0), 1.0)})

    @Slot(str)
    def goTo(self, target: str) -> None:
        if target:
            self.web.send("goTo", {"target": target})

    @Slot()
    def focusPage(self) -> None:
        self.web.send("focus")

    # -- from the web page -----------------------------------------------------------------

    def _page_ready(self) -> None:
        self._settings.send()
        self.web.send("keys", {"items": list(page_keys())})
        if self.book is not None:
            self._send_book(self.book)

    def _send_book(self, book: OpenBook) -> None:
        if book.error:
            return
        self._bookmarks.send()
        self.web.send(
            "open",
            {
                "url": book.source,
                "position": book.position,
                "fraction": book.fraction,
                "title": book.info.title,
            },
        )
        self.notes.send()

    def _opened(self, contents: Contents) -> None:
        book = self.book
        if book is None:
            return
        self._toc.set_rows({**entry, "current": False} for entry in contents.toc)
        self._sections = contents.sections
        self.changed.emit()
        self.notes.sync_automatically()
        if self.koreader is not None:
            self.koreader.pull(book.info.path, lambda p: self._remote_progress(book.id, p))

    def _relocated(self, location: Location) -> None:
        if self.book is None:
            return
        self.location = location
        href = location.chapter_href
        if href and any(r["href"] == href for r in self._toc.rows):
            self._toc.set_rows({**r, "current": r["href"] == href} for r in self._toc.rows)
        self._bookmarks.moved(location)
        self._dirty = True
        self._save_timer.start()
        self.locationChanged.emit()

    def _failed(self, message: str) -> None:
        log.warning("reader: %s", message)
        if self.book is not None:
            self.book.error = message or "The book could not be opened."
            self.changed.emit()

    def _key(self, combo: str) -> None:
        """A shortcut ("ctrl+b", see shortcuts.py), or a selection-menu key: h, n, tab."""
        if combo in ("h", "n"):
            self.notes.key(combo)
            return
        action = "selectionMenu" if combo == "tab" else page_keys().get(combo)
        if action:
            self.actionRequested.emit(action)

    # -- saving and KOReader sync ----------------------------------------------------------

    def save_now(self) -> None:
        """Save and push the open book's place (it is closing, or Avid is quitting)."""
        if self.book is not None:
            self._save_timer.stop()
            self._save()
            self._push(force=True)
            self.notes.flush()

    def _save(self) -> None:
        book = self.book
        if book is None or not self._dirty:
            return
        book.position = self.location.position or None
        book.fraction = self.location.fraction
        self.reading.save(book.id, book.position, book.fraction)
        self._dirty = False
        self.progressSaved.emit(book.id)
        self._push()

    def _push(self, force: bool = False) -> None:
        book = self.book
        if self.koreader is None or book is None or book.error:
            return
        if book.info.format not in XPOINTER_FORMATS:
            return  # KOReader couldn't place it; these sync by percentage, pull only
        at = self.location
        self.koreader.push(book.info.path, at.xpointer, at.fraction, force=force)

    def _remote_progress(self, book_id: int, progress: Progress) -> None:
        if self.book is not None and self.book.id == book_id:
            xpointers = self.book.info.format in XPOINTER_FORMATS
            self._remote.offer(progress, self.location, xpointers=xpointers)
