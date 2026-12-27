"""Saved catalogs (frame 13). Their passwords are kept by :mod:`avid.core.secrets`."""

from __future__ import annotations

import time
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

from avid.core.db import Database
from avid.core.net import with_scheme
from avid.core.secrets import SecretError, Secrets

STATUSES = ("ok", "locked", "error")


class CatalogError(ValueError):
    pass


@dataclass
class Catalog:
    id: int
    name: str
    url: str
    version: str
    auth: str
    username: str
    status: str
    error: str
    sort_order: int

    @property
    def host(self) -> str:
        return urlsplit(self.url).hostname or self.url


def normalize_url(url: str) -> str:
    """Trim, add https:// when no scheme was typed, drop the fragment."""
    url = with_scheme(url)
    if not url:
        raise CatalogError("enter the feed's address")
    parts = urlsplit(url)
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        raise CatalogError("the address must start with http:// or https://")
    return urlunsplit((parts.scheme.lower(), parts.netloc, parts.path or "/", parts.query, ""))


def default_name(url: str, title: str = "") -> str:
    if title.strip():
        return title.strip()[:80]
    host = urlsplit(url).hostname or url
    return host.removeprefix("www.")


class CatalogStore:
    def __init__(self, db: Database, secrets: Secrets | None = None) -> None:
        self.db = db
        self.secrets = secrets or Secrets()

    def list(self) -> list[Catalog]:
        rows = self.db.query(
            "SELECT id, name, url, version, auth, username, status, error, sort_order "
            "FROM catalogs ORDER BY sort_order, id"
        )
        return [Catalog(**dict(r)) for r in rows]

    def get(self, catalog_id: int) -> Catalog | None:
        return next((c for c in self.list() if c.id == catalog_id), None)

    def add(
        self,
        url: str,
        name: str = "",
        *,
        version: str = "",
        username: str = "",
        password: str = "",
    ) -> Catalog:
        url = normalize_url(url)
        if self.db.query("SELECT 1 FROM catalogs WHERE url = ?", (url,)):
            raise CatalogError("this catalog is already added")
        auth = "basic" if username else "none"
        with self.db.write() as conn:
            order = conn.execute(
                "SELECT COALESCE(MAX(sort_order), 0) + 1 FROM catalogs"
            ).fetchone()[0]
            cursor = conn.execute(
                "INSERT INTO catalogs (name, url, version, auth, username, status, sort_order, "
                "created_at, last_ok_at) VALUES (?, ?, ?, ?, ?, 'ok', ?, ?, ?)",
                (
                    name.strip() or default_name(url),
                    url,
                    version,
                    auth,
                    username.strip(),
                    order,
                    time.time(),
                    time.time() if version else None,
                ),
            )
            catalog_id = int(cursor.lastrowid or 0)
        if username:
            try:
                self._store_password(catalog_id, password)
            except CatalogError:
                self.remove(catalog_id)
                raise
        catalog = self.get(catalog_id)
        assert catalog is not None
        return catalog

    def remove(self, catalog_id: int) -> None:
        with self.db.write() as conn:
            conn.execute("DELETE FROM catalogs WHERE id = ?", (catalog_id,))
        self.secrets.delete(catalog_id)

    def set_status(self, catalog_id: int, status: str, error: str = "", version: str = "") -> None:
        if status not in STATUSES:
            raise ValueError(status)
        with self.db.write() as conn:
            conn.execute(
                "UPDATE catalogs SET status = ?, error = ?, "
                "version = CASE WHEN ? = '' THEN version ELSE ? END, "
                "last_ok_at = CASE WHEN ? = 'ok' THEN ? ELSE last_ok_at END WHERE id = ?",
                (status, error, version, version, status, time.time(), catalog_id),
            )

    def set_credentials(self, catalog_id: int, username: str, password: str) -> None:
        username = username.strip()
        with self.db.write() as conn:
            conn.execute(
                "UPDATE catalogs SET auth = ?, username = ? WHERE id = ?",
                ("basic" if username else "none", username, catalog_id),
            )
        if username:
            self._store_password(catalog_id, password)
        else:
            self.secrets.delete(catalog_id)

    def _store_password(self, catalog_id: int, password: str) -> None:
        try:
            self.secrets.set(catalog_id, password)
        except SecretError as exc:
            raise CatalogError(str(exc)) from exc

    def password(self, catalog_id: int) -> str:
        return self.secrets.get(catalog_id)

    def rename(self, catalog_id: int, name: str) -> None:
        if not name.strip():
            raise CatalogError("enter a name")
        with self.db.write() as conn:
            conn.execute(
                "UPDATE catalogs SET name = ? WHERE id = ?", (name.strip()[:80], catalog_id)
            )
