"""Highlights and notes, per book.

An annotation is a highlight (a passage, maybe with a note) or a note on its own at a
place in the book. Its ``uid`` is its identity on every device and on the note server;
the row id is only this database's. Deleting marks the row (``deleted_at``) so the next
sync can take it off the server too; :meth:`AnnotationStore.replace` then drops it.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field, replace

from avid.core.db import Database

KINDS = ("highlight", "note")
COLORS = ("yellow", "green", "blue", "pink")


def new_uid() -> str:
    return uuid.uuid4().hex[:12]


@dataclass
class Annotation:
    uid: str
    kind: str = "highlight"
    cfi: str = ""
    quote: str = ""
    body: str = ""
    color: str = "yellow"
    chapter: str = ""
    page: int = 0
    fraction: float = 0.0
    xpointer: str = ""  # its start, for KOReader
    xpointer_end: str = ""  # a highlight's end
    created_at: float = field(default_factory=time.time)
    updated_at: float = 0.0
    deleted: bool = False

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            self.kind = "note"
        if self.color not in COLORS:
            self.color = "yellow"
        if not self.updated_at:
            self.updated_at = self.created_at

    def content(self) -> tuple:
        """What a person can change; two annotations with the same content are the same
        edit, wherever they came from."""
        return (self.kind, self.cfi, self.quote.strip(), self.body.strip(), self.color)

    def with_(self, **changes) -> Annotation:
        return replace(self, **changes)


@dataclass(frozen=True)
class NoteLink:
    book_id: int
    service: str
    remote_id: str
    remote_updated_at: str
    base: str
    synced_at: float


_COLUMNS = (
    "uid, kind, cfi, quote, body, color, chapter, page, fraction, xpointer, xpointer_end,"
    " created_at, updated_at, deleted_at"
)


def _row(r) -> Annotation:
    return Annotation(
        uid=r["uid"],
        kind=r["kind"],
        cfi=r["cfi"] or "",
        quote=r["quote"] or "",
        body=r["body"] or "",
        color=r["color"] or "yellow",
        chapter=r["chapter"] or "",
        page=int(r["page"] or 0),
        fraction=float(r["fraction"] or 0),
        xpointer=r["xpointer"] or "",
        xpointer_end=r["xpointer_end"] or "",
        created_at=float(r["created_at"]),
        updated_at=float(r["updated_at"]),
        deleted=r["deleted_at"] is not None,
    )


def sort_key(a: Annotation) -> tuple:
    """Book order: placed ones by where they are, unplaced ones last."""
    return (not a.cfi, a.fraction, a.page, a.created_at)


class AnnotationStore:
    def __init__(self, db: Database) -> None:
        self.db = db

    def list(self, book_id: int, *, deleted: bool = False) -> list[Annotation]:
        """The book's annotations in book order; with `deleted`, the deleted ones too."""
        where = "" if deleted else " AND deleted_at IS NULL"
        rows = self.db.query(
            f"SELECT {_COLUMNS} FROM annotations WHERE book_id = ?{where}", (book_id,)
        )
        return sorted((_row(r) for r in rows), key=sort_key)

    def get(self, uid: str) -> Annotation | None:
        rows = self.db.query(f"SELECT {_COLUMNS} FROM annotations WHERE uid = ?", (uid,))
        return _row(rows[0]) if rows else None

    def book_of(self, uid: str) -> int | None:
        rows = self.db.query("SELECT book_id FROM annotations WHERE uid = ?", (uid,))
        return int(rows[0]["book_id"]) if rows else None

    def counts(self, book_id: int) -> dict[str, int]:
        rows = self.db.query(
            "SELECT kind, COUNT(*) AS n FROM annotations"
            " WHERE book_id = ? AND deleted_at IS NULL GROUP BY kind",
            (book_id,),
        )
        counts = {k: 0 for k in KINDS}
        counts.update({r["kind"]: int(r["n"]) for r in rows})
        return counts

    def add(self, book_id: int, annotation: Annotation) -> Annotation:
        with self.db.write() as conn:
            self._upsert(conn, book_id, annotation)
        return annotation

    def update(self, uid: str, **changes) -> Annotation | None:
        current = self.get(uid)
        book_id = self.book_of(uid)
        if current is None or book_id is None or current.deleted:
            return None
        changed = current.with_(**changes)
        if changed == current:
            return current
        changed.updated_at = time.time()
        with self.db.write() as conn:
            self._upsert(conn, book_id, changed)
        return changed

    def set_ends(self, uid: str, start: str, end: str) -> None:
        """Where a highlight is, for KOReader. Not an edit, so its time stays."""
        with self.db.write() as conn:
            conn.execute(
                "UPDATE annotations SET xpointer = ?, xpointer_end = ? WHERE uid = ?",
                (start, end, uid),
            )

    def delete(self, uid: str) -> None:
        now = time.time()
        with self.db.write() as conn:
            conn.execute(
                "UPDATE annotations SET deleted_at = ?, updated_at = ? WHERE uid = ?",
                (now, now, uid),
            )
            # The note service's sync drops the row, so a sync server's own mark is kept
            # with its link.
            conn.execute("UPDATE annotation_links SET deleted = 'here' WHERE uid = ?", (uid,))

    def replace(self, book_id: int, annotations: list[Annotation]) -> None:
        """Make the book's annotations exactly these (after a sync): rows not among them
        go, deleted marks included, unless the list carries them."""
        uids = {a.uid for a in annotations}
        with self.db.write() as conn:
            existing = conn.execute(
                "SELECT uid FROM annotations WHERE book_id = ?", (book_id,)
            ).fetchall()
            for (uid,) in existing:
                if uid not in uids:
                    conn.execute("DELETE FROM annotations WHERE uid = ?", (uid,))
            for a in annotations:
                self._upsert(conn, book_id, a)

    @staticmethod
    def _upsert(conn, book_id: int, a: Annotation) -> None:
        conn.execute(
            """
            INSERT INTO annotations (book_id, uid, kind, cfi, quote, body, color, chapter,
                                     page, fraction, xpointer, xpointer_end, created_at,
                                     updated_at, deleted_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(uid) DO UPDATE SET
                kind = excluded.kind, cfi = excluded.cfi, quote = excluded.quote,
                body = excluded.body, color = excluded.color, chapter = excluded.chapter,
                page = excluded.page, fraction = excluded.fraction,
                xpointer = excluded.xpointer, xpointer_end = excluded.xpointer_end,
                updated_at = excluded.updated_at,
                deleted_at = excluded.deleted_at
            """,
            (
                book_id,
                a.uid,
                a.kind,
                a.cfi or None,
                a.quote,
                a.body,
                a.color,
                a.chapter,
                a.page,
                a.fraction,
                a.xpointer or None,
                a.xpointer_end or None,
                a.created_at,
                a.updated_at,
                a.updated_at if a.deleted else None,
            ),
        )

    # -- the link to the note server --------------------------------------------------------

    def link(self, book_id: int) -> NoteLink | None:
        rows = self.db.query(
            "SELECT book_id, service, remote_id, remote_updated_at, base, synced_at"
            " FROM note_links WHERE book_id = ?",
            (book_id,),
        )
        if not rows:
            return None
        r = rows[0]
        return NoteLink(
            book_id=r["book_id"],
            service=r["service"],
            remote_id=r["remote_id"],
            remote_updated_at=r["remote_updated_at"],
            base=r["base"],
            synced_at=float(r["synced_at"]),
        )

    def set_link(
        self, book_id: int, service: str, remote_id: str, updated_at: str, base: str
    ) -> None:
        with self.db.write() as conn:
            conn.execute(
                """
                INSERT INTO note_links (book_id, service, remote_id, remote_updated_at, base,
                                        synced_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(book_id) DO UPDATE SET
                    service = excluded.service, remote_id = excluded.remote_id,
                    remote_updated_at = excluded.remote_updated_at, base = excluded.base,
                    synced_at = excluded.synced_at
                """,
                (book_id, service, remote_id, updated_at, base, time.time()),
            )

    def clear_link(self, book_id: int) -> None:
        with self.db.write() as conn:
            conn.execute("DELETE FROM note_links WHERE book_id = ?", (book_id,))

    def clear_links(self, service: str) -> None:
        """Forget every book's note on a service (signing out of it)."""
        with self.db.write() as conn:
            conn.execute("DELETE FROM note_links WHERE service = ?", (service,))
