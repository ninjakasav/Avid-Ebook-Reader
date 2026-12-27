"""One OPDS client per saved catalog, made when first needed. Any thread may ask."""

from __future__ import annotations

import threading

import httpx

from avid.core.opds.catalogs import CatalogStore
from avid.core.opds.client import OpdsClient


class CatalogClients:
    def __init__(
        self, store: CatalogStore, *, transport: httpx.BaseTransport | None = None
    ) -> None:
        self.store = store
        self.transport = transport
        self._clients: dict[int, OpdsClient] = {}
        self._lock = threading.Lock()

    def get(self, catalog_id: int) -> OpdsClient | None:
        with self._lock:
            existing = self._clients.get(catalog_id)
        if existing is not None:
            return existing
        catalog = self.store.get(catalog_id)
        if catalog is None:
            return None
        password = self.store.password(catalog_id) if catalog.username else ""
        made = OpdsClient(catalog.url, catalog.username, password, transport=self.transport)
        with self._lock:
            existing = self._clients.setdefault(catalog_id, made)
        if existing is not made:
            made.close()
        return existing

    def drop(self, catalog_id: int) -> None:
        """Forget a catalog's client: it was removed, or its password changed."""
        with self._lock:
            old = self._clients.pop(catalog_id, None)
        if old is not None:
            old.close()

    def close(self) -> None:
        with self._lock:
            clients = list(self._clients.values())
            self._clients.clear()
        for client in clients:
            client.close()
