-- M9: what sending highlights needs.
--
-- The XPointer of a highlight's end (`xpointer` is its start), and links by annotation:
-- one sent from here has no `server_id` until the server mentions it again, and is known
-- to it by `datetime` and `pos0`, which are saved before it is sent for the first time.
ALTER TABLE annotations ADD COLUMN xpointer_end TEXT;

ALTER TABLE annotation_links RENAME TO annotation_links_8;
CREATE TABLE annotation_links (
    book_id   INTEGER NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    account   TEXT NOT NULL,
    uid       TEXT NOT NULL,
    server_id INTEGER,
    version   INTEGER NOT NULL DEFAULT 0,
    datetime  TEXT NOT NULL DEFAULT '',
    pos0      TEXT NOT NULL DEFAULT '',
    pos1      TEXT NOT NULL DEFAULT '',
    base      TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (book_id, account, uid)
);
INSERT INTO annotation_links
    SELECT book_id, account, uid, server_id, version, datetime, pos0, pos1, base
    FROM annotation_links_8;
DROP TABLE annotation_links_8;
