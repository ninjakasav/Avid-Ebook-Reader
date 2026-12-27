"""The saved catalogs: adding, testing, signing in, and how each one last answered."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from avid.core.net import plain_http_to_public
from avid.core.opds.catalogs import CatalogError, default_name, normalize_url
from avid.core.opds.client import Probe, probe
from avid.ui.catalogs.clients import CatalogClients
from avid.ui.catalogs.rows import CatalogListModel, catalog_row
from avid.ui.format import count_text, sentence
from avid.ui.jobs import JobRunner


class CatalogAccounts(QObject):
    tested = Signal(dict)  # the answer to test()
    signInFinished = Signal(dict)  # ok, catalogId, error
    added = Signal(int)  # catalog id
    removed = Signal(int)
    signedIn = Signal(int)

    def __init__(self, clients: CatalogClients, jobs: JobRunner, parent: QObject) -> None:
        super().__init__(parent)
        self.store = clients.store
        self._clients = clients
        self._jobs = jobs
        self._model = CatalogListModel(self)
        self._test_token = 0
        self.reload()

    model: CatalogListModel = Property(QObject, lambda self: self._model, constant=True)  # type: ignore

    def reload(self) -> None:
        self._model.set_rows(catalog_row(c) for c in self.store.list())

    def mark(self, catalog_id: int, status: str, error: str = "", version: str = "") -> None:
        """Remember how the catalog answered, for the sidebar."""
        catalog = self.store.get(catalog_id)
        if catalog is None:
            return
        same_version = not version or catalog.version == version
        if catalog.status == status and catalog.error == error and same_version:
            return
        self.store.set_status(catalog_id, status, error, version)
        self.reload()

    # -- adding ----------------------------------------------------------------------------

    @Slot(str, result=bool)
    def insecure(self, url: str) -> bool:
        """Sign-in over plain http to a host outside the local network (frame 10)."""
        candidate = url.strip()
        if candidate and "://" not in candidate:
            return False  # becomes https
        return plain_http_to_public(candidate)

    @Slot(str, str, str)
    def test(self, url: str, username: str, password: str) -> None:
        """Probe a feed for the add dialog; answers with `tested`."""
        self._test_token += 1
        token = self._test_token
        try:
            target = normalize_url(url)
        except CatalogError as exc:
            self.tested.emit({"ok": False, "url": url, "error": str(exc), "authRequired": False})
            return

        def done(result: Probe) -> None:
            if token == self._test_token:
                self.tested.emit(_answer(url, target, result))

        self._jobs.submit(self._probe(target, username, password), done)

    @Slot(str, str, str, str, str, result=str)
    def add(self, url: str, name: str, username: str, password: str, version: str) -> str:
        """Save a catalog and open it. Returns an error message, or "" on success."""
        try:
            catalog = self.store.add(
                url, name, version=version, username=username, password=password
            )
        except CatalogError as exc:
            return sentence(str(exc))
        self.reload()
        self.added.emit(catalog.id)
        return ""

    # -- changing --------------------------------------------------------------------------

    @Slot(int)
    def remove(self, catalog_id: int) -> None:
        self.store.remove(catalog_id)
        self._clients.drop(catalog_id)
        self.removed.emit(catalog_id)
        self.reload()

    @Slot(int, str, str)
    def signIn(self, catalog_id: int, username: str, password: str) -> None:
        """Check new credentials, and keep them when the server accepts them."""
        catalog = self.store.get(catalog_id)
        if catalog is None:
            return

        def done(result: Probe) -> None:
            error = result.error
            if result.ok:
                error = self._keep(catalog_id, username, password, result.version)
            self.signInFinished.emit(
                {
                    "ok": result.ok and not error,
                    "catalogId": catalog_id,
                    "error": sentence(error),
                }
            )

        self._jobs.submit(self._probe(catalog.url, username, password), done)

    def _keep(self, catalog_id: int, username: str, password: str, version: str) -> str:
        """Returns why the password couldn't be kept, or ""."""
        try:
            self.store.set_credentials(catalog_id, username, password)
        except CatalogError as exc:  # the keyring refused
            return str(exc)
        self.store.set_status(catalog_id, "ok", version=version)
        self._clients.drop(catalog_id)
        self.reload()
        self.signedIn.emit(catalog_id)
        return ""

    def _probe(self, url: str, username: str, password: str):
        transport = self._clients.transport
        return lambda: probe(url, username, password, transport=transport)


def _answer(typed: str, target: str, result: Probe) -> dict[str, Any]:
    summary = ""
    if result.ok:
        parts = ["Connected", result.version]
        if result.count:
            parts.append(count_text(result.count, "book"))
        summary = " · ".join(parts)
    return {
        "ok": result.ok,
        "url": target,
        "input": typed,
        "summary": summary,
        "error": sentence(result.error),
        "authRequired": result.auth_required,
        "title": result.title,
        "version": result.version,
        "name": default_name(target, result.title),
    }
