"""How books look: layout, paper and text. Saved as they change, and sent to the page."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from avid.core.db import Database
from avid.ui.appearance import READER_THEMES
from avid.ui.fonts import FONT_CHOICES, RENAMED_FAMILIES, css_stack, page_faces
from avid.ui.notes import HIGHLIGHTS
from avid.ui.reader.page import ReaderPage
from avid.ui.reader.themes import (
    CHROME,
    COLUMN_WIDTHS,
    DEFAULT_FONT,
    FONT_SIZES,
    LAYOUTS,
    LINE_HEIGHTS,
    THEMES,
)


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
        self.db = db
        self._page = page
        self._layout = self._choice("reader.layout", "two", dict(LAYOUTS))
        self._theme = self._choice("reader.theme", "paper", THEMES)
        self._chrome = dict(CHROME)
        family = db.get_setting("reader.font.family") or ""
        family = RENAMED_FAMILIES.get(family, family)
        self._font = {
            "family": family if family in dict(FONT_CHOICES) else DEFAULT_FONT["family"],
            "size": self._number("size", 10, 40),
            "lineHeight": self._number("lineHeight", 1, 3),
            "override": db.get_setting("reader.font.override") == "true",
            "width": self._number("width", COLUMN_WIDTHS[0], COLUMN_WIDTHS[-1]),
        }

    def _choice(self, key: str, default: str, allowed: dict[str, Any]) -> str:
        value = self.db.get_setting(key, default)
        return value if value in allowed else default

    def _number(self, name: str, low: float, high: float) -> float:
        default = DEFAULT_FONT[name]
        try:
            value = float(self.db.get_setting(f"reader.font.{name}") or default)
        except ValueError:
            return default
        return value if low <= value <= high else default

    # -- for QML ---------------------------------------------------------------------------

    def _get_theme(self) -> dict[str, Any]:
        return {**self._chrome, **THEMES[self._theme]}

    layout: str = Property(str, lambda self: self._layout, notify=changed)  # type: ignore
    themeName: str = Property(str, lambda self: self._theme, notify=changed)  # type: ignore
    theme: dict = Property(dict, _get_theme, notify=changed)  # type: ignore
    fontFamily: str = Property(str, lambda self: self._font["family"], notify=changed)  # type: ignore
    fontSize: float = Property(float, lambda self: self._font["size"], notify=changed)  # type: ignore
    lineHeight: float = Property(float, lambda self: self._font["lineHeight"], notify=changed)  # type: ignore
    overrideFonts: bool = Property(bool, lambda self: self._font["override"], notify=changed)  # type: ignore
    columnWidth: int = Property(int, lambda self: round(self._font["width"]), notify=changed)  # type: ignore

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
        stack = css_stack(self._font["family"])
        self._page.send("font", {**self._font, "stack": stack, "faces": page_faces()})

    def _send_layout(self) -> None:
        self._page.send("layout", {"mode": self._layout})

    # -- changes ---------------------------------------------------------------------------

    @Slot(str)
    def setLayout(self, layout: str) -> None:
        if layout not in dict(LAYOUTS) or layout == self._layout:
            return
        self._layout = layout
        self.db.set_setting("reader.layout", layout)
        self._send_layout()
        self.changed.emit()

    @Slot(str)
    def setTheme(self, name: str) -> None:
        if name not in THEMES:
            return
        # Saved even when it is already showing (the mode's default), so it stays put.
        self.db.set_setting("reader.theme", name)
        if name == self._theme:
            return
        self._theme = name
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
        if self.db.get_setting("reader.theme") not in THEMES:
            self._theme = READER_THEMES.get(mode, "paper")
        if self._page.ready:
            self._send_theme()
        self.changed.emit()

    @Slot(str)
    def setFontFamily(self, family: str) -> None:
        if family in dict(FONT_CHOICES):
            self._set_font("family", family)

    @Slot(float)
    def setFontSize(self, size: float) -> None:
        self._set_font("size", round(clamp(size, FONT_SIZES), 2))

    @Slot(int)
    def stepFontSize(self, direction: int) -> None:
        self.setFontSize(step(FONT_SIZES, self._font["size"], direction))

    @Slot()
    def resetFontSize(self) -> None:
        self.setFontSize(DEFAULT_FONT["size"])

    @Slot(float)
    def setLineHeight(self, value: float) -> None:
        self._set_font("lineHeight", round(clamp(value, LINE_HEIGHTS), 2))

    @Slot(int)
    def stepLineHeight(self, direction: int) -> None:
        self.setLineHeight(step(LINE_HEIGHTS, self._font["lineHeight"], direction))

    @Slot(float)
    def setColumnWidth(self, width: float) -> None:
        self._set_font("width", round(clamp(width, COLUMN_WIDTHS)))

    @Slot(int)
    def stepColumnWidth(self, direction: int) -> None:
        self.setColumnWidth(step(COLUMN_WIDTHS, self._font["width"], direction))

    @Slot(bool)
    def setOverrideFonts(self, on: bool) -> None:
        self._set_font("override", bool(on))

    def _set_font(self, key: str, value: Any) -> None:
        if self._font[key] == value:
            return
        self._font[key] = value
        stored = ("true" if value else "false") if isinstance(value, bool) else str(value)
        self.db.set_setting(f"reader.font.{key}", stored)
        self._send_font()
        self.changed.emit()
