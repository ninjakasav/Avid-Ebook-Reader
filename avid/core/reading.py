"""Reading progress and bookmarks, per book file."""

from __future__ import annotations

import time
from dataclasses import dataclass

from avid.core.db import Database

# A book counts as finished once the reader reaches this far. foliate-js reports the
# start of the last page, which is a little short of 1 in a long book.
FINISHED = 0.995


@dataclass(frozen=True)
class ReadingState:
    book_id: int
    position: str | None
    fraction: float
    finished: bool
    last_opened_at: float | None


@dataclass(frozen=True)
class Bookmark:
    id: int
    book_id: int
    position: str
    fraction: float
    label: str
    created_at: float


def is_finished(fraction: float) -> bool:
    return fraction >= FINISHED


class ReadingStore:
    def __init__(self, db: Database) -> None:
        self.db = db

    def state(self, book_id: int) -> ReadingState | None:
        rows = self.db.query(
            "SELECT book_id, position, fraction, finished, last_opened_at"
            " FROM reading_state WHERE book_id = ?",
            (book_id,),
        )
        if not rows:
            return None
        r = rows[0]
        return ReadingState(
            book_id=r["book_id"],
            position=r["position"],
            fraction=float(r["fraction"] or 0),
            finished=bool(r["finished"]),
            last_opened_at=r["last_opened_at"],
        )

    def mark_opened(self, book_id: int) -> None:
        """Note that the book was just opened, so it heads Continue reading."""
        with self.db.write() as conn:
            conn.execute(
                """
                INSERT INTO reading_state (book_id, last_opened_at) VALUES (?, ?)
                ON CONFLICT(book_id) DO UPDATE SET last_opened_at = excluded.last_opened_at
                """,
                (book_id, time.time()),
            )

    def save(self, book_id: int, position: str | None, fraction: float) -> None:
        fraction = min(max(float(fraction), 0.0), 1.0)
        with self.db.write() as conn:
            conn.execute(
                """
                INSERT INTO reading_state (book_id, position, fraction, last_opened_at, finished)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(book_id) DO UPDATE SET
                    position = excluded.position, fraction = excluded.fraction,
                    last_opened_at = excluded.last_opened_at, finished = excluded.finished
                """,
                (book_id, position, fraction, time.time(), int(is_finished(fraction))),
            )

    # -- bookmarks ------------------------------------------------------------------------

    def bookmarks(self, book_id: int) -> list[Bookmark]:
        rows = self.db.query(
            "SELECT id, book_id, position, fraction, label, created_at FROM bookmarks"
            " WHERE book_id = ? ORDER BY fraction, created_at",
            (book_id,),
        )
        return [
            Bookmark(
                id=r["id"],
                book_id=r["book_id"],
                position=r["position"],
                fraction=float(r["fraction"]),
                label=r["label"] or "",
                created_at=r["created_at"],
            )
            for r in rows
        ]

    def add_bookmark(self, book_id: int, position: str, fraction: float, label: str = "") -> int:
        with self.db.write() as conn:
            existing = conn.execute(
                "SELECT id FROM bookmarks WHERE book_id = ? AND position = ?",
                (book_id, position),
            ).fetchone()
            if existing:
                return int(existing[0])
            cur = conn.execute(
                "INSERT INTO bookmarks (book_id, position, fraction, label, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (book_id, position, min(max(float(fraction), 0.0), 1.0), label, time.time()),
            )
            return int(cur.lastrowid or 0)

    def remove_bookmark(self, bookmark_id: int) -> None:
        with self.db.write() as conn:
            conn.execute("DELETE FROM bookmarks WHERE id = ?", (bookmark_id,))
