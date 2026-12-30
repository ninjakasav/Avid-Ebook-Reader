"""Passwords and tokens, for catalogs, KOReader sync and note services.

They go to the system keyring (Secret Service or KWallet on Linux), never to the
database. `Secrets` wraps keyring so tests and scratch runs can use memory instead.
"""

from __future__ import annotations

import contextlib
import logging

log = logging.getLogger(__name__)

KEYRING_SERVICE = "avid"


class SecretError(Exception):
    """The keyring refused to store a password."""


class Secrets:
    """Passwords by catalog id or by name. With `memory=True` nothing leaves the process."""

    def __init__(self, memory: bool = False) -> None:
        self._memory: dict[str, str] | None = {} if memory else None

    @staticmethod
    def _key(name: int | str) -> str:
        """A catalog's id, or a name for other secrets (``"kosync"``)."""
        return name if isinstance(name, str) else f"catalog:{name}"

    def get(self, name: int | str) -> str:
        if self._memory is not None:
            return self._memory.get(self._key(name), "")
        import keyring
        from keyring.errors import KeyringError

        try:
            return keyring.get_password(KEYRING_SERVICE, self._key(name)) or ""
        except KeyringError as exc:
            log.warning("the system keyring can't be read: %s", exc)
            return ""

    def set(self, name: int | str, password: str) -> None:
        if self._memory is not None:
            self._memory[self._key(name)] = password
            return
        import keyring
        from keyring.errors import KeyringError

        try:
            keyring.set_password(KEYRING_SERVICE, self._key(name), password)
        except KeyringError as exc:
            raise SecretError(f"the system keyring refused the password: {exc}") from exc

    def delete(self, name: int | str) -> None:
        if self._memory is not None:
            self._memory.pop(self._key(name), None)
            return
        import keyring
        from keyring.errors import KeyringError, PasswordDeleteError

        with contextlib.suppress(PasswordDeleteError, KeyringError):
            keyring.delete_password(KEYRING_SERVICE, self._key(name))
