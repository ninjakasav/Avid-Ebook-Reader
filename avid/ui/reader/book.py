"""The open book, and the place in it that the page last reported."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from avid.core.libraries import BookInfo


@dataclass(frozen=True)
class Location:
    """Where the reader is. Positions are CFIs."""

    page: int = 0
    pages: int = 0
    fraction: float = 0.0
    chapter: str = ""
    chapter_href: str = ""
    position: str = ""  # the visible range, to come back to
    start: str = ""  # its first character
    xpointer: str = ""  # the same place for KOReader
    bookmark: int = 0  # the id of a bookmark on this page

    @classmethod
    def parse(cls, data: dict[str, Any]) -> Location:
        return cls(
            page=int(data.get("page") or 0),
            pages=int(data.get("pages") or 0),
            fraction=float(data.get("fraction") or 0),
            chapter=str(data.get("chapter") or ""),
            chapter_href=str(data.get("chapterHref") or ""),
            position=str(data.get("cfi") or ""),
            start=str(data.get("start") or ""),
            xpointer=str(data.get("xpointer") or ""),
            bookmark=int(data.get("bookmark") or 0),
        )

    @property
    def here(self) -> str:
        """The start of the page being read."""
        return self.start or self.position


@dataclass
class OpenBook:
    info: BookInfo
    source: str  # its avid:// address
    position: str | None  # where to open it, kept up to date as it is saved
    fraction: float
    error: str = ""  # why it can't be shown

    @property
    def id(self) -> int:
        return self.info.id


class CurrentBook(Protocol):
    """What the notes need to know about the reader."""

    book: OpenBook | None
    location: Location
