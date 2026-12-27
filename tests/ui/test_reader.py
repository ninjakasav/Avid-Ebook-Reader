"""ReaderController and the avid:// pieces, without a window."""

import json
import re
from pathlib import Path

import pytest

from avid.core.annotations import COLORS
from avid.core.covers import CoverCache
from avid.core.db import Database
from avid.ui import reader as reader_module
from avid.ui import web
from avid.ui.controller import AppController
from avid.ui.notes import HIGHLIGHTS
from avid.ui.reader import THEMES, ReaderController, bookmark_label, step
from tests.core import books

THEME_QML = Path(__file__).resolve().parents[2] / "avid" / "qml" / "Avid" / "DesignTokens.qml"


@pytest.fixture
def app(qapp, qtbot, tmp_path):
    root = tmp_path / "Books"
    books.make_epub(root / "a.epub", title="Left Hand of Darkness")
    db = Database(tmp_path / "avid.sqlite3")
    ctl = AppController(db, CoverCache(tmp_path / "covers"), watch=False)
    with qtbot.waitSignal(ctl.scanFinished, timeout=10_000):
        ctl.addLibrary(str(root), "", "folders", "epub", False)
    yield ctl
    ctl.shutdown()
    db.close()


def book_id(ctl: AppController, fmt: str) -> int:
    return ctl.db.query("SELECT id FROM books WHERE format = ?", (fmt,))[0][0]


def sent(reader: ReaderController) -> list[tuple[str, dict]]:
    log: list[tuple[str, dict]] = []
    reader.bridge.command.connect(lambda name, args: log.append((name, json.loads(args))))
    return log


def relocate(reader: ReaderController, page: int, cfi: str, **extra) -> None:
    reader.bridge.relocated(
        json.dumps(
            {
                "cfi": cfi,
                "start": cfi,
                "fraction": page / 100,
                "page": page,
                "pages": 100,
                "chapter": f"Chapter {page // 10}",
                **extra,
            }
        )
    )


def test_opening_an_epub_sends_it_to_the_page_once_ready(app):
    reader = app.reader
    log = sent(reader)
    assert reader.openBook(book_id(app, "epub"))
    assert reader.active and reader.title == "Left Hand of Darkness"
    assert log == []  # the page is not there yet
    reader.bridge.ready()
    names = [name for name, _ in log]
    assert names[:3] == ["theme", "font", "layout"]
    assert names[-2:] == ["open", "annotations"]  # highlights follow the book
    opened = log[-2][1]
    assert re.fullmatch(r"avid://app/book/\d+/book\.epub", opened["url"])
    assert opened["position"] is None


def test_the_book_is_listed_in_continue_reading_when_opened(app):
    app.reader.openBook(book_id(app, "epub"))
    assert [r["title"] for r in app.continueReading.rows] == ["Left Hand of Darkness"]


def test_progress_is_saved_after_a_pause_and_on_close(app, qtbot):
    reader = app.reader
    bid = book_id(app, "epub")
    reader.openBook(bid)
    relocate(reader, 12, "epubcfi(/6/4!/4,/2/1:0,/4/1:10)")
    assert reader.page == 12 and reader.pages == 100 and reader.chapter == "Chapter 1"
    with qtbot.waitSignal(reader.progressSaved, timeout=3000):
        pass
    state = reader.reading.state(bid)
    assert state is not None and state.position == "epubcfi(/6/4!/4,/2/1:0,/4/1:10)"

    relocate(reader, 40, "epubcfi(/6/8!/4,/2/1:0,/4/1:10)")
    reader.close()  # before the timer fires
    state = reader.reading.state(bid)
    assert state is not None and state.fraction == 0.4
    assert not reader.active

    # Reopening resumes there.
    log = sent(reader)
    reader.openBook(bid)
    reader.bridge.ready()
    opened = next(args for name, args in log if name == "open")
    assert opened["position"] == "epubcfi(/6/8!/4,/2/1:0,/4/1:10)"


def test_library_progress_follows_the_reader(app):
    reader = app.reader
    reader.openBook(book_id(app, "epub"))
    relocate(reader, 50, "epubcfi(/6/8!/4,/2/1:0,/4/1:10)")
    reader.close()
    row = next(r for r in app.books.rows if r["title"] == "Left Hand of Darkness")
    assert row["fraction"] == 0.5 and row["opened"]


def test_bookmark_toggles_on_the_current_page(app):
    reader = app.reader
    reader.openBook(book_id(app, "epub"))
    relocate(reader, 12, "epubcfi(/6/4!/4,/2/1:0,/4/1:10)")
    assert not reader.bookmarked
    reader.toggleBookmark()
    assert reader.bookmarked and reader.bookmarks.count == 1
    row = reader.bookmarks.rows[0]
    assert row["label"] == "Chapter 1 · Page 12" and row["percent"] == "12%"
    # The page reports which bookmark it shows; toggling again removes it.
    relocate(reader, 12, "epubcfi(/6/4!/4,/2/1:0,/4/1:10)", bookmark=row["bookmarkId"])
    reader.toggleBookmark()
    assert not reader.bookmarked and reader.bookmarks.count == 0


def test_going_to_a_bookmark_sends_its_position(app):
    reader = app.reader
    reader.openBook(book_id(app, "epub"))
    relocate(reader, 30, "epubcfi(/6/6!/4,/2/1:0,/4/1:10)")
    reader.toggleBookmark()
    log = sent(reader)
    reader.goToBookmark(reader.bookmarks.rows[0]["bookmarkId"])
    assert log == [("goTo", {"target": "epubcfi(/6/6!/4,/2/1:0,/4/1:10)"})]


def test_a_missing_file_is_reported(app, tmp_path):
    (tmp_path / "Books" / "a.epub").unlink()
    reader = app.reader
    assert not reader.openBook(book_id(app, "epub"))
    assert reader.active and "missing" in reader.error


def test_settings_are_remembered(app):
    reader = app.reader
    log = sent(reader)
    reader.setLayout("scroll")
    reader.setTheme("sepia")
    reader.stepFontSize(1)
    reader.setOverrideFonts(True)
    reader.setLayout("nonsense")
    assert log[0] == ("layout", {"mode": "scroll"})
    assert log[1][0] == "theme" and log[1][1]["page"] == THEMES["sepia"]["page"]
    font = {"family": "book", "size": 17, "lineHeight": 1.62, "override": True, "width": 720}
    name, args = log[-1]
    assert name == "font" and {k: args[k] for k in font} == font and args["stack"] == ""
    reader.setFontFamily("Inter")
    assert log[-1][1]["stack"] == '"Inter", sans-serif'
    again = ReaderController(app.db)
    assert again.layout == "scroll" and again.themeName == "sepia"
    assert again.fontSize == 17 and again.overrideFonts


def test_column_width_steps_and_is_remembered(app):
    reader = app.reader
    log = sent(reader)
    assert reader.columnWidth == 720
    reader.stepColumnWidth(1)
    assert reader.columnWidth == 760 and log[-1][1]["width"] == 760
    reader.setColumnWidth(5000)
    assert reader.columnWidth == reader.maxColumnWidth
    assert ReaderController(app.db).columnWidth == reader.maxColumnWidth


def test_keys_from_the_page_become_actions(app):
    actions: list[str] = []
    app.reader.actionRequested.connect(actions.append)
    for key in ("escape", "ctrl+b", "ctrl+=", "f11", "ctrl+x", "ctrl+shift+n", "tab"):
        app.reader.bridge.key(key)
    assert actions == ["back", "bookmark", "bigger", "fullScreen", "notes", "selectionMenu"]


def test_every_shortcut_has_an_action_in_the_view(app):
    view = (web.WEB_DIR.parent / "qml" / "Avid" / "ReaderView.qml").read_text()
    for shortcut in app.reader.shortcuts:
        assert f'case "{shortcut["action"]}":' in view, shortcut["action"]


def test_the_page_gets_the_highlight_colours_for_its_paper(app):
    assert set(HIGHLIGHTS) == set(COLORS)
    log = sent(app.reader)
    for theme, shade in (("oled", 1), ("sepia", 0)):
        app.reader.setTheme(theme)
        assert log[-1][1]["highlights"]["blue"] == HIGHLIGHTS["blue"][shade]


def test_the_book_s_own_fonts_are_the_default(app):
    assert app.reader.fontFamily == "book"
    assert app.reader.fontChoices[0]["value"] == "book"


def test_bookmark_labels_carry_the_page():
    assert bookmark_label("Chapter 3", 41) == "Chapter 3 · Page 41"
    assert bookmark_label("", 41) == "Page 41"
    assert bookmark_label("  ", 0) == ""


def test_step_moves_through_values():
    sizes = (12, 16.5, 20)
    assert step(sizes, 16.5, 1) == 20
    assert step(sizes, 16.5, -1) == 12
    assert step(sizes, 20, 1) == 20
    assert step(sizes, 15, 1) == 16.5


def test_paper_theme_matches_the_design_tokens():
    qml = THEME_QML.read_text()

    def token(name: str) -> str:
        found = re.search(rf'property color {name}: "(#[0-9A-F]+)"', qml)
        assert found, name
        return found.group(1)

    paper = THEMES["paper"]
    assert paper["page"] == token("paperPage")
    assert paper["ink"] == token("inkPrimary")
    assert paper["muted"] == token("inkMuted")
    assert reader_module.CHROME["accent"] == token("accent")


# -- avid:// ---------------------------------------------------------------------------


def test_book_urls_keep_the_extension():
    assert web.book_url(7, "/x/Some Book.FB2") == "avid://app/book/7/book.fb2"
    assert web.book_url(7, "/x/a.fb2.zip") == "avid://app/book/7/book.fb2.zip"
    assert web.book_url(7, "/x/comic.cbz") == "avid://app/book/7/book.cbz"


def test_web_files_cannot_escape_the_web_folder():
    assert web._inside(web.WEB_DIR, "reader.html") is not None
    assert web._inside(web.WEB_DIR, "../ui/web.py") is None
    assert web._inside(web.WEB_DIR, "/etc/passwd") is None
    assert web._inside(web.WEB_DIR, "foliate-js") is None  # a folder, not a file


def test_mime_types():
    assert web.mime_type("reader.js") == "text/javascript"
    assert web.mime_type("Inter-Medium.ttf") == "font/ttf"
    assert web.mime_type("x.unknownext") == "application/octet-stream"


def _luminance(hex_colour: str) -> float:
    channels = [int(hex_colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(a: str, b: str) -> float:
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.parametrize("name", list(THEMES))
def test_every_theme_is_complete_and_readable(name):
    theme = THEMES[name]
    for key in ("page", "ink", "muted", "rule"):
        assert re.fullmatch(r"#[0-9A-F]{6}", theme[key]), (name, key)
    assert _contrast(theme["ink"], theme["page"]) >= 4.5, name
    assert _contrast(theme["muted"], theme["page"]) >= 1.8, name  # running heads, folios
    assert theme["dark"] == (_luminance(theme["page"]) < 0.2), name
    if "link" in theme:
        assert _contrast(theme["link"], theme["page"]) >= 3, name


def test_oled_is_true_black_with_visible_strips():
    oled = THEMES["oled"]
    assert oled["page"] == "#000000" and oled["strip"] != oled["page"]


def test_every_font_choice_is_bundled_with_its_license():
    from avid.ui.fonts import FAMILIES
    from avid.ui.web import FONTS_DIR

    for family in FAMILIES:
        assert family.faces, family.name
        for file, _weight, _style in family.faces:
            assert (FONTS_DIR / file).is_file(), file
        source = {"Avid Serif": "Merriweather"}.get(family.name, family.name)  # cut from it
        assert list(FONTS_DIR.glob(f"OFL-{source.replace(' ', '')}.txt")), family.name


def test_bundled_fonts_load_in_qt(qapp):
    from avid import app as avid_app
    from avid.ui.fonts import FAMILIES

    families = avid_app.load_fonts()
    assert {f.name for f in FAMILIES} <= families
