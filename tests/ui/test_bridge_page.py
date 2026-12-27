"""The two sides of the web channel agree: what Python sends the page handles, and what
the page calls the bridge has. A mismatch would otherwise only log a warning."""

import ast
import json
import re
from pathlib import Path

from PySide6.QtCore import QMetaMethod

from avid.ui.reader.page import ReaderPage
from tests.ui.test_notes_page import run
from tests.ui.test_reader_page import PARAGRAPH, open_book, window  # noqa: F401

AVID = Path(__file__).resolve().parents[2] / "avid"

# The page's own module, not a copy: importing the same address gives the running one.
COMMANDS_JS = """
import(new URL('reader.js', location.href).href)
    .then(m => { document.title = JSON.stringify(Object.keys(m.commands)) })
"""


def sent_commands() -> set[str]:
    """The names given to ReaderPage.send() anywhere in the interface."""
    names = set()
    for path in (AVID / "ui").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "send"
                and ast.unparse(node.func.value) in ("self._page", "self.web")
            ):
                name = node.args[0]
                assert isinstance(name, ast.Constant), f"{path.name}:{node.lineno} is not literal"
                names.add(name.value)
    return names


def called_slots() -> set[str]:
    """The bridge slots the page calls, through send() or directly."""
    names = set()
    for path in (AVID / "web").glob("*.js"):
        text = path.read_text(encoding="utf-8")
        for first in re.findall(r"(?<![\w.])send\(([^,)]+)", text):
            assert re.fullmatch(r"'\w+'", first), f"{path.name}: send({first} is not literal"
            names.add(first.strip("'"))
        names |= set(re.findall(r"state\.bridge\.(\w+)\(", text))
    return names


def test_the_page_handles_every_command_python_sends(qtbot, window):  # noqa: F811
    controller, win = window(("Long", PARAGRAPH))
    open_book(qtbot, controller, "Long")
    handled = json.loads(run(qtbot, win, COMMANDS_JS, lambda t: t.startswith("[")))
    sent = sent_commands()
    assert len(sent) > 10
    assert sent == set(handled)


def test_the_bridge_has_every_slot_the_page_calls():
    meta = ReaderPage().bridge.metaObject()
    methods = [meta.method(i) for i in range(meta.methodOffset(), meta.methodCount())]
    slots = {
        bytes(m.name().data()).decode()
        for m in methods
        if m.methodType() == QMetaMethod.MethodType.Slot
    }
    assert called_slots() == slots
