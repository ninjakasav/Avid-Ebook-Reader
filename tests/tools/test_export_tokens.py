import json
import zipfile
from pathlib import Path

import pytest

from tools import export_tokens as et

DESIGN = Path(__file__).resolve().parents[3] / "Designs" / "Avid.figcraft"
THEME = Path(__file__).resolve().parents[2] / "avid" / "qml" / "Avid" / "DesignTokens.qml"


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("bg/surface-hover", "bgSurfaceHover"),
        ("UI/Body strong", "uiBodyStrong"),
        ("Reading/Chapter heading", "readingChapterHeading"),
        ("accent", "accent"),
        ("2x/large", "_2xLarge"),
    ],
)
def test_identifier(name, expected):
    assert et.identifier(name) == expected


def test_hex_color_puts_alpha_first_for_qml():
    assert et.hex_color({"r": 1, "g": 0, "b": 0, "a": 1}) == "#FF0000"
    assert et.hex_color({"r": 0, "g": 0, "b": 0, "a": 0.549}) == "#8C000000"


def _doc():
    color = {"type": "color", "value": {"r": 0.85, "g": 0.627, "b": 0.235, "a": 1}}
    return {
        "variables": {
            "variables": [
                {"name": "accent", "resolvedType": "color", "values": {"m": color}},
                {"name": "spacing/x", "resolvedType": "float", "values": {"m": {"value": 4}}},
            ]
        },
        "styles": [
            {
                "type": "text",
                "name": "UI/Note",
                "description": "Notes",
                "style": {
                    "font_family": "Inter",
                    "font_style": "SemiBold",
                    "font_size": 16.5,
                    "line_height": {"unit": "percent", "value": 150},
                    "letter_spacing": {"unit": "percent", "value": 10},
                },
            },
            {"type": "paint", "name": "ignored"},
        ],
        "nodes": {
            "1": {"name": "Book / A", "children": [2]},
            "2": {"name": "cover", "children": [3, 4]},
            "3": {"fills": [{"color": {"r": 0, "g": 0, "b": 1, "a": 1}}]},
            "4": {"strokes": [{"color": {"r": 1, "g": 1, "b": 1, "a": 1}}]},
        },
    }


def test_render_from_document():
    qml = et.render(_doc(), "test.figcraft")
    assert '    property color accent: "#D9A03C"' in qml  # Theme.qml rebinds colours
    assert "pragma Singleton" not in qml
    assert "spacing" not in qml.split("// Spacing")[0]  # non-colour variables are skipped
    assert (
        'readonly property font fontUiNote: Qt.font({ family: "Inter", pixelSize: 17, '
        "weight: Font.DemiBold, letterSpacing: 1.65 })"
    ) in qml
    assert "readonly property real fontUiNoteLineHeight: 1.5" in qml
    assert 'coverPalette: [["#0000FF", "#FFFFFF"]]' in qml


def test_load_document_reads_zip(tmp_path):
    path = tmp_path / "d.figcraft"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("document.json", json.dumps(_doc()))
    assert et.load_document(path)["styles"][0]["name"] == "UI/Note"


@pytest.mark.skipif(not DESIGN.exists(), reason="design file not available")
def test_committed_theme_is_up_to_date():
    expected = et.render(et.load_document(DESIGN), DESIGN.name)
    assert THEME.read_text() == expected, (
        "run tools/export_tokens.py to regenerate DesignTokens.qml"
    )
