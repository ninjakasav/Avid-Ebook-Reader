import pytest
from PySide6.QtCore import QtMsgType, qInstallMessageHandler
from PySide6.QtQuick import QQuickItem, QQuickWindow

from avid import app as avid_app


@pytest.fixture
def qml_messages(qapp):
    """Collect every Qt warning or error raised while a test runs."""
    avid_app.load_fonts()
    messages: list[str] = []

    def handler(kind, _context, text):
        if kind != QtMsgType.QtDebugMsg:
            messages.append(text)

    previous = qInstallMessageHandler(handler)
    yield messages
    qInstallMessageHandler(previous)


@pytest.mark.parametrize("page", avid_app.PAGES)
def test_main_window_loads_without_warnings(qtbot, qml_messages, page):
    engine = avid_app.create_engine(page)
    roots = engine.rootObjects()
    assert len(roots) == 1
    window = roots[0]
    assert isinstance(window, QQuickWindow)
    qtbot.waitExposed(window)
    qtbot.wait(300)
    assert window.property("page") == page
    assert qml_messages == []
    window.close()


def test_sidebar_collapses_to_the_rail(qtbot, qml_messages):
    engine = avid_app.create_engine("library")
    window = engine.rootObjects()[0]
    assert isinstance(window, QQuickWindow)
    qtbot.waitExposed(window)
    window.setProperty("sidebarCollapsed", True)
    qtbot.wait(400)
    host = window.findChild(QQuickItem, "sidebarHost")
    assert isinstance(host, QQuickItem)
    assert host.width() == 64
    assert qml_messages == []
    window.close()


def test_unknown_page_is_rejected(qapp):
    with pytest.raises(ValueError):
        avid_app.create_engine("nope")
