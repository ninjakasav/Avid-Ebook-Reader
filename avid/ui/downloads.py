"""DownloadController: the download queue behind the catalog cards, the downloads
popover and the footer badge (frames 12 and 13).

Two downloads run at a time on their own threads; progress reaches the GUI at most
ten times a second. Quitting leaves running downloads `active` with their `.part`
files, so the next start puts them back in the queue and resumes them with Range.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from avid.core.db import Database
from avid.core.downloads import (
    MAX_BYTES,
    Download,
    DownloadError,
    DownloadStore,
    destination,
    finish,
    inside,
    verify,
)
from avid.core.libraries import LibraryStore
from avid.core.opds.client import DownloadCancelled, OpdsClient, OpdsError
from avid.core.scanner import Scanner
from avid.ui.format import size_mb
from avid.ui.jobs import JobRunner
from avid.ui.models import DictListModel
from avid.ui.settings import AppSettings

log = logging.getLogger("avid.downloads")
RUNNING = 2
PROGRESS_INTERVAL = 0.1  # seconds: 10 Hz
SAVE_INTERVAL = 2.0  # seconds between writes of bytes_done to the database


class DownloadListModel(DictListModel):
    ROLES = (
        "downloadId",
        "title",
        "downloadState",
        "fraction",
        "detail",
        "error",
        "catalogId",
        "entryId",
        "bookId",
    )


class DownloadController(QObject):
    changed = Signal()  # the queue's summary: active, badge, choices
    # catalog id, entry id, state, fraction, book id: for the catalog's cards
    entryChanged = Signal(int, str, str, float, int)
    bookIndexed = Signal(int)  # library id

    def __init__(
        self,
        db: Database,
        scanner: Scanner,
        jobs: JobRunner,
        client_for: Callable[[int], OpdsClient | None],
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self._saved = AppSettings(db)
        self.scanner = scanner
        self.jobs = jobs
        self.store = DownloadStore(db)
        self.libraries = LibraryStore(db)
        self._client_for = client_for
        self._model = DownloadListModel(self)
        self._pool = ThreadPoolExecutor(RUNNING, thread_name_prefix="avid-download")
        self._running: dict[int, threading.Event] = {}
        self._cancelled: set[int] = set()
        self._progress: dict[int, tuple[int, int | None]] = {}
        self._stopping = False
        self.store.requeue_interrupted()
        self._reload()

    # -- properties ----------------------------------------------------------------------

    def _get_model(self) -> DownloadListModel:
        return self._model

    def _get_busy(self) -> bool:
        return any(r["downloadState"] in ("queued", "active", "failed") for r in self._model.rows)

    def _get_library_id(self) -> int:
        ids = [lib.id for lib in self.libraries.list()]
        saved = self._saved.download_library
        return saved if saved in ids else (ids[0] if ids else -1)

    def _get_choices(self) -> list[dict[str, Any]]:
        return [{"value": lib.id, "text": lib.name} for lib in self.libraries.list()]

    model: DownloadListModel = Property(QObject, _get_model, constant=True)  # type: ignore
    busy: bool = Property(bool, _get_busy, notify=changed)  # type: ignore
    libraryId: int = Property(int, _get_library_id, notify=changed)  # type: ignore
    libraryChoices: list = Property("QVariantList", _get_choices, notify=changed)  # type: ignore

    # -- actions -------------------------------------------------------------------------

    @Slot(int)
    def setLibrary(self, library_id: int) -> None:
        """The "Save to" choice; remembered for next time."""
        self._saved.download_library = library_id
        self.changed.emit()

    def libraries_changed(self) -> None:
        self.changed.emit()

    def enqueue(
        self,
        *,
        catalog_id: int,
        catalog_name: str,
        entry_id: str,
        title: str,
        authors: str,
        url: str,
        mime: str,
        fmt: str,
        size: int | None,
    ) -> str:
        """Queue a book for the "Save to" library. Returns an error, or "" when queued."""
        if self.store.open_for(catalog_id, entry_id) is not None:
            return ""  # already queued, running or failed (Retry is on the card)
        library = self.libraries.get(self._get_library_id())
        if library is None:
            return "Add a library to save books into."
        root = Path(library.root_path)
        if not root.is_dir():
            return f"{library.name} is offline."
        try:
            rel = destination(root, catalog_name, title, authors, fmt)
        except DownloadError as exc:
            return str(exc)
        item = self.store.add(
            catalog_id=catalog_id,
            catalog_name=catalog_name,
            entry_id=entry_id,
            title=title,
            authors=authors,
            url=url,
            mime=mime,
            fmt=fmt,
            library_id=library.id,
            dest_rel_path=rel,
            size=size,
        )
        log.info("queued %s → %s", title, rel)
        self._reload()
        self._announce(item)
        self._pump()
        return ""

    @Slot(int)
    def cancel(self, download_id: int) -> None:
        item = self.store.get(download_id)
        if item is None or item.state not in ("queued", "active", "failed"):
            return
        event = self._running.get(download_id)
        if event is not None:  # the worker stops, then _finished tidies up
            self._cancelled.add(download_id)
            event.set()
            return
        self._remove_part(item)
        self.store.update(download_id, state="cancelled", bytes_done=0)
        self._reload()
        self._announce(self.store.get(download_id))

    @Slot(int)
    def retry(self, download_id: int) -> None:
        item = self.store.get(download_id)
        if item is None or item.state != "failed":
            return
        self.store.update(download_id, state="queued", error="")
        self._reload()
        self._announce(self.store.get(download_id))
        self._pump()

    @Slot(int, str)
    def cancelEntry(self, catalog_id: int, entry_id: str) -> None:
        item = self.store.open_for(catalog_id, entry_id)
        if item is not None:
            self.cancel(item.id)

    @Slot(int, str)
    def retryEntry(self, catalog_id: int, entry_id: str) -> None:
        item = self.store.open_for(catalog_id, entry_id)
        if item is not None:
            self.retry(item.id)

    @Slot()
    def clearFinished(self) -> None:
        self.store.clear_finished()
        self._reload()

    def state_for(self, catalog_id: int, entry_id: str) -> tuple[str, float]:
        """("queued" | "active" | "failed" | "", fraction) for a catalog card."""
        item = self.store.open_for(catalog_id, entry_id)
        if item is None:
            return "", 0.0
        done, total = self._progress.get(item.id, (item.bytes_done, item.bytes_total))
        return item.state, (done / total if total else 0.0)

    # -- running -------------------------------------------------------------------------

    def start(self) -> None:
        """Start what is queued (call once the UI is up)."""
        self._pump()

    def _pump(self) -> None:
        if self._stopping:
            return
        for item in self.store.list():
            if len(self._running) >= RUNNING:
                break
            if item.state != "queued" or item.id in self._running:
                continue
            event = threading.Event()
            self._running[item.id] = event
            self.store.update(item.id, state="active", error="")
            self._reload()
            self._announce(self.store.get(item.id))
            self._pool.submit(self._work, item, event)

    def _work(self, item: Download, cancel: threading.Event) -> None:
        """On a download thread: fetch, check, move into place, index."""
        outcome: tuple[str, Any] = ("failed", "")
        try:
            outcome = ("done", self._fetch(item, cancel))
        except DownloadCancelled:
            outcome = ("cancelled", None)
        except (OpdsError, DownloadError) as exc:
            outcome = ("failed", _message(exc))
        except Exception as exc:
            log.exception("download %s failed", item.title)
            outcome = ("failed", str(exc) or type(exc).__name__)
        if not self._stopping:
            self.jobs.on_gui(lambda: self._finished(item.id, *outcome))

    def _fetch(self, item: Download, cancel: threading.Event) -> tuple[str, int | None]:
        library = self.libraries.get(item.library_id or -1)
        if library is None:
            raise DownloadError("the library was removed")
        root = Path(library.root_path)
        if not root.is_dir():
            raise DownloadError(f"{library.name} is offline")
        if item.catalog_id is None:
            raise DownloadError("the catalog was removed")
        client = self._client_for(item.catalog_id)
        if client is None:
            raise DownloadError("the catalog was removed")
        part = root / (item.dest_rel_path + ".part")
        if not inside(root, part):
            raise DownloadError("the file name would leave the library")
        part.parent.mkdir(parents=True, exist_ok=True)
        if not inside(root, part.parent):  # a symlinked folder pointing elsewhere
            raise DownloadError("the file name would leave the library")
        last = 0.0

        def progress(done: int, total: int | None) -> None:
            nonlocal last
            now = time.monotonic()
            if now - last >= PROGRESS_INTERVAL:
                last = now
                self.jobs.on_gui(lambda: self._moved(item.id, done, total))

        got = client.download(item.url, part, limit=MAX_BYTES, progress=progress, cancel=cancel)
        self.jobs.on_gui(lambda: self._moved(item.id, got.size, got.size))
        try:
            ext = verify(part, item.format, got.content_type)
        except DownloadError:
            part.unlink(missing_ok=True)  # not a book: don't resume it
            raise
        rel = finish(root, item.dest_rel_path, ext)
        log.info("saved %s → %s (%s bytes)", item.title, rel, f"{got.size:,}")
        book_id = self.scanner.index_file(library.id, rel)
        return rel, book_id

    def _moved(self, download_id: int, done: int, total: int | None) -> None:
        previous = self._progress.get(download_id)
        self._progress[download_id] = (done, total)
        item = next((r for r in self._model.rows if r["downloadId"] == download_id), None)
        if item is None:
            return
        fraction = done / total if total else 0.0
        self._model.update_where(
            "downloadId",
            download_id,
            fraction=fraction,
            detail=self._detail_active(done, total, item["libraryName"]),
        )
        self.entryChanged.emit(item["catalogId"], item["entryId"], "active", fraction, -1)
        saved_at = item.get("savedAt", 0.0)
        if previous is None or time.monotonic() - saved_at > SAVE_INTERVAL:
            item["savedAt"] = time.monotonic()
            self.store.update(download_id, bytes_done=done, bytes_total=total)

    def _finished(self, download_id: int, state: str, value: Any) -> None:
        self._running.pop(download_id, None)
        self._progress.pop(download_id, None)
        item = self.store.get(download_id)
        if item is None:
            self._pump()
            return
        if state == "done":
            rel, book_id = value
            self.store.update(
                download_id, state="done", dest_rel_path=rel, book_id=book_id, error=""
            )
            if item.library_id is not None:
                self.bookIndexed.emit(item.library_id)
        elif state == "cancelled":
            self._cancelled.discard(download_id)
            self._remove_part(item)
            self.store.update(download_id, state="cancelled", bytes_done=0)
        else:
            if download_id in self._cancelled:  # cancelled while it was failing
                self._cancelled.discard(download_id)
                self._remove_part(item)
                self.store.update(download_id, state="cancelled")
            else:
                self.store.update(download_id, state="failed", error=value)
                log.info("download %s failed: %s", item.title, value)
        self._reload()
        self._announce(self.store.get(download_id))
        self._pump()

    def _remove_part(self, item: Download) -> None:
        library = self.libraries.get(item.library_id or -1)
        if library is None:
            return
        root = Path(library.root_path)
        part = root / (item.dest_rel_path + ".part")
        if inside(root, part):
            part.unlink(missing_ok=True)

    # -- rows ----------------------------------------------------------------------------

    def _announce(self, item: Download | None) -> None:
        if item is None or item.catalog_id is None:
            return
        done, total = self._progress.get(item.id, (item.bytes_done, item.bytes_total))
        state = "inLibrary" if item.state == "done" and item.book_id else item.state
        if item.state in ("cancelled",) or (item.state == "done" and not item.book_id):
            state = ""
        fraction = done / total if total else 0.0
        self.entryChanged.emit(item.catalog_id, item.entry_id, state, fraction, item.book_id or -1)

    def _reload(self) -> None:
        names = {lib.id: lib.name for lib in self.libraries.list()}
        rows = []
        for item in self.store.list():
            library = names.get(item.library_id or -1, "a removed library")
            done, total = self._progress.get(item.id, (item.bytes_done, item.bytes_total))
            rows.append(
                {
                    "downloadId": item.id,
                    "title": item.title,
                    "downloadState": item.state,
                    "fraction": done / total if total else 0.0,
                    "detail": self._detail(item, library, done, total),
                    "error": item.error,
                    "catalogId": item.catalog_id if item.catalog_id is not None else -1,
                    "entryId": item.entry_id,
                    "bookId": item.book_id if item.book_id is not None else -1,
                    "libraryName": library,
                }
            )
        self._model.set_rows(rows)
        self.changed.emit()

    def _detail(self, item: Download, library: str, done: int, total: int | None) -> str:
        if item.state == "active":
            return self._detail_active(done, total, library)
        if item.state == "queued":
            return f"Queued · to {library}"
        if item.state == "failed":
            return f"Failed · {item.error}"
        if item.state == "cancelled":
            return "Cancelled"
        folder = " › ".join(Path(item.dest_rel_path).parent.parts)
        return f"Saved to {library} › {folder}" if folder else f"Saved to {library}"

    @staticmethod
    def _detail_active(done: int, total: int | None, library: str) -> str:
        if done == 0:
            return f"Starting · to {library}"
        if total:
            return f"{size_mb(done)} of {size_mb(total)} MB · to {library}"
        return f"{size_mb(done)} MB · to {library}"

    def shutdown(self) -> None:
        """Stop without cancelling: running downloads resume on the next start."""
        self._stopping = True
        for event in self._running.values():
            event.set()
        self._pool.shutdown(wait=True, cancel_futures=True)


def _message(exc: Exception) -> str:
    text = str(exc).strip() or type(exc).__name__
    if isinstance(exc, OpdsError) and exc.kind == "auth":
        return "sign-in required"
    return text.rstrip(".")
