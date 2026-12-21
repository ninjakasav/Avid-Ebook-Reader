"""Five fake OPDS servers made of the hand-written feeds in this folder.

Tests mount them on httpx with `transport()`. Run this file to serve them on
localhost for trying Avid by hand:

    .venv/bin/python -m tests.fixtures.feeds.servers

Calibre and Komga want HTTP Basic sign-in as `reader` / `fixture-password`.
Covers are generated images; downloads are small generated EPUB and CBZ files.
"""

from __future__ import annotations

import base64
import io
import re
import threading
import zlib
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import httpx

HERE = Path(__file__).parent
USERNAME = "reader"
PASSWORD = "fixture-password"
KAVITA_KEY = "9f3c1e2a-test-api-key"

ATOM = "application/atom+xml;profile=opds-catalog; charset=utf-8"
OPDS2 = "application/opds+json"
OSD = "application/opensearchdescription+xml"


@dataclass
class Server:
    name: str
    host: str  # the address tests use
    port: int  # the local port the script serves on
    root: str
    routes: dict[str, tuple[str, str]] = field(default_factory=dict)  # path?query → file, type
    auth: bool = False

    @property
    def url(self) -> str:
        return f"{self.host}{self.root}"

    def local_url(self) -> str:
        return f"http://127.0.0.1:{self.port}{self.root}"


SERVERS = [
    Server(
        "standardebooks",
        "https://standardebooks.org",
        8461,
        "/feeds/opds",
        {
            "/feeds/opds": ("root.xml", ATOM),
            "/feeds/opds/new-releases": ("new-releases.xml", ATOM),
            "/feeds/opds/subjects": ("subjects.xml", ATOM),
            "/feeds/opds/subjects/fiction": ("fiction.xml", ATOM),
            "/feeds/opds/subjects/fiction?sort=popular": ("fiction.xml", ATOM),
            "/feeds/opds/subjects/fiction?page=2": ("fiction-2.xml", ATOM),
            "/feeds/opds/all?query=austen": ("search-austen.xml", ATOM),
            "/ebooks/opensearch": ("opensearch.xml", OSD),
        },
    ),
    Server(
        "gutenberg",
        "https://www.gutenberg.org",
        8462,
        "/ebooks.opds/",
        {
            "/ebooks.opds/": ("root.xml", "application/atom+xml"),
            "/ebooks/search.opds/?sort_order=downloads": ("popular.xml", "application/atom+xml"),
            "/ebooks/search.opds/?sort_order=downloads&start_index=5": (
                "popular-2.xml",
                "application/atom+xml",
            ),
            "/ebooks/search.opds/?sort_order=release_date": ("latest.xml", "application/atom+xml"),
            "/ebooks/search.opds/?query=austen": ("search-austen.xml", "application/atom+xml"),
            "/catalog/osd-books.xml": ("osd-books.xml", OSD),
        },
    ),
    Server(
        "calibre",
        "http://calibre.home.arpa:8080",
        8463,
        "/opds",
        {
            "/opds": ("root.xml", "application/atom+xml; charset=utf-8"),
            "/opds/navcatalog/4f6e6577657374": (
                "newest.xml",
                "application/atom+xml; charset=utf-8",
            ),
            "/opds/search/austen": ("search-austen.xml", "application/atom+xml; charset=utf-8"),
        },
        auth=True,
    ),
    Server(
        "kavita",
        "http://kavita.local:5000",
        8464,
        f"/api/opds/{KAVITA_KEY}",
        {
            f"/api/opds/{KAVITA_KEY}": ("root.xml", "application/xml"),
            f"/api/opds/{KAVITA_KEY}/recently-added": ("recently-added.xml", "application/xml"),
            f"/api/opds/{KAVITA_KEY}/search": ("opensearch.xml", OSD),
            f"/api/opds/{KAVITA_KEY}/series?query=saga": ("search-saga.xml", "application/xml"),
        },
    ),
    Server(
        "komga",
        "https://komga.example.net",
        8465,
        "/opds/v2/catalog",
        {
            "/opds/v2/catalog": ("catalog.json", OPDS2),
            "/opds/v2/libraries": ("libraries.json", OPDS2),
            "/opds/v2/books/latest": ("latest.json", OPDS2),
            "/opds/v2/books/latest?page=1": ("latest-2.json", OPDS2),
            "/opds/v2/search?query=monstress": ("search-monstress.json", OPDS2),
        },
        auth=True,
    ),
]
BY_NAME = {s.name: s for s in SERVERS}

IMAGE_HINTS = ("cover", "thumb", "image", "/cache/epub/")
DOWNLOAD_EXTS = (".epub", ".kepub", ".azw3", ".mobi", ".cbz", ".images", "/file")


def _image(seed: str) -> bytes:
    from PIL import Image, ImageDraw

    hue = zlib.crc32(seed.encode()) % 360
    image = Image.new("RGB", (300, 450), f"hsl({hue}, 35%, 32%)")
    draw = ImageDraw.Draw(image)
    draw.rectangle((18, 18, 281, 431), outline=f"hsl({hue}, 40%, 62%)", width=3)
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=80)
    return buffer.getvalue()


KOMGA_EPUBS = {"0K2C", "0K3D"}
_BOOKS: dict[str, tuple[str, bytes]] = {}


def book_bytes(path: str) -> tuple[str, bytes]:
    """A real, small book for a download link: EPUB, CBZ or a MOBI header."""
    if path in _BOOKS:
        return _BOOKS[path]
    import tempfile

    from tests.core import books

    plain = urlsplit(path).path
    name = Path(plain).name
    stem = re.sub(r"[_-]+", " ", name.split(".")[0]).strip().title() or "Book"
    is_komga_epub = any(k in plain for k in KOMGA_EPUBS)
    with tempfile.TemporaryDirectory() as tmp:
        if "epub" in plain or "kepub" in plain or is_komga_epub:
            out = books.make_epub(
                Path(tmp) / "b.epub", stem, ("Fixture Author",), identifier=f"urn:fixture:{plain}"
            )
            result = ("application/epub+zip", out.read_bytes())
        elif "cbz" in plain or plain.endswith("/file"):
            out = books.make_cbz(Path(tmp) / "b.cbz")
            result = ("application/vnd.comicbook+zip", out.read_bytes())
        else:  # MOBI/AZW3: a PalmDB header is enough to pass the download check
            header = b"Fixture".ljust(60, b"\0") + b"BOOKMOBI" + b"\0" * 4028
            result = ("application/x-mobipocket-ebook", header)
    _BOOKS[path] = result
    return result


def respond(
    server: Server, path: str, authorization: str = "", range_header: str = ""
) -> tuple[int, dict[str, str], bytes]:
    """(status, headers, body) for `path` (with its query) on `server`."""
    if server.auth:
        expected = "Basic " + base64.b64encode(f"{USERNAME}:{PASSWORD}".encode()).decode()
        if authorization != expected:
            return 401, {"WWW-Authenticate": f'Basic realm="{server.name}"'}, b"sign in"
    route = server.routes.get(path)
    if route:
        name, kind = route
        body = (HERE / server.name / name).read_bytes()
        return 200, {"Content-Type": kind, "ETag": f'"{zlib.crc32(body):08x}"'}, body
    plain = urlsplit(path).path
    if any(h in path for h in IMAGE_HINTS) and not plain.endswith(DOWNLOAD_EXTS):
        return 200, {"Content-Type": "image/jpeg"}, _image(path)
    if plain.endswith(DOWNLOAD_EXTS) or "/get/" in plain or "/download/" in plain:
        kind, body = book_bytes(path)
        match = re.fullmatch(r"bytes=(\d+)-", range_header.strip())
        if match and int(match.group(1)) < len(body):
            start = int(match.group(1))
            ranged = f"bytes {start}-{len(body) - 1}/{len(body)}"
            return 206, {"Content-Type": kind, "Content-Range": ranged}, body[start:]
        return 200, {"Content-Type": kind}, body
    return 404, {"Content-Type": "text/plain"}, b"not found"


def transport(*, log: list[httpx.Request] | None = None) -> httpx.MockTransport:
    """All five servers on their test addresses. Requests are appended to `log`."""
    hosts = {urlsplit(s.host).netloc: s for s in SERVERS}

    def handle(request: httpx.Request) -> httpx.Response:
        if log is not None:
            log.append(request)
        server = hosts.get(request.url.netloc.decode())
        if server is None:
            raise httpx.ConnectError("Name or service not known", request=request)
        status, headers, body = respond(
            server,
            request.url.raw_path.decode(),
            request.headers.get("authorization", ""),
            request.headers.get("range", ""),
        )
        if request.headers.get("if-none-match") and request.headers.get(
            "if-none-match"
        ) == headers.get("ETag"):
            return httpx.Response(304, headers=headers, request=request)
        return httpx.Response(status, headers=headers, content=body, request=request)

    return httpx.MockTransport(handle)


def _rewrite(body: bytes, server: Server) -> bytes:
    """Absolute links in the feeds point at the real hosts; make them local."""
    return body.replace(server.host.encode(), f"http://127.0.0.1:{server.port}".encode())


def serve() -> None:
    def handler_for(server: Server) -> type[BaseHTTPRequestHandler]:
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                status, headers, body = respond(
                    server,
                    self.path,
                    self.headers.get("Authorization", ""),
                    self.headers.get("Range", ""),
                )
                body = _rewrite(body, server)
                self.send_response(status)
                for key, value in headers.items():
                    self.send_header(key, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *args) -> None:
                print(f"{server.name}: {format % args}")

        return Handler

    threads = []
    for server in SERVERS:
        httpd = ThreadingHTTPServer(("127.0.0.1", server.port), handler_for(server))
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        threads.append(thread)
        sign_in = f"  (sign in: {USERNAME} / {PASSWORD})" if server.auth else ""
        print(f"{server.name:15} {server.local_url()}{sign_in}")
    for thread in threads:
        thread.join()


if __name__ == "__main__":
    serve()
