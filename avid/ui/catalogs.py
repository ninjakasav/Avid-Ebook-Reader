"""CatalogController: OPDS catalogs in the sidebar and the catalog view (frames 10–13).

Every network call runs on the job pool; results come back to the GUI thread, and a
result that arrives after the user has moved on is dropped (generation counter).
"""

from __future__ import annotations

import hashlib
import math
import threading
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

import httpx
from PySide6.QtCore import Property, QObject, QSize, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QImage
from PySide6.QtQuick import QQuickAsyncImageProvider, QQuickImageResponse, QQuickTextureFactory

from avid.core.db import Database
from avid.core.opds.catalogs import Catalog, CatalogError, CatalogStore, Secrets, default_name
from avid.core.opds.client import OpdsClient, OpdsError, plain_http_to_public, probe
from avid.core.opds.match import LibraryIndex
from avid.core.opds.model import Feed, NavEntry, Publication, offer
from avid.ui.jobs import JobRunner
from avid.ui.models import DictListModel

SHELF_SIZE = 10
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


# -- covers -----------------------------------------------------------------------------


class _CoverResponse(QQuickImageResponse):
    def __init__(self, pool: ThreadPoolExecutor, fetch: Callable[[], bytes] | None, size: QSize):
        super().__init__()
        self._image = QImage()
        self._error = ""
        self._fetch = fetch
        self._size = QSize(size)
        pool.submit(self._run)

    def _run(self) -> None:
        image = QImage()
        try:
            if self._fetch is None:
                raise OpdsError("format", "unknown cover")
            image = QImage.fromData(self._fetch())
        except Exception as exc:  # any failure falls back to the generated cover
            self._error = str(exc) or "cover unavailable"
        if image.isNull() and not self._error:
            self._error = "not an image"
        elif not image.isNull() and self._size.isValid() and not self._size.isEmpty():
            image = image.scaled(
                self._size,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
        self._image = image
        self.finished.emit()

    def textureFactory(self) -> QQuickTextureFactory:
        return QQuickTextureFactory.textureFactoryForImage(self._image)

    def errorString(self) -> str:
        return self._error


class OpdsCoverProvider(QQuickAsyncImageProvider):
    """image://opds/<catalog id>/<key>: a catalog's cover, fetched with its client
    (so with its sign-in when the cover is on the catalog's own origin)."""

    def __init__(self, catalogs: CatalogController) -> None:
        super().__init__()
        self._catalogs = catalogs
        self._pool = ThreadPoolExecutor(6, thread_name_prefix="avid-cover")

    def requestImageResponse(self, id: str, requestedSize: QSize) -> QQuickImageResponse:
        return _CoverResponse(self._pool, self._catalogs.cover_fetcher(id), requestedSize)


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
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self.jobs = jobs
        self.store = CatalogStore(db, secrets)
        self._transport = transport
        self._clients: dict[int, OpdsClient] = {}
        self._clients_lock = threading.Lock()
        self._covers: dict[str, tuple[int, str]] = {}
        self._cover_cache: OrderedDict[str, bytes] = OrderedDict()
        self._cover_lock = threading.Lock()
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

    def cover_source(self, catalog_id: int, url: str) -> str:
        if not url or urlsplit(url).scheme not in ("http", "https"):
            return ""
        key = hashlib.sha1(url.encode()).hexdigest()[:20]
        with self._cover_lock:
            self._covers[key] = (catalog_id, url)
        return f"image://opds/{catalog_id}/{key}"

    def cover_fetcher(self, image_id: str) -> Callable[[], bytes] | None:
        key = image_id.split("?", 1)[0].rsplit("/", 1)[-1]
        with self._cover_lock:
            entry = self._covers.get(key)
            cached = self._cover_cache.get(key)
            if cached is not None:
                self._cover_cache.move_to_end(key)
        if cached is not None:
            return lambda: cached
        if entry is None:
            return None
        catalog_id, url = entry

        def fetch() -> bytes:
            client = self.client(catalog_id)
            if client is None:
                raise OpdsError("format", "catalog removed")
            data = client.image(url)
            with self._cover_lock:
                self._cover_cache[key] = data
                while len(self._cover_cache) > 300:
                    self._cover_cache.popitem(last=False)
            return data

        return fetch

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
        self._loading = self._loading_more = False
        self._error = self._error_kind = ""
        self._nav.set_rows([])
        self._pubs.set_rows([])
        self._shelf.set_rows([])
        self._facets.set_rows([])
        self.changed.emit()
        self.pageChanged.emit()

    @Slot(int)
    def selectCatalog(self, catalog_id: int) -> None:
        catalog = self.store.get(catalog_id)
        if catalog is None:
            return
        self._browse = _Browse(catalog_id, [_Page(catalog.name, catalog.url)])
        self.changed.emit()
        self._load(fresh=False)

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
            return feed, self._pub_rows(catalog_id, feed.publications, LibraryIndex.build(self.db))

        def done(result) -> None:
            if generation != self._generation:
                return
            feed, rows = result
            self._loading_more = False
            seen = {r["pubId"] for r in self._pubs.rows}
            self._pubs.set_rows([*self._pubs.rows, *(r for r in rows if r["pubId"] not in seen)])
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

    @Slot(str)
    def openExternal(self, url: str) -> None:
        """A book's page on the catalog's site (for "Purchase only")."""
        if urlsplit(url).scheme in ("http", "https"):
            QDesktopServices.openUrl(QUrl(url))

    # -- loading -------------------------------------------------------------------------

    def _begin(self) -> int:
        self._generation += 1
        self._loading = True
        self._loading_more = False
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

        def fetch():
            feed = client.feed(top.url, fresh=fresh)
            index = LibraryIndex.build(self.db)
            shelf_title, shelf_href, shelf_pubs = "", "", []
            if at_root and feed.kind == "navigation":
                shelf_title, shelf_href, shelf_pubs = self._find_shelf(client, feed)
            return (
                feed,
                self._pub_rows(catalog_id, feed.publications, index),
                (
                    shelf_title,
                    shelf_href,
                    self._pub_rows(catalog_id, shelf_pubs[:SHELF_SIZE], index),
                ),
            )

        def done(result) -> None:
            if generation != self._generation or self._browse is not browse:
                return
            feed, rows, (shelf_title, shelf_href, shelf_rows) = result
            top.feed = feed
            top.next_url = feed.next_url
            top.pages_loaded = 1
            if not top.title or (at_root and not top.query):
                top.title = top.title or feed.title
            self._loading = False
            self._nav.set_rows(self._nav_rows(feed.navigation))
            self._pubs.set_rows(rows)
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
            self._shelf_title, self._shelf_href = shelf_title, shelf_href
            self._shelf.set_rows(shelf_rows)
            self._mark(catalog_id, "ok", version=feed.version_label)
            self.pageChanged.emit()

        self.jobs.submit(fetch, done, lambda exc: self._failed(generation, exc))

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
            rows.append(
                {
                    "pubId": pub.id or f"{catalog_id}:{i}:{pub.title}",
                    "title": pub.title,
                    "authors": ", ".join(pub.authors),
                    "coverSource": self.cover_source(catalog_id, pub.thumb_url or pub.cover_url),
                    "paletteIndex": palette_index(pub.title),
                    "action": action,
                    "formatText": " · ".join(x for x in (fmt, size_text(o.size)) if x),
                    "href": o.href if o.action == "download" else "",
                    "pageUrl": o.href if o.action == "purchase" else "",
                    "bookId": book_id if book_id is not None else -1,
                    "summary": pub.summary,
                }
            )
        return rows

    def shutdown(self) -> None:
        with self._clients_lock:
            clients = list(self._clients.values())
            self._clients.clear()
        for c in clients:
            c.close()


def _sentence(text: str) -> str:
    text = text.strip()
    if not text:
        return ""
    text = text[0].upper() + text[1:]
    return text if text.endswith((".", "!", "?")) else text + "."
