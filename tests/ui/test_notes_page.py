"""Highlights in the real reader page (M8): a selection, the menu, the drawn highlight."""

import json
import os
from pathlib import Path

from PySide6.QtCore import Q_ARG, QMetaObject, QObject
from PySide6.QtQuick import QQuickItem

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
    dark = bool(reader.theme.get("dark"))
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
