"""Formats grouped into books, tags, Calibre sidecars, shelf sources and 'Open as'."""

import pytest

from avid.core.covers import CoverCache
from avid.core.db import Database
from avid.core.libraries import LibraryStore, format_order
from avid.core.metadata import clean_tags, read_metadata
from avid.core.scanner import Scanner, identity_hint
from tests.core import books

SIDECAR = """<?xml version='1.0' encoding='utf-8'?>
<package xmlns="http://www.idpf.org/2007/opf" unique-identifier="uuid_id" version="2.0">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:opf="http://www.idpf.org/2007/opf">
    <dc:identifier opf:scheme="calibre" id="calibre_id">7</dc:identifier>
    <dc:identifier opf:scheme="uuid" id="uuid_id">{uuid}</dc:identifier>
    <dc:title>{title}</dc:title>
    <dc:creator opf:file-as="Pratchett, Terry" opf:role="aut">Terry Pratchett</dc:creator>
    <dc:subject>Fantasy</dc:subject>
    <dc:subject>Humour</dc:subject>
    <dc:subject>Fiction / Satire</dc:subject>
    <meta name="calibre:series" content="Discworld"/>
    <meta name="calibre:series_index" content="{index}"/>
  </metadata>
</package>"""


def calibre_book(root, title, index, formats=("epub", "kepub", "fb2")):
    """A Calibre-style folder: Author/Title (id)/Title - Author.<fmt>, metadata.opf, cover."""
    folder = root / "Terry Pratchett" / f"{title} ({index})"
    uuid = f"00000000-0000-0000-0000-{index:012d}"
    for fmt in formats:
        path = folder / f"{title} - Terry Pratchett.{fmt}"
        if fmt == "fb2":
            books.make_fb2(path, title="untitled scan", first="", last="")
        else:
            # The files' own metadata is poorer than Calibre's, on purpose.
            books.make_epub(
                path, title=title.lower(), authors=("Unknown",), identifier=f"urn:uuid:{uuid}"
            )
    (folder / "metadata.opf").write_text(SIDECAR.format(uuid=uuid, title=title, index=index))
    (folder / "cover.jpg").write_bytes(books.jpeg("#123456"))
    return folder


@pytest.fixture
def env(tmp_path):
    db = Database(tmp_path / "avid.sqlite3")
    root = tmp_path / "Books"
    root.mkdir()
    yield LibraryStore(db), Scanner(db, CoverCache(tmp_path / "covers"), workers=2), root
    db.close()


def test_sidecar_wins_over_the_files_own_metadata(tmp_path):
    folder = calibre_book(tmp_path, "Mort", 4, formats=("fb2",))
    meta = read_metadata(str(next(folder.glob("*.fb2"))))
    assert meta.title == "Mort"
    assert meta.authors == ["Terry Pratchett"]
    assert (meta.series, meta.series_index) == ("Discworld", 4.0)
    assert meta.tags == ["Fantasy", "Humour", "Fiction/Satire"]
    assert meta.cover == books.jpeg("#123456")
    assert meta.work_hint == "id:urn:uuid:00000000-0000-0000-0000-000000000004"


def test_epub_subjects_become_tags(tmp_path):
    path = books.make_epub(tmp_path / "a.epub")
    # make_epub has no subjects; add them by rewriting the OPF.
    import zipfile

    with zipfile.ZipFile(path) as z:
        files = {n: z.read(n) for n in z.namelist()}
    opf = (
        files["OEBPS/content.opf"]
        .decode()
        .replace(
            "<dc:language>",
            "<dc:subject>Science Fiction</dc:subject>"
            "<dc:subject> science  fiction </dc:subject><dc:subject>Classics</dc:subject>"
            "<dc:language>",
        )
    )
    files["OEBPS/content.opf"] = opf.encode()
    with zipfile.ZipFile(path, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    assert read_metadata(str(path)).tags == ["Science Fiction", "Classics"]


def test_clean_tags():
    assert clean_tags(["FICTION / Fantasy / Epic", " Humour ", "humour", ""]) == [
        "FICTION/Fantasy/Epic",
        "Humour",
    ]


def test_identity_hint_ignores_name_order_and_articles():
    assert identity_hint("The Colour of Magic", ["Pratchett, Terry"]) == identity_hint(
        "Colour of Magic", ["Terry Pratchett"]
    )


def test_formats_of_one_book_are_grouped(env):
    store, scanner, root = env
    calibre_book(root, "Mort", 4)
    calibre_book(root, "Guards! Guards!", 8, formats=("epub",))
    # Same folder and name, no shared metadata: still one book.
    books.make_epub(
        root / "Loose" / "Dune.epub",
        title="Dune",
        authors=("Frank Herbert",),
        identifier="urn:uuid:dune-epub",
    )
    books.make_fb2(root / "Loose" / "Dune.fb2", title="", first="", last="")
    lib = store.add(root)
    scanner.scan(lib.id)

    works = store.books(lib.id)
    assert [w["title"] for w in works] == ["Dune", "Guards! Guards!", "Mort"]
    assert store.get(lib.id).book_count == 3
    mort = works[2]
    assert mort["formats"] == ["epub", "kepub", "fb2"]
    assert mort["format"] == "epub"  # libraries default to EPUB
    assert len(mort["files"]) == 3
    assert works[0]["formats"] == ["epub", "fb2"]


def test_library_and_book_format_choice(env):
    store, scanner, root = env
    calibre_book(root, "Mort", 4)
    lib = store.add(root)
    scanner.scan(lib.id)
    store.update(lib.id, preferred_format="fb2")
    mort = store.books(lib.id)[0]
    assert mort["format"] == "fb2"
    store.set_book_format(lib.id, mort["work_key"], "kepub")
    assert store.books(lib.id)[0]["format"] == "kepub"
    assert store.books(lib.id)[0]["format_override"] == "kepub"
    store.set_book_format(lib.id, mort["work_key"], None)
    assert store.books(lib.id)[0]["format"] == "fb2"


def test_progress_comes_from_the_format_read_last(env):
    store, scanner, root = env
    calibre_book(root, "Mort", 4)
    lib = store.add(root)
    scanner.scan(lib.id)
    mort = store.books(lib.id)[0]
    fb2_id = next(i for i in mort["files"] if store.book_path(i).endswith(".fb2"))
    store.set_progress(fb2_id, 0.25)
    mort = store.books(lib.id)[0]
    assert (mort["format"], mort["fraction"], mort["opened"]) == ("epub", 0.25, True)
    assert store.get(lib.id).opened_count == 1


def test_series_shelves_sort_by_series_number(env):
    store, scanner, root = env
    for title, index in [("Mort", 4), ("The Colour of Magic", 1), ("Sourcery", 5)]:
        calibre_book(root, title, index, formats=("epub",))
    books.make_epub(root / "Other" / "standalone.epub", title="Standalone", identifier="urn:x")
    lib = store.add(root, shelf_source="series")
    scanner.scan(lib.id)
    tree = store.shelves(lib.id)
    assert [(s.name, s.count) for s in tree.children] == [("Discworld", 3)]
    assert tree.count == 4
    store_books = store.books(lib.id, "Discworld")
    assert [b["title"] for b in store_books] == ["The Colour of Magic", "Mort", "Sourcery"]


def test_tag_shelves_nest_and_count_books_once(env):
    store, scanner, root = env
    calibre_book(root, "Mort", 4)  # three formats, one book
    lib = store.add(root, shelf_source="tags")
    scanner.scan(lib.id)
    flat = {s.path: s.count for s, _ in store.shelves(lib.id).walk()}
    assert flat == {"": 1, "Fantasy": 1, "Humour": 1, "Fiction": 1, "Fiction/Satire": 1}
    assert [b["title"] for b in store.books(lib.id, "Fiction")] == ["Mort"]
    assert store.books(lib.id, "Horror") == []


def test_switching_shelf_source_needs_no_rescan(env):
    store, scanner, root = env
    calibre_book(root, "Mort", 4)
    lib = store.add(root)
    scanner.scan(lib.id)
    assert [s.name for s in store.shelves(lib.id).children] == ["Terry Pratchett"]
    store.update(lib.id, shelf_source="series")
    assert [s.name for s in store.shelves(lib.id).children] == ["Discworld"]
    store.update(lib.id, shelf_source="none")
    assert store.shelves(lib.id).children == []
    with pytest.raises(ValueError):
        store.update(lib.id, shelf_source="colour")


def test_format_order():
    assert format_order()[:2] == ["epub", "kepub"]
    assert format_order("fb2", "mobi")[:3] == ["mobi", "fb2", "epub"]
