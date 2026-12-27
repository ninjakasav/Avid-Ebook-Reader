"""The catalog controller against the fixture servers: adding, browsing, shelves,
paging, search, sign-in and the "In library" state."""

from __future__ import annotations

import threading
from pathlib import Path

import pytest
from PySide6.QtCore import QUrl

from avid.core.covers import CoverCache
from avid.core.db import Database
from avid.core.secrets import SecretError, Secrets
from avid.ui.controller import AppController
from tests.core import books
from tests.fixtures.feeds.servers import BY_NAME, PASSWORD, USERNAME, transport

SE = BY_NAME["standardebooks"]
CALIBRE = BY_NAME["calibre"]
KOMGA = BY_NAME["komga"]


@pytest.fixture
def app(qapp, tmp_path):
    db = Database(tmp_path / "avid.sqlite3")
    ctl = AppController(
        db,
        CoverCache(tmp_path / "covers"),
        watch=False,
        secrets=Secrets(memory=True),
        opds_transport=transport(),
    )
    yield ctl
    ctl.shutdown()
    db.close()


def settle(qtbot, catalogs):
    """Wait for the page, and for the shelf, which loads after the page is shown."""
    busy = ("loading", "loadingMore", "shelfLoading")
    qtbot.waitUntil(lambda: not any(catalogs.page.get(k) for k in busy), timeout=5000)


def probe_url(qtbot, catalogs, url, user="", password=""):
    with qtbot.waitSignal(catalogs.accounts.tested, timeout=5000) as sig:
        catalogs.accounts.test(url, user, password)
    return sig.args[0]


def add(qtbot, catalogs, server, signed_in=True):
    user, password = (USERNAME, PASSWORD) if server.auth and signed_in else ("", "")
    result = probe_url(qtbot, catalogs, server.url, user, password)
    assert (
        catalogs.accounts.add(result["url"], result["name"], user, password, result["version"])
        == ""
    )
    settle(qtbot, catalogs)
    return catalogs.currentCatalogId


def test_test_connection_reports_the_catalog(qtbot, app):
    result = probe_url(qtbot, app.catalogs, "standardebooks.org/feeds/opds")
    assert result["ok"]
    assert result["summary"] == "Connected · OPDS 1.2 · 1,204 books"
    assert result["name"] == "Standard Ebooks"
    assert result["url"] == "https://standardebooks.org/feeds/opds"

    locked = probe_url(qtbot, app.catalogs, CALIBRE.url)
    assert not locked["ok"] and locked["authRequired"]
    bad = probe_url(qtbot, app.catalogs, "https://nowhere.invalid/")
    assert not bad["ok"] and bad["error"].endswith(".")


def test_root_shows_sections_and_the_newest_shelf(qtbot, app):
    catalogs = app.catalogs
    add(qtbot, catalogs, SE)
    page = catalogs.page
    assert app.catalogs.active
    assert (page["title"], page["subtitle"]) == ("Standard Ebooks", "standardebooks.org · OPDS 1.2")
    assert page["kind"] == "navigation" and page["canSearch"]
    assert [r["title"] for r in catalogs.navigation.rows][:2] == [
        "Newest Standard Ebooks",
        "All Standard Ebooks",
    ]
    assert catalogs.navigation.rows[1]["countText"] == "1,204"
    assert page["shelfTitle"] == "NEWEST"
    assert catalogs.shelf.count == 5
    first = catalogs.shelf.rows[0]
    assert first["action"] == "download" and first["formatText"] == "EPUB · 500 KB"
    assert first["coverKey"] and first["coverUrl"].endswith("/cover-thumbnail.jpg")
    row = catalogs.accounts.model.rows[0]
    assert (row["name"], row["status"], row["signIn"]) == ("Standard Ebooks", "ok", False)


def test_browse_into_a_subject_page_through_and_back(qtbot, app):
    catalogs = app.catalogs
    add(qtbot, catalogs, SE)
    subjects = next(
        r for r in catalogs.navigation.rows if r["title"] == "Standard Ebooks by Subject"
    )
    catalogs.openFeed(subjects["href"], subjects["title"])
    settle(qtbot, catalogs)
    fiction = next(r for r in catalogs.navigation.rows if r["title"] == "Fiction")
    catalogs.openFeed(fiction["href"], fiction["title"])
    settle(qtbot, catalogs)
    page = catalogs.page
    assert page["breadcrumb"] == ["Standard Ebooks", "Standard Ebooks by Subject"]
    assert page["kind"] == "acquisition" and page["meta"] == "7 books · page 1 of 2"
    assert page["hasMore"] and catalogs.publications.count == 4
    assert [f["title"] for f in catalogs.facets.rows] == ["Popular", "Newest", "Title"]

    catalogs.loadMore()
    settle(qtbot, catalogs)
    assert catalogs.publications.count == 7
    assert catalogs.page["meta"] == "7 books · page 2 of 2" and not catalogs.page["hasMore"]

    catalogs.goBack(0)
    settle(qtbot, catalogs)
    assert catalogs.page["depth"] == 0 and catalogs.page["shelfTitle"] == "NEWEST"


def test_search_and_clear(qtbot, app):
    catalogs = app.catalogs
    add(qtbot, catalogs, SE)
    catalogs.search("austen")
    qtbot.waitUntil(lambda: catalogs.page.get("query") == "austen", timeout=5000)
    settle(qtbot, catalogs)
    assert catalogs.page["title"] == "Results for “austen”"
    assert [r["title"] for r in catalogs.publications.rows] == ["Pride and Prejudice"]
    catalogs.clearSearch()
    settle(qtbot, catalogs)
    assert catalogs.page["depth"] == 0 and catalogs.page["query"] == ""


def test_opds2_groups_become_the_shelf(qtbot, app):
    catalogs = app.catalogs
    add(qtbot, catalogs, KOMGA)
    page = catalogs.page
    assert page["subtitle"] == "komga.example.net · OPDS 2.0"
    assert page["shelfTitle"] == "KEEP READING"
    assert catalogs.shelf.count == 1
    assert catalogs.accounts.model.rows[0]["signIn"]


def test_rejected_password_locks_the_catalog_and_sign_in_unlocks_it(qtbot, app):
    catalogs = app.catalogs
    cid = add(qtbot, catalogs, CALIBRE)
    assert catalogs.page["errorKind"] == ""
    catalogs.accounts.store.secrets.set(cid, "changed-on-the-server")
    catalogs._clients.drop(cid)
    catalogs.refresh()
    settle(qtbot, catalogs)
    page = catalogs.page
    assert (
        page["errorKind"] == "auth" and page["error"] == "The server rejected the saved password."
    )
    assert catalogs.accounts.model.rows[0]["status"] == "locked"

    with qtbot.waitSignal(catalogs.accounts.signInFinished, timeout=5000) as sig:
        catalogs.accounts.signIn(cid, USERNAME, "still wrong")
    assert not sig.args[0]["ok"]
    with qtbot.waitSignal(catalogs.accounts.signInFinished, timeout=5000) as sig:
        catalogs.accounts.signIn(cid, USERNAME, PASSWORD)
    assert sig.args[0]["ok"]
    settle(qtbot, catalogs)
    assert catalogs.accounts.model.rows[0]["status"] == "ok"
    assert catalogs.page["errorKind"] == "" and catalogs.navigation.count == 4


def test_books_already_in_a_library_say_so(qtbot, app, tmp_path):
    books.make_epub(
        tmp_path / "Books" / "pp.epub",
        "Pride and Prejudice",
        ("Jane Austen",),
        identifier="url:https://standardebooks.org/ebooks/jane-austen/pride-and-prejudice",
    )
    with qtbot.waitSignal(app.scans.finished, timeout=10_000):
        assert app.libraries.add(str(tmp_path / "Books"), "", "folders", "epub", False) == ""
    catalogs = app.catalogs
    add(qtbot, catalogs, SE)
    states = {r["title"]: r["action"] for r in catalogs.shelf.rows}
    assert states["Pride and Prejudice"] == "inLibrary"
    assert states["The Time Machine"] == "download"


def test_selecting_a_library_leaves_the_catalog(qtbot, app, tmp_path):
    books.make_epub(tmp_path / "Books" / "a.epub")
    with qtbot.waitSignal(app.scans.finished, timeout=10_000):
        app.libraries.add(str(tmp_path / "Books"), "", "folders", "epub", False)
    add(qtbot, app.catalogs, SE)
    assert app.catalogs.active
    app.browser.selectLibrary(app.browser.currentLibraryId)
    assert not app.catalogs.active and app.catalogs.page == {}


def test_remove_catalog(qtbot, app):
    cid = add(qtbot, app.catalogs, SE)
    app.catalogs.accounts.remove(cid)
    assert app.catalogs.accounts.model.count == 0 and not app.catalogs.active


def test_covers_are_fetched_into_files(qtbot, app):
    catalogs = app.catalogs
    add(qtbot, catalogs, CALIBRE)  # signed in: covers need the catalog's credentials
    catalogs.openFeed(catalogs.navigation.rows[0]["href"], "By Newest")
    settle(qtbot, catalogs)
    rows = catalogs.publications.rows
    qtbot.waitUntil(lambda: all(r["coverSource"] for r in rows), timeout=5000)
    path = Path(QUrl(rows[0]["coverSource"]).toLocalFile())
    assert path.suffix == ".jpg" and path.read_bytes()[:2] == b"\xff\xd8"
    # Shown again, the cached file is used straight away.
    catalogs.goBack(0)
    settle(qtbot, catalogs)
    catalogs.openFeed(catalogs.navigation.rows[0]["href"], "By Newest")
    settle(qtbot, catalogs)
    assert all(r["coverSource"] for r in catalogs.publications.rows)


def test_sign_in_says_when_the_keyring_refuses(qtbot, app, monkeypatch):
    catalogs = app.catalogs
    catalog_id = add(qtbot, catalogs, CALIBRE, signed_in=False)

    def refuse(*_):
        raise SecretError("the system keyring is locked")

    monkeypatch.setattr(catalogs.accounts.store.secrets, "set", refuse)
    with qtbot.waitSignal(catalogs.accounts.signInFinished, timeout=5000) as sig:
        catalogs.accounts.signIn(catalog_id, USERNAME, PASSWORD)
    answer = sig.args[0]
    assert not answer["ok"] and "keyring is locked" in answer["error"]
    assert catalogs.accounts.store.get(catalog_id).username == ""  # nothing half saved


def test_covers_arrive_after_leaving_a_page_and_coming_back(qtbot, app):
    catalogs = app.catalogs
    add(qtbot, catalogs, SE)
    qtbot.waitUntil(lambda: not catalogs.covers._pending, timeout=5000)
    for file in catalogs.covers._directory.iterdir():
        file.unlink()
    gate = threading.Event()
    for _ in range(4):  # every cover thread is busy
        catalogs.covers._pool.submit(gate.wait, 10)
    fiction = SE.host + next(p for p in SE.routes if p.endswith("/fiction"))
    catalogs.openFeed(fiction, "Fiction")
    settle(qtbot, catalogs)
    catalogs.goBack(0)
    settle(qtbot, catalogs)
    catalogs.openFeed(fiction, "Fiction")
    settle(qtbot, catalogs)
    assert not any(r["coverSource"] for r in catalogs.publications.rows)
    gate.set()
    qtbot.waitUntil(lambda: all(r["coverSource"] for r in catalogs.publications.rows), timeout=5000)


def test_a_cover_that_arrives_after_quitting_is_ignored(app):
    covers = app.catalogs.covers
    arrived = []
    covers.arrived.connect(lambda key, _source: arrived.append(key))
    covers._fetched("a", covers._directory / "a.png")
    assert arrived == ["a"]
    covers.shutdown()
    covers._fetched("b", covers._directory / "b.png")  # delivered late, by the job runner
    assert arrived == ["a"]
