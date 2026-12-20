-- Libraries, books and reading state (M1). Catalog and download tables come in M3/M4.

CREATE TABLE libraries (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    root_path   TEXT NOT NULL UNIQUE,
    use_shelves INTEGER NOT NULL DEFAULT 1,
    watch       INTEGER NOT NULL DEFAULT 0,
    status      TEXT NOT NULL DEFAULT 'ready' CHECK (status IN ('ready', 'scanning', 'offline')),
    sort_order  INTEGER NOT NULL DEFAULT 0,
    last_scan_at REAL,
    created_at  REAL NOT NULL
);

CREATE TABLE books (
    id           INTEGER PRIMARY KEY,
    library_id   INTEGER NOT NULL REFERENCES libraries(id) ON DELETE CASCADE,
    rel_path     TEXT NOT NULL,
    format       TEXT NOT NULL,
    size         INTEGER NOT NULL,
    mtime        REAL NOT NULL,
    fingerprint  TEXT NOT NULL,
    title        TEXT NOT NULL,
    sort_title   TEXT NOT NULL,
    authors      TEXT NOT NULL DEFAULT '',
    series       TEXT,
    series_index REAL,
    language     TEXT,
    identifier   TEXT,
    publisher    TEXT,
    description  TEXT,
    cover_key    TEXT,
    shelf_path   TEXT NOT NULL DEFAULT '',
    added_at     REAL NOT NULL,
    missing      INTEGER NOT NULL DEFAULT 0,
    UNIQUE (library_id, rel_path)
);
CREATE INDEX books_shelf ON books (library_id, shelf_path);
CREATE INDEX books_sort ON books (library_id, sort_title);
CREATE INDEX books_identifier ON books (identifier);
CREATE INDEX books_fingerprint ON books (library_id, fingerprint);

-- Files the last scan found but could not read ("3 files couldn't be read").
CREATE TABLE scan_errors (
    library_id INTEGER NOT NULL REFERENCES libraries(id) ON DELETE CASCADE,
    rel_path   TEXT NOT NULL,
    error      TEXT NOT NULL,
    size       INTEGER NOT NULL,
    mtime      REAL NOT NULL,
    PRIMARY KEY (library_id, rel_path)
);

CREATE TABLE reading_state (
    book_id        INTEGER PRIMARY KEY REFERENCES books(id) ON DELETE CASCADE,
    position       TEXT,
    fraction       REAL NOT NULL DEFAULT 0,
    last_opened_at REAL,
    finished       INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE bookmarks (
    id         INTEGER PRIMARY KEY,
    book_id    INTEGER NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    position   TEXT NOT NULL,
    label      TEXT,
    created_at REAL NOT NULL
);

CREATE TABLE settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);
