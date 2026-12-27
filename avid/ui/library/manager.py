"""The list of libraries: adding, removing and moving them, and each one's options."""

from __future__ import annotations

import os
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from avid.core.formats import FORMAT_PRIORITY
from avid.core.libraries import (
    GROUP_BY,
    SHELF_SOURCES,
    SORT_BY,
    LibraryError,
    LibraryStore,
    display_path,
)
from avid.core.scanner import dry_run
from avid.ui.format import to_path
from avid.ui.jobs import JobRunner
from avid.ui.library import rows
from avid.ui.library.scans import ScanCoordinator
from avid.ui.models import LibraryListModel


class LibraryManager(QObject):
    folderChecked = Signal(dict)  # the answer to checkFolder()
    listChanged = Signal()
    # What happened to one library, by id. The row in `model` is up to date by then.
    added = Signal(int)
    removed = Signal(int)
    rowChanged = Signal(int)  # its status or another detail
    booksChanged = Signal(int)
    viewChanged = Signal(int)  # its sorting, grouping or preferred format
    shelvesReplaced = Signal(int)  # they are made from something else now

    def __init__(
        self, store: LibraryStore, scans: ScanCoordinator, jobs: JobRunner, parent: QObject
    ) -> None:
        super().__init__(parent)
        self.store = store
        self._scans = scans
        self._jobs = jobs
        self._model = LibraryListModel(self)
        self._dismissed: dict[int, int] = {}  # library id → error count the user dismissed
        self._check_token = 0
        scans.started.connect(self._scan_started)
        scans.progressed.connect(self._scan_progressed)
        scans.booksArrived.connect(self.booksChanged)
        scans.finished.connect(self.books_changed)
        self.reload()

    model: LibraryListModel = Property(QObject, lambda self: self._model, constant=True)  # type: ignore
    # Choices for the selects, as {value, text}.
    formatChoices: list = Property("QVariantList", lambda _: rows.FORMATS, constant=True)  # type: ignore
    shelfSourceChoices: list = Property(
        "QVariantList",  # type: ignore
        lambda _: rows.SHELVES,
        constant=True,
    )
    groupChoices: list = Property("QVariantList", lambda _: rows.GROUPS, constant=True)  # type: ignore
    sortChoices: list = Property("QVariantList", lambda _: rows.SORTS, constant=True)  # type: ignore

    # -- the list --------------------------------------------------------------------------

    def reload(self) -> None:
        libs = self.store.list()
        self._model.set_rows(
            rows.library_row(lib, self._scans.progress(lib.id), self._dismissed.get(lib.id))
            for lib in libs
        )
        self._scans.watch({lib.id: lib.root_path for lib in libs if lib.watch})
        self.listChanged.emit()

    def row(self, library_id: int) -> dict[str, Any] | None:
        return next((r for r in self._model.rows if r["libraryId"] == library_id), None)

    def first(self) -> int:
        """The id of the first library, or -1."""
        return self._model.rows[0]["libraryId"] if self._model.rows else -1

    def books_changed(self, library_id: int) -> None:
        """A scan finished, or a download became a book."""
        self.reload()
        self.booksChanged.emit(library_id)

    def _scan_progressed(self, library_id: int) -> None:
        done, total = self._scans.progress(library_id) or (0, 0)
        self._model.update_where("libraryId", library_id, scanDone=done, scanTotal=total)

    def _scan_started(self, library_id: int) -> None:
        self._model.update_where(
            "libraryId", library_id, status="scanning", scanDone=0, scanTotal=0
        )
        self.rowChanged.emit(library_id)

    # -- adding and removing ---------------------------------------------------------------

    @Slot(str)
    def checkFolder(self, path_or_url: str) -> None:
        """Validate a folder and count its books in the background (frame 07)."""
        path = to_path(path_or_url)
        self._check_token += 1
        token = self._check_token
        result: dict[str, Any] = {
            "path": path,
            "displayPath": display_path(path),
            "name": os.path.basename(path.rstrip(os.sep)),
            "summary": "",
            "error": "",
            "books": 0,
        }
        try:
            result["path"] = self.store.validate_root(path)
        except LibraryError as exc:
            result["error"] = str(exc)
            self.folderChecked.emit(result)
            return

        def done(found) -> None:
            if token == self._check_token:  # ignore answers for folders no longer picked
                result.update(summary=found.summary, books=found.books)
                self.folderChecked.emit(result)

        self._jobs.submit(lambda: dry_run(result["path"]), done)

    @Slot(str, str, str, str, bool, result=str)
    def add(
        self, path_or_url: str, name: str, shelf_source: str, preferred_format: str, watch: bool
    ) -> str:
        """Add and scan a library. Returns an error message, or '' on success."""
        try:
            lib = self.store.add(
                to_path(path_or_url),
                name,
                shelf_source=shelf_source or "folders",
                preferred_format=preferred_format or "epub",
                watch=watch,
            )
        except (LibraryError, ValueError) as exc:
            return str(exc)
        self.reload()
        self.added.emit(lib.id)
        self._scans.rescan(lib.id)
        return ""

    @Slot(int)
    def remove(self, library_id: int) -> None:
        """Forget a library. Its files are never touched."""
        self._scans.stop(library_id)
        self.store.remove(library_id)
        self.reload()
        self.removed.emit(library_id)

    @Slot(int, str, result=str)
    def relocate(self, library_id: int, path_or_url: str) -> str:
        """'Locate folder…' for an offline library: point it at its new root."""
        if self.store.get(library_id) is None:
            return "This library no longer exists."
        try:
            root = self.store.validate_root(to_path(path_or_url), exclude=library_id)
        except LibraryError as exc:
            return str(exc)
        self._update(library_id, root_path=root)
        self.rowChanged.emit(library_id)
        self._scans.rescan(library_id)
        return ""

    # -- options ---------------------------------------------------------------------------

    def _update(self, library_id: int, **options: Any) -> None:
        self.store.update(library_id, **options)
        self.reload()

    @Slot(int, str)
    def setShelfSource(self, library_id: int, source: str) -> None:
        """Shelves from folders, series, genres or none. Needs no rescan."""
        if source in SHELF_SOURCES:
            self._update(library_id, shelf_source=source)
            self.shelvesReplaced.emit(library_id)

    @Slot(int, str)
    def setGroupBy(self, library_id: int, group_by: str) -> None:
        """Show the books in groups: by author, series, genre or language, or not at all."""
        if group_by in GROUP_BY:
            self._update(library_id, group_by=group_by)
            self.viewChanged.emit(library_id)

    @Slot(int, str)
    def setSortBy(self, library_id: int, sort_by: str) -> None:
        """Sort by title, author, series or year, grouped or not."""
        if sort_by in SORT_BY:
            self._update(library_id, sort_by=sort_by)
            self.viewChanged.emit(library_id)

    @Slot(int, str)
    def setPreferredFormat(self, library_id: int, fmt: str) -> None:
        """The format this library's books open in when they come in several."""
        if fmt in FORMAT_PRIORITY:
            self._update(library_id, preferred_format=fmt)
            self.viewChanged.emit(library_id)

    @Slot(int, bool)
    def setWatch(self, library_id: int, on: bool) -> None:
        """ "Watch the folder for changes": changes on disk show without a Refresh."""
        if self.store.get(library_id) is None:
            return
        self._update(library_id, watch=on)  # starts or stops the watch
        self.rowChanged.emit(library_id)
        if on:
            self._scans.rescan(library_id)  # catch up with what changed while unwatched

    # -- unreadable files ------------------------------------------------------------------

    @Slot(int, result="QStringList")
    def unreadableFiles(self, library_id: int) -> list[str]:
        return [f"{path} — {error}" for path, error in self.store.scan_errors(library_id)]

    @Slot(int)
    def dismissErrors(self, library_id: int) -> None:
        """Hide the banner until the number of unreadable files changes."""
        lib = self.store.get(library_id)
        if lib is not None:
            self._dismissed[library_id] = lib.error_count
            self.reload()
            self.rowChanged.emit(library_id)
