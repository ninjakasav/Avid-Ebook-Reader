"""The reader's keyboard shortcuts, in one table.

Two places listen for them: ReaderView.qml while the interface has the keyboard, and
reader.js while the page has it. Both get their keys from here and answer with the
action's name, which ReaderView.act() carries out.
"""

from __future__ import annotations

from PySide6.QtGui import QKeySequence

_Standard = QKeySequence.StandardKey

# Action, its keys, and the desktop's own keys for the same thing.
READER_SHORTCUTS: tuple[tuple[str, tuple[str, ...], QKeySequence.StandardKey | None], ...] = (
    ("back", ("Escape",), None),
    ("fullScreen", ("F11",), None),
    ("bookmark", ("Ctrl+B",), None),
    ("notes", ("Ctrl+Shift+N",), None),
    ("bigger", ("Ctrl+=", "Ctrl++"), _Standard.ZoomIn),
    ("smaller", ("Ctrl+-", "Ctrl+_"), _Standard.ZoomOut),
    ("resetSize", ("Ctrl+0",), None),
    ("search", ("Ctrl+F",), _Standard.Find),
    ("page", ("Ctrl+G",), None),
)


def reader_shortcuts() -> list[tuple[str, list[str]]]:
    """Each action with its key sequences, the desktop's included."""
    result = []
    for action, keys, standard in READER_SHORTCUTS:
        extra = QKeySequence.keyBindings(standard) if standard is not None else []
        named = [s.toString(QKeySequence.SequenceFormat.PortableText) for s in extra]
        result.append((action, list(dict.fromkeys([*keys, *(n for n in named if n)]))))
    return result


def page_keys() -> dict[str, str]:
    """Key combination as reader.js names it ("ctrl+shift+n") → action."""
    return {key.lower(): action for action, keys in reader_shortcuts() for key in keys}
