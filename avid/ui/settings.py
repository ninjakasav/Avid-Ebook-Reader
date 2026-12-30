"""Everything Avid remembers in its settings table, in one list.

The keys are part of the database: rename an attribute freely, but never a key. Two more
sets of keys live elsewhere: ``scanner.version.<library>`` belongs to the scanner, and
passwords are in the system keyring.
"""

from __future__ import annotations

from avid.core.annotations import COLORS
from avid.core.db import Database
from avid.core.kosync import DEFAULT_SERVER
from avid.core.notesync import SERVICES
from avid.core.notesync.document import DEFAULT_TAG
from avid.core.settings import Choice, Flag, Number, RowId, Text
from avid.ui.fonts import BOOK, FONT_CHOICES, RENAMED_FAMILIES
from avid.ui.palettes import DEFAULT_ACCENT, MODES, valid_accent
from avid.ui.reader.themes import COLUMN_WIDTHS, LAYOUTS, THEMES


class AppSettings:
    __slots__ = ("db",)  # so assigning to a misspelt name fails

    def __init__(self, db: Database) -> None:
        self.db = db

    # The window
    sidebar_collapsed = Flag("sidebar.collapsed")
    system_title_bar = Flag("window.systemTitleBar")
    mode = Choice("appearance.mode", dict(MODES), "dark")
    accent = Text("appearance.accent", DEFAULT_ACCENT, valid_accent)  # a preset or #RRGGBB

    # Libraries
    library = RowId("library.current")
    download_library = RowId("downloads.library")

    # Reading
    layout = Choice("reader.layout", dict(LAYOUTS), "two")
    theme = Choice("reader.theme", THEMES)  # "" follows the window's mode
    font_family = Choice("reader.font.family", dict(FONT_CHOICES), BOOK, RENAMED_FAMILIES)
    font_size = Number("reader.font.size", 16.5, 10, 40)  # px
    line_height = Number("reader.font.lineHeight", 1.62, 1, 3)
    column_width = Number("reader.font.width", 720, COLUMN_WIDTHS[0], COLUMN_WIDTHS[-1])  # px
    override_fonts = Flag("reader.font.override")
    notes_open = Flag("reader.notes.open")  # the sidebar
    highlight_color = Choice("reader.notes.color", COLORS, COLORS[0])  # the last one used

    # KOReader sync
    sync_server = Text("sync.server", DEFAULT_SERVER)
    sync_username = Text("sync.username")  # "" when signed out
    sync_device = Text("sync.device")  # "" for the computer's name
    sync_device_id = Text("sync.deviceId")
    sync_auto = Flag("sync.auto", default=True)
    sync_highlights = Flag("sync.highlights")  # other devices' highlights, unasked

    # Note sync
    notes_service = Choice("notes.service", SERVICES)  # "" when disconnected
    notes_server = Text("notes.server")
    notes_tag = Text("notes.tag", DEFAULT_TAG)
    notes_auto = Flag("notes.auto", default=True)
