"""Typed access to the ``settings`` table, which holds text.

A :class:`Setting` is one key with its type and default. Declared on a class with a ``db``
attribute, it reads and writes like a plain attribute::

    class AppSettings:
        notes_auto = Flag("notes.auto", default=True)

    AppSettings(db).notes_auto = False

Stored text that makes no sense, from a damaged file or another version, reads as the
default. Avid's own settings are listed in ``avid/ui/settings.py``.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping
from typing import Protocol, Self, overload

from avid.core.db import Database


class HasDatabase(Protocol):
    @property
    def db(self) -> Database: ...


class Setting[T]:
    def __init__(self, key: str, default: T) -> None:
        self.key = key
        self.default = default

    def parse(self, stored: str) -> T:
        """The value for this text. Raises ValueError when it isn't one."""
        raise NotImplementedError

    def text(self, value: T) -> str:
        """What to store for `value`; "" stores nothing, so the default applies."""
        return str(value)

    def read(self, db: Database) -> T:
        stored = db.get_setting(self.key)
        if not stored:
            return self.default
        try:
            return self.parse(stored)
        except ValueError:
            return self.default

    def write(self, db: Database, value: T) -> None:
        db.set_setting(self.key, self.text(value) or None)

    @overload
    def __get__(self, owner: None, kind: type) -> Self: ...
    @overload
    def __get__(self, owner: HasDatabase, kind: type) -> T: ...
    def __get__(self, owner: HasDatabase | None, kind: type) -> Self | T:
        return self if owner is None else self.read(owner.db)

    def __set__(self, owner: HasDatabase, value: T) -> None:
        self.write(owner.db, value)


class Text(Setting[str]):
    def __init__(
        self, key: str, default: str = "", valid: Callable[[str], bool] | None = None
    ) -> None:
        super().__init__(key, default)
        self._valid = valid

    def parse(self, stored: str) -> str:
        if self._valid is not None and not self._valid(stored):
            raise ValueError(stored)
        return stored


class Choice(Setting[str]):
    """One of a few names. `renamed` maps names from older versions to today's."""

    def __init__(
        self,
        key: str,
        choices: Collection[str],
        default: str = "",
        renamed: Mapping[str, str] | None = None,
    ) -> None:
        super().__init__(key, default)
        self.choices = choices
        self._renamed = renamed or {}

    def parse(self, stored: str) -> str:
        name = self._renamed.get(stored, stored)
        if name not in self.choices:
            raise ValueError(stored)
        return name

    def text(self, value: str) -> str:
        if value and value not in self.choices:
            raise ValueError(f"{value!r} is not a choice for {self.key}")
        return value


class Flag(Setting[bool]):
    def __init__(self, key: str, default: bool = False) -> None:
        super().__init__(key, default)

    def parse(self, stored: str) -> bool:
        return stored == "true"

    def text(self, value: bool) -> str:
        return "true" if value else "false"


class Number(Setting[float]):
    """A number from `low` to `high`; outside them it reads as the default."""

    def __init__(self, key: str, default: float, low: float, high: float) -> None:
        super().__init__(key, default)
        self.low = low
        self.high = high

    def parse(self, stored: str) -> float:
        value = float(stored)
        if not self.low <= value <= self.high:
            raise ValueError(stored)
        return value


class RowId(Setting[int]):
    """The id of a row in another table, or -1."""

    def __init__(self, key: str) -> None:
        super().__init__(key, -1)

    def parse(self, stored: str) -> int:
        return int(stored)
