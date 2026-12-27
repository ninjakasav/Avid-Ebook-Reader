import pytest
from PySide6.QtCore import Q_ARG, QMetaObject, QObject, QtMsgType, qInstallMessageHandler
from PySide6.QtQuick import QQuickItem, QQuickWindow

from avid import app as avid_app
from tools import demo_library

# Qt WebEngine probes the GPU when it starts; on the offscreen test platform that
# prints these, whatever the page. Anything else is a real warning.
ENVIRONMENT_NOISE = (
    "does not support createPlatformVulkanInstance",
    "QVulkanInstance: Failed to initialize Vulkan",
    "GBM is not supported with the current configuration",
    "GPUInfo not initialized",
    # In the Flatpak: Chromium's sandbox is off by design (Flatpak's applies), and the
    # offscreen platform has no OpenGL there, so Qt Quick falls back to software.
    "Sandboxing disabled by user.",
    "QRhiGles2: Failed to create",
    "Failed to create RHI for backend",
)


@pytest.fixture
def qml_messages(qapp):
    """Collect every Qt warning or error raised while a test runs."""
    avid_app.load_fonts()
    messages: list[str] = []

    def handler(kind, _context, text):
        if kind != QtMsgType.QtDebugMsg and not any(n in text for n in ENVIRONMENT_NOISE):
            messages.append(text)

    previous = qInstallMessageHandler(handler)
    yield messages
    qInstallMessageHandler(previous)


@pytest.mark.parametrize("page", avid_app.PAGES)
def test_main_window_loads_without_warnings(qtbot, qml_messages, page):
    engine = avid_app.create_engine(page, avid_app.create_controller(watch=False))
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
    engine = avid_app.create_engine("library", avid_app.create_controller(watch=False))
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


@pytest.mark.parametrize("scenario", demo_library.SCENARIOS)
def test_library_states_load_without_warnings(qtbot, qml_messages, tmp_path, scenario):
    library_id = demo_library.build(tmp_path / "demo", scenario)
    controller = avid_app.create_controller(watch=False)
    controller.browser.selectLibrary(library_id)
    engine = avid_app.create_engine("library", controller)
    window = engine.rootObjects()[0]
    assert isinstance(window, QQuickWindow)
    qtbot.waitExposed(window)
    qtbot.wait(300)
    grid = window.findChild(QQuickItem, "bookGrid")
    assert isinstance(grid, QQuickItem)
    expected = {"library": 17, "errors": 17, "empty": 0, "offline": 12}[scenario]
    assert grid.property("count") == expected
    assert grid.isVisible() == (scenario != "empty")
    assert window.title().startswith(controller.browser.current["title"])
    assert qml_messages == []
    window.close()


def test_add_library_dialog_adds_a_library(qtbot, qml_messages, tmp_path):
    folder = tmp_path / "Comics"
    folder.mkdir()
    controller = avid_app.create_controller(watch=False)
    engine = avid_app.create_engine("library", controller)
    window = engine.rootObjects()[0]
    assert isinstance(window, QQuickWindow)
    qtbot.waitExposed(window)
    dialog = window.findChild(QObject, "addLibraryDialog")
    assert dialog is not None
    QMetaObject.invokeMethod(dialog, "open")
    with qtbot.waitSignal(controller.libraries.folderChecked, timeout=5000):
        QMetaObject.invokeMethod(dialog, "pick", Q_ARG("QString", folder.as_uri()))
    qtbot.waitUntil(lambda: dialog.property("ready"), timeout=2000)
    with qtbot.waitSignal(controller.scans.finished, timeout=5000):
        QMetaObject.invokeMethod(dialog, "add")
    assert controller.libraries.model.count == 1
    assert controller.browser.current["name"] == "Comics"
    assert qml_messages == []
    window.close()


@pytest.mark.parametrize("group_by", ["none", "author"])
def test_only_the_shown_views_scrollbar_is_visible(qtbot, qml_messages, tmp_path, group_by):
    """The grid and the grouped list share a place; a hidden view's scrollbar must not
    sit on top of the shown one's and take its drags."""
    library_id = demo_library.build(tmp_path / "demo", "library")
    controller = avid_app.create_controller(watch=False)
    controller.browser.selectLibrary(library_id)
    controller.libraries.setGroupBy(library_id, group_by)
    engine = avid_app.create_engine("library", controller)
    window = engine.rootObjects()[0]
    assert isinstance(window, QQuickWindow)
    window.resize(1440, 600)
    qtbot.waitExposed(window)
    qtbot.wait(300)
    view = window.findChild(QQuickItem, "groupedList" if group_by != "none" else "bookGrid")
    assert isinstance(view, QQuickItem)
    library_view = view.parentItem()
    bars = [
        item
        for item in library_view.childItems()
        if "ScrollBar" in item.metaObject().className() and item.isVisible()
    ]
    assert len(bars) == 1
    assert bars[0].property("size") < 1  # the shown view's: there is something to scroll
    assert qml_messages == []
    window.close()


def test_search_field_filters_the_grid(qtbot, qml_messages, tmp_path):
    library_id = demo_library.build(tmp_path / "demo", "library")
    controller = avid_app.create_controller(watch=False)
    controller.browser.selectLibrary(library_id)
    engine = avid_app.create_engine("library", controller)
    window = engine.rootObjects()[0]
    assert isinstance(window, QQuickWindow)
    qtbot.waitExposed(window)
    field = window.findChild(QObject, "librarySearch")
    assert field is not None
    total = controller.browser.books.count
    first = controller.browser.books.get(0)["title"]
    field.setProperty("text", first)
    QMetaObject.invokeMethod(field, "accepted")
    qtbot.waitUntil(lambda: controller.browser.current["query"] == first)
    assert 0 < controller.browser.books.count < total
    field.setProperty("text", "qqqqqq zzzzzz")
    QMetaObject.invokeMethod(field, "accepted")
    qtbot.waitUntil(lambda: controller.browser.books.count == 0)
    qtbot.wait(100)
    QMetaObject.invokeMethod(field, "clear")
    qtbot.waitUntil(lambda: controller.browser.books.count == total)
    assert qml_messages == []
    window.close()


def test_no_threaded_python_image_providers(qapp):
    """Covers are files. A Python image provider runs on Qt's image thread and can
    deadlock with the GUI thread over the GIL; the catalog view once froze on it."""
    engine = avid_app.create_engine("library", avid_app.create_controller(watch=False))
    assert engine.imageProvider("covers") is None
    assert engine.imageProvider("opds") is None
    assert engine.imageProvider("icon") is not None  # synchronous: runs on the GUI thread
