"""The library or shelf on screen: which one, and its books searched, sorted and grouped."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

from avid.core.db import Database
from avid.core.formats import FORMAT_PRIORITY
from avid.core.libraries import BookGroup, group_books
from avid.core.search import SearchIndex
from avid.ui.library import rows
from avid.ui.library.manager import LibraryManager
from avid.ui.models import BookListModel, BookRowsModel, ContinueReadingModel, ShelfListModel
from avid.ui.settings import AppSettings


class LibraryBrowser(QObject):
    currentChanged = Signal()  # what is on screen, or how it is described
    chosen = Signal()  # a library or shelf was picked, so it should be in view

    def __init__(
        self, db: Database, libraries: LibraryManager, covers: Path, parent: QObject
    ) -> None:
        super().__init__(parent)
        self._saved = AppSettings(db)
        self._libraries = libraries
        self._store = libraries.store
        self._covers = covers
        self._shelves = ShelfListModel(self)
        self._books = BookListModel(self)
        self._rows = BookRowsModel(self)
        self._continue = ContinueReadingModel(self)
        self._library_id = -1
        self._shelf = ""
        self._query = ""
        self._columns = 5
        self._works: list[dict[str, Any]] = []  # the current library or shelf, unfiltered
        self._index: SearchIndex | None = None  # built on the first search of _works
        self._groups: list[BookGroup] = []
        self._expanded: dict[int, set[str]] = {}  # library → open shelves
        self._collapsed: dict[tuple[int, str], set[str]] = {}  # (library, group_by) → keys
        libraries.added.connect(self.selectLibrary)
        libraries.removed.connect(self._library_removed)
        libraries.rowChanged.connect(self._row_changed)
        libraries.booksChanged.connect(self._books_changed)
        libraries.viewChanged.connect(self._view_changed)
        libraries.shelvesReplaced.connect(self._shelves_replaced)
        self.reload_continue()
        saved = self._saved.library
        self._select(saved if libraries.row(saved) else libraries.first(), "")

    # -- for QML ---------------------------------------------------------------------------

    def _get_current(self) -> dict[str, Any]:
        """The library's row, with the title and texts of what is on screen."""
        row = self._row()
        if row is None:
            return {}
        shelf_name = self._shelf.rsplit("/", 1)[-1]
        searching = bool(self._query.strip())
        return {
            **row,
            "shelfName": shelf_name,
            "title": shelf_name or row["name"],
            "searching": searching,
            "query": self._query,
            "meta": rows.summary(
                row,
                self._shelf,
                shown=self._books.count,
                total=len({b["id"] for b in self._works}),
                searching=searching,
                groups=self._groups,
            ),
        }

    shelves: ShelfListModel = Property(QObject, lambda self: self._shelves, constant=True)  # type: ignore
    books: BookListModel = Property(QObject, lambda self: self._books, constant=True)  # type: ignore
    # The grouped view: a header row per group, then rows of up to `columns` books.
    bookRows: BookRowsModel = Property(QObject, lambda self: self._rows, constant=True)  # type: ignore
    continueReading: ContinueReadingModel = Property(  # type: ignore
        QObject, lambda self: self._continue, constant=True
    )
    currentLibraryId: int = Property(int, lambda self: self._library_id, notify=currentChanged)  # type: ignore
    currentShelf: str = Property(str, lambda self: self._shelf, notify=currentChanged)  # type: ignore
    current: dict[str, Any] = Property(dict, _get_current, notify=currentChanged)  # type: ignore

    # -- choosing --------------------------------------------------------------------------

    @Slot(int)
    def selectLibrary(self, library_id: int) -> None:
        self.chosen.emit()
        self._select(library_id, "")

    @Slot(str)
    def selectShelf(self, path: str) -> None:
        self.chosen.emit()
        self._select(self._library_id, path)

    @Slot(str)
    def toggleShelf(self, path: str) -> None:
        self._expanded.setdefault(self._library_id, set()).symmetric_difference_update({path})
        self._reload_shelves()

    def _select(self, library_id: int, shelf: str) -> None:
        if library_id != self._library_id:
            self._query = ""  # a search belongs to the library it was typed in
        self._library_id = library_id
        self._shelf = shelf
        if shelf:  # show the selected shelf: open every folder above it
            parts = shelf.split("/")
            self._expanded.setdefault(library_id, set()).update(
                "/".join(parts[:i]) for i in range(1, len(parts))
            )
        if library_id >= 0:
            self._saved.library = library_id
        self._reload()

    # -- when a library changes ------------------------------------------------------------

    def _row_changed(self, library_id: int) -> None:
        if library_id == self._library_id:
            self.currentChanged.emit()

    def _view_changed(self, library_id: int) -> None:
        if library_id == self._library_id:
            self._reload_books()
            self.currentChanged.emit()

    def _books_changed(self, library_id: int) -> None:
        if library_id == self._library_id:
            self._reload()
        self.reload_continue()

    def _shelves_replaced(self, library_id: int) -> None:
        self._expanded.pop(library_id, None)
        if library_id == self._library_id:
            self._select(library_id, "")

    def _library_removed(self, library_id: int) -> None:
        self._expanded.pop(library_id, None)
        if library_id == self._library_id:
            self._select(self._libraries.first(), "")
        self.reload_continue()

    # -- the view --------------------------------------------------------------------------

    @Slot(str)
    def setSearch(self, query: str) -> None:
        """Show only books whose title, series or author match `query`, loosely."""
        if query != self._query:
            self._query = query
            self._apply_view()
            self.currentChanged.emit()

    @Slot(str)
    def toggleGroup(self, key: str) -> None:
        """Collapse or expand one group of the grouped view."""
        row = self._row()
        if row is not None:
            folded = self._collapsed.setdefault((self._library_id, row["groupBy"]), set())
            folded.symmetric_difference_update({key})
            self._rebuild_rows()

    @Slot(int)
    def setColumns(self, columns: int) -> None:
        """How many books fit in a row of the grouped view; the view sets it on resize."""
        columns = max(1, columns)
        if columns != self._columns:
            self._columns = columns
            self._rebuild_rows()

    # -- books and folders -----------------------------------------------------------------

    @Slot(str, str)
    def setBookFormat(self, work_key: str, fmt: str) -> None:
        """'Open as' for one book of the current library; '' follows the library again."""
        if self._library_id < 0 or (fmt and fmt not in FORMAT_PRIORITY):
            return
        self._store.set_book_format(self._library_id, work_key, fmt or None)
        self._reload_books()

    @Slot(int)
    def showBookFile(self, book_id: int) -> None:
        path = self._store.book_path(book_id)
        if path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))

    @Slot(int)
    def openFolder(self, library_id: int) -> None:
        """The library's folder, or the current shelf's when it is one."""
        lib = self._store.get(library_id)
        if lib is not None:
            folder = lib.root_path
            if library_id == self._library_id and self._shelf and lib.shelf_source == "folders":
                folder = os.path.join(lib.root_path, self._shelf)
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    # -- reading the database --------------------------------------------------------------

    def refresh(self) -> None:
        """Progress, notes or anything else about the books may have changed."""
        self._reload()
        self.reload_continue()

    def reload_continue(self) -> None:
        self._continue.set_rows(
            rows.continue_row(b, self._covers) for b in self._store.continue_reading()
        )

    def _row(self) -> dict[str, Any] | None:
        return self._libraries.row(self._library_id)

    def _reload(self) -> None:
        self._reload_shelves()
        self._reload_books()
        self.currentChanged.emit()

    def _reload_shelves(self) -> None:
        row = self._row()
        if row is None or not row["useShelves"]:
            self._shelves.set_rows([])
            return
        expanded = self._expanded.get(self._library_id, set())
        self._shelves.set_rows(rows.shelf_rows(self._store.shelves(self._library_id), expanded))

    def _reload_books(self) -> None:
        found = self._row() is not None
        self._works = self._store.books(self._library_id, self._shelf) if found else []
        self._index = None
        self._apply_view()

    def _apply_view(self) -> None:
        """Search, sort and group self._works into the book models."""
        row = self._row()
        self._groups = self._grouped(row) if row is not None else []
        self._books.set_rows(
            rows.book_row(b, self._covers) for b in rows.unique_books(self._groups)
        )
        self._rebuild_rows()

    def _grouped(self, row: dict[str, Any]) -> list[BookGroup]:
        sort_by = row["sortBy"]
        if sort_by == "title" and row["shelfSource"] == "series" and self._shelf:
            sort_by = "series"  # a series shelf reads best in series order
        works = self._works
        if self._query.strip():
            if self._index is None:
                self._index = SearchIndex(works)
            matched = {id(b) for b, _ in self._index.search(self._query)}
            works = [b for b in works if id(b) in matched]
        return group_books(works, row["groupBy"], sort_by)

    def _rebuild_rows(self) -> None:
        row = self._row()
        if row is None or row["groupBy"] == "none":
            self._rows.set_rows([])
            return
        folded = self._collapsed.get((self._library_id, row["groupBy"]), set())
        self._rows.set_rows(rows.grouped_rows(self._groups, folded, self._columns, self._covers))
