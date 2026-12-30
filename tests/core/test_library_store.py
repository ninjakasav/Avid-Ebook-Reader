import pytest

from avid.core import db as db_module
from avid.core.annotsync.links import LinkStore
from avid.core.db import Database
from avid.core.libraries import LibraryError, LibraryStore, display_path


@pytest.fixture
def store(tmp_path):
    db = Database(tmp_path / "avid.sqlite3")
    yield LibraryStore(db)
    db.close()


def test_migrations_are_applied_once(tmp_path):
    db = Database(tmp_path / "x.sqlite3")
    assert db.schema_version == 10
    db.close()
    db = Database(tmp_path / "x.sqlite3")
    assert db.schema_version == 10
    db.close()


def test_highlight_links_survive_their_migration(tmp_path, monkeypatch):
    every = db_module._migrations()
    monkeypatch.setattr(db_module, "_migrations", lambda: [m for m in every if m[0] <= 8])
    db = Database(tmp_path / "x.sqlite3")
    with db.write() as conn:
        conn.execute("INSERT INTO libraries (name, root_path, created_at) VALUES ('L', '/l', 0)")
        conn.execute(
            "INSERT INTO books (library_id, rel_path, format, size, mtime, fingerprint, title,"
            " sort_title, added_at) VALUES (1, 'a.epub', 'epub', 1, 1, 'f', 'B', 'b', 0)"
        )
        conn.execute("INSERT INTO annotation_links VALUES (1, 'a', 7, 'u', 2, 'd', 's', 'e', '{}')")
    db.close()
    monkeypatch.undo()
    db = Database(tmp_path / "x.sqlite3")
    link = LinkStore(db).links(1, "a")["u"]
    assert (link.server_id, link.version, link.datetime) == (7, 2, "d")
    assert (link.start, link.end, link.deleted) == ("s", "e", "")
    db.close()


def test_add_defaults_name_to_folder(store, tmp_path):
    (tmp_path / "Comics").mkdir()
    lib = store.add(tmp_path / "Comics")
    assert lib.name == "Comics"
    assert lib.use_shelves and not lib.watch
    assert lib.status == "ready"


@pytest.mark.parametrize(
    ("second", "message"),
    [("Books", "already"), ("Books/Fiction", "inside"), (".", "contains")],
)
def test_overlapping_libraries_are_rejected(store, tmp_path, second, message):
    (tmp_path / "Books" / "Fiction").mkdir(parents=True)
    store.add(tmp_path / "Books")
    with pytest.raises(LibraryError, match=message):
        store.add(tmp_path / second)


def test_missing_folder_is_rejected(store, tmp_path):
    with pytest.raises(LibraryError):
        store.add(tmp_path / "nope")


def test_sibling_with_common_prefix_is_allowed(store, tmp_path):
    (tmp_path / "Books").mkdir()
    (tmp_path / "Books2").mkdir()
    store.add(tmp_path / "Books")
    store.add(tmp_path / "Books2")
    assert [lib.name for lib in store.list()] == ["Books", "Books2"]


def test_remove_keeps_files(store, tmp_path):
    folder = tmp_path / "Books"
    folder.mkdir()
    (folder / "a.epub").write_bytes(b"x")
    lib = store.add(folder)
    store.remove(lib.id)
    assert store.list() == []
    assert (folder / "a.epub").exists()


def test_settings_round_trip(store):
    store.db.set_setting("k", "v")
    store.db.set_setting("k", "w")
    assert store.db.get_setting("k") == "w"
    assert store.db.get_setting("missing", "d") == "d"


def test_display_path(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    assert display_path(str(tmp_path / "Books")) == "~/Books"
    assert display_path("/mnt/nas/books") == "/mnt/nas/books"
