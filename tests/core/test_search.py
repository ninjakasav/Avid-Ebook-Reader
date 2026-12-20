import pytest

from avid.core.search import SearchIndex, distance, normalise

BOOKS = [
    {"title": "Mort", "series": "Discworld", "authors": "Terry Pratchett"},
    {
        "title": "Harry Potter and the Philosopher's Stone",
        "series": "Harry Potter",
        "authors": "J. K. Rowling",
    },
    {
        "title": "Rashōmon and Seventeen Other Stories",
        "series": None,
        "authors": "Ryūnosuke Akutagawa",
    },
    {"title": "Effective Modern C++", "series": None, "authors": "Scott Meyers"},
    {"title": "Dune Messiah", "series": "Dune", "authors": "Frank Herbert"},
    {"title": "Dune", "series": "Dune", "authors": "Frank Herbert"},
    {"title": "Good Omens", "series": None, "authors": "Terry Pratchett & Neil Gaiman"},
]


def titles(query):
    return [b["title"] for b, _ in SearchIndex(BOOKS).search(query)]


def test_normalise():
    assert normalise("Ryūnosuke  AKUTAGAWA!") == "ryunosuke akutagawa"
    assert normalise("Effective C++") == "effective c++"


@pytest.mark.parametrize(
    ("query", "first"),
    [
        ("mort", "Mort"),
        ("discworld", "Mort"),  # series
        ("pratchett omens", "Good Omens"),  # words from two fields
        ("prat", "Mort"),  # start of a word
        ("pratchet", "Mort"),  # still typing
        ("prachett", "Mort"),  # a letter missing
        ("partchett", "Mort"),  # two letters swapped
        ("ryunosuke", "Rashōmon and Seventeen Other Stories"),  # no accents needed
        ("hp", "Harry Potter and the Philosopher's Stone"),  # initials
        ("c++", "Effective Modern C++"),
        ("dune", "Dune"),  # exact title first, then the series
    ],
)
def test_finds(query, first):
    assert titles(query)[0] == first


def test_every_word_must_match():
    assert titles("dune herbert") == ["Dune", "Dune Messiah"]
    assert titles("dune rowling") == []


def test_short_words_need_no_typos():
    assert titles("mrt") == []  # too short to allow a typo, and no word starts with it


def test_unrelated_words_do_not_match():
    assert titles("xyzzy") == []
    assert titles("kitchen") == []


def test_empty_query_returns_everything_in_order():
    assert titles("  ") == [b["title"] for b in BOOKS]


def test_terry_finds_both_of_his_books():
    assert set(titles("terry")) == {"Mort", "Good Omens"}


@pytest.mark.parametrize(
    ("a", "b", "d"),
    [("kitten", "sitting", 3), ("abcd", "abdc", 1), ("abc", "abc", 0), ("abc", "", 3)],
)
def test_distance(a, b, d):
    assert distance(a, b, 5) == d
    assert distance(a, b, 0) == min(d, 1)
