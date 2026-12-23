"""List models the QML views bind to. Rows are plain dicts; roles are their keys."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any, ClassVar

from PySide6.QtCore import (
    Property,
    QAbstractListModel,
    QByteArray,
    QModelIndex,
    QPersistentModelIndex,
    Signal,
    Slot,
)

Index = QModelIndex | QPersistentModelIndex


class DictListModel(QAbstractListModel):
    """A list of dicts. Subclasses name their roles; each role is a dict key."""

    ROLES: ClassVar[Sequence[str]] = ()
    countChanged = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._rows: list[dict[str, Any]] = []
        self._role_ids = {name: 0x0101 + i for i, name in enumerate(self.ROLES)}
        self._role_names = {i: name for name, i in self._role_ids.items()}

    # Qt API
    def roleNames(self) -> dict[int, QByteArray]:
        return {i: QByteArray(name.encode()) for i, name in self._role_names.items()}

    def rowCount(self, parent: Index = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self._rows)

    def data(self, index: Index, role: int = 0) -> Any:
        if not index.isValid() or not 0 <= index.row() < len(self._rows):
            return None
        name = self._role_names.get(role)
        return self._rows[index.row()].get(name) if name else None

    # Python API
    @property
    def rows(self) -> list[dict[str, Any]]:
        return self._rows

    def set_rows(self, rows: Iterable[dict[str, Any]]) -> None:
        """Replace the rows, telling views only what changed.

        Rows equal at the start and end are kept; between them, rows changed in place
        are updated and the rest removed or inserted. A model reset would send views
        back to the top, so folding a group or refreshing during a scan kept jumping.
        """
        new = list(rows)
        old = self._rows
        start = 0
        while start < len(old) and start < len(new) and old[start] == new[start]:
            start += 1
        end_old, end_new = len(old), len(new)
        while end_old > start and end_new > start and old[end_old - 1] == new[end_new - 1]:
            end_old -= 1
            end_new -= 1
        changed = min(end_old, end_new) - start  # rows that are replaced in place
        if changed > 0:
            for row in range(start, start + changed):
                old[row] = new[row]
            self.dataChanged.emit(self.index(start, 0), self.index(start + changed - 1, 0))
        first = start + max(changed, 0)
        if end_old > first:  # fewer rows now
            self.beginRemoveRows(QModelIndex(), first, end_old - 1)
            del old[first:end_old]
            self.endRemoveRows()
        elif end_new > first:  # more rows now
            self.beginInsertRows(QModelIndex(), first, end_new - 1)
            old[first:first] = new[first:end_new]
            self.endInsertRows()
        if len(old) != len(new) or old != new:  # can't happen; keep the model right anyway
            self.beginResetModel()
            self._rows = new
            self.endResetModel()
        self.countChanged.emit()

    def update_where(self, key: str, value: Any, **changes: Any) -> None:
        roles = [self._role_ids[k] for k in changes if k in self._role_ids]
        for row, item in enumerate(self._rows):
            if item.get(key) == value:
                item.update(changes)
                idx = self.index(row, 0)
                self.dataChanged.emit(idx, idx, roles)

    def _count(self) -> int:
        return len(self._rows)

    count: int = Property(int, _count, notify=countChanged)  # type: ignore

    @Slot(int, result="QVariantMap")
    def get(self, row: int) -> dict[str, Any]:
        return dict(self._rows[row]) if 0 <= row < len(self._rows) else {}


class LibraryListModel(DictListModel):
    ROLES = (
        "libraryId",
        "name",
        "rootPath",
        "displayPath",
        "status",
        "bookCount",
        "openedCount",
        "errorCount",
        "useShelves",
        "shelfSource",
        "preferredFormat",
        "watch",
        "scanDone",
        "scanTotal",
    )


class ShelfListModel(DictListModel):
    """The visible rows of the shelf tree, flattened: depth says how far to indent."""

    ROLES = ("path", "name", "count", "depth", "hasChildren", "expanded")


class BookListModel(DictListModel):
    ROLES = (
        "bookId",
        "title",
        "authors",
        "coverSource",
        "fraction",
        "opened",
        "paletteIndex",
        "format",
        "relPath",
        "workKey",
        "formats",
        "formatsText",
        "formatOverride",
        "year",
        "series",
        "seriesIndex",
        "language",
        "highlights",
        "notes",
    )


class BookRowsModel(DictListModel):
    """Rows of the grouped view. A 'header' row names a group; a 'books' row holds up
    to a row's worth of BookListModel-style dicts in `books`."""

    ROLES = ("kind", "groupKey", "title", "count", "collapsed", "books")


class ContinueReadingModel(DictListModel):
    ROLES = ("bookId", "title", "authors", "coverSource", "fraction", "paletteIndex")
