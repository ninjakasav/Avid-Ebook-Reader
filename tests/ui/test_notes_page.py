"""Highlights in the real reader page (M8): a selection, the menu, the drawn highlight."""

import json
import os
from pathlib import Path

from PySide6.QtCore import Q_ARG, QMetaObject, QObject, QPointF, Qt
from PySide6.QtGui import QWindow
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest

from tests.ui.test_reader_page import PARAGRAPH, open_book, window  # noqa: F401

BODY = "".join(f"<p>{PARAGRAPH}</p>" for _ in range(30))

SELECT_JS = """
(() => {
    const view = document.querySelector('foliate-view')
    const { doc } = view.renderer.getContents()[0]
    const p = [...doc.querySelectorAll('p')].find(p => {
        const r = p.getBoundingClientRect()
        return r.top > 80 && r.width > 0
    })
    const text = p.firstChild
    const range = doc.createRange()
    range.setStart(text, 0)
    range.setEnd(text, 40)
    doc.getSelection().removeAllRanges()
    doc.getSelection().addRange(range)
    doc.dispatchEvent(new PointerEvent('pointerup', { bubbles: true }))
    document.title = 'selected'
})()
"""

# How many highlight rectangles the overlayer drew, and a click on the first one.
DRAWN_JS = """
(() => {
    const view = document.querySelector('foliate-view')
    const { doc, overlayer } = view.renderer.getContents()[0]
    const svg = overlayer.element
    const groups = [...svg.querySelectorAll('g')]
    const rect = groups[0]?.querySelector('rect')
    if (rect && CLICK) {
        const x = +rect.getAttribute('x') + 4, y = +rect.getAttribute('y') + 4
        doc.dispatchEvent(new MouseEvent('click', { clientX: x, clientY: y, bubbles: true }))
    }
    const fill = groups[0]?.getAttribute('fill') ?? ''
    document.title = JSON.stringify({ groups: groups.length, fill })
})()
"""


def run(qtbot, win, script: str, expect=lambda t: True) -> str:
    view = win.findChild(QObject, "readerWebView")
    assert view is not None
    view.setProperty("title", "")
    QMetaObject.invokeMethod(view, "runJavaScript", Q_ARG(str, script))
    qtbot.waitUntil(
        lambda: bool(view.property("title")) and expect(view.property("title")), timeout=10_000
    )
    return str(view.property("title"))


def find(win, name: str):
    item = win.findChild(QObject, name)
    assert item is not None, name
    return item


def test_select_highlight_and_click_it(qtbot, window):  # noqa: F811
    controller, win = window(("Marked", BODY))
    reader, _ = open_book(qtbot, controller, "Marked")
    notes = reader.notesController
    notes.setOpen(True)
    qtbot.wait(800)  # the page narrows beside the sidebar and lays out again

    run(qtbot, win, SELECT_JS, lambda t: t == "selected")
    qtbot.waitUntil(lambda: notes.menu.get("kind") == "selection", timeout=5000)
    menu = find(win, "selectionMenu")
    qtbot.waitUntil(lambda: menu.property("visible"), timeout=2000)
    assert notes.menu["text"] == PARAGRAPH[:40].strip()

    notes.highlight("blue")
    drawn = json.loads(
        run(qtbot, win, DRAWN_JS.replace("CLICK", "false"), lambda t: '"groups":1' in t)
    )
    dark = bool(reader.settings.theme.get("dark"))
    assert drawn["fill"].upper() == ("#4F86BC" if dark else "#6FA8DC")  # blue, for this paper
    assert not menu.property("visible")
    assert notes.model.rows[0]["quote"] == PARAGRAPH[:40].strip()

    shots = os.environ.get("SHOTS")
    if shots:  # SHOTS=<dir> saves the reader with the notes sidebar open
        Path(shots).mkdir(parents=True, exist_ok=True)
        notes.addNote("A note on this page, in **Markdown**.")
        qtbot.wait(300)
        win.grabWindow().save(str(Path(shots) / "notes-sidebar.png"))

    run(qtbot, win, DRAWN_JS.replace("CLICK", "true"))
    qtbot.waitUntil(lambda: notes.menu.get("kind") == "highlight", timeout=5000)
    assert notes.menu["color"] == "blue"
    qtbot.waitUntil(lambda: menu.property("visible"), timeout=2000)
    if shots:
        qtbot.wait(300)
        win.grabWindow().save(str(Path(shots) / "highlight-menu.png"))
    notes.removeMenu()
    run(qtbot, win, DRAWN_JS.replace("CLICK", "false"), lambda t: '"groups":0' in t)


def test_typed_notes_show_in_the_theme_s_text_colour(qtbot, window):  # noqa: F811
    controller, win = window(("Plain", BODY))
    reader, _ = open_book(qtbot, controller, "Plain")
    reader.notesController.setOpen(True)
    composer = find(win, "notesComposer")
    (area,) = [
        item
        for item in composer.findChildren(QQuickItem)
        if item.metaObject().className().startswith("QQuickTextArea")
    ]
    area.setProperty("text", "Typed note text")
    for mode, colour in (("dark", "#dedede"), ("light", "#1f1d1a")):
        controller.appearance.setMode(mode)
        qtbot.wait(50)
        assert area.property("color").name() == colour
        padding = area.property("topPadding") + area.property("bottomPadding")
        # Room for the text inside the padding: a template TextArea doesn't size itself.
        assert area.height() >= area.property("contentHeight") + padding


def test_a_note_is_edited_and_deleted_in_the_sidebar(qtbot, window, monkeypatch):  # noqa: F811
    controller, win = window(("Edited", BODY))
    reader, _ = open_book(qtbot, controller, "Edited")
    notes = reader.notesController
    notes.setOpen(True)
    uid = notes.addNote("First")
    qtbot.wait(300)

    def inside(item: QQuickItem, name: str) -> QQuickItem:
        """A list's rows aren't found by findChild."""
        stack = [item]
        while stack:
            item = stack.pop()
            if item.objectName() == name:
                return item
            stack.extend(item.childItems())
        raise AssertionError(name)

    entry = inside(find(win, "notesList"), "noteEntry")
    editor = inside(entry, "noteEditor")
    assert not editor.property("visible")

    assert QMetaObject.invokeMethod(inside(entry, "editNote"), "clicked")
    qtbot.waitUntil(lambda: editor.property("visible"), timeout=2000)
    QTest.keyClick(win, Qt.Key.Key_A)
    QTest.keyClick(win, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    qtbot.waitUntil(lambda: not editor.property("visible"), timeout=2000)
    assert [r["body"] for r in notes.model.rows] == ["Firsta"]

    went = []
    monkeypatch.setattr(notes, "goTo", went.append)
    where = entry.mapToScene(QPointF(entry.width() / 2, 14)).toPoint()
    QTest.mouseClick(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, where)
    assert went == [uid]
    assert QMetaObject.invokeMethod(inside(entry, "deleteNote"), "clicked")
    assert notes.model.rows == []


KEY_JS = """
(() => {
    const { doc } = document.querySelector('foliate-view').renderer.getContents()[0]
    const event = new KeyboardEvent('keydown', { key: 'KEY', bubbles: true, cancelable: true })
    doc.body.dispatchEvent(event)
    document.title = 'pressed ' + event.defaultPrevented
})()
"""

# Records every animation started on an overlay drawing, and what is drawn right now.
WATCH_JS = """
(() => {
    window.flashes = []
    const animate = Element.prototype.animate
    SVGElement.prototype.animate = function (frames, options) {
        window.flashes.push({ iterations: options.iterations,
                              stroke: this.getAttribute('stroke'),
                              boxes: this.childElementCount })
        return animate.call(this, frames, options)
    }
    document.title = 'watching'
})()
"""
FLASHES_JS = """
(() => {
    const { overlayer } = document.querySelector('foliate-view').renderer.getContents()[0]
    document.title = JSON.stringify({
        flashes: window.flashes,
        groups: overlayer.element.querySelectorAll('g').length,
    })
})()
"""


def test_highlighting_from_the_keyboard(qtbot, window):  # noqa: F811
    controller, win = window(("Keys", BODY))
    reader, _ = open_book(qtbot, controller, "Keys")
    notes = reader.notesController
    qtbot.wait(300)

    def select():
        run(qtbot, win, SELECT_JS, lambda t: t == "selected")
        qtbot.waitUntil(lambda: notes.menu.get("kind") == "selection", timeout=5000)

    def press(key):
        script = KEY_JS.replace("KEY", key)
        assert run(qtbot, win, script, lambda t: t.startswith("pressed")) == "pressed true"

    # Tab goes from the page to the menu's first colour, Escape back to the page.
    select()
    press("Tab")
    qtbot.waitUntil(
        lambda: (
            (item := win.activeFocusItem()) is not None and item.objectName() == "swatch-yellow"
        ),
        timeout=3000,
    )
    shots = os.environ.get("SHOTS")
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)
        qtbot.wait(300)
        win.grabWindow().save(str(Path(shots) / "selection-menu-tab.png"))
    QTest.keyClick(win, Qt.Key.Key_Escape)
    qtbot.waitUntil(lambda: notes.menu == {}, timeout=3000)
    assert reader.active
    view = find(win, "readerWebView")
    qtbot.waitUntil(lambda: view.property("activeFocus"), timeout=3000)

    page = reader.page
    select()
    press("h")
    qtbot.waitUntil(lambda: notes.highlightCount == 1, timeout=3000)
    assert reader.page == page  # H turned no page…
    press("l")
    qtbot.waitUntil(lambda: reader.page > page, timeout=5000)
    press("h")  # …and with nothing selected it does again
    qtbot.waitUntil(lambda: reader.page == page, timeout=5000)

    select()
    press("n")
    qtbot.waitUntil(lambda: notes.open, timeout=3000)
    qtbot.wait(500)
    focused = win.activeFocusItem()
    assert focused is not None and focused.metaObject().className().startswith("QQuickTextArea")


def test_going_to_a_note_flashes_its_place(qtbot, window):  # noqa: F811
    controller, win = window(("Flash", BODY))
    reader, _ = open_book(qtbot, controller, "Flash")
    notes = reader.notesController
    qtbot.wait(300)
    run(qtbot, win, SELECT_JS, lambda t: t == "selected")
    qtbot.waitUntil(lambda: notes.menu.get("kind") == "selection", timeout=5000)
    mark = notes.highlight("green")
    page = reader.page
    note = notes.addNote("A page note.")
    run(qtbot, win, WATCH_JS)
    reader.next()
    qtbot.waitUntil(lambda: reader.page > page, timeout=5000)

    notes.goTo(mark)
    qtbot.waitUntil(lambda: reader.page == page, timeout=5000)
    seen = json.loads(run(qtbot, win, FLASHES_JS, lambda t: '"iterations":2' in t))
    assert len(seen["flashes"]) == 1 and seen["flashes"][0]["boxes"] >= 1

    notes.goTo(note)
    seen = json.loads(run(qtbot, win, FLASHES_JS, lambda t: '"stroke":"#' in t))
    assert len(seen["flashes"]) == 2 and seen["groups"] == 2
    assert seen["flashes"][1]["stroke"] and seen["flashes"][1]["boxes"] == 1
    shots = os.environ.get("SHOTS")
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)
        qtbot.wait(850)
        win.grabWindow().save(str(Path(shots) / "note-flash.png"))
    # The outline goes, the highlight stays.
    qtbot.wait(1600)
    run(qtbot, win, FLASHES_JS, lambda t: '"groups":1' in t)


def test_a_page_turn_closes_the_highlight_menu(qtbot, window):  # noqa: F811
    controller, win = window(("Turn", BODY))
    reader, _ = open_book(qtbot, controller, "Turn")
    notes = reader.notesController
    qtbot.wait(300)
    run(qtbot, win, SELECT_JS, lambda t: t == "selected")
    qtbot.waitUntil(lambda: notes.menu.get("kind") == "selection", timeout=5000)
    notes.highlight("blue")
    run(qtbot, win, DRAWN_JS.replace("CLICK", "true"), lambda t: '"groups":1' in t)
    qtbot.waitUntil(lambda: notes.menu.get("kind") == "highlight", timeout=5000)
    reader.next()
    qtbot.waitUntil(lambda: notes.menu == {}, timeout=5000)


SHORTCUT_JS = """
(() => {
    const { doc } = document.querySelector('foliate-view').renderer.getContents()[0]
    const press = init => {
        const event = new KeyboardEvent('keydown', { bubbles: true, cancelable: true, ...init })
        doc.body.dispatchEvent(event)
        return event.defaultPrevented
    }
    document.title = 'passed on ' + [
        press({ key: 'b', ctrlKey: true }),
        press({ key: 'B', ctrlKey: true }),                  // Caps Lock
        press({ key: '+', ctrlKey: true, shiftKey: true }),  // Shift only types the +
        press({ key: 'N', ctrlKey: true, shiftKey: true }),
        press({ key: 'n', ctrlKey: true }),                  // needs Shift
        press({ key: 'x', ctrlKey: true }),
    ].join()
})()
"""


def test_shortcuts_work_from_the_page_and_from_the_interface(qtbot, window):  # noqa: F811
    controller, win = window(("Keys", BODY))
    reader, _ = open_book(qtbot, controller, "Keys")
    qtbot.wait(300)
    actions: list[str] = []
    reader.actionRequested.connect(actions.append)
    title = run(qtbot, win, SHORTCUT_JS, lambda t: t.startswith("passed on"))
    assert title == "passed on true,true,true,true,false,false"
    qtbot.waitUntil(lambda: len(actions) == 4, timeout=3000)
    assert actions == ["bookmark", "bookmark", "bigger", "notes"]

    # With the keyboard outside the page, ReaderView.qml listens for the same keys.
    win.contentItem().forceActiveFocus()
    size = reader.settings.fontSize
    QTest.keyClick(win, Qt.Key.Key_Minus, Qt.KeyboardModifier.ControlModifier)
    qtbot.waitUntil(lambda: reader.settings.fontSize < size, timeout=3000)
    QTest.keyClick(win, Qt.Key.Key_F11)
    qtbot.waitUntil(lambda: win.visibility() == QWindow.Visibility.FullScreen, timeout=3000)
    win.contentItem().forceActiveFocus()
    QTest.keyClick(win, Qt.Key.Key_Escape)
    qtbot.waitUntil(lambda: not reader.active, timeout=3000)
