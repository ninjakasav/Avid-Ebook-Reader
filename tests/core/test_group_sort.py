"""Publication year, author sort names, language names, sorting and grouping."""

import pytest

from avid.core.covers import CoverCache
from avid.core.db import Database
from avid.core.libraries import LibraryStore, group_books, sort_books
from avid.core.metadata import author_sort_of, read_metadata, year_of
from avid.core.metadata.languages import language_name
from avid.core.scanner import Scanner
from tests.core import books


@pytest.mark.parametrize(
    ("value", "year"),
    [
        ("2013-10-08T06:00:00+00:00", 2013),
        ("1965", 1965),
        ("0101-01-01T00:00:00+00:00", None),
        ("", None),
        (None, None),
        ("circa 1900", None),
    ],
)
def test_year_of(value, year):
    assert year_of(value) == year


@pytest.mark.parametrize(
    ("authors", "key"),
    [
        (["Terry Pratchett"], "Pratchett, Terry"),
        (["Debroy, Bibek"], "Debroy, Bibek"),
        (["Martin Luther King Jr."], "King Jr., Martin Luther"),
        (["Plato"], "Plato"),
        ([], ""),
    ],
)
def test_author_sort_of(authors, key):
    assert author_sort_of(authors) == key


@pytest.mark.parametrize(
    ("code", "name"),
    [
        ("en", "English"),
        ("eng", "English"),
        ("en-GB", "English"),
        ("mar", "Marathi"),
        ("ger", "German"),
        ("deu", "German"),
        ("French", "French"),
        ("und", ""),
        (None, ""),
        ("xx", "XX"),
    ],
)
def test_language_name(code, name):
    assert language_name(code) == name


def test_epub_year_and_file_as(tmp_path):
    path = books.make_epub(tmp_path / "a.epub", date="1969-03-01")
    meta = read_metadata(str(path))
    assert meta.year == 1969
    assert meta.author_sort == "Guin, Ursula K. Le"  # no file-as in the file: a guess


@pytest.fixture
def library(tmp_path):
    db = Database(tmp_path / "avid.sqlite3")
    root = tmp_path / "Books"
    specs = [
        ("Mort", ("Terry Pratchett",), "en", "1987", "Discworld", 4, ("Fantasy", "Humour")),
        ("Sourcery", ("Terry Pratchett",), "eng", "1988", "Discworld", 5, ("Fantasy",)),
        ("Dune", ("Frank Herbert",), "en-US", "1965", "Dune", 1, ("Science Fiction",)),
        ("Shriman Yogi", ("Ranjit Desai",), "mar", None, None, None, ()),
        ("Il nome della rosa", ("Umberto Eco",), "ita", "1980", None, None, ("Mystery",)),
    ]
    for i, (title, authors, lang, date, series, index, subjects) in enumerate(specs):
        books.make_epub(
            root / f"{i}.epub",
            title=title,
            authors=authors,
            language=lang,
            date=date,
            series=series,
            series_index=index,
            subjects=subjects,
            identifier=f"urn:uuid:{i}",
        )
    store = LibraryStore(db)
    lib = store.add(root)
    Scanner(db, CoverCache(tmp_path / "covers"), workers=2).scan(lib.id)
    yield store, lib.id
    db.close()


def titles(items):
    return [b["title"] for b in items]


def test_sorts(library):
    store, lid = library
    works = store.books(lid)
    assert titles(sort_books(works, "title")) == [
        "Dune",
        "Il nome della rosa",
        "Mort",
        "Shriman Yogi",
        "Sourcery",
    ]
    assert titles(sort_books(works, "author")) == [
        "Shriman Yogi",
        "Il nome della rosa",
        "Dune",
        "Mort",
        "Sourcery",
    ]
    assert titles(sort_books(works, "series")) == [
        "Mort",
        "Sourcery",
        "Dune",
        "Il nome della rosa",
        "Shriman Yogi",
    ]
    assert titles(sort_books(works, "year_desc")) == [
        "Sourcery",
        "Mort",
        "Il nome della rosa",
        "Dune",
        "Shriman Yogi",
    ]
    assert titles(sort_books(works, "year_asc"))[:2] == ["Dune", "Il nome della rosa"]


def test_group_by_language_merges_code_forms(library):
    store, lid = library
    groups = group_books(store.books(lid), "language", "year_asc")
    assert [(g.name, titles(g.books)) for g in groups] == [
        ("English", ["Dune", "Mort", "Sourcery"]),
        ("Italian", ["Il nome della rosa"]),
        ("Marathi", ["Shriman Yogi"]),
    ]


def test_group_by_genre_lists_a_book_in_each_genre_and_unknown_last(library):
    store, lid = library
    groups = group_books(store.books(lid), "tags", "title")
    assert [(g.name, len(g.books)) for g in groups] == [
        ("Fantasy", 2),
        ("Humour", 1),
        ("Mystery", 1),
        ("Science Fiction", 1),
        ("No genre", 1),
    ]


def test_group_by_author_uses_sort_name(library):
    store, lid = library
    groups = group_books(store.books(lid), "author", "series")
    assert [g.name for g in groups] == [
        "Ranjit Desai",
        "Umberto Eco",
        "Frank Herbert",
        "Terry Pratchett",
    ]
    assert titles(groups[-1].books) == ["Mort", "Sourcery"]


def test_group_by_series(library):
    store, lid = library
    groups = group_books(store.books(lid), "series", "title")
    assert [g.name for g in groups] == ["Discworld", "Dune", "Not in a series"]


def test_group_and_sort_are_saved_and_checked(library):
    store, lid = library
    store.update(lid, group_by="language", sort_by="year_desc")
    lib = store.get(lid)
    assert (lib.group_by, lib.sort_by) == ("language", "year_desc")
    with pytest.raises(ValueError):
        store.update(lid, group_by="colour")
    with pytest.raises(ValueError):
        store.update(lid, sort_by="size")


def test_co_authored_books_group_under_their_first_author():
    def work(title, authors, author_sort):
        return {
            "title": title,
            "sort_title": title,
            "authors": authors,
            "author_sort": author_sort,
            "series": None,
            "series_index": None,
            "year": None,
        }

    groups = group_books(
        [
            work(
                "SICP",
                "Harold Abelson & Gerald Jay Sussman",
                "Abelson, Harold & Sussman, Gerald Jay",
            ),
            work("Notes", "Harold Abelson", "Abelson, Harold"),
        ],
        "author",
        "title",
    )
    assert [(g.name, titles(g.books)) for g in groups] == [("Harold Abelson", ["Notes", "SICP"])]
