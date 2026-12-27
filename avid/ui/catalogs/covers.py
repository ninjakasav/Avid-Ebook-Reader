"""Catalog covers, fetched by Avid's own threads into a cache folder and shown as files.

An image provider written in Python would run on Qt's image thread and can deadlock with
the GUI thread over the GIL (it froze the catalog view once).
"""

from __future__ import annotations

import hashlib
import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from PySide6.QtCore import QObject, Signal

from avid.core.net import loggable
from avid.ui.catalogs.clients import CatalogClients
from avid.ui.format import file_url
from avid.ui.jobs import JobRunner

log = logging.getLogger("avid.opds")
WORKERS = 4


class CoverFetcher(QObject):
    arrived = Signal(str, str)  # a row's coverKey, and its new coverSource

    def __init__(
        self, clients: CatalogClients, jobs: JobRunner, directory: Path, parent: QObject
    ) -> None:
        super().__init__(parent)
        self._clients = clients
        self._jobs = jobs
        self._directory = directory
        directory.mkdir(parents=True, exist_ok=True)
        self._pool = ThreadPoolExecutor(WORKERS, thread_name_prefix="avid-cover")
        self._wanted: dict[str, tuple[int, str]] = {}  # key → catalog, URL; for this page
        self._pending: set[str] = set()  # in the pool
        self._failed: set[str] = set()
        self._closed = False

    def fields(self, url: str) -> dict[str, str]:
        """A row's cover fields: the file if it is here already, and what to fetch if not.
        Safe on any thread."""
        if not url or urlsplit(url).scheme not in ("http", "https"):
            return {"coverSource": "", "coverKey": "", "coverUrl": ""}
        key = hashlib.sha1(url.encode()).hexdigest()[:24]
        return {"coverSource": file_url(self._file(key)), "coverKey": key, "coverUrl": url}

    def want(self, catalog_id: int, rows: list[dict[str, Any]]) -> None:
        """Fetch the covers these rows are missing; `arrived` reports each one."""
        for row in rows:
            key = row["coverKey"]
            if not key or row["coverSource"] or key in self._failed:
                continue
            found = self._file(key)  # saved since the row was made
            if found is not None:
                self.arrived.emit(key, file_url(found))
                continue
            self._wanted[key] = (catalog_id, row["coverUrl"])
            if key not in self._pending:
                self._submit(key)

    def leave(self) -> None:
        """Another page is coming: skip the covers still waiting their turn."""
        self._wanted = {}

    def shutdown(self) -> None:
        self._closed = True  # a cover on its way may arrive after this object is gone
        self.leave()
        self._pool.shutdown(wait=False, cancel_futures=True)

    def _file(self, key: str) -> Path | None:
        return next(iter(self._directory.glob(f"{key}.*")), None)

    def _submit(self, key: str) -> None:
        self._pending.add(key)
        self._pool.submit(self._fetch, key, *self._wanted[key])

    def _fetch(self, key: str, catalog_id: int, url: str) -> None:
        if key not in self._wanted:
            self._jobs.on_gui(lambda: self._skipped(key))
            return
        path: Path | None = None
        try:
            client = self._clients.get(catalog_id)
            path = self._store(key, client.image(url) if client else b"")
        except Exception as exc:  # the generated cover stays
            log.debug("cover %s: %s", loggable(url), exc)
        self._jobs.on_gui(lambda: self._fetched(key, path))

    def _store(self, key: str, data: bytes) -> Path | None:
        kind = image_kind(data)
        if not kind:
            return None
        path = self._directory / f"{key}.{kind}"
        partial = path.with_suffix(".part")
        partial.write_bytes(data)
        partial.replace(path)
        return path

    def _skipped(self, key: str) -> None:
        self._pending.discard(key)
        if key in self._wanted:  # the page came back meanwhile
            self._submit(key)

    def _fetched(self, key: str, path: Path | None) -> None:
        if self._closed:
            return
        self._pending.discard(key)
        if path is None:
            self._failed.add(key)
        else:
            self.arrived.emit(key, file_url(path))


def image_kind(data: bytes) -> str:
    """The file extension for image bytes, or "" when they are not a known image."""
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    return ""
