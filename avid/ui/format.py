"""How values are shown: the small texts and cover fields that several views share."""

from __future__ import annotations

import os
import zlib
from pathlib import Path

from PySide6.QtCore import QUrl

PALETTE_SIZE = 17  # Theme.coverPalette in QML


def count_text(n: int, one: str, many: str = "") -> str:
    """'1 book', '1,204 books'."""
    return f"{n:,} {one if n == 1 else many or one + 's'}"


def size_mb(size: int) -> str:
    return f"{size / 1024 / 1024:.1f}"


def size_text(size: int | None) -> str:
    if not size:
        return ""
    if size >= 1024 * 1024:
        return f"{size_mb(size)} MB"
    return f"{max(1, round(size / 1024))} KB"


def palette_index(title: str) -> int:
    """Which colours a book without a cover gets: the same ones wherever it is shown."""
    return zlib.crc32(title.casefold().encode()) % PALETTE_SIZE


def file_url(path: Path | str | None) -> str:
    """A cached cover as a file URL. QML loads it itself: a Python image provider would
    run on Qt's image thread, and can deadlock with the GUI thread over the GIL."""
    return QUrl.fromLocalFile(str(path)).toString() if path else ""


def to_path(path_or_url: str) -> str:
    """The other way: QML's folder dialogs give file:// URLs, text fields give paths."""
    if path_or_url.startswith("file:"):
        return QUrl(path_or_url).toLocalFile()
    return os.path.expanduser(path_or_url.strip())


def cover_source(key: str | None, directory: Path) -> str:
    return file_url(directory / f"{key}.webp" if key else None)


def sentence(text: str) -> str:
    """An error message with a capital and a full stop."""
    text = text.strip()
    if not text:
        return ""
    text = text[0].upper() + text[1:]
    return text if text.endswith((".", "!", "?")) else text + "."
