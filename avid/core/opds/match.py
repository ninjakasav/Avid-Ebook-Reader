"""Which catalog entries are already in a library ("In library", frames 11 and 13).

An entry matches a book when an identifier matches (urn:uuid, ISBN, a URL), else when
the normalised title and the first author's surname do.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from avid.core.db import Database
from avid.core.opds.model import Publication

PREFIXES = ("urn:uuid:", "urn:isbn:", "isbn:", "uuid:", "url:", "urn:")
ARTICLES = re.compile(r"^(the|a|an|le|la|les|der|die|das|el)\s+")
NON_WORD = re.compile(r"[^\w]+")


def norm_identifier(value: str) -> str:
    value = value.strip().casefold()
    for prefix in PREFIXES:
        if value.startswith(prefix):
            value = value[len(prefix) :]
            break
    value = value.removeprefix("https://").removeprefix("http://").rstrip("/")
    if re.fullmatch(r"[\d\- x]{10,17}", value):  # an ISBN: digits only
        value = value.replace("-", "").replace(" ", "")
    return value


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in text if not unicodedata.combining(c))


def norm_title(title: str) -> str:
    title = re.split(r"[:;]", _fold(title), maxsplit=1)[0]  # drop subtitles
    title = ARTICLES.sub("", title.strip())
    return NON_WORD.sub(" ", title).strip()


def surname(author: str) -> str:
    author = _fold(author).strip()
    if "," in author:  # "Austen, Jane"
        author = author.split(",", 1)[0]
    words = NON_WORD.sub(" ", author).split()
    return words[-1] if words else ""


def title_key(title: str, authors: list[str]) -> str:
    return f"{norm_title(title)}|{surname(authors[0]) if authors else ''}"


@dataclass
class LibraryIndex:
    identifiers: dict[str, int] = field(default_factory=dict)  # → book id
    titles: dict[str, int] = field(default_factory=dict)

    @classmethod
    def build(cls, db: Database) -> LibraryIndex:
        index = cls()
        rows = db.query(
            "SELECT b.id, b.title, b.authors, b.identifier FROM books b "
            "JOIN libraries l ON l.id = b.library_id WHERE b.missing = 0 ORDER BY b.id"
        )
        for row in rows:
            if row["identifier"]:
                index.identifiers.setdefault(norm_identifier(row["identifier"]), row["id"])
            authors = [a for a in (row["authors"] or "").split(" & ") if a]
            index.titles.setdefault(title_key(row["title"], authors), row["id"])
        return index

    def find(self, pub: Publication) -> int | None:
        for identifier in pub.identifiers:
            book_id = self.identifiers.get(norm_identifier(identifier))
            if book_id is not None:
                return book_id
        if not pub.title:
            return None
        return self.titles.get(title_key(pub.title, pub.authors))
