"""The reader page (``avid/web/reader.html``) as the rest of the reader sees it.

:class:`ReaderPage` sends the page commands and turns its messages into signals with
typed payloads. :class:`ReaderBridge` is the web channel object, the only thing the page
can reach, so it has nothing but the page's messages and the command signal.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QObject, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

from avid.ui.reader.book import Location


@dataclass(frozen=True)
class Contents:
    """What a book holds, reported once it is open."""

    toc: list[dict[str, Any]]  # label, href, depth
    sections: list[float]  # where its parts begin, as fractions

    @classmethod
    def parse(cls, data: dict[str, Any]) -> Contents:
        return cls(
            toc=[
                {
                    "label": str(item.get("label", "")),
                    "href": str(item.get("href", "")),
                    "depth": int(item.get("depth", 0)),
                }
                for item in _dicts(data.get("toc"))
            ],
            sections=[
                float(x)
                for x in data.get("sections") or []
                if isinstance(x, (int, float)) and 0 < x < 1
            ],
        )


@dataclass(frozen=True)
class SearchHits:
    """The matches so far for a search."""

    query: str
    rows: list[dict[str, str]]  # target, pre, match, post
    done: bool

    @classmethod
    def parse(cls, data: dict[str, Any]) -> SearchHits:
        return cls(
            query=str(data.get("query", "")),
            rows=[
                {
                    "target": str(r.get("cfi", "")),
                    "pre": str(r.get("pre", "")),
                    "match": str(r.get("match", "")),
                    "post": str(r.get("post", "")),
                }
                for r in _dicts(data.get("results"))
            ],
            done=bool(data.get("done")),
        )


@dataclass(frozen=True)
class Spot:
    """Selected text or a clicked highlight, and where it is in the view."""

    cfi: str  # "" when the selection was cleared
    text: str
    xpointer: str  # its start, and its end
    xpointer_end: str
    x: float
    y: float
    width: float
    height: float

    @classmethod
    def parse(cls, data: dict[str, Any]) -> Spot:
        return cls(
            cfi=str(data.get("cfi") or ""),
            text=str(data.get("text") or ""),
            xpointer=str(data.get("xpointer") or ""),
            xpointer_end=str(data.get("xpointerEnd") or ""),
            x=float(data.get("x") or 0),
            y=float(data.get("y") or 0),
            width=float(data.get("width") or 0),
            height=float(data.get("height") or 0),
        )


@dataclass(frozen=True)
class Placement:
    """Where the page put a highlight from another device."""

    cfi: str  # "" when it has no place in this book
    how: str  # "exact", "found" (by its text), or ""
    chapter: str = ""
    fraction: float = 0.0
    start: str = ""  # XPointers
    end: str = ""

    @classmethod
    def parse(cls, data: dict[str, Any]) -> Placement:
        fraction = data.get("fraction")
        return cls(
            cfi=str(data.get("cfi") or ""),
            how=str(data.get("how") or ""),
            chapter=str(data.get("chapter") or ""),
            fraction=float(fraction) if isinstance(fraction, (int, float)) else 0.0,
            start=str(data.get("start") or ""),
            end=str(data.get("end") or ""),
        )


class ReaderPage(QObject):
    becameReady = Signal()
    opened = Signal(object)  # Contents
    relocated = Signal(object)  # Location
    resolved = Signal(int, str)  # a resolveXPointer request's id, and its CFI or ""
    placed = Signal(int, object)  # a placeHighlights request's id, and its Placements
    located = Signal(int, object)  # a locateHighlights request's id, and {uid: (start, end)}
    searched = Signal(object)  # SearchHits
    failed = Signal(str)
    keyPressed = Signal(str)  # "ctrl+b", or a selection-menu key: h, n, tab
    selected = Signal(object)  # Spot
    annotationClicked = Signal(object)  # Spot

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.bridge = ReaderBridge(self)
        self.ready = False  # listening for commands

    def send(self, name: str, args: dict[str, Any] | None = None) -> None:
        self.bridge.command.emit(name, json.dumps(args or {}))


class ReaderBridge(QObject):
    """The web channel object (``bridge`` in reader.js)."""

    command = Signal(str, str)  # name, JSON arguments

    def __init__(self, page: ReaderPage) -> None:
        super().__init__(page)
        self._page = page

    @Slot()
    def ready(self) -> None:
        self._page.ready = True
        self._page.becameReady.emit()

    @Slot(str)
    def opened(self, payload: str) -> None:
        self._page.opened.emit(Contents.parse(_load(payload)))

    @Slot(str)
    def relocated(self, payload: str) -> None:
        self._page.relocated.emit(Location.parse(_load(payload)))

    @Slot(str)
    def resolved(self, payload: str) -> None:
        data = _load(payload)
        self._page.resolved.emit(int(data.get("id") or 0), str(data.get("cfi") or ""))

    @Slot(str)
    def placed(self, payload: str) -> None:
        data = _load(payload)
        items = [Placement.parse(item) for item in _dicts(data.get("items"))]
        self._page.placed.emit(int(data.get("id") or 0), items)

    @Slot(str)
    def located(self, payload: str) -> None:
        data = _load(payload)
        ends = {
            str(item.get("uid") or ""): (str(item.get("start") or ""), str(item.get("end") or ""))
            for item in _dicts(data.get("items"))
        }
        self._page.located.emit(int(data.get("id") or 0), ends)

    @Slot(str)
    def searched(self, payload: str) -> None:
        self._page.searched.emit(SearchHits.parse(_load(payload)))

    @Slot(str)
    def failed(self, message: str) -> None:
        self._page.failed.emit(message)

    @Slot(str)
    def key(self, combo: str) -> None:
        self._page.keyPressed.emit(combo)

    @Slot(str)
    def selected(self, payload: str) -> None:
        self._page.selected.emit(Spot.parse(_load(payload)))

    @Slot(str)
    def annotationClicked(self, payload: str) -> None:
        self._page.annotationClicked.emit(Spot.parse(_load(payload)))

    @Slot(str)
    def openExternal(self, href: str) -> None:
        url = QUrl(href)
        if url.scheme() in ("http", "https", "mailto"):
            QDesktopServices.openUrl(url)


def _load(payload: str) -> dict[str, Any]:
    try:
        data = json.loads(payload)
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _dicts(items: Any) -> list[dict[str, Any]]:
    return [item for item in items or [] if isinstance(item, dict)]
