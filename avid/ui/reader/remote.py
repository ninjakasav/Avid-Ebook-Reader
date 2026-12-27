"""Another device's place in the open book, which the reader offers to go to."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from avid.core.kosync import Progress
from avid.ui.reader.book import Location
from avid.ui.reader.page import ReaderPage


class RemotePlace(QObject):
    changed = Signal()

    def __init__(self, page: ReaderPage, parent: QObject) -> None:
        super().__init__(parent)
        self._page = page
        self._progress: Progress | None = None
        self._target = ""  # its CFI, once the page has worked it out
        self._request = 0
        page.resolved.connect(self._resolved)

    def _get_device(self) -> str:
        return (self._progress.device or "another device") if self._progress else ""

    def _get_percent(self) -> int:
        return round(self._progress.percentage * 100) if self._progress else 0

    available: bool = Property(bool, lambda self: self._progress is not None, notify=changed)  # type: ignore
    device: str = Property(str, _get_device, notify=changed)  # type: ignore
    percent: int = Property(int, _get_percent, notify=changed)  # type: ignore

    def offer(self, progress: Progress, location: Location, *, xpointers: bool) -> None:
        """Offer this place unless it is within a page or so of `location`. `xpointers`
        says whether KOReader's positions mean the same in this book's format."""
        near = 1.5 / location.pages if location.pages else 0.005
        if abs(progress.percentage - location.fraction) < near:
            return
        self._progress = progress
        self._target = ""
        self._request += 1
        if xpointers and progress.progress.startswith("/body/"):
            self._page.send("resolveXPointer", {"xpointer": progress.progress, "id": self._request})
        self.changed.emit()

    @Slot()
    def go(self) -> None:
        if self._progress is None:
            return
        target, fraction = self._target, self._progress.percentage
        self.dismiss()
        if target:
            self._page.send("goTo", {"target": target})
        else:
            self._page.send("goToFraction", {"fraction": fraction})

    @Slot()
    def dismiss(self) -> None:
        self._progress = None
        self.changed.emit()

    def _resolved(self, request: int, cfi: str) -> None:
        if self._progress is not None and request == self._request:
            self._target = cfi
