"""Scanning a library folder into the database.

Each pass diffs the disk against the index: new files are added, changed files are
re-read, files that are gone are removed, and a new path whose fingerprint matches a
file that disappeared is treated as a move so reading progress survives renames.
"""

from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import threading
import time
from collections import Counter
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from avid.core.covers import CoverCache
from avid.core.db import Database
from avid.core.formats import format_of
from avid.core.libraries import LibraryStore
from avid.core.metadata import BookMeta, MetadataError, read_metadata

# Bump when metadata readers change what they can read: files that failed before
# are then tried again instead of waiting for them to change on disk.
# 2: EPUBs with only obfuscated fonts are readable.
# 3: tags, Calibre metadata.opf sidecars, formats grouped into books.
# 4: publication year and author sort name.
# 6: MOBI/AZW3 EXTH metadata and covers.
SCANNER_VERSION = "6"
FINGERPRINT_CHUNK = 64 * 1024
WRITE_BATCH = 200
ARTICLES = ("the ", "a ", "an ")

Progress = Callable[[int, int], None]


@dataclass(frozen=True)
class DiskFile:
    rel_path: str
    size: int
    mtime: float


@dataclass
class DryRun:
    books: int = 0
    folders: int = 0
    formats: list[str] = field(default_factory=list)

    @property
    def summary(self) -> str:
        """'Found 86 books in 14 folders · CBZ, EPUB, FB2' (frame 07)."""
        books = "1 book" if self.books == 1 else f"{self.books:,} books"
        folders = "1 folder" if self.folders == 1 else f"{self.folders:,} folders"
        text = f"Found {books} in {folders}"
        return f"{text} · {', '.join(self.formats)}" if self.formats else text


@dataclass
class ScanResult:
    added: int = 0
    updated: int = 0
    moved: int = 0
    removed: int = 0
    unchanged: int = 0
    errors: int = 0
    offline: bool = False
    cancelled: bool = False
    seconds: float = 0.0


class ScanCancelled(Exception):
    pass


# -- walking ------------------------------------------------------------------------------


def walk(root: str) -> Iterator[DiskFile]:
    """Every book file under root. Skips hidden files and folders and partial downloads."""
    stack = [""]
    while stack:
        rel_dir = stack.pop()
        try:
            with os.scandir(os.path.join(root, rel_dir) if rel_dir else root) as it:
                entries = list(it)
        except OSError:
            continue
        for entry in entries:
            name = entry.name
            if name.startswith(".") or name.endswith(".part"):
                continue
            rel = f"{rel_dir}/{name}" if rel_dir else name
            try:
                if entry.is_dir(follow_symlinks=False):
                    stack.append(rel)
                elif entry.is_file() and format_of(name):
                    st = entry.stat()
                    yield DiskFile(rel, st.st_size, st.st_mtime)
            except OSError:
                continue


def dry_run(root: str) -> DryRun:
    """Count books, folders and formats without opening any file."""
    formats: Counter[str] = Counter()
    folders: set[str] = set()
    for f in walk(root):
        formats[os.path.splitext(f.rel_path)[1].lstrip(".").upper()] += 1
        folders.add(os.path.dirname(f.rel_path))
    names = sorted({"FB2" if fmt == "ZIP" else fmt for fmt in formats})
    return DryRun(books=sum(formats.values()), folders=len(folders), formats=names)


def fingerprint(path: str, size: int) -> str:
    """size + sha1 of the first and last 64 KiB: cheap, and stable across renames."""
    digest = hashlib.sha1(str(size).encode())
    with open(path, "rb") as fh:
        digest.update(fh.read(FINGERPRINT_CHUNK))
        if size > 2 * FINGERPRINT_CHUNK:
            fh.seek(-FINGERPRINT_CHUNK, os.SEEK_END)
            digest.update(fh.read(FINGERPRINT_CHUNK))
    return digest.hexdigest()[:24]


def sort_title(title: str) -> str:
    lower = title.casefold()
    for article in ARTICLES:
        if lower.startswith(article) and len(lower) > len(article):
            return lower[len(article) :]
    return lower


def shelf_of(rel_path: str) -> str:
    return os.path.dirname(rel_path)


# -- comparing the folder with the index ----------------------------------------------------


@dataclass(frozen=True)
class KnownFile:
    """A file as the index has it."""

    id: int
    rel_path: str
    size: int
    mtime: float
    fingerprint: str


@dataclass
class ScanPlan:
    """What a scan has to do."""

    new: list[DiskFile]
    changed: list[DiskFile]
    changed_ids: dict[str, int]  # path → book id, for `changed`
    gone: dict[str, KnownFile]  # by path
    stale_errors: list[str]  # paths of unreadable files that are gone too
    unchanged: int


def compare(
    disk: dict[str, DiskFile], known: dict[str, KnownFile], failed: dict[str, DiskFile]
) -> ScanPlan:
    """The differences between the folder and the index. `failed` is the files that
    couldn't be read, as they were then: they are tried again only once they change."""

    def is_changed(f: DiskFile) -> bool:
        k = known[f.rel_path]
        return (k.size, k.mtime) != (f.size, f.mtime)

    changed = [f for rel, f in disk.items() if rel in known and is_changed(f)]
    return ScanPlan(
        new=[f for rel, f in disk.items() if rel not in known and failed.get(rel) != f],
        changed=changed,
        changed_ids={f.rel_path: known[f.rel_path].id for f in changed},
        gone={rel: k for rel, k in known.items() if rel not in disk},
        stale_errors=[rel for rel in failed if rel not in disk],
        unchanged=len(disk.keys() & known.keys()) - len(changed),
    )


# -- scanning -----------------------------------------------------------------------------


@dataclass
class _Extracted:
    file: DiskFile
    fingerprint: str | None = None
    meta: BookMeta | None = None
    error: str | None = None
    cover_key: str | None = None


CANCELLED = "cancelled"


class _Run:
    """How far a scan is: reports it, at most twenty times a second, and stops when asked."""

    def __init__(
        self, total: int, progress: Progress | None, cancel: threading.Event | None
    ) -> None:
        self.total = total
        self.done = 0
        self.cancel = cancel
        self._progress = progress
        self._last_report = 0.0

    def report(self, force: bool = False) -> None:
        now = time.monotonic()
        if self._progress and (force or now - self._last_report > 0.05):
            self._last_report = now
            self._progress(self.done, self.total)

    def check_cancel(self) -> None:
        if self.cancel is not None and self.cancel.is_set():
            raise ScanCancelled


class Scanner:
    def __init__(self, db: Database, covers: CoverCache, workers: int | None = None) -> None:
        self.db = db
        self.covers = covers
        self.store = LibraryStore(db)
        self.workers = workers or min(8, (os.cpu_count() or 2))

    def scan(
        self,
        library_id: int,
        progress: Progress | None = None,
        cancel: threading.Event | None = None,
    ) -> ScanResult:
        started = time.monotonic()
        result = ScanResult()
        lib = self.store.get(library_id)
        if lib is None:
            raise KeyError(library_id)
        root = lib.root_path

        if not os.path.isdir(root):
            self.store.set_status(library_id, "offline")
            result.offline = True
            return result

        self.store.set_status(library_id, "scanning")
        self._reread_after_upgrade(library_id)
        try:
            disk = {f.rel_path: f for f in walk(root)}
            known = self._known(library_id)
            if not disk and known and _looks_unmounted(root):
                # An empty mount point: the share is gone, not every book in it.
                result.offline = True
                return result

            plan = compare(disk, known, self._failed(library_id))
            result.unchanged = plan.unchanged
            run = _Run(len(plan.new) + len(plan.changed), progress, cancel)
            run.report(force=True)
            result.moved = self._apply_moves(root, plan, run)
            self._read_and_write(library_id, root, plan, run, result)
            result.removed = self._remove_gone(library_id, plan)
            assign_works(self.db, library_id)
            run.report(force=True)
        except ScanCancelled:
            result.cancelled = True
            assign_works(self.db, library_id)  # group what was indexed before the cancel
        finally:
            status = "offline" if result.offline else "ready"
            self.store.update(library_id, status=status, last_scan_at=time.time())
            result.seconds = time.monotonic() - started
        result.errors = len(self.store.scan_errors(library_id))
        return result

    # -- the stages of a scan ------------------------------------------------------------

    def _reread_after_upgrade(self, library_id: int) -> None:
        """When the readers changed, read every file again and retry the ones that failed."""
        version_key = f"scanner.version.{library_id}"
        if self.db.get_setting(version_key) == SCANNER_VERSION:
            return
        with self.db.write() as conn:
            conn.execute("DELETE FROM scan_errors WHERE library_id = ?", (library_id,))
            conn.execute("UPDATE books SET mtime = -1 WHERE library_id = ?", (library_id,))
            conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                (version_key, SCANNER_VERSION),
            )

    def _known(self, library_id: int) -> dict[str, KnownFile]:
        rows = self.db.query(
            "SELECT id, rel_path, size, mtime, fingerprint FROM books WHERE library_id = ?",
            (library_id,),
        )
        return {row["rel_path"]: KnownFile(**dict(row)) for row in rows}

    def _failed(self, library_id: int) -> dict[str, DiskFile]:
        rows = self.db.query(
            "SELECT rel_path, size, mtime FROM scan_errors WHERE library_id = ?", (library_id,)
        )
        return {row["rel_path"]: DiskFile(**dict(row)) for row in rows}

    def _apply_moves(self, root: str, plan: ScanPlan, run: _Run) -> int:
        """Treat a new path with the fingerprint of a file that disappeared as that file,
        moved. Takes the moves out of the plan and returns how many there were."""
        if not plan.gone or not plan.new:
            return 0
        by_fingerprint = {k.fingerprint: k for k in plan.gone.values()}
        moves: list[tuple[DiskFile, KnownFile]] = []
        still_new: list[DiskFile] = []
        for f in plan.new:
            run.check_cancel()
            try:
                old = by_fingerprint.pop(fingerprint(os.path.join(root, f.rel_path), f.size), None)
            except OSError:
                old = None
            if old is None:
                still_new.append(f)
            else:
                moves.append((f, old))
                run.done += 1
        if moves:
            with self.db.write() as conn:
                conn.executemany(
                    "UPDATE books SET rel_path = ?, shelf_path = ?, mtime = ?, missing = 0"
                    " WHERE id = ?",
                    [(f.rel_path, shelf_of(f.rel_path), f.mtime, old.id) for f, old in moves],
                )
        for _, old in moves:
            del plan.gone[old.rel_path]
        plan.new = still_new
        run.report()
        return len(moves)

    def _read_and_write(
        self, library_id: int, root: str, plan: ScanPlan, run: _Run, result: ScanResult
    ) -> None:
        """Read metadata and covers in parallel, and write them in batches."""
        pending: list[_Extracted] = []
        with ThreadPoolExecutor(self.workers, thread_name_prefix="avid-scan") as pool:
            jobs = [*plan.new, *plan.changed]
            for item in pool.map(lambda f: self._extract(root, f, run.cancel), jobs):
                run.check_cancel()
                pending.append(item)
                run.done += 1
                if len(pending) >= WRITE_BATCH:
                    self._write(library_id, pending, plan.changed_ids, result)
                    pending.clear()
                run.report()
            if pending:
                self._write(library_id, pending, plan.changed_ids, result)

    def _remove_gone(self, library_id: int, plan: ScanPlan) -> int:
        with self.db.write() as conn:
            conn.executemany(
                "DELETE FROM books WHERE id = ?", [(k.id,) for k in plan.gone.values()]
            )
            conn.executemany(
                "DELETE FROM scan_errors WHERE library_id = ? AND rel_path = ?",
                [(library_id, rel) for rel in plan.stale_errors],
            )
        return len(plan.gone)

    # -- one file ------------------------------------------------------------------------

    def index_file(self, library_id: int, rel_path: str) -> int | None:
        """Add or refresh one file without scanning the whole library (a finished
        download). Returns the book's id, or None when the file can't be read."""
        lib = self.store.get(library_id)
        if lib is None:
            raise KeyError(library_id)
        path = os.path.join(lib.root_path, rel_path)
        st = os.stat(path)
        f = DiskFile(rel_path, st.st_size, st.st_mtime)
        known = self.db.query(
            "SELECT id FROM books WHERE library_id = ? AND rel_path = ?", (library_id, rel_path)
        )
        changed = {rel_path: known[0]["id"]} if known else {}
        item = self._extract(lib.root_path, f, None)
        self._write(library_id, [item], changed, ScanResult())
        assign_works(self.db, library_id)
        row = self.db.query(
            "SELECT id FROM books WHERE library_id = ? AND rel_path = ?", (library_id, rel_path)
        )
        return row[0]["id"] if row else None

    def _extract(self, root: str, f: DiskFile, cancel: threading.Event | None) -> _Extracted:
        item = _Extracted(f)
        if cancel is not None and cancel.is_set():
            item.error = CANCELLED
            return item
        path = os.path.join(root, f.rel_path)
        try:
            item.fingerprint = fingerprint(path, f.size)
            item.meta = read_metadata(path)
        except (MetadataError, OSError) as exc:
            item.error = str(exc) or type(exc).__name__
            return item
        if item.meta.cover and self.covers.store(item.fingerprint, item.meta.cover):
            item.cover_key = item.fingerprint
        item.meta.cover = None  # don't keep image bytes around
        return item

    def _write(
        self,
        library_id: int,
        items: list[_Extracted],
        changed_ids: dict[str, int],
        result: ScanResult,
    ) -> None:
        with self.db.write() as conn:
            for item in items:
                if item.error == CANCELLED:
                    continue
                book_id = changed_ids.get(item.file.rel_path)
                if item.error is not None or item.meta is None:
                    _write_error(conn, library_id, item, book_id)
                    continue
                _write_book(conn, library_id, item, item.meta, book_id)
                if book_id is None:
                    result.added += 1
                else:
                    result.updated += 1


def _write_error(
    conn: sqlite3.Connection, library_id: int, item: _Extracted, book_id: int | None
) -> None:
    f = item.file
    conn.execute(
        "INSERT OR REPLACE INTO scan_errors (library_id, rel_path, error, size, mtime)"
        " VALUES (?, ?, ?, ?, ?)",
        (library_id, f.rel_path, item.error or "unreadable", f.size, f.mtime),
    )
    if book_id is not None:  # a book that became unreadable leaves the grid
        conn.execute("DELETE FROM books WHERE id = ?", (book_id,))


def _write_book(
    conn: sqlite3.Connection, library_id: int, item: _Extracted, m: BookMeta, book_id: int | None
) -> None:
    """Add a book, or update the one with this id."""
    f = item.file
    conn.execute(
        "DELETE FROM scan_errors WHERE library_id = ? AND rel_path = ?", (library_id, f.rel_path)
    )
    values = {
        "format": format_of(f.rel_path),
        "size": f.size,
        "mtime": f.mtime,
        "fingerprint": item.fingerprint,
        "title": m.title,
        "sort_title": sort_title(m.title),
        "authors": " & ".join(m.authors),
        "series": m.series,
        "series_index": m.series_index,
        "language": m.language,
        "identifier": m.identifier,
        "publisher": m.publisher,
        "description": m.description,
        "cover_key": item.cover_key,
        "shelf_path": shelf_of(f.rel_path),
        "work_hint": m.work_hint or identity_hint(m.title, m.authors),
        "year": m.year,
        "author_sort": m.author_sort or "",
    }
    if book_id is not None:
        columns = ", ".join(f"{name} = :{name}" for name in values)
        conn.execute(
            f"UPDATE books SET {columns}, missing = 0 WHERE id = :id", {**values, "id": book_id}
        )
    else:
        # The hint serves as the work_key until assign_works settles it, so a library
        # shown during its first scan has one card for each book.
        values |= {
            "work_key": values["work_hint"],
            "library_id": library_id,
            "rel_path": f.rel_path,
            "added_at": time.time(),
        }
        names, places = ", ".join(values), ", ".join(f":{name}" for name in values)
        cursor = conn.execute(f"INSERT INTO books ({names}) VALUES ({places})", values)
        book_id = cursor.lastrowid
    conn.execute("DELETE FROM book_tags WHERE book_id = ?", (book_id,))
    conn.executemany(
        "INSERT OR IGNORE INTO book_tags (book_id, tag) VALUES (?, ?)",
        [(book_id, tag) for tag in m.tags],
    )


# -- grouping formats into books -------------------------------------------------------


def _normalise(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", text.casefold()).split())


def identity_hint(title: str, authors: list[str]) -> str:
    """'t:<title>|<first author>', with the author's words sorted so that
    'Debroy, Bibek' and 'Bibek Debroy' agree."""
    author = " ".join(sorted(_normalise(authors[0]).split())) if authors else ""
    return f"t:{_normalise(sort_title(title))}|{author}"


def _strong_identifier(value: str | None) -> str | None:
    if value and value.lower().startswith(("urn:uuid:", "urn:isbn:")) and len(value) > 14:
        return value.lower()
    return None


def assign_works(db: Database, library_id: int) -> int:
    """Group a library's files into books and store each file's work_key.

    Files are one book when they share a work hint (Calibre's uuid, or title + author),
    a strong identifier (urn:uuid / urn:isbn), or a folder and file name ('Dune.epub' and
    'Dune.fb2'). A group's key is its smallest hint, so it stays put across rescans.
    Returns how many files changed group.
    """
    rows = db.query(
        "SELECT id, rel_path, work_hint, identifier, work_key FROM books WHERE library_id = ?",
        (library_id,),
    )
    parent = {row["id"]: row["id"] for row in rows}

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    first_by: dict[tuple[str, str], int] = {}
    for row in rows:
        stem = os.path.join(os.path.dirname(row["rel_path"]), _stem(row["rel_path"])).casefold()
        keys = [("hint", row["work_hint"] or f"file:{row['id']}"), ("stem", stem)]
        identifier = _strong_identifier(row["identifier"])
        if identifier:
            keys.append(("id", identifier))
        for key in keys:
            other = first_by.setdefault(key, row["id"])
            parent[find(row["id"])] = find(other)

    groups: dict[int, list] = {}
    for row in rows:
        groups.setdefault(find(row["id"]), []).append(row)
    updates = []
    for members in groups.values():
        key = min(row["work_hint"] or f"file:{row['id']}" for row in members)
        updates += [(key, row["id"]) for row in members if row["work_key"] != key]
    if updates:
        with db.write() as conn:
            conn.executemany("UPDATE books SET work_key = ? WHERE id = ?", updates)
    return len(updates)


def _stem(rel_path: str) -> str:
    name = os.path.basename(rel_path)
    lower = name.lower()
    if lower.endswith(".fb2.zip"):
        return name[: -len(".fb2.zip")]
    return os.path.splitext(name)[0]


def _looks_unmounted(root: str) -> bool:
    try:
        return not any(True for _ in os.scandir(root))
    except OSError:
        return True
