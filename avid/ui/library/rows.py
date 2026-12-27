"""How libraries, shelves and books become rows and texts. No state, no signals."""

from __future__ import annotations

import os
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from avid.core.formats import FORMAT_PRIORITY, format_label
from avid.core.libraries import (
    GROUP_BY,
    SHELF_SOURCES,
    SORT_BY,
    BookGroup,
    Library,
    Shelf,
    display_path,
)
from avid.ui.format import count_text, cover_source, palette_index

SHELF_LABELS = {"folders": "Folder", "series": "Series", "tags": "Genre", "none": ""}
SHELF_NAMES = {"folders": "Folders", "series": "Series", "tags": "Genres", "none": "None"}
GROUP_LABELS = {
    "none": "None",
    "author": "Author",
    "series": "Series",
    "tags": "Genre",
    "language": "Language",
}
GROUP_PLURALS = {
    "author": ("author", "authors"),
    "series": ("series", "series"),
    "tags": ("genre", "genres"),
    "language": ("language", "languages"),
}
SORT_LABELS = {
    "title": "Title",
    "author": "Author",
    "series": "Series",
    "year_desc": "Newest",
    "year_asc": "Oldest",
}

# Choices for the library's selects, as {value, text}.
FORMATS = [{"value": f, "text": format_label(f)} for f in FORMAT_PRIORITY]
SHELVES = [{"value": s, "text": SHELF_NAMES[s]} for s in SHELF_SOURCES]
GROUPS = [{"value": g, "text": GROUP_LABELS[g]} for g in GROUP_BY]
SORTS = [{"value": s, "text": SORT_LABELS[s]} for s in SORT_BY]


def library_row(
    lib: Library, scanning: tuple[int, int] | None, dismissed: int | None
) -> dict[str, Any]:
    """`scanning` is the running scan's progress; `dismissed`, the number of unreadable
    files the user has been told about."""
    done, total = scanning or (0, 0)
    return {
        "libraryId": lib.id,
        "name": lib.name,
        "rootPath": lib.root_path,
        "displayPath": display_path(lib.root_path),
        "status": "scanning" if scanning else lib.status,
        "bookCount": lib.book_count,
        "openedCount": lib.opened_count,
        "errorCount": lib.error_count,
        "showErrors": lib.error_count > 0 and lib.error_count != dismissed,
        "useShelves": lib.use_shelves,
        "shelfSource": lib.shelf_source,
        "preferredFormat": lib.preferred_format,
        "groupBy": lib.group_by,
        "sortBy": lib.sort_by,
        "watch": lib.watch,
        "scanDone": done,
        "scanTotal": total,
    }


def shelf_rows(root: Shelf, expanded: set[str]) -> list[dict[str, Any]]:
    """The visible part of the shelf tree, flattened."""
    rows: list[dict[str, Any]] = []

    def add(shelf: Shelf, depth: int) -> None:
        for child in shelf.children:
            is_open = child.path in expanded
            rows.append(
                {
                    "path": child.path,
                    "name": child.name,
                    "count": child.count,
                    "depth": depth,
                    "hasChildren": bool(child.children),
                    "expanded": is_open,
                }
            )
            if is_open:
                add(child, depth + 1)

    add(root, 0)
    return rows


def _card(b: dict[str, Any], covers: Path) -> dict[str, Any]:
    return {
        "bookId": b["id"],
        "title": b["title"],
        "authors": b["authors"].replace(" & ", ", "),
        "coverSource": cover_source(b["cover_key"], covers),
        "fraction": float(b["fraction"] or 0),
        "paletteIndex": palette_index(b["title"]),
    }


def continue_row(b: dict[str, Any], covers: Path) -> dict[str, Any]:
    """A book from LibraryStore.continue_reading() for the sidebar."""
    return _card(b, covers)


def book_row(b: dict[str, Any], covers: Path) -> dict[str, Any]:
    """A work from LibraryStore.books() as the book models' row."""
    return {
        **_card(b, covers),
        "opened": bool(b["opened"]),
        "format": b["format"],
        "relPath": b["rel_path"],
        "workKey": b["work_key"],
        "formats": b["formats"],
        "formatsText": " · ".join(format_label(f) for f in b["formats"])
        if len(b["formats"]) > 1
        else "",
        "formatOverride": b["format_override"],
        "year": b["year"] or 0,
        "series": b["series"] or "",
        "seriesIndex": b["series_index"] or 0,
        "language": b["language"],
        "highlights": b["highlights"],
        "notes": b["notes"],
    }


def unique_books(groups: Iterable[BookGroup]) -> list[dict[str, Any]]:
    """The groups' books in order. A book in two genres is listed once."""
    books: dict[int, dict[str, Any]] = {}
    for group in groups:
        for b in group.books:
            books.setdefault(b["id"], b)
    return list(books.values())


def grouped_rows(
    groups: Iterable[BookGroup], collapsed: set[str], columns: int, covers: Path
) -> list[dict[str, Any]]:
    """The grouped view: a header per group, then rows of up to `columns` books."""
    rows: list[dict[str, Any]] = []
    for group in groups:
        closed = group.key in collapsed
        rows.append(
            {
                "kind": "header",
                "groupKey": group.key,
                "title": group.name,
                "count": len(group.books),
                "collapsed": closed,
                "books": [],
            }
        )
        if closed:
            continue
        for start in range(0, len(group.books), columns):
            chunk = group.books[start : start + columns]
            rows.append(
                {
                    "kind": "books",
                    "groupKey": group.key,
                    "title": "",
                    "count": len(chunk),
                    "collapsed": False,
                    "books": [book_row(b, covers) for b in chunk],
                }
            )
    return rows


def summary(
    library: dict[str, Any],
    shelf: str,
    *,
    shown: int,
    total: int,
    searching: bool,
    groups: Iterable[BookGroup],
) -> str:
    """The line under the title: "12 books · 4 authors · 3 opened · ~/Books"."""
    books = f"{shown:,} of {count_text(total, 'book')}" if searching else count_text(shown, "book")
    parts = [books]
    groups = list(groups)
    if library["groupBy"] in GROUP_PLURALS and groups:
        parts.append(
            count_text(sum(1 for g in groups if g.key), *GROUP_PLURALS[library["groupBy"]])
        )
    if not shelf and library["openedCount"]:
        parts.append(f"{library['openedCount']:,} opened")
    if shelf and library["shelfSource"] != "folders":
        parts.append(f"{SHELF_LABELS[library['shelfSource']]} in {library['name']}")
    else:
        folder = library["displayPath"]
        parts.append(os.path.join(folder, shelf) if shelf else folder)
    return " · ".join(parts)
