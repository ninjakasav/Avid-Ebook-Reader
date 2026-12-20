#!/bin/sh
# Lint every QML file in the Avid module with the PySide6 build of qmllint.
set -e
cd "$(dirname "$0")/.."
exec .venv/bin/pyside6-qmllint -I avid/qml -i avid/qml/Avid/qmldir "$@" avid/qml/Avid/*.qml
