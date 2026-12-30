"""Sharing a book's highlights with other devices through a sync server.

The server offers what it thinks this device lacks, the reader page finds each one's place,
and :func:`receive` saves them and says what to confirm. Nothing is confirmed that isn't
saved, and a highlight without a place is kept too, listed as not placed, so none is lost.

Then :func:`outgoing` lists what was made or edited here, and :func:`sent` records that the
server has it. Get everything first: only then is it known which highlights the server
already has by another way.

Deletions go last, because the server only takes them as what is missing from a complete
list. :func:`remove` applies the server's. For the other way, first have the server offer
everything again as to a new device: from then on it takes nothing for deleted but what is
confirmed after that, all of which is known here, even if this database is an old one put
back. Then :func:`deletions` says what to list and what to leave out. Only what the reader
deleted is ever left out; a highlight missing for any other reason stays in the list.
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, replace

from avid.core.annotations import Annotation, AnnotationStore, new_uid
from avid.core.annotsync.bookorbit import MAX_KEYS, Change, Confirmation, RemoteHighlight, Removal
from avid.core.annotsync.links import AnnotationLink, Base, LinkStore
from avid.core.db import Database
from avid.core.notesync.merge import merge

# KOReader's colours that Avid doesn't have, as BookOrbit shows them on a Kobo.
COLORS = {
    "yellow": "yellow",
    "orange": "yellow",
    "gray": "yellow",
    "green": "green",
    "olive": "green",
    "blue": "blue",
    "cyan": "blue",
    "purple": "pink",
    "red": "pink",
}
SENT_COLORS = {"pink": "purple"}  # which BookOrbit shows as pink on a Kobo
DATETIME = "%Y-%m-%d %H:%M:%S"
NOT_SENT = Base(color="")  # what the server has of a highlight it hasn't seen


@dataclass(frozen=True)
class Place:
    """Where the page found a highlight; no `cfi` when it didn't."""

    cfi: str = ""
    exact: bool = False  # its positions hold its text, rather than only its text being found
    chapter: str = ""
    page: int = 0
    fraction: float = 0.0
    start: str = ""  # XPointers, as Avid writes them for its own highlights
    end: str = ""


@dataclass(frozen=True)
class Received:
    confirmations: list[Confirmation]
    changed: bool  # the book's annotations are different now


@dataclass(frozen=True)
class Outgoing:
    """A change to send, and what the server will have for it."""

    change: Change
    link: AnnotationLink


# -- receiving -----------------------------------------------------------------------------


def find_link(
    links: dict[str, AnnotationLink], entry: RemoteHighlight | Removal
) -> AnnotationLink | None:
    """Which highlight here the server means."""
    for link in links.values():
        if link.server_id == entry.server_id:
            return link
    for link in links.values():
        if link.server_id is None and (
            link.key == entry.key or (link.datetime, link.start) == (entry.datetime, entry.start)
        ):
            return link
    return None


def complete(
    entries: list[RemoteHighlight], links: dict[str, AnnotationLink]
) -> list[RemoteHighlight]:
    """The entries with the positions an edit leaves out when they haven't changed."""
    done = []
    for entry in entries:
        link = find_link(links, entry)
        if link is not None and not entry.start:
            entry = replace(entry, start=link.start, end=link.end)
        done.append(entry)
    return done


def receive(
    db: Database,
    book_id: int,
    account: str,
    document: str,
    entries: list[RemoteHighlight],
    places: list[Place],
) -> Received:
    """Save the server's highlights, one place for each. All of them or, if anything goes
    wrong, none; so call it again with the same ones at will."""
    store, link_store = AnnotationStore(db), LinkStore(db)
    confirmations = []
    changed = False
    with db.write():
        links = link_store.links(book_id, account)
        everything = store.list(book_id, deleted=True)
        here = {a.uid: a for a in everything if not a.deleted}
        gone = {a.uid for a in everything if a.deleted}
        for entry, place in zip(entries, places, strict=True):
            theirs = _annotation(entry, place)
            link = find_link(links, entry)
            if link is not None:
                uid, base = link.uid, link.base.annotation(link.uid)
                if link.deleted == "everywhere":
                    base = None  # taken out of the server's trash
                elif link.deleted and link.base == NOT_SENT:
                    base = theirs  # sent, but the answer never came, and deleted since
            else:
                # Not from this server before, but it can have come through a note service.
                uid, base = _uid(store, book_id, document, entry.server_id), None
                if uid not in here:
                    twin = _twin([a for a in here.values() if a.uid not in links], entry, place)
                    uid = twin.uid if twin else uid
                if uid in gone:
                    base = theirs  # and it was deleted here
            theirs.uid = uid
            mine = here.get(uid)
            result = _merged(mine, theirs, base)
            if result is not None and result != mine:
                store.add(book_id, result)
                here[uid] = result
                changed = True
            links[uid] = AnnotationLink(
                uid=uid,
                datetime=entry.datetime or (link.datetime if link else ""),
                start=entry.start,
                end=entry.end,
                base=Base(
                    cfi=theirs.cfi,
                    quote=theirs.quote,
                    body=theirs.body,
                    color=theirs.color,
                    server_color=entry.color,
                    drawer=entry.drawer,
                    text=entry.text,
                    chapter=entry.chapter,
                ),
                server_id=entry.server_id,
                version=entry.version,
                deleted=link.deleted if link and result is None else "",
            )
            link_store.set(book_id, account, links[uid])
            confirmations.append(
                Confirmation(
                    server_id=entry.server_id,
                    version=entry.version,
                    # One deleted here needs no place, and only a confirmed one can be
                    # deleted there.
                    applied=bool(place.cfi) or result is None,
                    verified=place.exact,
                    start=entry.start,
                    end=entry.end,
                )
            )
    return Received(confirmations, changed)


def remove(db: Database, book_id: int, account: str, removals: tuple[Removal, ...]) -> int:
    """Delete here what was deleted on the server, and return how many that were. One that
    was edited here since is kept, and goes to the server as a new highlight."""
    store, link_store = AnnotationStore(db), LinkStore(db)
    count = 0
    with db.write():
        links = link_store.links(book_id, account)
        here = {a.uid: a for a in store.list(book_id)}
        for removal in removals:
            link = find_link(links, removal)
            if link is None:
                continue
            mine = here.get(link.uid)
            # The server had it before Avid sent it: deleted on another computer with the
            # same notes, so there is no edit to keep.
            if mine is not None and (link.base == NOT_SENT or _same(mine, link.base)):
                store.delete(mine.uid)
                count += 1
                mine = None
            if mine is None:
                link = replace(link, deleted="everywhere")
            else:
                # The server drops whatever has the deleted one's time and place.
                used = {other.datetime for other in links.values()}
                link = AnnotationLink(
                    uid=link.uid,
                    datetime=_unused(mine.updated_at, used),
                    start=link.start,
                    end=link.end,
                    base=replace(link.base, color=""),
                )
            links[link.uid] = link
            link_store.set(book_id, account, link)
    return count


def _merged(
    mine: Annotation | None, theirs: Annotation, base: Annotation | None
) -> Annotation | None:
    """What to keep of a highlight, or None when it was deleted here and hasn't been edited
    there since."""
    if mine is None and base is not None:
        base = base.with_(cfi=theirs.cfi)
        if _words(base.quote) == _words(theirs.quote):
            base = base.with_(quote=theirs.quote)
    elif mine is not None:
        # A place is what the page found, and spacing differs between apps: neither is an
        # edit, and they must not look like one.
        if _words(mine.quote) == _words(theirs.quote):
            theirs = theirs.with_(quote=mine.quote)
            if mine.cfi:
                theirs = _placed_like(theirs, mine)
        mine = _placed_like(mine, theirs)
        if base is not None:
            base = base.with_(cfi=theirs.cfi)
            if _words(base.quote) == _words(mine.quote):
                base = base.with_(quote=mine.quote)
        else:
            # The same highlight by another way (Blinko): the colour here does, and only
            # two different notes need merging.
            body = mine.body.strip() or theirs.body
            mine = mine.with_(body=body)
            theirs = theirs.with_(color=mine.color, body=theirs.body or body)
    merged = merge([mine] if mine else [], set(), [theirs], [base] if base else [])
    return merged.annotations[0] if merged.annotations else None


def _placed_like(a: Annotation, other: Annotation) -> Annotation:
    return a.with_(
        cfi=other.cfi,
        chapter=other.chapter,
        page=other.page,
        fraction=other.fraction,
        xpointer=other.xpointer,
        xpointer_end=other.xpointer_end,
    )


def _words(text: str) -> str:
    return "".join(text.split())


def _annotation(entry: RemoteHighlight, place: Place) -> Annotation:
    now = time.time()
    created = min(_timestamp(entry.datetime) or now, now)
    return Annotation(
        uid="",
        kind="highlight",
        cfi=place.cfi,
        quote=" ".join(entry.text.split()),
        body=entry.note.strip(),
        color=COLORS.get(entry.color, "yellow"),
        chapter=place.chapter or entry.chapter,
        page=place.page,
        fraction=place.fraction,
        xpointer=place.start,
        xpointer_end=place.end,
        created_at=created,
        updated_at=min(max(_timestamp(entry.updated), created), now),
    )


def _timestamp(text: str) -> float:
    """The server's local times ("2026-12-28 10:00:00"), or 0."""
    try:
        return time.mktime(time.strptime(text, DATETIME))
    except (ValueError, OverflowError):
        return 0.0


def _twin(candidates: list[Annotation], entry: RemoteHighlight, place: Place) -> Annotation | None:
    """The same highlight, come here by another way."""
    for a in candidates:
        same_place = place.cfi and (
            a.cfi == place.cfi or (a.xpointer, a.xpointer_end) == (place.start, place.end)
        )
        if a.kind == "highlight" and same_place and _words(a.quote) == _words(entry.text):
            return a
    return None


def _uid(store: AnnotationStore, book_id: int, document: str, server_id: int) -> str:
    """The same on every computer, so that two which both get a highlight here and share
    their notes through a note service end up with one. A second copy of the book on this
    computer gets another."""
    text = f"{document}:{server_id}"
    uid = "s" + hashlib.sha1(text.encode(), usedforsecurity=False).hexdigest()[:11]
    return uid if store.book_of(uid) in (None, book_id) else new_uid()


# -- sending -------------------------------------------------------------------------------


def outgoing(db: Database, book_id: int, account: str, limit: int) -> list[Outgoing]:
    """What was made or edited here since the server last had it, at most `limit` of them.

    A new highlight's identity is saved here before it is sent, so that it is the same one
    if the answer never comes and it has to be sent again."""
    link_store = LinkStore(db)
    found: list[Outgoing] = []
    with db.write():
        links = link_store.links(book_id, account)
        used = {link.datetime for link in links.values()}
        for a in AnnotationStore(db).list(book_id):
            if len(found) == limit:
                break
            if a.kind != "highlight":
                continue
            link = links.get(a.uid)
            if link is None:
                if not (a.cfi and a.xpointer and a.xpointer_end and a.quote.strip()):
                    continue  # no place in the server's terms
                made = _unused(a.created_at, used)
                used.add(made)
                link = AnnotationLink(a.uid, made, a.xpointer, a.xpointer_end, NOT_SENT)
                link_store.set(book_id, account, link)
            elif not link.start or not link.datetime or _same(a, link.base):
                continue
            base = link.base
            now_there = Base(
                cfi=a.cfi,
                quote=a.quote,
                body=a.body.strip(),
                color=a.color,
                # Its own names and text for what hasn't changed here.
                server_color=base.server_color
                if base.server_color and base.color == a.color
                else SENT_COLORS.get(a.color, a.color),
                drawer=base.drawer or "lighten",
                text=base.text or a.quote,
                chapter=base.chapter or ("" if link.server_id else a.chapter),
            )
            change = Change(
                datetime=link.datetime,
                updated=max(_datetime(a.updated_at), link.datetime),
                start=link.start,
                end=link.end,
                text=now_there.text,
                note=now_there.body,
                color=now_there.server_color,
                drawer=now_there.drawer,
                chapter=now_there.chapter,
            )
            found.append(Outgoing(change, replace(link, base=now_there)))
    return found


def sent(
    db: Database,
    book_id: int,
    account: str,
    changes: list[Outgoing],
    removals: tuple[Removal, ...],
) -> int:
    """The server has these now, but for the ones its answer says are deleted there; returns
    how many. Edits made here meanwhile still differ, and go next."""
    count = 0
    link_store = LinkStore(db)
    with db.write():
        links = link_store.links(book_id, account)
        dropped = {link.uid for r in removals if (link := find_link(links, r))}
        for out in changes:
            if out.link.uid in dropped:
                continue
            count += 1
            # Only what was sent: the server may have named it since.
            link = links.get(out.link.uid, out.link)
            link_store.set(book_id, account, replace(link, base=out.link.base))
    return count


@dataclass(frozen=True)
class Deletions:
    keep: list[tuple[str, str]]  # the complete list, as (key, datetime)
    links: list[AnnotationLink]  # what is missing from it


def undelivered(db: Database, book_id: int, account: str) -> list[AnnotationLink]:
    """What the reader deleted here and the server hasn't been told."""
    here = {a.uid for a in AnnotationStore(db).list(book_id)}
    links = LinkStore(db).links(book_id, account).values()
    return [link for link in links if link.deleted == "here" and link.uid not in here]


def deletions(db: Database, book_id: int, account: str, confirmed: set[int]) -> Deletions | None:
    """What to tell the server is deleted, or None. `confirmed` has the server's ids of
    everything confirmed since it was last asked to offer the whole book again."""
    link_store = LinkStore(db)
    waiting = undelivered(db, book_id, account)
    there = [link for link in waiting if link.server_id in confirmed]
    # Not offered again: the server doesn't have the others any more.
    delivered(db, book_id, account, [link for link in waiting if link not in there])
    gone = {link.uid for link in there}
    listed = [link for link in link_store.links(book_id, account).values() if link.uid not in gone]
    complete_list = len(listed) <= MAX_KEYS and all(_timestamp(link.datetime) for link in listed)
    if not there or not complete_list:
        return None
    return Deletions([(link.key, link.datetime) for link in listed], there)


def delivered(db: Database, book_id: int, account: str, links: list[AnnotationLink]) -> None:
    """The server has these deleted too."""
    link_store = LinkStore(db)
    with db.write():
        for link in links:
            link_store.set(book_id, account, replace(link, deleted="everywhere"))


def _unused(seconds: float, used: set[str]) -> str:
    """The time as the server writes it, or the next one free: two highlights of one second
    would be one to it, moved."""
    while (text := _datetime(seconds)) in used:
        seconds += 1
    return text


def _same(a: Annotation, base: Base) -> bool:
    return base != NOT_SENT and (a.body.strip(), a.color) == (base.body.strip(), base.color)


def _datetime(seconds: float) -> str:
    return time.strftime(DATETIME, time.localtime(seconds))
