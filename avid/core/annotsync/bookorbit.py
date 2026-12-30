"""BookOrbit's highlight exchange, which its KOReader plugin uses.

It lives below the KOReader sync address (``/plugin/annotations/exchange``) with the same
account, and knows a book by the same partial MD5. A device sends what it has and gets what
it lacks; the server repeats that until the device confirms it. BookOrbit passes the
highlights on to Kobo and KOReader devices, and converts the positions: here they are pairs
of CREngine XPointers.

Deletions aren't written yet. Every request says that its list of highlights isn't
complete, so the server never takes one that is missing for deleted; and the deletions it
offers are only passed on.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any

import httpx

from avid import __version__
from avid.core.kosync import TOO_MANY
from avid.core.net import USER_AGENT, ServiceError, normalize_server, plain_http_to_public

EXCHANGE = "/plugin/annotations/exchange"
CONFIRM = "/plugin/annotations/exchange-ack"
TIMEOUT = httpx.Timeout(60.0, connect=5.0)  # the server converts positions as it answers
MAX_RESPONSE = 8 * 1024 * 1024
MAX_CONFIRMED = 200  # per request
MAX_KEYS = 5000
MAX_CHANGES = 50


class HighlightsError(ServiceError):
    """kind: "auth", "insecure", "network", "server", "unsupported" (the server has no
    highlight exchange), "unmatched" (it doesn't have this book), "different" (it has
    another copy of it)."""


@dataclass(frozen=True)
class RemoteHighlight:
    server_id: int
    version: int
    start: str  # XPointers
    end: str
    text: str
    note: str
    color: str  # KOReader's names
    drawer: str
    chapter: str
    datetime: str = ""  # made; with `start`, its identity on the server. Local time.
    updated: str = ""
    key: str = ""  # an edit's: the identity it was confirmed with

    @classmethod
    def from_json(cls, data: Any) -> RemoteHighlight | None:
        if not isinstance(data, dict) or data.get("posFormat", "xpointer") != "xpointer":
            return None
        server_id, version = data.get("serverId"), data.get("version")
        if type(server_id) is not int or type(version) is not int:
            return None

        def text(key: str) -> str:
            value = data.get(key)
            return value if isinstance(value, str) else ""

        return cls(
            server_id=server_id,
            version=version,
            start=text("pos0"),
            end=text("pos1"),
            text=text("text"),
            note=text("note"),
            color=text("color"),
            drawer=text("drawer"),
            chapter=text("chapter"),
            datetime=text("datetime"),
            updated=text("datetimeUpdated"),
            key=text("key"),
        )


@dataclass(frozen=True)
class Removal:
    """A highlight deleted on the server."""

    server_id: int
    key: str
    datetime: str
    start: str = ""  # the server doesn't say


@dataclass(frozen=True)
class Offer:
    highlights: list[RemoteHighlight]  # new ones and edited ones
    unplaced: int  # ones the server itself has no position for in this file
    more: bool  # there are others it didn't get to
    removals: tuple[Removal, ...] = ()  # repeated until confirmed, like the highlights
    trashed: int = 0  # how many the server deleted because of this request


@dataclass(frozen=True)
class Change:
    """A highlight made or edited here, in the server's terms. `datetime` and `start` say
    which one it is, so sending it twice is the same as once."""

    datetime: str
    updated: str
    start: str
    end: str
    text: str
    note: str
    color: str
    drawer: str
    chapter: str

    def to_json(self) -> dict[str, Any]:
        data = {
            "datetime": self.datetime,
            "datetimeUpdated": self.updated,
            "drawer": self.drawer,
            "color": self.color,
            "text": self.text,
            "posFormat": "xpointer",
            "pos0": self.start,
        }
        # Left out when empty: for a note that means there is none (any more), and for a
        # chapter that the server keeps its own.
        optional = {"note": self.note, "chapter": self.chapter[:500], "pos1": self.end}
        return data | {k: v for k, v in optional.items() if v}


@dataclass(frozen=True)
class Confirmation:
    server_id: int
    version: int
    applied: bool  # False when it has no place in the book; the server then keeps offering it
    verified: bool  # its positions hold its text in this file
    start: str
    end: str

    def to_json(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "serverId": self.server_id,
            "version": self.version,
            "status": "applied" if self.applied else "failed",
            "pos0": self.start,
            "pos1": self.end,
        }
        if self.applied and self.verified:
            data["verified"] = True  # never False: that would mean it wasn't applied
        return data


class BookOrbitClient:
    def __init__(
        self,
        server: str,
        username: str,
        key: str,
        *,
        transport: httpx.BaseTransport | None = None,
        timeout: httpx.Timeout = TIMEOUT,
    ) -> None:
        self.server = normalize_server(server)
        if plain_http_to_public(self.server):
            raise HighlightsError(
                "insecure", "The sync server must use https unless it's on this network."
            )
        self._http = httpx.Client(
            timeout=timeout,
            transport=transport,
            follow_redirects=False,
            headers={
                "Accept": "application/json",
                "User-Agent": USER_AGENT,
                "x-auth-user": username,
                "x-auth-key": key,
            },
        )

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> BookOrbitClient:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def exchange(
        self,
        device_id: str,
        document: str,
        changes: list[Change],
        *,
        new: bool = False,
        keep: list[tuple[str, str]] | None = None,
    ) -> Offer:
        """Send changes (MAX_CHANGES at most) and get what the server has for the book that
        this device hasn't confirmed. `new` says the device has nothing of this book, so it
        is offered everything again.

        `keep` DELETES: every highlight this device has confirmed goes to the server's trash
        unless its key or its time is in this list of (key, datetime)."""
        if keep is not None and (new or len(keep) > MAX_KEYS):
            raise ValueError("not a complete list")
        answer = self._post(
            EXCHANGE,
            {
                **_device(device_id),
                "books": [
                    {
                        "hash": document,
                        "keys": [{"k": k, "dt": at} for k, at in keep or ()],
                        # Without a list, nothing missing from it may read as deleted.
                        "keysComplete": keep is not None,
                        "sidecarState": "new" if new else "known",
                        "changes": [c.to_json() for c in changes],
                    }
                ],
            },
        )
        result = _result(answer, document)
        batch = result.get("toApply")
        if not isinstance(batch, dict):
            batch = {}
        found: dict[int, RemoteHighlight] = {}
        for kind in ("add", "edit"):
            for entry in _list(batch.get(kind)):
                highlight = RemoteHighlight.from_json(entry)
                if highlight is not None:
                    found[highlight.server_id] = highlight
        skipped = result.get("skippedNoPosition")
        applied = result.get("applied")
        trashed = applied.get("deviceDeleted") if isinstance(applied, dict) else 0
        return Offer(
            list(found.values()),
            skipped if isinstance(skipped, int) else 0,
            result.get("more") is True,
            tuple(
                Removal(entry["serverId"], str(entry.get("key")), str(entry.get("datetime")))
                for entry in _list(batch.get("delete"))
                if isinstance(entry, dict) and type(entry.get("serverId")) is int
            ),
            trashed if type(trashed) is int else 0,
        )

    def confirm(
        self,
        device_id: str,
        document: str,
        confirmations: list[Confirmation],
        removals: tuple[Removal, ...] = (),
    ) -> None:
        """Say what has been saved and deleted here; the rest is offered again."""
        for i in range(0, max(len(confirmations), len(removals)), MAX_CONFIRMED):
            applied = [c.to_json() for c in confirmations[i : i + MAX_CONFIRMED]]
            deleted = [
                {"serverId": r.server_id, "status": "applied"}
                for r in removals[i : i + MAX_CONFIRMED]
            ]
            answer = self._post(
                CONFIRM,
                {
                    **_device(device_id),
                    "books": [{"hash": document, "applied": applied, "deleted": deleted}],
                },
            )
            _result(answer, document)

    def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        content = bytearray()
        try:
            with self._http.stream("POST", self.server + path, json=body) as response:
                status = response.status_code
                for chunk in response.iter_bytes():
                    content += chunk
                    if len(content) > MAX_RESPONSE:
                        raise HighlightsError("server", "The sync server's answer is too large.")
        except httpx.HTTPError as exc:
            raise HighlightsError("network", f"Couldn't reach the sync server ({exc}).") from exc
        if status == 401:
            raise HighlightsError("auth", "The sync server refused the user name or password.")
        if status == 403:
            raise HighlightsError("auth", "Sync is turned off for this account on the server.")
        if status in (404, 405):
            raise HighlightsError("unsupported", "This sync server doesn't share highlights.")
        if status == 429:
            raise HighlightsError("server", TOO_MANY)
        if not 200 <= status < 300:
            raise HighlightsError("server", f"The sync server answered {status}.")
        try:
            data = json.loads(content)
        except ValueError as exc:
            raise HighlightsError("server", "The sync server's answer isn't JSON.") from exc
        if not isinstance(data, dict):
            raise HighlightsError("server", "The sync server's answer isn't what was expected.")
        return data


def _device(device_id: str) -> dict[str, Any]:
    return {
        "deviceId": device_id,
        "deviceModel": "Avid",
        "pluginVersion": f"avid-{__version__}"[:20],
        "deviceTime": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


def _result(answer: dict[str, Any], document: str) -> dict[str, Any]:
    if _has(answer, "unmatched", document):
        raise HighlightsError("unmatched", "The sync server doesn't have this book's file.")
    if _has(answer, "positionIncompatible", document):
        raise HighlightsError("different", "The sync server has a different copy of this book.")
    for result in _list(answer.get("results")):
        if isinstance(result, dict) and result.get("hash") == document:
            return result
    raise HighlightsError("server", "The sync server's answer has nothing about this book.")


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _has(answer: dict[str, Any], key: str, document: str) -> bool:
    listed = answer.get(key)
    return isinstance(listed, list) and document in listed
