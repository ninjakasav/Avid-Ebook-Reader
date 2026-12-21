"""KOReader positions (CREngine XPointers) in the real reader page (M6)."""

import json
import os
import zipfile
from pathlib import Path

from PySide6.QtCore import Q_ARG, QMetaObject, QObject

from avid.core.kosync import Progress
from tests.ui.test_reader_page import PARAGRAPH, open_book, window  # noqa: F401

FILLER = "".join(f"<p>{PARAGRAPH}</p>" for _ in range(40))

# Section 3 (DocFragment[3]) nests, mixes text and inline elements, and has blank text
# between elements, as real books do.
SECTIONS = [
    "<h1>Cover</h1><p>Start.</p>",
    f"<h1>One</h1>{FILLER}",
    '<div class="chapter">\n  <h1>Two</h1>\n  <div>\n'
    "    <p>Alpha <em>beta</em> gamma delta.</p>\n"
    "    <p>Second paragraph here.</p>\n  </div>\n"
    f"  {FILLER}\n</div>",
    f"<h1>Three</h1>{FILLER}",
]


def make_sectioned_epub(path: Path) -> Path:
    items = "".join(
        f'<item id="s{i}" href="s{i}.xhtml" media-type="application/xhtml+xml"/>'
        for i in range(len(SECTIONS))
    )
    spine = "".join(f'<itemref idref="s{i}"/>' for i in range(len(SECTIONS)))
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
            '<dc:identifier id="id">urn:synced</dc:identifier><dc:title>Synced</dc:title>'
            "<dc:language>en</dc:language></metadata>"
            f"<manifest>{items}</manifest><spine>{spine}</spine></package>",
        )
        for i, body in enumerate(SECTIONS):
            z.writestr(
                f"s{i}.xhtml",
                '<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.org/1999/xhtml">'
                f"<head><title>{i}</title></head><body>{body}</body></html>",
            )
    return path


# Runs in the page: KOReader-style strings resolve to the right text, and every text
# position in the book survives fromRange → parse → toRange.
CHECK_JS = """
(async () => {
    const X = await import(new URL('xpointer.js', location.href).href)
    const book = document.querySelector('foliate-view').book
    const doc = await book.sections[2].createDocument()
    const at = xp => {
        const { range, exact } = X.toRange(doc, X.parse(xp))
        const node = range.startContainer
        const text = node.nodeType === 3 ? node.nodeValue.slice(range.startOffset)
            : node.textContent.trim()
        return { text: text.slice(0, 20), exact }
    }
    const known = {
        word: at('/body/DocFragment[3]/body/div/div/p[1]/text()[2].1'),
        second: at('/body/DocFragment[3]/body/div/div/p[2]/text().7'),
        element: at('/body/DocFragment[3]/body/div/h1'),
        inline: at('/body/DocFragment[3]/body/div/div/p[1]/em/text().0'),
        missing: at('/body/DocFragment[3]/body/div/div/p[9]/text().0'),
    }
    let checked = 0
    const failures = []
    for (let index = 0; index < book.sections.length; index++) {
        const d = await book.sections[index].createDocument()
        const walker = d.createTreeWalker(d.body, NodeFilter.SHOW_TEXT)
        for (let node = walker.nextNode(); node; node = walker.nextNode()) {
            if (!/\\S/.test(node.nodeValue)) continue
            const offset = Math.min(3, node.length)
            const r = d.createRange()
            r.setStart(node, offset)
            const xp = X.fromRange(d, index, r)
            const parsed = X.parse(xp)
            const back = X.toRange(d, parsed).range
            checked++
            const same = back.startContainer === node && back.startOffset === offset
            if (parsed.index !== index || !same) failures.push(xp)
        }
    }
    document.title = JSON.stringify({ known, checked, failures: failures.slice(0, 5) })
})().catch(e => { document.title = JSON.stringify({ error: String(e) }) })
"""


def run_check(qtbot, win) -> dict:
    view = win.findChild(QObject, "readerWebView")
    assert view is not None
    QMetaObject.invokeMethod(view, "runJavaScript", Q_ARG(str, CHECK_JS))
    qtbot.waitUntil(lambda: str(view.property("title")).startswith("{"), timeout=10_000)
    return json.loads(view.property("title"))


def test_xpointers_resolve_and_round_trip(qtbot, window):  # noqa: F811
    controller, win = window(extra=lambda root: make_sectioned_epub(root / "synced.epub"))
    open_book(qtbot, controller, "Synced")
    result = run_check(qtbot, win)
    assert "error" not in result, result
    known = result["known"]
    assert known["word"] == {"text": "gamma delta.", "exact": True}
    assert known["second"]["text"].startswith("paragraph here")
    assert known["element"]["text"].startswith("Two")
    assert known["inline"]["text"] == "beta"
    assert known["missing"]["exact"] is False  # falls back to the enclosing <div>
    assert result["checked"] > 100
    assert result["failures"] == []


def test_the_reader_reports_and_follows_koreader_positions(qtbot, window):  # noqa: F811
    controller, win = window(extra=lambda root: make_sectioned_epub(root / "synced.epub"))
    reader, book_id = open_book(qtbot, controller, "Synced")
    qtbot.waitUntil(lambda: reader._loc("xpointer", "").startswith("/body/DocFragment[1]"))

    reader._remote_progress(
        book_id,
        Progress(
            document="x",
            progress="/body/DocFragment[4]/body/p[20]/text().10",
            percentage=0.8,
            device="Kobo",
            device_id="OTHER",
            timestamp=1,
        ),
    )
    assert reader.hasRemote
    assert (reader.remoteDevice, reader.remotePercent) == ("Kobo", 80)
    qtbot.waitUntil(lambda: bool(reader._remote and reader._remote["target"]), timeout=10_000)
    if os.environ.get("SHOTS"):
        qtbot.wait(300)
        win.grabWindow().save(str(Path(os.environ["SHOTS"]) / "reader-sync-banner.png"))
    reader.goToRemote()
    assert not reader.hasRemote
    qtbot.waitUntil(
        lambda: reader._loc("xpointer", "").startswith("/body/DocFragment[4]/body/p["),
        timeout=10_000,
    )
