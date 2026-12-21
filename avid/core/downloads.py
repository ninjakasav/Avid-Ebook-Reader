"""Downloads from catalogs into a library (PLAN §8): the queue, safe destinations,
and checking what arrived before it becomes a book.

A book goes to `<library>/OPDS/<catalog>/<Author> - <Title>.<ext>`. Every part of that
path comes from metadata, cleaned so it can't name a folder or climb out of the
library; the server's own file name (Content-Disposition) is never used. While it
downloads it is `<name>.part`, which the scanner skips.
"""

from __future__ import annotations

import os
import re
import time
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path

from avid.core.db import Database

STATES = ("queued", "active", "failed", "done", "cancelled")
MAX_BYTES = 1024 * 1024 * 1024  # 1 GB: larger than any book or comic volume
NAME_LIMIT = 120  # characters per path part, before the extension
ROOT_FOLDER = "OPDS"
EXTENSIONS = {
    "epub": ".epub",
    "kepub": ".kepub",
    "azw3": ".azw3",
    "mobi": ".mobi",
    "fb2": ".fb2",
    "cbz": ".cbz",
}
# A login page or error page sent with a 200 is the usual wrong answer.
REFUSED_TYPES = ("text/html", "application/xhtml+xml", "application/json", "text/plain")
RESERVED = {
    "con",
    "prn",
    "aux",
    "nul",
    *(f"com{i}" for i in range(10)),
    *(f"lpt{i}" for i in range(10)),
}
UNSAFE = re.compile(r'[\x00-\x1f\x7f/\\:*?"<>|]')


class DownloadError(Exception):
    pass


# -- names --------------------------------------------------------------------------------


def safe_part(text: str, fallback: str, limit: int = NAME_LIMIT) -> str:
    """One path component made from metadata: no separators, no control characters,
    no leading dots (so no `..` and no hidden files), not a reserved device name."""
    text = unicodedata.normalize("NFC", text or "")
    text = UNSAFE.sub(" ", text)
    # "../../x" becomes ".. .. x": drop the words that are only dots.
    text = " ".join(w for w in text.split() if w.strip("."))
    text = text.lstrip(".").strip()
    text = text.rstrip(". ")  # Windows drops trailing dots and spaces
    if len(text) > limit:
        text = text[:limit].rstrip(". ")
    if not text or text.lower().split(".")[0] in RESERVED:
        return fallback
    return text


def file_stem(title: str, authors: str) -> str:
    author = authors.split(",")[0].split("&")[0].strip()
    title = safe_part(title, "Untitled", NAME_LIMIT)
    author = safe_part(author, "", 60)
    return f"{author} - {title}" if author else title


def inside(root: Path, path: Path) -> bool:
    root = root.resolve()
    try:
        path.resolve().relative_to(root)
    except ValueError:
        return False
    return True


def destination(root: Path, catalog_name: str, title: str, authors: str, fmt: str) -> str:
    """A free path for a new book, relative to the library root:
    OPDS/<catalog>/<Author> - <Title>.<ext>, with " (2)" and so on when it's taken."""
    folder = Path(ROOT_FOLDER) / safe_part(catalog_name, "Catalog", 60)
    stem = file_stem(title, authors)
    ext = EXTENSIONS.get(fmt, ".bin")
    for n in range(1, 1000):
        name = f"{stem}{ext}" if n == 1 else f"{stem} ({n}){ext}"
        rel = folder / name
        full = root / rel
        if not inside(root, full):
            raise DownloadError("the file name would leave the library")
        if not full.exists() and not full.with_name(full.name + ".part").exists():
            return rel.as_posix()
    raise DownloadError("too many books with this name")


# -- checking what arrived -----------------------------------------------------------------


def verify(path: Path, fmt: str, content_type: str) -> str:
    """Check the file is the book it claims to be. Returns the extension to save it with
    (FB2 may arrive zipped). Raises DownloadError with a reason the user can read."""
    kind = content_type.split(";", 1)[0].strip().lower()
    if kind in REFUSED_TYPES:
        raise DownloadError(f"the server sent a web page ({kind}), not a book")
    with path.open("rb") as f:
        head = f.read(4096)
    if not head:
        raise DownloadError("the file is empty")
    is_zip = head.startswith(b"PK\x03\x04")
    if fmt in ("epub", "kepub"):
        if not is_zip:
            raise DownloadError("not an EPUB file")
        _check_zip(path, need="mimetype" if fmt == "epub" else None)
        return EXTENSIONS[fmt]
    if fmt == "cbz":
        if not is_zip:
            raise DownloadError("not a CBZ file")
        _check_zip(path)
        return ".cbz"
    if fmt in ("mobi", "azw3"):
        if head[60:68] not in (b"BOOKMOBI", b"TEXtREAd"):
            raise DownloadError("not a Kindle (MOBI/AZW3) file")
        return EXTENSIONS[fmt]
    if fmt == "fb2":
        if is_zip:
            _check_zip(path)
            return ".fb2.zip"
        text = head.lstrip(b"\xef\xbb\xbf \t\r\n")
        if not (text.startswith(b"<?xml") or text.startswith(b"<FictionBook")):
            raise DownloadError("not an FB2 file")
        return ".fb2"
    raise DownloadError(f"Avid can't open {fmt or 'this'} files")


def _check_zip(path: Path, need: str | None = None) -> None:
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
    except (zipfile.BadZipFile, OSError) as exc:
        raise DownloadError("the file is damaged (not a complete zip)") from exc
    if need and need not in names:
        raise DownloadError("not an EPUB file (no mimetype entry)")


def finish(root: Path, rel_path: str, ext: str) -> str:
    """Move `<rel_path>.part` to its final name with `ext`, taking a free name if
    another file has appeared there meanwhile. Returns the final relative path."""
    part = root / (rel_path + ".part")
    target = root / rel_path
    stem = target.name[: -len(Path(target.name).suffix)] if target.suffix else target.name
    for n in range(1, 1000):
        name = f"{stem}{ext}" if n == 1 else f"{stem} ({n}){ext}"
        final = target.with_name(name)
        if not inside(root, final):
            raise DownloadError("the file name would leave the library")
        if not final.exists():
            # os.link fails rather than overwrite a file that appears at the last moment.
            try:
                os.link(part, final)
            except FileExistsError:
                continue
            except OSError:  # file systems without hard links
                if final.exists():
                    continue
                os.replace(part, final)
                return final.relative_to(root).as_posix()
            part.unlink()
            return final.relative_to(root).as_posix()
    raise DownloadError("too many books with this name")


# -- the queue -----------------------------------------------------------------------------


@dataclass
class Download:
    id: int
    catalog_id: int | None
    catalog_name: str
    entry_id: str
    title: str
    authors: str
    url: str
    mime: str
    format: str
    library_id: int | None
    dest_rel_path: str
    state: str
    bytes_done: int
    bytes_total: int | None
    error: str
    book_id: int | None


COLUMNS = (
    "id, catalog_id, catalog_name, entry_id, title, authors, url, mime, format, library_id, "
    "dest_rel_path, state, bytes_done, bytes_total, error, book_id"
)


class DownloadStore:
    def __init__(self, db: Database) -> None:
        self.db = db

    def list(self) -> list[Download]:
        rows = self.db.query(f"SELECT {COLUMNS} FROM downloads ORDER BY id")
        return [Download(**dict(r)) for r in rows]

    def get(self, download_id: int) -> Download | None:
        rows = self.db.query(f"SELECT {COLUMNS} FROM downloads WHERE id = ?", (download_id,))
        return Download(**dict(rows[0])) if rows else None

    def add(
        self,
        *,
        catalog_id: int,
        catalog_name: str,
        entry_id: str,
        title: str,
        authors: str,
        url: str,
        mime: str,
        fmt: str,
        library_id: int,
        dest_rel_path: str,
        size: int | None = None,
    ) -> Download:
        now = time.time()
        with self.db.write() as conn:
            cursor = conn.execute(
                "INSERT INTO downloads (catalog_id, catalog_name, entry_id, title, authors, url,"
                " mime, format, library_id, dest_rel_path, bytes_total, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    catalog_id,
                    catalog_name,
                    entry_id,
                    title,
                    authors,
                    url,
                    mime,
                    fmt,
                    library_id,
                    dest_rel_path,
                    size,
                    now,
                    now,
                ),
            )
            download_id = int(cursor.lastrowid or 0)
        found = self.get(download_id)
        assert found is not None
        return found

    def update(self, download_id: int, **fields: object) -> None:
        allowed = {"state", "bytes_done", "bytes_total", "error", "dest_rel_path", "book_id"}
        if not fields or set(fields) - allowed:
            raise ValueError(f"can't update {sorted(set(fields) - allowed)}")
        if "state" in fields and fields["state"] not in STATES:
            raise ValueError(fields["state"])
        sets = ", ".join(f"{k} = ?" for k in fields)
        with self.db.write() as conn:
            conn.execute(
                f"UPDATE downloads SET {sets}, updated_at = ? WHERE id = ?",
                (*fields.values(), time.time(), download_id),
            )

    def requeue_interrupted(self) -> int:
        """After a crash or a kill, active downloads go back to the queue (and resume)."""
        with self.db.write() as conn:
            return conn.execute(
                "UPDATE downloads SET state = 'queued' WHERE state = 'active'"
            ).rowcount

    def clear_finished(self) -> int:
        with self.db.write() as conn:
            return conn.execute(
                "DELETE FROM downloads WHERE state IN ('done', 'cancelled')"
            ).rowcount

    def open_for(self, catalog_id: int, entry_id: str) -> Download | None:
        """The download of this entry that is queued, running or failed, if any."""
        rows = self.db.query(
            f"SELECT {COLUMNS} FROM downloads WHERE catalog_id = ? AND entry_id = ?"
            " AND state IN ('queued', 'active', 'failed') ORDER BY id DESC LIMIT 1",
            (catalog_id, entry_id),
        )
        return Download(**dict(rows[0])) if rows else None
