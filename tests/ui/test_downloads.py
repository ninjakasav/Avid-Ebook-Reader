"""Downloading from a catalog into a library (M4) against the fixture servers: the
card states, the queue, resume after a restart, cancel and retry, and hostile
answers that must not become books or files outside the library."""

from __future__ import annotations

import threading
from pathlib import Path

import httpx
import pytest

from avid.core.covers import CoverCache
from avid.core.db import Database
from avid.core.downloads import DownloadStore
from avid.core.secrets import Secrets
from avid.ui.controller import AppController
from tests.core import books
from tests.fixtures.feeds.servers import BY_NAME, book_bytes, transport
from tests.ui.test_catalogs import add, settle

SE = BY_NAME["standardebooks"]
TIME_MACHINE = "https://standardebooks.org/ebooks/h-g-wells/the-time-machine"
TIME_MACHINE_PATH = "/ebooks/h-g-wells/the-time-machine/downloads/h-g-wells_the-time-machine.epub"
SAVED = Path("OPDS/Standard Ebooks/H. G. Wells - The Time Machine.epub")


class Wire:
    """The fixture servers, with a way to hold or change the answer for book files."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.gate = threading.Event()
        self.gate.set()
        self.override: dict[str, httpx.Response] = {}
        self._inner = transport()

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if "/downloads/" in path:
            self.gate.wait(5)
            if path in self.override:
                answer = self.override[path]
                return httpx.Response(
                    answer.status_code, headers=answer.headers, content=answer.content
                )
        return self._inner.handle_request(request)

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def ranges(self) -> list[str]:
        return [r.headers.get("range", "") for r in self.requests if "/downloads/" in r.url.path]


@pytest.fixture
def wire():
    return Wire()


def make_app(tmp_path: Path, wire: Wire) -> tuple[AppController, Database]:
    db = Database(tmp_path / "avid.sqlite3")
    ctl = AppController(
        db,
        CoverCache(tmp_path / "covers"),
        watch=False,
        secrets=Secrets(memory=True),
        opds_transport=wire.transport(),
    )
    return ctl, db


@pytest.fixture
def app(qapp, tmp_path, wire):
    ctl, db = make_app(tmp_path, wire)
    yield ctl
    ctl.shutdown()
    db.close()


@pytest.fixture
def library(qtbot, app, tmp_path) -> Path:
    root = tmp_path / "Books"
    books.make_epub(root / "Pride and Prejudice.epub", "Pride and Prejudice", ("Jane Austen",))
    with qtbot.waitSignal(app.scans.finished, timeout=10_000):
        assert app.libraries.add(str(root), "", "folders", "epub", False) == ""
    return root


def row(model, key, value):
    return next(r for r in model.rows if r[key] == value)


def wait_state(qtbot, app, state, entry=TIME_MACHINE):
    qtbot.waitUntil(
        lambda: any(
            r["entryId"] == entry and r["downloadState"] == state for r in app.downloads.model.rows
        ),
        timeout=10_000,
    )


def test_download_lands_in_the_library_and_the_card_says_so(qtbot, app, library):
    add(qtbot, app.catalogs, SE)
    assert app.downloads.libraryChoices == [
        {"value": app.browser.currentLibraryId, "text": "Books"}
    ]
    assert row(app.catalogs.shelf, "pubId", TIME_MACHINE)["action"] == "download"

    with qtbot.waitSignal(app.downloads.bookIndexed, timeout=10_000):
        assert app.catalogs.download(TIME_MACHINE) == ""
    saved = library / SAVED
    assert saved.read_bytes() == book_bytes(TIME_MACHINE_PATH)[1]
    assert not saved.with_name(saved.name + ".part").exists()

    card = row(app.catalogs.shelf, "pubId", TIME_MACHINE)
    assert card["action"] == "inLibrary" and card["bookId"] > 0
    done = row(app.downloads.model, "entryId", TIME_MACHINE)
    assert done["downloadState"] == "done"
    assert done["detail"] == "Saved to Books › OPDS › Standard Ebooks"
    assert not app.downloads.busy
    # In the library without a rescan, on its own shelf (the tree starts folded).
    assert app.browser.books.count == 2
    assert row(app.browser.shelves, "path", "OPDS")["hasChildren"]

    # Leaving and coming back: still in the library (the download is remembered).
    app.catalogs.refresh()
    settle(qtbot, app.catalogs)
    assert row(app.catalogs.shelf, "pubId", TIME_MACHINE)["action"] == "inLibrary"

    app.downloads.clearFinished()
    assert app.downloads.model.count == 0

    # Download again: a second copy beside the first, and the card shows it coming.
    assert app.catalogs.download(TIME_MACHINE) == ""  # plain Download does nothing now
    assert app.downloads.model.count == 0
    with qtbot.waitSignal(app.downloads.bookIndexed, timeout=10_000):
        assert app.catalogs.downloadAgain(TIME_MACHINE) == ""
        assert row(app.catalogs.shelf, "pubId", TIME_MACHINE)["action"] == "download"
    again = saved.with_name(saved.stem + " (2)" + saved.suffix)
    assert again.read_bytes() == saved.read_bytes()
    assert row(app.catalogs.shelf, "pubId", TIME_MACHINE)["action"] == "inLibrary"


def test_without_a_library_nothing_is_queued(qtbot, app):
    add(qtbot, app.catalogs, SE)
    assert app.catalogs.download(TIME_MACHINE) == "Add a library to save books into."
    assert app.downloads.model.count == 0


def test_a_failed_download_can_be_retried(qtbot, app, library, wire):
    wire.override[TIME_MACHINE_PATH] = httpx.Response(404, content=b"gone")
    add(qtbot, app.catalogs, SE)
    app.catalogs.download(TIME_MACHINE)
    wait_state(qtbot, app, "failed")
    item = row(app.downloads.model, "entryId", TIME_MACHINE)
    assert item["detail"] == "Failed · server returned 404"
    assert app.downloads.busy
    card = row(app.catalogs.shelf, "pubId", TIME_MACHINE)
    assert (card["action"], card["downloadState"]) == ("download", "failed")

    wire.override.clear()
    with qtbot.waitSignal(app.downloads.bookIndexed, timeout=10_000):
        app.downloads.retryEntry(app.catalogs.currentCatalogId, TIME_MACHINE)
    assert (library / SAVED).exists()


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        (
            httpx.Response(200, headers={"Content-Type": "text/html"}, content=b"<html>Sign in"),
            "web page",
        ),
        (
            httpx.Response(
                200,
                headers={"Content-Type": "application/epub+zip"},
                content=b"<html>not a zip</html>",
            ),
            "not an EPUB",
        ),
    ],
)
def test_a_page_that_is_not_a_book_is_not_kept(qtbot, app, library, wire, answer, reason):
    wire.override[TIME_MACHINE_PATH] = answer
    add(qtbot, app.catalogs, SE)
    app.catalogs.download(TIME_MACHINE)
    wait_state(qtbot, app, "failed")
    assert reason in row(app.downloads.model, "entryId", TIME_MACHINE)["detail"]
    assert list((library / "OPDS").rglob("*")) == [library / "OPDS" / "Standard Ebooks"]


def test_a_huge_file_is_refused(qtbot, app, library, wire, monkeypatch):
    monkeypatch.setattr("avid.ui.downloads.MAX_BYTES", 1000)
    add(qtbot, app.catalogs, SE)
    app.catalogs.download(TIME_MACHINE)
    wait_state(qtbot, app, "failed")
    assert "larger than" in row(app.downloads.model, "entryId", TIME_MACHINE)["detail"]


def test_cancel_removes_the_partial_file(qtbot, app, library, wire):
    wire.gate.clear()  # hold the server's answer
    add(qtbot, app.catalogs, SE)
    shelf = [r["pubId"] for r in app.catalogs.shelf.rows if r["action"] == "download"][:3]
    for pub in shelf:
        app.catalogs.download(pub)
    states = [r["downloadState"] for r in app.downloads.model.rows]
    assert states == ["active", "active", "queued"]  # two at a time
    assert row(app.catalogs.shelf, "pubId", shelf[2])["downloadState"] == "queued"

    app.downloads.cancelEntry(app.catalogs.currentCatalogId, shelf[2])
    app.downloads.cancelEntry(app.catalogs.currentCatalogId, shelf[0])
    wire.gate.set()
    wait_state(qtbot, app, "cancelled", shelf[0])
    wait_state(qtbot, app, "done", shelf[1])
    assert row(app.downloads.model, "entryId", shelf[2])["downloadState"] == "cancelled"
    assert row(app.catalogs.shelf, "pubId", shelf[0])["downloadState"] == ""
    assert not list(library.rglob("*.part"))


def test_a_download_cut_off_by_quitting_resumes_on_the_next_start(qtbot, tmp_path, wire):
    """As if Avid was killed mid-download: the row is still active, half the file is
    on disk. The next start queues it again and asks only for the rest."""
    first, db = make_app(tmp_path, wire)
    root = tmp_path / "Books"
    root.mkdir()
    with qtbot.waitSignal(first.scans.finished, timeout=10_000):
        first.libraries.add(str(root), "", "folders", "epub", False)
    add(qtbot, first.catalogs, SE)
    catalog_id = first.catalogs.currentCatalogId
    library_id = first.browser.currentLibraryId
    first.shutdown()

    body = book_bytes(TIME_MACHINE_PATH)[1]
    part = root / (SAVED.as_posix() + ".part")
    part.parent.mkdir(parents=True)
    part.write_bytes(body[:1000])
    store = DownloadStore(db)
    item = store.add(
        catalog_id=catalog_id,
        catalog_name="Standard Ebooks",
        entry_id=TIME_MACHINE,
        title="The Time Machine",
        authors="H. G. Wells",
        url="https://standardebooks.org" + TIME_MACHINE_PATH,
        mime="application/epub+zip",
        fmt="epub",
        library_id=library_id,
        dest_rel_path=SAVED.as_posix(),
    )
    store.update(item.id, state="active", bytes_done=1000)
    db.close()

    second, db = make_app(tmp_path, wire)
    try:
        assert row(second.downloads.model, "downloadId", item.id)["downloadState"] == "queued"
        with qtbot.waitSignal(second.downloads.bookIndexed, timeout=10_000):
            second.downloads.start()
        assert wire.ranges()[-1] == "bytes=1000-"
        assert (root / SAVED).read_bytes() == body
    finally:
        second.shutdown()
        db.close()
