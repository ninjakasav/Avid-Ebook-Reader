"""The catalog screens (frames 10–13) against the fixture servers. Set SHOTS=<dir> to
save screenshots of each state."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from PySide6.QtCore import QObject, Qt
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtTest import QTest

from avid import app as avid_app
from avid.core.covers import CoverCache
from avid.core.db import Database
from avid.core.opds.client import OpdsClient
from avid.core.secrets import Secrets
from avid.ui.controller import AppController
from tests.core import books
from tests.fixtures.feeds.servers import BY_NAME, PASSWORD, USERNAME
from tests.ui.test_catalogs import settle as settle_page
from tests.ui.test_downloads import Wire
from tests.ui.test_qml import qml_messages  # noqa: F401  (fixture)

SE = BY_NAME["standardebooks"]
CALIBRE = BY_NAME["calibre"]


@pytest.fixture
def wire():
    return Wire()


@pytest.fixture
def ui(qtbot, qml_messages, tmp_path, wire):  # noqa: F811
    books.make_epub(
        tmp_path / "Books" / "pp.epub",
        "Pride and Prejudice",
        ("Jane Austen",),
        identifier="url:https://standardebooks.org/ebooks/jane-austen/pride-and-prejudice",
    )
    db = Database(tmp_path / "avid.sqlite3")
    controller = AppController(
        db,
        CoverCache(tmp_path / "covers"),
        watch=False,
        secrets=Secrets(memory=True),
        opds_transport=wire.transport(),
    )
    with qtbot.waitSignal(controller.scans.finished, timeout=10_000):
        controller.libraries.add(str(tmp_path / "Books"), "Books", "folders", "epub", False)
    catalogs = controller.catalogs
    catalogs.accounts.store.add(SE.url, "Standard Ebooks", version="OPDS 1.2")
    catalogs.accounts.store.add("https://www.gutenberg.org/ebooks.opds/", "Project Gutenberg")
    home = catalogs.accounts.store.add(
        CALIBRE.url, "Home server", username=USERNAME, password="stale"
    )
    catalogs.accounts.store.set_status(home.id, "locked", "The server rejected the saved password.")
    catalogs.accounts.reload()
    engine = avid_app.create_engine("library", controller)
    window = engine.rootObjects()[0]
    assert isinstance(window, QQuickWindow)
    qtbot.waitExposed(window)
    yield window, controller, qml_messages
    window.close()
    controller.shutdown()


def settle(qtbot, catalogs, extra=400):
    settle_page(qtbot, catalogs)
    qtbot.wait(extra)  # covers


def shot(window: QQuickWindow, name: str) -> None:
    directory = os.environ.get("SHOTS")
    if directory:
        Path(directory).mkdir(parents=True, exist_ok=True)
        window.grabWindow().save(str(Path(directory) / f"{name}.png"))


def find(window, name) -> QObject:
    item = window.findChild(QObject, name)
    assert item is not None, name
    return item


def test_catalog_navigation_and_grid(qtbot, ui):
    window, controller, messages = ui
    catalogs = controller.catalogs
    catalogs.selectCatalog(catalogs.accounts.model.rows[0]["catalogId"])
    settle(qtbot, catalogs)
    shot(window, "11-navigation")
    assert find(window, "catalogTitle").property("text") == "Standard Ebooks"
    assert find(window, "catalogMeta").property("text") == "standardebooks.org · OPDS 1.2"
    shelf = find(window, "catalogShelf")
    assert shelf.property("visible")
    assert window.title() == "Standard Ebooks — Avid"

    catalogs.openFeed(
        "https://standardebooks.org/feeds/opds/subjects", "Standard Ebooks by Subject"
    )
    settle(qtbot, catalogs, 0)
    catalogs.openFeed("https://standardebooks.org/feeds/opds/subjects/fiction", "Fiction")
    settle(qtbot, catalogs)
    shot(window, "12-grid")
    grid = find(window, "catalogGrid")
    assert isinstance(grid, QQuickItem)
    assert find(window, "catalogBreadcrumb").property("visible")
    assert find(window, "catalogMeta").property("text").startswith("7 books")
    # The window is tall enough that the second page loads by itself.
    qtbot.waitUntil(lambda: grid.property("count") == 7, timeout=5000)

    QTest.keyClick(window, Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier)
    assert find(window, "catalogSearch").property("activeFocus")
    assert messages == []


def test_locked_catalog_shows_the_sign_in_banner(qtbot, ui):
    window, controller, messages = ui
    catalogs = controller.catalogs
    home = catalogs.accounts.model.rows[2]["catalogId"]
    catalogs.selectCatalog(home)
    settle(qtbot, catalogs)
    banner = find(window, "catalogBanner")
    assert banner.property("visible")
    assert banner.property("title") == "Signed out of Home server"
    shot(window, "13-signed-out")

    dialog = find(window, "signInDialog")
    window.setProperty("visible", True)
    from PySide6.QtCore import Q_ARG, QMetaObject

    QMetaObject.invokeMethod(window, "signIn", Q_ARG(int, home))
    qtbot.waitUntil(lambda: dialog.property("visible"), timeout=2000)
    find(window, "signInPasswordField").setProperty("text", PASSWORD)
    with qtbot.waitSignal(catalogs.accounts.signInFinished, timeout=5000):
        QMetaObject.invokeMethod(dialog, "submit")
    settle(qtbot, catalogs)
    assert not banner.property("visible")
    assert catalogs.accounts.model.rows[2]["status"] == "ok"
    assert messages == []


def test_add_catalog_dialog(qtbot, ui):
    window, controller, messages = ui
    dialog = find(window, "addCatalogDialog")
    from PySide6.QtCore import QMetaObject

    QMetaObject.invokeMethod(dialog, "open")
    qtbot.waitUntil(lambda: dialog.property("opened"), timeout=2000)
    find(window, "catalogUrlField").setProperty("text", "https://komga.example.net/opds/v2/catalog")
    with qtbot.waitSignal(controller.catalogs.accounts.tested, timeout=5000):
        QMetaObject.invokeMethod(dialog, "test")
    qtbot.wait(50)
    assert find(window, "signInSwitch").property("checked")  # switched on by the 401
    assert find(window, "catalogTestResult").property("text") == "This catalog asks you to sign in."
    assert not find(window, "addCatalogButton").property("enabled")

    find(window, "catalogUserField").setProperty("text", USERNAME)
    find(window, "catalogPasswordField").setProperty("text", PASSWORD)
    with qtbot.waitSignal(controller.catalogs.accounts.tested, timeout=5000):
        QMetaObject.invokeMethod(dialog, "test")
    qtbot.wait(250)
    assert find(window, "catalogTestResult").property("text") == "Connected · OPDS 2.0"
    assert find(window, "catalogNameField").property("text") == "Komga"
    assert find(window, "addCatalogButton").property("enabled")
    shot(window, "10-add-catalog")

    QMetaObject.invokeMethod(dialog, "add")
    settle(qtbot, controller.catalogs)
    assert controller.catalogs.page["catalogName"] == "Komga"
    assert controller.catalogs.accounts.model.count == 4
    assert messages == []


def test_downloads_on_cards_in_the_popover_and_the_badge(qtbot, ui, wire, tmp_path):
    import httpx
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QAction  # noqa: F401  (keeps QtGui loaded for QTest)

    window, controller, messages = ui
    catalogs, downloads = controller.catalogs, controller.downloads
    catalogs.selectCatalog(catalogs.accounts.model.rows[0]["catalogId"])
    settle(qtbot, catalogs, 0)
    catalogs.openFeed("https://standardebooks.org/feeds/opds/subjects/fiction", "Fiction")
    settle(qtbot, catalogs)
    grid = find(window, "catalogGrid")
    qtbot.waitUntil(lambda: grid.property("count") == 7, timeout=5000)
    assert find(window, "saveToSelect").property("visible")
    badge = find(window, "downloadsBadge")
    assert not badge.property("visible")

    rows = [r for r in catalogs.publications.rows if r["action"] == "download"]
    done, failed, held = rows[0], rows[1], rows[2:5]
    with qtbot.waitSignal(downloads.bookIndexed, timeout=10_000):
        catalogs.download(done["pubId"])
    wire.override[httpx.URL(failed["href"]).path] = httpx.Response(404)
    catalogs.download(failed["pubId"])
    qtbot.waitUntil(lambda: downloads.model.rows[-1]["downloadState"] == "failed", timeout=5000)
    wire.gate.clear()
    for r in held:
        catalogs.download(r["pubId"])
    try:
        states = {r["title"]: (r["action"], r["downloadState"]) for r in catalogs.publications.rows}
        assert states[done["title"]] == ("inLibrary", "")
        assert states[failed["title"]] == ("download", "failed")
        assert [states[r["title"]][1] for r in held] == ["active", "active", "queued"]
        assert badge.property("visible")

        button = find(window, "downloadsButton")
        assert isinstance(button, QQuickItem)
        centre = button.mapToScene(QPointF(button.width() / 2, button.height() / 2)).toPoint()
        QTest.mouseClick(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, centre)
        popover = find(window, "downloadsPopover")
        qtbot.waitUntil(lambda: popover.property("opened"), timeout=2000)
        assert find(window, "downloadList").property("count") == 5
        qtbot.wait(300)
        shot(window, "12-downloads")
    finally:
        wire.gate.set()
    qtbot.waitUntil(
        lambda: not any(r["downloadState"] == "active" for r in downloads.model.rows),
        timeout=10_000,
    )
    find(window, "clearFinished")
    downloads.clearFinished()
    assert downloads.model.count == 1  # the failed one stays, for Retry
    assert badge.property("visible")
    assert messages == []


def test_refresh_in_the_sidebar_menu_fetches_the_feed_once(qtbot, ui, monkeypatch):
    window, controller, messages = ui
    catalogs = controller.catalogs
    home = catalogs.accounts.model.rows[0]["catalogId"]
    fetched = []
    get = OpdsClient._get

    def counted(self, url, *args, **kwargs):
        fetched.append(url)
        return get(self, url, *args, **kwargs)

    monkeypatch.setattr(OpdsClient, "_get", counted)
    find(window, "catalogMenu").setProperty("catalogId", home)
    for expected in (1, 2):  # a first visit, then past the cache
        find(window, "refreshCatalog").metaObject().invokeMethod(
            find(window, "refreshCatalog"), "triggered"
        )
        settle(qtbot, catalogs)
        assert catalogs.currentCatalogId == home
        assert fetched.count(SE.url) == expected
    assert messages == []


def test_browse_catalogs_from_an_empty_library(qtbot, ui, tmp_path):
    from PySide6.QtCore import QMetaObject

    window, controller, messages = ui
    catalogs = controller.catalogs
    (tmp_path / "Empty").mkdir()
    with qtbot.waitSignal(controller.scans.finished, timeout=10_000):
        controller.libraries.add(str(tmp_path / "Empty"), "Empty", "folders", "epub", False)
    button = find(window, "browseCatalogs")
    qtbot.waitUntil(lambda: button.property("visible"), timeout=2000)
    QMetaObject.invokeMethod(button, "click")
    settle(qtbot, catalogs, 0)
    assert find(window, "catalogTitle").property("text") == "Standard Ebooks"

    for row in list(catalogs.accounts.model.rows):
        catalogs.accounts.remove(row["catalogId"])
    qtbot.wait(100)
    QMetaObject.invokeMethod(find(window, "browseCatalogs"), "click")
    dialog = find(window, "addCatalogDialog")
    qtbot.waitUntil(lambda: dialog.property("opened"), timeout=2000)
    assert messages == []


@pytest.mark.parametrize("place", ["catalogShelf", "catalogGrid"])
def test_a_cards_actions_reach_the_controllers(qtbot, ui, monkeypatch, place):
    """The shelf on a catalog's front page and the grid of books act the same."""
    window, controller, messages = ui
    catalogs, downloads = controller.catalogs, controller.downloads
    catalog_id = catalogs.accounts.model.rows[0]["catalogId"]
    catalogs.selectCatalog(catalog_id)
    settle(qtbot, catalogs, 0)
    if place == "catalogGrid":
        catalogs.openFeed("https://standardebooks.org/feeds/opds/subjects/fiction", "Fiction")
        settle(qtbot, catalogs, 0)

    calls: list[tuple] = []
    monkeypatch.setattr(catalogs, "download", lambda i: calls.append(("get", i)) or "No library.")
    monkeypatch.setattr(catalogs, "downloadAgain", lambda i: calls.append(("again", i)) or "")
    monkeypatch.setattr(catalogs, "openExternal", lambda url: calls.append(("open", url)))
    monkeypatch.setattr(downloads, "cancelEntry", lambda c, i: calls.append(("cancel", c, i)))
    monkeypatch.setattr(downloads, "retryEntry", lambda c, i: calls.append(("retry", c, i)))

    def first_card() -> QQuickItem | None:
        stack, cards = [find(window, place)], []
        while stack:
            item = stack.pop()
            assert isinstance(item, QQuickItem)
            if item.property("pubId") is not None and item.isVisible():
                cards.append(item)
            stack.extend(item.childItems())
        return min(cards, key=lambda c: (c.y(), c.x()), default=None)

    # The view makes its cards when it is next drawn, which can be after the page is loaded.
    row = (catalogs.shelf if place == "catalogShelf" else catalogs.publications).rows[0]
    qtbot.waitUntil(
        lambda: (c := first_card()) is not None and c.property("pubId") == row["pubId"],
        timeout=5000,
    )
    card = first_card()
    assert card is not None
    assert card.property("title") == row["title"]

    for name in ("download", "downloadAgain", "purchase", "cancel", "retry"):
        assert card.metaObject().invokeMethod(card, f"{name}Clicked")
    pub_id = row["pubId"]
    assert calls == [
        ("get", pub_id),
        ("again", pub_id),
        ("open", row["pageUrl"]),
        ("cancel", catalog_id, pub_id),
        ("retry", catalog_id, pub_id),
    ]
    # Why a download was refused shows in the banner.
    assert find(window, "downloadError").property("body") == "No library."
    assert messages == []
