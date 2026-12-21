"""KOReader sync (kosync): reading progress shared with KOReader through a sync server.

The protocol is KOReader's own (koreader-sync-server): JSON over HTTP, a user name and
the MD5 of the password in ``x-auth-user`` / ``x-auth-key`` headers. A book is
identified by :func:`partial_md5` of its file, as KOReader's default "binary" document
matching does, so the same file matches on every device. Positions are CREngine
XPointers, which ``reader.js`` converts to and from foliate's CFIs.
"""

from __future__ import annotations

import hashlib
import os
import uuid
from dataclasses import dataclass
from typing import Any

import httpx

from avid import __version__
from avid.core.opds.client import is_local_host

DEFAULT_SERVER = "https://sync.koreader.rocks"
ACCEPT = "application/vnd.koreader.v1+json"
TIMEOUT = httpx.Timeout(10.0, connect=5.0)
MAX_RESPONSE = 64 * 1024  # progress records are a few hundred bytes

SAMPLE = 1024


def partial_md5(path: str | os.PathLike[str]) -> str:
    """KOReader's ``util.partialMD5``: 1 KB samples at 1024 << 2i for i = -1 … 10.

    In LuaJIT ``lshift(1024, -2)`` shifts by 30 (the count is taken mod 32) and
    overflows to 0, so the first sample is the start of the file; then 1 KB, 4 KB,
    16 KB … 1 GB, stopping at the first offset past the end.
    """
    digest = hashlib.md5(usedforsecurity=False)
    with open(path, "rb") as f:
        for i in range(-1, 11):
            offset = 0 if i < 0 else SAMPLE << (2 * i)
            f.seek(offset)
            sample = f.read(SAMPLE)
            if not sample:
                break
            digest.update(sample)
    return digest.hexdigest()


def password_key(password: str) -> str:
    """What KOReader sends (and stores) in place of the password."""
    return hashlib.md5(password.encode(), usedforsecurity=False).hexdigest()


def new_device_id() -> str:
    """KOReader's device ids are 32 upper-case hex digits."""
    return uuid.uuid4().hex.upper()


def normalize_server(url: str) -> str:
    url = url.strip().rstrip("/")
    if url and "://" not in url:
        url = "https://" + url
    return url


class KosyncError(Exception):
    """kind: "auth" (wrong user name or password), "exists" (registering a taken name),
    "insecure", "network", "server"."""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind


@dataclass(frozen=True)
class Progress:
    document: str
    progress: str  # a CREngine XPointer for reflowable books, a page number for others
    percentage: float
    device: str
    device_id: str
    timestamp: int

    @classmethod
    def from_json(cls, data: Any) -> Progress | None:
        if not isinstance(data, dict) or not data.get("document"):
            return None
        try:
            percentage = min(max(float(data.get("percentage") or 0), 0.0), 1.0)
            timestamp = int(data.get("timestamp") or 0)
        except (TypeError, ValueError):
            return None
        return cls(
            document=str(data["document"]),
            progress=str(data.get("progress") or ""),
            percentage=percentage,
            device=str(data.get("device") or ""),
            device_id=str(data.get("device_id") or ""),
            timestamp=timestamp,
        )


class KosyncClient:
    def __init__(
        self,
        server: str,
        username: str,
        key: str,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.server = normalize_server(server)
        if self.server.startswith("http://") and not is_local_host(self.server):
            raise KosyncError(
                "insecure", "The sync server must use https unless it's on this network."
            )
        self.username = username
        self._http = httpx.Client(
            timeout=TIMEOUT,
            transport=transport,
            follow_redirects=False,
            headers={
                "Accept": ACCEPT,
                "User-Agent": f"Avid/{__version__}",
                "x-auth-user": username,
                "x-auth-key": key,
            },
        )

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> KosyncClient:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def _call(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        try:
            response = self._http.request(method, self.server + path, json=body)
        except httpx.HTTPError as exc:
            raise KosyncError("network", f"Couldn't reach the sync server ({exc}).") from exc
        if response.status_code == 401:
            raise KosyncError("auth", "The user name or password is wrong.")
        if response.status_code == 402:
            raise KosyncError("exists", "That user name is taken on this server.")
        if response.status_code >= 400:
            raise KosyncError("server", f"The sync server answered {response.status_code}.")
        if len(response.content) > MAX_RESPONSE:
            raise KosyncError("server", "The sync server's answer is too large.")
        try:
            return response.json() if response.content else {}
        except ValueError as exc:
            raise KosyncError("server", "The sync server's answer isn't JSON.") from exc

    def register(self, password_key: str) -> None:
        self._call("POST", "/users/create", {"username": self.username, "password": password_key})

    def authorize(self) -> None:
        self._call("GET", "/users/auth")

    def get_progress(self, document: str) -> Progress | None:
        return Progress.from_json(self._call("GET", f"/syncs/progress/{document}"))

    def update_progress(
        self, document: str, progress: str, percentage: float, device: str, device_id: str
    ) -> None:
        self._call(
            "PUT",
            "/syncs/progress",
            {
                "document": document,
                "progress": progress,
                "percentage": round(min(max(percentage, 0.0), 1.0), 4),
                "device": device,
                "device_id": device_id,
            },
        )
