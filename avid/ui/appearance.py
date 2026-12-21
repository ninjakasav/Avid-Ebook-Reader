"""The interface's appearance (M7): Dark, OLED or Light, following the system or not,
and an accent colour.

Dark is the design file's palette (DesignTokens.qml; a test keeps DARK in step with it).
OLED and Light replace the window, surface, border, text and scrollbar colours; covers,
paper and ink stay the design's. The accent is shaded per mode so it keeps 4.5:1
contrast against the window and surfaces (it colours text too: selected segments,
links), and `onAccent` is whichever of near-black or white reads better on it.
"""

from __future__ import annotations

import re
from typing import Any

from PySide6.QtCore import Property, QObject, Qt, Signal, Slot
from PySide6.QtGui import QGuiApplication

from avid.core.db import Database

MODES = (
    ("system", "Follow system"),
    ("dark", "Dark"),
    ("oled", "OLED"),
    ("light", "Light"),
)

DARK: dict[str, str] = {
    "bgWindow": "#1B1B1B",
    "bgSurface": "#212121",
    "bgSurfaceHover": "#262626",
    "bgTrack": "#242424",
    "borderDefault": "#2E2E2E",
    "borderStrong": "#333333",
    "borderSubtle": "#3A3A3A",
    "borderMarker": "#4A4A4A",
    "textPrimary": "#DEDEDE",
    "textSecondary": "#A8A8A8",
    "textLabel": "#9A9A9A",
    "textMuted": "#8C8C8C",
    "scrollbarTrack": "#2A2A2A",
    "scrollbarThumb": "#3E3E3E",
    "statusError": "#D9654C",
    "statusSuccess": "#8FB573",
}

# True black behind everything, raised surfaces barely lifted, borders kept visible.
OLED: dict[str, str] = {
    **DARK,
    "bgWindow": "#000000",
    "bgSurface": "#0B0B0B",
    "bgSurfaceHover": "#161616",
    "bgTrack": "#121212",
    "borderDefault": "#232323",
    "borderStrong": "#2B2B2B",
    "borderSubtle": "#333333",
    "borderMarker": "#454545",
    "scrollbarTrack": "#141414",
    "scrollbarThumb": "#333333",
}

# Warm off-white like the paper themes, so the library and the reader sit together.
LIGHT: dict[str, str] = {
    "bgWindow": "#F4F2EE",
    "bgSurface": "#FBFAF8",
    "bgSurfaceHover": "#EAE7E1",
    "bgTrack": "#E6E3DD",
    "borderDefault": "#E0DCD4",
    "borderStrong": "#D3CEC5",
    "borderSubtle": "#C8C2B8",
    "borderMarker": "#ADA69A",
    "textPrimary": "#1F1D1A",
    "textSecondary": "#4E4A44",
    "textLabel": "#615C55",
    "textMuted": "#6B665E",
    "scrollbarTrack": "#E9E6E0",
    "scrollbarThumb": "#C4BEB3",
    "statusError": "#B3412B",
    "statusSuccess": "#4C7A34",
}

PALETTES = {"dark": DARK, "oled": OLED, "light": LIGHT}

ACCENTS = (
    ("amber", "Amber", "#D9A03C"),
    ("orange", "Orange", "#E07A45"),
    ("rose", "Rose", "#DE6A8A"),
    ("violet", "Violet", "#9A80E0"),
    ("blue", "Blue", "#5A93E0"),
    ("teal", "Teal", "#3FAEA5"),
    ("green", "Green", "#73B266"),
    ("graphite", "Graphite", "#9C9C9C"),
)
DEFAULT_ACCENT = "amber"

# The reader's paper when the user hasn't picked one: it follows the mode.
READER_THEMES = {"dark": "night", "oled": "oled", "light": "paper"}

ON_DARK = "#141414"
ON_LIGHT = "#FFFFFF"
HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


# -- colour arithmetic --------------------------------------------------------------------


def rgb(hex_colour: str) -> tuple[float, float, float]:
    h = hex_colour.lstrip("#")[-6:]
    return tuple(int(h[i : i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore[return-value]


def to_hex(r: float, g: float, b: float) -> str:
    return "#" + "".join(f"{round(min(max(c, 0), 1) * 255):02X}" for c in (r, g, b))


def luminance(hex_colour: str) -> float:
    def channel(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(c) for c in rgb(hex_colour))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def mix(a: str, b: str, t: float) -> str:
    ra, rb = rgb(a), rgb(b)
    return to_hex(*(x + (y - x) * t for x, y in zip(ra, rb, strict=True)))


def shade_for(accent: str, palette: dict[str, str], minimum: float = 4.5) -> str:
    """The accent, darkened (light mode) or lightened (dark modes) just enough to keep
    `minimum` contrast against the window and surfaces."""
    backgrounds = [palette["bgWindow"], palette["bgSurface"], palette["bgSurfaceHover"]]
    toward = "#000000" if luminance(palette["bgWindow"]) > 0.5 else "#FFFFFF"
    for step in range(21):
        candidate = mix(accent, toward, step * 0.05)
        if all(contrast(candidate, bg) >= minimum for bg in backgrounds):
            return candidate
    return toward


def on_accent(accent: str) -> str:
    return ON_DARK if contrast(accent, ON_DARK) >= contrast(accent, ON_LIGHT) else ON_LIGHT


def colors_for(mode: str, accent: str) -> dict[str, str]:
    palette = PALETTES[mode]
    shaded = shade_for(accent, palette)
    return {**palette, "accent": shaded, "onAccent": on_accent(shaded)}


# -- QML ----------------------------------------------------------------------------------


class AppearanceController(QObject):
    changed = Signal()

    def __init__(self, db: Database, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.db = db
        self._mode = self._setting("appearance.mode", "dark", [k for k, _ in MODES])
        accent = db.get_setting("appearance.accent") or DEFAULT_ACCENT
        self._accent = accent if self._valid_accent(accent) else DEFAULT_ACCENT
        self._system = self._system_mode()
        self._colors = self._compute()
        app = QGuiApplication.instance()
        if isinstance(app, QGuiApplication):
            app.styleHints().colorSchemeChanged.connect(self._system_changed)

    def _setting(self, key: str, default: str, allowed: list[str]) -> str:
        value = self.db.get_setting(key)
        return value if value in allowed else default

    @staticmethod
    def _valid_accent(value: str) -> bool:
        return value in {k for k, _, _ in ACCENTS} or bool(HEX.match(value))

    @staticmethod
    def _system_mode() -> str:
        app = QGuiApplication.instance()
        light = Qt.ColorScheme.Light
        if isinstance(app, QGuiApplication) and app.styleHints().colorScheme() == light:
            return "light"
        return "dark"

    def _compute(self) -> dict[str, str]:
        return colors_for(self.resolved_mode, self.accent_hex)

    def _update(self) -> None:
        self._colors = self._compute()
        self.changed.emit()

    def _system_changed(self, *_args: Any) -> None:
        system = self._system_mode()
        if system != self._system:
            self._system = system
            if self._mode == "system":
                self._update()

    @property
    def resolved_mode(self) -> str:
        return self._system if self._mode == "system" else self._mode

    @property
    def accent_hex(self) -> str:
        for key, _label, value in ACCENTS:
            if key == self._accent:
                return value
        return self._accent.upper()

    def _get_mode(self) -> str:
        return self._mode

    def _get_resolved(self) -> str:
        return self.resolved_mode

    def _get_accent(self) -> str:
        return self._accent

    def _get_colors(self) -> dict[str, str]:
        return dict(self._colors)

    def _get_mode_choices(self) -> list[dict[str, str]]:
        return [{"value": k, "text": label} for k, label in MODES]

    def _get_accent_choices(self) -> list[dict[str, str]]:
        palette = PALETTES[self.resolved_mode]
        return [
            {"key": k, "label": label, "color": shade_for(value, palette)}
            for k, label, value in ACCENTS
        ]

    def _get_custom(self) -> bool:
        return self._accent.startswith("#")

    mode: str = Property(str, _get_mode, notify=changed)  # type: ignore
    resolvedMode: str = Property(str, _get_resolved, notify=changed)  # type: ignore
    accent: str = Property(str, _get_accent, notify=changed)  # type: ignore
    customAccent: bool = Property(bool, _get_custom, notify=changed)  # type: ignore
    colors: dict = Property("QVariantMap", _get_colors, notify=changed)  # type: ignore
    modeChoices: list = Property("QVariantList", _get_mode_choices, constant=True)  # type: ignore
    accentChoices: list = Property("QVariantList", _get_accent_choices, notify=changed)  # type: ignore

    @Slot(str)
    def setMode(self, mode: str) -> None:
        if mode not in dict(MODES) or mode == self._mode:
            return
        self._mode = mode
        self.db.set_setting("appearance.mode", mode)
        self._update()

    @Slot(str)
    def setAccent(self, accent: str) -> None:
        """A preset's key, or a custom colour as #RRGGBB."""
        accent = accent.strip()
        if not self._valid_accent(accent) or accent == self._accent:
            return
        self._accent = accent.upper() if accent.startswith("#") else accent
        self.db.set_setting("appearance.accent", self._accent)
        self._update()
