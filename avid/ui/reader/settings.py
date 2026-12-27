"""How books look: layout, paper and text. Saved as they change, and sent to the page."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from avid.core.db import Database
from avid.core.settings import Setting
from avid.ui.fonts import FONT_CHOICES, css_stack, page_faces
from avid.ui.notes import HIGHLIGHTS
from avid.ui.palettes import READER_THEMES
from avid.ui.reader.page import ReaderPage
from avid.ui.reader.themes import (
    CHROME,
    COLUMN_WIDTHS,
    FONT_SIZES,
    LAYOUTS,
    LINE_HEIGHTS,
    THEMES,
)
from avid.ui.settings import AppSettings


def step(values: tuple, current: float, direction: int) -> float:
    """The next value up (direction 1) or down (-1) from `current` in `values`."""
    if direction > 0:
        return next((v for v in values if v > current + 1e-6), values[-1])
    return next((v for v in reversed(values) if v < current - 1e-6), values[0])


def clamp(value: float, values: tuple) -> float:
    return min(max(value, values[0]), values[-1])


class ReaderSettings(QObject):
    changed = Signal()

    def __init__(self, db: Database, page: ReaderPage, parent: QObject) -> None:
        super().__init__(parent)
        self._db = db
        self._saved = AppSettings(db)
        self._page = page
        self._mode_theme = "paper"  # the paper until the user picks one
        self._chrome = dict(CHROME)

    # -- for QML ---------------------------------------------------------------------------

    def _get_theme_name(self) -> str:
        return self._saved.theme or self._mode_theme

    def _get_theme(self) -> dict[str, Any]:
        return {**self._chrome, **THEMES[self._get_theme_name()]}

    layout: str = Property(str, lambda self: self._saved.layout, notify=changed)  # type: ignore
    themeName: str = Property(str, _get_theme_name, notify=changed)  # type: ignore
    theme: dict = Property(dict, _get_theme, notify=changed)  # type: ignore
    fontFamily: str = Property(str, lambda self: self._saved.font_family, notify=changed)  # type: ignore
    fontSize: float = Property(float, lambda self: self._saved.font_size, notify=changed)  # type: ignore
    lineHeight: float = Property(float, lambda self: self._saved.line_height, notify=changed)  # type: ignore
    overrideFonts: bool = Property(bool, lambda self: self._saved.override_fonts, notify=changed)  # type: ignore
    columnWidth: int = Property(int, lambda self: round(self._saved.column_width), notify=changed)  # type: ignore

    minFontSize: float = Property(float, lambda _: FONT_SIZES[0], constant=True)  # type: ignore
    maxFontSize: float = Property(float, lambda _: FONT_SIZES[-1], constant=True)  # type: ignore
    minLineHeight: float = Property(float, lambda _: LINE_HEIGHTS[0], constant=True)  # type: ignore
    maxLineHeight: float = Property(float, lambda _: LINE_HEIGHTS[-1], constant=True)  # type: ignore
    minColumnWidth: int = Property(int, lambda _: COLUMN_WIDTHS[0], constant=True)  # type: ignore
    maxColumnWidth: int = Property(int, lambda _: COLUMN_WIDTHS[-1], constant=True)  # type: ignore

    def _get_layout_choices(self) -> list[dict[str, str]]:
        return [{"value": k, "text": t} for k, t in LAYOUTS]

    def _get_theme_choices(self) -> list[dict[str, Any]]:
        return [{"value": k, "text": t["label"], **t} for k, t in THEMES.items()]

    def _get_font_choices(self) -> list[dict[str, str]]:
        return [{"value": k, "text": t} for k, t in FONT_CHOICES]

    layoutChoices: list = Property("QVariantList", _get_layout_choices, constant=True)  # type: ignore
    themeChoices: list = Property("QVariantList", _get_theme_choices, constant=True)  # type: ignore
    fontChoices: list = Property("QVariantList", _get_font_choices, constant=True)  # type: ignore

    # -- to the page -----------------------------------------------------------------------

    def send(self) -> None:
        """Everything, for a page that has just loaded."""
        self._send_theme()
        self._send_font()
        self._send_layout()

    def _send_theme(self) -> None:
        """The paper, with the highlight colours for it."""
        theme = self._get_theme()
        shade = 1 if theme["dark"] else 0
        highlights = {name: shades[shade] for name, shades in HIGHLIGHTS.items()}
        self._page.send("theme", {**theme, "highlights": highlights})

    def _send_font(self) -> None:
        """The text settings, with what the page needs to load the fonts."""
        saved = self._saved
        self._page.send(
            "font",
            {
                "family": saved.font_family,
                "size": saved.font_size,
                "lineHeight": saved.line_height,
                "override": saved.override_fonts,
                "width": saved.column_width,
                "stack": css_stack(saved.font_family),
                "faces": page_faces(),
            },
        )

    def _send_layout(self) -> None:
        self._page.send("layout", {"mode": self._saved.layout})

    # -- changes ---------------------------------------------------------------------------

    @Slot(str)
    def setLayout(self, layout: str) -> None:
        if layout not in dict(LAYOUTS) or layout == self._saved.layout:
            return
        self._saved.layout = layout
        self._send_layout()
        self.changed.emit()

    @Slot(str)
    def setTheme(self, name: str) -> None:
        if name not in THEMES:
            return
        showing = self._get_theme_name()
        self._saved.theme = name  # even when it is showing already: now it stays put
        if name == showing:
            return
        self._send_theme()
        self.changed.emit()

    def follow_appearance(self, mode: str, colors: dict[str, str]) -> None:
        """The interface's mode or accent changed: recolour the page's surroundings, and
        follow the mode with the paper unless the user picked one."""
        self._chrome = {
            "window": colors["bgWindow"],
            "chrome": colors["textMuted"],
            "accent": colors["accent"],
        }
        self._mode_theme = READER_THEMES.get(mode, "paper")
        if self._page.ready:
            self._send_theme()
        self.changed.emit()

    @Slot(str)
    def setFontFamily(self, family: str) -> None:
        if family in dict(FONT_CHOICES):
            self._change(AppSettings.font_family, family)

    @Slot(float)
    def setFontSize(self, size: float) -> None:
        self._change(AppSettings.font_size, round(clamp(size, FONT_SIZES), 2))

    @Slot(int)
    def stepFontSize(self, direction: int) -> None:
        self.setFontSize(step(FONT_SIZES, self._saved.font_size, direction))

    @Slot()
    def resetFontSize(self) -> None:
        self.setFontSize(AppSettings.font_size.default)

    @Slot(float)
    def setLineHeight(self, value: float) -> None:
        self._change(AppSettings.line_height, round(clamp(value, LINE_HEIGHTS), 2))

    @Slot(int)
    def stepLineHeight(self, direction: int) -> None:
        self.setLineHeight(step(LINE_HEIGHTS, self._saved.line_height, direction))

    @Slot(float)
    def setColumnWidth(self, width: float) -> None:
        self._change(AppSettings.column_width, round(clamp(width, COLUMN_WIDTHS)))

    @Slot(int)
    def stepColumnWidth(self, direction: int) -> None:
        self.setColumnWidth(step(COLUMN_WIDTHS, self._saved.column_width, direction))

    @Slot(bool)
    def setOverrideFonts(self, on: bool) -> None:
        self._change(AppSettings.override_fonts, on)

    def _change[T](self, setting: Setting[T], value: T) -> None:
        """Save one of the text settings and show it."""
        if value == setting.read(self._db):
            return
        setting.write(self._db, value)
        self._send_font()
        self.changed.emit()
