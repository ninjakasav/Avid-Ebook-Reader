"""The open book's bookmarks, and whether the page being read has one."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from avid.core.reading import ReadingStore
from avid.ui.models import DictListModel
from avid.ui.reader.book import Location
from avid.ui.reader.page import ReaderPage


def bookmark_label(chapter: str, page: int) -> str:
    """'Chapter 3 · Page 41': the chapter (if any) and the page the bookmark is on."""
    parts = [chapter.strip()] if chapter.strip() else []
    if page > 0:
        parts.append(f"Page {page}")
    return " · ".join(parts)


class BookmarkModel(DictListModel):
    ROLES = ("bookmarkId", "label", "fraction", "percent", "position")


class Bookmarks(QObject):
    changed = Signal()  # whether this page has one

    def __init__(self, reading: ReadingStore, page: ReaderPage, parent: QObject) -> None:
        super().__init__(parent)
        self._reading = reading
        self._page = page
        self._model = BookmarkModel(self)
        self._book_id: int | None = None
        self._location = Location()
        self._here = 0  # the id of the bookmark on this page

    model: BookmarkModel = Property(QObject, lambda self: self._model, constant=True)  # type: ignore
    here: bool = Property(bool, lambda self: self._here > 0, notify=changed)  # type: ignore

    def open(self, book_id: int, location: Location) -> None:
        self._book_id = book_id
        self.moved(location)
        self._reload()

    def close(self) -> None:
        self._book_id = None
        self.moved(Location())
        self._model.set_rows([])

    def moved(self, location: Location) -> None:
        self._location = location
        self._set_here(location.bookmark)

    def send(self) -> None:
        """Mark them in the page."""
        marks = [{"id": r["bookmarkId"], "cfi": r["position"]} for r in self._model.rows]
        self._page.send("bookmarks", {"items": marks})

    @Slot()
    def toggle(self) -> None:
        if self._book_id is None:
            return
        if self._here:
            self.remove(self._here)
            return
        at = self._location
        if not at.here:
            return
        label = bookmark_label(at.chapter, at.page)
        added = self._reading.add_bookmark(self._book_id, at.here, at.fraction, label)
        self._set_here(added)
        self._reload()

    @Slot(int)
    def remove(self, bookmark_id: int) -> None:
        self._reading.remove_bookmark(bookmark_id)
        if self._here == bookmark_id:
            self._set_here(0)
        self._reload()

    @Slot(int)
    def goTo(self, bookmark_id: int) -> None:
        row = next((r for r in self._model.rows if r["bookmarkId"] == bookmark_id), None)
        if row is not None and row["position"]:
            self._page.send("goTo", {"target": row["position"]})

    def _set_here(self, bookmark_id: int) -> None:
        if bookmark_id != self._here:
            self._here = bookmark_id
            self.changed.emit()

    def _reload(self) -> None:
        marks = self._reading.bookmarks(self._book_id) if self._book_id is not None else []
        self._model.set_rows(
            {
                "bookmarkId": b.id,
                "label": b.label,
                "fraction": b.fraction,
                "percent": f"{round(b.fraction * 100)}%",
                "position": b.position,
            }
            for b in marks
        )
        if self._page.ready:
            self.send()
