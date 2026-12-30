"""Highlights from other devices in the real reader page (M9): pairs of XPointers to places
in the book and back, and the server's highlights coming into a book."""

import json
import os
from pathlib import Path

import httpx
from PySide6.QtCore import Q_ARG, QMetaObject, QObject

from avid.core.annotsync.bookorbit import BookOrbitClient
from avid.core.annotsync.links import LinkStore
from tests.core.test_bookorbit import BookOrbit, entry
from tests.ui.test_kosync_page import make_sectioned_epub
from tests.ui.test_notes_page import BODY, SELECT_JS, run
from tests.ui.test_reader_page import open_book, window  # noqa: F401

TWO = "/body/DocFragment[3]/body/div/div"  # "Alpha <em>beta</em> gamma delta." / "Second …"

# Every stretch of text, across inline elements, paragraphs and blank text, comes back from
# its two XPointers as the same text; and what isn't there gets no place.
CHECK_JS = """
(async () => {
    const X = await import(new URL('xpointer.js', location.href).href)
    const book = document.querySelector('foliate-view').book
    const failures = []
    const ways = {}
    let checked = 0
    for (let index = 0; index < book.sections.length; index++) {
        const doc = await book.sections[index].createDocument()
        const walker = doc.createTreeWalker(doc.body, NodeFilter.SHOW_TEXT)
        const nodes = []
        while (walker.nextNode()) nodes.push(walker.currentNode)
        for (let i = 0; i < nodes.length; i++) for (const further of [0, 1, 3]) {
            const last = nodes[Math.min(i + further, nodes.length - 1)]
            const range = doc.createRange()
            range.setStart(nodes[i], Math.min(2, nodes[i].length))
            range.setEnd(last, Math.max(last.length - 1, 0))
            const text = X.squeeze(range.toString())
            if (!text) continue
            const ends = X.fromRangeEnds(doc, index, range)
            const [a, b] = [X.parse(ends.start), X.parse(ends.end)]
            const { range: back, how } = X.placeRange(doc, a, b, text)
            checked++
            ways[how] = (ways[how] ?? 0) + 1
            const same = how === 'exact' && X.squeeze(back.toString()) === text
            if (!same) failures.push({ ...ends, how })
        }
    }
    // Whole elements, as a triple click selects them.
    const doc = await book.sections[2].createDocument()
    const p = doc.querySelectorAll('p')
    const range = doc.createRange()
    range.setStart(p[0], 0)
    range.setEnd(p[1], 0)
    const whole = X.fromRangeEnds(doc, 2, range)
    range.setStart(p[0].parentNode, 0)
    range.setEnd(p[0], 0)
    const blank = X.fromRangeEnds(doc, 2, range)
    document.title = JSON.stringify({ checked, ways, failures: failures.slice(0, 5), whole, blank })
})().catch(e => { document.title = JSON.stringify({ error: String(e) }) })
"""


def test_a_highlight_s_two_ends_round_trip(qtbot, window):  # noqa: F811
    controller, win = window(extra=lambda root: make_sectioned_epub(root / "synced.epub"))
    open_book(qtbot, controller, "Synced")
    view = win.findChild(QObject, "readerWebView")
    assert view is not None
    QMetaObject.invokeMethod(view, "runJavaScript", Q_ARG(str, CHECK_JS))
    qtbot.waitUntil(lambda: str(view.property("title")).startswith("{"), timeout=20_000)
    result = json.loads(view.property("title"))
    assert "error" not in result, result
    assert result["failures"] == []
    assert result["checked"] > 300
    assert result["whole"] == {
        "start": f"{TWO}/p[1]/text()[1].0",
        "end": f"{TWO}/p[1]/text()[2].13",
    }
    assert result["blank"] is None


ENTRIES = [
    # Across the <em>, exactly where it says.
    entry(
        1,
        text="beta gamma",
        note="A thought",
        pos0=f"{TWO}/p[1]/em/text().0",
        pos1=f"{TWO}/p[1]/text()[2].6",
    ),
    # Over two paragraphs, with the line break other devices put between them.
    entry(
        2,
        text="delta.\nSecond paragraph",
        pos0=f"{TWO}/p[1]/text()[2].7",
        pos1=f"{TWO}/p[2]/text().16",
    ),
    # The path is another app's, but the text is there once.
    entry(
        3, text="paragraph here", pos0=f"{TWO}/p[7]/span/text().0", pos1=f"{TWO}/p[7]/b/text().3"
    ),
    # The path exists and holds other text, which is there forty times: no guess.
    entry(4, text="like a river", pos0=f"{TWO}/p[1]/text()[1].0", pos1=f"{TWO}/p[1]/text()[1].5"),
    entry(5, text="Not in this book", pos0="/body/DocFragment[99]/body/p/text().0", pos1="?"),
]


def signed_in(controller, server):
    sync = controller.koreaderSync
    sync.transport = httpx.MockTransport(server)
    sync.secrets.set("kosync", "key")
    sync._saved.sync_server = "https://books.test/api/v1/koreader"
    sync._saved.sync_username = "reader"
    sync._saved.sync_auto = False  # no position sync in the way
    sync.changed.emit()
    return sync


def quotes(reader) -> list[tuple[str, bool]]:
    return [(r["quote"], r["placed"]) for r in reader.notesController.model.rows]


def test_the_server_s_highlights_come_into_the_book(qtbot, window):  # noqa: F811
    controller, win = window(extra=lambda root: make_sectioned_epub(root / "synced.epub"))
    server = BookOrbit(ENTRIES, per_request=3)
    highlights = controller.highlightSync
    assert not highlights.available
    signed_in(controller, server)
    reader, book_id = open_book(qtbot, controller, "Synced")
    notes = reader.notesController
    assert highlights.available
    notes.setOpen(True)
    qtbot.wait(300)
    assert server.requests == []  # nothing unasked
    link = win.findChild(QObject, "syncHighlights")
    assert link is not None and link.property("visible")

    QMetaObject.invokeMethod(link, "clicked")
    qtbot.waitUntil(lambda: bool(highlights.status) and not highlights.busy, timeout=10_000)
    assert highlights.status == "Highlights: 5 new · 2 not placed"
    assert quotes(reader) == [
        ("beta gamma", True),
        ("delta. Second paragraph", True),
        ("paragraph here", True),
        ("like a river", False),
        ("Not in this book", False),
    ]
    first = notes.model.rows[0]
    assert (first["body"], first["page"] > 0) == ("A thought", True)
    fractions = [a.fraction for a in notes._all[:3]]
    assert fractions == sorted(fractions) and 0 < fractions[0] < fractions[2] < 1
    assert {n for (_, n), version in server.confirmed.items() if version} == {1, 2, 3}
    if os.environ.get("SHOTS"):
        qtbot.wait(400)
        win.grabWindow().save(str(Path(os.environ["SHOTS"]) / "highlights.png"))

    notes.goTo(first["uid"])
    qtbot.waitUntil(
        lambda: reader.location.xpointer.startswith("/body/DocFragment[3]/"), timeout=10_000
    )
    here = reader.location
    assert abs(first["page"] - here.page) <= 1

    # Again: the ones without a place are offered again and nothing is doubled; an edit made
    # on the other device comes over.
    server.edit(1, note="A longer thought")
    highlights.syncNow()
    qtbot.waitUntil(lambda: not highlights.busy, timeout=10_000)
    assert highlights.status == "Highlights up to date · 2 not placed"
    assert len(quotes(reader)) == 5
    assert notes.model.rows[0]["body"] == "A longer thought"
    states = [r["books"][0]["sidecarState"] for r in server.asked()]
    assert (states[0], states[-1]) == ("new", "known")

    # Closing the book drops an answer still on its way; the server just offers it again.
    server.entries[6] = entry(
        6, text="Second", pos0=f"{TWO}/p[2]/text().0", pos1=f"{TWO}/p[2]/text().6"
    )
    highlights.syncNow()
    reader.close()
    qtbot.wait(300)
    assert highlights.status == "" and not highlights.busy and not highlights.available

    # Unasked on opening, once the switch and "Sync automatically" are on.
    sync = controller.koreaderSync
    sync.setHighlights(True)
    sync.setAuto(True)
    reader.openBook(book_id)
    qtbot.waitUntil(lambda: highlights.status.startswith("Highlights: 1 new"), timeout=10_000)
    assert ("Second", True) in quotes(reader)

    # A server without highlights says so, and it's no error.
    sync._saved.sync_server = "https://books.test/other"
    highlights.syncNow()
    qtbot.waitUntil(lambda: not highlights.busy, timeout=5000)
    assert "doesn't share highlights" in highlights.status and not highlights.statusIsError


def test_highlights_made_here_reach_the_server(qtbot, window):  # noqa: F811
    controller, win = window(("Marked", BODY))
    server = BookOrbit()
    highlights, sync = controller.highlightSync, controller.koreaderSync
    highlights._timer.setInterval(100)
    signed_in(controller, server)
    sync.setAuto(True)
    reader, book_id = open_book(qtbot, controller, "Marked")
    notes = reader.notesController
    qtbot.wait(800)

    # The switch is off: a highlight stays here.
    run(qtbot, win, SELECT_JS, lambda t: t == "selected")
    qtbot.waitUntil(lambda: notes.menu.get("kind") == "selection", timeout=5000)
    uid = notes.highlight("pink")
    qtbot.wait(300)
    assert server.asked() == []
    # As from before Avid kept both ends.
    notes.store.set_ends(uid, "", "")

    sync.setHighlights(True)
    notes.setBody(uid, "First")
    qtbot.waitUntil(lambda: highlights.status == "Highlights: 1 sent", timeout=10_000)
    [e] = server.entries.values()
    assert (e["note"], e["color"], len(e["text"])) == ("First", "purple", 40)
    assert e["pos0"].endswith("/text().0") and e["pos1"].endswith("/text().40")
    assert server.asked()[0]["books"][0]["changes"] == []  # it asks before it sends

    # Another device gets the very same place.
    with BookOrbitClient(
        sync.server, "reader", "key", transport=httpx.MockTransport(server)
    ) as other:
        offer = other.exchange("2" * 32, sync.document(reader.book.info.path), [], new=True)
    [theirs] = offer.highlights
    link = LinkStore(controller.db).links(book_id, sync.account)[uid]
    assert (theirs.start, theirs.end) == (link.start, link.end)

    # An edit just before closing the book goes without the page.
    highlights._timer.setInterval(60_000)
    notes.setBody(uid, "Last words")
    reader.close()
    qtbot.waitUntil(lambda: server.entries[1]["note"] == "Last words", timeout=5000)
    qtbot.wait(100)

    # Refused: said once, and edits don't keep asking.
    highlights._timer.setInterval(50)
    reader.openBook(book_id)
    qtbot.waitUntil(lambda: highlights.status == "Highlights up to date", timeout=10_000)
    assert len(server.entries) == 1 and notes.count == 1
    sync._saved.sync_username = "someone"
    before = len(server.requests)
    for text in ("a", "b", "c"):
        notes.setBody(uid, text)
        qtbot.wait(250)
    assert highlights.statusIsError and not sync.active
    assert len(server.requests) == before + 1


def test_deletions_go_both_ways(qtbot, window):  # noqa: F811
    controller, _ = window(extra=lambda root: make_sectioned_epub(root / "synced.epub"))
    server = BookOrbit([{**e, "datetime": f"2026-12-28 10:00:0{e['serverId']}"} for e in ENTRIES])
    highlights = controller.highlightSync
    sync = signed_in(controller, server)
    reader, _ = open_book(qtbot, controller, "Synced")
    notes = reader.notesController

    def finished() -> str:
        qtbot.waitUntil(lambda: bool(highlights.status) and not highlights.busy, timeout=10_000)
        return highlights.status

    highlights.syncNow()
    assert finished() == "Highlights: 5 new · 2 not placed"
    uids = {r["quote"]: r["uid"] for r in notes.model.rows}

    # One of these has no place in the book, and can be deleted all the same.
    notes.remove(uids["beta gamma"])
    notes.remove(uids["Not in this book"])
    highlights.syncNow()
    assert finished() == "Highlights: 2 deleted · 1 not placed"
    assert server.gone == {1, 5}
    highlights.syncNow()
    assert finished() == "Highlights up to date · 1 not placed"

    server.gone.add(2)
    highlights.syncNow()
    assert finished() == "Highlights: 1 deleted · 1 not placed"
    assert sorted(q for q, _ in quotes(reader)) == ["like a river", "paragraph here"]

    # With both switches on it needs no click; with them off nothing is said.
    highlights._timer.setInterval(100)
    before = len(server.requests)
    notes.remove(uids["paragraph here"])
    qtbot.wait(300)
    assert len(server.requests) == before
    sync.setAuto(True)
    sync.setHighlights(True)
    notes.setColor(uids["like a river"], "blue")
    qtbot.waitUntil(lambda: 3 in server.gone, timeout=10_000)
    finished()
    assert server.gone == {1, 2, 3, 5} and server.entries[4]["color"] == "blue"
