"""Serve the design's SVG icons to QML, recoloured.

QML asks for ``image://icon/<name>/<color>`` where ``<color>`` is a QML colour
string without the leading ``#`` (``a8a8a8`` or, with alpha, ``80a8a8a8``).
The icons are single-colour SVGs exported from the design file, so every colour
in them is replaced with the requested one.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtQuick import QQuickImageProvider
from PySide6.QtSvg import QSvgRenderer

_HEX = re.compile(r"#[0-9A-Fa-f]{6}\b")
_NAME = re.compile(r"^[a-z0-9-]+$")
DEFAULT_SIZE = 16


class IconProvider(QQuickImageProvider):
    def __init__(self, icons_dir: Path) -> None:
        super().__init__(QQuickImageProvider.ImageType.Image)
        self._dir = icons_dir

    @lru_cache(maxsize=64)  # noqa: B019 - one provider lives for the whole app
    def _svg(self, name: str) -> str:
        if not _NAME.match(name):
            raise ValueError(f"bad icon name {name!r}")
        return (self._dir / f"{name}.svg").read_text()

    def render(self, name: str, color: QColor, size: QSize) -> QImage:
        svg = _HEX.sub(color.name(QColor.NameFormat.HexRgb), self._svg(name))
        renderer = QSvgRenderer(QByteArray(svg.encode()))
        if not size.isValid() or size.isEmpty():
            size = (
                renderer.defaultSize() if renderer.isValid() else QSize(DEFAULT_SIZE, DEFAULT_SIZE)
            )
        image = QImage(size, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(color.alphaF())
        renderer.render(painter)
        painter.end()
        return image

    def requestImage(self, id: str, size: QSize, requestedSize: QSize) -> QImage:
        name, _, color_text = id.partition("/")
        color = QColor("#" + color_text) if color_text else QColor("#a8a8a8")
        if not color.isValid():
            color = QColor("#a8a8a8")
        try:
            return self.render(name, color, requestedSize)
        except (OSError, ValueError):
            image = QImage(
                requestedSize if requestedSize.isValid() else QSize(16, 16),
                QImage.Format.Format_ARGB32_Premultiplied,
            )
            image.fill(Qt.GlobalColor.transparent)
            return image
