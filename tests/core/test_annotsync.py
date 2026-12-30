"""Taking a sync server's highlights into a book: nothing is lost, doubled or undone."""

import sqlite3
import time

import pytest

from avid.core.annotations import Annotation, AnnotationStore
from avid.core.annotsync.bookorbit import BookOrbitClient, Confirmation, RemoteHighlight
from avid.core.annotsync.engine import (
    Place,
    complete,
    deletions,
    delivered,
    outgoing,
    receive,
    remove,
    sent,
    undelivered,
)
from avid.core.annotsync.links import Base, LinkStore
from avid.core.db import Database
from tests.core.test_bookorbit import DEVICE, DOC, BookOrbit, client, entry

ACCOUNT = "reader@https://books.test"
P1 = "/body/DocFragment[2]/body/p[1]/text()"
PLACE = Place(
    "epubcfi(/6/4!/4/2)",
    exact=True,
    chapter="One",
    page=3,
    fraction=0.2,
    start=f"{P1}.0",
    end=f"{P1}.9",
)


@pytest.fixture
def db(tmp_path):
    db = Database(tmp_path / "avid.sqlite3")
    with db.write() as conn:
        conn.execute(
            "INSERT INTO libraries (id, name, root_path, created_at) VALUES (1, 'L', '/l', 0)"
        )
        for n in (1, 2):
            conn.execute(
                "INSERT INTO books (id, library_id, rel_path, format, size, mtime, fingerprint,"
                " title, sort_title, added_at) VALUES (?, 1, ?, 'epub', 1, 1, 'f', 'B', 'b', 0)",
                (n, f"{n}.epub"),
            )
    yield db
    db.close()


def remote(n=1, **changes) -> RemoteHighlight:
    highlight = RemoteHighlight.from_json(entry(n, **changes))
    assert highlight is not None
    return highlight


def take(db, *entries, place=PLACE, book=1):
    return receive(db, book, ACCOUNT, DOC, list(entries), [place] * len(entries))


def uid_of(db, server_id: int) -> str:
    links = LinkStore(db).links(1, ACCOUNT).values()
    return next(link.uid for link in links if link.server_id == server_id)


def test_a_new_highlight_is_saved_and_confirmed(db):
    received = take(db, remote(color="red", note="Yes", text="Two\nlines"))
    assert received.changed
    [a] = AnnotationStore(db).list(1)
    assert (a.kind, a.quote, a.body, a.color) == ("highlight", "Two lines", "Yes", "pink")
    assert (a.cfi, a.chapter, a.page, a.fraction) == (PLACE.cfi, "One", 3, 0.2)
    assert time.localtime(a.created_at)[:4] == (2026, 12, 28, 10)
    [c] = received.confirmations
    assert (c.server_id, c.version, c.applied, c.verified) == (1, 1, True, True)
    link = LinkStore(db).links(1, ACCOUNT)[a.uid]
    assert (link.datetime, link.base.server_color) == ("2026-12-28 10:00:00", "red")

    # The confirmation was lost on the way: the same again changes nothing.
    again = take(db, remote(color="red", note="Yes", text="Two\nlines"))
    assert not again.changed and again.confirmations == received.confirmations
    assert AnnotationStore(db).list(1) == [a]


def test_edits_on_either_side(db):
    store = AnnotationStore(db)
    take(db, remote(1), remote(2), remote(3))
    first, second, third = (uid_of(db, n) for n in (1, 2, 3))
    store.update(second, body="Written here", color="blue")
    store.update(third, body="Written here")
    edit = {"version": 2, "note": "Written there", "datetimeUpdated": "2026-12-28 11:00:00"}
    take(db, remote(1, **edit), remote(2, version=2), remote(3, **edit))
    one, two, three = store.get(first), store.get(second), store.get(third)
    assert one and one.body == "Written there"
    assert two and (two.body, two.color) == ("Written here", "blue")
    assert three and "Written here" in three.body and "Written there" in three.body


def test_deleted_here_stays_deleted_unless_edited_there(db):
    store = AnnotationStore(db)
    take(db, remote())
    [a] = store.list(1)
    store.delete(a.uid)
    for _ in range(2):  # with the deletion's mark, and after a note sync dropped it
        assert not take(db, remote()).changed
        assert store.list(1) == []
        store.replace(1, [])
    take(db, remote(version=2, note="Still wanted"))
    assert [x.body for x in store.list(1)] == ["Still wanted"]


def test_no_place_is_kept_and_not_confirmed(db):
    store = AnnotationStore(db)
    [c] = take(db, remote(note="Kept"), place=Place()).confirmations
    assert not c.applied
    [a] = store.list(1)
    assert (a.cfi, a.body) == ("", "Kept")
    store.update(a.uid, body="Edited meanwhile")
    [c] = take(db, remote(note="Kept")).confirmations
    assert c.applied
    [a] = store.list(1)  # placed now, and the edit stays
    assert (a.cfi, a.page, a.body) == (PLACE.cfi, 3, "Edited meanwhile")


def test_one_that_came_through_the_note_service_is_not_doubled(db):
    store = AnnotationStore(db)
    store.add(1, Annotation("blinko", cfi=PLACE.cfi, quote="Passage 1", color="green"))
    take(db, remote(note="From the Kobo"), remote(2, text="Other words"))
    assert {(a.uid == "blinko", a.color, a.body) for a in store.list(1)} == {
        (True, "green", "From the Kobo"),
        (False, "yellow", ""),
    }
    # Only its note changes there later. The colour chosen here stays, and no text is lost.
    take(db, remote(version=2, note="From the Kobo, longer"))
    kept = store.get("blinko")
    assert kept and "From the Kobo, longer" in kept.body
    assert len(store.list(1)) == 2


def test_two_computers_give_it_the_same_id(db, tmp_path):
    take(db, remote())
    other = Database(tmp_path / "other.sqlite3")
    with other.write() as conn:
        for table in ("libraries", "books"):
            for row in db.query(f"SELECT * FROM {table} WHERE id = 1"):
                marks = ", ".join("?" * len(row))
                conn.execute(f"INSERT INTO {table} VALUES ({marks})", tuple(row))
    take(other, remote())
    assert AnnotationStore(other).list(1)[0].uid == AnnotationStore(db).list(1)[0].uid
    other.close()
    take(db, remote(), book=2)  # a second copy of the file in the library
    assert len(AnnotationStore(db).list(1)) == len(AnnotationStore(db).list(2)) == 1


def test_a_place_is_not_an_edit(db):
    store = AnnotationStore(db)
    store.add(1, Annotation("blinko", cfi="epubcfi(/6/4!/4/2,/1:0,/1:9)", quote="Passage  1"))
    store.set_ends("blinko", PLACE.start, PLACE.end)
    take(db, remote(note="From the Kobo"))
    take(db, remote(version=2, note="Changed there"))
    [a] = store.list(1)  # no conflict, and it stays where it was drawn
    assert (a.uid, a.body) == ("blinko", "Changed there")
    assert a.cfi == "epubcfi(/6/4!/4/2,/1:0,/1:9)"
    # The page failing to place it one time doesn't take its place away.
    assert not take(db, remote(version=2, note="Changed there"), place=Place()).changed
    # Moved and reworded there: it moves here.
    moved = Place("epubcfi(/6/8!/4/2)", chapter="Two", page=9, fraction=0.6)
    take(db, remote(version=3, note="Changed there", text="Passage 1 and more"), place=moved)
    [a] = store.list(1)
    assert (a.cfi, a.page, a.quote) == (moved.cfi, 9, "Passage 1 and more")


def test_all_or_nothing(db):
    with pytest.raises(ValueError):
        receive(db, 1, ACCOUNT, DOC, [remote(1), remote(2)], [PLACE])
    assert AnnotationStore(db).list(1) == [] and LinkStore(db).links(1, ACCOUNT) == {}


def test_an_edit_keeps_the_positions_it_leaves_out(db):
    take(db, remote())
    links = LinkStore(db).links(1, ACCOUNT)
    [edit] = complete([remote(version=2, pos0=None, pos1=None)], links)
    assert (edit.start, edit.end) == (PLACE.start, PLACE.end)
    assert Base.parse("not json") == Base.parse("[1]") == Base()


# -- sending -------------------------------------------------------------------------------


def made_here(db, uid="mine", n=1, **changes) -> Annotation:
    fields = {
        "cfi": f"epubcfi(/6/4!/4/{2 * n})",
        "quote": f"Words {n}",
        "chapter": "One",
        "xpointer": f"/body/DocFragment[2]/body/p[{n}]/text().0",
        "xpointer_end": f"/body/DocFragment[2]/body/p[{n}]/text().7",
        "created_at": time.mktime((2026, 12, 29, 9, 0, 0, 0, 0, -1)),
    }
    return AnnotationStore(db).add(1, Annotation(uid, **{**fields, **changes}))


def sync(db, server, c: BookOrbitClient, account=ACCOUNT, device=DEVICE) -> int:
    """What the app does with a book, with every highlight having its place."""
    count = 0
    confirmed: set[int] = set()

    def get(offer) -> None:
        while True:
            remove(db, 1, account, offer.removals)
            entries = complete(offer.highlights, LinkStore(db).links(1, account))
            places = [
                Place(f"cfi:{e.start}", True, "One", 1, 0.1, start=e.start, end=e.end)
                for e in entries
            ]
            received = receive(db, 1, account, DOC, entries, places)
            c.confirm(device, DOC, received.confirmations, offer.removals)
            confirmed.update(x.server_id for x in received.confirmations if x.applied)
            if not offer.more:
                return
            offer = c.exchange(device, DOC, [])

    get(c.exchange(device, DOC, [], new=not LinkStore(db).links(1, account)))
    if undelivered(db, 1, account):
        confirmed.clear()
        get(c.exchange(device, DOC, [], new=True))
        found = deletions(db, 1, account, confirmed)
        if found:
            offer = c.exchange(device, DOC, [], keep=found.keep)
            assert offer.trashed == len(found.links)
            delivered(db, 1, account, found.links)
            get(offer)
    while changes := outgoing(db, 1, account, 50):
        offer = c.exchange(device, DOC, [o.change for o in changes])
        count += sent(db, 1, account, changes, offer.removals)
        get(offer)
    return count


def test_a_highlight_made_here_is_sent_once(db):
    server = BookOrbit()
    made_here(db, color="pink", body="A thought")
    made_here(db, "same-second", 2)
    AnnotationStore(db).add(1, Annotation("note", kind="note", cfi="x", body="On the page"))
    AnnotationStore(db).add(1, Annotation("nowhere", quote="Not placed"))
    with client(server) as c:
        assert sync(db, server, c) == 2
        assert sync(db, server, c) == 0
    first, second = server.entries.values()
    assert (first["color"], first["note"], first["text"]) == ("purple", "A thought", "Words 1")
    assert (first["drawer"], first["chapter"]) == ("lighten", "One")
    assert (first["datetime"], second["datetime"]) == ("2026-12-29 09:00:00", "2026-12-29 09:00:01")
    assert first["pos1"].endswith(".7") and second["note"] is None


def test_an_answer_that_never_comes(db):
    """The server has it, but Avid doesn't know: sending it again makes no second one."""
    server = BookOrbit()
    made_here(db)
    with client(server) as c:
        c.exchange(DEVICE, DOC, [o.change for o in outgoing(db, 1, ACCOUNT, 50)])
        AnnotationStore(db).update("mine", body="Added since")
        sync(db, server, c)
    [e] = server.entries.values()
    assert e["note"] == "Added since"


def test_edits_go_out_and_come_back(db):
    server = BookOrbit([entry(1, color="red", drawer="underscore", text="Two\nlines", note="A")])
    store = AnnotationStore(db)
    made_here(db, n=3)
    with client(server) as c:
        sync(db, server, c)
        store.update(uid_of(db, 1), body="B")
        store.update("mine", body="Mine", color="blue")
        assert sync(db, server, c) == 2
        theirs, mine = server.entries[1], server.entries[2]
        assert theirs["note"] == "B"  # and what Avid can't show is as it was
        assert [theirs[k] for k in ("color", "drawer", "text", "chapter")] == [
            "red",
            "underscore",
            "Two\nlines",
            "One",
        ]
        assert (mine["note"], mine["color"]) == ("Mine", "blue")

        store.update(uid_of(db, 1), body="", color="green")
        server.edit(2, note="Theirs")
        assert sync(db, server, c) == 1
        assert (server.entries[1]["note"], server.entries[1]["color"]) == (None, "green")
        kept = store.get("mine")  # known by its key, as the server had not named it before
        assert kept and kept.body == "Theirs" and len(store.list(1)) == 2
        assert uid_of(db, 2) == "mine"
        assert sync(db, server, c) == 0


def test_an_edit_during_the_request_goes_next(db):
    made_here(db)
    changes = outgoing(db, 1, ACCOUNT, 50)
    AnnotationStore(db).update("mine", body="Meanwhile")
    sent(db, 1, ACCOUNT, changes, ())
    [again] = outgoing(db, 1, ACCOUNT, 50)
    assert again.change.note == "Meanwhile"
    assert again.change.datetime == changes[0].change.datetime


def test_one_deleted_here_before_the_server_named_it_stays_deleted(db, tmp_path):
    """It came through the note service, and was deleted, before this server offered it."""
    take(db, remote())
    [a] = AnnotationStore(db).list(1)
    with db.write() as conn:
        conn.execute("DELETE FROM annotation_links")
    AnnotationStore(db).delete(a.uid)
    take(db, remote())
    assert AnnotationStore(db).list(1) == [] and outgoing(db, 1, ACCOUNT, 50) == []


def test_two_computers_send_the_same_highlight(db):
    """Both have it from the note service: the server gets one."""
    server = BookOrbit()
    made_here(db)
    with client(server) as c:
        other = outgoing(db, 1, "other computer", 50)
        c.exchange("1" * 32, DOC, [o.change for o in other], new=True)
        sync(db, server, c)
    assert len(server.entries) == 1 and len(AnnotationStore(db).list(1)) == 1


def test_a_large_book_goes_in_parts(db):
    server = BookOrbit()
    for n in range(1, 121):
        made_here(db, f"u{n}", n)
    with client(server) as c:
        assert sync(db, server, c) == 120
    assert len(server.entries) == 120
    assert len({e["datetime"] for e in server.entries.values()}) == 120


# -- deleting ------------------------------------------------------------------------------

OTHER = "1" * 32


def texts(db) -> list[str]:
    return sorted(a.quote for a in AnnotationStore(db).list(1))


def times(n: int) -> str:
    return f"2026-12-28 10:{n // 60:02}:{n % 60:02}"


def book_of(count: int, **kw) -> BookOrbit:
    return BookOrbit([entry(n, datetime=times(n)) for n in range(1, count + 1)], **kw)


def test_one_deleted_there_goes_here(db):
    server = book_of(2)
    with client(server) as c:
        sync(db, server, c)
        server.gone.add(1)
        sync(db, server, c)
        assert texts(db) == ["Passage 2"]
        assert (DEVICE, 1) in server.acked and server.gone == {1}
        # Taken out of the trash again, it comes back.
        server.restore(1)
        sync(db, server, c)
        assert texts(db) == ["Passage 1", "Passage 2"] and server.gone == set()


def test_one_deleted_here_goes_there(db):
    server = book_of(3)
    made_here(db, n=9)
    with client(server) as c:
        sync(db, server, c)
        AnnotationStore(db).delete(uid_of(db, 2))
        AnnotationStore(db).delete("mine")  # which the server has never named
        sync(db, server, c)
        assert server.gone == {2, 4} and texts(db) == ["Passage 1", "Passage 3"]
        before = len(server.requests)
        sync(db, server, c)
        assert len(server.requests) == before + 1  # nothing more to tell
    assert undelivered(db, 1, ACCOUNT) == []


def test_the_only_one_can_be_deleted(db):
    server = book_of(1)
    with client(server) as c:
        sync(db, server, c)
        AnnotationStore(db).delete(uid_of(db, 1))
        sync(db, server, c)
    assert server.gone == {1}


def test_an_old_database_deletes_nothing_it_does_not_know(db, tmp_path):
    """Put back from a backup, it lacks what came since, under the same device id."""
    server = book_of(2)
    with client(server) as c:
        sync(db, server, c)
        with sqlite3.connect(tmp_path / "backup.sqlite3") as copy:
            db.read().backup(copy)
        for n in (3, 4):
            server.entries[n] = entry(n, datetime=times(n))
        sync(db, server, c)
        assert len(texts(db)) == 4

        old = Database(tmp_path / "backup.sqlite3")
        AnnotationStore(old).delete(uid_of(old, 1))
        sync(old, server, c)
        assert server.gone == {1}
        assert texts(old) == ["Passage 2", "Passage 3", "Passage 4"]
        old.close()


def test_what_is_missing_without_being_deleted_stays_there(db):
    """The note service's sync drops rows for good, and says nothing about why."""
    server = book_of(3)
    store = AnnotationStore(db)
    with client(server) as c:
        sync(db, server, c)
        first, second = uid_of(db, 1), uid_of(db, 2)
        store.delete(first)
        store.replace(1, [a for a in store.list(1) if a.uid != second])
        assert len(store.list(1, deleted=True)) == 1
        sync(db, server, c)
    assert server.gone == {1}


def test_an_edit_there_beats_a_deletion_here(db):
    server = book_of(2)
    with client(server) as c:
        sync(db, server, c)
        AnnotationStore(db).delete(uid_of(db, 1))
        server.edit(1, note="Still thinking about it")
        sync(db, server, c)
        assert server.gone == set() and len(texts(db)) == 2
        AnnotationStore(db).delete(uid_of(db, 1))
        sync(db, server, c)
        assert server.gone == {1}


def test_an_edit_here_beats_a_deletion_there(db):
    server = book_of(2)
    with client(server) as c:
        sync(db, server, c)
        uid = uid_of(db, 1)
        AnnotationStore(db).update(uid, body="But I wrote this")
        server.gone.add(1)
        assert sync(db, server, c) == 1
        assert sync(db, server, c) == 0
    kept = AnnotationStore(db).get(uid)
    assert kept and kept.body == "But I wrote this" and len(texts(db)) == 2
    assert server.entries[3]["note"] == "But I wrote this" and server.gone == {1}


def test_an_edit_that_meets_the_deletion_in_the_answer(db):
    """Deleted there between Avid's asking and its sending."""
    server = book_of(1)
    with client(server) as c:
        sync(db, server, c)
        uid = uid_of(db, 1)
        AnnotationStore(db).update(uid, body="Last words")
        server.gone.add(1)
        changes = outgoing(db, 1, ACCOUNT, 50)
        offer = c.exchange(DEVICE, DOC, [o.change for o in changes])
        assert sent(db, 1, ACCOUNT, changes, offer.removals) == 0
        sync(db, server, c)
    assert [a.body for a in AnnotationStore(db).list(1)] == ["Last words"]
    assert server.entries[2]["note"] == "Last words"


def test_another_computer_with_the_same_notes_does_not_bring_it_back(db, tmp_path):
    other = tmp_path / "other.sqlite3"
    server = BookOrbit()
    made_here(db)
    with sqlite3.connect(other) as copy:
        db.read().backup(copy)
    with client(server) as c:
        sync(db, server, c)
        AnnotationStore(db).delete("mine")
        sync(db, server, c)
        assert server.gone == {1}
        second = Database(other)
        sync(second, server, c, device=OTHER)
        assert texts(second) == [] and len(server.entries) == 1
        second.close()


def test_the_two_steps_cut_short(db):
    """However far a deletion got, the next sync finishes it and deletes nothing else."""
    server = book_of(3)
    with client(server) as c:
        sync(db, server, c)
        AnnotationStore(db).delete(uid_of(db, 2))
        c.exchange(DEVICE, DOC, [], new=True)  # and then nothing was confirmed
        sync(db, server, c)
        assert server.gone == {2}

        AnnotationStore(db).delete(uid_of(db, 3))
        c.exchange(DEVICE, DOC, [], new=True)
        links = LinkStore(db).links(1, ACCOUNT).values()
        kept = [(x.key, x.datetime) for x in links if x.server_id != 3]
        c.confirm(DEVICE, DOC, [Confirmation(3, 1, True, True, "", "")])
        assert c.exchange(DEVICE, DOC, [], keep=kept).trashed == 1  # the answer is lost
        sync(db, server, c)
    assert server.gone == {2, 3} and undelivered(db, 1, ACCOUNT) == []
    assert texts(db) == ["Passage 1"]


def test_deleting_in_a_large_book(db):
    server = book_of(230, per_request=100)
    with client(server) as c:
        sync(db, server, c)
        for n in (7, 150, 229):
            AnnotationStore(db).delete(uid_of(db, n))
        sync(db, server, c)
    assert server.gone == {7, 150, 229} and len(texts(db)) == 227


def test_no_list_is_better_than_a_doubtful_one(db):
    server = book_of(2)
    with client(server) as c:
        sync(db, server, c)
    AnnotationStore(db).delete(uid_of(db, 1))
    with db.write() as conn:
        conn.execute("UPDATE annotation_links SET datetime = '' WHERE server_id = 2")
    assert deletions(db, 1, ACCOUNT, {1, 2}) is None
