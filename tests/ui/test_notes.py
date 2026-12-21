"""Highlights, notes and note sync in the reader (M8), without the web page."""

import json

import httpx
import pytest

from avid.core.covers import CoverCache
from avid.core.db import Database
from avid.core.notesync.document import parse
from avid.ui.controller import AppController
from tests.core import books
from tests.core.test_notesync import Blinko
from tests.ui.test_reader import book_id, relocate, sent


@pytest.fixture
def blinko():
    return Blinko()


@pytest.fixture
def app(qapp, qtbot, tmp_path, blinko):
    root = tmp_path / "Books"
    books.make_epub(root / "a.epub", title="Dune", identifier="urn:dune")
    db = Database(tmp_path / "avid.sqlite3")
    ctl = AppController(
        db,
        CoverCache(tmp_path / "covers"),
        watch=False,
        notes_transport=httpx.MockTransport(blinko),
    )
    with qtbot.waitSignal(ctl.scanFinished, timeout=10_000):
        ctl.addLibrary(str(root), "", "folders", "epub", False)
    yield ctl
    ctl.shutdown()
    db.close()


def open_dune(app, page: int = 42):
    reader = app.reader
    reader.openBook(book_id(app, "epub"))
    reader.bridge.ready()
    reader.bridge.opened(json.dumps({"toc": []}))
    relocate(reader, page, f"epubcfi(/6/8!/4,/2/1:0,/4/1:{page})")
    return reader, reader.notesController


def select(reader, text: str, cfi: str) -> None:
    reader.bridge.selected(
        json.dumps({"cfi": cfi, "text": text, "x": 300, "y": 400, "width": 200, "height": 24})
    )


def rows(notes) -> list[dict]:
    return notes.model.rows


def test_highlighting_a_selection_draws_it_and_lists_it(app):
    reader, notes = open_dune(app)
    log = sent(reader)
    select(reader, "Fear is the mind-killer.", "epubcfi(/6/8!/4/2,/1:0,/1:24)")
    assert notes.menu["kind"] == "selection" and notes.menu["text"] == "Fear is the mind-killer."

    uid = notes.highlight("green")
    assert notes.menu == {}  # the menu closes
    assert ("clearSelection", {}) in log
    drawn = [args for name, args in log if name == "annotations"][-1]
    assert drawn == {"items": [{"cfi": "epubcfi(/6/8!/4/2,/1:0,/1:24)", "color": "green"}]}
    (row,) = rows(notes)
    assert (row["uid"], row["kind"], row["color"], row["page"]) == (uid, "highlight", "green", 42)
    assert row["section"] == "Chapter 4"

    # Clicking the highlight opens the menu on it; a colour recolours, Delete removes.
    reader.bridge.annotationClicked(json.dumps({"cfi": "epubcfi(/6/8!/4/2,/1:0,/1:24)", "x": 1}))
    assert (notes.menu["kind"], notes.menu["uid"], notes.menu["color"]) == (
        "highlight",
        uid,
        "green",
    )
    notes.highlight("pink")
    assert rows(notes)[0]["color"] == "pink"
    reader.bridge.annotationClicked(json.dumps({"cfi": "epubcfi(/6/8!/4/2,/1:0,/1:24)"}))
    notes.removeMenu()
    assert rows(notes) == []


def test_notes_on_a_page_and_on_a_highlight(app, qtbot):
    reader, notes = open_dune(app)
    first = notes.addNote("  A note on page 42.  ")
    assert rows(notes)[0]["body"] == "A note on page 42." and rows(notes)[0]["kind"] == "note"

    relocate(reader, 57, "epubcfi(/6/10!/4,/2/1:0,/4/1:3)")
    select(reader, "the spice", "epubcfi(/6/10!/4/2,/1:0,/1:9)")
    with qtbot.waitSignal(notes.editRequested) as opened:
        notes.noteOnMenu()
    assert notes.open  # the sidebar opens on the new highlight's note
    second = opened.args[0]
    notes.setBody(second, "Melange.")
    assert [(r["uid"], r["page"], r["body"]) for r in rows(notes)] == [
        (first, 42, "A note on page 42."),
        (second, 57, "Melange."),
    ]
    assert [r["section"] for r in rows(notes)] == ["Chapter 4", "Chapter 5"]

    notes.setFilter("highlight")
    assert [r["uid"] for r in rows(notes)] == [second]
    notes.setFilter("all")
    notes.setQuery("page 42")
    assert [r["uid"] for r in rows(notes)] == [first]
    notes.setQuery("")

    notes.setBody(first, "")  # an emptied note is a deleted note
    assert [r["uid"] for r in rows(notes)] == [second]
    assert notes.count == 1 and notes.highlightCount == 1


def connect(app, qtbot, token="tok"):
    sync = app.noteSync
    sync.connectService("blinko", "notes.example.com", token)
    qtbot.waitUntil(lambda: not sync.busy, timeout=5000)
    return sync


def synced(qtbot, notes):
    qtbot.waitUntil(lambda: notes.syncState in ("ok", "error", "offline"), timeout=5000)
    assert notes.syncState == "ok", notes.syncText


def test_connecting_checks_the_token(app, qtbot):
    sync = connect(app, qtbot, token="wrong")
    assert not sync.connected and sync.statusIsError
    assert "token" in sync.status
    sync = connect(app, qtbot)
    assert sync.connected and sync.server == "https://notes.example.com"
    assert sync.serviceLabel == "Blinko"


def test_notes_sync_both_ways_through_blinko(app, qtbot, blinko):
    connect(app, qtbot)
    reader, notes = open_dune(app)
    synced(qtbot, notes)
    assert blinko.notes == {}  # nothing to send yet: no empty note is made

    select(reader, "Fear is the mind-killer.", "epubcfi(/6/8!/4/2,/1:0,/1:24)")
    uid = notes.highlight("yellow")
    notes.syncNow()
    synced(qtbot, notes)
    (note,) = blinko.notes.values()
    assert note["content"].startswith("# Dune")
    assert "> Fear is the mind-killer." in note["content"]
    assert "Synced with Blinko" in notes.syncText

    # Edited in Blinko: the note comes back, and a note added there arrives too.
    note["content"] = (
        note["content"]
        .replace("> Fear is the mind-killer.\n", "> Fear is the mind-killer.\n\nThe litany.\n")
        .replace("<!-- avid:book", "## Later\nWritten in Blinko.\n\n<!-- avid:book")
    )
    notes.syncNow()
    synced(qtbot, notes)
    bodies = {r["uid"]: r["body"] for r in rows(notes)}
    assert bodies[uid] == "The litany."
    assert "Written in Blinko." in bodies.values()
    # …and the server's note now carries a marker for it, so it keeps its identity.
    assert len(parse(note["content"]).annotations) == 2
    assert note["content"].count("<!-- avid {") == 2

    # Deleted here: gone there after the next sync.
    notes.remove(uid)
    notes.syncNow()
    synced(qtbot, notes)
    assert "mind-killer" not in note["content"]
    assert len(blinko.notes) == 1  # still one note for the book


def test_a_new_device_finds_the_book_s_note(app, qtbot, blinko, tmp_path):
    connect(app, qtbot)
    reader, notes = open_dune(app)
    notes.addNote("From the first device.")
    notes.syncNow()
    synced(qtbot, notes)
    assert notes.store.link(reader.bookId) is not None
    notes.store.clear_link(reader.bookId)  # as on a new device or after a reinstall
    notes.addNote("From the second.")
    notes.syncNow()
    synced(qtbot, notes)
    (note,) = blinko.notes.values()
    assert "From the first device." in note["content"] and "From the second." in note["content"]


def test_offline_keeps_notes_and_says_so(app, qtbot, blinko):
    connect(app, qtbot)
    _reader, notes = open_dune(app)
    synced(qtbot, notes)

    def down(request):
        raise httpx.ConnectError("refused", request=request)

    app.noteSync.transport = httpx.MockTransport(down)
    notes.addNote("Written offline.")
    notes.syncNow()
    qtbot.waitUntil(lambda: notes.syncState == "offline", timeout=5000)
    assert "will sync later" in notes.syncText
    assert [r["body"] for r in rows(notes)] == ["Written offline."]
    app.noteSync.transport = httpx.MockTransport(blinko)
    notes.syncNow()
    synced(qtbot, notes)
    assert "Written offline." in next(iter(blinko.notes.values()))["content"]
