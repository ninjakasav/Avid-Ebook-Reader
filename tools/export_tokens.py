"""Generate avid/qml/Avid/DesignTokens.qml from the design file.

Usage: python tools/export_tokens.py PATH/TO/Avid.figcraft [-o OUTPUT]

Reads document.json inside the .figcraft zip and writes the design's tokens as a QML type
(Theme.qml, the singleton the components use, derives from it and swaps the colours for
the chosen appearance mode and accent):
- every colour variable (``bg/surface-hover`` -> ``bgSurfaceHover``),
- every text style as a ``font`` plus its line height (``UI/Note`` -> ``fontUiNote``,
  ``fontUiNoteLineHeight``); fractional sizes are rounded,
- the cover colour pairs used by the library's book cards,
- fixed spacing and radius scales.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_OUT = Path(__file__).resolve().parent.parent / "avid" / "qml" / "Avid" / "DesignTokens.qml"

WEIGHTS = {
    "thin": "Font.Thin",
    "extralight": "Font.ExtraLight",
    "light": "Font.Light",
    "regular": "Font.Normal",
    "medium": "Font.Medium",
    "semibold": "Font.DemiBold",
    "bold": "Font.Bold",
    "extrabold": "Font.ExtraBold",
    "black": "Font.Black",
}


# The design names fonts as published; Avid ships some under its own family name.
# Merriweather's reserved name can't go on the weights Avid cuts from it.
BUNDLED_FAMILY = {"Merriweather": "Avid Serif"}


def identifier(name: str) -> str:
    """'bg/surface-hover' -> 'bgSurfaceHover', 'UI/Body strong' -> 'uiBodyStrong'."""
    parts = [p for p in re.split(r"[^0-9A-Za-z]+", name) if p]
    if not parts:
        raise ValueError(f"cannot make an identifier from {name!r}")
    first = parts[0].lower()
    rest = "".join(
        p[:1].upper() + p[1:].lower() if p.isupper() else p[:1].upper() + p[1:] for p in parts[1:]
    )
    ident = first + rest
    if ident[0].isdigit():
        ident = "_" + ident
    return ident


def hex_color(c: dict[str, float]) -> str:
    rgb = "".join(f"{round(c[k] * 255):02X}" for k in ("r", "g", "b"))
    alpha = c.get("a", 1.0)
    # QML colour strings put alpha first: #AARRGGBB
    return f"#{round(alpha * 255):02X}{rgb}" if alpha < 1 else f"#{rgb}"


@dataclass
class TextStyle:
    ident: str
    family: str
    weight: str
    italic: bool
    size: float
    letter_spacing: float
    line_height: float | None  # multiplier, None = font default
    description: str


def text_styles(doc: dict[str, Any]) -> list[TextStyle]:
    out = []
    for s in doc.get("styles", []):
        if s.get("type") != "text":
            continue
        st = s["style"]
        style_name = st.get("font_style", "Regular").lower()
        italic = "italic" in style_name
        weight_key = style_name.replace("italic", "").replace(" ", "") or "regular"
        size = float(st["font_size"])
        ls = st.get("letter_spacing") or {}
        if ls.get("unit") == "pixels":
            spacing = float(ls.get("value", 0))
        else:
            spacing = size * float(ls.get("value", 0)) / 100
        lh = st.get("line_height") or {}
        line_height = None
        if lh.get("unit") == "percent":
            line_height = float(lh["value"]) / 100
        elif lh.get("unit") == "pixels":
            line_height = float(lh["value"]) / size
        out.append(
            TextStyle(
                ident="font" + identifier(s["name"])[:1].upper() + identifier(s["name"])[1:],
                family=BUNDLED_FAMILY.get(st["font_family"]) or st["font_family"],
                weight=WEIGHTS.get(weight_key, "Font.Normal"),
                italic=italic,
                size=size,
                letter_spacing=round(spacing, 3),
                line_height=round(line_height, 3) if line_height else None,
                description=s.get("description", ""),
            )
        )
    return out


def colors(doc: dict[str, Any]) -> list[tuple[str, str, str]]:
    out = []
    for v in doc.get("variables", {}).get("variables", []):
        if v.get("resolvedType") != "color":
            continue
        value = next(iter(v["values"].values()))["value"]
        out.append((identifier(v["name"]), hex_color(value), v["name"]))
    return out


def cover_palette(doc: dict[str, Any]) -> list[tuple[str, str]]:
    """Cover fill and rule colours of the book cards on the library frames.

    A book card instance holds a 'cover' frame whose first two children are the
    cover rectangle (fill) and the cover rule (stroke).
    """
    nodes = {int(k): v for k, v in doc["nodes"].items()}
    pairs: list[tuple[str, str]] = []
    for n in nodes.values():
        if not str(n.get("name", "")).startswith("Book / "):
            continue
        kids = n.get("children") or []
        if not kids:
            continue
        cover = nodes.get(kids[0], {}).get("children") or []
        if len(cover) < 2:
            continue
        fills = nodes[cover[0]].get("fills") or []
        strokes = nodes[cover[1]].get("strokes") or []
        if not fills or not strokes or "color" not in fills[0] or "color" not in strokes[0]:
            continue
        pair = (hex_color(fills[0]["color"]), hex_color(strokes[0]["color"]))
        if pair not in pairs:
            pairs.append(pair)
    return pairs


def num(x: float) -> str:
    return f"{x:g}"


def render(doc: dict[str, Any], source: str) -> str:
    lines = [
        "// Generated by tools/export_tokens.py from " + source + ". Do not edit by hand.",
        "import QtQuick",
        "",
        "QtObject {",
        "    // Colours",
    ]
    for ident, value, name in colors(doc):
        # Not readonly: Theme.qml binds them to the appearance mode.
        lines.append(f'    property color {ident}: "{value}"  // {name}')
    lines += ["", "    // Text styles"]
    for t in text_styles(doc):
        parts = [
            f'family: "{t.family}"',
            # QML pixel sizes are integers; the reader's CSS uses the exact size.
            f"pixelSize: {round(t.size + 0.001)}",
            f"weight: {t.weight}",
        ]
        if t.italic:
            parts.append("italic: true")
        if t.letter_spacing:
            parts.append(f"letterSpacing: {num(t.letter_spacing)}")
        comment = f"  // {t.description}" if t.description else ""
        lines.append(
            f"    readonly property font {t.ident}: Qt.font({{ {', '.join(parts)} }}){comment}"
        )
        if t.line_height:
            lines.append(f"    readonly property real {t.ident}LineHeight: {num(t.line_height)}")
    palette = cover_palette(doc)
    lines += ["", "    // Book cover colours: [cover, rule]"]
    entries = ", ".join(f'["{a}", "{b}"]' for a, b in palette)
    lines.append(f"    readonly property var coverPalette: [{entries}]")
    lines += [
        "",
        "    // Spacing (4 px grid) and radii",
        "    readonly property int space1: 4",
        "    readonly property int space2: 8",
        "    readonly property int space3: 12",
        "    readonly property int space4: 16",
        "    readonly property int space5: 20",
        "    readonly property int space6: 24",
        "    readonly property int space8: 32",
        "    readonly property int space10: 40",
        "    readonly property int radiusSmall: 4",
        "    readonly property int radiusMedium: 8",
        "",
        "    // Layout",
        "    readonly property int titleBarHeight: 44",
        "    readonly property int sidebarWidth: 280",
        "    readonly property int railWidth: 64",
        "    readonly property int sidebarFooterHeight: 56",
        "    readonly property int animationDuration: 160",
        "}",
        "",
    ]
    return "\n".join(lines)


def load_document(path: Path) -> dict[str, Any]:
    if path.suffix == ".json":
        return json.loads(path.read_text())
    with zipfile.ZipFile(path) as z:
        return json.loads(z.read("document.json"))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Generate DesignTokens.qml from the design file.")
    ap.add_argument("design", type=Path, help=".figcraft file (or its document.json)")
    ap.add_argument("-o", "--output", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args(argv)
    doc = load_document(args.design)
    args.output.write_text(render(doc, args.design.name))
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
