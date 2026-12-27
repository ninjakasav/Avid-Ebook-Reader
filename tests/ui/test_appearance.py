"""Appearance (M7): modes, accents, contrast, and the window and reader following them."""

import os
import re
from pathlib import Path

import pytest
from PySide6.QtCore import Q_ARG, QMetaObject, QObject, QPoint, QPointF, Qt
from PySide6.QtQuick import QQuickItem, QQuickWindow

from avid import app as avid_app
from avid.core.covers import CoverCache
from avid.core.db import Database
from avid.core.secrets import Secrets
from avid.ui import palettes
from avid.ui.appearance import AppearanceController
from avid.ui.controller import AppController
from tests.core import books
from tests.ui.test_qml import qml_messages  # noqa: F401  (fixture)
from tests.ui.test_settings import find, find_item

TOKENS = Path(__file__).resolve().parents[2] / "avid" / "qml" / "Avid" / "DesignTokens.qml"
TEXT = ("textPrimary", "textSecondary", "textLabel", "textMuted")


def test_dark_is_the_design_palette():
    design = dict(re.findall(r'property color (\w+): "(#[0-9A-F]{6})"', TOKENS.read_text()))
    assert {k: design[k] for k in palettes.DARK} == palettes.DARK
    assert palettes.colors_for("dark", "#D9A03C")["accent"] == design["accent"]


@pytest.mark.parametrize("mode", list(palettes.PALETTES))
def test_every_mode_reads_well(mode):
    p = palettes.PALETTES[mode]
    assert set(p) == set(palettes.DARK)
    for bg in ("bgWindow", "bgSurface"):
        for text in TEXT:
            assert palettes.contrast(p[text], p[bg]) >= 4.5, (text, bg)
    # Hovered rows hold primary and secondary text; the borders must show.
    assert palettes.contrast(p["textSecondary"], p["bgSurfaceHover"]) >= 4.5
    assert palettes.contrast(p["borderMarker"], p["bgWindow"]) >= 1.5


@pytest.mark.parametrize("mode", list(palettes.PALETTES))
@pytest.mark.parametrize("accent", [v for _, _, v in palettes.ACCENTS] + ["#FFFF00", "#101010"])
def test_every_accent_reads_well_in_every_mode(mode, accent):
    c = palettes.colors_for(mode, accent)
    for bg in ("bgWindow", "bgSurface", "bgSurfaceHover"):
        assert palettes.contrast(c["accent"], c[bg]) >= 4.5, bg
    assert palettes.contrast(c["onAccent"], c["accent"]) >= 4.5


@pytest.fixture
def ui(qtbot, tmp_path):
    books.make_epub(tmp_path / "Books" / "a.epub", "Solaris", ("Stanisław Lem",))
    db = Database(tmp_path / "avid.sqlite3")
    controller = AppController(
        db, CoverCache(tmp_path / "covers"), watch=False, secrets=Secrets(memory=True)
    )
    with qtbot.waitSignal(controller.scans.finished, timeout=10_000):
        controller.libraries.add(str(tmp_path / "Books"), "Books", "folders", "epub", False)
    engine = avid_app.create_engine("library", controller)
    window = engine.rootObjects()[0]
    assert isinstance(window, QQuickWindow)
    qtbot.waitExposed(window)
    yield window, controller, engine
    window.close()
    controller.shutdown()
    db.close()


def theme(engine) -> QObject:
    t = engine.singletonInstance("Avid", "Theme")
    assert isinstance(t, QObject)
    return t


def hex_of(value) -> str:
    return value.name().upper()


def test_the_window_follows_mode_and_accent(qtbot, ui):
    window, controller, engine = ui
    t = theme(engine)
    look = controller.appearance
    assert look.mode == "dark" and hex_of(t.property("bgWindow")) == "#1B1B1B"
    assert controller.reader.settings.themeName == "night"  # the paper follows the mode

    look.setMode("light")
    assert hex_of(t.property("bgWindow")) == palettes.LIGHT["bgWindow"]
    assert hex_of(window.property("color")) == palettes.LIGHT["bgWindow"]
    assert controller.reader.settings.themeName == "paper"
    assert hex_of(t.property("onAccent")) == "#FFFFFF"

    look.setAccent("teal")
    assert hex_of(t.property("accent")) == palettes.shade_for("#3FAEA5", palettes.LIGHT)
    look.setAccent("#123456")
    assert look.customAccent and look.accent == "#123456"
    look.setAccent("not a colour")
    assert look.accent == "#123456"

    look.setMode("oled")
    assert hex_of(t.property("bgWindow")) == "#000000"
    assert controller.reader.settings.themeName == "oled"
    assert controller.reader.settings.theme["window"] == "#000000"

    # A paper the user picked stays put, even the one the mode had chosen.
    controller.reader.settings.setTheme("oled")
    look.setMode("dark")
    assert controller.reader.settings.themeName == "oled"
    controller.reader.settings.setTheme("sepia")
    look.setMode("light")
    assert controller.reader.settings.themeName == "sepia"
    assert controller.db.get_setting("appearance.mode") == "light"
    assert controller.db.get_setting("appearance.accent") == "#123456"


def test_follow_system(qtbot, ui, monkeypatch):
    _window, controller, engine = ui
    look = controller.appearance
    monkeypatch.setattr(AppearanceController, "_system_mode", staticmethod(lambda: "light"))
    look._system_changed()
    assert look.resolvedMode == "dark"  # the mode is Dark, not Follow system
    look.setMode("system")
    assert look.resolvedMode == "light"
    monkeypatch.setattr(AppearanceController, "_system_mode", staticmethod(lambda: "dark"))
    look._system_changed()
    assert look.resolvedMode == "dark"
    assert hex_of(theme(engine).property("bgWindow")) == "#1B1B1B"


def shot(window, name: str) -> None:
    if os.environ.get("SHOTS"):
        Path(os.environ["SHOTS"]).mkdir(parents=True, exist_ok=True)
        window.grabWindow().save(str(Path(os.environ["SHOTS"]) / name))


def test_settings_change_the_appearance(qtbot, qml_messages, ui):  # noqa: F811
    window, controller, _engine = ui
    dialog = find(window, "settingsDialog")
    QMetaObject.invokeMethod(dialog, "open")
    qtbot.waitUntil(lambda: dialog.property("opened"), timeout=2000)
    content = dialog.property("contentItem")
    assert isinstance(content, QQuickItem)
    qtbot.wait(250)
    shot(window, "appearance-dark.png")

    mode = find_item(content, "modeChoice")
    QMetaObject.invokeMethod(mode, "chosen", Q_ARG(str, "light"))
    assert controller.appearance.mode == "light"
    qtbot.wait(100)  # the swatches are rebuilt in the mode's shades
    teal = find_item(content, "accent-teal")
    qtbot.mouseClick(window, Qt.MouseButton.LeftButton, pos=center_of(teal))
    assert controller.appearance.accent == "teal"
    qtbot.wait(150)
    shot(window, "appearance-light.png")

    QMetaObject.invokeMethod(mode, "chosen", Q_ARG(str, "oled"))
    assert controller.appearance.resolvedMode == "oled"
    qtbot.wait(150)
    shot(window, "appearance-oled.png")
    assert qml_messages == []


def center_of(item: QQuickItem) -> QPoint:
    p = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
    return QPoint(round(p.x()), round(p.y()))
