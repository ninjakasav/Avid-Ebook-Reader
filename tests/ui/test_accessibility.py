"""M5 accessibility: everything Tab reaches has a role and a name a screen reader can
read (through Qt's accessibility API, as Orca does), and Tab walks the main window."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QAccessible
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtTest import QTest

from avid import app as avid_app
from avid.core.covers import CoverCache
from avid.core.db import Database
from avid.core.secrets import Secrets
from avid.ui.controller import AppController
from tests.core import books
from tests.fixtures.feeds.servers import BY_NAME
from tests.ui.test_downloads import Wire
from tests.ui.test_qml import qml_messages  # noqa: F401  (fixture)

SE = BY_NAME["standardebooks"]


@pytest.fixture
def ui(qtbot, qml_messages, tmp_path):  # noqa: F811
    root = tmp_path / "Books"
    books.make_epub(root / "Fiction" / "a.epub", "Solaris", ("Stanisław Lem",))
    books.make_epub(root / "b.epub", "Kindred", ("Octavia E. Butler",), identifier="urn:b")
    db = Database(tmp_path / "avid.sqlite3")
    controller = AppController(
        db,
        CoverCache(tmp_path / "covers"),
        watch=False,
        secrets=Secrets(memory=True),
        opds_transport=Wire().transport(),
    )
    with qtbot.waitSignal(controller.scans.finished, timeout=10_000):
        controller.libraries.add(str(root), "Books", "folders", "epub", False)
    controller.catalogs.accounts.store.add(SE.url, "Standard Ebooks", version="OPDS 1.2")
    controller.catalogs.accounts.reload()
    engine = avid_app.create_engine("library", controller)
    window = engine.rootObjects()[0]
    assert isinstance(window, QQuickWindow)
    qtbot.waitExposed(window)
    window.requestActivate()
    qtbot.wait(100)
    yield window, controller, qml_messages
    window.close()
    controller.shutdown()
    db.close()


def items(root: QQuickItem):
    stack = [root]
    while stack:
        item = stack.pop()
        yield item
        stack.extend(item.childItems())


def visible(item: QQuickItem) -> bool:
    while item is not None:
        if not item.isVisible() or item.opacity() == 0:
            return False
        item = item.parentItem()
    return True


def tab_stops(window: QQuickWindow) -> list[QQuickItem]:
    return [
        i
        for i in items(window.contentItem())
        if visible(i) and i.isEnabled() and i.activeFocusOnTab()
    ]


def name_of(item: QQuickItem) -> str:
    iface = QAccessible.queryAccessibleInterface(item)
    return iface.text(QAccessible.Text.Name).strip() if iface is not None else ""


def unnamed(window: QQuickWindow) -> list[str]:
    return [
        f"{type(i).__name__} {i.objectName() or ''} at {i.mapToScene(i.boundingRect().topLeft())}"
        for i in tab_stops(window)
        if not name_of(i)
    ]


def test_every_tab_stop_has_a_name(qtbot, ui):
    window, controller, messages = ui
    assert len(tab_stops(window)) > 10
    assert unnamed(window) == []

    controller.catalogs.selectCatalog(controller.catalogs.accounts.model.rows[0]["catalogId"])
    qtbot.waitUntil(lambda: not controller.catalogs.page.get("loading"), timeout=5000)
    controller.catalogs.openFeed(
        "https://standardebooks.org/feeds/opds/subjects/fiction", "Fiction"
    )
    qtbot.waitUntil(lambda: controller.catalogs.publications.count > 0, timeout=5000)
    qtbot.wait(200)
    assert unnamed(window) == []
    assert messages == []


def test_names_say_what_a_control_is_for(qtbot, ui):
    window, _controller, _messages = ui
    names = {name_of(i) for i in tab_stops(window)}
    assert "Books, 2 books" in names
    assert "Solaris by Stanisław Lem" in names
    assert "Standard Ebooks catalog" in names
    assert "Settings" in names and "Downloads" in names
    assert any(n.startswith("Sort: ") for n in names)


def test_tab_walks_the_window_and_return_activates(qtbot, ui):
    window, controller, _messages = ui
    seen: list[str] = []
    for _ in range(60):
        QTest.keyClick(window, Qt.Key.Key_Tab)
        focus = window.activeFocusItem()
        if focus is not None:
            seen.append(name_of(focus))
    assert "Solaris by Stanisław Lem" in seen  # a book card
    assert "Standard Ebooks catalog" in seen  # a sidebar row
    assert any(n.startswith("Search") or n == "Search title, series or author" for n in seen)

    shots = os.environ.get("SHOTS")
    for target in ("Solaris by Stanisław Lem", "Standard Ebooks catalog"):
        for _ in range(80):
            focus = window.activeFocusItem()
            if focus is not None and name_of(focus) == target:
                break
            QTest.keyClick(window, Qt.Key.Key_Tab)
        if shots:  # SHOTS=<dir> saves the focus rings
            Path(shots).mkdir(parents=True, exist_ok=True)
            window.grabWindow().save(str(Path(shots) / f"focus-{target.split()[0]}.png"))

    # Return on the catalog row opens the catalog.
    for _ in range(80):
        focus = window.activeFocusItem()
        if focus is not None and name_of(focus) == "Standard Ebooks catalog":
            break
        QTest.keyClick(window, Qt.Key.Key_Tab)
    QTest.keyClick(window, Qt.Key.Key_Return)
    qtbot.waitUntil(lambda: controller.catalogs.active, timeout=2000)
