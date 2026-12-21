"""Application start-up: fonts, QML engine, main window."""

from __future__ import annotations

import argparse
import logging
import os
import signal
import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QObject, QStandardPaths, QTimer
from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication, QIcon
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

from avid import __version__
from avid.core import paths
from avid.core.covers import CoverCache
from avid.core.db import Database
from avid.core.opds.catalogs import Secrets
from avid.ui import web
from avid.ui.controller import AppController
from avid.ui.icon_provider import IconProvider

PACKAGE_DIR = Path(__file__).resolve().parent
QML_DIR = PACKAGE_DIR / "qml"
ICONS_DIR = QML_DIR / "Avid" / "icons"
FONTS_DIR = PACKAGE_DIR / "assets" / "fonts"
APP_ID = "io.github.ninjakasav.Avid"  # the .desktop file, AppStream id and Flatpak id

PAGES = ("library", "gallery")


def configure_application() -> None:
    """Settings that must be in place before the QGuiApplication exists."""
    QCoreApplication.setOrganizationName("Avid")
    QCoreApplication.setApplicationName("Avid")
    QCoreApplication.setApplicationVersion(__version__)
    QQuickStyle.setStyle("Basic")


def configure_logging() -> None:
    """Avid's own messages go to stderr: INFO by default, AVID_LOG=debug|warning to change."""
    level = getattr(logging, os.environ.get("AVID_LOG", "info").upper(), logging.INFO)
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(name)s: %(message)s", "%H:%M:%S"))
    logger = logging.getLogger("avid")
    logger.setLevel(level)
    logger.addHandler(handler)
    logger.propagate = False


def load_fonts() -> set[str]:
    families: set[str] = set()
    for path in sorted([*FONTS_DIR.glob("*.ttf"), *FONTS_DIR.glob("*.otf")]):
        font_id = QFontDatabase.addApplicationFont(str(path))
        if font_id >= 0:
            families.update(QFontDatabase.applicationFontFamilies(font_id))
    return families


def create_controller(watch: bool = True) -> AppController:
    """The controller over the user's database and cover cache (see avid.core.paths).
    AVID_KEYRING=memory keeps catalog passwords in memory (scratch and test runs)."""
    secrets = Secrets(memory=os.environ.get("AVID_KEYRING") == "memory")
    return AppController(
        Database(paths.database_path()),
        CoverCache(paths.covers_dir()),
        watch=watch,
        secrets=secrets,
    )


def create_engine(
    page: str = "library", controller: AppController | None = None
) -> QQmlApplicationEngine:
    """Build the engine and load the main window. Needs a running QGuiApplication."""
    if page not in PAGES:
        raise ValueError(f"unknown page {page!r}")
    controller = controller or create_controller()
    engine = QQmlApplicationEngine()
    engine.addImportPath(str(QML_DIR))
    engine.addImageProvider("icon", IconProvider(ICONS_DIR))
    backend = engine.singletonInstance("Avid", "Backend")
    if not isinstance(backend, QObject):
        raise RuntimeError("the Avid QML module has no Backend singleton")
    backend.setProperty("app", controller)
    controller.setParent(engine)
    controller.reader.handler = web_profile()[0]
    engine.setInitialProperties({"startPage": page})
    engine.loadFromModule("Avid", "Main")
    return engine


_WEB: tuple[web.AvidSchemeHandler, web.RequestGuard] | None = None


def web_profile() -> tuple[web.AvidSchemeHandler, web.RequestGuard]:
    """The avid:// handler and request guard, installed once on the default profile.
    WebEngineViews in QML use that profile unless told otherwise."""
    global _WEB
    if _WEB is None:
        from PySide6.QtWebEngineQuick import QQuickWebEngineProfile

        profile = QQuickWebEngineProfile.defaultProfile()
        profile.setHttpCacheType(QQuickWebEngineProfile.HttpCacheType.MemoryHttpCache)
        profile.setPersistentCookiesPolicy(
            QQuickWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies
        )
        _WEB = web.install(profile)
    return _WEB


def prepare_web_engine() -> None:
    """Steps Qt WebEngine needs before the application object exists."""
    from PySide6.QtWebEngineQuick import QtWebEngineQuick

    web.register_scheme()
    QtWebEngineQuick.initialize()


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    parser = argparse.ArgumentParser(prog="avid")
    parser.add_argument("--gallery", action="store_true", help="open the component gallery")
    parser.add_argument("--version", action="version", version=f"Avid {__version__}")
    args, qt_args = parser.parse_known_args(argv[1:])
    configure_logging()

    prepare_web_engine()
    configure_application()
    app = QGuiApplication([argv[0], *qt_args])
    # Matches the installed .desktop file, so Wayland shells show Avid's icon and name.
    # Run from source there is none, and the desktop portal would reject the id.
    if QStandardPaths.locate(
        QStandardPaths.StandardLocation.ApplicationsLocation, f"{APP_ID}.desktop"
    ):
        app.setDesktopFileName(APP_ID)
    app.setWindowIcon(QIcon(str(PACKAGE_DIR / "assets" / "avid.svg")))
    load_fonts()
    ui_font = QFont("Inter")
    ui_font.setPixelSize(13)
    ui_font.setWeight(QFont.Weight.Medium)  # as UI/Body in the design
    app.setFont(ui_font)

    controller = create_controller()
    engine = create_engine("gallery" if args.gallery else "library", controller)
    if not engine.rootObjects():
        return 1
    controller.rescanAll()  # catch up with changes made while Avid was closed
    controller.downloads.start()  # resume what was queued or running at the last quit
    app.aboutToQuit.connect(controller.shutdown)
    quit_on_signals(app)
    return app.exec()


def quit_on_signals(app: QGuiApplication) -> QTimer:
    """Ctrl-C in the terminal (SIGINT) and SIGTERM quit cleanly, as closing the window
    does. Python handles signals only when it runs, and Qt's event loop is C++, so a
    timer wakes it four times a second."""

    def stop(_signum: int, _frame: object) -> None:
        app.quit()

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    timer = QTimer(app)
    timer.timeout.connect(lambda: None)
    timer.start(250)
    return timer
