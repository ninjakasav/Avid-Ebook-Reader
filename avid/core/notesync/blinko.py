"""Blinko (blinko.space): the note service behind ``<server>/api/v1/note/...``.

Requests carry the user's access token (made in Blinko's settings) as a bearer token;
Avid never sees the Blinko password. The book's note is a Blinko "note" (type 1, not a
short "blinko" note), and the ``#avid/books`` line in it files it under that tag.

From Blinko's OpenAPI reference: ``POST /v1/note/upsert`` creates or updates,
``POST /v1/note/detail`` reads one note, ``POST /v1/note/list`` searches.
"""

from __future__ import annotations

from typing import Any

import httpx

from avid import __version__
from avid.core.notesync.base import NoteService, NoteSyncError, RemoteNote
from avid.core.notesync.document import BookKey
from avid.core.opds.client import is_local_host

TIMEOUT = httpx.Timeout(20.0, connect=5.0)
MAX_RESPONSE = 4 * 1024 * 1024
NOTE_TYPE = 1  # 0 is a "blinko" (a short note), 1 a note, 2 a to-do


def normalize_server(url: str) -> str:
    url = url.strip().rstrip("/")
    if url and "://" not in url:
        url = "https://" + url
    return url.removesuffix("/api").rstrip("/")


def _id(value: Any) -> str:
    return str(value) if isinstance(value, (int, str)) and str(value) else ""


def _note(data: Any) -> RemoteNote | None:
    if not isinstance(data, dict) or not _id(data.get("id")):
        return None
    return RemoteNote(
        id=_id(data["id"]),
        content=str(data.get("content") or ""),
        updated_at=str(data.get("updatedAt") or ""),
        trashed=bool(data.get("isRecycle")) or bool(data.get("isArchived")),
    )


class BlinkoService(NoteService):
    name = "blinko"
    label = "Blinko"

    def __init__(
        self, server: str, token: str, *, transport: httpx.BaseTransport | None = None
    ) -> None:
        self.server = normalize_server(server)
        if not self.server:
            raise NoteSyncError("server", "Enter the address of your Blinko server.")
        if self.server.startswith("http://") and not is_local_host(self.server):
            raise NoteSyncError(
                "insecure", "The Blinko server must use https unless it's on this network."
            )
        if not token:
            raise NoteSyncError("auth", "Enter an access token from Blinko's settings.")
        self._http = httpx.Client(
            timeout=TIMEOUT,
            transport=transport,
            follow_redirects=False,
            headers={
                "Accept": "application/json",
                "Authorization": f"Bearer {token}",
                "User-Agent": f"Avid/{__version__}",
            },
        )

    def close(self) -> None:
        self._http.close()

    def _call(self, path: str, body: dict[str, Any], *, missing_ok: bool = False) -> Any:
        try:
            response = self._http.post(f"{self.server}/api{path}", json=body)
        except httpx.HTTPError as exc:
            raise NoteSyncError("network", f"Couldn't reach Blinko ({exc}).") from exc
        status = response.status_code
        if status in (401, 403):
            raise NoteSyncError("auth", "Blinko refused the access token.")
        if status == 404 and missing_ok:
            return None
        if status >= 400:
            raise NoteSyncError("server", f"Blinko answered {status}{_reason(response)}.")
        if len(response.content) > MAX_RESPONSE:
            raise NoteSyncError("server", "Blinko's answer is too large.")
        if not response.content:
            return None
        try:
            return response.json()
        except ValueError as exc:
            raise NoteSyncError(
                "server", "Blinko's answer isn't JSON. Is this the Blinko address?"
            ) from exc

    def check(self) -> None:
        notes = self._call("/v1/note/list", {"page": 1, "size": 1, "type": -1})
        if not isinstance(notes, list):
            raise NoteSyncError("server", "That doesn't look like a Blinko server.")

    def find(self, key: BookKey) -> RemoteNote | None:
        needle = f'"md5":"{key.md5}"'
        notes = self._call(
            "/v1/note/list",
            {
                "searchText": key.md5,
                "page": 1,
                "size": 30,
                "orderBy": "desc",
                "type": -1,
                "isArchived": False,
                "isRecycle": False,
            },
        )
        for data in notes if isinstance(notes, list) else []:
            note = _note(data)
            if note is not None and not note.trashed and needle in note.content:
                return note
        return None

    def get(self, remote_id: str) -> RemoteNote | None:
        try:
            number = int(remote_id)
        except ValueError:
            return None
        return _note(self._call("/v1/note/detail", {"id": number}, missing_ok=True))

    def put(self, remote_id: str | None, content: str, key: BookKey) -> RemoteNote:
        body: dict[str, Any] = {
            "content": content,
            "type": NOTE_TYPE,
            "metadata": {"avid": {"md5": key.md5, "id": key.identifier}},
        }
        if remote_id:
            body["id"] = int(remote_id)
        try:
            answer = self._call("/v1/note/upsert", body)
        except NoteSyncError as exc:
            if exc.kind != "server" or "400" not in str(exc):
                raise
            body.pop("metadata")  # an older server that won't take it
            answer = self._call("/v1/note/upsert", body)
        note = _note(answer)
        if note is None and remote_id:
            note = self.get(remote_id)
        if note is None:
            note = self.find(key)  # upsert answers nothing on some versions
        if note is None:
            raise NoteSyncError("server", "Blinko saved the note but couldn't find it again.")
        return note


def _reason(response: httpx.Response) -> str:
    try:
        data = response.json()
    except ValueError:
        return ""
    message = data.get("message") if isinstance(data, dict) else None
    return f": {str(message)[:200]}" if message else ""
