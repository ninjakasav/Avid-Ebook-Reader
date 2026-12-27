"""Syncing one book's note, in two halves.

:func:`sync_note` talks to the service: it fetches the note, merges it with this
device's annotations and writes the result back where it changed. It can take a while,
so it works on a snapshot and touches no database. :func:`store_result` then records the
outcome, keeping what was edited here in the meantime.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from avid.core.annotations import Annotation, AnnotationStore, NoteLink
from avid.core.kosync import partial_md5
from avid.core.libraries import BookInfo
from avid.core.notesync.base import NoteService, RemoteNote
from avid.core.notesync.document import BookKey, parse, render
from avid.core.notesync.merge import merge


@dataclass(frozen=True)
class SyncResult:
    annotations: list[Annotation]
    changed_local: bool  # this device must take something from the server
    # The book's note after the sync and the text it holds, the next merge's base.
    note: RemoteNote | None = None
    base: str = ""
    unlink: bool = False  # there is nothing to keep a note for


# -- with the service ----------------------------------------------------------------------


def sync_note(
    service: NoteService,
    book: BookInfo,
    snapshot: list[Annotation],
    link: NoteLink | None,
    tag: str,
) -> SyncResult:
    """`snapshot` is the book's annotations, deleted ones included, and `link` what the
    last sync with this service left. Raises NoteSyncError, or OSError for the file."""
    key = BookKey(partial_md5(book.path), book.identifier)
    remote, gone = _fetch(service, link, key)
    base: list[Annotation] = []
    if link is not None and (gone or (remote is not None and remote.id == link.remote_id)):
        base = parse(link.base).annotations
    # A note that is gone counts as unchanged there.
    theirs = parse(remote.content).annotations if remote else base
    local = [a for a in snapshot if not a.deleted]
    merged = merge(local, {a.uid for a in snapshot if a.deleted}, theirs, base)

    if remote is None and not merged.annotations:
        # Nothing to keep anywhere: don't make an empty note.
        return SyncResult([], merged.changed_local, unlink=True)
    if gone and not merged.changed_remote:
        # Deleted on the server and nothing new here: leave it deleted. The link stays,
        # or the next sync would take the book for a new one.
        return SyncResult(merged.annotations, merged.changed_local)
    content = render(book.title, book.authors, merged.annotations, key, tag)
    if remote is None or remote.content.strip() != content.strip():
        remote = service.put(remote.id if remote else None, content, key)
    return SyncResult(merged.annotations, merged.changed_local, remote, content)


def _fetch(
    service: NoteService, link: NoteLink | None, key: BookKey
) -> tuple[RemoteNote | None, bool]:
    """The book's note, and whether the one synced last is gone with none in its place."""
    if link is not None:
        note = service.get(link.remote_id)
        if note is not None and not note.trashed:
            return note, False
    # Not synced yet, or another device made a fresh one since.
    note = service.find(key)
    return note, link is not None and note is None


# -- on this device ------------------------------------------------------------------------


def reconcile(
    snapshot: list[Annotation], current: list[Annotation], result: list[Annotation]
) -> list[Annotation]:
    """What to store: the sync's result with the edits made since its snapshot, which
    the next sync takes to the server. Annotations deleted since stay marked as deleted."""
    before = [a for a in snapshot if not a.deleted]
    known = {a.uid for a in before}
    removed = {a.uid: a for a in current if a.deleted and a.uid in known}
    kept = merge([a for a in current if not a.deleted], set(removed), result, before).annotations
    uids = {a.uid for a in kept}
    return kept + [a for uid, a in removed.items() if uid not in uids]


def store_result(
    store: AnnotationStore,
    book_id: int,
    service: str,
    snapshot: list[Annotation],
    result: SyncResult,
) -> bool:
    """Record a sync. Returns whether annotations were edited here while it ran, so that
    another sync is due."""
    now = time.time()
    # Text added on the server by hand has no times yet.
    dated = [
        a if a.created_at else a.with_(created_at=now, updated_at=now) for a in result.annotations
    ]
    current = store.list(book_id, deleted=True)
    final = reconcile(snapshot, current, dated)
    if final != current:
        store.replace(book_id, final)
    if result.unlink:
        store.clear_link(book_id)
    elif result.note is not None:
        store.set_link(book_id, service, result.note.id, result.note.updated_at, result.base)
    return {a.uid: a for a in snapshot} != {a.uid: a for a in current}
