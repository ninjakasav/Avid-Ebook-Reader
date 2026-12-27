import os
import shutil
import threading

import pytest

from avid.core.covers import CoverCache
from avid.core.db import Database
from avid.core.libraries import LibraryStore
from avid.core.scanner import (
    DiskFile,
    KnownFile,
    Scanner,
    compare,
    dry_run,
    fingerprint,
    sort_title,
    walk,
)
from tests.core import books


@pytest.fixture
def env(tmp_path):
    db = Database(tmp_path / "avid.sqlite3")
    covers = CoverCache(tmp_path / "covers")
    root = tmp_path / "Books"
    root.mkdir()
    yield db, LibraryStore(db), Scanner(db, covers, workers=2), covers, root
    db.close()


def populate(root):
    books.make_epub(root / "Fiction" / "Science Fiction" / "lhod.epub", cover=books.jpeg())
    books.make_epub(
        root / "Fiction" / "Literary" / "piranesi.epub",
        title="Piranesi",
        authors=("Susanna Clarke",),
        identifier="urn:uuid:2",
    )
    books.make_fb2(root / "Fiction" / "solaris.fb2", cover=books.jpeg())
    books.make_cbz(root / "Comics" / "saga-01.cbz")
    books.make_pdf(root / "calvino.pdf")  # not a format Avid reads
    (root / "notes.txt").write_text("not a book")
    (root / ".hidden").mkdir()
    books.make_epub(root / ".hidden" / "secret.epub")
    (root / "partial.epub.part").write_bytes(b"x")
    (root / "broken.epub").write_bytes(b"PK\x03\x04 broken")


def test_walk_skips_hidden_partial_and_non_books(env):
    *_, root = env
    populate(root)
    found = sorted(f.rel_path for f in walk(str(root)))
    assert found == [
        "Comics/saga-01.cbz",
        "Fiction/Literary/piranesi.epub",
        "Fiction/Science Fiction/lhod.epub",
        "Fiction/solaris.fb2",
        "broken.epub",
    ]


def test_dry_run_counts_without_parsing(env):
    *_, root = env
    populate(root)
    result = dry_run(str(root))
    assert (result.books, result.folders) == (5, 5)
    assert result.summary == "Found 5 books in 5 folders · CBZ, EPUB, FB2"


def test_first_scan_indexes_books_shelves_covers_and_errors(env):
    _, store, scanner, covers, root = env
    populate(root)
    lib = store.add(root)
    seen = []
    result = scanner.scan(lib.id, progress=lambda done, total: seen.append((done, total)))
    assert (result.added, result.errors) == (4, 1)
    assert seen[-1] == (5, 5)
    assert store.scan_errors(lib.id)[0][0] == "broken.epub"
    assert store.get(lib.id).status == "ready"

    tree = store.shelves(lib.id)
    assert tree.count == 4
    flat = {s.path: s.count for s, _ in tree.walk()}
    assert flat == {
        "": 4,
        "Comics": 1,
        "Fiction": 3,
        "Fiction/Literary": 1,
        "Fiction/Science Fiction": 1,
    }

    titles = [b["title"] for b in store.books(lib.id, "Fiction")]
    assert titles == ["Left Hand of Darkness", "Piranesi", "Solaris"]
    lhod = next(b for b in store.books(lib.id) if b["title"] == "Left Hand of Darkness")
    assert lhod["cover_key"] and covers.has(lhod["cover_key"])
    piranesi = next(b for b in store.books(lib.id) if b["title"] == "Piranesi")
    assert piranesi["cover_key"] is None  # no cover: QML draws the generated one


def test_rescan_without_changes_does_nothing(env):
    _, store, scanner, _, root = env
    populate(root)
    lib = store.add(root)
    scanner.scan(lib.id)
    result = scanner.scan(lib.id)
    assert (result.added, result.updated, result.removed, result.unchanged) == (0, 0, 0, 4)
    assert result.errors == 1  # the broken file is not retried until it changes


def test_renamed_folder_keeps_reading_progress(env):
    _, store, scanner, _, root = env
    populate(root)
    lib = store.add(root)
    scanner.scan(lib.id)
    book = next(b for b in store.books(lib.id) if b["title"] == "Piranesi")
    store.set_progress(book["id"], 0.41)

    os.rename(root / "Fiction" / "Literary", root / "Fiction" / "Literature")
    result = scanner.scan(lib.id)
    assert (result.moved, result.added, result.removed) == (1, 0, 0)
    moved = next(b for b in store.books(lib.id) if b["title"] == "Piranesi")
    assert moved["id"] == book["id"]
    assert moved["fraction"] == pytest.approx(0.41)
    assert store.books(lib.id, "Fiction/Literature")[0]["id"] == book["id"]


def test_changed_and_deleted_files(env):
    _, store, scanner, _, root = env
    populate(root)
    lib = store.add(root)
    scanner.scan(lib.id)
    books.make_epub(
        root / "Fiction" / "Literary" / "piranesi.epub",
        title="Piranesi (2nd ed.)",
        authors=("Susanna Clarke",),
        identifier="urn:uuid:2",
        body="longer text",
    )
    os.utime(root / "Fiction" / "Literary" / "piranesi.epub", (1, 1))
    (root / "Fiction" / "solaris.fb2").unlink()
    (root / "broken.epub").unlink()
    result = scanner.scan(lib.id)
    assert (result.updated, result.removed, result.errors) == (1, 1, 0)
    assert "Piranesi (2nd ed.)" in [b["title"] for b in store.books(lib.id)]


def test_unreachable_root_marks_library_offline_and_keeps_books(env):
    _, store, scanner, _, root = env
    populate(root)
    lib = store.add(root)
    scanner.scan(lib.id)
    shutil.rmtree(root)
    result = scanner.scan(lib.id)
    assert result.offline
    assert store.get(lib.id).status == "offline"
    assert len(store.books(lib.id)) == 4


def test_empty_mount_point_counts_as_offline(env):
    _, store, scanner, _, root = env
    populate(root)
    lib = store.add(root)
    scanner.scan(lib.id)
    for child in root.iterdir():
        shutil.rmtree(child) if child.is_dir() else child.unlink()
    assert scanner.scan(lib.id).offline
    assert len(store.books(lib.id)) == 4


def test_cancel_stops_the_scan(env):
    _, store, scanner, _, root = env
    populate(root)
    lib = store.add(root)
    cancel = threading.Event()
    cancel.set()
    result = scanner.scan(lib.id, cancel=cancel)
    assert result.cancelled
    assert store.get(lib.id).status == "ready"


def test_books_are_separate_while_the_first_scan_runs(env, monkeypatch):
    _, store, scanner, _, root = env
    monkeypatch.setattr("avid.core.scanner.WRITE_BATCH", 1)
    for n in range(4):
        books.make_epub(root / f"{n}.epub", title=f"Book {n}", identifier=f"urn:uuid:{n}")
    lib = store.add(root)
    seen = []
    cancel = threading.Event()

    def progress(done, total):
        seen.append((done, len(store.books(lib.id))))
        if done == 3:
            cancel.set()

    monkeypatch.setattr("avid.core.scanner.time.monotonic", iter(range(1000)).__next__)
    result = scanner.scan(lib.id, progress=progress, cancel=cancel)
    assert seen == [(0, 0), (1, 1), (2, 2), (3, 3)]
    assert result.cancelled
    assert len(store.books(lib.id)) == 3  # and they stay separate after a cancelled scan


def test_a_cancelled_scan_still_groups_formats(env, monkeypatch):
    _, store, scanner, _, root = env
    monkeypatch.setattr("avid.core.scanner.WRITE_BATCH", 1)
    # One book by its file name only (the titles differ), whichever two are read first.
    books.make_epub(root / "a.epub", title="Dune", identifier="urn:uuid:1")
    books.make_fb2(root / "a.fb2")
    books.make_cbz(root / "a.cbz")
    lib = store.add(root)
    cancel = threading.Event()
    monkeypatch.setattr("avid.core.scanner.time.monotonic", iter(range(1000)).__next__)
    result = scanner.scan(
        lib.id, progress=lambda done, _: cancel.set() if done == 2 else None, cancel=cancel
    )
    assert result.cancelled and result.added == 2
    assert len(store.books(lib.id)) == 1


def test_fingerprint_depends_on_content_not_name(tmp_path):
    a = tmp_path / "a.bin"
    a.write_bytes(os.urandom(300_000))
    b = tmp_path / "b.bin"
    b.write_bytes(a.read_bytes())
    assert fingerprint(str(a), 300_000) == fingerprint(str(b), 300_000)
    data = a.read_bytes()
    b.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))  # always a different last byte
    assert fingerprint(str(a), 300_000) != fingerprint(str(b), 300_000)


def test_sort_title():
    assert sort_title("The Sea, The Sea") == "sea, the sea"
    assert sort_title("A") == "a"
    assert sort_title("Anathem") == "anathem"


def test_failed_files_are_retried_after_a_scanner_upgrade(env):
    db, store, scanner, _, root = env
    populate(root)
    lib = store.add(root)
    scanner.scan(lib.id)
    assert scanner.scan(lib.id).errors == 1
    db.set_setting(f"scanner.version.{lib.id}", "old")
    result = scanner.scan(lib.id)
    assert result.errors == 1  # retried, and still broken
    assert result.updated == 4  # every book was read again
    assert db.get_setting(f"scanner.version.{lib.id}") != "old"


def test_one_scan_handles_every_kind_of_change(env):
    db, store, scanner, _, root = env
    populate(root)
    lib = store.add(root)
    scanner.scan(lib.id)
    before = {r["rel_path"]: r["id"] for r in db.query("SELECT id, rel_path FROM books")}
    (root / "broken.epub").unlink()
    (root / "Comics" / "saga-01.cbz").unlink()
    (root / "Fiction" / "solaris.fb2").rename(root / "moved.fb2")
    (root / "Fiction" / "Literary" / "piranesi.epub").write_bytes(b"damaged")
    os.utime(root / "Fiction" / "Science Fiction" / "lhod.epub", (1, 1))
    books.make_epub(root / "new.epub", title="New", identifier="urn:uuid:new")

    seen: list[tuple[int, int]] = []
    result = scanner.scan(lib.id, progress=lambda done, total: seen.append((done, total)))
    counts = (result.added, result.updated, result.moved, result.removed, result.unchanged)
    assert counts == (1, 1, 1, 1, 0) and result.errors == 1
    assert seen[0] == (0, 4) and seen[-1] == (4, 4)  # new, moved, touched and damaged
    after = {r["rel_path"]: r["id"] for r in db.query("SELECT id, rel_path FROM books")}
    lhod = "Fiction/Science Fiction/lhod.epub"
    assert set(after) == {"moved.fb2", "new.epub", lhod}
    assert after["moved.fb2"] == before["Fiction/solaris.fb2"] and after[lhod] == before[lhod]
    assert [e[0] for e in store.scan_errors(lib.id)] == ["Fiction/Literary/piranesi.epub"]


def test_a_cancelled_scan_keeps_books_whose_files_are_gone(env):
    _, store, scanner, _, root = env
    populate(root)
    lib = store.add(root)
    scanner.scan(lib.id)
    (root / "Fiction" / "solaris.fb2").unlink()
    books.make_epub(root / "new.epub", title="New", identifier="urn:uuid:new")
    cancel = threading.Event()
    cancel.set()
    result = scanner.scan(lib.id, cancel=cancel)
    assert result.cancelled and result.removed == 0
    assert len(store.books(lib.id)) == 4


def test_compare_sorts_files_by_what_to_do():
    disk = {n: DiskFile(n, 10, 1.0) for n in ("same", "touched", "new", "bad", "bad but fixed")}
    known = {
        "same": KnownFile(1, "same", 10, 1.0, "f1"),
        "touched": KnownFile(2, "touched", 10, 0.5, "f2"),
        "gone": KnownFile(3, "gone", 10, 1.0, "f3"),
    }
    failed = {
        "bad": DiskFile("bad", 10, 1.0),
        "bad but fixed": DiskFile("bad but fixed", 9, 1.0),
        "bad and gone": DiskFile("bad and gone", 10, 1.0),
    }
    plan = compare(disk, known, failed)
    assert [f.rel_path for f in plan.new] == ["new", "bad but fixed"]
    assert plan.changed == [disk["touched"]] and plan.changed_ids == {"touched": 2}
    assert list(plan.gone) == ["gone"] and plan.stale_errors == ["bad and gone"]
    assert plan.unchanged == 1
