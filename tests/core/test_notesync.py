"""Highlights and notes (M8): the store, the per-book note document, the merge and Blinko."""

import json

import httpx
import pytest

from avid.core.annotations import Annotation, AnnotationStore, sort_key
from avid.core.db import Database
from avid.core.notesync import NoteSyncError, create
from avid.core.notesync.blinko import BlinkoService, normalize_server
from avid.core.notesync.document import BookKey, parse, render
from avid.core.notesync.merge import CONFLICT_NOTE, merge

KEY = BookKey("2c3e0f1d2c3e0f1d2c3e0f1d2c3e0f1d", "urn:isbn:9780441172719")


def ann(uid, body="", quote="", **kw):
    kw.setdefault("kind", "highlight" if quote else "note")
    kw.setdefault("cfi", f"epubcfi(/6/4!/4/2/{len(uid)},/1:0,/1:5)")
    kw.setdefault("created_at", 100.0)
    return Annotation(uid=uid, body=body, quote=quote, **kw)


# -- the store -----------------------------------------------------------------------------


@pytest.fixture
def store(tmp_path):
    db = Database(tmp_path / "avid.sqlite3")
    with db.write() as conn:
        conn.execute(
            "INSERT INTO libraries (id, name, root_path, status, created_at)"
            " VALUES (1, 'Books', '/books', 'ready', 0)"
        )
        conn.execute(
            "INSERT INTO books (id, library_id, rel_path, format, size, mtime, fingerprint,"
            " title, sort_title, added_at) VALUES (1, 1, 'a.epub', 'epub', 1, 0, 'f', 'A',"
            " 'a', 0)"
        )
    yield AnnotationStore(db)
    db.close()


def test_store_adds_updates_and_marks_deletions(store):
    store.add(1, ann("a", quote="Fear is the mind-killer.", fraction=0.5))
    store.add(1, ann("b", body="A note", fraction=0.2))
    assert [a.uid for a in store.list(1)] == ["b", "a"]  # book order
    assert store.counts(1) == {"highlight": 1, "note": 1}

    before = store.get("a")
    assert before is not None
    changed = store.update("a", body="Breathing.", color="green")
    assert changed is not None and changed.updated_at >= before.updated_at
    assert store.get("a").body == "Breathing."  # type: ignore[union-attr]

    store.delete("b")
    assert [a.uid for a in store.list(1)] == ["a"]
    assert [a.uid for a in store.list(1, deleted=True) if a.deleted] == ["b"]

    store.replace(1, [store.get("a")])  # type: ignore[list-item]
    assert store.get("b") is None  # the deleted mark went with the sync

    store.set_link(1, "blinko", "42", "2026-12-21T10:00:00Z", "base")
    link = store.link(1)
    assert link is not None and (link.remote_id, link.base) == ("42", "base")
    store.clear_links("blinko")
    assert store.link(1) is None


# -- the document --------------------------------------------------------------------------


def test_document_round_trips():
    entries = [
        ann(
            "a1",
            quote="I must not fear.\nFear is the mind-killer.",
            body="The litany -- as breath.",
            color="green",
            chapter="The Desert Planet",
            page=42,
            fraction=0.1,
            xpointer="/body/DocFragment[3]/body/p[2]/text().0",
        ),
        ann("b2", body="On its own, at this page.\n\n- a list", chapter="Two", page=57),
        ann("c3", body="No place in the book.", cfi=""),
    ]
    text = render("Dune", "Frank Herbert", entries, KEY)
    assert text.startswith("# Dune · Frank Herbert\n#avid/books\n")
    assert "## The Desert Planet · p. 42\n> I must not fear.\n> Fear is the mind-killer." in text
    assert "## Notes\nNo place in the book." in text
    markers = [line[4:-3] for line in text.splitlines() if line.startswith("<!--")]
    assert markers and all("--" not in m for m in markers)  # comments stay comments

    parsed = parse(text)
    assert parsed.key == KEY
    in_book_order = sorted(entries, key=sort_key)
    assert [a.content() for a in parsed.annotations] == [a.content() for a in in_book_order]
    first = next(a for a in parsed.annotations if a.uid == "a1")
    assert (first.page, first.chapter, first.xpointer) == (
        42,
        "The Desert Planet",
        entries[0].xpointer,
    )
    assert render("Dune", "Frank Herbert", parsed.annotations, KEY) == text


def test_document_takes_back_edits_made_on_the_server():
    text = render("Dune", "", [ann("a1", quote="Fear.", body="Old note", page=3)], KEY)
    edited = text.replace("Old note", "New note,\non two lines").replace(
        "<!-- avid:book", "## A thought\nAdded in Blinko.\n\n<!-- avid:book"
    )
    parsed = parse(edited)
    assert parsed.annotations[0].body == "New note,\non two lines"
    added = parsed.annotations[1]
    assert (added.kind, added.body, added.cfi) == ("note", "Added in Blinko.", "")
    assert parse(edited).annotations[1].uid == added.uid  # stable until it gets a marker


def test_document_survives_a_marker_with_no_text():
    text = render("Dune", "", [ann("a1", body="Gone")], KEY).replace("Gone\n", "")
    parsed = parse(text)
    assert [(a.uid, a.body) for a in parsed.annotations] == [("a1", "")]


@pytest.mark.parametrize("bad", ['"x"', "[1]", "{}", "NaN", "Infinity", "1e999", "null", "true"])
def test_document_survives_damaged_numbers(bad):
    entry = ann("a1", quote="Fear.", body="Kept", page=3, fraction=0.5)
    text = render("Dune", "", [entry, ann("b2", body="Other", page=4, fraction=0.9)], KEY)
    for field, value in (("p", "3"), ("f", "0.5"), ("t", "100.0"), ("m", "100.0")):
        damaged = text.replace(f'"{field}":{value}', f'"{field}":{bad}', 1)
        assert damaged != text
        parsed = parse(damaged)
        assert [a.uid for a in parsed.annotations] == ["a1", "b2"]
        assert parsed.annotations[0].body == "Kept"
        render("Dune", "", parsed.annotations, KEY)


def test_a_damaged_marker_does_not_lose_the_place():
    local = [ann("a1", quote="Fear.", body="Old", page=3, fraction=0.5)]
    text = render("Dune", "", local, KEY)
    edited = text.replace("Old", "New").replace('"p":3', '"p":"x"').replace('"f":0.5', '"f":"x"')
    (merged,) = merge(local, set(), parse(edited).annotations, local).annotations
    assert (merged.body, merged.page, merged.fraction) == ("New", 3, 0.5)


# -- the merge -----------------------------------------------------------------------------


def test_merge_takes_one_sided_changes():
    base = [ann("a", body="one"), ann("b", body="two"), ann("c", body="three")]
    local = [ann("a", body="one, edited here"), ann("b", body="two"), ann("n", body="new here")]
    remote = [
        ann("a", body="one"),
        ann("b", body="two, edited there"),
        ann("c", body="three"),
        ann("r", body="new there"),
    ]
    result = merge(local, {"c"}, remote, base)
    bodies = {a.uid: a.body for a in result.annotations}
    assert bodies == {
        "a": "one, edited here",
        "b": "two, edited there",
        "n": "new here",
        "r": "new there",
    }  # c: deleted here, untouched there
    assert result.changed_local and result.changed_remote


def test_merge_keeps_both_texts_when_both_sides_edited():
    base = [ann("a", body="draft")]
    local = [ann("a", body="mine", updated_at=200.0)]
    remote = [ann("a", body="theirs", updated_at=300.0)]
    (merged,) = merge(local, set(), remote, base).annotations
    assert merged.body == f"theirs\n\n{CONFLICT_NOTE}\nmine"


def test_merge_keeps_an_edit_over_a_deletion():
    base = [ann("a", body="draft"), ann("b", body="draft")]
    local = [ann("a", body="edited here")]  # b deleted here
    remote = [ann("b", body="edited there")]  # a deleted there
    result = merge(local, {"b"}, remote, base)
    assert {a.uid: a.body for a in result.annotations} == {"a": "edited here", "b": "edited there"}


def test_merge_of_identical_sides_changes_nothing():
    same = [ann("a", body="x"), ann("b", quote="y")]
    result = merge(same, set(), same, [])
    assert not result.changed_local and not result.changed_remote


# -- Blinko --------------------------------------------------------------------------------


class Blinko:
    """A Blinko double: notes, the token, and the request log."""

    def __init__(self, token: str = "tok") -> None:
        self.token = token
        self.notes: dict[int, dict] = {}
        self.requests: list[tuple[str, dict]] = []
        self.upsert_answers_null = False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content or b"{}")
        path = request.url.path
        self.requests.append((path, body))
        if request.headers.get("authorization") != f"Bearer {self.token}":
            return httpx.Response(401, json={"message": "UNAUTHORIZED"})
        if path == "/api/v1/note/list":
            found = [
                n
                for n in sorted(self.notes.values(), key=lambda n: -n["id"])
                if body.get("searchText", "") in n["content"] and not n["isRecycle"]
            ]
            return httpx.Response(200, json=found[: body.get("size", 30)])
        if path == "/api/v1/note/detail":
            note = self.notes.get(body["id"])
            return httpx.Response(200, json=note) if note else httpx.Response(404, json={})
        if path == "/api/v1/note/upsert":
            note_id = body.get("id") or max(self.notes, default=0) + 1
            note = self.notes.setdefault(
                note_id, {"id": note_id, "isRecycle": False, "isArchived": False}
            )
            note.update(
                content=body["content"],
                type=body["type"],
                metadata=body.get("metadata"),
                updatedAt=f"t{len(self.requests)}",
            )
            return httpx.Response(200, json=None if self.upsert_answers_null else note)
        return httpx.Response(404, json={})


def service(server: Blinko, token: str = "tok") -> BlinkoService:
    return BlinkoService("https://notes.example.com/", token, transport=httpx.MockTransport(server))


def test_blinko_creates_finds_and_updates_the_book_note():
    server = Blinko()
    with service(server) as blinko:
        blinko.check()
        assert blinko.find(KEY) is None
        content = render("Dune", "", [ann("a", body="hi")], KEY)
        created = blinko.put(None, content, KEY)
        assert server.notes[int(created.id)]["type"] == 1  # a note, not a "blinko"
        assert server.notes[int(created.id)]["metadata"] == {
            "avid": {"md5": KEY.md5, "id": KEY.identifier}
        }
        assert blinko.find(KEY) == created
        updated = blinko.put(created.id, content.replace("hi", "hello"), KEY)
        assert updated.id == created.id and "hello" in blinko.get(created.id).content  # type: ignore[union-attr]
        assert blinko.get("999") is None


def test_blinko_finds_the_note_when_upsert_answers_nothing():
    server = Blinko()
    server.upsert_answers_null = True
    with service(server) as blinko:
        note = blinko.put(None, render("Dune", "", [], KEY), KEY)
    assert note.id == "1"


def test_blinko_errors():
    with pytest.raises(NoteSyncError) as refused, service(Blinko(), token="wrong") as blinko:
        blinko.check()
    assert refused.value.kind == "auth"
    with pytest.raises(NoteSyncError) as insecure:
        BlinkoService("http://notes.example.com", "tok")
    assert insecure.value.kind == "insecure"
    BlinkoService("http://192.168.1.20:1111", "tok").close()  # fine on the local network

    def down(request):
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(NoteSyncError) as offline:
        create("blinko", "notes.example.com", "tok", transport=httpx.MockTransport(down)).check()
    assert offline.value.kind == "network"


def test_blinko_server_address_is_normalized():
    assert normalize_server("notes.example.com/api/") == "https://notes.example.com"
    assert normalize_server(" https://x.org/blinko ") == "https://x.org/blinko"
