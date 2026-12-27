"""The reading fonts: bundled in avid/assets/fonts, all SIL Open Font License.

The page gets its @font-face rules and font stacks from here, through the bridge's
``font`` command.
"""

from __future__ import annotations

from dataclasses import dataclass, field

BOOK = "book"  # the choice that keeps the publisher's fonts


@dataclass(frozen=True)
class FontFamily:
    name: str
    generic: str  # the CSS fallback: "serif" or "sans-serif"
    # file, CSS font-weight, CSS font-style. A variable font covers a range of weights.
    faces: tuple[tuple[str, str, str], ...] = field(repr=False)


# Serifs first, then sans, then OpenDyslexic, whose letter shapes are weighted for
# readers with dyslexia.
FAMILIES = (
    FontFamily(
        "Avid Serif",  # cut from Merriweather (see make_font_instances.py)
        "serif",
        (
            ("AvidSerif-Regular.ttf", "400", "normal"),
            ("AvidSerif-Bold.ttf", "700", "normal"),
            ("AvidSerif-Italic.ttf", "400", "italic"),
        ),
    ),
    FontFamily(
        "Literata",
        "serif",
        (
            ("Literata.ttf", "200 900", "normal"),
            ("Literata-Italic.ttf", "200 900", "italic"),
        ),
    ),
    FontFamily(
        "EB Garamond",
        "serif",
        (
            ("EBGaramond.ttf", "400 800", "normal"),
            ("EBGaramond-Italic.ttf", "400 800", "italic"),
        ),
    ),
    FontFamily(
        "Inter",
        "sans-serif",
        (
            ("Inter-Regular.ttf", "400", "normal"),
            ("Inter-Medium.ttf", "500", "normal"),
            ("Inter-SemiBold.ttf", "600", "normal"),
            ("Inter-Bold.ttf", "700", "normal"),
        ),
    ),
    FontFamily(
        "Atkinson Hyperlegible",
        "sans-serif",
        (
            ("AtkinsonHyperlegible-Regular.ttf", "400", "normal"),
            ("AtkinsonHyperlegible-Bold.ttf", "700", "normal"),
            ("AtkinsonHyperlegible-Italic.ttf", "400", "italic"),
            ("AtkinsonHyperlegible-BoldItalic.ttf", "700", "italic"),
        ),
    ),
    FontFamily(
        "OpenDyslexic",
        "sans-serif",
        (
            ("OpenDyslexic-Regular.otf", "400", "normal"),
            ("OpenDyslexic-Bold.otf", "700", "normal"),
            ("OpenDyslexic-Italic.otf", "400", "italic"),
            ("OpenDyslexic-BoldItalic.otf", "700", "italic"),
        ),
    ),
)
# What the menu offers: value and label.
FONT_CHOICES = ((BOOK, "Book's fonts"), *((f.name, f.name) for f in FAMILIES))
# Settings saved before a family was renamed.
RENAMED_FAMILIES = {"Merriweather": "Avid Serif"}


def css_stack(family: str) -> str:
    """The CSS font-family value, or "" for the book's own fonts."""
    return next((f'"{f.name}", {f.generic}' for f in FAMILIES if f.name == family), "")


def page_faces() -> list[dict[str, str]]:
    """Every face, for the page's @font-face rules."""
    return [
        {"family": f.name, "file": file, "weight": weight, "style": style}
        for f in FAMILIES
        for file, weight, style in f.faces
    ]
