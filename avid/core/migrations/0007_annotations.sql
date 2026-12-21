-- M8: highlights and notes, and the link from each book to its note on a note server.
--
-- `uid` is the annotation's id everywhere (the note server's document carries it), so
-- an annotation keeps its identity across devices. `deleted_at` marks one deleted here
-- until the next sync has taken it off the server too.
CREATE TABLE annotations (
    id         INTEGER PRIMARY KEY,
    book_id    INTEGER NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    uid        TEXT NOT NULL UNIQUE,
    kind       TEXT NOT NULL CHECK (kind IN ('highlight', 'note')),
    cfi        TEXT,
    xpointer   TEXT,
    quote      TEXT NOT NULL DEFAULT '',
    body       TEXT NOT NULL DEFAULT '',
    color      TEXT NOT NULL DEFAULT 'yellow',
    chapter    TEXT NOT NULL DEFAULT '',
    page       INTEGER NOT NULL DEFAULT 0,
    fraction   REAL NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    deleted_at REAL
);
CREATE INDEX annotations_book ON annotations(book_id, fraction);

-- One note per book on the note service. `base` is the document as last synced, the
-- common ancestor for merging the next time both sides have changed.
CREATE TABLE note_links (
    book_id           INTEGER PRIMARY KEY REFERENCES books(id) ON DELETE CASCADE,
    service           TEXT NOT NULL,
    remote_id         TEXT NOT NULL,
    remote_updated_at TEXT NOT NULL DEFAULT '',
    base              TEXT NOT NULL DEFAULT '',
    synced_at         REAL NOT NULL DEFAULT 0
);
