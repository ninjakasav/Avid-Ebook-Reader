"""AppController: the one object QML talks to for libraries, shelves and books."""

from __future__ import annotations

import os
import re
import threading
import time
import zlib
from concurrent.futures import Future
from pathlib import Path
from typing import Any

import httpx
from PySide6.QtCore import Property, QObject, QStandardPaths, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

from avid.core.covers import CoverCache
from avid.core.db import Database
from avid.core.kosync import partial_md5
from avid.core.libraries import (
    GROUP_BY,
    SHELF_SOURCES,
    SORT_BY,
    Library,
    LibraryError,
    LibraryStore,
    Shelf,
    display_path,
    group_books,
)
from avid.core.metadata import FORMAT_PRIORITY
from avid.core.notesync.document import BookKey, render
from avid.core.opds.catalogs import Secrets
from avid.core.scanner import Scanner, ScanResult, dry_run
from avid.core.search import SearchIndex
from avid.ui.appearance import AppearanceController
from avid.ui.catalogs import CatalogController
from avid.ui.downloads import DownloadController
from avid.ui.jobs import JobRunner
from avid.ui.models import (
    BookListModel,
    BookRowsModel,
    ContinueReadingModel,
    LibraryListModel,
    ShelfListModel,
)
from avid.ui.notesync import NoteSyncController
from avid.ui.reader import ReaderController
from avid.ui.sync import SyncController

PALETTE_SIZE = 17
WATCH_DEBOUNCE_MS = 2000
NOTES_QUIT_MS = 4000  # how long quitting waits for a note sync
LIVE_REFRESH_SECONDS = 1.0


FORMAT_LABELS = {
    "epub": "EPUB",
    "kepub": "KEPUB",
    "azw3": "AZW3",
    "mobi": "MOBI",
    "fb2": "FB2",
    "cbz": "CBZ",
}
SHELF_LABELS = {"folders": "Folder", "series": "Series", "tags": "Genre", "none": ""}


GROUP_LABELS = {
    "none": "None",
    "author": "Author",
    "series": "Series",
    "tags": "Genre",
    "language": "Language",
}
GROUP_PLURALS = {
    "author": ("author", "authors"),
    "series": ("series", "series"),
    "tags": ("genre", "genres"),
    "language": ("language", "languages"),
}
SORT_LABELS = {
    "title": "Title",
    "author": "Author",
    "series": "Series",
    "year_desc": "Newest",
    "year_asc": "Oldest",
}


def format_label(fmt: str) -> str:
    return FORMAT_LABELS.get(fmt, fmt.upper())


def palette_index(title: str) -> int:
    return zlib.crc32(title.casefold().encode()) % PALETTE_SIZE


def cover_source(key: str | None, directory: Path) -> str:
    """A cached cover as a file URL. QML loads it itself: a Python image provider would
    run on Qt's image thread, and can deadlock with the GUI thread over the GIL."""
    return QUrl.fromLocalFile(str(directory / f"{key}.webp")).toString() if key else ""


def to_path(path_or_url: str) -> str:
    """QML folder dialogs give file:// URLs; text fields give paths."""
    if path_or_url.startswith("file:"):
        return QUrl(path_or_url).toLocalFile()
    return os.path.expanduser(path_or_url.strip())


def book_row(b: dict[str, Any], covers: Path) -> dict[str, Any]:
    """A work from LibraryStore.books() as the book models' row."""
    return {
        "bookId": b["id"],
        "title": b["title"],
        "authors": b["authors"].replace(" & ", ", "),
        "coverSource": cover_source(b["cover_key"], covers),
        "fraction": float(b["fraction"] or 0),
        "opened": bool(b["opened"]),
        "paletteIndex": palette_index(b["title"]),
        "format": b["format"],
        "relPath": b["rel_path"],
        "workKey": b["work_key"],
        "formats": b["formats"],
        "formatsText": " · ".join(format_label(f) for f in b["formats"])
        if len(b["formats"]) > 1
        else "",
        "formatOverride": b["format_override"],
        "year": b["year"] or 0,
        "series": b["series"] or "",
        "seriesIndex": b["series_index"] or 0,
        "language": b["language"],
        "highlights": b["highlights"],
        "notes": b["notes"],
    }


def notes_file_name(title: str) -> str:
    """'Dune - Notes.md': a file name any file system takes."""
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", title)
    name = " ".join(name.split()).strip(". ")[:100].strip()
    return f"{name or 'Book'} - Notes.md"


class AppController(QObject):
    currentChanged = Signal()
    folderChecked = Signal(dict)
    scanFinished = Signal(int)

    def __init__(
        self,
        db: Database,
        covers: CoverCache,
        jobs: JobRunner | None = None,
        *,
        watch: bool = True,
        secrets: Secrets | None = None,
        opds_transport: httpx.BaseTransport | None = None,
        sync_transport: httpx.BaseTransport | None = None,
        notes_transport: httpx.BaseTransport | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self.store = LibraryStore(db)
        self.scanner = Scanner(db, covers)
        self.jobs = jobs or JobRunner(parent=self)
        self._libraries = LibraryListModel(self)
        self._shelves = ShelfListModel(self)
        self._books = BookListModel(self)
        self._continue = ContinueReadingModel(self)
        self._rows = BookRowsModel(self)
        self._appearance = AppearanceController(db, self)
        self._reader = ReaderController(db, self)
        self._appearance.changed.connect(self._follow_appearance)
        self._follow_appearance()
        self._reader.closed.connect(self._reader_closed)
        self._reader.changed.connect(self._reader_changed)
        secrets = secrets or Secrets(memory=True)
        self._catalogs = CatalogController(
            db, self.jobs, secrets, transport=opds_transport, parent=self
        )
        self._sync = SyncController(db, self.jobs, secrets, transport=sync_transport, parent=self)
        self._reader.sync = self._sync
        self._notesync = NoteSyncController(
            db, self.jobs, secrets, transport=notes_transport, parent=self
        )
        self._reader.notes.attach(self._notesync)
        self._notesync.bookChanged.connect(self._notes_synced)
        self._catalogs.changed.connect(self.currentChanged)
        self._downloads = DownloadController(
            db, self.scanner, self.jobs, self._catalogs.client, parent=self
        )
        self._catalogs.downloads = self._downloads
        self._downloads.entryChanged.connect(self._catalogs.entry_changed)
        self._downloads.bookIndexed.connect(self._book_indexed)
        self._columns = 5
        self._groups: list = []
        self._works: list[dict[str, Any]] = []  # the current library or shelf, unfiltered
        self._index: SearchIndex | None = None  # built on the first search of _works
        self._query = ""
        self._collapsed: dict[tuple[int, str], set[str]] = {}  # (library, group_by) → keys
        self._library_id = -1
        self._shelf = ""
        self._expanded: dict[int, set[str]] = {}
        self._dismissed: dict[int, int] = {}  # library id → error count the user dismissed
        self._scans: dict[int, tuple[Future, threading.Event]] = {}
        self._rescan_after: set[int] = set()
        self._last_live_refresh = 0.0
        self._check_token = 0
        self._reader_listed = False
        self._watch_pending: set[int] = set()
        self._watch_timer = QTimer(self, singleShot=True, interval=WATCH_DEBOUNCE_MS)
        self._watch_timer.timeout.connect(self._flush_watch)
        self._watcher = None
        if watch:
            from avid.ui.watcher import LibraryWatcher

            self._watcher = LibraryWatcher(lambda lid: self.jobs.on_gui(lambda: self._watched(lid)))

        # A scan interrupted by a crash or a kill leaves its library marked 'scanning'.
        for lib in self.store.list():
            if lib.status == "scanning":
                self.store.set_status(lib.id, "ready")
        self._reload_libraries()
        self._reload_continue()
        saved = int(self.db.get_setting("library.current", "-1") or -1)
        ids = [row["libraryId"] for row in self._libraries.rows]
        self._select(saved if saved in ids else (ids[0] if ids else -1), "")

    # -- properties ----------------------------------------------------------------------

    def _get_libraries(self) -> LibraryListModel:
        return self._libraries

    def _get_shelves(self) -> ShelfListModel:
        return self._shelves

    def _get_books(self) -> BookListModel:
        return self._books

    def _get_rows(self) -> BookRowsModel:
        return self._rows

    def _get_continue(self) -> ContinueReadingModel:
        return self._continue

    def _get_reader(self) -> ReaderController:
        return self._reader

    def _follow_appearance(self) -> None:
        a = self._appearance
        self._reader.follow_appearance(a.resolved_mode, a._get_colors())

    def _get_appearance(self) -> AppearanceController:
        return self._appearance

    def _get_sync(self) -> SyncController:
        return self._sync

    def _get_notesync(self) -> NoteSyncController:
        return self._notesync

    def _get_catalogs(self) -> CatalogController:
        return self._catalogs

    def _get_version(self) -> str:
        from avid import __version__

        return __version__

    def _get_downloads(self) -> DownloadController:
        return self._downloads

    def _get_library_id(self) -> int:
        return self._library_id

    def _get_shelf(self) -> str:
        return self._shelf

    def _get_current(self) -> dict[str, Any]:
        row = next((r for r in self._libraries.rows if r["libraryId"] == self._library_id), None)
        if row is None:
            return {}
        current = dict(row)
        dismissed = self._dismissed.get(self._library_id)
        current["showErrors"] = row["errorCount"] > 0 and dismissed != row["errorCount"]
        current["shelfName"] = self._shelf.rsplit("/", 1)[-1] if self._shelf else ""
        current["title"] = current["shelfName"] or row["name"]
        shown = self._books.count
        total = len({b["id"] for b in self._works})
        current["searching"] = bool(self._query.strip())
        current["query"] = self._query
        if current["searching"]:
            meta = [f"{shown:,} of {total:,} book" + ("" if total == 1 else "s")]
        else:
            meta = [f"{shown:,} book" + ("" if shown == 1 else "s")]
        if row["groupBy"] in GROUP_PLURALS and self._groups:
            one, many = GROUP_PLURALS[row["groupBy"]]
            named = sum(1 for g in self._groups if g.key)
            meta.append(f"{named:,} {one if named == 1 else many}")
        if not self._shelf and row["openedCount"]:
            meta.append(f"{row['openedCount']:,} opened")
        if self._shelf and row["shelfSource"] != "folders":
            meta.append(f"{SHELF_LABELS[row['shelfSource']]} in {row['name']}")
        elif self._shelf:
            meta.append(os.path.join(row["displayPath"], self._shelf))
        else:
            meta.append(row["displayPath"])
        current["meta"] = " · ".join(meta)
        return current

    # Annotated with the value type, so Python callers (and pyright) see what QML sees.
    libraries: LibraryListModel = Property(QObject, _get_libraries, constant=True)  # type: ignore
    shelves: ShelfListModel = Property(QObject, _get_shelves, constant=True)  # type: ignore
    books: BookListModel = Property(QObject, _get_books, constant=True)  # type: ignore
    continueReading: ContinueReadingModel = Property(QObject, _get_continue, constant=True)  # type: ignore
    # The grouped view: a header row per group, then rows of up to `columns` books.
    bookRows: BookRowsModel = Property(QObject, _get_rows, constant=True)  # type: ignore
    reader: ReaderController = Property(QObject, _get_reader, constant=True)  # type: ignore
    catalogs: CatalogController = Property(QObject, _get_catalogs, constant=True)  # type: ignore
    sync: SyncController = Property(QObject, _get_sync, constant=True)  # type: ignore
    noteSync: NoteSyncController = Property(QObject, _get_notesync, constant=True)  # type: ignore
    appearance: AppearanceController = Property(QObject, _get_appearance, constant=True)  # type: ignore
    downloads: DownloadController = Property(QObject, _get_downloads, constant=True)  # type: ignore
    version: str = Property(str, _get_version, constant=True)  # type: ignore
    currentLibraryId: int = Property(int, _get_library_id, notify=currentChanged)  # type: ignore
    currentShelf: str = Property(str, _get_shelf, notify=currentChanged)  # type: ignore
    current: dict[str, Any] = Property(dict, _get_current, notify=currentChanged)  # type: ignore

    def _get_formats(self) -> list[dict[str, str]]:
        return [{"value": f, "text": format_label(f)} for f in FORMAT_PRIORITY]

    def _get_shelf_sources(self) -> list[dict[str, str]]:
        names = {"folders": "Folders", "series": "Series", "tags": "Genres", "none": "None"}
        return [{"value": s, "text": names[s]} for s in SHELF_SOURCES]

    # Choices for the "Open as" and "Shelves" selects, as {value, text}.
    formatChoices: list = Property("QVariantList", _get_formats, constant=True)  # type: ignore
    shelfSourceChoices: list = Property("QVariantList", _get_shelf_sources, constant=True)  # type: ignore

    def _get_group_choices(self) -> list[dict[str, str]]:
        return [{"value": g, "text": GROUP_LABELS[g]} for g in GROUP_BY]

    def _get_sort_choices(self) -> list[dict[str, str]]:
        return [{"value": s, "text": SORT_LABELS[s]} for s in SORT_BY]

    groupChoices: list = Property("QVariantList", _get_group_choices, constant=True)  # type: ignore
    sortChoices: list = Property("QVariantList", _get_sort_choices, constant=True)  # type: ignore

    # -- selection -----------------------------------------------------------------------

    @Slot(int)
    def selectLibrary(self, library_id: int) -> None:
        self._catalogs.deselect()  # a library or shelf replaces the catalog view
        self._select(library_id, "")

    @Slot(str)
    def selectShelf(self, path: str) -> None:
        self._catalogs.deselect()  # a library or shelf replaces the catalog view
        self._select(self._library_id, path)

    @Slot(str)
    def toggleShelf(self, path: str) -> None:
        expanded = self._expanded.setdefault(self._library_id, set())
        expanded.symmetric_difference_update({path})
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
            self.db.set_setting("library.current", str(library_id))
        self._reload_shelves()
        self._reload_books()
        self.currentChanged.emit()

    # -- library management --------------------------------------------------------------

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

        self.jobs.submit(lambda: dry_run(result["path"]), done)

    @Slot(str, str, str, str, bool, result=str)
    def addLibrary(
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
        self._reload_libraries()
        self._catalogs.deselect()
        self._select(lib.id, "")
        self.rescan(lib.id)
        return ""

    @Slot(int)
    def removeLibrary(self, library_id: int) -> None:
        """Forget a library. Its files are never touched."""
        scan = self._scans.get(library_id)
        if scan is not None:
            scan[1].set()
            scan[0].result()
        self._rescan_after.discard(library_id)
        self.store.remove(library_id)
        self._expanded.pop(library_id, None)
        self._reload_libraries()
        if library_id == self._library_id:
            ids = [row["libraryId"] for row in self._libraries.rows]
            self._select(ids[0] if ids else -1, "")
        self._reload_continue()

    @Slot(int, str, result=str)
    def relocateLibrary(self, library_id: int, path_or_url: str) -> str:
        """'Locate folder…' for an offline library: point it at its new root."""
        lib = self.store.get(library_id)
        if lib is None:
            return "This library no longer exists."
        try:
            root = self.store.validate_root(to_path(path_or_url), exclude=library_id)
        except LibraryError as exc:
            return str(exc)
        self.store.update(library_id, root_path=root)
        self._reload_libraries()
        self.currentChanged.emit()
        self.rescan(library_id)
        return ""

    @Slot(int, str)
    def setShelfSource(self, library_id: int, source: str) -> None:
        """Shelves from folders, series, genres or none. Needs no rescan."""
        if source not in SHELF_SOURCES:
            return
        self.store.update(library_id, shelf_source=source)
        self._expanded.pop(library_id, None)
        self._reload_libraries()
        if library_id == self._library_id:
            self._select(library_id, "")

    @Slot(int, str)
    def setGroupBy(self, library_id: int, group_by: str) -> None:
        """Show the books in groups: by author, series, genre or language, or not at all."""
        if group_by not in GROUP_BY:
            return
        self.store.update(library_id, group_by=group_by)
        self._reload_libraries()
        if library_id == self._library_id:
            self._reload_books()
            self.currentChanged.emit()

    @Slot(int, str)
    def setSortBy(self, library_id: int, sort_by: str) -> None:
        """Sort by title, author, series or year, grouped or not."""
        if sort_by not in SORT_BY:
            return
        self.store.update(library_id, sort_by=sort_by)
        self._reload_libraries()
        if library_id == self._library_id:
            self._reload_books()
            self.currentChanged.emit()

    @Slot(str)
    def toggleGroup(self, key: str) -> None:
        """Collapse or expand one group of the grouped view."""
        lib = self._current_row()
        if lib is None:
            return
        self._collapsed.setdefault(
            (self._library_id, lib["groupBy"]), set()
        ).symmetric_difference_update({key})
        self._rebuild_rows()

    @Slot(str)
    def setSearch(self, query: str) -> None:
        """Show only books whose title, series or author match `query`, loosely."""
        if query == self._query:
            return
        self._query = query
        self._apply_view()
        self.currentChanged.emit()

    @Slot(int)
    def setColumns(self, columns: int) -> None:
        """How many books fit in a row of the grouped view; the view sets it on resize."""
        columns = max(1, columns)
        if columns != self._columns:
            self._columns = columns
            self._rebuild_rows()

    @Slot(int, bool)
    def setWatch(self, library_id: int, on: bool) -> None:
        """ "Watch the folder for changes": changes on disk show without a Refresh."""
        if self.store.get(library_id) is None:
            return
        self.store.update(library_id, watch=on)
        self._reload_libraries()  # starts or stops the watch
        if on:
            self.rescan(library_id)  # catch up with what changed while unwatched

    @Slot(int, str)
    def setPreferredFormat(self, library_id: int, fmt: str) -> None:
        """The format this library's books open in when they come in several."""
        if fmt not in FORMAT_PRIORITY:
            return
        self.store.update(library_id, preferred_format=fmt)
        self._reload_libraries()
        if library_id == self._library_id:
            self._reload_books()
            self.currentChanged.emit()

    @Slot(str, str)
    def setBookFormat(self, work_key: str, fmt: str) -> None:
        """'Open as' for one book of the current library; '' follows the library again."""
        if self._library_id < 0 or (fmt and fmt not in FORMAT_PRIORITY):
            return
        self.store.set_book_format(self._library_id, work_key, fmt or None)
        self._reload_books()

    @Slot(int)
    def showBookFile(self, book_id: int) -> None:
        path = self.store.book_path(book_id)
        if path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))

    @Slot(int)
    def openFolder(self, library_id: int) -> None:
        lib = self.store.get(library_id)
        if lib is not None:
            folder = lib.root_path
            if library_id == self._library_id and self._shelf and lib.shelf_source == "folders":
                folder = os.path.join(lib.root_path, self._shelf)
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    @Slot(int, result="QStringList")
    def unreadableFiles(self, library_id: int) -> list[str]:
        return [f"{path} — {error}" for path, error in self.store.scan_errors(library_id)]

    @Slot(int)
    def dismissErrors(self, library_id: int) -> None:
        lib = self.store.get(library_id)
        if lib is not None:
            self._dismissed[library_id] = lib.error_count
            self.currentChanged.emit()

    @Slot(str, str, result=str)
    def setting(self, key: str, default: str) -> str:
        value = self.db.get_setting(key)
        return default if value is None else value

    @Slot(str, str)
    def setSetting(self, key: str, value: str) -> None:
        self.db.set_setting(key, value)

    # -- scanning ------------------------------------------------------------------------

    @Slot()
    def rescanAll(self) -> None:
        for row in self._libraries.rows:
            self.rescan(row["libraryId"])

    @Slot(int)
    def rescan(self, library_id: int) -> None:
        if library_id in self._scans:
            self._rescan_after.add(library_id)
            return
        lib = self.store.get(library_id)
        if lib is None:
            return
        cancel = threading.Event()
        self._libraries.update_where(
            "libraryId", library_id, status="scanning", scanDone=0, scanTotal=0
        )
        if library_id == self._library_id:
            self.currentChanged.emit()

        def progress(done: int, total: int) -> None:
            self.jobs.on_gui(lambda: self._scan_progress(library_id, done, total))

        future = self.jobs.submit(
            lambda: self.scanner.scan(library_id, progress=progress, cancel=cancel),
            lambda result: self._scan_done(library_id, result),
            lambda exc: self._scan_done(library_id, None, exc),
        )
        self._scans[library_id] = (future, cancel)

    def _scan_progress(self, library_id: int, done: int, total: int) -> None:
        if library_id not in self._scans:
            return
        self._libraries.update_where("libraryId", library_id, scanDone=done, scanTotal=total)
        now = time.monotonic()
        if library_id == self._library_id and now - self._last_live_refresh > LIVE_REFRESH_SECONDS:
            self._last_live_refresh = now
            self._reload_books()
            self._reload_shelves()
            self.currentChanged.emit()

    def _scan_done(
        self, library_id: int, result: ScanResult | None, error: BaseException | None = None
    ) -> None:
        self._scans.pop(library_id, None)
        if error is not None:
            import traceback

            traceback.print_exception(error)
        if self.store.get(library_id) is None:
            return
        self._reload_libraries()
        if library_id == self._library_id:
            self._reload_shelves()
            self._reload_books()
            self.currentChanged.emit()
        self._reload_continue()
        self.scanFinished.emit(library_id)
        if library_id in self._rescan_after:
            self._rescan_after.discard(library_id)
            self.rescan(library_id)

    def _book_indexed(self, library_id: int) -> None:
        """A download became a book: show it without a rescan."""
        self._reload_libraries()
        if library_id == self._library_id:
            self._reload_shelves()
            self._reload_books()
            self.currentChanged.emit()

    def _watched(self, library_id: int) -> None:
        self._watch_pending.add(library_id)
        self._watch_timer.start()

    def _flush_watch(self) -> None:
        pending, self._watch_pending = self._watch_pending, set()
        for library_id in pending:
            self.rescan(library_id)

    @Slot()
    def shutdown(self) -> None:
        self._reader.save_now()  # before the job pool stops, so the last push goes out
        for _future, cancel in self._scans.values():
            cancel.set()
        if self._watcher is not None:
            self._watcher.stop()
        self._downloads.shutdown()
        self._catalogs.shutdown()
        self._notesync.wait(NOTES_QUIT_MS)  # so a note written just now isn't left behind
        self.jobs.shutdown()

    # -- model refresh -------------------------------------------------------------------

    def _reload_libraries(self) -> None:
        scanning = {
            row["libraryId"]: (row["scanDone"], row["scanTotal"])
            for row in self._libraries.rows
            if row["libraryId"] in self._scans
        }
        libs = self.store.list()
        self._libraries.set_rows(self._library_row(lib, scanning) for lib in libs)
        if hasattr(self, "_downloads"):  # the "Save to" choices
            self._downloads.libraries_changed()
        if self._watcher is not None:
            self._watcher.set_watched({lib.id: lib.root_path for lib in libs if lib.watch})

    def _library_row(self, lib: Library, scanning: dict[int, tuple[int, int]]) -> dict[str, Any]:
        done, total = scanning.get(lib.id, (0, 0))
        status = "scanning" if lib.id in self._scans else lib.status
        return {
            "libraryId": lib.id,
            "name": lib.name,
            "rootPath": lib.root_path,
            "displayPath": display_path(lib.root_path),
            "status": status,
            "bookCount": lib.book_count,
            "openedCount": lib.opened_count,
            "errorCount": lib.error_count,
            "useShelves": lib.use_shelves,
            "shelfSource": lib.shelf_source,
            "preferredFormat": lib.preferred_format,
            "groupBy": lib.group_by,
            "sortBy": lib.sort_by,
            "watch": lib.watch,
            "scanDone": done,
            "scanTotal": total,
        }

    def _reload_shelves(self) -> None:
        lib = next((r for r in self._libraries.rows if r["libraryId"] == self._library_id), None)
        if lib is None or not lib["useShelves"]:
            self._shelves.set_rows([])
            return
        expanded = self._expanded.get(self._library_id, set())
        rows: list[dict[str, Any]] = []

        def add(shelf: Shelf, depth: int) -> None:
            for child in shelf.children:
                is_open = child.path in expanded
                rows.append(
                    {
                        "path": child.path,
                        "name": child.name,
                        "count": child.count,
                        "depth": depth,
                        "hasChildren": bool(child.children),
                        "expanded": is_open,
                    }
                )
                if is_open:
                    add(child, depth + 1)

        add(self.store.shelves(self._library_id), 0)
        self._shelves.set_rows(rows)

    def _current_row(self) -> dict[str, Any] | None:
        return next((r for r in self._libraries.rows if r["libraryId"] == self._library_id), None)

    def _reload_books(self) -> None:
        lib = self._current_row()
        if lib is None:
            self._groups = []
            self._works = []
            self._index = None
            self._books.set_rows([])
            self._rebuild_rows()
            return
        self._works = self.store.books(self._library_id, self._shelf)
        self._index = None
        self._apply_view()

    def _apply_view(self) -> None:
        """Search, sort and group self._works into the book models."""
        lib = self._current_row()
        if lib is None:
            return
        sort_by = lib["sortBy"]
        if sort_by == "title" and lib["shelfSource"] == "series" and self._shelf:
            sort_by = "series"  # a series shelf reads best in series order
        works = self._works
        if self._query.strip():
            if self._index is None:
                self._index = SearchIndex(works)
            matched = {id(b) for b, _ in self._index.search(self._query)}
            works = [b for b in works if id(b) in matched]
        self._groups = group_books(works, lib["groupBy"], sort_by)
        seen: set[int] = set()
        flat = []
        for group in self._groups:  # a book in two genres is listed once here
            for b in group.books:
                if b["id"] not in seen:
                    seen.add(b["id"])
                    flat.append(b)
        self._books.set_rows(book_row(b, self.scanner.covers.directory) for b in flat)
        self._rebuild_rows()

    def _rebuild_rows(self) -> None:
        lib = self._current_row()
        if lib is None or lib["groupBy"] == "none":
            self._rows.set_rows([])
            return
        collapsed = self._collapsed.get((self._library_id, lib["groupBy"]), set())
        rows: list[dict[str, Any]] = []
        for group in self._groups:
            closed = group.key in collapsed
            rows.append(
                {
                    "kind": "header",
                    "groupKey": group.key,
                    "title": group.name,
                    "count": len(group.books),
                    "collapsed": closed,
                    "books": [],
                }
            )
            if closed:
                continue
            for start in range(0, len(group.books), self._columns):
                chunk = group.books[start : start + self._columns]
                rows.append(
                    {
                        "kind": "books",
                        "groupKey": group.key,
                        "title": "",
                        "count": len(chunk),
                        "collapsed": False,
                        "books": [book_row(b, self.scanner.covers.directory) for b in chunk],
                    }
                )
        self._rows.set_rows(rows)

    def _reload_continue(self) -> None:
        self._continue.set_rows(
            {
                "bookId": b["id"],
                "title": b["title"],
                "authors": b["authors"].replace(" & ", ", "),
                "coverSource": cover_source(b["cover_key"], self.scanner.covers.directory),
                "fraction": float(b["fraction"] or 0),
                "paletteIndex": palette_index(b["title"]),
            }
            for b in self.store.continue_reading()
        )

    # -- reader --------------------------------------------------------------------------

    @Slot(int, result=bool)
    def openBook(self, book_id: int) -> bool:
        return self._reader.openBook(book_id)

    @Slot(int, result=bool)
    def openNotes(self, book_id: int) -> bool:
        """Open a book with its notes sidebar showing."""
        self._reader.close()
        self._reader.notes.setOpen(True)
        return self._reader.openBook(book_id)

    # -- exporting notes -------------------------------------------------------------------

    @Slot(int, result=QUrl)
    def notesFile(self, book_id: int) -> QUrl:
        """Where Export notes… offers to save a book's notes."""
        rows = self.db.query("SELECT title FROM books WHERE id = ?", (book_id,))
        folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        name = notes_file_name((rows[0]["title"] or "") if rows else "")
        return QUrl.fromLocalFile(os.path.join(folder, name))

    @Slot(int, str, bool, result=str)
    def exportNotes(self, book_id: int, path_or_url: str, plain: bool) -> str:
        """Save a book's highlights and notes as Markdown: the document a note service
        gets, or with `plain` the same without Avid's markers. Returns an error message,
        or "" when the file was written."""
        rows = self.db.query(
            "SELECT title, authors, identifier FROM books WHERE id = ?", (book_id,)
        )
        if not rows:
            return "This book is no longer in the library."
        book = rows[0]
        source = self.store.book_path(book_id) or ""
        key = None
        if not plain:
            try:
                md5 = partial_md5(source)
            except OSError:
                md5 = ""  # the book's file is away; its notes are here all the same
            key = BookKey(md5, book["identifier"] or "")
        content = render(
            book["title"] or os.path.basename(source),
            (book["authors"] or "").replace(" & ", ", "),
            self._reader.notes.store.list(book_id),
            key,
            "" if plain else self._notesync._get_tag(),
        )
        try:
            Path(to_path(path_or_url)).write_text(content, encoding="utf-8")
        except OSError as exc:
            return f"The notes could not be saved: {exc.strerror or exc}."
        return ""

    def _notes_synced(self, _book_id: int) -> None:
        if not self._reader.active:  # an open book's counts are read when it closes
            self._reload_books()

    def _reader_changed(self) -> None:
        if self._reader.active and not self._reader_listed:
            self._reader_listed = True
            self._reload_continue()

    def _reader_closed(self, _book_id: int) -> None:
        self._reader_listed = False
        self._reload_books()
        self._reload_continue()
        self._reload_libraries()

    def reload_all(self) -> None:
        self._reload_libraries()
        self._reload_shelves()
        self._reload_books()
        self._reload_continue()
        self.currentChanged.emit()
