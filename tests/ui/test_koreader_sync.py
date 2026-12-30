"""KOReader sync through the app: account, pushing and pulling (M6)."""

import json

import httpx
import pytest

from avid.core import kosync
from avid.core.covers import CoverCache
from avid.core.db import Database
from avid.core.secrets import Secrets
from avid.ui import koreader as koreader_module
from avid.ui.controller import AppController
from tests.core import books
from tests.core.test_kosync import Server
from tests.ui.test_reader import book_id, relocate, sent


@pytest.fixture
def server():
    return Server()


@pytest.fixture
def app(qapp, qtbot, tmp_path, server):
    root = tmp_path / "Books"
    books.make_epub(root / "a.epub", title="Left Hand of Darkness")
    db = Database(tmp_path / "avid.sqlite3")
    ctl = AppController(
        db,
        CoverCache(tmp_path / "covers"),
        watch=False,
        secrets=Secrets(memory=True),
        koreader_transport=httpx.MockTransport(server),
    )
    with qtbot.waitSignal(ctl.scans.finished, timeout=10_000):
        ctl.libraries.add(str(root), "", "folders", "epub", False)
    yield ctl
    ctl.shutdown()
    db.close()


def sign_in(qtbot, sync, register=True):
    action = sync.register if register else sync.signIn
    action("https://sync.test", "reader", "secret")
    qtbot.waitUntil(lambda: not sync.busy, timeout=5000)


def pushes(server: Server) -> list[dict]:
    return [
        json.loads(r.content)
        for r in server.requests
        if r.method == "PUT" and r.url.path == "/syncs/progress"
    ]


def test_registering_signing_in_and_out(qtbot, app, server):
    sync = app.koreaderSync
    assert not sync.signedIn
    assert sync.server == kosync.DEFAULT_SERVER
    sign_in(qtbot, sync)
    assert sync.signedIn and sync.username == "reader"
    assert not sync.statusIsError
    assert sync.secrets.get("kosync") == kosync.password_key("secret")
    assert app.db.get_setting("sync.server") == "https://sync.test"

    sync.signOut()
    assert not sync.signedIn and sync.secrets.get("kosync") == ""
    sync.signIn("https://sync.test", "reader", "wrong")
    qtbot.waitUntil(lambda: not sync.busy, timeout=5000)
    assert not sync.signedIn and sync.statusIsError
    assert "password" in sync.status


def test_progress_is_pushed_while_reading_and_on_close(qtbot, app, server, monkeypatch):
    sign_in(qtbot, app.koreaderSync)
    sync = app.koreaderSync
    sync.setDeviceName("Desk")
    reader = app.reader
    reader.openBook(book_id(app, "epub"))
    reader.bridge.ready()
    xp = "/body/DocFragment[2]/body/p[{}]/text().0"
    relocate(reader, 10, "epubcfi(/6/4!/4/2)", xpointer=xp.format(1))
    reader._save()
    qtbot.waitUntil(lambda: len(pushes(server)) == 1, timeout=5000)
    first = pushes(server)[0]
    assert first["progress"] == xp.format(1)
    assert first["percentage"] == 0.1
    assert first["device"] == "Desk" and first["device_id"] == sync.device_id
    assert first["document"] == kosync.partial_md5(reader.book.info.path)

    relocate(reader, 11, "epubcfi(/6/4!/4/4)", xpointer=xp.format(2))
    reader._save()  # within PUSH_INTERVAL: held back
    qtbot.wait(100)
    assert len(pushes(server)) == 1
    reader.close()  # closing always pushes
    qtbot.waitUntil(lambda: len(pushes(server)) == 2, timeout=5000)
    assert pushes(server)[1]["progress"] == xp.format(2)

    monkeypatch.setattr(koreader_module, "PUSH_INTERVAL", 0)
    sync.setAuto(False)
    reader.openBook(book_id(app, "epub"))
    relocate(reader, 30, "epubcfi(/6/4!/4/6)", xpointer=xp.format(3))
    reader.close()
    qtbot.wait(100)
    assert len(pushes(server)) == 2  # "Sync automatically" off


def test_another_device_s_place_is_offered_on_opening(qtbot, app, server):
    sign_in(qtbot, app.koreaderSync)
    reader = app.reader
    bid = book_id(app, "epub")
    path = app.db.query(
        "SELECT l.root_path || '/' || b.rel_path FROM books b JOIN libraries l"
        " ON l.id = b.library_id WHERE b.id = ?",
        (bid,),
    )[0][0]
    xp = "/body/DocFragment[3]/body/p[7]/text().12"
    with kosync.KosyncClient(
        "https://sync.test",
        "reader",
        kosync.password_key("secret"),
        transport=httpx.MockTransport(server),
    ) as kobo:
        kobo.update_progress(kosync.partial_md5(path), xp, 0.62, "Kobo", "KOBO1")

    log = sent(reader)
    reader.openBook(bid)
    reader.bridge.ready()
    relocate(reader, 5, "epubcfi(/6/2!/4/2)")
    reader.bridge.opened(json.dumps({"toc": [], "sections": []}))
    qtbot.waitUntil(lambda: reader.remote.available, timeout=5000)
    assert (reader.remote.device, reader.remote.percent) == ("Kobo", 62)
    asked = [args for name, args in log if name == "resolveXPointer"]
    assert asked and asked[-1]["xpointer"] == xp
    reader.bridge.resolved(json.dumps({"id": asked[-1]["id"], "cfi": "epubcfi(/6/6!/4/14)"}))
    reader.remote.go()
    assert ("goTo", {"target": "epubcfi(/6/6!/4/14)"}) in log
    assert not reader.remote.available

    # Its own pushes, and places within a page or so, aren't offered.
    reader.close()
    qtbot.wait(100)
    reader.openBook(bid)
    reader.bridge.ready()
    relocate(reader, 62, "epubcfi(/6/6!/4/14)")
    reader.bridge.opened(json.dumps({"toc": [], "sections": []}))
    qtbot.wait(300)
    assert not reader.remote.available


def read_pages(qtbot, reader, count):
    for page in range(1, count + 1):
        xp = f"/body/DocFragment[2]/body/p[{page}]/text().0"
        relocate(reader, page, f"epubcfi(/6/4!/4/{page * 2})", xpointer=xp)
        reader._save()
        qtbot.wait(50)


def test_a_refused_sign_in_is_not_repeated_until_the_next_one(qtbot, app, server, monkeypatch):
    monkeypatch.setattr(koreader_module, "PUSH_INTERVAL", 0)
    sync = app.koreaderSync
    sign_in(qtbot, sync)
    sync._key = kosync.password_key("changed on the server")
    reader = app.reader
    reader.openBook(book_id(app, "epub"))
    reader.bridge.ready()
    read_pages(qtbot, reader, 1)
    qtbot.waitUntil(lambda: sync.statusIsError, timeout=5000)
    assert "password" in sync.status
    before = len(server.requests)
    read_pages(qtbot, reader, 4)
    reader.close()
    qtbot.wait(100)
    assert len(server.requests) == before

    sign_in(qtbot, sync, register=False)
    assert sync.active and not sync.statusIsError


def test_an_unreadable_password_is_not_sent(qtbot, app, server):
    sync = app.koreaderSync
    sign_in(qtbot, sync)
    sync.secrets.delete("kosync")
    sync._key = ""
    before = len(server.requests)
    reader = app.reader
    reader.openBook(book_id(app, "epub"))
    reader.bridge.ready()
    read_pages(qtbot, reader, 2)
    assert sync.statusIsError and "keyring" in sync.status
    assert len(server.requests) == before


def test_a_failed_push_waits_its_turn(qtbot, app, server):
    sync = app.koreaderSync
    sign_in(qtbot, sync)
    busy = []

    def too_many(request):
        busy.append(request)
        return httpx.Response(429)

    sync.transport = httpx.MockTransport(too_many)
    reader = app.reader
    reader.openBook(book_id(app, "epub"))
    reader.bridge.ready()
    read_pages(qtbot, reader, 5)
    qtbot.waitUntil(lambda: sync.statusIsError, timeout=5000)
    assert len([r for r in busy if r.method == "PUT"]) == 1
    assert "few minutes" in sync.status
