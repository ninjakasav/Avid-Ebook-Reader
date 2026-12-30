"""The settings dialog (M5): the window frame, each library's watching and format,
where downloads go, KOReader sync (M6) and the about text."""

from __future__ import annotations

import os
from pathlib import Path

import httpx
import pytest
from PySide6.QtCore import QMetaObject, QObject
from PySide6.QtQuick import QQuickItem, QQuickWindow

from avid import app as avid_app
from avid.core.covers import CoverCache
from avid.core.db import Database
from avid.core.secrets import Secrets
from avid.ui.controller import AppController
from tests.core import books
from tests.core.test_kosync import Server
from tests.core.test_notesync import Blinko
from tests.ui.test_qml import qml_messages  # noqa: F401  (fixture)


@pytest.fixture
def ui(qtbot, qml_messages, tmp_path):  # noqa: F811
    books.make_epub(tmp_path / "Books" / "a.epub", "Solaris", ("Stanisław Lem",))
    db = Database(tmp_path / "avid.sqlite3")
    controller = AppController(
        db,
        CoverCache(tmp_path / "covers"),
        watch=False,
        secrets=Secrets(memory=True),
        koreader_transport=httpx.MockTransport(Server()),
        notes_transport=httpx.MockTransport(Blinko()),
    )
    with qtbot.waitSignal(controller.scans.finished, timeout=10_000):
        controller.libraries.add(str(tmp_path / "Books"), "Books", "folders", "epub", False)
    engine = avid_app.create_engine("library", controller)
    window = engine.rootObjects()[0]
    assert isinstance(window, QQuickWindow)
    qtbot.waitExposed(window)
    yield window, controller, qml_messages, engine
    window.close()
    controller.shutdown()
    db.close()


def find(window, name) -> QObject:
    item = window.findChild(QObject, name)
    assert item is not None, name
    return item


def find_item(root: QQuickItem, name: str) -> QQuickItem:
    """Items a Repeater makes have a visual parent but no QObject parent."""
    stack = [root]
    while stack:
        item = stack.pop()
        if item.objectName() == name:
            return item
        stack.extend(item.childItems())
    raise AssertionError(name)


def flip(switch: QObject) -> None:
    """What a click on an OptionSwitch does."""
    switch.setProperty("checked", not switch.property("checked"))
    QMetaObject.invokeMethod(switch, "toggled")


def test_settings_dialog(qtbot, ui):
    window, controller, messages, _engine = ui
    dialog = find(window, "settingsDialog")
    QMetaObject.invokeMethod(dialog, "open")
    qtbot.waitUntil(lambda: dialog.property("opened"), timeout=2000)
    qtbot.wait(250)
    if os.environ.get("SHOTS"):
        Path(os.environ["SHOTS"]).mkdir(parents=True, exist_ok=True)
        window.grabWindow().save(str(Path(os.environ["SHOTS"]) / "settings.png"))

    content = dialog.property("contentItem")
    assert isinstance(content, QQuickItem)
    watch = find_item(content, "watchSwitch")
    assert not watch.property("checked")
    flip(watch)
    assert controller.libraries.model.rows[0]["watch"]  # saved (no watcher runs in this test)

    title_bar = find(window, "systemTitleBarSwitch")
    assert not window.property("useSystemTitleBar")
    flip(title_bar)
    assert window.property("useSystemTitleBar") and window.property("frameless") is False
    assert controller.window.systemTitleBar

    QMetaObject.invokeMethod(find(window, "settingsDone"), "clicked")
    qtbot.waitUntil(lambda: not dialog.property("visible"), timeout=2000)
    assert messages == []


def test_the_title_bar_choice_is_remembered(qtbot, ui):
    _window, controller, messages, _engine = ui
    controller.window.systemTitleBar = True
    engine = avid_app.create_engine("library", controller)
    second = engine.rootObjects()[0]
    assert isinstance(second, QQuickWindow)
    try:
        assert second.property("useSystemTitleBar")
        assert second.property("frameless") is False
        assert messages == []  # reading the choice back must not save it again (a binding loop)
    finally:
        second.close()


def shot(window, name: str) -> None:
    if os.environ.get("SHOTS"):
        Path(os.environ["SHOTS"]).mkdir(parents=True, exist_ok=True)
        window.grabWindow().save(str(Path(os.environ["SHOTS"]) / name))


def test_registering_for_koreader_sync(qtbot, ui):
    window, controller, messages, _engine = ui
    dialog = find(window, "settingsDialog")
    QMetaObject.invokeMethod(dialog, "open")
    qtbot.waitUntil(lambda: dialog.property("opened"), timeout=2000)
    content = dialog.property("contentItem")
    assert isinstance(content, QQuickItem)
    server = find_item(content, "syncServerField")
    assert server.property("text") == "https://sync.koreader.rocks"
    server.setProperty("text", "https://sync.test")
    find_item(content, "syncUserField").setProperty("text", "reader")
    find_item(content, "syncPasswordField").setProperty("text", "secret")
    auto = find_item(content, "syncAutoSwitch")
    assert not auto.property("visible")

    QMetaObject.invokeMethod(find_item(content, "syncRegister"), "clicked")
    qtbot.waitUntil(lambda: controller.koreaderSync.signedIn, timeout=5000)
    qtbot.wait(100)
    assert auto.property("visible") and auto.property("checked")
    assert not find_item(content, "syncServerField").property("visible")
    assert find_item(content, "syncStatus").property("text") == ""
    shot(window, "settings-sync.png")

    highlights = find_item(content, "syncHighlightsSwitch")
    assert not highlights.property("checked")
    flip(highlights)
    assert controller.koreaderSync.highlights
    flip(auto)
    assert not controller.koreaderSync.auto
    assert not highlights.property("enabled")
    device = find_item(content, "syncDeviceField")
    device.setProperty("text", "  Study   desk ")
    QMetaObject.invokeMethod(device, "editingFinished")
    assert controller.koreaderSync.deviceName == "Study desk"

    QMetaObject.invokeMethod(find_item(content, "syncSignOut"), "clicked")
    assert not controller.koreaderSync.signedIn
    assert find_item(content, "syncPasswordField").property("text") == ""
    assert messages == []


def test_connecting_to_blinko(qtbot, ui):
    window, controller, messages, _engine = ui
    dialog = find(window, "settingsDialog")
    QMetaObject.invokeMethod(dialog, "open")
    qtbot.waitUntil(lambda: dialog.property("opened"), timeout=2000)
    content = dialog.property("contentItem")
    assert isinstance(content, QQuickItem)
    find_item(content, "notesServerField").setProperty("text", "notes.example.com")
    token = find_item(content, "notesTokenField")
    token.setProperty("text", "wrong")
    QMetaObject.invokeMethod(find_item(content, "notesConnect"), "clicked")
    qtbot.waitUntil(lambda: controller.noteSync.statusIsError, timeout=5000)
    assert "token" in find_item(content, "notesStatus").property("text")

    token.setProperty("text", "tok")
    QMetaObject.invokeMethod(find_item(content, "notesConnect"), "clicked")
    qtbot.waitUntil(lambda: controller.noteSync.connected, timeout=5000)
    qtbot.wait(100)
    assert not find_item(content, "notesServerField").property("visible")
    assert find_item(content, "notesAutoSwitch").property("visible")
    tag = find_item(content, "notesTagField")
    assert tag.property("text") == "#avid/books"
    tag.setProperty("text", "#reading notes")
    QMetaObject.invokeMethod(tag, "editingFinished")
    assert controller.noteSync.tag == "reading-notes"
    shot(window, "settings-notes.png")

    QMetaObject.invokeMethod(find_item(content, "notesDisconnect"), "clicked")
    assert not controller.noteSync.connected
    assert find_item(content, "notesTokenField").property("text") == ""
    assert messages == []
