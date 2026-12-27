"""Note sync for QML: the account (Settings) and syncing a book's note.

Each book's highlights and notes live as one note on the service. What a sync does is in
``avid/core/notesync/engine.py``; this decides when one runs and says how it went. Network
calls run on the job pool and never hold up reading or writing notes.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

import httpx
from PySide6.QtCore import Property, QEventLoop, QObject, QTimer, Signal, Slot

from avid.core import notesync
from avid.core.annotations import AnnotationStore
from avid.core.db import Database
from avid.core.libraries import BookInfo
from avid.core.notesync.document import DEFAULT_TAG
from avid.core.notesync.engine import SyncResult, store_result, sync_note
from avid.core.secrets import Secrets
from avid.ui.jobs import JobRunner

log = logging.getLogger(__name__)


def secret_name(service: str) -> str:
    return f"notesync:{service}"


class NoteSyncController(QObject):
    changed = Signal()
    # book id, state ("busy", "ok", "offline", "error"), message
    bookStatus = Signal(int, str, str)
    bookChanged = Signal(int)  # a sync changed the book's annotations here
    settled = Signal()  # no sync is running any more

    def __init__(
        self,
        db: Database,
        jobs: JobRunner,
        secrets: Secrets,
        *,
        transport: httpx.BaseTransport | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self.jobs = jobs
        self.secrets = secrets
        self.transport = transport
        self.store = AnnotationStore(db)
        self._busy = False
        self._status = ""
        self._error = False
        self._token: str | None = None
        self._running: set[int] = set()
        self._again: set[int] = set()

    # -- properties ------------------------------------------------------------------------

    def _setting(self, key: str, default: str = "") -> str:
        value = self.db.get_setting(key)
        return default if value is None else value

    def _get_service(self) -> str:
        service = self._setting("notes.service")
        return service if service in notesync.SERVICES else ""

    def _get_service_label(self) -> str:
        service = self._get_service()
        return notesync.SERVICES[service].label if service else ""

    def _get_server(self) -> str:
        return self._setting("notes.server")

    def _get_connected(self) -> bool:
        return bool(self._get_service())

    def _get_auto(self) -> bool:
        return self._setting("notes.auto", "true") == "true"

    def _get_tag(self) -> str:
        return self._setting("notes.tag", DEFAULT_TAG)

    def _get_service_choices(self) -> list[dict[str, str]]:
        return [{"value": k, "text": cls.label} for k, cls in notesync.SERVICES.items()]

    @property
    def active(self) -> bool:
        return self._get_connected() and self._get_auto()

    service = Property(str, _get_service, notify=changed)
    serviceLabel = Property(str, _get_service_label, notify=changed)
    server = Property(str, _get_server, notify=changed)
    connected = Property(bool, _get_connected, notify=changed)
    auto = Property(bool, _get_auto, notify=changed)
    tag: str = Property(str, _get_tag, notify=changed)  # type: ignore
    busy = Property(bool, lambda self: self._busy, notify=changed)
    status = Property(str, lambda self: self._status, notify=changed)
    statusIsError = Property(bool, lambda self: self._error, notify=changed)
    serviceChoices = Property("QVariantList", _get_service_choices, constant=True)  # type: ignore

    def _set_status(self, message: str, error: bool = False) -> None:
        self._status = message
        self._error = error
        self.changed.emit()

    def _secret(self, service: str) -> str:
        if self._token is None:
            self._token = self.secrets.get(secret_name(service))
        return self._token

    # -- account ---------------------------------------------------------------------------

    @Slot(str, str, str)
    def connectService(self, service: str, server: str, token: str) -> None:
        """Check the server and token, then keep them (the token in the keyring)."""
        if service not in notesync.SERVICES:
            self._set_status("Choose a note service.", True)
            return
        token = token.strip()
        if self._busy:
            return
        try:
            client = notesync.create(service, server, token, transport=self.transport)
        except notesync.NoteSyncError as exc:
            self._set_status(str(exc), True)
            return
        normalized = getattr(client, "server", server.strip())
        self._busy = True
        self._set_status("Connecting…")

        def run() -> None:
            with client:
                client.check()

        def done(_: Any) -> None:
            self._busy = False
            try:
                self.secrets.set(secret_name(service), token)
            except Exception as exc:  # the keyring refused
                self._set_status(str(exc), True)
                return
            self._token = token
            if self._get_server() != normalized or self._get_service() != service:
                self.store.clear_links(service)  # another server: its notes are others
            self.db.set_setting("notes.service", service)
            self.db.set_setting("notes.server", normalized)
            log.info("notesync: connected to %s at %s", service, normalized)
            self._set_status("")

        def failed(exc: BaseException) -> None:
            self._busy = False
            self._set_status(_message(exc), True)

        self.jobs.submit(run, done, failed)

    @Slot()
    def disconnectService(self) -> None:
        service = self._get_service()
        if service:
            self.secrets.delete(secret_name(service))
        self._token = None
        self.db.set_setting("notes.service", None)
        self._set_status("")

    @Slot(bool)
    def setAuto(self, on: bool) -> None:
        self.db.set_setting("notes.auto", "true" if on else "false")
        self.changed.emit()

    @Slot(str)
    def setTag(self, tag: str) -> None:
        tag = "-".join(tag.split()).lstrip("#")[:60]
        self.db.set_setting("notes.tag", tag or None)
        self.changed.emit()

    # -- syncing a book --------------------------------------------------------------------

    def sync(self, book: BookInfo, on_done: Callable[[], None] | None = None) -> None:
        """Sync the book's note now (a sync already running for it is followed by
        another, so the latest edits always go out)."""
        if not self._get_connected():
            return
        if book.id in self._running:
            self._again.add(book.id)
            return
        service = self._get_service()
        try:
            client = notesync.create(
                service, self._get_server(), self._secret(service), transport=self.transport
            )
        except notesync.NoteSyncError as exc:
            self.bookStatus.emit(book.id, "error", str(exc))
            return
        snapshot = self.store.list(book.id, deleted=True)
        link = self.store.link(book.id)
        if link is not None and link.service != service:
            link = None
        tag = self._get_tag()
        self._running.add(book.id)
        self.bookStatus.emit(book.id, "busy", "")

        def run() -> SyncResult:
            with client:
                return sync_note(client, book, snapshot, link, tag)

        def done(result: SyncResult) -> None:
            self._finish(book, on_done)
            if store_result(self.store, book.id, service, snapshot, result):
                self._again.add(book.id)
            if result.changed_local:
                self.bookChanged.emit(book.id)
            self.bookStatus.emit(book.id, "ok", "")
            self._next(book, on_done)
            self._settle()

        def failed(exc: BaseException) -> None:
            self._finish(book, on_done)
            log.warning("notesync: %s", exc)
            kind = getattr(exc, "kind", "")
            state = "offline" if kind == "network" else "error"
            self.bookStatus.emit(book.id, state, _message(exc))
            self._again.discard(book.id)
            self._settle()

        self.jobs.submit(run, done, failed)

    def _settle(self) -> None:
        if not self._running:
            self.settled.emit()

    def wait(self, timeout_ms: int) -> bool:
        """Let the syncs under way finish and be recorded here, for at most `timeout_ms`
        (Avid is quitting). Returns whether they did."""
        if self._running:
            loop = QEventLoop()
            self.settled.connect(loop.quit)
            QTimer.singleShot(timeout_ms, loop, loop.quit)
            loop.exec()
            self.settled.disconnect(loop.quit)
        return not self._running

    def _finish(self, book: BookInfo, on_done: Callable[[], None] | None) -> None:
        self._running.discard(book.id)
        if on_done is not None:
            on_done()

    def _next(self, book: BookInfo, on_done: Callable[[], None] | None) -> None:
        if book.id in self._again:
            self._again.discard(book.id)
            self.sync(book, on_done)


def _message(exc: BaseException) -> str:
    if isinstance(exc, notesync.NoteSyncError):
        return str(exc)
    return f"Note sync failed: {exc}"
