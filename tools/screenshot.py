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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--page", default="library", choices=avid_app.PAGES)
    ap.add_argument("--size", default="1440x944")
    ap.add_argument("--collapsed", action="store_true", help="collapse the sidebar to the rail")
    ap.add_argument("--scroll", type=float, default=0, help="gallery scroll offset")
    ap.add_argument("--dialog", action="store_true", help="gallery: open the sample dialog")
    ap.add_argument("-o", "--output", type=Path, required=True)
    args = ap.parse_args(argv)

    avid_app.configure_application()
    app = QGuiApplication([sys.argv[0]])
    avid_app.load_fonts()
    font = QFont("Inter")
    font.setPixelSize(13)
    app.setFont(font)
    engine = avid_app.create_engine(args.page)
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
