"""Saved catalogs (frame 13) and their passwords.

Passwords go to the system keyring (Secret Service or KWallet on Linux), never to the
database. `Secrets` wraps keyring so tests and scratch runs can use memory instead.
"""

from __future__ import annotations

import contextlib
import time
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

from avid.core.db import Database

KEYRING_SERVICE = "avid"
STATUSES = ("ok", "locked", "error")


class CatalogError(ValueError):
    pass


class Secrets:
    """Passwords by catalog id. With `memory=True` nothing leaves the process."""

    def __init__(self, memory: bool = False) -> None:
        self._memory: dict[str, str] | None = {} if memory else None

    @staticmethod
    def _key(catalog_id: int | str) -> str:
        """A catalog's id, or a name for other secrets (``"kosync"``)."""
        return catalog_id if isinstance(catalog_id, str) else f"catalog:{catalog_id}"

    def get(self, catalog_id: int | str) -> str:
        if self._memory is not None:
            return self._memory.get(self._key(catalog_id), "")
        import keyring
        from keyring.errors import KeyringError

        try:
            return keyring.get_password(KEYRING_SERVICE, self._key(catalog_id)) or ""
        except KeyringError:
            return ""

    def set(self, catalog_id: int | str, password: str) -> None:
        if self._memory is not None:
            self._memory[self._key(catalog_id)] = password
            return
        import keyring
        from keyring.errors import KeyringError

        try:
            keyring.set_password(KEYRING_SERVICE, self._key(catalog_id), password)
        except KeyringError as exc:
            raise CatalogError(f"the system keyring refused the password: {exc}") from exc

    def delete(self, catalog_id: int | str) -> None:
        if self._memory is not None:
            self._memory.pop(self._key(catalog_id), None)
            return
        import keyring
        from keyring.errors import KeyringError, PasswordDeleteError

        with contextlib.suppress(PasswordDeleteError, KeyringError):
            keyring.delete_password(KEYRING_SERVICE, self._key(catalog_id))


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
    url = url.strip()
    if not url:
        raise CatalogError("enter the feed's address")
    if "://" not in url:
        url = "https://" + url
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
                self.secrets.set(catalog_id, password)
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
            self.secrets.set(catalog_id, password)
        else:
            self.secrets.delete(catalog_id)

    def password(self, catalog_id: int) -> str:
        return self.secrets.get(catalog_id)

    def rename(self, catalog_id: int, name: str) -> None:
        if not name.strip():
            raise CatalogError("enter a name")
        with self.db.write() as conn:
            conn.execute(
                "UPDATE catalogs SET name = ? WHERE id = ?", (name.strip()[:80], catalog_id)
            )
