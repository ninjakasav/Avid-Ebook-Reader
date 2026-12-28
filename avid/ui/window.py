"""How the main window is laid out, remembered between runs."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal

from avid.core.db import Database
from avid.ui.settings import AppSettings


class WindowSettings(QObject):
    """The window both reads these and saves them back when they change, so saving the same
    value again must not signal a change: QML would see a binding loop."""

    changed = Signal()

    def __init__(self, db: Database, parent: QObject) -> None:
        super().__init__(parent)
        self._saved = AppSettings(db)

    def _set_collapsed(self, on: bool) -> None:
        if on != self._saved.sidebar_collapsed:
            self._saved.sidebar_collapsed = on
            self.changed.emit()

    def _set_title_bar(self, on: bool) -> None:
        if on != self._saved.system_title_bar:
            self._saved.system_title_bar = on
            self.changed.emit()

    sidebarCollapsed: bool = Property(  # type: ignore
        bool, lambda self: self._saved.sidebar_collapsed, _set_collapsed, notify=changed
    )
    systemTitleBar: bool = Property(  # type: ignore
        bool, lambda self: self._saved.system_title_bar, _set_title_bar, notify=changed
    )
