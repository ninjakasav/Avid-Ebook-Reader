"""What a note service must offer to keep one note per book.

A service moves the book's note (a Markdown string, see ``document.py``) to and from a
server; finding, parsing and merging are shared by every service. Implementations raise
:class:`NoteSyncError` for every failure.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import ClassVar

from avid.core.net import ServiceError
from avid.core.notesync.document import BookKey


class NoteSyncError(ServiceError):
    """kind: "auth" (the token or account was refused), "insecure" (plain http to a
    public host), "network" (unreachable), "server" (an unexpected answer)."""


@dataclass(frozen=True)
class RemoteNote:
    id: str
    content: str
    updated_at: str = ""
    trashed: bool = False  # in the server's bin or archived: treat as gone


class NoteService(ABC):
    name: ClassVar[str]  # the settings value, e.g. "blinko"
    label: ClassVar[str]  # what Settings shows, e.g. "Blinko"
    token_hint: ClassVar[str]  # where the user gets an access token, as a sentence

    @abstractmethod
    def check(self) -> None:
        """Raise NoteSyncError unless the server and the credentials work."""

    @abstractmethod
    def find(self, key: BookKey) -> RemoteNote | None:
        """The book's note, looked up by its book marker (a new device, a reinstall)."""

    @abstractmethod
    def get(self, remote_id: str) -> RemoteNote | None:
        """The note by id; None when it no longer exists."""

    @abstractmethod
    def put(self, remote_id: str | None, content: str, key: BookKey) -> RemoteNote:
        """Create the note (no id) or replace its content, and return it."""

    def close(self) -> None:  # noqa: B027  (optional)
        pass

    def __enter__(self) -> NoteService:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()
