"""AppController: builds the parts of the interface's Python side and connects them.
QML reaches every part through its properties."""

from __future__ import annotations

import httpx
from PySide6.QtCore import Property, QObject, Slot

from avid import __version__
from avid.core.covers import CoverCache
from avid.core.db import Database
from avid.core.libraries import LibraryStore
from avid.core.opds.catalogs import CatalogStore
from avid.core.scanner import Scanner
from avid.core.secrets import Secrets
from avid.ui.appearance import AppearanceController
from avid.ui.catalogs.clients import CatalogClients
from avid.ui.catalogs.controller import CatalogController
from avid.ui.downloads import DownloadController
from avid.ui.export import NotesExporter
from avid.ui.highlights import HighlightSync
from avid.ui.jobs import JobRunner
from avid.ui.koreader import KoreaderSyncController
from avid.ui.library.browser import LibraryBrowser
from avid.ui.library.manager import LibraryManager
from avid.ui.library.scans import ScanCoordinator
from avid.ui.notesync import NoteSyncController
from avid.ui.reader.controller import ReaderController
from avid.ui.window import WindowSettings

NOTES_QUIT_MS = 4000  # how long quitting waits for a note sync


class AppController(QObject):
    def __init__(
        self,
        db: Database,
        covers: CoverCache,
        jobs: JobRunner | None = None,
        *,
        watch: bool = True,
        secrets: Secrets | None = None,
        opds_transport: httpx.BaseTransport | None = None,
        koreader_transport: httpx.BaseTransport | None = None,
        notes_transport: httpx.BaseTransport | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self.jobs = jobs = jobs or JobRunner(parent=self)
        secrets = secrets or Secrets(memory=True)
        scanner = Scanner(db, covers)
        store = LibraryStore(db)

        self._window = WindowSettings(db, self)
        self._appearance = AppearanceController(db, self)
        self._scans = ScanCoordinator(store, scanner, jobs, watch=watch, parent=self)
        self._libraries = LibraryManager(store, self._scans, jobs, self)
        self._browser = LibraryBrowser(db, self._libraries, covers.directory, self)
        self._koreader = KoreaderSyncController(
            db, jobs, secrets, transport=koreader_transport, parent=self
        )
        self._notesync = NoteSyncController(
            db, jobs, secrets, transport=notes_transport, parent=self
        )
        self._reader = ReaderController(db, self._koreader, self._notesync, self)
        self._highlights = HighlightSync(db, jobs, self._koreader, self._reader, self)
        self._exporter = NotesExporter(db, self)
        clients = CatalogClients(CatalogStore(db, secrets), transport=opds_transport)
        self._downloads = DownloadController(db, scanner, jobs, clients.get, parent=self)
        self._catalogs = CatalogController(db, jobs, clients, self._downloads, self)

        self._listed = False  # the open book is in "Continue reading"
        self._reader.changed.connect(self._book_opened)
        self._reader.closed.connect(self._book_closed)
        self._notesync.bookChanged.connect(self._notes_synced)
        self._appearance.changed.connect(self._follow_appearance)
        self._follow_appearance()
        self._downloads.bookIndexed.connect(self._libraries.books_changed)
        self._libraries.listChanged.connect(self._downloads.libraries_changed)
        self._browser.chosen.connect(self._catalogs.deselect)  # it takes the catalog's place
        self._catalogs.changed.connect(self._browser.currentChanged)

    # Annotated with the value type, so Python callers (and pyright) see what QML sees.
    libraries: LibraryManager = Property(QObject, lambda self: self._libraries, constant=True)  # type: ignore
    browser: LibraryBrowser = Property(QObject, lambda self: self._browser, constant=True)  # type: ignore
    scans: ScanCoordinator = Property(QObject, lambda self: self._scans, constant=True)  # type: ignore
    reader: ReaderController = Property(QObject, lambda self: self._reader, constant=True)  # type: ignore
    highlightSync: HighlightSync = Property(  # type: ignore
        QObject, lambda self: self._highlights, constant=True
    )
    exporter: NotesExporter = Property(QObject, lambda self: self._exporter, constant=True)  # type: ignore
    catalogs: CatalogController = Property(QObject, lambda self: self._catalogs, constant=True)  # type: ignore
    downloads: DownloadController = Property(QObject, lambda self: self._downloads, constant=True)  # type: ignore
    koreaderSync: KoreaderSyncController = Property(  # type: ignore
        QObject, lambda self: self._koreader, constant=True
    )
    noteSync: NoteSyncController = Property(QObject, lambda self: self._notesync, constant=True)  # type: ignore
    appearance: AppearanceController = Property(  # type: ignore
        QObject, lambda self: self._appearance, constant=True
    )
    window: WindowSettings = Property(QObject, lambda self: self._window, constant=True)  # type: ignore
    version: str = Property(str, lambda _: __version__, constant=True)  # type: ignore

    # -- between the parts -----------------------------------------------------------------

    def _follow_appearance(self) -> None:
        look = self._appearance
        self._reader.settings.follow_appearance(look.resolved_mode, look.colors)

    def _book_opened(self) -> None:
        if self._reader.active and not self._listed:
            self._listed = True
            self._browser.reload_continue()

    def _book_closed(self, _book_id: int) -> None:
        self._listed = False
        self._libraries.reload()  # how many books have been opened
        self._browser.refresh()

    def _notes_synced(self, _book_id: int) -> None:
        if not self._reader.active:  # an open book's counts are read when it closes
            self._browser.refresh()

    @Slot()
    def shutdown(self) -> None:
        self._reader.save_now()  # before the job pool stops, so the last push goes out
        self._highlights.flush()
        self._scans.shutdown()
        self._downloads.shutdown()
        self._catalogs.shutdown()
        self._notesync.wait(NOTES_QUIT_MS)  # so a note written just now isn't left behind
        self.jobs.shutdown()
