"""Running library scans in the background, and watching folders for changes."""

from __future__ import annotations

import logging
import threading
import time
from concurrent.futures import Future
from dataclasses import dataclass, field

from PySide6.QtCore import QObject, QTimer, Signal, Slot

from avid.core.libraries import LibraryStore
from avid.core.scanner import Scanner
from avid.ui.jobs import JobRunner

log = logging.getLogger(__name__)

WATCH_DEBOUNCE_MS = 2000
LIVE_REFRESH_SECONDS = 1.0


@dataclass
class Scan:
    cancel: threading.Event = field(default_factory=threading.Event)
    future: Future | None = None
    done: int = 0
    total: int = 0
    refreshed: float = float("-inf")  # when booksArrived was last sent
    again: bool = False  # asked for once more while running


class ScanCoordinator(QObject):
    # Each with the library's id
    started = Signal(int)
    progressed = Signal(int)
    booksArrived = Signal(int)  # about once a second while a scan runs
    finished = Signal(int)  # also when it failed; not when the library was removed

    def __init__(
        self,
        store: LibraryStore,
        scanner: Scanner,
        jobs: JobRunner,
        *,
        watch: bool,
        parent: QObject,
    ) -> None:
        super().__init__(parent)
        self._store = store
        self._scanner = scanner
        self._jobs = jobs
        self._running: dict[int, Scan] = {}
        self._touched: set[int] = set()  # libraries whose folders changed on disk
        self._timer = QTimer(self, singleShot=True, interval=WATCH_DEBOUNCE_MS)
        self._timer.timeout.connect(self._rescan_touched)
        self._watcher = None
        if watch:
            from avid.ui.watcher import LibraryWatcher

            self._watcher = LibraryWatcher(lambda lid: jobs.on_gui(lambda: self._touch(lid)))

        # A scan interrupted by a crash or a kill leaves its library marked 'scanning'.
        for lib in store.list():
            if lib.status == "scanning":
                store.set_status(lib.id, "ready")

    def progress(self, library_id: int) -> tuple[int, int] | None:
        """Files done and in total while the library is being scanned, else None."""
        scan = self._running.get(library_id)
        return (scan.done, scan.total) if scan else None

    @Slot()
    def rescanAll(self) -> None:
        for lib in self._store.list():
            self.rescan(lib.id)

    @Slot(int)
    def rescan(self, library_id: int) -> None:
        running = self._running.get(library_id)
        if running is not None:
            running.again = True
            return
        if self._store.get(library_id) is None:
            return
        scan = self._running[library_id] = Scan()
        self.started.emit(library_id)

        def progress(done: int, total: int) -> None:
            self._jobs.on_gui(lambda: self._progressed(library_id, done, total))

        scan.future = self._jobs.submit(
            lambda: self._scanner.scan(library_id, progress=progress, cancel=scan.cancel),
            lambda _result: self._finished(library_id),
            lambda exc: self._finished(library_id, exc),
        )

    def _progressed(self, library_id: int, done: int, total: int) -> None:
        scan = self._running.get(library_id)
        if scan is None:
            return
        scan.done, scan.total = done, total
        self.progressed.emit(library_id)
        now = time.monotonic()
        if now - scan.refreshed > LIVE_REFRESH_SECONDS:
            scan.refreshed = now
            self.booksArrived.emit(library_id)

    def _finished(self, library_id: int, error: BaseException | None = None) -> None:
        scan = self._running.pop(library_id, None)
        if error is not None:
            log.error("scanning library %d failed", library_id, exc_info=error)
        if self._store.get(library_id) is None:  # removed meanwhile
            return
        self.finished.emit(library_id)
        if scan is not None and scan.again:
            self.rescan(library_id)

    def stop(self, library_id: int) -> None:
        """Cancel the library's scan, if one runs, and wait until it has ended."""
        scan = self._running.get(library_id)
        if scan is not None and scan.future is not None:
            scan.cancel.set()
            scan.future.result()

    # -- watching --------------------------------------------------------------------------

    def watch(self, folders: dict[int, str]) -> None:
        """Rescan exactly these libraries (id → folder) when their files change."""
        if self._watcher is not None:
            self._watcher.set_watched(folders)

    def _touch(self, library_id: int) -> None:
        self._touched.add(library_id)
        self._timer.start()

    def _rescan_touched(self) -> None:
        touched, self._touched = self._touched, set()
        for library_id in touched:
            self.rescan(library_id)

    def shutdown(self) -> None:
        for scan in self._running.values():
            scan.cancel.set()
        if self._watcher is not None:
            self._watcher.stop()
