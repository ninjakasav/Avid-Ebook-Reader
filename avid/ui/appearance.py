"""The interface's appearance (M7): Dark, OLED or Light, following the system or not,
and an accent colour. The colours themselves are in ``palettes.py``."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Property, QObject, Qt, Signal, Slot
from PySide6.QtGui import QGuiApplication

from avid.core.db import Database
from avid.ui.palettes import ACCENTS, MODES, PALETTES, colors_for, shade_for, valid_accent
from avid.ui.settings import AppSettings


class AppearanceController(QObject):
    changed = Signal()

    def __init__(self, db: Database, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._saved = AppSettings(db)
        self._mode = self._saved.mode
        self._accent = self._saved.accent
        self._system = self._system_mode()
        self._colors = self._compute()
        app = QGuiApplication.instance()
        if isinstance(app, QGuiApplication):
            app.styleHints().colorSchemeChanged.connect(self._system_changed)

    @staticmethod
    def _system_mode() -> str:
        app = QGuiApplication.instance()
        light = Qt.ColorScheme.Light
        if isinstance(app, QGuiApplication) and app.styleHints().colorScheme() == light:
            return "light"
        return "dark"

    def _compute(self) -> dict[str, str]:
        return colors_for(self.resolved_mode, self.accent_hex)

    def _update(self) -> None:
        self._colors = self._compute()
        self.changed.emit()

    def _system_changed(self, *_args: Any) -> None:
        system = self._system_mode()
        if system != self._system:
            self._system = system
            if self._mode == "system":
                self._update()

    @property
    def resolved_mode(self) -> str:
        return self._system if self._mode == "system" else self._mode

    @property
    def accent_hex(self) -> str:
        for key, _label, value in ACCENTS:
            if key == self._accent:
                return value
        return self._accent.upper()

    def _get_mode(self) -> str:
        return self._mode

    def _get_resolved(self) -> str:
        return self.resolved_mode

    def _get_accent(self) -> str:
        return self._accent

    def _get_colors(self) -> dict[str, str]:
        return dict(self._colors)

    def _get_mode_choices(self) -> list[dict[str, str]]:
        return [{"value": k, "text": label} for k, label in MODES]

    def _get_accent_choices(self) -> list[dict[str, str]]:
        palette = PALETTES[self.resolved_mode]
        return [
            {"key": k, "label": label, "color": shade_for(value, palette)}
            for k, label, value in ACCENTS
        ]

    def _get_custom(self) -> bool:
        return self._accent.startswith("#")

    mode: str = Property(str, _get_mode, notify=changed)  # type: ignore
    resolvedMode: str = Property(str, _get_resolved, notify=changed)  # type: ignore
    accent: str = Property(str, _get_accent, notify=changed)  # type: ignore
    customAccent: bool = Property(bool, _get_custom, notify=changed)  # type: ignore
    colors: dict = Property("QVariantMap", _get_colors, notify=changed)  # type: ignore
    modeChoices: list = Property("QVariantList", _get_mode_choices, constant=True)  # type: ignore
    accentChoices: list = Property("QVariantList", _get_accent_choices, notify=changed)  # type: ignore

    @Slot(str)
    def setMode(self, mode: str) -> None:
        if mode not in dict(MODES) or mode == self._mode:
            return
        self._mode = mode
        self._saved.mode = mode
        self._update()

    @Slot(str)
    def setAccent(self, accent: str) -> None:
        """A preset's key, or a custom colour as #RRGGBB."""
        accent = accent.strip()
        if not valid_accent(accent) or accent == self._accent:
            return
        self._accent = accent.upper() if accent.startswith("#") else accent
        self._saved.accent = self._accent
        self._update()
