"""Highlights, notes and note sync in the reader (M8), without the web page."""

import json
import threading
import time

import httpx
import pytest
from PySide6.QtCore import QUrl

from avid.core.covers import CoverCache
from avid.core.db import Database
from avid.core.notesync.document import parse
from avid.core.notesync.export import notes_file_name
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
    with qtbot.waitSignal(ctl.scans.finished, timeout=10_000):
        ctl.libraries.add(str(root), "", "folders", "epub", False)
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


def test_quitting_waits_for_a_note_just_written(app, qtbot, blinko):
    connect(app, qtbot)
    reader, notes = open_dune(app)
    synced(qtbot, notes)
    book = reader.bookId

    def slow(request):
        time.sleep(0.1)
        return blinko(request)

    app.noteSync.transport = httpx.MockTransport(slow)
    notes.addNote("Written just before closing.")
    app.shutdown()
    (note,) = blinko.notes.values()
    assert "Written just before closing." in note["content"]
    # …and it is recorded here, so the next launch merges from it.
    link = notes.store.link(book)
    assert link is not None and link.base == note["content"]


def test_quitting_gives_up_on_a_stuck_server(app, qtbot, blinko):
    connect(app, qtbot)
    _reader, notes = open_dune(app)
    synced(qtbot, notes)
    stuck = threading.Event()

    def hang(request):
        stuck.wait(10)
        return blinko(request)

    app.noteSync.transport = httpx.MockTransport(hang)
    notes.addNote("Waiting.")
    notes.flush()
    start = time.monotonic()
    assert not app.noteSync.wait(200)
    assert time.monotonic() - start < 2
    stuck.set()
    assert app.noteSync.wait(5000)


def test_h_and_n_use_the_last_colour(app):
    reader, notes = open_dune(app)

    def press(key):
        reader.bridge.key(key)

    press("h")  # nothing selected: nothing happens
    assert notes.count == 0
    select(reader, "One.", "epubcfi(/6/8!/4/2,/1:0,/1:4)")
    press("h")
    assert rows(notes)[-1]["color"] == "yellow"
    select(reader, "Two.", "epubcfi(/6/8!/4/4,/1:0,/1:4)")
    notes.highlight("pink")
    select(reader, "Three.", "epubcfi(/6/8!/4/6,/1:0,/1:4)")
    edited: list[str] = []
    notes.editRequested.connect(edited.append)
    press("n")
    (uid,) = edited
    assert notes.open and notes.menu == {}
    assert rows(notes)[notes.indexOf(uid)]["color"] == "pink"
    assert app.db.get_setting("reader.notes.color") == "pink"


def test_going_to_an_entry_asks_for_a_flash(app):
    reader, notes = open_dune(app)
    uid = notes.addNote("Here.")
    log = sent(reader)
    notes.goTo(uid)
    ((name, args),) = log
    assert name == "goTo" and args == {"target": reader.location.here, "flash": True}


def test_the_library_counts_notes_and_opens_them(app):
    reader, notes = open_dune(app)
    select(reader, "One.", "epubcfi(/6/8!/4/2,/1:0,/1:4)")
    notes.highlight("green")
    notes.addNote("A note.")
    gone = notes.addNote("Deleted again.")
    notes.remove(gone)
    book = reader.bookId
    reader.close()
    (row,) = app.browser.books.rows
    assert (row["highlights"], row["notes"]) == (1, 1)
    notes.setOpen(False)
    assert app.reader.openNotes(book)
    assert reader.active and notes.open


def test_exporting_notes(app, tmp_path):
    reader, notes = open_dune(app)
    select(reader, "Fear is the mind-killer.", "epubcfi(/6/8!/4/2,/1:0,/1:24)")
    uid = notes.highlight("green")
    notes.setBody(uid, "The litany.")
    notes.addNote("A page note.")
    book = reader.bookId

    assert app.exporter.notesFile(book).fileName() == "Dune - Notes.md"
    full = tmp_path / "out" / "dune notes.md"
    assert "could not be saved" in app.exporter.exportNotes(
        book, str(full), False
    )  # no such folder
    full.parent.mkdir()
    assert app.exporter.exportNotes(book, QUrl.fromLocalFile(str(full)).toString(), False) == ""
    parsed = parse(full.read_text())
    assert [a.body for a in parsed.annotations] == ["The litany.", "A page note."]
    assert parsed.key is not None and parsed.key.identifier == "urn:dune" and parsed.key.md5

    plain = tmp_path / "out" / "dune.txt"
    assert app.exporter.exportNotes(book, str(plain), True) == ""
    text = plain.read_text()
    assert "> Fear is the mind-killer.\n\nThe litany.\n\n## " in text
    assert "<!--" not in text and "#avid" not in text and "\n\n\n" not in text


def test_export_file_names_are_safe():
    assert notes_file_name("AC/DC: Live?") == "AC DC Live - Notes.md"
    assert notes_file_name("...") == "Book - Notes.md"


def test_a_note_in_the_bin_stays_there_until_an_edit(app, qtbot, blinko):
    connect(app, qtbot)
    reader, notes = open_dune(app)
    notes.addNote("First.")
    notes.syncNow()
    synced(qtbot, notes)
    (old,) = blinko.notes.values()
    old["isRecycle"] = True

    # Syncing and opening the book again bring nothing back…
    notes.syncNow()
    synced(qtbot, notes)
    reader.close()
    reader, notes = open_dune(app)
    synced(qtbot, notes)
    assert len(blinko.notes) == 1 and old["isRecycle"]
    assert [r["body"] for r in rows(notes)] == ["First."]  # and lose nothing here

    # …an edit makes a fresh note with everything in it.
    notes.addNote("Second.")
    notes.syncNow()
    synced(qtbot, notes)
    fresh = [n for n in blinko.notes.values() if not n.get("isRecycle")]
    assert len(blinko.notes) == 2 and len(fresh) == 1
    assert "First." in fresh[0]["content"] and "Second." in fresh[0]["content"]
    assert "Second." not in old["content"]


def test_after_the_bin_another_device_s_fresh_note_is_taken_up(app, qtbot, blinko):
    connect(app, qtbot)
    reader, notes = open_dune(app)
    notes.addNote("First.")
    notes.syncNow()
    synced(qtbot, notes)
    (old,) = blinko.notes.values()
    old["isRecycle"] = True
    fresh = old["content"].replace("First.", "First, edited elsewhere.")
    blinko.notes[7] = {"id": 7, "isRecycle": False, "isArchived": False, "content": fresh}
    notes.syncNow()
    synced(qtbot, notes)
    link = notes.store.link(reader.bookId)
    assert link is not None and link.remote_id == "7" and len(blinko.notes) == 2
    assert "edited elsewhere" in rows(notes)[0]["body"]


def during_the_next_sync(app, blinko, edit):
    """Run `edit` on the GUI thread's side of a sync: after it read this device's notes
    and before its result is stored."""
    asked, go = threading.Event(), threading.Event()

    def slow(request):
        asked.set()
        go.wait(10)
        return blinko(request)

    app.noteSync.transport = httpx.MockTransport(slow)
    app.reader.notesController.syncNow()
    assert asked.wait(5)
    edit()
    app.noteSync.transport = httpx.MockTransport(blinko)
    go.set()
    assert app.noteSync.wait(10_000)


def test_edits_made_during_a_sync_are_kept_and_sent(app, qtbot, blinko):
    connect(app, qtbot)
    _reader, notes = open_dune(app)
    edited, removed = notes.addNote("First."), notes.addNote("Second.")
    notes.syncNow()
    synced(qtbot, notes)
    (note,) = blinko.notes.values()

    def edit():
        notes.setBody(edited, "First, edited.")
        notes.remove(removed)
        notes.addNote("Third.")

    during_the_next_sync(app, blinko, edit)
    assert sorted(r["body"] for r in rows(notes)) == ["First, edited.", "Third."]
    assert sorted(a.body for a in parse(note["content"]).annotations) == [
        "First, edited.",
        "Third.",
    ]


def test_a_server_edit_survives_an_edit_made_here_during_the_sync(app, qtbot, blinko):
    connect(app, qtbot)
    _reader, notes = open_dune(app)
    uid = notes.addNote("First.")
    notes.syncNow()
    synced(qtbot, notes)
    (note,) = blinko.notes.values()
    note["content"] = note["content"].replace("First.", "Changed on the server.")
    during_the_next_sync(app, blinko, lambda: notes.setBody(uid, "Changed here."))
    (row,) = rows(notes)
    for text in (row["body"], note["content"]):
        assert "Changed here." in text and "Changed on the server." in text


def test_nothing_syncs_unasked_with_sync_automatically_off(app, qtbot, blinko, monkeypatch):
    sync = connect(app, qtbot)
    asked = []
    monkeypatch.setattr(sync, "sync", lambda book, on_done=None: asked.append(book.id))
    reader, notes = open_dune(app)
    assert len(asked) == 1  # on: opening a book syncs it
    notes.setOpen(True)
    assert len(asked) == 2  # and so does opening the sidebar
    notes.addNote("Waiting to go out.")
    assert notes._sync_timer.isActive()

    sync.setAuto(False)
    notes.flush()  # an edit made before the switch was turned off stays here too
    notes.setOpen(False)
    notes.setOpen(True)
    notes.addNote("Another.")
    assert not notes._sync_timer.isActive()
    reader.close()
    reader, notes = open_dune(app)
    assert len(asked) == 2

    notes.syncNow()  # the sidebar's button
    assert len(asked) == 3
