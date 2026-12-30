"""Which of a sync server's highlights each annotation here is, and what the server last
had for it."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass

from avid.core.annotations import Annotation
from avid.core.db import Database


@dataclass(frozen=True)
class Base:
    """A highlight as the server last had it: its place and text here, and its colour and
    style in the server's own names, which have more of them than Avid."""

    cfi: str = ""
    quote: str = ""
    body: str = ""
    color: str = "yellow"  # Avid's
    server_color: str = ""
    drawer: str = ""
    text: str = ""  # the server's own spacing, where `quote` is tidied
    chapter: str = ""

    @classmethod
    def parse(cls, stored: str) -> Base:
        try:
            data = json.loads(stored)
            return cls(**{k: str(v) for k, v in data.items() if k in cls.__dataclass_fields__})
        except (ValueError, AttributeError):
            return cls()

    def annotation(self, uid: str) -> Annotation:
        return Annotation(uid=uid, cfi=self.cfi, quote=self.quote, body=self.body, color=self.color)


@dataclass(frozen=True)
class AnnotationLink:
    uid: str
    datetime: str
    start: str  # XPointers
    end: str
    base: Base
    server_id: int | None = None  # not known yet for one that was made here
    version: int = 0
    deleted: str = ""  # "here" until the server knows, then "everywhere"

    @property
    def key(self) -> str:
        """What the server knows it by, whoever made it."""
        text = f"{self.datetime}|{self.start}"
        return hashlib.md5(text.encode(), usedforsecurity=False).hexdigest()


class LinkStore:
    def __init__(self, db: Database) -> None:
        self.db = db

    def links(self, book_id: int, account: str) -> dict[str, AnnotationLink]:
        """The book's links with this account, by annotation."""
        rows = self.db.query(
            "SELECT uid, server_id, version, datetime, pos0, pos1, base, deleted"
            " FROM annotation_links"
            " WHERE book_id = ? AND account = ?",
            (book_id, account),
        )
        return {
            r["uid"]: AnnotationLink(
                uid=r["uid"],
                datetime=r["datetime"],
                start=r["pos0"],
                end=r["pos1"],
                base=Base.parse(r["base"]),
                server_id=r["server_id"],
                version=r["version"],
                deleted=r["deleted"],
            )
            for r in rows
        }

    def set(self, book_id: int, account: str, link: AnnotationLink) -> None:
        with self.db.write() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO annotation_links"
                " (book_id, account, uid, server_id, version, datetime, pos0, pos1, base,"
                " deleted) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    book_id,
                    account,
                    link.uid,
                    link.server_id,
                    link.version,
                    link.datetime,
                    link.start,
                    link.end,
                    json.dumps(asdict(link.base), ensure_ascii=False),
                    link.deleted,
                ),
            )
