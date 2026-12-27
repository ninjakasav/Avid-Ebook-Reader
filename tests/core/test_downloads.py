"""Download destinations, file checks and the queue (PLAN §8): a hostile feed can't
name a file outside the library, and what arrives must be the book it claims to be."""

from __future__ import annotations

import pytest

from avid.core.db import Database
from avid.core.downloads import (
    DownloadError,
    DownloadStore,
    destination,
    file_stem,
    finish,
    inside,
    safe_part,
    verify,
)
from avid.core.formats import FORMATS
from avid.core.libraries import LibraryStore
from avid.core.opds.catalogs import CatalogStore
from avid.core.secrets import Secrets
from tests.core import books


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Frankenstein", "Frankenstein"),
        ("../../x", "x"),
        ("..", "Untitled"),
        ("a/b\\c:d", "a b c d"),
        ("bell\x07\nline", "bell line"),
        (".hidden", "hidden"),
        ("CON", "Untitled"),
        ("trailing dots...", "trailing dots"),
        ("", "Untitled"),
    ],
)
def test_safe_part(text, expected):
    assert safe_part(text, "Untitled") == expected


def test_safe_part_caps_the_length():
    assert len(safe_part("x" * 500, "Untitled")) == 120


def test_file_stem_uses_the_first_author():
    assert file_stem("Good Omens", "Terry Pratchett, Neil Gaiman") == "Terry Pratchett - Good Omens"
    assert file_stem("Beowulf", "") == "Beowulf"


def test_destination_stays_in_the_library_and_avoids_collisions(tmp_path):
    rel = destination(tmp_path, "Standard Ebooks", "../../etc/passwd", "../..", "epub")
    assert rel == "OPDS/Standard Ebooks/etc passwd.epub"
    assert inside(tmp_path, tmp_path / rel)

    target = tmp_path / rel
    target.parent.mkdir(parents=True)
    target.write_bytes(b"taken")
    second = destination(tmp_path, "Standard Ebooks", "../../etc/passwd", "../..", "epub")
    assert second == "OPDS/Standard Ebooks/etc passwd (2).epub"
    (tmp_path / (second + ".part")).write_bytes(b"in progress")  # a running download
    assert destination(tmp_path, "Standard Ebooks", "etc passwd", "", "epub").endswith("(3).epub")


def test_destination_refuses_a_symlink_out_of_the_library(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    lib = tmp_path / "lib"
    (lib / "OPDS").mkdir(parents=True)
    (lib / "OPDS" / "Evil").symlink_to(outside)
    with pytest.raises(DownloadError):
        destination(lib, "Evil", "Book", "", "epub")


def test_every_format_avid_reads_can_be_downloaded(tmp_path):
    page = tmp_path / "page"
    page.write_bytes(b"<!doctype html><title>Sign in</title>")
    for fmt in FORMATS:  # each has its own check, which a page fails
        with pytest.raises(DownloadError, match=r"^not an? "):
            verify(page, fmt.name, "")


def test_verify_accepts_books_and_refuses_pages(tmp_path):
    epub = books.make_epub(tmp_path / "a.epub")
    assert verify(epub, "epub", "application/epub+zip") == ".epub"
    assert verify(epub, "epub", "application/octet-stream") == ".epub"
    cbz = books.make_cbz(tmp_path / "a.cbz")
    assert verify(cbz, "cbz", "application/zip") == ".cbz"
    fb2 = books.make_fb2(tmp_path / "a.fb2")
    assert verify(fb2, "fb2", "") == ".fb2"
    zipped = books.make_fb2(tmp_path / "b.fb2.zip", zipped=True)
    assert verify(zipped, "fb2", "") == ".fb2.zip"

    with pytest.raises(DownloadError, match="web page"):
        verify(epub, "epub", "text/html; charset=utf-8")
    page = tmp_path / "login.epub"
    page.write_bytes(b"<!doctype html><title>Sign in</title>")
    with pytest.raises(DownloadError, match="not an EPUB"):
        verify(page, "epub", "application/epub+zip")
    cut = tmp_path / "cut.epub"
    cut.write_bytes(epub.read_bytes()[:200])
    with pytest.raises(DownloadError, match="damaged"):
        verify(cut, "epub", "application/epub+zip")
    empty = tmp_path / "empty.epub"
    empty.write_bytes(b"")
    with pytest.raises(DownloadError, match="empty"):
        verify(empty, "epub", "")
    with pytest.raises(DownloadError, match="Kindle"):
        verify(epub, "mobi", "")


def test_finish_renames_the_part_file_without_overwriting(tmp_path):
    folder = tmp_path / "OPDS" / "Cat"
    folder.mkdir(parents=True)
    (folder / "Book.epub.part").write_bytes(b"new")
    (folder / "Book.epub").write_bytes(b"someone else's")
    assert finish(tmp_path, "OPDS/Cat/Book.epub", ".epub") == "OPDS/Cat/Book (2).epub"
    assert (folder / "Book.epub").read_bytes() == b"someone else's"
    assert (folder / "Book (2).epub").read_bytes() == b"new"
    assert not (folder / "Book.epub.part").exists()

    (folder / "Tale.fb2.part").write_bytes(b"zipped")
    assert finish(tmp_path, "OPDS/Cat/Tale.fb2", ".fb2.zip") == "OPDS/Cat/Tale.fb2.zip"


def test_queue_requeues_interrupted_and_clears_finished(tmp_path):
    db = Database(tmp_path / "avid.sqlite3")
    lib = LibraryStore(db).add(str(tmp_path), "Books")
    cat = CatalogStore(db, Secrets(memory=True)).add("https://x.test/opds", "X")
    store = DownloadStore(db)

    def add(entry: str):
        return store.add(
            catalog_id=cat.id,
            catalog_name="X",
            entry_id=entry,
            title=entry,
            authors="",
            url=f"https://x.test/{entry}.epub",
            mime="application/epub+zip",
            fmt="epub",
            library_id=lib.id,
            dest_rel_path=f"OPDS/X/{entry}.epub",
        )

    a, b, c = add("a"), add("b"), add("c")
    store.update(a.id, state="active", bytes_done=10)
    store.update(b.id, state="done")
    store.update(c.id, state="failed", error="server returned 404")
    assert store.requeue_interrupted() == 1
    again = store.get(a.id)
    assert again is not None and (again.state, again.bytes_done) == ("queued", 10)
    failed = store.open_for(cat.id, "c")
    assert failed is not None and failed.state == "failed"
    assert store.open_for(cat.id, "b") is None
    assert store.clear_finished() == 1
    assert [d.entry_id for d in store.list()] == ["a", "c"]
    with pytest.raises(ValueError):
        store.update(a.id, state="exploded")
    with pytest.raises(ValueError):
        store.update(a.id, url="https://elsewhere.test/")
    db.close()


def test_removing_the_catalog_keeps_the_history(tmp_path):
    db = Database(tmp_path / "avid.sqlite3")
    lib = LibraryStore(db).add(str(tmp_path), "Books")
    cat = CatalogStore(db, Secrets(memory=True)).add("https://x.test/opds", "X")
    store = DownloadStore(db)
    item = store.add(
        catalog_id=cat.id,
        catalog_name="X",
        entry_id="e",
        title="T",
        authors="",
        url="https://x.test/t.epub",
        mime="",
        fmt="epub",
        library_id=lib.id,
        dest_rel_path="OPDS/X/T.epub",
    )
    with db.write() as conn:
        conn.execute("DELETE FROM catalogs WHERE id = ?", (cat.id,))
    kept = store.get(item.id)
    assert kept is not None and kept.catalog_id is None and kept.catalog_name == "X"
    db.close()
