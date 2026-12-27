"""Highlights and notes for the open book: the sidebar's list, the selection menu, and
when to sync.

The page reports a text selection (``selected``) and clicks on a highlight
(``annotationClicked``); QML shows the selection menu from :attr:`NotesController.menu`.
Every change is saved at once and synced a few seconds after the edits stop, and again
when the book closes.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot
from PySide6.QtGui import QGuiApplication

from avid.core.annotations import COLORS, Annotation, AnnotationStore, new_uid
from avid.core.libraries import BookInfo
from avid.ui.models import DictListModel
from avid.ui.notesync import NoteSyncController

if TYPE_CHECKING:
    from avid.ui.reader import ReaderController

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
    editRequested = Signal(str)  # open this entry's editor in the sidebar

    def __init__(self, reader: ReaderController) -> None:
        super().__init__(reader)
        self.reader = reader
        self.store = AnnotationStore(reader.db)
        self.sync: NoteSyncController | None = None  # set by AppController
        self._model = AnnotationModel(self)
        self._all: list[Annotation] = []
        self._filter = "all"
        self._query = ""
        self._open = reader.db.get_setting("reader.notes.open") == "true"
        color = reader.db.get_setting("reader.notes.color")
        self._color = color if color in COLORS else COLORS[0]  # the last one used
        self._menu: dict[str, Any] = {}
        self._sync_state = ""
        self._sync_message = ""
        self._synced_at = 0.0
        self._sync_timer = QTimer(self, singleShot=True, interval=SYNC_DELAY_MS)
        self._sync_timer.timeout.connect(self.syncNow)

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
        book_id = self.reader.bookId
        self._all = self.store.list(book_id) if book_id else []
        self._refresh()
        self._send()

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

    def _send(self) -> None:
        if not self.reader._page_is_ready:
            return  # the page gets them right after the book
        items = [
            {"cfi": a.cfi, "color": a.color} for a in self._all if a.kind == "highlight" and a.cfi
        ]
        self.reader.bridge.send("annotations", {"items": items})

    def _edited(self) -> None:
        self._all = self.store.list(self.reader.bookId)
        self._refresh()
        self._send()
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
            self.reader.db.set_setting("reader.notes.open", "true" if on else "false")
            self.changed.emit()
            if on:
                self.syncNow()

    @Slot()
    def toggleOpen(self) -> None:
        self.setOpen(not self._open)

    # -- from the page ---------------------------------------------------------------------

    def _selected(self, data: dict[str, Any]) -> None:
        if not data.get("cfi"):
            if self._menu:
                self._menu = {}
                self.menuChanged.emit()
            return
        self._menu = {
            "kind": "selection",
            "cfi": str(data["cfi"]),
            "xpointer": str(data.get("xpointer") or ""),
            "text": str(data.get("text") or ""),
            "x": float(data.get("x") or 0),
            "y": float(data.get("y") or 0),
            "width": float(data.get("width") or 0),
            "height": float(data.get("height") or 0),
            "uid": "",
            "color": "",
        }
        self.menuChanged.emit()

    def _clicked(self, data: dict[str, Any]) -> None:
        cfi = str(data.get("cfi") or "")
        found = next((a for a in self._all if a.cfi == cfi), None)
        if found is None:
            return
        self._menu = {
            "kind": "highlight",
            "cfi": cfi,
            "text": found.quote,
            "x": float(data.get("x") or 0),
            "y": float(data.get("y") or 0),
            "width": float(data.get("width") or 0),
            "height": float(data.get("height") or 0),
            "uid": found.uid,
            "color": found.color,
        }
        self.menuChanged.emit()

    @Slot()
    def dismissMenu(self) -> None:
        if self._menu:
            self._menu = {}
            self.menuChanged.emit()
            self.reader.bridge.send("clearSelection")

    # -- changes ---------------------------------------------------------------------------

    def _here(self) -> dict[str, Any]:
        return {
            "chapter": self.reader.chapter,
            "page": self.reader.page,
            "fraction": self.reader.fraction,
        }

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
            uid = new_uid()
            self.store.add(
                self.reader.bookId,
                Annotation(
                    uid=uid,
                    kind="highlight",
                    cfi=menu["cfi"],
                    quote=menu["text"],
                    color=color,
                    xpointer=menu.get("xpointer", ""),
                    **self._here(),
                ),
            )
        self.dismissMenu()
        self._edited()
        return uid

    def _use_color(self, color: str) -> None:
        if color != self._color:
            self._color = color
            self.reader.db.set_setting("reader.notes.color", color)

    def _key(self, name: str) -> None:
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
        if not body or not self.reader.bookId:
            return ""
        cfi = self.reader.here()
        annotation = Annotation(uid=new_uid(), kind="note", cfi=cfi, body=body, **self._here())
        annotation.xpointer = self.reader.here_xpointer()
        self.store.add(self.reader.bookId, annotation)
        self._edited()
        return annotation.uid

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
            self.reader.bridge.send("goTo", {"target": found.cfi, "flash": True})

    # -- sync ------------------------------------------------------------------------------

    def book_info(self) -> BookInfo | None:
        book = self.reader.book_info()
        return BookInfo(**book) if book else None

    @Slot()
    def syncNow(self) -> None:
        self._sync_timer.stop()
        book = self.book_info()
        if self.sync is None or book is None:
            return
        self.sync.sync(book)

    def flush(self) -> None:
        """The book is closing or Avid is quitting: send pending edits now."""
        if self._sync_timer.isActive():
            self.syncNow()

    def _status(self, book_id: int, state: str, message: str) -> None:
        if book_id != self.reader.bookId:
            return
        self._sync_state = state
        self._sync_message = message
        if state == "ok":
            self._synced_at = time.time()
        self.syncChanged.emit()

    def _book_changed(self, book_id: int) -> None:
        if book_id == self.reader.bookId:
            self.load()

    def attach(self, sync: NoteSyncController) -> None:
        self.sync = sync
        sync.bookStatus.connect(self._status)
        sync.bookChanged.connect(self._book_changed)
        sync.changed.connect(self.syncChanged)
