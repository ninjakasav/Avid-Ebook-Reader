"""image://covers/<key>: cached WebP covers, scaled to the size QML asks for."""

from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QImage
from PySide6.QtQuick import QQuickImageProvider

KEY = re.compile(r"^[0-9a-f]{8,64}$")


class CoverProvider(QQuickImageProvider):
    def __init__(self, directory: Path) -> None:
        super().__init__(
            QQuickImageProvider.ImageType.Image,
            QQuickImageProvider.Flag.ForceAsynchronousImageLoading,
        )
        self.directory = directory

    def requestImage(self, id: str, size: QSize, requestedSize: QSize) -> QImage:
        key = id.split("?", 1)[0]
        image = QImage(str(self.directory / f"{key}.webp")) if KEY.match(key) else QImage()
        if image.isNull():
            image = QImage(1, 1, QImage.Format.Format_ARGB32)
            image.fill(Qt.GlobalColor.transparent)
        elif requestedSize.isValid() and not requestedSize.isEmpty():
            image = image.scaled(
                requestedSize,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
        size.setWidth(image.width())
        size.setHeight(image.height())
        return image
