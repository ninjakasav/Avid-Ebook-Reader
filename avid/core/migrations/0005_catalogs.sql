-- M3 OPDS catalogs. Passwords are not here: they live in the system keyring under
-- service "avid", key "catalog:<id>" (avid/core/opds/catalogs.py).
CREATE TABLE catalogs (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    url         TEXT NOT NULL UNIQUE,
    version     TEXT NOT NULL DEFAULT '',
    auth        TEXT NOT NULL DEFAULT 'none' CHECK (auth IN ('none', 'basic')),
    username    TEXT NOT NULL DEFAULT '',
    status      TEXT NOT NULL DEFAULT 'ok' CHECK (status IN ('ok', 'locked', 'error')),
    error       TEXT NOT NULL DEFAULT '',
    last_ok_at  REAL,
    sort_order  INTEGER NOT NULL DEFAULT 0,
    created_at  REAL NOT NULL
);
