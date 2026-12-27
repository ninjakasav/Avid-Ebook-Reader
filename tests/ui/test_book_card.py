"""Library cards keep titles to one line and open a cut-off title in place."""

import os
from pathlib import Path

import pytest
from PySide6.QtCore import QObject, QPoint, QPointF, Qt
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtTest import QTest

from avid import app as avid_app
from avid.core.annotations import Annotation
from avid.core.covers import CoverCache
from avid.core.db import Database
from avid.core.secrets import Secrets
from avid.ui.controller import AppController
from tests.core import books
from tests.ui.test_qml import qml_messages  # noqa: F401  (fixture)

LONG = "The Mahabharata: Volume 9, Being the Book of the Battle at Kurukshetra"


@pytest.fixture
def ui(qtbot, qml_messages, tmp_path):  # noqa: F811
    root = tmp_path / "Books"
    books.make_epub(root / "a.epub", "Dune", ("Frank Herbert",), identifier="urn:a")
    books.make_epub(root / "b.epub", LONG, ("Bibek Debroy",), identifier="urn:b")
    db = Database(tmp_path / "avid.sqlite3")
    controller = AppController(
        db, CoverCache(tmp_path / "covers"), watch=False, secrets=Secrets(memory=True)
    )
    with qtbot.waitSignal(controller.scans.finished, timeout=10_000):
        controller.libraries.add(str(root), "Books", "folders", "epub", False)
    engine = avid_app.create_engine("library", controller)
    window = engine.rootObjects()[0]
    assert isinstance(window, QQuickWindow)
    qtbot.waitExposed(window)
    qtbot.wait(200)
    yield window, controller, qml_messages
    window.close()
    controller.shutdown()
    db.close()


def cards(window: QQuickWindow) -> dict[str, QQuickItem]:
    found: dict[str, QQuickItem] = {}
    stack = [window.contentItem()]
    while stack:
        item = stack.pop()
        if item.property("showFullTitle") is not None and item.isVisible():
            found[item.property("title")] = item
        stack.extend(item.childItems())
    return found


def full_title(card: QQuickItem) -> QQuickItem:
    return next(c for c in card.childItems() if c.objectName() == "fullTitle")


def centre(item: QQuickItem) -> QPoint:
    p = item.mapToScene(QPointF(item.width() / 2, 100))
    return QPoint(round(p.x()), round(p.y()))


def test_a_cut_off_title_opens_on_hover_and_focus(qtbot, ui):
    window, _controller, messages = ui
    found = cards(window)
    long, short = found[LONG], found["Dune"]
    assert not full_title(long).isVisible()

    QTest.mouseMove(window, centre(long))
    qtbot.waitUntil(lambda: full_title(long).isVisible(), timeout=2000)
    assert long.z() == 1
    assert full_title(long).height() > 40  # wrapped onto several lines
    if os.environ.get("SHOTS"):
        Path(os.environ["SHOTS"]).mkdir(parents=True, exist_ok=True)
        window.grabWindow().save(str(Path(os.environ["SHOTS"]) / "full-title.png"))

    QTest.mouseMove(window, centre(short))
    qtbot.waitUntil(lambda: not full_title(long).isVisible(), timeout=2000)
    assert not full_title(short).isVisible()  # "Dune" fits: nothing to open

    QTest.mouseMove(window, QPoint(5, window.height() - 5))
    long.forceActiveFocus(Qt.FocusReason.TabFocusReason)
    qtbot.waitUntil(lambda: full_title(long).isVisible(), timeout=2000)
    assert messages == []


def test_a_book_with_notes_is_marked_and_its_menu_counts_them(qtbot, ui):
    window, controller, messages = ui
    dune = next(r for r in controller.browser.books.rows if r["title"] == "Dune")["bookId"]
    store = controller.reader.notes.store
    for n in range(3):
        store.add(dune, Annotation(uid=f"h{n}", kind="highlight", quote="Fear.", fraction=n / 9))
    store.add(dune, Annotation(uid="n", kind="note", body="A note."))
    controller.libraries.store.set_progress(dune, 0.4)
    controller.browser.refresh()
    qtbot.wait(100)
    found = cards(window)

    def mark(card):
        return next(c for c in card.childItems() if c.objectName() == "noteMark")

    assert mark(found["Dune"]).isVisible() and not mark(found[LONG]).isVisible()

    if os.environ.get("SHOTS"):
        Path(os.environ["SHOTS"]).mkdir(parents=True, exist_ok=True)
        window.grabWindow().save(str(Path(os.environ["SHOTS"]) / "note-mark.png"))

    menu = window.findChild(QObject, "bookMenu")
    item = window.findChild(QObject, "openNotes")
    export = window.findChild(QObject, "exportNotes")
    assert menu is not None and item is not None and export is not None
    QTest.mouseClick(window, Qt.MouseButton.RightButton, pos=centre(found["Dune"]))
    qtbot.waitUntil(lambda: menu.property("opened"), timeout=2000)
    assert item.property("text") == "3 highlights · 1 note"
    assert item.property("visible") and export.property("visible")
    if os.environ.get("SHOTS"):
        qtbot.wait(200)
        window.grabWindow().save(str(Path(os.environ["SHOTS"]) / "book-menu-notes.png"))
    QTest.keyClick(window, Qt.Key.Key_Escape)
    qtbot.waitUntil(lambda: not menu.property("visible"), timeout=2000)

    QTest.mouseClick(window, Qt.MouseButton.RightButton, pos=centre(found[LONG]))
    qtbot.waitUntil(lambda: menu.property("opened"), timeout=2000)
    assert not item.property("visible") and item.property("height") == 0
    assert not export.property("visible")
    assert messages == []
