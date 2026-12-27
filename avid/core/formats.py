"""The book formats Avid reads: the one table everything else is derived from."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class BookFormat:
    name: str  # as stored in the database
    label: str
    suffixes: tuple[str, ...]  # the first one names downloaded files
    reader: str  # the module in avid.core.metadata that reads it
    media_types: tuple[str, ...]  # servers spell some of them several ways


# In order of preference: which file of a book opens, after the user's own choice.
FORMATS = (
    BookFormat("epub", "EPUB", (".epub",), "epub", ("application/epub+zip",)),
    BookFormat(
        "kepub",
        "KEPUB",
        (".kepub",),
        "epub",
        ("application/kepub+zip", "application/x-kobo-epub+zip"),
    ),
    BookFormat(
        "azw3",
        "AZW3",
        (".azw3",),
        "mobi",
        (
            "application/x-mobi8-ebook",
            "application/vnd.amazon.ebook",
            "application/vnd.amazon.mobi8-ebook",
        ),
    ),
    BookFormat("mobi", "MOBI", (".mobi", ".azw"), "mobi", ("application/x-mobipocket-ebook",)),
    BookFormat(
        "fb2",
        "FB2",
        (".fb2", ".fb2.zip"),
        "fb2",
        (
            "application/x-fictionbook+xml",
            "application/fb2",
            "text/fb2+xml",
            "application/fb2+zip",
            "application/x-zip-compressed-fb2",
        ),
    ),
    # CBZ only: RAR comics (application/x-cbr) are not supported.
    BookFormat(
        "cbz", "CBZ", (".cbz",), "cbz", ("application/vnd.comicbook+zip", "application/x-cbz")
    ),
)
BY_NAME = {f.name: f for f in FORMATS}
FORMAT_PRIORITY = tuple(BY_NAME)
FORMAT_BY_SUFFIX = {suffix: f.name for f in FORMATS for suffix in f.suffixes}
FORMAT_BY_MIME = {mime: f.name for f in FORMATS for mime in f.media_types}


def format_label(name: str) -> str:
    return BY_NAME[name].label if name in BY_NAME else name.upper()


def suffix_of(name: str) -> str | None:
    lower = name.lower()
    if lower.endswith(".fb2.zip"):
        return ".fb2.zip"
    ext = os.path.splitext(lower)[1]
    return ext if ext in FORMAT_BY_SUFFIX else None


def format_of(name: str) -> str | None:
    suffix = suffix_of(name)
    return FORMAT_BY_SUFFIX.get(suffix) if suffix else None
