"""Render the app offscreen and save a PNG, to compare with the design.

Usage: python tools/screenshot.py [--page library|gallery] [--collapsed]
                                  [--size 1440x944] [--scroll Y] -o out.png
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QMetaObject, QObject, QTimer
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtQuick import QQuickItem, QQuickWindow

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from avid import app as avid_app
from tools import demo_library


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--page", default="library", choices=avid_app.PAGES)
    ap.add_argument("--size", default="1440x944")
    ap.add_argument("--collapsed", action="store_true", help="collapse the sidebar to the rail")
    ap.add_argument("--scroll", type=float, default=0, help="gallery scroll offset")
    ap.add_argument("--dialog", action="store_true", help="gallery: open the sample dialog")
    ap.add_argument(
        "--demo",
        choices=demo_library.SCENARIOS,
        default="library",
        help="demo data set to show (built in a scratch folder)",
    )
    ap.add_argument(
        "--demo-dir", type=Path, default=Path(__file__).resolve().parent.parent / "build" / "demo"
    )
    ap.add_argument("--add-dialog", action="store_true", help="open the Add library dialog")
    ap.add_argument("--mode", choices=["dark", "oled", "light"], help="appearance mode")
    ap.add_argument("--accent", help="accent: a preset's name or #RRGGBB")
    ap.add_argument("-o", "--output", type=Path, required=True)
    args = ap.parse_args(argv)

    library_id = demo_library.build(args.demo_dir, args.demo)
    avid_app.configure_application()
    app = QGuiApplication([sys.argv[0]])
    avid_app.load_fonts()
    font = QFont("Inter")
    font.setPixelSize(13)
    font.setWeight(QFont.Weight.Medium)  # as UI/Body in the design
    app.setFont(font)
    controller = avid_app.create_controller(watch=False)
    controller.browser.selectLibrary(library_id)
    if args.mode:
        controller.appearance.setMode(args.mode)
    if args.accent:
        controller.appearance.setAccent(args.accent)
    engine = avid_app.create_engine(args.page, controller)
    roots = engine.rootObjects()
    if not roots:
        return 1
    window = roots[0]
    assert isinstance(window, QQuickWindow)
    width, height = (int(v) for v in args.size.split("x"))
    window.resize(width, height)
    window.setProperty("sidebarCollapsed", args.collapsed)
    if args.scroll:
        flickables = [
            i
            for i in window.contentItem().findChildren(QQuickItem)
            if i.metaObject().className() == "QQuickFlickable"
        ]
        if flickables:
            flickables[0].setProperty("contentY", args.scroll)

    if args.dialog:
        dialog = window.findChild(QObject, "sampleDialog")
        if dialog is not None:
            QMetaObject.invokeMethod(dialog, "open")

    if args.add_dialog:
        dialog = window.findChild(QObject, "addLibraryDialog")
        if dialog is not None:
            QMetaObject.invokeMethod(dialog, "open")
            controller.libraries.checkFolder(str(args.demo_dir / "Books"))

    def grab() -> None:
        image = window.grabWindow()
        args.output.parent.mkdir(parents=True, exist_ok=True)
        image.save(str(args.output))
        print(f"wrote {args.output} ({image.width()}x{image.height()})")
        app.quit()

    QTimer.singleShot(600, grab)  # let animations and image loads settle
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
