"""KOReader sync for QML: the account (Settings) and pulling and pushing progress.

The account is a server, a user name and the password's MD5 (KOReader's "key"), kept in
the system keyring. Network calls run on the job pool and never hold up reading: a
failure is remembered in `status` for Settings and logged, and the next push retries.
"""

from __future__ import annotations

import logging
import os
import platform
import time
from collections.abc import Callable
from typing import Any

import httpx
from PySide6.QtCore import Property, QObject, Signal, Slot

from avid.core import kosync
from avid.core.db import Database
from avid.core.kosync import KosyncClient, KosyncError, Progress
from avid.core.opds.catalogs import Secrets
from avid.ui.jobs import JobRunner

log = logging.getLogger(__name__)

SECRET = "kosync"
PUSH_INTERVAL = 30.0  # seconds between pushes while reading; closing always pushes

# Formats whose positions convert to KOReader's XPointers. KOReader's FB2 and MOBI
# documents aren't split like foliate's sections, so those sync by percentage only.
XPOINTER_FORMATS = ("epub", "kepub")


def default_device_name() -> str:
    return platform.node() or "Avid"


class SyncController(QObject):
    changed = Signal()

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
        self._busy = False
        self._status = ""
        self._error = False
        self._hashes: dict[str, tuple[int, float, str]] = {}
        self._pushed: dict[str, tuple[float, str, float]] = {}  # doc → (time, where, %)
        self._key: str | None = None  # the keyring's copy, read once
        if not db.get_setting("sync.deviceId"):
            db.set_setting("sync.deviceId", kosync.new_device_id())

    # -- properties ------------------------------------------------------------------------

    def _setting(self, key: str, default: str = "") -> str:
        value = self.db.get_setting(key)
        return default if value is None else value

    def _get_server(self) -> str:
        return self._setting("sync.server", kosync.DEFAULT_SERVER)

    def _get_username(self) -> str:
        return self._setting("sync.username")

    def _get_signed_in(self) -> bool:
        return bool(self._get_username())

    def _get_device_name(self) -> str:
        return self._setting("sync.device") or default_device_name()

    def _get_auto(self) -> bool:
        return self._setting("sync.auto", "true") == "true"

    def _get_busy(self) -> bool:
        return self._busy

    def _get_status(self) -> str:
        return self._status

    def _get_status_is_error(self) -> bool:
        return self._error

    @property
    def device_id(self) -> str:
        return self._setting("sync.deviceId")

    @property
    def active(self) -> bool:
        return self._get_signed_in() and self._get_auto()

    server = Property(str, _get_server, notify=changed)
    username = Property(str, _get_username, notify=changed)
    signedIn = Property(bool, _get_signed_in, notify=changed)
    deviceName = Property(str, _get_device_name, notify=changed)
    auto = Property(bool, _get_auto, notify=changed)
    busy = Property(bool, _get_busy, notify=changed)
    status = Property(str, _get_status, notify=changed)
    statusIsError = Property(bool, _get_status_is_error, notify=changed)

    def _set_status(self, message: str, error: bool = False) -> None:
        self._status = message
        self._error = error
        self.changed.emit()

    def _client(self, server: str | None = None, username: str | None = None) -> KosyncClient:
        return KosyncClient(
            server if server is not None else self._get_server(),
            username if username is not None else self._get_username(),
            self._secret(),
            transport=self.transport,
        )

    def _secret(self) -> str:
        if self._key is None:
            self._key = self.secrets.get(SECRET)
        return self._key

    # -- account ---------------------------------------------------------------------------

    @Slot(str, str, str)
    def signIn(self, server: str, username: str, password: str) -> None:
        self._account(server, username, password, register=False)

    @Slot(str, str, str)
    def register(self, server: str, username: str, password: str) -> None:
        self._account(server, username, password, register=True)

    def _account(self, server: str, username: str, password: str, *, register: bool) -> None:
        server = kosync.normalize_server(server) or kosync.DEFAULT_SERVER
        username = username.strip()
        if not username or not password:
            self._set_status("Enter a user name and a password.", True)
            return
        if self._busy:
            return
        key = kosync.password_key(password)
        self._busy = True
        self._set_status("Registering…" if register else "Signing in…")
        transport = self.transport

        def run() -> None:
            with KosyncClient(server, username, key, transport=transport) as client:
                if register:
                    client.register(key)
                client.authorize()

        def done(_: Any) -> None:
            self._busy = False
            try:
                self.secrets.set(SECRET, key)
                self._key = key
            except Exception as exc:  # the keyring refused
                self._set_status(str(exc), True)
                return
            self.db.set_setting("sync.server", server)
            self.db.set_setting("sync.username", username)
            log.info("kosync: signed in to %s", server)
            self._set_status("")  # Settings says who is signed in

        def failed(exc: BaseException) -> None:
            self._busy = False
            message = str(exc) if isinstance(exc, KosyncError) else f"Sign-in failed: {exc}"
            self._set_status(message, True)

        self.jobs.submit(run, done, failed)

    @Slot()
    def signOut(self) -> None:
        self.secrets.delete(SECRET)
        self._key = None
        self.db.set_setting("sync.username", None)
        self._pushed.clear()
        self._set_status("")

    @Slot(str)
    def setDeviceName(self, name: str) -> None:
        name = " ".join(name.split())[:60]
        self.db.set_setting("sync.device", name or None)
        self.changed.emit()

    @Slot(bool)
    def setAuto(self, on: bool) -> None:
        self.db.set_setting("sync.auto", "true" if on else "false")
        self.changed.emit()

    # -- progress --------------------------------------------------------------------------

    def document(self, path: str) -> str | None:
        """The book's KOReader document id, cached by size and mtime."""
        try:
            st = os.stat(path)
        except OSError:
            return None
        cached = self._hashes.get(path)
        if cached and cached[:2] == (st.st_size, st.st_mtime):
            return cached[2]
        try:
            digest = kosync.partial_md5(path)
        except OSError:
            return None
        self._hashes[path] = (st.st_size, st.st_mtime, digest)
        return digest

    def pull(self, path: str, on_progress: Callable[[Progress], None]) -> None:
        """Fetch the book's progress from the server; `on_progress` gets it (on the GUI
        thread) only when another device saved it."""
        if not self.active:
            return
        document = self.document(path)
        if document is None:
            return
        try:
            client = self._client()
        except KosyncError as exc:
            self._set_status(str(exc), True)
            return
        device_id = self.device_id

        def run() -> Progress | None:
            with client:
                return client.get_progress(document)

        def done(progress: Progress | None) -> None:
            if progress is not None and progress.device_id != device_id:
                on_progress(progress)

        self.jobs.submit(run, done, self._failed)

    def push(self, path: str, position: str, percentage: float, *, force: bool = False) -> None:
        """Send the book's progress, at most every PUSH_INTERVAL unless `force`, and not
        again when nothing changed."""
        if not self.active or not position:
            return
        document = self.document(path)
        if document is None:
            return
        now = time.monotonic()
        last = self._pushed.get(document)
        if last is not None:
            when, where, pct = last
            if where == position and abs(pct - percentage) < 1e-4:
                return
            if not force and now - when < PUSH_INTERVAL:
                return
        self._pushed[document] = (now, position, percentage)
        try:
            client = self._client()
        except KosyncError as exc:
            self._set_status(str(exc), True)
            return
        device, device_id = self._get_device_name(), self.device_id

        def run() -> None:
            with client:
                client.update_progress(document, position, percentage, device, device_id)

        def done(_: Any) -> None:
            if self._error:
                self._set_status("")

        def failed(exc: BaseException) -> None:
            self._pushed.pop(document, None)  # try again on the next page
            self._failed(exc)

        self.jobs.submit(run, done, failed)

    def _failed(self, exc: BaseException) -> None:
        log.warning("kosync: %s", exc)
        if isinstance(exc, KosyncError):
            self._set_status(str(exc), True)
        else:
            self._set_status(f"Sync failed: {exc}", True)
