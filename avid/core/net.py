"""What every network client shares: addresses, the user agent, and the error type.

Used by the OPDS client, KOReader sync and the note services, so none of them has to
import from another.
"""

from __future__ import annotations

import ipaddress
from urllib.parse import urlsplit

from avid import __version__

USER_AGENT = f"Avid/{__version__}"


class ServiceError(Exception):
    """A server couldn't be used. `kind` says why, for the interface to act on; each
    client's own subclass lists the kinds it raises."""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind


def with_scheme(url: str) -> str:
    """Trimmed, and with https:// when no scheme was typed."""
    url = url.strip()
    return "https://" + url if url and "://" not in url else url


def normalize_server(url: str) -> str:
    """A server's address as the user typed it, ready to append a path to."""
    return with_scheme(url.strip().rstrip("/"))


def loggable(url: str) -> str:
    """A URL for the log: host and path, without the query (it may hold keys)."""
    parts = urlsplit(url)
    return f"{parts.netloc}{parts.path}" + ("?…" if parts.query else "")


def origin(url: str) -> tuple[str, str, int | None]:
    parts = urlsplit(url)
    port = parts.port or {"http": 80, "https": 443}.get(parts.scheme)
    return (parts.scheme.lower(), (parts.hostname or "").lower(), port)


def is_local_host(url: str) -> bool:
    """Hosts on the local network: localhost, *.local, *.home.arpa, *.lan, and private,
    loopback or link-local addresses."""
    host = (urlsplit(url).hostname or "").lower().rstrip(".")
    if host in ("localhost",) or host.endswith(
        (".localhost", ".local", ".home.arpa", ".lan", ".internal")
    ):
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return "." not in host and bool(host)  # a bare machine name
    return address.is_private or address.is_loopback or address.is_link_local


def plain_http_to_public(url: str) -> bool:
    """Credentials would cross the internet unencrypted."""
    return urlsplit(url).scheme.lower() == "http" and not is_local_host(url)
