"""The open book's highlights and those of other devices, through the KOReader sync server.

What happens to them is in ``avid/core/annotsync/engine.py``; this runs it for the open
book. First it gets everything the server has: the page finds each highlight's place (which
needs the book open), they are saved, and only then confirmed. Then it sends what was
deleted, made or edited here. A sync cut short anywhere carries on with the next one.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import httpx
from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from avid.core.annotations import AnnotationStore
from avid.core.annotsync.bookorbit import MAX_CHANGES, Confirmation, Offer, RemoteHighlight, Removal
from avid.core.annotsync.engine import (
    Outgoing,
    Place,
    complete,
    deletions,
    delivered,
    outgoing,
    receive,
    remove,
    sent,
    undelivered,
)
from avid.core.annotsync.links import LinkStore
from avid.core.db import Database
from avid.core.libraries import BookInfo
from avid.core.net import ServiceError
from avid.ui.jobs import JobRunner
from avid.ui.koreader import XPOINTER_FORMATS, KoreaderSyncController
from avid.ui.reader.controller import ReaderController
from avid.ui.reader.page import Placement

log = logging.getLogger(__name__)

# Said, but not as an error: the server isn't one for this book, or can't be reached now.
NOTHING_WRONG = ("unmatched", "different", "unsupported", "network")
MAX_ROUNDS = 40  # requests in one sync; the server and Avid both send a part at a time
SYNC_DELAY_MS = 5000  # after an edit
CLOSING_TIMEOUT = httpx.Timeout(8.0, connect=4.0)


@dataclass
class _Run:
    """One sync, for as long as its book stays open."""

    book_id: int
    document: str
    account: str
    entries: list[RemoteHighlight] = field(default_factory=list)
    removals: tuple[Removal, ...] = ()
    more: bool = False
    rounds: int = 0
    new: int = 0  # how many highlights the book has gained
    sent: int = 0
    deleted: int = 0  # here or there
    asked_again: bool = False  # for the whole book, before telling of deletions
    told: bool = False  # of the deletions
    confirmed: set[int] = field(default_factory=set)  # server ids, since it asked again


class HighlightSync(QObject):
    changed = Signal()

    def __init__(
        self,
        db: Database,
        jobs: JobRunner,
        koreader: KoreaderSyncController,
        reader: ReaderController,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._db = db
        self._jobs = jobs
        self._koreader = koreader
        self._reader = reader
        self._page = reader.web
        self._links = LinkStore(db)
        self._annotations = AnnotationStore(db)
        self._run: _Run | None = None
        self._request = 0
        self._book: BookInfo | None = None  # the open book, once a sync has begun
        self._caught_up = False  # it has everything the server had: edits can go alone
        self._timer = QTimer(self, singleShot=True, interval=SYNC_DELAY_MS)
        self._timer.timeout.connect(self._sync_automatically)
        self._status = ""
        self._error = False
        reader.changed.connect(self._book_changed)
        self._page.opened.connect(lambda _contents: self._sync_automatically())
        self._page.located.connect(self._located)
        self._page.placed.connect(self._placed)
        reader.notes.editedHere.connect(self._edited)
        koreader.changed.connect(self.changed)

    def _get_available(self) -> bool:
        book = self._reader.book
        return (
            self._koreader.signedIn
            and book is not None
            and not book.error
            and book.info.format in XPOINTER_FORMATS
        )

    available: bool = Property(bool, _get_available, notify=changed)  # type: ignore
    busy: bool = Property(bool, lambda self: self._run is not None, notify=changed)  # type: ignore
    status: str = Property(str, lambda self: self._status, notify=changed)  # type: ignore
    statusIsError: bool = Property(bool, lambda self: self._error, notify=changed)  # type: ignore

    @property
    def _automatic(self) -> bool:
        return self._koreader.active and self._koreader.highlights

    def _sync_automatically(self) -> None:
        if self._run is not None:
            self._timer.start()  # there may be something it has already passed
        elif self._automatic:
            self.syncNow()

    def _edited(self) -> None:
        if self._automatic and self._get_available():
            self._timer.start()

    @Slot()
    def syncNow(self) -> None:
        book = self._reader.book
        if self._run is not None or book is None or not self._get_available():
            return
        self._timer.stop()
        document = self._koreader.document(book.info.path)
        if document is None:
            self._finish("The book's file can't be read.", error=True)
            return
        self._book = book.info
        self._run = run = _Run(book.id, document, self._koreader.account)
        self._status = "Syncing highlights…"
        self._error = False
        self.changed.emit()
        # Highlights from before Avid kept both ends, or from a note service.
        missing = [
            {"uid": a.uid, "cfi": a.cfi}
            for a in self._annotations.list(book.id)
            if a.kind == "highlight" and a.cfi and not a.xpointer_end
        ]
        if missing:
            self._ask_page("locateHighlights", missing)
        else:
            self._exchange(run, [])

    def _ask_page(self, command: str, items: list[dict[str, str]]) -> None:
        self._request += 1
        args = {"id": self._request, "items": items}
        if command == "locateHighlights":
            self._page.send("locateHighlights", args)
        else:
            self._page.send("placeHighlights", args)

    def _located(self, request: int, ends: dict[str, tuple[str, str]]) -> None:
        run = self._run
        if run is None or request != self._request:
            return
        for uid, (start, end) in ends.items():
            if start and end:
                self._annotations.set_ends(uid, start, end)
        self._exchange(run, [])

    # -- one round: send, get, place, save, confirm --------------------------------------------

    def _exchange(self, run: _Run, changes: list[Outgoing], *, new: bool = False) -> None:
        run.rounds += 1
        new = new or not self._links.links(run.book_id, run.account)
        device_id = self._koreader.device_id
        items = [out.change for out in changes]
        self._call(
            run,
            lambda client: client.exchange(device_id, run.document, items, new=new),
            lambda offer: self._answered(run, changes, offer),
        )

    def _answered(self, run: _Run, changes: list[Outgoing], offer: Offer) -> None:
        run.sent += sent(self._db, run.book_id, run.account, changes, offer.removals)
        run.more = offer.more
        run.removals = offer.removals
        removed = remove(self._db, run.book_id, run.account, offer.removals)
        if removed:
            run.deleted += removed
            self._reader.notes.received()
        run.entries = complete(offer.highlights, self._links.links(run.book_id, run.account))
        if run.entries:
            self._ask_page(
                "placeHighlights",
                [{"start": h.start, "end": h.end, "text": h.text} for h in run.entries],
            )
        else:
            self._confirm(run, [])

    def _placed(self, request: int, placements: list[Placement]) -> None:
        run = self._run
        if run is None or request != self._request:
            return
        if len(placements) != len(run.entries):
            self._finish("The page couldn't place the highlights.", error=True)
            return
        pages = self._reader.location.pages
        places = [
            Place(
                cfi=p.cfi,
                exact=p.how == "exact",
                chapter=p.chapter,
                page=min(int(p.fraction * pages) + 1, pages) if p.cfi and pages else 0,
                fraction=p.fraction,
                start=p.start,
                end=p.end,
            )
            for p in placements
        ]
        before = len(self._annotations.list(run.book_id))
        received = receive(self._db, run.book_id, run.account, run.document, run.entries, places)
        run.new += len(self._annotations.list(run.book_id)) - before
        if received.changed:
            self._reader.notes.received()
        self._confirm(run, received.confirmations)

    def _confirm(self, run: _Run, confirmations: list[Confirmation]) -> None:
        removals = run.removals
        if not confirmations and not removals:
            self._next(run, progress=True)
            return
        device_id = self._koreader.device_id
        applied = {c.server_id for c in confirmations if c.applied}

        def done(_: None) -> None:
            run.confirmed |= applied
            self._next(run, progress=bool(applied or removals))

        self._call(
            run,
            lambda client: client.confirm(device_id, run.document, confirmations, removals),
            done,
        )

    def _delete(self, run: _Run) -> bool:
        """Tell the server what was deleted here, if anything; False when there is nothing
        (more) to say. It takes two steps, see avid/core/annotsync/engine.py."""
        if run.told or not undelivered(self._db, run.book_id, run.account):
            return False
        if not run.asked_again:
            run.asked_again = True
            run.confirmed = set()
            self._exchange(run, [], new=True)
            return True
        run.told = True
        found = deletions(self._db, run.book_id, run.account, run.confirmed)
        if found is None:
            return False
        run.rounds += 1
        device_id = self._koreader.device_id

        def done(offer: Offer) -> None:
            if offer.trashed >= len(found.links):
                delivered(self._db, run.book_id, run.account, found.links)
            else:
                log.warning("highlights: %d of %d deleted", offer.trashed, len(found.links))
            run.deleted += min(offer.trashed, len(found.links))
            self._answered(run, [], offer)

        self._call(
            run,
            lambda client: client.exchange(device_id, run.document, [], keep=found.keep),
            done,
        )
        return True

    def _next(self, run: _Run, *, progress: bool) -> None:
        if run.rounds < MAX_ROUNDS:
            if run.more and progress:
                self._exchange(run, [])
                return
            self._caught_up = not run.more
            if self._caught_up and self._delete(run):
                return
            changes = self._outgoing(run) if self._caught_up else []
            if changes:
                self._exchange(run, changes)
                return
        parts = []
        if run.new:
            parts.append(f"{run.new} new")
        if run.sent:
            parts.append(f"{run.sent} sent")
        if run.deleted:
            parts.append(f"{run.deleted} deleted")
        text = "Highlights: " + ", ".join(parts) if parts else "Highlights up to date"
        unplaced = sum(
            1 for a in self._annotations.list(run.book_id) if a.kind == "highlight" and not a.cfi
        )
        if unplaced:
            text += f" · {unplaced} not placed"
        self._finish(text)

    def _outgoing(self, run: _Run) -> list[Outgoing]:
        return outgoing(self._db, run.book_id, run.account, MAX_CHANGES)

    def _call(self, run: _Run, ask: Any, done: Any) -> None:
        """Talk to the server on the job pool; what comes back after the book was closed is
        dropped."""
        try:
            client = self._koreader.highlights_client()
        except ServiceError as exc:
            self._finish(str(exc), error=True)
            return

        def job() -> Any:
            with client:
                return ask(client)

        def on_done(value: Any) -> None:
            if run is self._run:
                done(value)

        def on_error(exc: BaseException) -> None:
            log.warning("highlights: %s", exc)
            kind = getattr(exc, "kind", "")
            if kind == "auth":
                self._koreader.refused()
            if run is self._run:
                if kind in NOTHING_WRONG:
                    self._finish(str(exc))
                    return
                known = isinstance(exc, ServiceError)
                self._finish(str(exc) if known else f"Highlight sync failed: {exc}", error=True)

        self._jobs.submit(job, on_done, on_error)

    def _finish(self, status: str, *, error: bool = False) -> None:
        self._run = None
        self._status = status
        self._error = error
        self.changed.emit()

    # -- closing ---------------------------------------------------------------------------

    def _book_changed(self) -> None:
        if self._book is not None and self._reader.bookId != self._book.id:
            self.flush()
            self._book = None
            self._caught_up = False
            self._run = None
            self._status = ""
            self._error = False
        self.changed.emit()

    def flush(self) -> None:
        """The book is closing or Avid is quitting: send the last edits, without the page
        (which deletions need).
        Whatever doesn't get through goes when the book is next open."""
        book = self._book
        if book is None or not self._timer.isActive():
            return
        self._timer.stop()
        if not self._caught_up or not self._automatic:
            return
        document = self._koreader.document(book.path)
        if document is None:
            return
        run = _Run(book.id, document, self._koreader.account)
        changes = self._outgoing(run)
        if not changes:
            return
        try:
            client = self._koreader.highlights_client(CLOSING_TIMEOUT)
        except ServiceError:
            return
        device_id = self._koreader.device_id

        def job() -> Offer:
            with client:
                return client.exchange(device_id, document, [out.change for out in changes])

        def done(offer: Offer) -> None:
            sent(self._db, run.book_id, run.account, changes, offer.removals)

        self._jobs.submit(
            job,
            done,
            lambda exc: log.warning("highlights: %s", exc),
        )
