"""Fetching OPDS feeds: one httpx client per catalog.

- HTTP Basic credentials go only to the catalog's own origin (scheme, host and port).
  httpx already drops them on a redirect to another origin; covers and feed links on
  other hosts never get them either.
- Feed pages are cached for five minutes and revalidated with ETag/Last-Modified.
- Responses are size-capped, and a page that is neither OPDS 1 nor OPDS 2 is an error.
"""

from __future__ import annotations

import ipaddress
import logging
import threading
import time
from collections.abc import Callable, Generator
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx

from avid import __version__
from avid.core.opds.atom import ParseError, parse_atom, parse_opensearch
from avid.core.opds.model import Feed
from avid.core.opds.opds2 import expand_template, parse_opds2

TIMEOUT = httpx.Timeout(30.0, connect=10.0)
CACHE_SECONDS = 300
MAX_FEED_BYTES = 16 * 1024 * 1024
MAX_IMAGE_BYTES = 8 * 1024 * 1024
ACCEPT = (
    "application/opds+json, application/atom+xml;profile=opds-catalog;q=0.95, "
    "application/atom+xml;q=0.9, application/json;q=0.8, application/xml;q=0.5, */*;q=0.1"
)
USER_AGENT = f"Avid/{__version__}"
log = logging.getLogger("avid.opds")


def loggable(url: str) -> str:
    """A URL for the log: host and path, without the query (it may hold keys)."""
    parts = urlsplit(url)
    return f"{parts.netloc}{parts.path}" + ("?…" if parts.query else "")


class OpdsError(Exception):
    """A catalog couldn't be read. `kind` says why: auth, network, http or format."""

    def __init__(self, kind: str, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.kind = kind
        self.status = status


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


class _SameOriginBasic(httpx.Auth):
    def __init__(self, catalog_url: str, username: str, password: str) -> None:
        self._origin = origin(catalog_url)
        self._basic = httpx.BasicAuth(username, password)

    def auth_flow(self, request: httpx.Request) -> Generator[httpx.Request, httpx.Response]:
        if origin(str(request.url)) == self._origin:
            yield from self._basic.auth_flow(request)
        else:
            yield request


class DownloadCancelled(Exception):
    pass


@dataclass
class Downloaded:
    url: str
    content_type: str
    size: int
    resumed: bool


def _range_start(headers: httpx.Headers) -> int | None:
    """The first byte of a 206 answer: `Content-Range: bytes 1000-1999/2000`."""
    value = headers.get("content-range", "")
    try:
        return int(value.split()[1].split("-")[0])
    except (IndexError, ValueError):
        return None


@dataclass
class Fetched:
    status: int
    url: str
    headers: httpx.Headers
    content: bytes = b""


@dataclass
class _Cached:
    at: float
    feed: Feed
    etag: str = ""
    modified: str = ""


def parse_feed(data: bytes, content_type: str, url: str) -> Feed:
    """Detect the format from the content (servers often send a vague type)."""
    head = data[:512].lstrip()
    kind = content_type.lower()
    if head.startswith((b"{", b"[")) or "json" in kind:
        return parse_opds2(data, url)
    if head.startswith(b"<") or "xml" in kind:
        lowered = head.lower()
        if lowered.startswith((b"<!doctype html", b"<html")):
            raise ParseError("this address is a web page, not an OPDS feed")
        return parse_atom(data, url)
    raise ParseError("this address is not an OPDS feed")


class OpdsClient:
    def __init__(
        self,
        url: str,
        username: str = "",
        password: str = "",
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.url = url
        auth = _SameOriginBasic(url, username, password) if username else None
        self._http = httpx.Client(
            auth=auth,
            timeout=TIMEOUT,
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT},
            transport=transport,
        )
        self._cache: dict[str, _Cached] = {}
        self._templates: dict[str, str] = {}
        self._lock = threading.Lock()

    def close(self) -> None:
        self._http.close()

    # -- requests ------------------------------------------------------------------------

    def _get(
        self, url: str, accept: str, limit: int, headers: dict[str, str] | None = None
    ) -> Fetched:
        started = time.monotonic()
        shown = loggable(url)
        log.info("GET %s", shown)
        try:
            fetched = self._fetch(url, accept, limit, headers)
        except OpdsError as exc:
            log.info("GET %s failed after %.2fs: %s", shown, time.monotonic() - started, exc)
            raise
        log.info(
            "GET %s → %d, %s bytes in %.2fs",
            shown,
            fetched.status,
            f"{len(fetched.content):,}",
            time.monotonic() - started,
        )
        return fetched

    def _fetch(self, url: str, accept: str, limit: int, headers: dict[str, str] | None) -> Fetched:
        scheme = urlsplit(url).scheme.lower()
        if scheme not in ("http", "https"):
            raise OpdsError("format", f"unsupported address: {url}")
        try:
            with self._http.stream(
                "GET", url, headers={"Accept": accept, **(headers or {})}
            ) as response:
                if response.status_code in (401, 403) and origin(url) == origin(self.url):
                    raise OpdsError(
                        "auth", "the server asks for a username and password", response.status_code
                    )
                if response.status_code == 304:
                    return Fetched(304, str(response.url), response.headers)
                if response.status_code >= 400:
                    raise OpdsError(
                        "http", f"the server returned {response.status_code}", response.status_code
                    )
                declared = int(response.headers.get("content-length") or 0)
                if declared > limit:
                    raise OpdsError("format", "the response is too large")
                chunks = []
                size = 0
                for chunk in response.iter_bytes():
                    size += len(chunk)
                    if size > limit:
                        raise OpdsError("format", "the response is too large")
                    chunks.append(chunk)
                return Fetched(
                    response.status_code, str(response.url), response.headers, b"".join(chunks)
                )
        except httpx.TimeoutException as exc:
            raise OpdsError("network", "the server took too long to answer") from exc
        except httpx.TooManyRedirects as exc:
            raise OpdsError("network", "too many redirects") from exc
        except httpx.HTTPError as exc:
            raise OpdsError("network", _network_message(exc)) from exc

    def feed(self, url: str, *, fresh: bool = False) -> Feed:
        """The feed at `url`, from the cache when it is under five minutes old."""
        with self._lock:
            cached = self._cache.get(url)
        if cached and not fresh and time.monotonic() - cached.at < CACHE_SECONDS:
            return cached.feed
        headers = {}
        if cached and cached.etag:
            headers["If-None-Match"] = cached.etag
        if cached and cached.modified:
            headers["If-Modified-Since"] = cached.modified
        response = self._get(url, ACCEPT, MAX_FEED_BYTES, headers)
        if response.status == 304 and cached:
            cached.at = time.monotonic()
            return cached.feed
        final = response.url
        started = time.monotonic()
        try:
            feed = parse_feed(response.content, response.headers.get("content-type", ""), final)
        except ParseError as exc:
            log.info("parse %s failed: %s", loggable(final), exc)
            raise OpdsError("format", str(exc)) from exc
        log.info(
            "parsed %s: %s, %d links, %d books in %.2fs",
            loggable(final),
            feed.version_label,
            len(feed.navigation),
            len(feed.publications),
            time.monotonic() - started,
        )
        with self._lock:
            self._cache[url] = _Cached(
                time.monotonic(),
                feed,
                response.headers.get("etag", ""),
                response.headers.get("last-modified", ""),
            )
        return feed

    def search_url(self, feed: Feed, terms: str) -> str:
        """Where to search `terms` from `feed`: an OPDS 2 template, or the template in
        the OpenSearch description it links. "" when the feed has no search."""
        link = feed.search_link
        if link is None or not terms.strip():
            return ""
        if link.templated or "{" in link.href:
            return urljoin(feed.url, expand_template(link.href, terms.strip()))
        template = self._templates.get(link.href)
        if template is None:
            response = self._get(
                link.href,
                "application/opensearchdescription+xml, application/xml;q=0.9, */*;q=0.1",
                1024 * 1024,
            )
            try:
                template = parse_opensearch(response.content, response.url)
            except ParseError as exc:
                raise OpdsError("format", f"the search description is broken: {exc}") from exc
            self._templates[link.href] = template
        return urljoin(link.href, expand_template(template, terms.strip())) if template else ""

    def download(
        self,
        url: str,
        part: Path,
        *,
        limit: int,
        progress: Callable[[int, int | None], None] | None = None,
        cancel: threading.Event | None = None,
    ) -> Downloaded:
        """Stream `url` into `part`, resuming from its current size with a Range request
        when the server allows it. Raises OpdsError, or DownloadCancelled."""
        offset = part.stat().st_size if part.exists() else 0
        headers = {"Accept": "*/*"}
        if offset:
            headers["Range"] = f"bytes={offset}-"
        log.info("download %s from byte %d", loggable(url), offset)
        try:
            with self._http.stream("GET", url, headers=headers) as response:
                status = response.status_code
                if status in (401, 403) and origin(url) == origin(self.url):
                    raise OpdsError("auth", "the server asks for a username and password", status)
                if status == 416 and offset:
                    part.unlink(missing_ok=True)  # the partial file is no use; start over
                    raise OpdsError("http", "the server couldn't resume; try again", status)
                if status >= 400:
                    raise OpdsError("http", f"server returned {status}", status)
                resumed = status == 206 and _range_start(response.headers) == offset
                if not resumed:
                    offset = 0
                length = int(response.headers.get("content-length") or 0) or None
                total = offset + length if length is not None else None
                if total is not None and total > limit:
                    raise OpdsError("format", f"the file is larger than {limit // 2**20:,} MB")
                done = offset
                with part.open("ab" if resumed else "wb") as out:
                    for chunk in response.iter_bytes(64 * 1024):
                        if cancel is not None and cancel.is_set():
                            raise DownloadCancelled
                        done += len(chunk)
                        if done > limit:
                            raise OpdsError(
                                "format", f"the file is larger than {limit // 2**20:,} MB"
                            )
                        out.write(chunk)
                        if progress is not None:
                            progress(done, total)
                if total is not None and done < total:
                    raise OpdsError("network", "the connection closed before the end")
                return Downloaded(
                    str(response.url), response.headers.get("content-type", ""), done, resumed
                )
        except httpx.TimeoutException as exc:
            raise OpdsError("network", "the server took too long to answer") from exc
        except httpx.TooManyRedirects as exc:
            raise OpdsError("network", "too many redirects") from exc
        except httpx.HTTPError as exc:
            raise OpdsError("network", _network_message(exc)) from exc

    def image(self, url: str) -> bytes:
        response = self._get(url, "image/*", MAX_IMAGE_BYTES)
        if not response.headers.get("content-type", "image/").lower().startswith("image/"):
            raise OpdsError("format", "not an image")
        return response.content


def _network_message(exc: httpx.HTTPError) -> str:
    text = str(exc) or type(exc).__name__
    lowered = text.lower()
    if (
        "name or service not known" in lowered
        or "nodename nor servname" in lowered
        or "getaddrinfo" in lowered
    ):
        return "the server's name could not be found"
    if "connection refused" in lowered:
        return "the server refused the connection"
    if "certificate" in lowered or "ssl" in lowered:
        return "the server's certificate could not be verified"
    return f"could not reach the server ({text})"


@dataclass
class Probe:
    ok: bool
    version: str = ""
    title: str = ""
    count: int | None = None
    error: str = ""
    auth_required: bool = False


def probe(url: str, username: str = "", password: str = "", *, transport=None) -> Probe:
    """Test connection (frame 10): fetch the feed and report what it is."""
    client = OpdsClient(url, username, password, transport=transport)
    try:
        feed = client.feed(url, fresh=True)
    except OpdsError as exc:
        if exc.kind == "auth":
            message = "the username or password was not accepted" if username else str(exc)
            return Probe(False, error=message, auth_required=True)
        return Probe(False, error=str(exc))
    finally:
        client.close()
    return Probe(True, feed.version_label, feed.title, feed.book_count())
