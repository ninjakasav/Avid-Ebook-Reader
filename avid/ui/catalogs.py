"""CatalogController: OPDS catalogs in the sidebar and the catalog view (frames 10–13).

Every network call runs on the job pool; results come back to the GUI thread, and a
result that arrives after the user has moved on is dropped (generation counter).
"""

from __future__ import annotations

import hashlib
import logging
import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

import httpx
from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

from avid.core import paths
from avid.core.db import Database
from avid.core.opds.catalogs import Catalog, CatalogError, CatalogStore, Secrets, default_name
from avid.core.opds.client import OpdsClient, OpdsError, loggable, plain_http_to_public, probe
from avid.core.opds.match import LibraryIndex
from avid.core.opds.model import Feed, NavEntry, Publication, offer
from avid.ui.jobs import JobRunner

if TYPE_CHECKING:
    from avid.ui.downloads import DownloadController
from avid.ui.models import DictListModel

SHELF_SIZE = 10
log = logging.getLogger("avid.opds")
LOCKED_SAVED = "The server rejected the saved password."
LOCKED_NONE = "This catalog asks you to sign in."
FORMAT_NAMES = {
    "epub": "EPUB",
    "kepub": "KEPUB",
    "azw3": "AZW3",
    "mobi": "MOBI",
    "fb2": "FB2",
    "cbz": "CBZ",
}


def palette_index(title: str) -> int:
    import zlib

    return zlib.crc32(title.casefold().encode()) % 17


def size_text(size: int | None) -> str:
    if not size:
        return ""
    if size >= 1024 * 1024:
        return f"{size / 1024 / 1024:.1f} MB"
    return f"{max(1, round(size / 1024))} KB"


class CatalogListModel(DictListModel):
    ROLES = ("catalogId", "name", "host", "url", "status", "error", "version", "signIn", "username")


class NavListModel(DictListModel):
    ROLES = ("title", "summary", "countText", "href")


class PublicationListModel(DictListModel):
    ROLES = (
        "pubId",
        "title",
        "authors",
        "coverSource",
        "paletteIndex",
        "action",
        "formatText",
        "href",
        "pageUrl",
        "bookId",
        "summary",
        "downloadState",  # "" | queued | active | failed
        "downloadFraction",
    )


class FacetListModel(DictListModel):
    ROLES = ("group", "title", "href", "active", "countText")


@dataclass
class _Page:
    title: str
    url: str
    feed: Feed | None = None
    pages_loaded: int = 1
    next_url: str = ""
    query: str = ""


@dataclass
class _Browse:
    catalog_id: int
    stack: list[_Page] = field(default_factory=list)


# -- controller -------------------------------------------------------------------------


class CatalogController(QObject):
    changed = Signal()  # the catalog list or the selection
    pageChanged = Signal()
    connectionTested = Signal(dict)
    signInFinished = Signal(dict)

    def __init__(
        self,
        db: Database,
        jobs: JobRunner,
        secrets: Secrets | None = None,
        *,
        transport: httpx.BaseTransport | None = None,
        cover_dir: Path | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self.jobs = jobs
        self.store = CatalogStore(db, secrets)
        self._transport = transport
        self._clients: dict[int, OpdsClient] = {}
        self._clients_lock = threading.Lock()
        self.downloads: DownloadController | None = None  # set by AppController
        self._cover_dir = cover_dir or (paths.cache_dir() / "opds-covers")
        self._cover_dir.mkdir(parents=True, exist_ok=True)
        self._cover_pool = ThreadPoolExecutor(4, thread_name_prefix="avid-cover")
        self._cover_pending: set[str] = set()
        self._cover_failed: set[str] = set()
        self._catalogs = CatalogListModel(self)
        self._nav = NavListModel(self)
        self._shelf = PublicationListModel(self)
        self._pubs = PublicationListModel(self)
        self._facets = FacetListModel(self)
        self._browse: _Browse | None = None
        self._generation = 0
        self._test_token = 0
        self._loading = False
        self._loading_more = False
        self._shelf_loading = False
        self._error = ""
        self._error_kind = ""
        self._shelf_title = ""
        self._shelf_href = ""
        self._reload_catalogs()

    # -- properties ----------------------------------------------------------------------

    def _get_catalogs(self) -> CatalogListModel:
        return self._catalogs

    def _get_nav(self) -> NavListModel:
        return self._nav

    def _get_shelf(self) -> PublicationListModel:
        return self._shelf

    def _get_pubs(self) -> PublicationListModel:
        return self._pubs

    def _get_facets(self) -> FacetListModel:
        return self._facets

    def _get_current_id(self) -> int:
        return self._browse.catalog_id if self._browse else -1

    def _get_active(self) -> bool:
        return self._browse is not None

    def _get_page(self) -> dict[str, Any]:
        browse = self._browse
        if browse is None:
            return {}
        catalog = self.store.get(browse.catalog_id)
        top = browse.stack[-1] if browse.stack else None
        feed = top.feed if top else None
        page: dict[str, Any] = {
            "catalogId": browse.catalog_id,
            "catalogName": catalog.name if catalog else "",
            "host": catalog.host if catalog else "",
            "title": (top.title if top else "") or (feed.title if feed else ""),
            "subtitle": "",
            "loading": self._loading,
            "loadingMore": self._loading_more,
            "shelfLoading": self._shelf_loading,
            "error": self._error,
            "errorKind": self._error_kind,
            "kind": feed.kind if feed else "",
            "hasMore": bool(top and top.next_url),
            "canSearch": bool(feed and feed.search_link) or bool(top and top.query),
            "query": top.query if top else "",
            "depth": len(browse.stack) - 1,
            "breadcrumb": [p.title for p in browse.stack[:-1]],
            "shelfTitle": self._shelf_title,
            "shelfHref": self._shelf_href,
            "locked": bool(catalog and catalog.status == "locked"),
            "signedIn": bool(catalog and catalog.username),
            "username": catalog.username if catalog else "",
        }
        version = feed.version_label if feed else (catalog.version if catalog else "")
        if len(browse.stack) == 1:
            page["subtitle"] = " · ".join(x for x in (page["host"], version) if x)
        page["meta"] = self._meta(top) if top and feed else ""
        groups: dict[str, dict[str, Any]] = {}
        for f in self._facets.rows:
            group = groups.setdefault(
                f["group"], {"group": f["group"] or "Show", "options": [], "current": ""}
            )
            group["options"].append({"text": f["title"], "value": f["href"]})
            if f["active"]:
                group["current"] = f["href"]
        page["facetGroups"] = list(groups.values())
        return page

    def _meta(self, top: _Page) -> str:
        feed = top.feed
        assert feed is not None
        if feed.kind == "navigation":
            n = self._nav.count
            return f"{n:,} section" + ("" if n == 1 else "s")
        shown = self._pubs.count
        total = feed.total
        if total is None:
            text = f"{shown:,} book" + ("" if shown == 1 else "s")
            return text + (" so far" if top.next_url else "")
        text = f"{total:,} book" + ("" if total == 1 else "s")
        if feed.items_per_page and total > feed.items_per_page:
            pages = math.ceil(total / feed.items_per_page)
            text += f" · page {min(top.pages_loaded, pages)} of {pages}"
        return text

    catalogs: CatalogListModel = Property(QObject, _get_catalogs, constant=True)  # type: ignore
    navigation: NavListModel = Property(QObject, _get_nav, constant=True)  # type: ignore
    shelf: PublicationListModel = Property(QObject, _get_shelf, constant=True)  # type: ignore
    publications: PublicationListModel = Property(QObject, _get_pubs, constant=True)  # type: ignore
    facets: FacetListModel = Property(QObject, _get_facets, constant=True)  # type: ignore
    currentCatalogId: int = Property(int, _get_current_id, notify=changed)  # type: ignore
    active: bool = Property(bool, _get_active, notify=changed)  # type: ignore
    page: dict[str, Any] = Property(dict, _get_page, notify=pageChanged)  # type: ignore

    # -- clients and covers --------------------------------------------------------------

    def client(self, catalog_id: int) -> OpdsClient | None:
        with self._clients_lock:
            existing = self._clients.get(catalog_id)
        if existing is not None:
            return existing
        catalog = self.store.get(catalog_id)
        if catalog is None:
            return None
        password = self.store.password(catalog_id) if catalog.username else ""
        made = OpdsClient(catalog.url, catalog.username, password, transport=self._transport)
        with self._clients_lock:
            existing = self._clients.setdefault(catalog_id, made)
        if existing is not made:
            made.close()
        return existing

    def _drop_client(self, catalog_id: int) -> None:
        with self._clients_lock:
            old = self._clients.pop(catalog_id, None)
        if old is not None:
            old.close()

    # Covers are fetched by Avid's own threads into a cache folder and shown as files.
    # An image provider written in Python would run on Qt's image thread and can
    # deadlock with the GUI thread over the GIL (it froze the catalog view once).

    @staticmethod
    def _cover_key(url: str) -> str:
        return hashlib.sha1(url.encode()).hexdigest()[:24]

    def _cover_file(self, key: str) -> Path | None:
        return next(iter(self._cover_dir.glob(f"{key}.*")), None)

    def _cover_fields(self, url: str) -> dict[str, str]:
        if not url or urlsplit(url).scheme not in ("http", "https"):
            return {"coverSource": "", "coverKey": "", "coverUrl": ""}
        key = self._cover_key(url)
        found = self._cover_file(key)
        source = QUrl.fromLocalFile(str(found)).toString() if found else ""
        return {"coverSource": source, "coverKey": key, "coverUrl": url}

    def _want_covers(self, catalog_id: int, rows: list[dict[str, Any]]) -> None:
        """Fetch the covers these rows are missing; each one shows as it arrives."""
        generation = self._generation
        for row in rows:
            key, url = row.get("coverKey", ""), row.get("coverUrl", "")
            if (
                not key
                or row["coverSource"]
                or key in self._cover_pending
                or key in self._cover_failed
            ):
                continue
            found = self._cover_file(key)  # saved since the row was made
            if found is not None:
                self._cover_done(key, found)
                continue
            self._cover_pending.add(key)
            self._cover_pool.submit(self._fetch_cover, generation, catalog_id, key, url)

    def _fetch_cover(self, generation: int, catalog_id: int, key: str, url: str) -> None:
        if generation != self._generation:  # a page already left: not a failure
            self.jobs.on_gui(lambda: self._cover_pending.discard(key))
            return
        path: Path | None = None
        try:
            client = self.client(catalog_id)
            data = client.image(url) if client else b""
            path = self._store_cover(key, data)
        except Exception as exc:  # the generated cover stays
            log.debug("cover %s: %s", loggable(url), exc)
        self.jobs.on_gui(lambda: self._cover_done(key, path))

    def _store_cover(self, key: str, data: bytes) -> Path | None:
        kind = _image_kind(data)
        if not kind:
            return None
        path = self._cover_dir / f"{key}.{kind}"
        partial = path.with_suffix(".part")
        partial.write_bytes(data)
        partial.replace(path)
        return path

    def _cover_done(self, key: str, path: Path | None) -> None:
        self._cover_pending.discard(key)
        if path is None:
            self._cover_failed.add(key)
            return
        source = QUrl.fromLocalFile(str(path)).toString()
        self._pubs.update_where("coverKey", key, coverSource=source)
        self._shelf.update_where("coverKey", key, coverSource=source)

    # -- catalog list --------------------------------------------------------------------

    def _reload_catalogs(self) -> None:
        self._catalogs.set_rows(self._catalog_row(c) for c in self.store.list())

    @staticmethod
    def _catalog_row(c: Catalog) -> dict[str, Any]:
        return {
            "catalogId": c.id,
            "name": c.name,
            "host": c.host,
            "url": c.url,
            "status": c.status,
            "error": c.error,
            "version": c.version,
            "signIn": c.auth == "basic",
            "username": c.username,
        }

    @Slot(str, result=bool)
    def insecure(self, url: str) -> bool:
        """Sign-in over plain http to a host outside the local network (frame 10)."""
        candidate = url.strip()
        if candidate and "://" not in candidate:
            return False  # becomes https
        return plain_http_to_public(candidate)

    @Slot(str, str, str)
    def testConnection(self, url: str, username: str, password: str) -> None:
        """Probe a feed for the add dialog; answers with connectionTested."""
        from avid.core.opds.catalogs import normalize_url

        self._test_token += 1
        token = self._test_token
        try:
            target = normalize_url(url)
        except CatalogError as exc:
            self.connectionTested.emit(
                {"ok": False, "url": url, "error": str(exc), "authRequired": False}
            )
            return

        def done(result) -> None:
            if token != self._test_token:
                return
            summary = ""
            if result.ok:
                parts = ["Connected", result.version]
                if result.count:
                    parts.append(f"{result.count:,} books")
                summary = " · ".join(parts)
            self.connectionTested.emit(
                {
                    "ok": result.ok,
                    "url": target,
                    "input": url,
                    "summary": summary,
                    "error": _sentence(result.error),
                    "authRequired": result.auth_required,
                    "title": result.title,
                    "version": result.version,
                    "name": default_name(target, result.title),
                }
            )

        self.jobs.submit(lambda: probe(target, username, password, transport=self._transport), done)

    @Slot(str, str, str, str, str, result=str)
    def addCatalog(self, url: str, name: str, username: str, password: str, version: str) -> str:
        """Save a catalog and open it. Returns an error message, or "" on success."""
        try:
            catalog = self.store.add(
                url, name, version=version, username=username, password=password
            )
        except CatalogError as exc:
            return _sentence(str(exc))
        self._reload_catalogs()
        self.selectCatalog(catalog.id)
        return ""

    @Slot(int)
    def removeCatalog(self, catalog_id: int) -> None:
        self.store.remove(catalog_id)
        self._drop_client(catalog_id)
        if self._browse and self._browse.catalog_id == catalog_id:
            self.deselect()
        self._reload_catalogs()

    @Slot(int, str)
    def renameCatalog(self, catalog_id: int, name: str) -> None:
        try:
            self.store.rename(catalog_id, name)
        except CatalogError:
            return
        self._reload_catalogs()
        self.pageChanged.emit()

    @Slot(int, str, str)
    def signIn(self, catalog_id: int, username: str, password: str) -> None:
        """Check new credentials; keep them and reload when the server accepts them."""
        catalog = self.store.get(catalog_id)
        if catalog is None:
            return
        url = catalog.url

        def done(result) -> None:
            if result.ok:
                self.store.set_credentials(catalog_id, username, password)
                self.store.set_status(catalog_id, "ok", version=result.version)
                self._drop_client(catalog_id)
                self._reload_catalogs()
                if self._browse and self._browse.catalog_id == catalog_id:
                    self.selectCatalog(catalog_id)
            self.signInFinished.emit(
                {"ok": result.ok, "catalogId": catalog_id, "error": _sentence(result.error)}
            )

        self.jobs.submit(lambda: probe(url, username, password, transport=self._transport), done)

    # -- browsing ------------------------------------------------------------------------

    def deselect(self) -> None:
        if self._browse is None:
            return
        self._browse = None
        self._generation += 1
        self._loading = self._loading_more = self._shelf_loading = False
        self._error = self._error_kind = ""
        self._nav.set_rows([])
        self._pubs.set_rows([])
        self._shelf.set_rows([])
        self._facets.set_rows([])
        self.changed.emit()
        self.pageChanged.emit()

    @Slot(int)
    def selectCatalog(self, catalog_id: int) -> None:
        self._open_root(catalog_id, fresh=False)

    @Slot(int)
    def refreshCatalog(self, catalog_id: int) -> None:
        """Open a catalog at its root, past the cache."""
        self._open_root(catalog_id, fresh=True)

    def _open_root(self, catalog_id: int, *, fresh: bool) -> None:
        catalog = self.store.get(catalog_id)
        if catalog is None:
            return
        self._browse = _Browse(catalog_id, [_Page(catalog.name, catalog.url)])
        self.changed.emit()
        self._load(fresh=fresh)

    @Slot(str, str)
    def openFeed(self, href: str, title: str) -> None:
        """Go into a navigation link or a "See all" shelf."""
        if self._browse is None or not href:
            return
        self._browse.stack.append(_Page(title, href))
        self._load()

    @Slot(int)
    def goBack(self, depth: int) -> None:
        """Back to the breadcrumb entry at `depth` (0 = the catalog's root)."""
        if self._browse is None or not 0 <= depth < len(self._browse.stack):
            return
        del self._browse.stack[depth + 1 :]
        self._load()

    @Slot()
    def refresh(self) -> None:
        self._load(fresh=True)

    @Slot(str)
    def openFacet(self, href: str) -> None:
        if self._browse is None or not href:
            return
        top = self._browse.stack[-1]
        self._browse.stack[-1] = _Page(top.title, href, query=top.query)
        self._load()

    @Slot(str)
    def search(self, terms: str) -> None:
        browse = self._browse
        if browse is None:
            return
        terms = terms.strip()
        if not terms:
            self.clearSearch()
            return
        searchable = next(
            (p.feed for p in reversed(browse.stack) if p.feed and p.feed.search_link), None
        )
        if searchable is None:
            return
        client = self.client(browse.catalog_id)
        if client is None:
            return
        generation = self._begin()

        def find() -> str:
            return client.search_url(searchable, terms)

        def done(url: str) -> None:
            if generation != self._generation or self._browse is None:
                return
            if not url:
                self._fail("format", "This catalog can't be searched.")
                return
            stack = [p for p in self._browse.stack if not p.query]
            stack.append(_Page(f"Results for “{terms}”", url, query=terms))
            self._browse.stack = stack
            self._load()

        self.jobs.submit(find, done, lambda exc: self._failed(generation, exc))

    @Slot()
    def clearSearch(self) -> None:
        browse = self._browse
        if browse is None:
            return
        while len(browse.stack) > 1 and browse.stack[-1].query:
            browse.stack.pop()
        self._load()

    @Slot()
    def loadMore(self) -> None:
        browse = self._browse
        if browse is None or self._loading or self._loading_more:
            return
        top = browse.stack[-1]
        if not top.next_url:
            return
        client = self.client(browse.catalog_id)
        if client is None:
            return
        generation = self._generation
        self._loading_more = True
        self.pageChanged.emit()
        url = top.next_url
        catalog_id = browse.catalog_id

        def fetch():
            feed = client.feed(url)
            return feed, self._pub_rows(
                catalog_id, feed.publications, LibraryIndex.build(self.db, catalog_id)
            )

        def done(result) -> None:
            if generation != self._generation:
                return
            feed, rows = result
            self._loading_more = False
            seen = {r["pubId"] for r in self._pubs.rows}
            self._pubs.set_rows([*self._pubs.rows, *(r for r in rows if r["pubId"] not in seen)])
            self._want_covers(catalog_id, rows)
            top.pages_loaded += 1
            top.next_url = feed.next_url if feed.next_url != url else ""
            self.pageChanged.emit()

        def failed(exc: BaseException) -> None:
            if generation != self._generation:
                return
            self._loading_more = False
            top.next_url = ""  # stop asking; the error shows below the grid
            self._error = _sentence(str(exc))
            self._error_kind = getattr(exc, "kind", "network")
            self.pageChanged.emit()

        self.jobs.submit(fetch, done, failed)

    # -- downloads -----------------------------------------------------------------------

    @Slot(str, result=str)
    def download(self, pub_id: str) -> str:
        """Queue a book for the "Save to" library. Returns an error, or ""."""
        return self._download(pub_id, again=False)

    @Slot(str, result=str)
    def downloadAgain(self, pub_id: str) -> str:
        """Download a book Avid thinks is already in a library: the match may be wrong,
        or a fresh copy is wanted. It is saved next to any copy, with " (2)" added."""
        return self._download(pub_id, again=True)

    def _download(self, pub_id: str, *, again: bool) -> str:
        browse = self._browse
        if browse is None or self.downloads is None:
            return ""
        row = next((r for r in [*self._pubs.rows, *self._shelf.rows] if r["pubId"] == pub_id), None)
        allowed = ("download", "inLibrary") if again else ("download",)
        if row is None or row["action"] not in allowed or not row["href"]:
            return ""
        catalog = self.store.get(browse.catalog_id)
        if catalog is None:
            return ""
        if again:
            # The card shows the download (queued, progress) until it lands.
            for model in (self._pubs, self._shelf):
                model.update_where("pubId", pub_id, action="download", downloadState="queued")
        error = self.downloads.enqueue(
            catalog_id=catalog.id,
            catalog_name=catalog.name,
            entry_id=pub_id,
            title=row["title"],
            authors=row["authors"],
            url=row["href"],
            mime=row["mime"],
            fmt=row["format"],
            size=row["size"],
        )
        if again and error:
            for model in (self._pubs, self._shelf):
                model.update_where("pubId", pub_id, action="inLibrary", downloadState="")
        return error

    def entry_changed(
        self, catalog_id: int, entry_id: str, state: str, fraction: float, book_id: int
    ) -> None:
        """A download's state, shown on its card if the card is on screen."""
        if self._browse is None or self._browse.catalog_id != catalog_id:
            return
        if state == "inLibrary":
            changes: dict[str, Any] = {
                "action": "inLibrary",
                "bookId": book_id,
                "downloadState": "",
                "downloadFraction": 1.0,
            }
        else:
            changes = {"downloadState": state, "downloadFraction": fraction}
        self._pubs.update_where("pubId", entry_id, **changes)
        self._shelf.update_where("pubId", entry_id, **changes)

    @Slot(str)
    def openExternal(self, url: str) -> None:
        """A book's page on the catalog's site (for "Purchase only")."""
        if urlsplit(url).scheme in ("http", "https"):
            QDesktopServices.openUrl(QUrl(url))

    # -- loading -------------------------------------------------------------------------

    def _begin(self) -> int:
        self._generation += 1
        self._loading = True
        self._loading_more = self._shelf_loading = False
        self._error = self._error_kind = ""
        self.pageChanged.emit()
        return self._generation

    def _load(self, fresh: bool = False) -> None:
        browse = self._browse
        if browse is None:
            return
        client = self.client(browse.catalog_id)
        if client is None:
            return
        generation = self._begin()
        top = browse.stack[-1]
        catalog_id = browse.catalog_id
        at_root = len(browse.stack) == 1

        started = time.monotonic()
        log.info("load %s", loggable(top.url))

        def fetch():
            feed = client.feed(top.url, fresh=fresh)
            index = LibraryIndex.build(self.db, catalog_id)
            return feed, self._pub_rows(catalog_id, feed.publications, index)

        def done(result) -> None:
            if generation != self._generation or self._browse is not browse:
                log.info("load %s finished after the view moved on", loggable(top.url))
                return
            try:
                self._show(top, at_root, catalog_id, *result)
            except Exception as exc:  # never leave the page on "Loading…"
                log.exception("showing %s failed", loggable(top.url))
                self._fail("format", _sentence(f"couldn't show this page ({exc})"))
                return
            log.info("load %s done in %.2fs", loggable(top.url), time.monotonic() - started)
            if at_root and result[0].kind == "navigation":
                self._load_shelf(generation, client, catalog_id, result[0])

        def failed(exc: BaseException) -> None:
            log.info("load %s failed: %s", loggable(top.url), exc)
            self._failed(generation, exc)

        self.jobs.submit(fetch, done, failed)

    def _show(
        self, top: _Page, at_root: bool, catalog_id: int, feed: Feed, rows: list[dict[str, Any]]
    ) -> None:
        top.feed = feed
        top.next_url = feed.next_url
        top.pages_loaded = 1
        if not top.title or (at_root and not top.query):
            top.title = top.title or feed.title
        self._loading = False
        self._nav.set_rows(self._nav_rows(feed.navigation))
        self._pubs.set_rows(rows)
        self._want_covers(catalog_id, rows)
        self._facets.set_rows(
            {
                "group": f.group,
                "title": f.title,
                "href": f.href,
                "active": f.active,
                "countText": f"{f.count:,}" if f.count is not None else "",
            }
            for f in feed.facets
        )
        self._shelf_title = self._shelf_href = ""
        self._shelf.set_rows([])
        self._mark(catalog_id, "ok", version=feed.version_label)
        self.pageChanged.emit()

    def _load_shelf(self, generation: int, client: OpdsClient, catalog_id: int, feed: Feed) -> None:
        """The NEWEST shelf loads after the page is shown, so a slow or large "newest"
        feed never holds up the catalog's sections."""
        self._shelf_loading = True
        self.pageChanged.emit()

        def fetch():
            title, href, pubs = self._find_shelf(client, feed)
            return (
                title,
                href,
                self._pub_rows(
                    catalog_id, pubs[:SHELF_SIZE], LibraryIndex.build(self.db, catalog_id)
                ),
            )

        def done(result) -> None:
            if generation != self._generation:
                return
            self._shelf_loading = False
            self._shelf_title, self._shelf_href, rows = result
            self._shelf.set_rows(rows)
            self._want_covers(catalog_id, rows)
            self.pageChanged.emit()

        def failed(exc: BaseException) -> None:
            log.info("shelf for %s failed: %s", loggable(feed.url), exc)
            if generation == self._generation:
                self._shelf_loading = False
                self.pageChanged.emit()

        self.jobs.submit(fetch, done, failed)

    def _find_shelf(self, client: OpdsClient, feed: Feed) -> tuple[str, str, list[Publication]]:
        """The NEWEST shelf (frame 11): an OPDS 2 group of publications, or the feed
        behind the root's "newest" link. Failing to load it hides the shelf."""
        group = next((g for g in feed.groups if g.publications), None)
        if group is not None:
            return group.title.upper(), group.href, group.publications
        newest = feed.newest()
        if newest is None:
            return "", "", []
        try:
            shelf = client.feed(newest.href)
        except OpdsError:
            return "", "", []
        return "NEWEST", newest.href, shelf.publications

    def _failed(self, generation: int, exc: BaseException) -> None:
        if generation != self._generation:
            return
        if not isinstance(exc, OpdsError):
            import traceback

            traceback.print_exception(exc)
            self._fail("network", "Something went wrong reading this catalog.")
            return
        browse = self._browse
        if exc.kind == "auth" and browse is not None:
            catalog = self.store.get(browse.catalog_id)
            message = LOCKED_SAVED if catalog and catalog.username else LOCKED_NONE
            self._mark(browse.catalog_id, "locked", message)
            self._fail("auth", message)
            return
        if browse is not None and len(browse.stack) == 1:
            self._mark(browse.catalog_id, "error", _sentence(str(exc)))
        self._fail(exc.kind, _sentence(str(exc)))

    def _fail(self, kind: str, message: str) -> None:
        self._loading = False
        self._error_kind = kind
        self._error = message
        self._nav.set_rows([])
        self._pubs.set_rows([])
        self._shelf.set_rows([])
        self._facets.set_rows([])
        self._shelf_title = self._shelf_href = ""
        self.pageChanged.emit()

    def _mark(self, catalog_id: int, status: str, error: str = "", version: str = "") -> None:
        catalog = self.store.get(catalog_id)
        if catalog is None:
            return
        if (
            catalog.status == status
            and catalog.error == error
            and (not version or catalog.version == version)
        ):
            return
        self.store.set_status(catalog_id, status, error, version)
        self._reload_catalogs()

    # -- rows ----------------------------------------------------------------------------

    @staticmethod
    def _nav_rows(entries: list[NavEntry]) -> list[dict[str, Any]]:
        return [
            {
                "title": n.title,
                "summary": n.summary,
                "countText": f"{n.count:,}" if n.count is not None else "",
                "href": n.href,
            }
            for n in entries
        ]

    def _pub_rows(
        self, catalog_id: int, pubs: list[Publication], index: LibraryIndex
    ) -> list[dict[str, Any]]:
        rows = []
        for i, pub in enumerate(pubs):
            o = offer(pub)
            book_id = index.find(pub)
            action = "inLibrary" if book_id is not None else o.action
            fmt = FORMAT_NAMES.get(o.format, o.format.upper())
            pub_id = pub.id or f"{catalog_id}:{i}:{pub.title}"
            state, fraction = ("", 0.0)
            if self.downloads is not None and action == "download":
                state, fraction = self.downloads.state_for(catalog_id, pub_id)
            rows.append(
                {
                    "pubId": pub_id,
                    "title": pub.title,
                    "authors": ", ".join(pub.authors),
                    **self._cover_fields(pub.thumb_url or pub.cover_url),
                    "paletteIndex": palette_index(pub.title),
                    "action": action,
                    "formatText": " · ".join(x for x in (fmt, size_text(o.size)) if x),
                    "href": o.href if o.action == "download" else "",
                    "pageUrl": o.href if o.action == "purchase" else "",
                    "bookId": book_id if book_id is not None else -1,
                    "summary": pub.summary,
                    "downloadState": state,
                    "downloadFraction": fraction,
                    "format": o.format,
                    "mime": o.mime,
                    "size": o.size,
                }
            )
        return rows

    def shutdown(self) -> None:
        self._generation += 1
        self._cover_pool.shutdown(wait=False, cancel_futures=True)
        with self._clients_lock:
            clients = list(self._clients.values())
            self._clients.clear()
        for c in clients:
            c.close()


def _image_kind(data: bytes) -> str:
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


def _sentence(text: str) -> str:
    text = text.strip()
    if not text:
        return ""
    text = text[0].upper() + text[1:]
    return text if text.endswith((".", "!", "?")) else text + "."
