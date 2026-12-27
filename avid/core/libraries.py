"""Libraries: one folder each. Adding, removing, listing, shelves and book queries."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from pathlib import Path

from avid.core.db import Database
from avid.core.formats import FORMAT_PRIORITY
from avid.core.metadata.languages import language_name
from avid.core.reading import ReadingStore


class LibraryError(ValueError):
    """A library can't be added as asked. The message is shown to the user."""


SHELF_SOURCES = ("folders", "series", "tags", "none")
GROUP_BY = ("none", "author", "series", "tags", "language")
SORT_BY = ("title", "author", "series", "year_desc", "year_asc")


@dataclass(frozen=True)
class BookInfo:
    """A book file, as the reader and the note document name it."""

    id: int
    path: str
    title: str
    authors: str  # "Terry Pratchett, Neil Gaiman"
    identifier: str
    format: str = ""


@dataclass(frozen=True)
class Library:
    id: int
    name: str
    root_path: str
    watch: bool
    status: str
    shelf_source: str = "folders"  # folders | series | tags | none
    preferred_format: str = "epub"
    group_by: str = "none"
    sort_by: str = "title"
    book_count: int = 0  # books, not files: the formats of one book count once
    opened_count: int = 0
    error_count: int = 0

    @property
    def use_shelves(self) -> bool:
        return self.shelf_source != "none"

    @property
    def reachable(self) -> bool:
        return os.path.isdir(self.root_path)


@dataclass
class Shelf:
    """A folder, series or tag. ``count`` is the books in it and in every shelf below it."""

    path: str
    name: str
    works: set[str] = field(default_factory=set, repr=False)
    children: list[Shelf] = field(default_factory=list)

    @property
    def count(self) -> int:
        return len(self.works)

    def walk(self, depth: int = 0):
        yield self, depth
        for child in self.children:
            yield from child.walk(depth + 1)


def format_order(preferred: str | None = None, override: str | None = None) -> list[str]:
    """Formats in the order they are picked to open a book."""
    order = [f for f in (override, preferred) if f]
    return order + [f for f in FORMAT_PRIORITY if f not in order]


def normalise_root(path: str | os.PathLike[str]) -> str:
    return os.path.realpath(os.path.expanduser(os.fspath(path)))


def display_path(path: str) -> str:
    """~/Books for a folder in the home directory, the full path otherwise."""
    home = str(Path.home())
    if path == home:
        return "~"
    if path.startswith(home + os.sep):
        return "~" + path[len(home) :]
    return path


class LibraryStore:
    def __init__(self, db: Database) -> None:
        self.db = db

    # -- libraries -----------------------------------------------------------------------

    def list(self) -> list[Library]:
        rows = self.db.query(
            """
            SELECT l.*,
                   (SELECT COUNT(DISTINCT b.work_key) FROM books b
                     WHERE b.library_id = l.id) AS book_count,
                   (SELECT COUNT(DISTINCT b.work_key) FROM books b
                      JOIN reading_state r ON r.book_id = b.id
                     WHERE b.library_id = l.id AND r.last_opened_at IS NOT NULL) AS opened_count,
                   (SELECT COUNT(*) FROM scan_errors e WHERE e.library_id = l.id) AS error_count
              FROM libraries l
             ORDER BY l.sort_order, l.id
            """
        )
        return [_library(row) for row in rows]

    def get(self, library_id: int) -> Library | None:
        return next((lib for lib in self.list() if lib.id == library_id), None)

    def validate_root(self, path: str | os.PathLike[str], exclude: int | None = None) -> str:
        """The normalised root, or LibraryError if it can't be a library.

        ``exclude`` skips one library, so an offline library can be pointed at its new place.
        """
        root = normalise_root(path)
        if not os.path.isdir(root):
            raise LibraryError("This folder doesn't exist or can't be opened.")
        for lib in self.list():
            if lib.id == exclude:
                continue
            other = lib.root_path
            if root == other:
                raise LibraryError(f"This folder is already the library {lib.name}.")
            if root.startswith(other.rstrip(os.sep) + os.sep):
                raise LibraryError(f"This folder is inside the library {lib.name}.")
            if other.startswith(root.rstrip(os.sep) + os.sep):
                raise LibraryError(f"This folder contains the library {lib.name}.")
        return root

    def add(
        self,
        path: str | os.PathLike[str],
        name: str | None = None,
        *,
        use_shelves: bool = True,
        watch: bool = False,
        shelf_source: str | None = None,
        preferred_format: str = "epub",
    ) -> Library:
        source = shelf_source or ("folders" if use_shelves else "none")
        if source not in SHELF_SOURCES:
            raise ValueError(f"unknown shelf source {source!r}")
        root = self.validate_root(path)
        name = (name or "").strip() or os.path.basename(root) or root
        with self.db.write() as conn:
            order = conn.execute(
                "SELECT COALESCE(MAX(sort_order), 0) + 1 FROM libraries"
            ).fetchone()[0]
            cur = conn.execute(
                "INSERT INTO libraries"
                " (name, root_path, use_shelves, shelf_source, preferred_format, watch,"
                "  sort_order, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    name,
                    root,
                    int(source != "none"),
                    source,
                    preferred_format,
                    int(watch),
                    order,
                    time.time(),
                ),
            )
            library_id = cur.lastrowid
        assert library_id is not None
        lib = self.get(library_id)
        assert lib is not None
        return lib

    def remove(self, library_id: int) -> None:
        """Forget a library and its index. Never touches the files."""
        with self.db.write() as conn:
            conn.execute("DELETE FROM libraries WHERE id = ?", (library_id,))

    def update(self, library_id: int, **values: object) -> None:
        allowed = {
            "name",
            "watch",
            "status",
            "last_scan_at",
            "root_path",
            "shelf_source",
            "preferred_format",
            "group_by",
            "sort_by",
        }
        unknown = set(values) - allowed
        if unknown:
            raise ValueError(f"can't update {sorted(unknown)}")
        for key, choices in (("group_by", GROUP_BY), ("sort_by", SORT_BY)):
            if key in values and values[key] not in choices:
                raise ValueError(f"unknown {key} {values[key]!r}")
        if "shelf_source" in values:
            if values["shelf_source"] not in SHELF_SOURCES:
                raise ValueError(f"unknown shelf source {values['shelf_source']!r}")
            values["use_shelves"] = int(values["shelf_source"] != "none")
        if not values:
            return
        columns = ", ".join(f"{key} = ?" for key in values)
        with self.db.write() as conn:
            conn.execute(
                f"UPDATE libraries SET {columns} WHERE id = ?", (*values.values(), library_id)
            )

    def set_status(self, library_id: int, status: str) -> None:
        self.update(library_id, status=status)

    def scan_errors(self, library_id: int) -> list[tuple[str, str]]:
        rows = self.db.query(
            "SELECT rel_path, error FROM scan_errors WHERE library_id = ? ORDER BY rel_path",
            (library_id,),
        )
        return [(row[0], row[1]) for row in rows]

    # -- shelves -------------------------------------------------------------------------

    def shelves(self, library_id: int, source: str | None = None) -> Shelf:
        """Shelves from folders, series or tags, with book counts. The root's path is ''.

        Folders and tags nest ('Fiction/Fantasy'); series are one level.
        """
        lib = self.get(library_id)
        source = source or (lib.shelf_source if lib else "folders")
        root = Shelf(path="", name="")
        if source == "none":
            return root
        values = self._shelf_values(library_id, source)
        root.works.update(work for _, work in values)
        index: dict[str, Shelf] = {"": root}
        for value, work in values:
            if not value:
                continue
            parts = [value] if source == "series" else value.split("/")
            parent = root
            for depth in range(1, len(parts) + 1):
                path = "/".join(parts[:depth])
                node = index.get(path)
                if node is None:
                    node = Shelf(path=path, name=parts[depth - 1])
                    index[path] = node
                    parent.children.append(node)
                node.works.add(work)
                parent = node
        for node in index.values():
            node.children.sort(key=lambda s: s.name.casefold())
        return root

    def _shelf_values(self, library_id: int, source: str) -> list[tuple[str, str]]:
        if source == "tags":
            sql = (
                "SELECT t.tag, b.work_key FROM books b JOIN book_tags t ON t.book_id = b.id"
                " WHERE b.library_id = ?"
            )
        elif source == "series":
            sql = "SELECT COALESCE(series, ''), work_key FROM books WHERE library_id = ?"
        else:
            sql = "SELECT shelf_path, work_key FROM books WHERE library_id = ?"
        return [(row[0], row[1]) for row in self.db.query(sql, (library_id,))]

    # -- books ---------------------------------------------------------------------------

    def books(self, library_id: int, shelf_path: str = "") -> list[dict]:
        """Books (works) in a library or a shelf, each with every format it comes in.

        Each dict describes the file that opens: the book's own "Open as" choice, else the
        library's preferred format, else FORMAT_PRIORITY. Progress comes from whichever
        format was read last. Sorted by title, or by series number on a series shelf.
        """
        lib = self.get(library_id)
        if lib is None:
            return []
        source = lib.shelf_source
        rows = self.db.query(
            """
            SELECT b.id, b.title, b.authors, b.format, b.cover_key, b.rel_path, b.missing,
                   b.series, b.series_index, b.fingerprint, b.work_key, b.shelf_path,
                   b.sort_title, b.year, b.author_sort, b.language,
                   COALESCE(r.fraction, 0) AS fraction, r.last_opened_at
              FROM books b LEFT JOIN reading_state r ON r.book_id = b.id
             WHERE b.library_id = ?
            """,
            (library_id,),
        )
        in_shelf = self._shelf_filter(library_id, source, shelf_path)
        overrides: dict[str, str] = {
            row[0]: row[1]
            for row in self.db.query(
                "SELECT work_key, format FROM work_formats WHERE library_id = ?", (library_id,)
            )
        }
        tags_by_book: dict[int, list[str]] = {}
        for book_id, tag in self.db.query(
            "SELECT t.book_id, t.tag FROM book_tags t JOIN books b ON b.id = t.book_id"
            " WHERE b.library_id = ? ORDER BY t.tag COLLATE NOCASE",
            (library_id,),
        ):
            tags_by_book.setdefault(book_id, []).append(tag)
        marks: dict[int, dict[str, int]] = {}
        for book_id, kind, n in self.db.query(
            "SELECT a.book_id, a.kind, COUNT(*) FROM annotations a"
            " JOIN books b ON b.id = a.book_id"
            " WHERE b.library_id = ? AND a.deleted_at IS NULL GROUP BY a.book_id, a.kind",
            (library_id,),
        ):
            marks.setdefault(book_id, {})[kind] = n
        works: dict[str, list] = {}
        for row in rows:
            works.setdefault(row["work_key"], []).append(row)
        result = []
        for key, files in works.items():
            if not any(in_shelf(row) for row in files):
                continue
            order = format_order(lib.preferred_format, overrides.get(key))
            files.sort(
                key=lambda r: (
                    order.index(r["format"]) if r["format"] in order else len(order),
                    r["rel_path"],
                )
            )
            chosen = files[0]
            read = max(files, key=lambda r: r["last_opened_at"] or 0)
            formats = sorted(
                {r["format"] for r in files},
                key=lambda f: order.index(f) if f in order else len(order),
            )
            book = dict(chosen)
            book.update(
                fraction=read["fraction"] if read["last_opened_at"] else 0.0,
                opened=read["last_opened_at"] is not None,
                formats=formats,
                format_override=overrides.get(key, ""),
                files=[r["id"] for r in files],
                # Notes belong to a file, as their places do: the ones this file opens with.
                highlights=marks.get(chosen["id"], {}).get("highlight", 0),
                notes=marks.get(chosen["id"], {}).get("note", 0),
                # Fill gaps in the chosen file from the work's other files.
                year=next((r["year"] for r in files if r["year"]), None),
                author_sort=next((r["author_sort"] for r in files if r["author_sort"]), ""),
                language=language_name(next((r["language"] for r in files if r["language"]), "")),
                tags=sorted(
                    {t for r in files for t in tags_by_book.get(r["id"], [])}, key=str.casefold
                ),
            )
            result.append(book)
        if source == "series" and shelf_path:
            result.sort(
                key=lambda b: (b["series_index"] is None, b["series_index"] or 0, b["sort_title"])
            )
        else:
            result.sort(key=lambda b: (b["sort_title"].casefold(), b["id"]))
        return result

    def _shelf_filter(self, library_id: int, source: str, shelf: str):
        if not shelf or source == "none":
            return lambda row: True
        if source == "series":
            return lambda row: row["series"] == shelf
        if source == "tags":
            tagged = {
                row[0]
                for row in self.db.query(
                    "SELECT DISTINCT b.id FROM books b JOIN book_tags t ON t.book_id = b.id"
                    " WHERE b.library_id = ? AND (t.tag = ? OR substr(t.tag, 1, ?) = ?)",
                    (library_id, shelf, len(shelf) + 1, shelf + "/"),
                )
            }
            return lambda row: row["id"] in tagged
        prefix = shelf + "/"
        return lambda row: row["shelf_path"] == shelf or row["shelf_path"].startswith(prefix)

    def set_book_format(self, library_id: int, work_key: str, fmt: str | None) -> None:
        """'Open as': the format this book opens in. None goes back to the library's choice."""
        with self.db.write() as conn:
            if fmt:
                conn.execute(
                    "INSERT OR REPLACE INTO work_formats (library_id, work_key, format)"
                    " VALUES (?, ?, ?)",
                    (library_id, work_key, fmt),
                )
            else:
                conn.execute(
                    "DELETE FROM work_formats WHERE library_id = ? AND work_key = ?",
                    (library_id, work_key),
                )

    def tags(self, book_id: int) -> list[str]:
        return [
            r[0]
            for r in self.db.query(
                "SELECT tag FROM book_tags WHERE book_id = ? ORDER BY tag", (book_id,)
            )
        ]

    def continue_reading(self, limit: int = 2) -> list[dict]:
        rows = self.db.query(
            """
            SELECT b.id, b.title, b.authors, b.cover_key, b.library_id, r.fraction
              FROM reading_state r JOIN books b ON b.id = r.book_id
             WHERE r.last_opened_at IS NOT NULL AND r.finished = 0
             ORDER BY r.last_opened_at DESC
             LIMIT ?
            """,
            (limit,),
        )
        return [dict(row) for row in rows]

    def book_info(self, book_id: int) -> BookInfo | None:
        rows = self.db.query(
            "SELECT b.title, b.authors, b.identifier, b.format, b.rel_path, l.root_path"
            " FROM books b JOIN libraries l ON l.id = b.library_id WHERE b.id = ?",
            (book_id,),
        )
        if not rows:
            return None
        r = rows[0]
        path = os.path.join(r["root_path"], r["rel_path"])
        return BookInfo(
            id=book_id,
            path=path,
            title=r["title"] or os.path.basename(path),
            authors=(r["authors"] or "").replace(" & ", ", "),
            identifier=r["identifier"] or "",
            format=r["format"],
        )

    def book_path(self, book_id: int) -> str | None:
        rows = self.db.query(
            "SELECT l.root_path, b.rel_path FROM books b JOIN libraries l ON l.id = b.library_id"
            " WHERE b.id = ?",
            (book_id,),
        )
        return os.path.join(rows[0][0], rows[0][1]) if rows else None

    def set_progress(self, book_id: int, fraction: float, position: str | None = None) -> None:
        """Record reading progress (the reader uses ReadingStore; tests and demos use this)."""
        ReadingStore(self.db).save(book_id, position, fraction)


def _library(row) -> Library:
    return Library(
        id=row["id"],
        name=row["name"],
        root_path=row["root_path"],
        watch=bool(row["watch"]),
        shelf_source=row["shelf_source"],
        preferred_format=row["preferred_format"],
        group_by=row["group_by"],
        sort_by=row["sort_by"],
        status=row["status"],
        book_count=row["book_count"],
        opened_count=row["opened_count"],
        error_count=row["error_count"],
    )


# -- sorting and grouping ---------------------------------------------------------------

NO_GROUP = {
    "author": "Unknown author",
    "series": "Not in a series",
    "tags": "No genre",
    "language": "Unknown language",
}


@dataclass
class BookGroup:
    key: str  # what the group sorts by; '' for the "Unknown …" group, which goes last
    name: str
    books: list[dict]


def _title_key(b: dict) -> str:
    return b["sort_title"].casefold()


def _series_key(b: dict) -> tuple:
    return (b["series"] is None, (b["series"] or "").casefold(), b["series_index"] or 0)


def _sort_key(sort_by: str):
    if sort_by == "author":
        return lambda b: (
            not b["author_sort"],
            b["author_sort"].casefold(),
            *_series_key(b),
            _title_key(b),
        )
    if sort_by == "series":
        return lambda b: (*_series_key(b), _title_key(b))
    if sort_by == "year_desc":
        return lambda b: (b["year"] is None, -(b["year"] or 0), _title_key(b))
    if sort_by == "year_asc":
        return lambda b: (b["year"] is None, b["year"] or 0, _title_key(b))
    return _title_key


def sort_books(books: list[dict], sort_by: str) -> list[dict]:
    """Books from LibraryStore.books(), sorted. Missing values (no series, no year) go last."""
    return sorted(books, key=_sort_key(sort_by))


def group_books(books: list[dict], group_by: str, sort_by: str) -> list[BookGroup]:
    """Books in groups sorted by name, with 'Unknown …' last; books sorted inside each.

    A book is in every genre it has, and under its first author only.
    """
    if group_by not in NO_GROUP:
        return [BookGroup("", "", sort_books(books, sort_by))]
    groups: dict[str, BookGroup] = {}

    def put(key: str, name: str, book: dict) -> None:
        groups.setdefault(key, BookGroup(key, name, [])).books.append(book)

    for book in books:
        if group_by == "author":
            first = book["authors"].split(" & ")[0].strip()
            # Calibre's sort name covers every author: "Abelson, Harold & Sussman, …".
            sort = book["author_sort"].split(" & ")[0].strip() or first
            put(sort.casefold() if first else "", first, book)
        elif group_by == "series":
            put((book["series"] or "").casefold(), book["series"] or "", book)
        elif group_by == "tags":
            for tag in book["tags"] or [""]:
                put(tag.casefold(), tag, book)
        else:
            put(book["language"].casefold(), book["language"], book)
    result = sorted(groups.values(), key=lambda g: (g.key == "", g.key))
    for group in result:
        group.name = group.name or NO_GROUP[group_by]
        group.books = sort_books(group.books, sort_by)
    return result
