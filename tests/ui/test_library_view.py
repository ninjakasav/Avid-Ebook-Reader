"""What the library view's and the sidebar's parts do when they are used."""

import pytest
from PySide6.QtCore import QMetaObject, QObject, QPointF, Qt, QUrl
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtTest import QTest

from avid import app as avid_app
from avid.core.annotations import Annotation
from tests.core import books
from tests.ui.test_qml import qml_messages  # noqa: F401  (fixture)


@pytest.fixture
def ui(qtbot, qml_messages, tmp_path):  # noqa: F811
    for name in ("a", "b", "c"):
        books.make_epub(tmp_path / "Books" / "Shelf" / f"{name}.epub", name, identifier=name)
    controller = avid_app.create_controller(watch=False)
    with qtbot.waitSignal(controller.scans.finished, timeout=10_000):
        controller.libraries.add(str(tmp_path / "Books"), "Books", "folders", "epub", False)
    engine = avid_app.create_engine("library", controller)
    window = engine.rootObjects()[0]
    assert isinstance(window, QQuickWindow)
    qtbot.waitExposed(window)
    qtbot.wait(200)
    yield window, controller
    window.close()
    assert qml_messages == []


def shown(window: QQuickWindow, **properties) -> QQuickItem:
    """The visible item whose properties have these values."""
    stack = [window.contentItem()]
    while stack:
        item = stack.pop()
        if not item.isVisible():
            continue
        if all(item.property(k) == v for k, v in properties.items()):
            return item
        stack.extend(item.childItems())
    raise AssertionError(properties)


def click(window, item: QQuickItem, button=Qt.MouseButton.LeftButton) -> None:
    centre = item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()
    QTest.mouseClick(window, button, Qt.KeyboardModifier.NoModifier, centre)


@pytest.mark.parametrize(
    ("name", "key", "choices"),
    [
        ("groupSelect", "groupBy", "groupChoices"),
        ("sortSelect", "sortBy", "sortChoices"),
        ("shelvesSelect", "shelfSource", "shelfSourceChoices"),
        ("formatSelect", "preferredFormat", "formatChoices"),
    ],
)
def test_the_view_options_are_saved_with_the_library(qtbot, ui, name, key, choices):
    window, controller = ui
    select = window.findChild(QQuickItem, name)
    values = [c["value"] for c in getattr(controller.libraries, choices)]
    assert values[select.property("currentIndex")] == controller.browser.current[key]
    row = (select.property("currentIndex") + 1) % len(values)
    select.forceActiveFocus()
    QTest.keyClick(window, Qt.Key.Key_Down if row else Qt.Key.Key_Up)
    qtbot.waitUntil(lambda: controller.browser.current[key] in values[1:], timeout=5000)
    assert values[select.property("currentIndex")] == controller.browser.current[key]


def test_a_library_in_the_sidebar_folds_its_shelves_and_has_a_menu(qtbot, ui):
    window, controller = ui
    row = shown(window, name="Books", expandable=True)
    shelf = shown(window, name="Shelf", depth=0)
    QMetaObject.invokeMethod(row, "toggled")
    qtbot.waitUntil(lambda: not shelf.isVisible(), timeout=2000)
    QMetaObject.invokeMethod(row, "toggled")
    qtbot.waitUntil(shelf.isVisible, timeout=2000)
    click(window, shelf)
    assert controller.browser.currentShelf == "Shelf"

    click(window, row, Qt.MouseButton.RightButton)
    qtbot.wait(300)
    click(window, shown(window, text="Watch the folder for changes", destructive=False))
    qtbot.waitUntil(lambda: controller.libraries.model.rows[0]["watch"], timeout=2000)


@pytest.mark.parametrize("group_by", ["none", "author"])
def test_the_book_menu_acts_on_the_right_book(qtbot, ui, monkeypatch, group_by):
    window, controller = ui
    book = controller.browser.books.rows[1]
    controller.reader.notes.store.add(book["bookId"], Annotation(uid="n", kind="note", body="x"))
    controller.libraries.setGroupBy(controller.browser.currentLibraryId, group_by)
    controller.browser.refresh()
    qtbot.wait(300)
    click(window, shown(window, title=book["title"], noted=True), Qt.MouseButton.RightButton)
    menu = window.findChild(QObject, "bookMenu")
    qtbot.waitUntil(lambda: menu.property("opened"), timeout=2000)
    qtbot.wait(200)  # the menu lays its rows out again when some are hidden
    assert menu.property("bookId") == book["bookId"]
    assert menu.property("workKey") == book["workKey"]
    assert window.findChild(QObject, "openNotes").property("text") == "1 note"

    asked = []
    monkeypatch.setattr(controller.exporter, "notesFile", lambda b: asked.append(b) or QUrl())
    click(window, shown(window, text="Export notes…", destructive=False))
    qtbot.waitUntil(lambda: asked == [book["bookId"]], timeout=2000)
