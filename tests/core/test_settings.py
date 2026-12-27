"""Typed settings: what stored text reads as, and what is stored."""

from __future__ import annotations

import pytest

from avid.core.db import Database
from avid.core.settings import Choice, Flag, Number, RowId, Text


class Sample:
    __slots__ = ("db",)
    name = Text("name", "nobody")
    color = Choice("color", ("red", "blue"), "red", renamed={"navy": "blue"})
    on = Flag("on", default=True)
    size = Number("size", 16.5, 10, 40)
    row = RowId("row")

    def __init__(self, db: Database) -> None:
        self.db = db


@pytest.fixture
def db(tmp_path):
    db = Database(tmp_path / "avid.sqlite3")
    yield db
    db.close()


def test_defaults_then_what_was_set(db):
    s = Sample(db)
    assert (s.name, s.color, s.on, s.size, s.row) == ("nobody", "red", True, 16.5, -1)
    s.name, s.color, s.on, s.size, s.row = "ann", "blue", False, 18, 3
    again = Sample(db)
    assert (again.name, again.color, again.on, again.size, again.row) == (
        "ann",
        "blue",
        False,
        18,
        3,
    )
    assert db.get_setting("on") == "false"
    s.name = ""  # back to the default
    assert s.name == "nobody" and db.get_setting("name") is None


@pytest.mark.parametrize(
    ("key", "stored", "value"),
    [
        ("color", "green", "red"),
        ("color", "navy", "blue"),
        ("color", "", "red"),
        ("size", "big", 16.5),
        ("size", "nan", 16.5),
        ("size", "99", 16.5),
        ("row", "junk", -1),
        ("on", "", True),
        ("on", "junk", False),
    ],
)
def test_stored_text_that_makes_no_sense_reads_as_the_default(db, key, stored, value):
    db.set_setting(key, stored)
    assert getattr(Sample(db), key) == value


def test_mistakes_in_the_code_are_errors(db):
    s = Sample(db)
    with pytest.raises(ValueError):
        s.color = "green"
    with pytest.raises(AttributeError):
        s.colour = "blue"  # type: ignore
