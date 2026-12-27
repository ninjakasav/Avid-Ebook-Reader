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
    with qtbot.waitSignal(controller.scanFinished, timeout=10_000):
        error = controller.addLibrary(str(folder), kw.get("name", ""), "folders", "epub", False)
        assert error == ""
    return controller.currentLibraryId


def test_starts_empty(controller):
    assert controller.libraries.count == 0
    assert controller.current == {}
    assert controller.currentLibraryId == -1


def test_check_folder_counts_books(qtbot, controller, folder):
    with qtbot.waitSignal(controller.folderChecked, timeout=5000) as sig:
        controller.checkFolder(folder.as_uri())
    result = sig.args[0]
    assert result["error"] == ""
    assert result["name"] == "Books"
    assert result["summary"] == "Found 4 books in 3 folders · EPUB, FB2"


def test_check_folder_reports_overlap(qtbot, controller, folder):
    add_and_scan(qtbot, controller, folder)
    with qtbot.waitSignal(controller.folderChecked, timeout=5000) as sig:
        controller.checkFolder(str(folder / "Fiction"))
    assert "inside the library Books" in sig.args[0]["error"]


def test_add_library_scans_and_fills_models(qtbot, controller, folder):
    library_id = add_and_scan(qtbot, controller, folder)
    lib = controller.libraries.get(0)
    assert (lib["libraryId"], lib["name"], lib["status"]) == (library_id, "Books", "ready")
    assert lib["bookCount"] == 3
    assert controller.books.count == 3
    assert [r["path"] for r in controller.shelves.rows] == ["Fiction"]

    current = controller.current
    assert current["title"] == "Books"
    assert current["meta"].startswith("3 books · ")
    assert current["showErrors"] is True
    assert current["errorCount"] == 1

    covers = {r["title"]: r["coverSource"] for r in controller.books.rows}
    assert covers["Left Hand of Darkness"].startswith("file://")
    assert covers["Piranesi"] == ""
    row = next(r for r in controller.books.rows if r["title"] == "Piranesi")
    assert row["paletteIndex"] == palette_index("Piranesi")


def test_shelves_expand_and_filter_books(qtbot, controller, folder):
    add_and_scan(qtbot, controller, folder)
    controller.toggleShelf("Fiction")
    assert [(r["path"], r["depth"]) for r in controller.shelves.rows] == [
        ("Fiction", 0),
        ("Fiction/Science Fiction", 1),
    ]
    controller.selectShelf("Fiction/Science Fiction")
    assert [r["title"] for r in controller.books.rows] == ["Left Hand of Darkness"]
    assert controller.current["title"] == "Science Fiction"
    controller.selectLibrary(controller.currentLibraryId)
    assert controller.books.count == 3


def test_dismissing_errors_hides_the_banner(qtbot, controller, folder):
    library_id = add_and_scan(qtbot, controller, folder)
    assert controller.unreadableFiles(library_id)[0].startswith("broken.epub — ")
    controller.dismissErrors(library_id)
    assert controller.current["showErrors"] is False


def test_offline_and_relocate(qtbot, controller, folder, tmp_path):
    library_id = add_and_scan(qtbot, controller, folder)
    moved = tmp_path / "Moved"
    shutil.move(folder, moved)
    with qtbot.waitSignal(controller.scanFinished, timeout=10_000):
        controller.rescan(library_id)
    assert controller.current["status"] == "offline"
    assert controller.books.count == 3  # books stay listed

    with qtbot.waitSignal(controller.scanFinished, timeout=10_000):
        assert controller.relocateLibrary(library_id, str(moved)) == ""
    assert controller.current["status"] == "ready"
    assert controller.current["rootPath"] == os.path.realpath(moved)
    assert controller.books.count == 3


def test_remove_library_keeps_files(qtbot, controller, folder):
    library_id = add_and_scan(qtbot, controller, folder)
    controller.removeLibrary(library_id)
    assert controller.libraries.count == 0
    assert controller.books.count == 0
    assert (folder / "c.fb2").exists()


def test_selection_survives_restart(qtbot, tmp_path, folder):
    db = Database(tmp_path / "avid.sqlite3")
    first = AppController(db, CoverCache(tmp_path / "covers"), watch=False)
    (tmp_path / "Other").mkdir()
    add_and_scan(qtbot, first, folder)
    with qtbot.waitSignal(first.scanFinished, timeout=10_000):
        first.addLibrary(str(tmp_path / "Other"), "", "folders", "epub", False)
    other = first.currentLibraryId
    first.shutdown()
    second = AppController(db, CoverCache(tmp_path / "covers"), watch=False)
    assert second.currentLibraryId == other
    second.shutdown()
    db.close()


def test_watched_library_rescans_after_changes(qtbot, tmp_path, folder):
    db = Database(tmp_path / "avid.sqlite3")
    ctl = AppController(db, CoverCache(tmp_path / "covers"), watch=True)
    ctl._watch_timer.setInterval(100)
    with qtbot.waitSignal(ctl.scanFinished, timeout=10_000):
        ctl.addLibrary(str(folder), "", "folders", "epub", True)
    with qtbot.waitSignal(ctl.scanFinished, timeout=10_000):
        books.make_epub(folder / "new.epub", title="Solaris", identifier="urn:uuid:3")
    assert ctl.books.count == 4
    ctl.shutdown()
    db.close()


def test_watching_can_be_switched_on_and_off(qtbot, tmp_path, folder):
    db = Database(tmp_path / "avid.sqlite3")
    ctl = AppController(db, CoverCache(tmp_path / "covers"), watch=True)
    ctl._watch_timer.setInterval(100)
    with qtbot.waitSignal(ctl.scanFinished, timeout=10_000):
        ctl.addLibrary(str(folder), "", "folders", "epub", False)
    lid = ctl.currentLibraryId
    assert ctl._watcher is not None and lid not in ctl._watcher.watches

    with qtbot.waitSignal(ctl.scanFinished, timeout=10_000):  # catches up when switched on
        ctl.setWatch(lid, True)
    assert lid in ctl._watcher.watches and ctl.libraries.rows[0]["watch"]
    with qtbot.waitSignal(ctl.scanFinished, timeout=10_000):
        books.make_epub(folder / "new.epub", title="Solaris", identifier="urn:uuid:3")
    assert ctl.books.count == 4

    ctl.setWatch(lid, False)
    assert lid not in ctl._watcher.watches and not ctl.libraries.rows[0]["watch"]
    ctl.shutdown()
    db.close()


def test_a_relocated_library_is_watched_at_its_new_folder(qtbot, tmp_path, folder):
    db = Database(tmp_path / "avid.sqlite3")
    ctl = AppController(db, CoverCache(tmp_path / "covers"), watch=True)
    ctl._watch_timer.setInterval(100)
    with qtbot.waitSignal(ctl.scanFinished, timeout=10_000):
        ctl.addLibrary(str(folder), "", "folders", "epub", True)
    moved = tmp_path / "Moved"
    shutil.copytree(folder, moved)
    with qtbot.waitSignal(ctl.scanFinished, timeout=10_000):
        assert ctl.relocateLibrary(ctl.currentLibraryId, str(moved)) == ""

    with qtbot.assertNotEmitted(ctl.scanFinished, wait=500):
        books.make_epub(folder / "old.epub", title="Ignored", identifier="urn:uuid:4")
    with qtbot.waitSignal(ctl.scanFinished, timeout=10_000):
        books.make_epub(moved / "new.epub", title="Solaris", identifier="urn:uuid:3")
    assert ctl.books.count == 4
    ctl.shutdown()
    db.close()


def test_formats_shelf_sources_and_open_as(qtbot, controller, tmp_path):
    from tests.core.test_works import calibre_book

    root = tmp_path / "Discworld"
    calibre_book(root, "Mort", 4)
    calibre_book(root, "Sourcery", 5, formats=("epub",))
    lid = add_and_scan(qtbot, controller, root)

    mort = controller.books.get(0)
    assert mort["title"] == "Mort"
    assert mort["formatsText"] == "EPUB · KEPUB · FB2"
    assert controller.books.get(1)["formatsText"] == ""
    assert controller.current["meta"].startswith("2 books")

    controller.setPreferredFormat(lid, "fb2")
    assert controller.books.get(0)["format"] == "fb2"
    assert controller.current["preferredFormat"] == "fb2"
    controller.setBookFormat(mort["workKey"], "kepub")
    assert controller.books.get(0)["format"] == "kepub"
    assert controller.books.get(0)["formatOverride"] == "kepub"

    controller.setShelfSource(lid, "series")
    assert [controller.shelves.get(i)["name"] for i in range(controller.shelves.count)] == [
        "Discworld"
    ]
    controller.selectShelf("Discworld")
    assert controller.current["meta"] == "2 books · Series in Discworld"
    controller.setShelfSource(lid, "tags")
    assert controller.currentShelf == ""
    names = [controller.shelves.get(i)["name"] for i in range(controller.shelves.count)]
    assert names == ["Fantasy", "Fiction", "Humour"]
    controller.setShelfSource(lid, "nonsense")  # ignored
    assert controller.current["shelfSource"] == "tags"


def test_grouped_rows_follow_columns_and_collapse(qtbot, controller, tmp_path):
    root = tmp_path / "Mixed"
    for i in range(7):
        books.make_epub(root / f"en{i}.epub", title=f"English {i}", identifier=f"urn:uuid:e{i}")
    books.make_epub(root / "mr.epub", title="Marathi", language="mar", identifier="urn:uuid:m")
    lid = add_and_scan(qtbot, controller, root)
    assert controller.bookRows.count == 0  # ungrouped: the grid uses `books`

    controller.setColumns(5)
    controller.setGroupBy(lid, "language")
    rows = [controller.bookRows.get(i) for i in range(controller.bookRows.count)]
    assert [(r["kind"], r["title"] or len(r["books"])) for r in rows] == [
        ("header", "English"),
        ("books", 5),
        ("books", 2),
        ("header", "Marathi"),
        ("books", 1),
    ]
    assert controller.current["meta"].startswith("8 books · 2 languages")

    controller.setColumns(3)
    assert controller.bookRows.count == 2 + 3 + 1
    controller.toggleGroup("english")
    assert [controller.bookRows.get(i)["kind"] for i in range(controller.bookRows.count)] == [
        "header",
        "header",
        "books",
    ]
    assert controller.bookRows.get(0)["collapsed"] is True

    controller.setSortBy(lid, "year_desc")
    assert controller.current["sortBy"] == "year_desc"
    controller.setGroupBy(lid, "none")
    assert controller.bookRows.count == 0
    assert controller.books.count == 8


def test_search_filters_and_keeps_grouping(qtbot, controller, tmp_path):
    from tests.core.test_works import calibre_book

    root = tmp_path / "Pratchett"
    calibre_book(root, "Mort", 4)
    calibre_book(root, "Sourcery", 5, formats=("epub",))
    books.make_epub(
        root / "dune.epub", title="Dune", authors=("Frank Herbert",), identifier="urn:uuid:dune"
    )
    lid = add_and_scan(qtbot, controller, root)

    controller.setSearch("pratchet")  # still typing
    assert [controller.books.get(i)["title"] for i in range(controller.books.count)] == [
        "Mort",
        "Sourcery",
    ]
    assert controller.current["meta"].startswith("2 of 3 books")
    assert controller.current["searching"] is True

    controller.setGroupBy(lid, "series")
    rows = [controller.bookRows.get(i) for i in range(controller.bookRows.count)]
    assert [r["title"] for r in rows if r["kind"] == "header"] == ["Discworld"]

    controller.setSearch("hrebert")  # a typo
    assert controller.books.get(0)["title"] == "Dune"
    controller.setSearch("nothing like it")
    assert controller.books.count == 0
    controller.setSearch("")
    assert controller.books.count == 3
    assert controller.current["searching"] is False

    controller.setSearch("dune")
    controller.selectLibrary(-1)  # another library: the search is cleared
    controller.selectLibrary(lid)
    assert controller.current["query"] == ""
    assert controller.books.count == 3
