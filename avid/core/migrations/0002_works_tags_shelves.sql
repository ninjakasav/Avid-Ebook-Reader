-- Formats of one book grouped into a work; tags; shelves from folders, series or tags;
-- the format a library or a single book opens in.

ALTER TABLE libraries ADD COLUMN shelf_source TEXT NOT NULL DEFAULT 'folders'
    CHECK (shelf_source IN ('folders', 'series', 'tags', 'none'));
UPDATE libraries SET shelf_source = 'none' WHERE use_shelves = 0;
ALTER TABLE libraries ADD COLUMN preferred_format TEXT NOT NULL DEFAULT 'epub';

-- work_hint is what the file says about its book (an identifier, or title + author);
-- work_key is the grouping the scanner settles on from hints, identifiers and file names.
ALTER TABLE books ADD COLUMN work_hint TEXT NOT NULL DEFAULT '';
ALTER TABLE books ADD COLUMN work_key TEXT NOT NULL DEFAULT '';
CREATE INDEX books_work ON books (library_id, work_key);

CREATE TABLE book_tags (
    book_id INTEGER NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    tag     TEXT NOT NULL,
    PRIMARY KEY (book_id, tag)
);
CREATE INDEX book_tags_tag ON book_tags (tag);

-- "Open as": the format one book opens in, overriding its library's preferred format.
CREATE TABLE work_formats (
    library_id INTEGER NOT NULL REFERENCES libraries(id) ON DELETE CASCADE,
    work_key   TEXT NOT NULL,
    format     TEXT NOT NULL,
    PRIMARY KEY (library_id, work_key)
);
