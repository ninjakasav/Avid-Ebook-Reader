"""DictListModel tells views what changed instead of resetting them."""

import pytest

from avid.ui.models import DictListModel


class Rows(DictListModel):
    ROLES = ("key", "value")


def rows(*keys, value=0):
    return [{"key": k, "value": value} for k in keys]


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (rows("a", "b", "c", "d"), rows("a", "d")),  # fold a group
        (rows("a", "d"), rows("a", "b", "c", "d")),  # unfold it
        (rows("a", "b"), [{"key": "a", "value": 1}, {"key": "b", "value": 0}]),  # one changed
        (rows("a", "b", "c"), rows("x", "y")),  # everything new
        ([], rows("a")),
        (rows("a"), []),
    ],
)
def test_set_rows_never_resets(qapp, before, after):
    model = Rows()
    model.set_rows(before)
    resets = []
    model.modelReset.connect(lambda: resets.append(1))
    model.set_rows(after)
    assert model.rows == after
    assert model.rowCount() == len(after)
    assert resets == []


def test_folding_removes_only_the_groups_rows(qapp):
    model = Rows()
    model.set_rows(rows("h1", "r1", "r2", "h2", "r3"))
    removed, changed = [], []
    model.rowsRemoved.connect(lambda _p, first, last: removed.append((first, last)))
    model.dataChanged.connect(lambda tl, br, _r=None: changed.append((tl.row(), br.row())))
    model.set_rows([{"key": "h1", "value": 1}, *rows("h2", "r3")])  # h1 now collapsed
    assert changed == [(0, 0)]
    assert removed == [(1, 2)]
