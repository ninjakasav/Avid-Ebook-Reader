"""Saving a book's highlights and notes to a file, without any note service."""

from __future__ import annotations

import re
from pathlib import Path

from avid.core.annotations import Annotation
from avid.core.kosync import partial_md5
from avid.core.libraries import BookInfo
from avid.core.notesync.document import BookKey, render


def notes_file_name(title: str) -> str:
    """'Dune - Notes.md': a file name any file system takes."""
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", title)
    name = " ".join(name.split()).strip(". ")[:100].strip()
    return f"{name or 'Book'} - Notes.md"


def export_notes(
    book: BookInfo, annotations: list[Annotation], path: Path, *, plain: bool, tag: str
) -> None:
    """Write the document a note service gets, or with `plain` the same without Avid's
    markers and tag. Raises OSError when `path` can't be written."""
    key = None
    if not plain:
        try:
            md5 = partial_md5(book.path)
        except OSError:
            md5 = ""  # the book's file is away; its notes are here all the same
        key = BookKey(md5, book.identifier)
    content = render(book.title, book.authors, annotations, key, "" if plain else tag)
    path.write_text(content, encoding="utf-8")
