from avid.core.covers import CoverCache
from avid.core.db import Database
from avid.core.libraries import LibraryStore
from avid.core.reading import FINISHED, ReadingStore
from avid.core.scanner import Scanner
from tests.core import books


def store_with_book(tmp_path):
    db = Database(tmp_path / "avid.sqlite3")
    books.make_epub(tmp_path / "Books" / "a.epub")
    lib = LibraryStore(db).add(tmp_path / "Books")
    Scanner(db, CoverCache(tmp_path / "covers"), workers=1).scan(lib.id)
    book_id = db.query("SELECT id FROM books")[0][0]
    return db, ReadingStore(db), book_id


def test_progress_is_saved_and_read_back(tmp_path):
    db, reading, book = store_with_book(tmp_path)
    assert reading.state(book) is None
    reading.save(book, "epubcfi(/6/4!/4/2,/1:0,/3:20)", 0.25)
    state = reading.state(book)
    assert state is not None
    assert state.position == "epubcfi(/6/4!/4/2,/1:0,/3:20)"
    assert state.fraction == 0.25
    assert not state.finished
    assert state.last_opened_at is not None
    db.close()


def test_reaching_the_end_finishes_the_book(tmp_path):
    db, reading, book = store_with_book(tmp_path)
    reading.save(book, "page:300", FINISHED)
    state = reading.state(book)
    assert state is not None and state.finished
    reading.save(book, "page:1", 2.0)  # clamped
    state = reading.state(book)
    assert state is not None and state.fraction == 1.0
    db.close()


def test_opening_keeps_the_position(tmp_path):
    db, reading, book = store_with_book(tmp_path)
    reading.save(book, "page:4", 0.5)
    reading.mark_opened(book)
    state = reading.state(book)
    assert state is not None and state.position == "page:4" and state.fraction == 0.5
    db.close()


def test_opening_an_unread_book_lists_it_in_continue_reading(tmp_path):
    db, reading, book = store_with_book(tmp_path)
    reading.mark_opened(book)
    assert [b["id"] for b in LibraryStore(db).continue_reading()] == [book]
    db.close()


def test_bookmarks_sort_by_position_and_do_not_repeat(tmp_path):
    db, reading, book = store_with_book(tmp_path)
    late = reading.add_bookmark(book, "page:90", 0.9, "Epilogue")
    early = reading.add_bookmark(book, "page:10", 0.1, "Chapter 1")
    assert reading.add_bookmark(book, "page:10", 0.1, "again") == early
    assert [b.id for b in reading.bookmarks(book)] == [early, late]
    assert reading.bookmarks(book)[0].label == "Chapter 1"
    reading.remove_bookmark(early)
    assert [b.id for b in reading.bookmarks(book)] == [late]
    db.close()


def test_bookmarks_go_with_their_book(tmp_path):
    db, reading, book = store_with_book(tmp_path)
    reading.add_bookmark(book, "page:3", 0.3)
    with db.write() as conn:
        conn.execute("DELETE FROM books WHERE id = ?", (book,))
    assert reading.bookmarks(book) == []
    db.close()
