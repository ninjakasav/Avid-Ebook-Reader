"""Searching in the open book. The page looks; the matches arrive as it finds them."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from avid.ui.models import DictListModel
from avid.ui.reader.page import ReaderPage, SearchHits


class SearchModel(DictListModel):
    ROLES = ("target", "pre", "match", "post")


class BookSearch(QObject):
    changed = Signal()

    def __init__(self, page: ReaderPage, parent: QObject) -> None:
        super().__init__(parent)
        self._page = page
        self._results = SearchModel(self)
        self._query = ""
        self._done = True
        page.searched.connect(self._found)

    query: str = Property(str, lambda self: self._query, notify=changed)  # type: ignore
    done: bool = Property(bool, lambda self: self._done, notify=changed)  # type: ignore
    results: SearchModel = Property(QObject, lambda self: self._results, constant=True)  # type: ignore

    @Slot(str)
    def start(self, query: str) -> None:
        self.reset(query.strip())
        self._page.send("search", {"query": self._query})

    @Slot()
    def clear(self) -> None:
        self.reset()
        self._page.send("clearSearch")

    def reset(self, query: str = "") -> None:
        self._query = query
        self._done = not query
        self._results.set_rows([])
        self.changed.emit()

    def _found(self, hits: SearchHits) -> None:
        if hits.query != self._query:
            return  # from an earlier search
        self._results.set_rows(hits.rows)
        self._done = hits.done
        self.changed.emit()
