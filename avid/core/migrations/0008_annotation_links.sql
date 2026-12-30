-- M9: which of a sync server's highlights each highlight here is.
--
-- `uid` is the annotation's; there is no foreign key, because a link outlives its
-- annotation: that is how a highlight deleted here is told from one never received.
-- `account` is user and server, `base` the highlight as the server last had it (the
-- common ancestor when both sides change). `datetime` and `pos0` are its identity there
-- and are kept exactly as they came.
CREATE TABLE annotation_links (
    book_id   INTEGER NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    account   TEXT NOT NULL,
    server_id INTEGER NOT NULL,
    uid       TEXT NOT NULL,
    version   INTEGER NOT NULL,
    datetime  TEXT NOT NULL DEFAULT '',
    pos0      TEXT NOT NULL DEFAULT '',
    pos1      TEXT NOT NULL DEFAULT '',
    base      TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (book_id, account, server_id)
);
