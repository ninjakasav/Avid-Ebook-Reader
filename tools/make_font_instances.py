"""Cut static font files from the variable sources in tools/fonts-src.

Qt only lists the default instance of a variable font, so the app ships static
weights instead. Merriweather's license reserves its name for the original font, so
the weights cut from it are a modified version and are named "Avid Serif" (OFL
section 3; OFL FAQ 3.1 and 5.9). Its copyright notice and license go with them.

Run after updating a variable source:

    python tools/make_font_instances.py
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "tools" / "fonts-src"
OUT = ROOT / "avid" / "assets" / "fonts"

# (source file, family, style name, axis locations)
INSTANCES = [
    ("InterVariable.ttf", "Inter", "Regular", {"wght": 400, "slnt": 0}),
    ("InterVariable.ttf", "Inter", "Medium", {"wght": 500, "slnt": 0}),
    ("InterVariable.ttf", "Inter", "SemiBold", {"wght": 600, "slnt": 0}),
    ("InterVariable.ttf", "Inter", "Bold", {"wght": 700, "slnt": 0}),
    (
        "Merriweather[opsz,wdth,wght].ttf",
        "Avid Serif",
        "Regular",
        {"wght": 400, "wdth": 100, "opsz": 18},
    ),
    (
        "Merriweather[opsz,wdth,wght].ttf",
        "Avid Serif",
        "Bold",
        {"wght": 700, "wdth": 100, "opsz": 18},
    ),
    (
        "Merriweather-Italic[opsz,wdth,wght].ttf",
        "Avid Serif",
        "Italic",
        {"wght": 400, "wdth": 100, "opsz": 18},
    ),
]

WEIGHT_CLASS = {"Regular": 400, "Italic": 400, "Medium": 500, "SemiBold": 600, "Bold": 700}


def set_names(font: TTFont, family: str, style: str) -> None:
    name = font["name"]
    full = f"{family} {style}"
    ps = f"{family.replace(' ', '')}-{style}"
    # Drop typographic family/subfamily records so the family stays plain.
    name.names = [n for n in name.names if n.nameID not in (16, 17, 21, 22, 25)]
    ribbi = style in ("Regular", "Bold", "Italic", "Bold Italic")
    for platform in ((3, 1, 0x409), (1, 0, 0)):
        name.setName(family if ribbi else f"{family} {style}", 1, *platform)
        name.setName(style if ribbi else "Regular", 2, *platform)
        name.setName(full, 4, *platform)
        name.setName(ps, 6, *platform)
        version = (name.getDebugName(5) or "").removeprefix("Version ").split(";")[0]
        name.setName(f"{version};{ps}", 3, *platform)
        if not ribbi:
            name.setName(family, 16, *platform)
            name.setName(style, 17, *platform)
    os2: Any = font["OS/2"]
    head: Any = font["head"]
    os2.usWeightClass = WEIGHT_CLASS[style]
    fs = 0
    if "Italic" in style:
        fs |= 1
    if style == "Bold":
        fs |= 1 << 5
    if style == "Regular":
        fs |= 1 << 6
    os2.fsSelection = (os2.fsSelection & ~0b1100001) | fs
    head.macStyle = (1 if style == "Bold" else 0) | (2 if "Italic" in style else 0)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for src, family, style, axes in INSTANCES:
        font = TTFont(SRC / src)
        axes = {k: v for k, v in axes.items() if k in {a.axisTag for a in font["fvar"].axes}}
        static = instantiateVariableFont(font, axes, updateFontNames=False)
        set_names(static, family, style)
        out = OUT / f"{family.replace(' ', '')}-{style}.ttf"
        static.save(out)
        print(f"{out.relative_to(ROOT)}  {out.stat().st_size // 1024} KiB")


if __name__ == "__main__":
    main()
