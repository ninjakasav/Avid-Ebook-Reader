"""Where Avid keeps its database and caches (XDG base directories)."""

from __future__ import annotations

import os
from pathlib import Path

APP_DIR = "avid"


def _xdg(var: str, fallback: str) -> Path:
    value = os.environ.get(var)
    return Path(value) if value and os.path.isabs(value) else Path.home() / fallback


def data_dir() -> Path:
    """$AVID_DATA_DIR, else $XDG_DATA_HOME/avid."""
    override = os.environ.get("AVID_DATA_DIR")
    path = Path(override) if override else _xdg("XDG_DATA_HOME", ".local/share") / APP_DIR
    path.mkdir(parents=True, exist_ok=True)
    return path


def cache_dir() -> Path:
    """$AVID_CACHE_DIR, else $XDG_CACHE_HOME/avid."""
    override = os.environ.get("AVID_CACHE_DIR")
    path = Path(override) if override else _xdg("XDG_CACHE_HOME", ".cache") / APP_DIR
    path.mkdir(parents=True, exist_ok=True)
    return path


def database_path() -> Path:
    return data_dir() / "avid.sqlite3"


def covers_dir() -> Path:
    path = cache_dir() / "covers"
    path.mkdir(parents=True, exist_ok=True)
    return path
