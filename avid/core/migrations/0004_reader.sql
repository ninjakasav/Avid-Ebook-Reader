-- M2 reader: bookmarks remember where they are in the book, for sorting and the
-- bottom bar. `label` holds the chapter title at the bookmark.
ALTER TABLE bookmarks ADD COLUMN fraction REAL NOT NULL DEFAULT 0;
CREATE INDEX bookmarks_book ON bookmarks(book_id, fraction);
