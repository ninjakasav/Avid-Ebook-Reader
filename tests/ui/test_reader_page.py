"""The reader in the real window: foliate-js in Qt WebEngine, offscreen."""

import json
import os
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import ClassVar

import pytest
from PySide6.QtCore import QObject, QPoint, QPointF, Qt, qInstallMessageHandler
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtTest import QTest

from avid import app as avid_app
from tests.core import books

PARAGRAPH = (
    "The wind came off the ice shelf before dawn, and with it the sound the city had "
    "learned to sleep through: a low continuous roar, like a river running under stone. "
)


@pytest.fixture
def window(qtbot, tmp_path):
    def build(*epubs, extra=None):
        root = tmp_path / "Books"
        root.mkdir(parents=True, exist_ok=True)
        if extra:
            extra(root)
        for name, body in epubs:
            books.make_epub(root / f"{name}.epub", title=name, identifier=f"urn:{name}", body=body)
        controller = avid_app.create_controller(watch=False)
        with qtbot.waitSignal(controller.scans.finished, timeout=10_000):
            controller.libraries.add(str(root), "", "folders", "epub", False)
        engine = avid_app.create_engine("library", controller)
        win = engine.rootObjects()[0]
        assert isinstance(win, QQuickWindow)
        qtbot.waitExposed(win)
        avid_app.web_profile()[1].clear()
        built.append((engine, controller, win))
        return controller, win

    built: list = []
    yield build
    for _engine, controller, win in built:
        controller.reader.close()
        win.close()


def open_book(qtbot, controller, title: str):
    book_id = controller.db.query("SELECT id FROM books WHERE title = ?", (title,))[0][0]
    reader = controller.reader
    assert reader.openBook(book_id)
    qtbot.waitUntil(lambda: reader.pages > 0, timeout=20_000)
    return reader, book_id


def test_an_epub_opens_turns_pages_and_remembers_the_place(qtbot, window):
    controller, win = window(("Long", "".join(PARAGRAPH * 40 for _ in range(6))))
    reader, book_id = open_book(qtbot, controller, "Long")
    assert win.findChild(QQuickItem, "readerView") is not None
    assert reader.page == 1 and reader.error == ""
    reader.next()
    qtbot.waitUntil(lambda: reader.page > 1, timeout=10_000)
    reader.settings.setLayout("scroll")
    reader.settings.setLayout("single")
    reader.close()
    state = reader.reading.state(book_id)
    assert state is not None and state.position and state.position.startswith("epubcfi(")
    saved = state.position

    # Open it again: the page goes back to the saved place.
    reader.openBook(book_id)
    qtbot.waitUntil(lambda: reader.pages > 0, timeout=20_000)
    qtbot.wait(500)
    assert reader.page > 1
    reader.close()
    state = reader.reading.state(book_id)
    assert state is not None and state.position is not None
    assert state.position.split("!")[0] == saved.split("!")[0]  # same section


def test_a_jump_right_after_a_page_turn_is_kept(qtbot, window):
    controller, _win = window(("Long", "".join(PARAGRAPH * 40 for _ in range(6))))
    reader, _ = open_book(qtbot, controller, "Long")
    start = reader.location.here
    for wait in (0, 60, 120, 160):  # before, during and just after the turn itself
        reader.next()
        qtbot.wait(wait)
        reader.goToFraction(1.0)
        reader.goTo(start)  # the last of several jumps wins
        qtbot.wait(500)
        assert reader.page == 1, wait
    # Turns and jumps happen in the order they were asked for.
    reader.goToFraction(1.0)
    reader.prev()
    qtbot.waitUntil(lambda: 1 < reader.page < reader.pages - 1, timeout=5000)
    # A book opened while a page is turning starts where it should.
    reader.next()
    reader.close()
    reader, _ = open_book(qtbot, controller, "Long")
    reader.goTo(start)
    qtbot.waitUntil(lambda: reader.page == 1, timeout=5000)


def test_turning_past_the_ends_of_a_book_does_not_stop_the_reader(qtbot, window):
    controller, _win = window(("Long", "".join(PARAGRAPH * 40 for _ in range(6))))
    reader, _ = open_book(qtbot, controller, "Long")
    try:
        for layout in ("scroll", "single", "two"):
            reader.settings.setLayout(layout)
            qtbot.wait(300)
            for end, further in ((1.0, reader.next), (0.0, reader.prev)):
                reader.goToFraction(end)
                qtbot.wait(300)
                for _ in range(2):
                    further()
                    qtbot.wait(250)
                reader.goToFraction(0.5)
                qtbot.waitUntil(lambda: 0.3 < reader.fraction < 0.8, timeout=3000)
    finally:
        reader.settings.setLayout("two")


class _Recorder(BaseHTTPRequestHandler):
    hits: ClassVar[list[str]] = []

    def do_GET(self):
        _Recorder.hits.append(self.path)
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"x")

    def log_message(self, format, *args):
        pass


def test_a_book_cannot_reach_the_network_or_run_scripts(qtbot, window):
    """M2's done-when: remote images and <script> make no network request."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Recorder)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    remote = f"http://127.0.0.1:{port}"
    body = (
        f"{PARAGRAPH}</p>"
        f'<link rel="stylesheet" href="{remote}/style.css"/>'
        f'<p><img src="{remote}/image.png" alt=""/></p>'
        f'<p style="background-image: url({remote}/background.png)">styled</p>'
        f'<script src="{remote}/script.js"></script>'
        "<script>new Image().src = 'avid://app/web/script-ran';"
        f" fetch('{remote}/fetch');</script>"
        f'<iframe src="{remote}/frame.html"></iframe>'
        f"<p>{PARAGRAPH}"
    )
    _Recorder.hits.clear()
    try:
        controller, _win = window(("Hostile", body))
        reader, _ = open_book(qtbot, controller, "Hostile")
        reader.next()
        qtbot.wait(1500)
        guard = avid_app.web_profile()[1]
        assert _Recorder.hits == []
        assert not [u for u in guard.allowed() if not u.startswith(("avid:", "blob:", "data:"))]
        assert not [u for u in guard.allowed() if "script-ran" in u]
        assert reader.error == ""
    finally:
        server.shutdown()


def test_popovers_close_and_the_edge_strips_turn_pages(qtbot, window):
    controller, win = window(("Long", "".join(PARAGRAPH * 40 for _ in range(6))))
    reader, _ = open_book(qtbot, controller, "Long")
    popover = win.findChild(QObject, "bookmarksPopover")
    button = win.findChild(QQuickItem, "readerBookmarks")
    assert popover is not None and button is not None
    centre = button.mapToScene(QPointF(button.width() / 2, button.height() / 2)).toPoint()

    QTest.mouseClick(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, centre)
    qtbot.waitUntil(lambda: popover.property("opened"), timeout=3000)
    # A second click on the same button closes it rather than opening it again.
    QTest.mouseClick(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, centre)
    qtbot.waitUntil(lambda: not popover.property("visible"), timeout=3000)
    qtbot.wait(400)
    assert not popover.property("visible")

    # A click anywhere else (here, on the book) closes it too.
    QTest.mouseClick(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, centre)
    qtbot.waitUntil(lambda: popover.property("opened"), timeout=3000)
    QTest.mouseClick(
        win,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        QPoint(win.width() // 2, win.height() // 2),
    )
    qtbot.waitUntil(lambda: not popover.property("visible"), timeout=3000)

    # The strip down the right edge turns the page.
    page = reader.page
    QTest.mouseClick(
        win,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        QPoint(win.width() - 12, win.height() // 2),
    )
    qtbot.waitUntil(lambda: reader.page > page, timeout=5000)


def test_the_contents_open_above_the_bottom_bar_the_first_time(qtbot, window):
    controller, win = window(("Long", PARAGRAPH * 20))
    reader, _ = open_book(qtbot, controller, "Long")
    # A book with a long table of contents, on a page in its first chapter.
    toc = [{"label": f"Chapter {i}", "href": f"c{i}.xhtml"} for i in range(30)]
    reader.bridge.opened(json.dumps({"toc": toc}))
    reader.bridge.relocated(
        '{"cfi": "epubcfi(/6/2!/4/2/1:0)", "page": 1, "pages": 9, "chapter": "Chapter 0",'
        ' "chapterHref": "c0.xhtml"}'
    )
    label = win.findChild(QQuickItem, "readerChapter")
    popover = win.findChild(QObject, "tocPopover")
    assert label is not None and popover is not None
    qtbot.waitUntil(lambda: label.width() > 0, timeout=3000)
    centre = label.mapToScene(QPointF(label.width() / 2, label.height() / 2)).toPoint()
    QTest.mouseClick(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, centre)
    qtbot.waitUntil(lambda: popover.property("opened"), timeout=3000)
    qtbot.wait(200)
    top = popover.property("y")
    bottom = top + popover.property("height")
    assert popover.property("height") > 200  # the rows are laid out
    assert top >= 0 and bottom <= win.height()
    assert bottom <= label.mapToScene(QPointF(0, 0)).y()  # above the bar, not over it


def test_every_popover_works_with_the_mouse(qtbot, window):
    problems: list[str] = []
    previous = qInstallMessageHandler(
        lambda kind, context, text: problems.append(text) if ".qml:" in text else None
    )

    def click(item: QQuickItem, x: float | None = None) -> None:
        at = QPointF(item.width() / 2 if x is None else x, min(item.height() / 2, 20))
        point = item.mapToScene(at).toPoint()
        QTest.mouseMove(win, point)
        QTest.mouseClick(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point)

    def item(name: str) -> QQuickItem:
        found = win.findChild(QQuickItem, name)
        assert found is not None, name
        return found

    def rows(view: str) -> list[QQuickItem]:
        """A list's rows from the top, without the view's own highlight item."""
        items = item(view).property("contentItem").childItems()
        return sorted(
            (i for i in items if "_QML_" in i.metaObject().className()), key=lambda i: i.y()
        )

    def swatch(name: str) -> QQuickItem | None:  # delegates are visual children only
        waiting = [popover("appearancePopover").property("contentItem")]
        while waiting:
            i = waiting.pop()
            if i.objectName() == name:
                return i
            waiting += i.childItems()
        return None

    def popover(name: str) -> QObject:
        found = win.findChild(QObject, name)
        assert found is not None, name
        return found

    def show(button: str, name: str) -> QObject:
        qtbot.wait(350)  # a click this soon after one closed counts as closing it
        click(item(button))
        found = popover(name)
        qtbot.waitUntil(lambda: found.property("opened"), timeout=3000)
        qtbot.wait(200)  # its contents are laid out a frame later
        return found

    try:
        controller, win = window(("Long", "".join(PARAGRAPH * 40 for _ in range(6))))
        reader, _ = open_book(qtbot, controller, "Long")

        bookmarks = show("readerBookmarks", "bookmarksPopover")
        click(item("toggleBookmark"))
        qtbot.waitUntil(lambda: len(rows("bookmarkList")) == 1, timeout=3000)
        reader.next()
        qtbot.waitUntil(lambda: reader.page > 1, timeout=5000)
        click(rows("bookmarkList")[0], 30)
        qtbot.waitUntil(lambda: reader.page == 1, timeout=5000)
        qtbot.waitUntil(lambda: not bookmarks.property("visible"), timeout=3000)
        assert reader.bookmarks.here

        appearance = show("readerAppearance", "appearancePopover")
        sepia = swatch("theme_sepia")
        assert sepia is not None
        click(sepia)
        qtbot.waitUntil(lambda: reader.settings.themeName == "sepia", timeout=3000)
        assert sepia.property("selected")
        appearance.setProperty("visible", False)

        fonts = show("readerFonts", "fontsPopover")
        size, stepper = reader.settings.fontSize, item("fontSizeStepper")
        click(stepper, stepper.width() - 10)
        qtbot.waitUntil(lambda: reader.settings.fontSize > size, timeout=3000)
        fonts.setProperty("visible", False)

        search = show("readerSearch", "searchPopover")
        qtbot.waitUntil(lambda: item("bookSearchField").hasActiveFocus(), timeout=3000)
        for letter in "RIVER":
            QTest.keyClick(win, Qt.Key(ord(letter)))
        qtbot.waitUntil(
            lambda: reader.search.done and reader.search.results.count > 9, timeout=9000
        )
        reader.goToFraction(1.0)
        qtbot.waitUntil(lambda: reader.fraction > 0.5, timeout=5000)
        click(rows("searchResults")[0])
        qtbot.waitUntil(lambda: reader.page <= 2, timeout=5000)
        search.setProperty("visible", False)

        reader.bridge.opened(json.dumps({"toc": [{"label": "End", "href": "chapter1.xhtml"}]}))
        reader.bridge.relocated(
            '{"cfi": "epubcfi(/6/2!/4/2/1:0)", "page": 1, "pages": 9, "chapter": "End",'
            ' "chapterHref": "chapter1.xhtml"}'
        )
        qtbot.waitUntil(lambda: item("readerChapter").width() > 0, timeout=3000)
        contents = show("readerChapter", "tocPopover")
        items = contents.property("contentItem").property("contentItem").childItems()
        entry = next(i for i in items if "_QML_" in i.metaObject().className())
        sent: list[str] = []
        reader.bridge.command.connect(lambda name, args: sent.append(name + args))
        click(entry, 40)
        qtbot.waitUntil(lambda: not contents.property("visible"), timeout=3000)
        assert 'goTo{"target": "chapter1.xhtml"}' in sent
    finally:
        qInstallMessageHandler(previous)
    assert problems == []


def make_long_epub(path: Path, sections: int = 6, paragraphs: int = 400) -> Path:
    """An EPUB of several large sections, so loading each one takes a moment. A long
    <head> keeps <body> from existing for a while after the document has started."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "".join(f"<p>{PARAGRAPH}</p>" for _ in range(paragraphs))
    head = (
        "<style>" + "".join(f".c{n} {{ margin: {n % 7}px; }}\n" for n in range(40_000)) + "</style>"
    )
    items = "".join(
        f'<item id="s{i}" href="s{i}.xhtml" media-type="application/xhtml+xml"/>'
        for i in range(sections)
    )
    spine = "".join(f'<itemref idref="s{i}"/>' for i in range(sections))
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr(
            "META-INF/container.xml",
            '<?xml version="1.0"?><container version="1.0" '
            'xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
            '<rootfile full-path="book.opf" media-type="application/oebps-package+xml"/>'
            "</rootfiles></container>",
        )
        z.writestr(
            "book.opf",
            '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0"'
            ' unique-identifier="id"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
            '<dc:identifier id="id">urn:long</dc:identifier><dc:title>Sections</dc:title>'
            "<dc:language>en</dc:language></metadata>"
            f"<manifest>{items}</manifest><spine>{spine}</spine></package>",
        )
        for i in range(sections):
            z.writestr(
                f"s{i}.xhtml",
                '<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.org/1999/xhtml">'
                f"<head><title>{i}</title>{head}</head><body><h1>Part {i}</h1>{text}</body></html>",
            )
    return path


def test_changing_the_layout_while_a_section_loads_raises_no_page_error(qtbot, window):
    """foliate re-renders on attribute changes; one that lands while the next section is
    still loading must not touch the half-parsed document."""
    errors: list[str] = []

    def handler(kind, context, text):
        # Chromium's ResizeObserver notice is harmless and comes from resizing itself.
        if "reader page error" in text and "ResizeObserver loop" not in text:
            errors.append(text)

    previous = qInstallMessageHandler(handler)
    try:
        controller, win = window(extra=lambda root: make_long_epub(root / "sections.epub"))
        reader, _ = open_book(qtbot, controller, "Sections")
        widths = (560, 880, 640, 1000, 720)
        for round_ in range(2):
            for i in range(6):
                reader.goTo(f"s{(i * 5 + round_) % 6}.xhtml")
                if i % 2:
                    reader.settings.setLayout(("two", "single", "scroll")[(i + round_) % 3])
                for n in range(40):  # attribute changes and resizes all through the load
                    reader.settings.setColumnWidth(widths[(i + n + round_) % len(widths)])
                    win.resize(1440 - (n % 5) * 37, 944 - (n % 3) * 41)
                    qtbot.wait(4)
        qtbot.wait(1500)
    finally:
        qInstallMessageHandler(previous)
    assert errors == []


def test_each_reading_font_loads_in_the_page(qtbot, window):
    from avid.ui.fonts import FAMILIES

    controller, win = window(("Fonts", PARAGRAPH * 20))
    reader, _ = open_book(qtbot, controller, "Fonts")
    guard = avid_app.web_profile()[1]
    files = {
        "Literata": "Literata.ttf",
        "EB Garamond": "EBGaramond.ttf",
        "Atkinson Hyperlegible": "AtkinsonHyperlegible-Regular.ttf",
        "OpenDyslexic": "OpenDyslexic-Regular.otf",
    }
    assert set(files) <= {f.name for f in FAMILIES}
    for family, file in files.items():
        reader.settings.setFontFamily(family)
        qtbot.waitUntil(
            lambda file=file: any(u.endswith(f"/fonts/{file}") for u in guard.allowed()),
            timeout=10_000,
        )
        shots = os.environ.get("SHOTS")
        if shots:  # SHOTS=<dir> saves a page in each font
            qtbot.wait(600)
            Path(shots).mkdir(parents=True, exist_ok=True)
            win.grabWindow().save(str(Path(shots) / f"font-{file.split('.')[0]}.png"))
    assert reader.error == ""
    reader.settings.setFontFamily("book")


MONO_BODY = (
    "<style>.listing { font-family: 'Courier New', monospace; }"
    " @media all { .terminal { font-family: Menlo, Consolas; } }</style>"
    f"{PARAGRAPH}</p>"
    '<p id="prose">Plain prose.</p>'
    '<pre id="pre"><span id="inpre">let x = 1;</span></pre>'
    '<p>Run <code id="code">cargo build</code> first.</p>'
    '<p class="listing" id="listing">fn main() {}</p>'
    '<div class="terminal" id="terminal">$ ls</div>'
    '<p id="inline" style="font-family: monospace">inline</p>'
    f"<p>{PARAGRAPH}"
)

# Reads each element's computed font into the page title, where the test can see it.
FONTS_JS = """
(() => {
    const doc = document.querySelector('foliate-view').renderer.getContents()[0].doc
    const ids = ['prose', 'pre', 'inpre', 'code', 'listing', 'terminal', 'inline']
    document.title = JSON.stringify(Object.fromEntries(ids.map(id =>
        [id, doc.defaultView.getComputedStyle(doc.getElementById(id)).fontFamily])))
})()
"""


def test_overriding_fonts_keeps_monospaced_text(qtbot, window):
    from PySide6.QtCore import Q_ARG, QMetaObject

    controller, win = window(("Code", MONO_BODY))
    reader, _ = open_book(qtbot, controller, "Code")
    view = win.findChild(QObject, "readerWebView")
    assert view is not None
    reader.settings.setFontFamily("Literata")
    reader.settings.setOverrideFonts(True)
    try:
        qtbot.wait(500)

        def fonts():
            QMetaObject.invokeMethod(view, "runJavaScript", Q_ARG(str, FONTS_JS))
            qtbot.wait(100)
            title = view.property("title")
            return json.loads(title) if title.startswith("{") else {}

        qtbot.waitUntil(lambda: "Literata" in fonts().get("prose", ""), timeout=10_000)
        found = fonts()
        assert found["prose"].startswith("Literata")
        for key in ("pre", "inpre", "code", "listing", "terminal", "inline"):
            assert "Literata" not in found[key], (key, found[key])
    finally:
        reader.settings.setOverrideFonts(False)
        reader.settings.setFontFamily("book")
