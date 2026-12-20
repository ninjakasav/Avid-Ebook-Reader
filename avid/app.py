"""Application start-up: fonts, QML engine, main window."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

from avid import __version__
from avid.ui.icon_provider import IconProvider

PACKAGE_DIR = Path(__file__).resolve().parent
QML_DIR = PACKAGE_DIR / "qml"
ICONS_DIR = QML_DIR / "Avid" / "icons"
FONTS_DIR = PACKAGE_DIR / "assets" / "fonts"

PAGES = ("library", "gallery")


def configure_application() -> None:
    """Settings that must be in place before the QGuiApplication exists."""
    QCoreApplication.setOrganizationName("Avid")
    QCoreApplication.setApplicationName("Avid")
    QCoreApplication.setApplicationVersion(__version__)
    QQuickStyle.setStyle("Basic")


def load_fonts() -> set[str]:
    families: set[str] = set()
    for path in sorted(FONTS_DIR.glob("*.ttf")):
        font_id = QFontDatabase.addApplicationFont(str(path))
        if font_id >= 0:
            families.update(QFontDatabase.applicationFontFamilies(font_id))
    return families


def create_engine(page: str = "library") -> QQmlApplicationEngine:
    """Build the engine and load the main window. Needs a running QGuiApplication."""
    if page not in PAGES:
        raise ValueError(f"unknown page {page!r}")
    engine = QQmlApplicationEngine()
    engine.addImportPath(str(QML_DIR))
    engine.addImageProvider("icon", IconProvider(ICONS_DIR))
    engine.setInitialProperties({"startPage": page})
    engine.loadFromModule("Avid", "Main")
    return engine


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    parser = argparse.ArgumentParser(prog="avid")
    parser.add_argument("--gallery", action="store_true", help="open the component gallery")
    parser.add_argument("--version", action="version", version=f"Avid {__version__}")
    args, qt_args = parser.parse_known_args(argv[1:])

    # Qt WebEngine must be initialised before the application object exists.
    from PySide6.QtWebEngineQuick import QtWebEngineQuick

    QtWebEngineQuick.initialize()
    configure_application()
    app = QGuiApplication([argv[0], *qt_args])
    load_fonts()
    ui_font = QFont("Inter")
    ui_font.setPixelSize(13)
    app.setFont(ui_font)

    engine = create_engine("gallery" if args.gallery else "library")
    if not engine.rootObjects():
        return 1
    return app.exec()
