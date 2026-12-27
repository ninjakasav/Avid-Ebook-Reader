"""The reader's papers, layouts and text limits. Data only; settings.py applies it."""

from __future__ import annotations

from typing import Any

from avid.ui.fonts import BOOK

LAYOUTS = (("two", "Two pages"), ("single", "Single page"), ("scroll", "Continuous"))


# Paper matches the design's paper/* and ink/* tokens (tests check it against DesignTokens.qml).
# Each theme is a page colour, ink, a muted ink for running heads and folios, and a rule
# colour; the editor-inspired ones also colour links and the selection. `strip` (the
# page-turn strips) is only given where the default, the page a shade darker, would not
# show (pure black).
def _theme(label, page, ink, muted, rule, dark, link=None, selection=None, strip=None):
    theme = {"label": label, "page": page, "ink": ink, "muted": muted, "rule": rule}
    theme["dark"] = dark
    for key, value in (("link", link), ("selection", selection), ("strip", strip)):
        if value:
            theme[key] = value
    return theme


THEMES: dict[str, dict[str, Any]] = {
    # Avid's own
    "paper": _theme("Paper", "#E9E3D6", "#2B2723", "#5C5547", "#D5CDBE", False),
    "white": _theme("White", "#F7F6F2", "#1E1D1B", "#6A675F", "#E2DFD7", False),
    "sepia": _theme("Sepia", "#EFE0C2", "#3A2D1D", "#6E5B40", "#DCCBA8", False),
    "night": _theme("Night", "#262626", "#CFC8B8", "#8C8577", "#3A3A3A", True),
    # True black, for OLED screens: off pixels, and a soft grey ink against glare.
    "oled": _theme(
        "OLED",
        "#000000",
        "#BDBDBD",
        "#6B6B6B",
        "#262626",
        True,
        link="#8FB3E0",
        selection="rgba(143, 179, 224, .30)",
        strip="#111111",
    ),
    # After text-editor colour schemes; light first.
    "latte": _theme(
        "Latte",
        "#EFF1F5",
        "#4C4F69",
        "#6C6F85",
        "#CCD0DA",
        False,
        link="#1E66F5",
        selection="rgba(136, 57, 239, .20)",
    ),
    "ayuLight": _theme(
        "Ayu Light",
        "#FCFCFC",
        "#5C6166",
        "#8A9199",
        "#E7EAED",
        False,
        link="#2F8AD0",  # Ayu's #399EE6, darkened to read on near-white
        selection="rgba(3, 91, 214, .15)",
    ),
    "solarizedLight": _theme(
        "Solarized Light",
        "#FDF6E3",
        "#586E75",
        "#93A1A1",
        "#EEE8D5",
        False,
        link="#268BD2",
        selection="rgba(181, 137, 0, .22)",
    ),
    "mocha": _theme(
        "Mocha",
        "#1E1E2E",
        "#CDD6F4",
        "#A6ADC8",
        "#313244",
        True,
        link="#89B4FA",
        selection="rgba(203, 166, 247, .28)",
    ),
    "ayuDark": _theme(
        "Ayu Dark",
        "#0B0E14",
        "#BFBDB6",
        "#636A72",
        "#1E222A",
        True,
        link="#59C2FF",
        selection="rgba(64, 159, 255, .25)",
    ),
    "ayuMirage": _theme(
        "Ayu Mirage",
        "#1F2430",
        "#CCCAC2",
        "#707A8C",
        "#2D3340",
        True,
        link="#73D0FF",
        selection="rgba(64, 159, 255, .25)",
    ),
    "nightOwl": _theme(
        "Night Owl",
        "#011627",
        "#D6DEEB",
        "#637777",
        "#0E293F",
        True,
        link="#82AAFF",
        selection="rgba(29, 59, 83, .95)",
    ),
    "dracula": _theme(
        "Dracula",
        "#282A36",
        "#F8F8F2",
        "#6272A4",
        "#44475A",
        True,
        link="#8BE9FD",
        selection="rgba(68, 71, 90, .95)",
    ),
    "tokyoNight": _theme(
        "Tokyo Night",
        "#1A1B26",
        "#A9B1D6",
        "#565F89",
        "#292E42",
        True,
        link="#7AA2F7",
        selection="rgba(40, 52, 87, .95)",
    ),
    "oneDark": _theme(
        "One Dark",
        "#282C34",
        "#ABB2BF",
        "#5C6370",
        "#3E4451",
        True,
        link="#61AFEF",
        selection="rgba(62, 68, 81, .95)",
    ),
    "solarizedDark": _theme(
        "Solarized Dark",
        "#002B36",
        "#93A1A1",
        "#657B83",
        "#073642",
        True,
        link="#268BD2",
        selection="rgba(7, 54, 66, .95)",
    ),
}
# The page's surroundings and edge strips, from the interface's appearance (M7).
CHROME = {"window": "#1B1B1B", "chrome": "#8C8C8C", "accent": "#D9A03C"}

DEFAULT_FONT = {
    "family": BOOK,
    "size": 16.5,
    "lineHeight": 1.62,
    "override": False,
    "width": 720,  # px, of one column of text
}
FONT_SIZES = (12, 13, 14, 15, 16, 16.5, 17, 18, 19, 20, 22, 24, 26, 28)
LINE_HEIGHTS = (1.3, 1.4, 1.5, 1.62, 1.7, 1.8, 1.9, 2.0)
COLUMN_WIDTHS = (440, 480, 520, 560, 600, 640, 680, 720, 760, 800, 860, 920, 1000, 1100, 1200)
