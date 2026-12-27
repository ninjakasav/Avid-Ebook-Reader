"""The interface's colours: each mode's palette, the accents, and the contrast arithmetic.

Dark is the design file's palette (DesignTokens.qml; a test keeps DARK in step with it).
OLED and Light replace the window, surface, border, text and scrollbar colours; covers,
paper and ink stay the design's. The accent is shaded per mode so it keeps 4.5:1
contrast against the window and surfaces (it colours text too: selected segments,
links), and `onAccent` is whichever of near-black or white reads better on it.
"""

from __future__ import annotations

import re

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


def valid_accent(value: str) -> bool:
    """A preset's key, or a custom colour as #RRGGBB."""
    return value in {k for k, _, _ in ACCENTS} or bool(HEX.match(value))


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
