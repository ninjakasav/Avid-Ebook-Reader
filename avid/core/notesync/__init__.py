"""Keeping each book's highlights and notes as one note on a note server.

``document`` renders and parses the note, ``merge`` reconciles it with this device's
annotations, ``base`` defines what a service must do, and each service lives in its own
module, registered here by name.
"""

from __future__ import annotations

import httpx

from avid.core.notesync.base import NoteService, NoteSyncError, RemoteNote
from avid.core.notesync.blinko import BlinkoService

SERVICES: dict[str, type[NoteService]] = {BlinkoService.name: BlinkoService}


def create(
    name: str, server: str, token: str, *, transport: httpx.BaseTransport | None = None
) -> NoteService:
    try:
        cls = SERVICES[name]
    except KeyError:
        raise NoteSyncError("server", f"Unknown note service: {name}") from None
    return cls(server, token, transport=transport)  # type: ignore[call-arg]


__all__ = ["SERVICES", "NoteService", "NoteSyncError", "RemoteNote", "create"]
