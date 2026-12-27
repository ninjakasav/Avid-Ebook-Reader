"""The rules of a note sync, with a service that is a dictionary."""

import pytest

from avid.core.annotations import Annotation, NoteLink
from avid.core.libraries import BookInfo
from avid.core.notesync.base import NoteService, RemoteNote
from avid.core.notesync.document import parse
from avid.core.notesync.engine import SyncResult, reconcile, store_result, sync_note
from tests.core.test_notesync import ann, store  # noqa: F401


class Shelf(NoteService):
    name = label = "shelf"

    def __init__(self) -> None:
        self.notes: dict[str, RemoteNote] = {}
        self.puts = 0

    def check(self) -> None:
        pass

    def find(self, key):
        found = (n for n in self.notes.values() if key.md5 in n.content and not n.trashed)
        return next(found, None)

    def get(self, remote_id):
        return self.notes.get(remote_id)

    def put(self, remote_id, content, key):
        self.puts += 1
        note = RemoteNote(remote_id or f"n{self.puts}", content, f"t{self.puts}")
        self.notes[note.id] = note
        return note


@pytest.fixture
def book(tmp_path):
    path = tmp_path / "dune.epub"
    path.write_bytes(b"the book")
    return BookInfo(1, str(path), "Dune", "Frank Herbert", "urn:dune")


def link_of(result: SyncResult) -> NoteLink:
    assert result.note is not None
    return NoteLink(1, "shelf", result.note.id, result.note.updated_at, result.base, 0.0)


def bodies(annotations: list[Annotation]) -> list[str]:
    return sorted(a.body for a in annotations)


def test_a_book_without_notes_gets_no_note(book):
    shelf = Shelf()
    result = sync_note(shelf, book, [], None, "avid/books")
    assert result.unlink and shelf.notes == {}


def test_nothing_is_written_when_nothing_changed(book):
    shelf = Shelf()
    first = sync_note(shelf, book, [ann("a", "One.")], None, "avid/books")
    again = sync_note(shelf, book, [ann("a", "One.")], link_of(first), "avid/books")
    assert shelf.puts == 1 and not again.changed_local and again.base == first.base


@pytest.mark.parametrize("how", ["binned", "deleted"])
def test_a_note_gone_from_the_server_comes_back_only_with_an_edit(book, how):
    shelf = Shelf()
    link = link_of(sync_note(shelf, book, [ann("a", "One.")], None, ""))
    old = shelf.notes.pop(link.remote_id)
    if how == "binned":
        shelf.notes[old.id] = RemoteNote(old.id, old.content, trashed=True)

    left = sync_note(shelf, book, [ann("a", "One.")], link, "")
    assert left.note is None and not left.unlink and shelf.puts == 1
    assert bodies(left.annotations) == ["One."]  # and nothing is lost here

    fresh = sync_note(shelf, book, [ann("a", "One."), ann("b", "Two.")], link, "")
    assert fresh.note is not None and fresh.note.id != old.id
    assert bodies(parse(fresh.note.content).annotations) == ["One.", "Two."]


def test_another_device_s_fresh_note_replaces_a_binned_one(book):
    shelf = Shelf()
    link = link_of(sync_note(shelf, book, [ann("a", "One.")], None, ""))
    old = shelf.notes[link.remote_id]
    shelf.notes[old.id] = RemoteNote(old.id, old.content, trashed=True)
    shelf.notes["other"] = RemoteNote("other", old.content.replace("One.", "Elsewhere."))
    result = sync_note(shelf, book, [ann("a", "One.")], link, "")
    assert result.note is not None and result.note.id == "other"
    assert "Elsewhere." in result.annotations[0].body


def test_reconcile_without_edits_takes_the_result():
    snapshot = [ann("a", "One."), ann("gone", "Two.", deleted=True)]
    result = [ann("a", "One, edited there."), ann("new", "Three.")]
    assert bodies(reconcile(snapshot, snapshot, result)) == ["One, edited there.", "Three."]


def test_reconcile_keeps_what_was_done_here_meanwhile():
    snapshot = [ann("a", "One."), ann("b", "Two."), ann("c", "Three.")]
    removed = ann("b", "Two.", deleted=True)
    current = [ann("a", "One, edited here."), removed, ann("c", "Three."), ann("d", "Four.")]
    result = [ann("a", "One."), ann("b", "Two.")]  # c was deleted on the server
    final = reconcile(snapshot, current, result)
    assert removed in final  # still to be deleted on the server
    assert bodies([a for a in final if not a.deleted]) == ["Four.", "One, edited here."]


def test_reconcile_keeps_both_texts_when_the_server_s_changed_too():
    snapshot = [ann("a", "One."), ann("b", "Two.")]
    current = [ann("a", "Here.", updated_at=200.0), ann("b", "Two.", deleted=True)]
    result = [ann("a", "There."), ann("b", "Two, edited there.")]
    a, b = sorted(reconcile(snapshot, current, result), key=lambda x: x.uid)
    assert "Here." in a.body and "There." in a.body
    assert b.body == "Two, edited there." and not b.deleted  # an edit beats a deletion


def test_store_result_says_when_another_sync_is_due(store, book):  # noqa: F811
    shelf = Shelf()
    store.add(1, ann("a", "One."))
    snapshot = store.list(1, deleted=True)
    result = sync_note(shelf, book, snapshot, None, "")
    assert not store_result(store, 1, "shelf", snapshot, result)
    link = store.link(1)
    assert link is not None and link.base == shelf.notes[link.remote_id].content

    store.update("a", body="One, edited.")
    assert store_result(store, 1, "shelf", snapshot, result)
    assert bodies(store.list(1)) == ["One, edited."]
