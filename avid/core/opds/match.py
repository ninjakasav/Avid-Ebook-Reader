"""Which catalog entries are already in a library ("In library", frames 11 and 13).

An entry matches a book when an identifier matches (urn:uuid, ISBN, a URL), else when
the normalised title and the first author's surname do. The whole title must match when
both have a subtitle ("The Mahabharata: Volume 8" is not Volume 9); the main title alone
is enough when only one side has a subtitle ("Dune" and "Dune: Deluxe Edition"), unless
that subtitle carries a number, which marks a volume or part.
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
    """The main title: subtitles dropped."""
    title = re.split(r"[:;]", _fold(title), maxsplit=1)[0]
    title = ARTICLES.sub("", title.strip())
    return NON_WORD.sub(" ", title).strip()


def norm_full_title(title: str) -> str:
    title = ARTICLES.sub("", _fold(title).strip())
    return NON_WORD.sub(" ", title).strip()


def subtitle(title: str) -> str:
    parts = re.split(r"[:;]", title, maxsplit=1)
    return parts[1].strip() if len(parts) > 1 else ""


def numbered(text: str) -> bool:
    return bool(re.search(r"\d", text))


def surname(author: str) -> str:
    author = _fold(author).strip()
    if "," in author:  # "Austen, Jane"
        author = author.split(",", 1)[0]
    words = NON_WORD.sub(" ", author).split()
    return words[-1] if words else ""


def title_key(title: str, authors: list[str]) -> str:
    return f"{norm_title(title)}|{surname(authors[0]) if authors else ''}"


def full_title_key(title: str, authors: list[str]) -> str:
    return f"{norm_full_title(title)}|{surname(authors[0]) if authors else ''}"


def loose_match(a: str, b: str) -> bool:
    """Same main title (checked by the caller): do the subtitles allow it?"""
    sub_a, sub_b = subtitle(a), subtitle(b)
    if sub_a and sub_b:
        return False  # both have one, so the whole titles had to match
    return not numbered(sub_a or sub_b)


@dataclass
class LibraryIndex:
    identifiers: dict[str, int] = field(default_factory=dict)  # → book id
    titles: dict[str, int] = field(default_factory=dict)  # whole title → book id
    main_titles: dict[str, list[tuple[str, int]]] = field(default_factory=dict)
    entries: dict[str, int] = field(default_factory=dict)  # downloaded entry id → book id

    @classmethod
    def build(cls, db: Database, catalog_id: int | None = None) -> LibraryIndex:
        index = cls()
        if catalog_id is not None:
            for row in db.query(
                "SELECT d.entry_id, b.id FROM downloads d JOIN books b"
                " ON b.library_id = d.library_id AND b.rel_path = d.dest_rel_path"
                " WHERE d.catalog_id = ? AND d.state = 'done' AND b.missing = 0",
                (catalog_id,),
            ):
                index.entries[row["entry_id"]] = row["id"]
        rows = db.query(
            "SELECT b.id, b.title, b.authors, b.identifier FROM books b "
            "JOIN libraries l ON l.id = b.library_id WHERE b.missing = 0 ORDER BY b.id"
        )
        for row in rows:
            if row["identifier"]:
                index.identifiers.setdefault(norm_identifier(row["identifier"]), row["id"])
            authors = [a for a in (row["authors"] or "").split(" & ") if a]
            index.titles.setdefault(full_title_key(row["title"], authors), row["id"])
            index.main_titles.setdefault(title_key(row["title"], authors), []).append(
                (row["title"], row["id"])
            )
        return index

    def find(self, pub: Publication) -> int | None:
        if pub.id in self.entries:
            return self.entries[pub.id]
        for identifier in pub.identifiers:
            book_id = self.identifiers.get(norm_identifier(identifier))
            if book_id is not None:
                return book_id
        if not pub.title:
            return None
        book_id = self.titles.get(full_title_key(pub.title, pub.authors))
        if book_id is not None:
            return book_id
        for title, candidate in self.main_titles.get(title_key(pub.title, pub.authors), []):
            if loose_match(pub.title, title):
                return candidate
        return None
