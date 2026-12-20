"""The reader's web side: the avid:// scheme, and the guard that keeps book content offline.

Everything the reader page loads comes from one origin, ``avid://app``:

- ``avid://app/web/<path>`` serves files under ``avid/web`` (the host page, foliate-js),
- ``avid://app/fonts/<file>`` serves the bundled fonts, so books can use them,
- ``avid://app/qwebchannel.js`` serves Qt's web channel client from Qt's resources,
- ``avid://app/book/<id>/<name>`` streams a book, but only one the reader has opened.

The page never sees a file:// path. :class:`RequestGuard` blocks every request that
is not to avid://, blob: or data:, so a book with remote images, fonts or scripts
makes no network request; it keeps a log of what it blocked for tests and debugging.
"""

from __future__ import annotations

import logging
import mimetypes
import threading
from collections import deque
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QFile, QIODevice, QObject, QUrl
from PySide6.QtWebEngineCore import (
    QWebEngineUrlRequestInfo,
    QWebEngineUrlRequestInterceptor,
    QWebEngineUrlRequestJob,
    QWebEngineUrlScheme,
    QWebEngineUrlSchemeHandler,
)

log = logging.getLogger(__name__)

SCHEME = b"avid"
HOST = "app"
ORIGIN = "avid://app"
WEB_DIR = Path(__file__).resolve().parent.parent / "web"
FONTS_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"
WEBCHANNEL_JS = ":/qtwebchannel/qwebchannel.js"

ALLOWED_SCHEMES = frozenset({"avid", "blob", "data"})

MIME_TYPES = {
    ".html": "text/html",
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".css": "text/css",
    ".svg": "image/svg+xml",
    ".json": "application/json",
    ".ttf": "font/ttf",
    ".otf": "font/otf",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
}


def register_scheme() -> None:
    """Declare avid:// to Qt WebEngine. Must run before the application object exists."""
    if QWebEngineUrlScheme.schemeByName(SCHEME).name() == SCHEME:
        return
    scheme = QWebEngineUrlScheme(SCHEME)
    scheme.setSyntax(QWebEngineUrlScheme.Syntax.Host)
    # Not LocalScheme: with file access off, Chromium gives local-scheme pages an opaque
    # origin, and foliate-js's blob: section frames are then refused. Remote requests are
    # stopped by the page's content security policy and by RequestGuard instead.
    flag = QWebEngineUrlScheme.Flag
    scheme.setFlags(flag.SecureScheme | flag.FetchApiAllowed)
    QWebEngineUrlScheme.registerScheme(scheme)


def mime_type(name: str) -> str:
    suffix = Path(name).suffix.lower()
    return MIME_TYPES.get(suffix) or mimetypes.guess_type(name)[0] or "application/octet-stream"


def book_url(book_id: int, path: str) -> str:
    """The URL the page fetches a book from. The file name keeps the real extension,
    because foliate-js tells CBZ and FB2 apart by name."""
    name = Path(path).name.lower()
    suffix = ".fb2.zip" if name.endswith(".fb2.zip") else Path(name).suffix
    return f"{ORIGIN}/book/{book_id}/book{suffix}"


def _inside(root: Path, rel: str) -> Path | None:
    """`root/rel` if it is a file inside root (no .. escapes), else None."""
    try:
        path = (root / rel).resolve()
        path.relative_to(root.resolve())
    except (ValueError, OSError):
        return None
    return path if path.is_file() else None


class AvidSchemeHandler(QWebEngineUrlSchemeHandler):
    """Serves avid:// URLs. Books must be allowed first with :meth:`allow_book`."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._books: dict[int, str] = {}

    def allow_book(self, book_id: int, path: str) -> None:
        self._books[book_id] = path

    def forget_book(self, book_id: int) -> None:
        self._books.pop(book_id, None)

    def requestStarted(self, job: QWebEngineUrlRequestJob) -> None:
        url = job.requestUrl()
        error = QWebEngineUrlRequestJob.Error
        if url.host() != HOST:
            job.fail(error.UrlInvalid)
            return
        if job.requestMethod() not in (b"GET", QByteArray(b"GET")):
            job.fail(error.RequestDenied)
            return
        path = url.path(QUrl.ComponentFormattingOption.FullyDecoded)
        parts = [p for p in path.split("/") if p]
        if not parts:
            job.fail(error.UrlNotFound)
            return

        if parts[0] == "web":
            target = _inside(WEB_DIR, "/".join(parts[1:]))
            self._reply_file(job, target)
        elif parts[0] == "fonts" and len(parts) == 2:
            self._reply_file(job, _inside(FONTS_DIR, parts[1]))
        elif parts == ["qwebchannel.js"]:
            self._reply_resource(job, WEBCHANNEL_JS, "text/javascript")
        elif parts[0] == "book" and len(parts) == 3 and parts[1].isdigit():
            book_path = self._books.get(int(parts[1]))
            if book_path is None:
                job.fail(error.RequestDenied)
                return
            self._reply_file(job, Path(book_path), "application/octet-stream")
        else:
            job.fail(error.UrlNotFound)

    @staticmethod
    def _reply_file(job: QWebEngineUrlRequestJob, path: Path | None, mime: str = "") -> None:
        if path is None or not path.is_file():
            job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
            return
        device = QFile(str(path), job)
        if not device.open(QIODevice.OpenModeFlag.ReadOnly):
            job.fail(QWebEngineUrlRequestJob.Error.RequestFailed)
            return
        job.reply((mime or mime_type(path.name)).encode(), device)

    @staticmethod
    def _reply_resource(job: QWebEngineUrlRequestJob, resource: str, mime: str) -> None:
        source = QFile(resource)
        if not source.open(QIODevice.OpenModeFlag.ReadOnly):
            job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
            return
        buffer = QBuffer(job)
        buffer.setData(source.readAll())
        buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        job.reply(mime.encode(), buffer)


class RequestGuard(QWebEngineUrlRequestInterceptor):
    """Blocks every request that would leave the app: http(s), ftp, ws, file and so on."""

    LOG_SIZE = 200

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._lock = threading.Lock()
        self._blocked: deque[str] = deque(maxlen=self.LOG_SIZE)
        self._allowed: deque[str] = deque(maxlen=self.LOG_SIZE)

    def interceptRequest(self, info: QWebEngineUrlRequestInfo) -> None:
        url = info.requestUrl()
        allowed = url.scheme() in ALLOWED_SCHEMES
        with self._lock:
            (self._allowed if allowed else self._blocked).append(url.toString())
        if not allowed:
            info.block(True)
            log.info("blocked a request from book content: %s", url.toString())

    def blocked(self) -> list[str]:
        with self._lock:
            return list(self._blocked)

    def allowed(self) -> list[str]:
        with self._lock:
            return list(self._allowed)

    def clear(self) -> None:
        with self._lock:
            self._blocked.clear()
            self._allowed.clear()


def install(profile) -> tuple[AvidSchemeHandler, RequestGuard]:
    """Install the avid:// handler and the request guard on a WebEngine profile."""
    handler = AvidSchemeHandler(profile)
    guard = RequestGuard(profile)
    profile.installUrlSchemeHandler(QByteArray(SCHEME), handler)
    profile.setUrlRequestInterceptor(guard)
    return handler, guard
