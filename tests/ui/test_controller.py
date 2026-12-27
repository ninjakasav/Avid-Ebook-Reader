import os
import shutil

import pytest

from avid.core.covers import CoverCache
from avid.core.db import Database
from avid.ui.controller import AppController
from avid.ui.format import palette_index
from tests.core import books


@pytest.fixture
def controller(qapp, tmp_path):
    db = Database(tmp_path / "avid.sqlite3")
    ctl = AppController(db, CoverCache(tmp_path / "covers"), watch=False)
    yield ctl
    ctl.shutdown()
    db.close()


@pytest.fixture
def folder(tmp_path):
    root = tmp_path / "Books"
    books.make_epub(
        root / "Fiction" / "Science Fiction" / "a.epub",
        title="Left Hand of Darkness",
        cover=books.jpeg(),
    )
    books.make_epub(root / "Fiction" / "b.epub", title="Piranesi", identifier="urn:uuid:2")
    books.make_fb2(root / "c.fb2")
    (root / "broken.epub").write_bytes(b"nope")
    return root


def add_and_scan(qtbot, controller, folder, **kw):
    with qtbot.waitSignal(controller.scans.finished, timeout=10_000):
        error = controller.libraries.add(str(folder), kw.get("name", ""), "folders", "epub", False)
        assert error == ""
    return controller.browser.currentLibraryId


def test_starts_empty(controller):
    assert controller.libraries.model.count == 0
    assert controller.browser.current == {}
    assert controller.browser.currentLibraryId == -1


def test_check_folder_counts_books(qtbot, controller, folder):
    with qtbot.waitSignal(controller.libraries.folderChecked, timeout=5000) as sig:
        controller.libraries.checkFolder(folder.as_uri())
    result = sig.args[0]
    assert result["error"] == ""
    assert result["name"] == "Books"
    assert result["summary"] == "Found 4 books in 3 folders · EPUB, FB2"


def test_check_folder_reports_overlap(qtbot, controller, folder):
    add_and_scan(qtbot, controller, folder)
    with qtbot.waitSignal(controller.libraries.folderChecked, timeout=5000) as sig:
        controller.libraries.checkFolder(str(folder / "Fiction"))
    assert "inside the library Books" in sig.args[0]["error"]


def test_add_library_scans_and_fills_models(qtbot, controller, folder):
    library_id = add_and_scan(qtbot, controller, folder)
    lib = controller.libraries.model.get(0)
    assert (lib["libraryId"], lib["name"], lib["status"]) == (library_id, "Books", "ready")
    assert lib["bookCount"] == 3
    assert controller.browser.books.count == 3
    assert [r["path"] for r in controller.browser.shelves.rows] == ["Fiction"]

    current = controller.browser.current
    assert current["title"] == "Books"
    assert current["meta"].startswith("3 books · ")
    assert current["showErrors"] is True
    assert current["errorCount"] == 1

    covers = {r["title"]: r["coverSource"] for r in controller.browser.books.rows}
    assert covers["Left Hand of Darkness"].startswith("file://")
    assert covers["Piranesi"] == ""
    row = next(r for r in controller.browser.books.rows if r["title"] == "Piranesi")
    assert row["paletteIndex"] == palette_index("Piranesi")


def test_shelves_expand_and_filter_books(qtbot, controller, folder):
    add_and_scan(qtbot, controller, folder)
    controller.browser.toggleShelf("Fiction")
    assert [(r["path"], r["depth"]) for r in controller.browser.shelves.rows] == [
        ("Fiction", 0),
        ("Fiction/Science Fiction", 1),
    ]
    controller.browser.selectShelf("Fiction/Science Fiction")
    assert [r["title"] for r in controller.browser.books.rows] == ["Left Hand of Darkness"]
    assert controller.browser.current["title"] == "Science Fiction"
    controller.browser.selectLibrary(controller.browser.currentLibraryId)
    assert controller.browser.books.count == 3


def test_dismissing_errors_hides_the_banner(qtbot, controller, folder):
    library_id = add_and_scan(qtbot, controller, folder)
    assert controller.libraries.unreadableFiles(library_id)[0].startswith("broken.epub — ")
    controller.libraries.dismissErrors(library_id)
    assert controller.browser.current["showErrors"] is False


def test_offline_and_relocate(qtbot, controller, folder, tmp_path):
    library_id = add_and_scan(qtbot, controller, folder)
    moved = tmp_path / "Moved"
    shutil.move(folder, moved)
    with qtbot.waitSignal(controller.scans.finished, timeout=10_000):
        controller.scans.rescan(library_id)
    assert controller.browser.current["status"] == "offline"
    assert controller.browser.books.count == 3  # books stay listed

    with qtbot.waitSignal(controller.scans.finished, timeout=10_000):
        assert controller.libraries.relocate(library_id, str(moved)) == ""
    assert controller.browser.current["status"] == "ready"
    assert controller.browser.current["rootPath"] == os.path.realpath(moved)
    assert controller.browser.books.count == 3


def test_remove_library_keeps_files(qtbot, controller, folder):
    library_id = add_and_scan(qtbot, controller, folder)
    controller.libraries.remove(library_id)
    assert controller.libraries.model.count == 0
    assert controller.browser.books.count == 0
    assert (folder / "c.fb2").exists()


def test_selection_survives_restart(qtbot, tmp_path, folder):
    db = Database(tmp_path / "avid.sqlite3")
    first = AppController(db, CoverCache(tmp_path / "covers"), watch=False)
    (tmp_path / "Other").mkdir()
    add_and_scan(qtbot, first, folder)
    with qtbot.waitSignal(first.scans.finished, timeout=10_000):
        first.libraries.add(str(tmp_path / "Other"), "", "folders", "epub", False)
    other = first.browser.currentLibraryId
    first.shutdown()
    second = AppController(db, CoverCache(tmp_path / "covers"), watch=False)
    assert second.browser.currentLibraryId == other
    second.shutdown()
    db.close()


def test_watched_library_rescans_after_changes(qtbot, tmp_path, folder):
    db = Database(tmp_path / "avid.sqlite3")
    ctl = AppController(db, CoverCache(tmp_path / "covers"), watch=True)
    ctl.scans._timer.setInterval(100)
    with qtbot.waitSignal(ctl.scans.finished, timeout=10_000):
        ctl.libraries.add(str(folder), "", "folders", "epub", True)
    with qtbot.waitSignal(ctl.scans.finished, timeout=10_000):
        books.make_epub(folder / "new.epub", title="Solaris", identifier="urn:uuid:3")
    assert ctl.browser.books.count == 4
    ctl.shutdown()
    db.close()


def test_watching_can_be_switched_on_and_off(qtbot, tmp_path, folder):
    db = Database(tmp_path / "avid.sqlite3")
    ctl = AppController(db, CoverCache(tmp_path / "covers"), watch=True)
    ctl.scans._timer.setInterval(100)
    with qtbot.waitSignal(ctl.scans.finished, timeout=10_000):
        ctl.libraries.add(str(folder), "", "folders", "epub", False)
    lid = ctl.browser.currentLibraryId
    assert ctl.scans._watcher is not None and lid not in ctl.scans._watcher.watches

    with qtbot.waitSignal(ctl.scans.finished, timeout=10_000):  # catches up when switched on
        ctl.libraries.setWatch(lid, True)
    assert lid in ctl.scans._watcher.watches and ctl.libraries.model.rows[0]["watch"]
    with qtbot.waitSignal(ctl.scans.finished, timeout=10_000):
        books.make_epub(folder / "new.epub", title="Solaris", identifier="urn:uuid:3")
    assert ctl.browser.books.count == 4

    ctl.libraries.setWatch(lid, False)
    assert lid not in ctl.scans._watcher.watches and not ctl.libraries.model.rows[0]["watch"]
    ctl.shutdown()
    db.close()


def test_a_relocated_library_is_watched_at_its_new_folder(qtbot, tmp_path, folder):
    db = Database(tmp_path / "avid.sqlite3")
    ctl = AppController(db, CoverCache(tmp_path / "covers"), watch=True)
    ctl.scans._timer.setInterval(100)
    with qtbot.waitSignal(ctl.scans.finished, timeout=10_000):
        ctl.libraries.add(str(folder), "", "folders", "epub", True)
    moved = tmp_path / "Moved"
    shutil.copytree(folder, moved)
    with qtbot.waitSignal(ctl.scans.finished, timeout=10_000):
        assert ctl.libraries.relocate(ctl.browser.currentLibraryId, str(moved)) == ""

    with qtbot.assertNotEmitted(ctl.scans.finished, wait=500):
        books.make_epub(folder / "old.epub", title="Ignored", identifier="urn:uuid:4")
    with qtbot.waitSignal(ctl.scans.finished, timeout=10_000):
        books.make_epub(moved / "new.epub", title="Solaris", identifier="urn:uuid:3")
    assert ctl.browser.books.count == 4
    ctl.shutdown()
    db.close()


def test_formats_shelf_sources_and_open_as(qtbot, controller, tmp_path):
    from tests.core.test_works import calibre_book

    root = tmp_path / "Discworld"
    calibre_book(root, "Mort", 4)
    calibre_book(root, "Sourcery", 5, formats=("epub",))
    lid = add_and_scan(qtbot, controller, root)

    mort = controller.browser.books.get(0)
    assert mort["title"] == "Mort"
    assert mort["formatsText"] == "EPUB · KEPUB · FB2"
    assert controller.browser.books.get(1)["formatsText"] == ""
    assert controller.browser.current["meta"].startswith("2 books")

    controller.libraries.setPreferredFormat(lid, "fb2")
    assert controller.browser.books.get(0)["format"] == "fb2"
    assert controller.browser.current["preferredFormat"] == "fb2"
    controller.browser.setBookFormat(mort["workKey"], "kepub")
    assert controller.browser.books.get(0)["format"] == "kepub"
    assert controller.browser.books.get(0)["formatOverride"] == "kepub"

    controller.libraries.setShelfSource(lid, "series")
    assert [r["name"] for r in controller.browser.shelves.rows] == ["Discworld"]
    controller.browser.selectShelf("Discworld")
    assert controller.browser.current["meta"] == "2 books · Series in Discworld"
    controller.libraries.setShelfSource(lid, "tags")
    assert controller.browser.currentShelf == ""
    names = [r["name"] for r in controller.browser.shelves.rows]
    assert names == ["Fantasy", "Fiction", "Humour"]
    controller.libraries.setShelfSource(lid, "nonsense")  # ignored
    assert controller.browser.current["shelfSource"] == "tags"


def test_grouped_rows_follow_columns_and_collapse(qtbot, controller, tmp_path):
    root = tmp_path / "Mixed"
    for i in range(7):
        books.make_epub(root / f"en{i}.epub", title=f"English {i}", identifier=f"urn:uuid:e{i}")
    books.make_epub(root / "mr.epub", title="Marathi", language="mar", identifier="urn:uuid:m")
    lid = add_and_scan(qtbot, controller, root)
    assert controller.browser.bookRows.count == 0  # ungrouped: the grid uses `books`

    controller.browser.setColumns(5)
    controller.libraries.setGroupBy(lid, "language")
    rows = [controller.browser.bookRows.get(i) for i in range(controller.browser.bookRows.count)]
    assert [(r["kind"], r["title"] or len(r["books"])) for r in rows] == [
        ("header", "English"),
        ("books", 5),
        ("books", 2),
        ("header", "Marathi"),
        ("books", 1),
    ]
    assert controller.browser.current["meta"].startswith("8 books · 2 languages")

    controller.browser.setColumns(3)
    assert controller.browser.bookRows.count == 2 + 3 + 1
    controller.browser.toggleGroup("english")
    assert [r["kind"] for r in controller.browser.bookRows.rows] == [
        "header",
        "header",
        "books",
    ]
    assert controller.browser.bookRows.get(0)["collapsed"] is True

    controller.libraries.setSortBy(lid, "year_desc")
    assert controller.browser.current["sortBy"] == "year_desc"
    controller.libraries.setGroupBy(lid, "none")
    assert controller.browser.bookRows.count == 0
    assert controller.browser.books.count == 8


def test_search_filters_and_keeps_grouping(qtbot, controller, tmp_path):
    from tests.core.test_works import calibre_book

    root = tmp_path / "Pratchett"
    calibre_book(root, "Mort", 4)
    calibre_book(root, "Sourcery", 5, formats=("epub",))
    books.make_epub(
        root / "dune.epub", title="Dune", authors=("Frank Herbert",), identifier="urn:uuid:dune"
    )
    lid = add_and_scan(qtbot, controller, root)

    controller.browser.setSearch("pratchet")  # still typing
    assert [r["title"] for r in controller.browser.books.rows] == [
        "Mort",
        "Sourcery",
    ]
    assert controller.browser.current["meta"].startswith("2 of 3 books")
    assert controller.browser.current["searching"] is True

    controller.libraries.setGroupBy(lid, "series")
    rows = [controller.browser.bookRows.get(i) for i in range(controller.browser.bookRows.count)]
    assert [r["title"] for r in rows if r["kind"] == "header"] == ["Discworld"]

    controller.browser.setSearch("hrebert")  # a typo
    assert controller.browser.books.get(0)["title"] == "Dune"
    controller.browser.setSearch("nothing like it")
    assert controller.browser.books.count == 0
    controller.browser.setSearch("")
    assert controller.browser.books.count == 3
    assert controller.browser.current["searching"] is False

    controller.browser.setSearch("dune")
    controller.browser.selectLibrary(-1)  # another library: the search is cleared
    controller.browser.selectLibrary(lid)
    assert controller.browser.current["query"] == ""
    assert controller.browser.books.count == 3


def test_closing_a_book_updates_how_many_were_opened(qtbot, controller, folder):
    add_and_scan(qtbot, controller, folder)
    shown = []
    controller.browser.currentChanged.connect(
        lambda: shown.append(controller.browser.current["meta"])
    )
    controller.reader.openBook(controller.browser.books.rows[0]["bookId"])
    controller.reader.close()
    assert " · 1 opened · " in shown[-1]
