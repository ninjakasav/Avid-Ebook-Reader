"""Highlights and notes for the open book: the sidebar's list, the selection menu, and
when to sync.

The page reports a text selection (``selected``) and clicks on a highlight
(``annotationClicked``); QML shows the selection menu from :attr:`NotesController.menu`.
Every change is saved at once and synced a few seconds after the edits stop, and again
when the book closes.
"""

from __future__ import annotations

import time
from dataclasses import asdict
from typing import Any

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot
from PySide6.QtGui import QGuiApplication

from avid.core.annotations import COLORS, Annotation, AnnotationStore, new_uid
from avid.core.db import Database
from avid.ui.models import DictListModel
from avid.ui.notesync import NoteSyncController
from avid.ui.reader.book import CurrentBook
from avid.ui.reader.page import ReaderPage, Spot
from avid.ui.settings import AppSettings

SYNC_DELAY_MS = 4000
FILTERS = ("all", "highlight", "note")


class AnnotationModel(DictListModel):
    ROLES = (
        "uid",
        "kind",
        "quote",
        "body",
        "color",
        "chapter",
        "page",
        "placed",
        "section",  # the chapter heading to show above this entry, or ""
    )


def _matches(a: Annotation, words: list[str]) -> bool:
    text = f"{a.quote} {a.body} {a.chapter}".casefold()
    return all(w in text for w in words)


# Each highlight colour for light paper, where it is multiplied into the page, and for
# dark paper, where it is laid over it. The interface shows the first.
HIGHLIGHTS = {
    "yellow": ("#E8C34A", "#C9A53A"),
    "green": ("#7FBF6A", "#5E9A4E"),
    "blue": ("#6FA8DC", "#4F86BC"),
    "pink": ("#E08AB0", "#B8668C"),
}


def _swatches() -> dict[str, str]:
    return {name: light for name, (light, _dark) in HIGHLIGHTS.items()}


class NotesController(QObject):
    changed = Signal()  # the list, counts, filter or query
    menuChanged = Signal()
    syncChanged = Signal()
    editedHere = Signal()  # an annotation was made, changed or deleted by the reader
    editRequested = Signal(str)  # open this entry's editor in the sidebar

    def __init__(
        self,
        db: Database,
        reader: CurrentBook,
        web: ReaderPage,
        sync: NoteSyncController | None,
        parent: QObject,
    ) -> None:
        super().__init__(parent)
        self._saved = AppSettings(db)
        self.reader = reader
        self.web = web
        self.store = AnnotationStore(db)
        self.sync = sync
        self._model = AnnotationModel(self)
        self._all: list[Annotation] = []
        self._filter = "all"
        self._query = ""
        self._open = self._saved.notes_open
        self._color = self._saved.highlight_color
        self._menu: dict[str, Any] = {}
        self._sync_state = ""
        self._sync_message = ""
        self._synced_at = 0.0
        self._sync_timer = QTimer(self, singleShot=True, interval=SYNC_DELAY_MS)
        self._sync_timer.timeout.connect(self.sync_automatically)
        web.selected.connect(self._selected)
        web.annotationClicked.connect(self._clicked)
        if sync is not None:
            sync.bookStatus.connect(self._status)
            sync.bookChanged.connect(self._book_changed)
            sync.changed.connect(self.syncChanged)

    # -- properties ------------------------------------------------------------------------

    def _get_open(self) -> bool:
        return self._open

    def _count(self, kind: str) -> int:
        return sum(1 for a in self._all if a.kind == kind)

    def _get_sync_text(self) -> str:
        if self.sync is None or not self.sync.connected:
            return ""
        label = self.sync.serviceLabel
        if self._sync_state == "busy":
            return f"Syncing with {label}…"
        if self._sync_state == "offline":
            return f"Can't reach {label} — will sync later"
        if self._sync_state == "error":
            return self._sync_message
        if self._sync_state == "ok":
            return (
                f"Synced with {label} · {time.strftime('%H:%M', time.localtime(self._synced_at))}"
            )
        return f"Not synced with {label} yet"

    model = Property(QObject, lambda self: self._model, constant=True)
    count = Property(int, lambda self: len(self._all), notify=changed)
    highlightCount = Property(int, lambda self: self._count("highlight"), notify=changed)
    noteCount = Property(int, lambda self: self._count("note"), notify=changed)
    filter = Property(str, lambda self: self._filter, notify=changed)
    query = Property(str, lambda self: self._query, notify=changed)
    open = Property(bool, _get_open, notify=changed)
    menu = Property("QVariantMap", lambda self: dict(self._menu), notify=menuChanged)  # type: ignore
    syncState = Property(str, lambda self: self._sync_state, notify=syncChanged)
    syncText = Property(str, _get_sync_text, notify=syncChanged)
    colors = Property("QVariantList", lambda self: list(COLORS), constant=True)  # type: ignore
    swatches = Property("QVariantMap", lambda self: _swatches(), constant=True)  # type: ignore

    # -- the list --------------------------------------------------------------------------

    def load(self) -> None:
        """Read the open book's annotations (a book opened or a sync changed them)."""
        book = self.reader.book
        self._all = self.store.list(book.id) if book else []
        self._refresh()
        self.send()

    def clear(self) -> None:
        self._sync_timer.stop()
        self._all = []
        self._menu = {}
        self._sync_state = ""
        self._refresh()
        self.menuChanged.emit()
        self.syncChanged.emit()

    def _refresh(self) -> None:
        words = self._query.casefold().split()
        shown = [
            a
            for a in self._all
            if (self._filter == "all" or a.kind == self._filter) and _matches(a, words)
        ]
        rows = []
        last = None
        for a in shown:
            group = a.chapter if a.cfi else "\x00unplaced"
            section = ""
            if group != last:
                section = (a.chapter or "This book") if a.cfi else "Not placed"
                last = group
            rows.append(
                {
                    "uid": a.uid,
                    "kind": a.kind,
                    "quote": a.quote,
                    "body": a.body,
                    "color": a.color,
                    "chapter": a.chapter,
                    "page": a.page,
                    "placed": bool(a.cfi),
                    "section": section,
                }
            )
        self._model.set_rows(rows)
        self.changed.emit()

    def send(self) -> None:
        """Draw the highlights in the page."""
        if not self.web.ready:
            return  # the page gets them right after the book
        items = [
            {"cfi": a.cfi, "color": a.color} for a in self._all if a.kind == "highlight" and a.cfi
        ]
        self.web.send("annotations", {"items": items})

    def _edited(self) -> None:
        self.received()
        self.editedHere.emit()

    def received(self) -> None:
        """The book's annotations have changed: show them, and sync its note soon."""
        self.load()
        if self.sync is not None and self.sync.active:
            self._sync_timer.start()

    @Slot(str, result=int)
    def indexOf(self, uid: str) -> int:
        return next((i for i, r in enumerate(self._model.rows) if r["uid"] == uid), -1)

    @Slot(str)
    def setFilter(self, value: str) -> None:
        if value in FILTERS and value != self._filter:
            self._filter = value
            self._refresh()

    @Slot(str)
    def setQuery(self, value: str) -> None:
        if value != self._query:
            self._query = value
            self._refresh()

    @Slot(bool)
    def setOpen(self, on: bool) -> None:
        if on != self._open:
            self._open = on
            self._saved.notes_open = on
            self.changed.emit()
            if on:
                self.sync_automatically()

    @Slot()
    def toggleOpen(self) -> None:
        self.setOpen(not self._open)

    # -- from the page ---------------------------------------------------------------------

    def _selected(self, spot: Spot) -> None:
        if spot.cfi:
            self._show_menu("selection", spot, spot.text)
        elif self._menu:
            self._menu = {}
            self.menuChanged.emit()

    def _clicked(self, spot: Spot) -> None:
        found = next((a for a in self._all if a.cfi == spot.cfi), None)
        if found is not None:
            self._show_menu("highlight", spot, found.quote, found.uid, found.color)

    def _show_menu(self, kind: str, spot: Spot, text: str, uid: str = "", color: str = "") -> None:
        self._menu = {**asdict(spot), "kind": kind, "text": text, "uid": uid, "color": color}
        self.menuChanged.emit()

    @Slot()
    def dismissMenu(self) -> None:
        if self._menu:
            self._menu = {}
            self.menuChanged.emit()
            self.web.send("clearSelection")

    # -- changes ---------------------------------------------------------------------------

    def _add(self, **fields: Any) -> str:
        """Save a new annotation on the page being read. Returns its uid."""
        book, at = self.reader.book, self.reader.location
        if book is None:
            return ""
        place = {"chapter": at.chapter, "page": at.page, "fraction": at.fraction}
        annotation = Annotation(uid=new_uid(), **place, **fields)
        self.store.add(book.id, annotation)
        return annotation.uid

    @Slot(str, result=str)
    def highlight(self, color: str) -> str:
        """Highlight the selection in this colour, or recolour the clicked highlight.
        Returns the highlight's uid."""
        menu = self._menu
        if not menu or color not in COLORS:
            return ""
        self._use_color(color)
        if menu.get("uid"):
            self.store.update(menu["uid"], color=color)
            uid = menu["uid"]
        else:
            uid = self._add(
                kind="highlight",
                cfi=menu["cfi"],
                quote=menu["text"],
                color=color,
                xpointer=menu["xpointer"],
                xpointer_end=menu["xpointer_end"],
            )
        self.dismissMenu()
        self._edited()
        return uid

    def _use_color(self, color: str) -> None:
        if color != self._color:
            self._color = color
            self._saved.highlight_color = color

    def key(self, name: str) -> None:
        """H or N in the page while the selection menu is open."""
        kind = self._menu.get("kind")
        if name == "h" and kind == "selection":
            self.highlight(self._color)
        elif name == "n" and kind:
            self.noteOnMenu()

    @Slot()
    def noteOnMenu(self) -> None:
        """Note: on a selection, highlight it and open its note; on a highlight, open its
        note."""
        uid = self._menu.get("uid") or self.highlight(self._color)
        self.dismissMenu()
        if uid:
            self.setFilter("all")
            self.setQuery("")
            self.setOpen(True)
            self.editRequested.emit(uid)

    @Slot()
    def copyMenu(self) -> None:
        text = self._menu.get("text", "")
        if text:
            QGuiApplication.clipboard().setText(text)
        self.dismissMenu()

    @Slot()
    def removeMenu(self) -> None:
        uid = self._menu.get("uid", "")
        self.dismissMenu()
        if uid:
            self.remove(uid)

    @Slot(str, result=str)
    def addNote(self, body: str) -> str:
        """A note on the page being read."""
        body = body.strip()
        if not body:
            return ""
        at = self.reader.location
        uid = self._add(kind="note", cfi=at.here, body=body, xpointer=at.xpointer)
        if uid:
            self._edited()
        return uid

    @Slot(str, str)
    def setBody(self, uid: str, body: str) -> None:
        current = next((a for a in self._all if a.uid == uid), None)
        if current is None:
            return
        if current.kind == "note" and not body.strip():
            self.remove(uid)  # a note emptied is a note deleted
            return
        self.store.update(uid, body=body.strip())
        self._edited()

    @Slot(str, str)
    def setColor(self, uid: str, color: str) -> None:
        if color in COLORS:
            self.store.update(uid, color=color)
            self._edited()

    @Slot(str)
    def remove(self, uid: str) -> None:
        self.store.delete(uid)
        self._edited()

    @Slot(str)
    def goTo(self, uid: str) -> None:
        found = next((a for a in self._all if a.uid == uid), None)
        if found is not None and found.cfi:
            self.web.send("goTo", {"target": found.cfi, "flash": True})

    # -- sync ------------------------------------------------------------------------------

    def sync_automatically(self) -> None:
        """Sync unasked (a book or the sidebar opened, or an edit settled), unless
        "Sync automatically" is off."""
        self._sync_timer.stop()
        if self.sync is not None and self.sync.active:
            self.syncNow()

    @Slot()
    def syncNow(self) -> None:
        """Sync because the reader asked to, whatever "Sync automatically" says."""
        self._sync_timer.stop()
        book = self.reader.book
        if self.sync is not None and book is not None and not book.error:
            self.sync.sync(book.info)

    def flush(self) -> None:
        """The book is closing or Avid is quitting: send pending edits now."""
        if self._sync_timer.isActive():
            self.sync_automatically()

    def _status(self, book_id: int, state: str, message: str) -> None:
        if not self._is_open(book_id):
            return
        self._sync_state = state
        self._sync_message = message
        if state == "ok":
            self._synced_at = time.time()
        self.syncChanged.emit()

    def _book_changed(self, book_id: int) -> None:
        if self._is_open(book_id):
            self.load()

    def _is_open(self, book_id: int) -> bool:
        book = self.reader.book
        return book is not None and book.id == book_id
