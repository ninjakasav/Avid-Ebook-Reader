-- M4 downloads: a persistent queue. A row outlives its catalog (catalog_id becomes
-- NULL) so finished downloads still say where the book went.
CREATE TABLE downloads (
    id            INTEGER PRIMARY KEY,
    catalog_id    INTEGER REFERENCES catalogs(id) ON DELETE SET NULL,
    catalog_name  TEXT NOT NULL DEFAULT '',
    entry_id      TEXT NOT NULL,
    title         TEXT NOT NULL,
    authors       TEXT NOT NULL DEFAULT '',
    url           TEXT NOT NULL,
    mime          TEXT NOT NULL DEFAULT '',
    format        TEXT NOT NULL,
    library_id    INTEGER REFERENCES libraries(id) ON DELETE CASCADE,
    dest_rel_path TEXT NOT NULL DEFAULT '',
    state         TEXT NOT NULL DEFAULT 'queued'
                  CHECK (state IN ('queued', 'active', 'failed', 'done', 'cancelled')),
    bytes_done    INTEGER NOT NULL DEFAULT 0,
    bytes_total   INTEGER,
    error         TEXT NOT NULL DEFAULT '',
    book_id       INTEGER,
    created_at    REAL NOT NULL,
    updated_at    REAL NOT NULL
);
CREATE INDEX downloads_state ON downloads (state, id);
CREATE INDEX downloads_entry ON downloads (catalog_id, entry_id);
