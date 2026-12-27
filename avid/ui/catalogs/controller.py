"""Browsing a catalog: the stack of pages, loading, paging, search and facets.

Every network call runs on the job pool; results come back to the GUI thread, and a
result that arrives after the user has moved on is dropped (generation counter).
"""

from __future__ import annotations

import logging
import math
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

from avid.core import paths
from avid.core.db import Database
from avid.core.net import loggable
from avid.core.opds.client import OpdsClient, OpdsError
from avid.core.opds.match import LibraryIndex
from avid.core.opds.model import Feed, Publication
from avid.ui.catalogs.accounts import CatalogAccounts
from avid.ui.catalogs.clients import CatalogClients
from avid.ui.catalogs.covers import CoverFetcher
from avid.ui.catalogs.rows import (
    FacetListModel,
    NavListModel,
    PublicationListModel,
    facet_groups,
    facet_row,
    navigation_row,
    publication_rows,
)
from avid.ui.downloads import DownloadController
from avid.ui.format import count_text, sentence
from avid.ui.jobs import JobRunner

SHELF_SIZE = 10
log = logging.getLogger("avid.opds")
LOCKED_SAVED = "The server rejected the saved password."
LOCKED_NONE = "This catalog asks you to sign in."


@dataclass
class Page:
    """A feed on the way from the catalog's root to where the user is."""

    title: str
    url: str
    feed: Feed | None = None  # once it has loaded
    pages_loaded: int = 1
    next_url: str = ""
    query: str = ""  # the terms, for search results


@dataclass
class Browse:
    catalog_id: int
    stack: list[Page]

    @property
    def top(self) -> Page:
        return self.stack[-1]

    @property
    def at_root(self) -> bool:
        return len(self.stack) == 1


@dataclass
class Status:
    loading: bool = False
    loading_more: bool = False
    shelf_loading: bool = False
    error: str = ""
    error_kind: str = ""


class CatalogController(QObject):
    changed = Signal()  # which catalog is open
    pageChanged = Signal()

    def __init__(
        self,
        db: Database,
        jobs: JobRunner,
        clients: CatalogClients,
        downloads: DownloadController,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self._jobs = jobs
        self._clients = clients
        self._downloads = downloads
        self._accounts = CatalogAccounts(clients, jobs, self)
        self.covers = CoverFetcher(clients, jobs, paths.cache_dir() / "opds-covers", self)
        self._nav = NavListModel(self)
        self._shelf = PublicationListModel(self)
        self._pubs = PublicationListModel(self)
        self._facets = FacetListModel(self)
        self._browse: Browse | None = None
        self._generation = 0
        self._status = Status()
        self._shelf_title = ""
        self._shelf_href = ""
        self._accounts.added.connect(self.selectCatalog)
        self._accounts.removed.connect(self._removed)
        self._accounts.signedIn.connect(self._signed_in)
        self.covers.arrived.connect(self._cover_arrived)
        downloads.entryChanged.connect(self._entry_changed)

    # -- for QML ---------------------------------------------------------------------------

    def _get_page(self) -> dict[str, Any]:
        browse, status = self._browse, self._status
        if browse is None:
            return {}
        catalog = self._accounts.store.get(browse.catalog_id)
        top, feed = browse.top, browse.top.feed
        host = catalog.host if catalog else ""
        version = feed.version_label if feed else (catalog.version if catalog else "")
        return {
            "catalogId": browse.catalog_id,
            "catalogName": catalog.name if catalog else "",
            "host": host,
            "title": top.title or (feed.title if feed else ""),
            "subtitle": " · ".join(x for x in (host, version) if x) if browse.at_root else "",
            "meta": self._meta(top, feed) if feed else "",
            "loading": status.loading,
            "loadingMore": status.loading_more,
            "shelfLoading": status.shelf_loading,
            "error": status.error,
            "errorKind": status.error_kind,
            "kind": feed.kind if feed else "",
            "hasMore": bool(top.next_url),
            "canSearch": bool(feed and feed.search_link) or bool(top.query),
            "query": top.query,
            "depth": len(browse.stack) - 1,
            "breadcrumb": [p.title for p in browse.stack[:-1]],
            "shelfTitle": self._shelf_title,
            "shelfHref": self._shelf_href,
            "facetGroups": facet_groups(self._facets.rows),
            "locked": bool(catalog and catalog.status == "locked"),
            "signedIn": bool(catalog and catalog.username),
            "username": catalog.username if catalog else "",
        }

    def _meta(self, top: Page, feed: Feed) -> str:
        """How much there is: "4 sections", or "7 books · page 1 of 2"."""
        if feed.kind == "navigation":
            return count_text(self._nav.count, "section")
        total = feed.total
        if total is None:
            shown = count_text(self._pubs.count, "book")
            return shown + (" so far" if top.next_url else "")
        text = count_text(total, "book")
        if feed.items_per_page and total > feed.items_per_page:
            pages = math.ceil(total / feed.items_per_page)
            text += f" · page {min(top.pages_loaded, pages)} of {pages}"
        return text

    accounts: CatalogAccounts = Property(QObject, lambda self: self._accounts, constant=True)  # type: ignore
    navigation: NavListModel = Property(QObject, lambda self: self._nav, constant=True)  # type: ignore
    shelf: PublicationListModel = Property(QObject, lambda self: self._shelf, constant=True)  # type: ignore
    publications: PublicationListModel = Property(QObject, lambda self: self._pubs, constant=True)  # type: ignore
    facets: FacetListModel = Property(QObject, lambda self: self._facets, constant=True)  # type: ignore
    currentCatalogId: int = Property(  # type: ignore
        int, lambda self: self._browse.catalog_id if self._browse else -1, notify=changed
    )
    active: bool = Property(bool, lambda self: self._browse is not None, notify=changed)  # type: ignore
    page: dict[str, Any] = Property(dict, _get_page, notify=pageChanged)  # type: ignore

    # -- opening a catalog -----------------------------------------------------------------

    @Slot(int)
    def selectCatalog(self, catalog_id: int) -> None:
        self._open_root(catalog_id, fresh=False)

    @Slot(int)
    def refreshCatalog(self, catalog_id: int) -> None:
        """Open a catalog at its root, past the cache."""
        self._open_root(catalog_id, fresh=True)

    def _open_root(self, catalog_id: int, *, fresh: bool) -> None:
        catalog = self._accounts.store.get(catalog_id)
        if catalog is None:
            return
        self._browse = Browse(catalog_id, [Page(catalog.name, catalog.url)])
        self.changed.emit()
        self._load(fresh=fresh)

    def deselect(self) -> None:
        if self._browse is None:
            return
        self._browse = None
        self._leave(Status())
        self._clear()
        self.changed.emit()
        self.pageChanged.emit()

    def _removed(self, catalog_id: int) -> None:
        if self._browse and self._browse.catalog_id == catalog_id:
            self.deselect()

    def _signed_in(self, catalog_id: int) -> None:
        if self._browse and self._browse.catalog_id == catalog_id:
            self.selectCatalog(catalog_id)

    # -- moving around ---------------------------------------------------------------------

    @Slot(str, str)
    def openFeed(self, href: str, title: str) -> None:
        """Go into a navigation link or a "See all" shelf."""
        if self._browse is None or not href:
            return
        self._browse.stack.append(Page(title, href))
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
        top = self._browse.top
        self._browse.stack[-1] = Page(top.title, href, query=top.query)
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
        client = self._clients.get(browse.catalog_id)
        if searchable is None or client is None:
            return
        generation = self._begin()

        def done(url: str) -> None:
            if generation != self._generation:
                return
            if not url:
                self._fail("format", "This catalog can't be searched.")
                return
            browse.stack = [p for p in browse.stack if not p.query]
            browse.stack.append(Page(f"Results for “{terms}”", url, query=terms))
            self._load()

        self._jobs.submit(
            lambda: client.search_url(searchable, terms),
            done,
            lambda exc: self._failed(generation, exc),
        )

    @Slot()
    def clearSearch(self) -> None:
        browse = self._browse
        if browse is None:
            return
        while not browse.at_root and browse.top.query:
            browse.stack.pop()
        self._load()

    # -- loading a page --------------------------------------------------------------------

    def _leave(self, status: Status) -> int:
        """Whatever is still loading no longer matters. Returns the new generation."""
        self._generation += 1
        self._status = status
        self.covers.leave()
        return self._generation

    def _begin(self) -> int:
        generation = self._leave(Status(loading=True))
        self.pageChanged.emit()
        return generation

    def _load(self, fresh: bool = False) -> None:
        browse = self._browse
        client = self._clients.get(browse.catalog_id) if browse else None
        if browse is None or client is None:
            return
        generation = self._begin()
        top, at_root = browse.top, browse.at_root
        started = time.monotonic()
        log.info("load %s", loggable(top.url))

        def fetch() -> tuple[Feed, list[dict[str, Any]]]:
            feed = client.feed(top.url, fresh=fresh)
            return feed, self._rows(browse.catalog_id, feed.publications)

        def done(result: tuple[Feed, list[dict[str, Any]]]) -> None:
            if generation != self._generation:
                log.info("load %s finished after the view moved on", loggable(top.url))
                return
            feed, rows = result
            try:
                self._show(browse.catalog_id, top, feed, rows)
            except Exception as exc:  # never leave the page on "Loading…"
                log.exception("showing %s failed", loggable(top.url))
                self._fail("format", sentence(f"couldn't show this page ({exc})"))
                return
            log.info("load %s done in %.2fs", loggable(top.url), time.monotonic() - started)
            if at_root and feed.kind == "navigation":
                self._load_shelf(generation, client, browse.catalog_id, feed)

        def failed(exc: BaseException) -> None:
            log.info("load %s failed: %s", loggable(top.url), exc)
            self._failed(generation, exc)

        self._jobs.submit(fetch, done, failed)

    def _rows(self, catalog_id: int, pubs: list[Publication]) -> list[dict[str, Any]]:
        """Runs on a worker: matching against the libraries reads the database."""
        index = LibraryIndex.build(self.db, catalog_id)
        return publication_rows(
            catalog_id, pubs, index, self.covers.fields, self._downloads.state_for
        )

    def _show(self, catalog_id: int, top: Page, feed: Feed, rows: list[dict[str, Any]]) -> None:
        top.feed = feed
        top.next_url = feed.next_url
        top.pages_loaded = 1
        top.title = top.title or feed.title
        self._status.loading = False
        self._clear()
        self._nav.set_rows(navigation_row(n) for n in feed.navigation)
        self._facets.set_rows(facet_row(f) for f in feed.facets)
        self._pubs.set_rows(rows)
        self.covers.want(catalog_id, rows)
        self._accounts.mark(catalog_id, "ok", version=feed.version_label)
        self.pageChanged.emit()

    def _clear(self) -> None:
        for model in (self._nav, self._pubs, self._shelf, self._facets):
            model.set_rows([])
        self._shelf_title = self._shelf_href = ""

    def _load_shelf(self, generation: int, client: OpdsClient, catalog_id: int, feed: Feed) -> None:
        """The NEWEST shelf loads after the page is shown, so a slow or large "newest"
        feed never holds up the catalog's sections."""
        self._status.shelf_loading = True
        self.pageChanged.emit()

        def fetch() -> tuple[str, str, list[dict[str, Any]]]:
            title, href, pubs = client.shelf(feed)
            return title, href, self._rows(catalog_id, pubs[:SHELF_SIZE])

        def done(result: tuple[str, str, list[dict[str, Any]]]) -> None:
            if generation != self._generation:
                return
            self._status.shelf_loading = False
            self._shelf_title, self._shelf_href, rows = result
            self._shelf.set_rows(rows)
            self.covers.want(catalog_id, rows)
            self.pageChanged.emit()

        def failed(exc: BaseException) -> None:
            log.info("shelf for %s failed: %s", loggable(feed.url), exc)
            if generation == self._generation:
                self._status.shelf_loading = False
                self.pageChanged.emit()

        self._jobs.submit(fetch, done, failed)

    @Slot()
    def loadMore(self) -> None:
        """The next page of a long list, added to the end."""
        browse, status = self._browse, self._status
        if browse is None or status.loading or status.loading_more or not browse.top.next_url:
            return
        client = self._clients.get(browse.catalog_id)
        if client is None:
            return
        top, url, generation = browse.top, browse.top.next_url, self._generation
        status.loading_more = True
        self.pageChanged.emit()

        def fetch() -> tuple[Feed, list[dict[str, Any]]]:
            feed = client.feed(url)
            return feed, self._rows(browse.catalog_id, feed.publications)

        def done(result: tuple[Feed, list[dict[str, Any]]]) -> None:
            if generation != self._generation:
                return
            feed, rows = result
            status.loading_more = False
            seen = {r["pubId"] for r in self._pubs.rows}
            self._pubs.set_rows([*self._pubs.rows, *(r for r in rows if r["pubId"] not in seen)])
            self.covers.want(browse.catalog_id, rows)
            top.pages_loaded += 1
            top.next_url = feed.next_url if feed.next_url != url else ""
            self.pageChanged.emit()

        def failed(exc: BaseException) -> None:
            if generation != self._generation:
                return
            status.loading_more = False
            status.error = sentence(str(exc))
            status.error_kind = getattr(exc, "kind", "network")
            top.next_url = ""  # stop asking; the error shows below the grid
            self.pageChanged.emit()

        self._jobs.submit(fetch, done, failed)

    # -- when it fails ---------------------------------------------------------------------

    def _failed(self, generation: int, exc: BaseException) -> None:
        browse = self._browse
        if generation != self._generation or browse is None:
            return
        if not isinstance(exc, OpdsError):
            log.error("reading a catalog failed", exc_info=exc)
            self._fail("network", "Something went wrong reading this catalog.")
            return
        message = sentence(str(exc))
        if exc.kind == "auth":
            catalog = self._accounts.store.get(browse.catalog_id)
            message = LOCKED_SAVED if catalog and catalog.username else LOCKED_NONE
            self._accounts.mark(browse.catalog_id, "locked", message)
        elif browse.at_root:
            self._accounts.mark(browse.catalog_id, "error", message)
        self._fail(exc.kind, message)

    def _fail(self, kind: str, message: str) -> None:
        self._status.loading = False
        self._status.error_kind = kind
        self._status.error = message
        self._clear()
        self.pageChanged.emit()

    # -- cards -----------------------------------------------------------------------------

    def _update_cards(self, key: str, value: str, **changes: Any) -> None:
        for model in (self._pubs, self._shelf):
            model.update_where(key, value, **changes)

    def _cover_arrived(self, key: str, source: str) -> None:
        self._update_cards("coverKey", key, coverSource=source)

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
        catalog = self._accounts.store.get(browse.catalog_id) if browse else None
        row = next((r for r in [*self._pubs.rows, *self._shelf.rows] if r["pubId"] == pub_id), None)
        allowed = ("download", "inLibrary") if again else ("download",)
        if catalog is None or row is None or row["action"] not in allowed or not row["href"]:
            return ""
        if again:
            # The card shows the download (queued, progress) until it lands.
            self._update_cards("pubId", pub_id, action="download", downloadState="queued")
        error = self._downloads.enqueue(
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
            self._update_cards("pubId", pub_id, action="inLibrary", downloadState="")
        return error

    def _entry_changed(
        self, catalog_id: int, entry_id: str, state: str, fraction: float, book_id: int
    ) -> None:
        """A download's state, shown on its card if the card is on screen."""
        if self._browse is None or self._browse.catalog_id != catalog_id:
            return
        changes: dict[str, Any] = {"downloadState": state, "downloadFraction": fraction}
        if state == "inLibrary":
            changes = {
                "action": "inLibrary",
                "bookId": book_id,
                "downloadState": "",
                "downloadFraction": 1.0,
            }
        self._update_cards("pubId", entry_id, **changes)

    @Slot(str)
    def openExternal(self, url: str) -> None:
        """A book's page on the catalog's site (for "Purchase only")."""
        if urlsplit(url).scheme in ("http", "https"):
            QDesktopServices.openUrl(QUrl(url))

    def shutdown(self) -> None:
        self._generation += 1
        self.covers.shutdown()
        self._clients.close()
