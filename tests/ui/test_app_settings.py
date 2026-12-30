"""The keys under which settings are stored must never change: people's databases have them."""

from __future__ import annotations

from avid.core.covers import CoverCache
from avid.core.db import Database
from avid.core.secrets import Secrets
from avid.core.settings import Setting
from avid.ui.controller import AppController
from avid.ui.settings import AppSettings

KEYS = {
    "appearance.accent",
    "appearance.mode",
    "downloads.library",
    "library.current",
    "notes.auto",
    "notes.server",
    "notes.service",
    "notes.tag",
    "reader.font.family",
    "reader.font.lineHeight",
    "reader.font.override",
    "reader.font.size",
    "reader.font.width",
    "reader.layout",
    "reader.notes.color",
    "reader.notes.open",
    "reader.theme",
    "sidebar.collapsed",
    "sync.auto",
    "sync.device",
    "sync.deviceId",
    "sync.highlights",
    "sync.server",
    "sync.username",
    "window.systemTitleBar",
}


def test_the_keys_stay_the_same():
    settings = [s for s in vars(AppSettings).values() if isinstance(s, Setting)]
    assert len(settings) == len(KEYS)  # no key twice
    assert {s.key for s in settings} == KEYS


def test_avid_starts_with_damaged_settings(qapp, tmp_path):
    db = Database(tmp_path / "avid.sqlite3")
    for key in KEYS:
        db.set_setting(key, "damaged")
    app = AppController(db, CoverCache(tmp_path / "c"), watch=False, secrets=Secrets(memory=True))
    assert app.browser.currentLibraryId == -1 and app.downloads.libraryId == -1
    assert app.appearance.mode == "dark" and app.reader.settings.layout == "two"
    app.shutdown()
    db.close()
