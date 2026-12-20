"""A demo data set shaped like the design's frames, for screenshots and manual testing.

Creates library folders and an Avid database in a scratch directory and points
AVID_DATA_DIR / AVID_CACHE_DIR at it, so the user's own data is never touched.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from avid.core.covers import CoverCache
from avid.core.db import Database
from avid.core.libraries import LibraryStore
from avid.core.scanner import Scanner
from tests.core.books import make_cbz, make_epub

# (shelf, title, author, progress or None for unread)
BOOKS = [
    ("Fiction/Science Fiction", "Left Hand of Darkness", "Ursula K. Le Guin", 0.44),
    ("Fiction/Literary", "Piranesi", "Susanna Clarke", 0.41),
    ("Fiction/Science Fiction", "Solaris", "Stanisław Lem", 0.99),
    ("Fiction/Science Fiction", "The Dispossessed", "Ursula K. Le Guin", None),
    ("Fiction/Science Fiction", "Blindsight", "Peter Watts", None),
    ("Fiction/Literary", "Station Eleven", "Emily St. John Mandel", 0.2),
    ("Fiction/Literary", "The Overstory", "Richard Powers", None),
    ("Fiction/Science Fiction", "Roadside Picnic", "Arkady and Boris Strugatsky", 0.7),
    ("Fiction/Science Fiction", "Anathem", "Neal Stephenson", None),
    ("Fiction/Literary", "The Master and Margarita", "Mikhail Bulgakov", None),
    ("Fiction/Literary", "Invisible Cities", "Italo Calvino", 0.12),
    ("Fiction/Literary", "The Sea, The Sea", "Iris Murdoch", None),
    ("Fiction/Science Fiction", "A Canticle for Leibowitz", "Walter M. Miller Jr.", None),
    ("Fiction/Mystery", "Titus Groan", "Mervyn Peake", None),
    ("Poetry", "Pale Fire", "Vladimir Nabokov", 0.3),
    ("Non-Fiction", "The Peregrine", "J. A. Baker", None),
    ("Reference", "The Elements of Style", "William Strunk Jr.", None),
]

SCENARIOS = ("library", "empty", "offline", "errors")


def build(base: Path, scenario: str = "library") -> int:
    """Build the demo under ``base``; returns the id of the library to select."""
    if scenario not in SCENARIOS:
        raise ValueError(scenario)
    shutil.rmtree(base, ignore_errors=True)
    os.environ["AVID_DATA_DIR"] = str(base / "data")
    os.environ["AVID_CACHE_DIR"] = str(base / "cache")
    db = Database(base / "data" / "avid.sqlite3")
    store = LibraryStore(db)
    scanner = Scanner(db, CoverCache(base / "cache" / "covers"))

    books_dir = base / "Books"
    for i, (shelf, title, author, _) in enumerate(BOOKS):
        make_epub(
            books_dir / shelf / f"{title}.epub",
            title=title,
            authors=(author,),
            identifier=f"urn:uuid:demo-{i}",
        )
    if scenario == "errors":
        for name in ("damaged.epub", "locked.epub", "truncated.cbz"):
            (books_dir / name).write_bytes(b"PK\x03\x04 not really a book")
    comics_dir = base / "Comics"
    comics_dir.mkdir(parents=True)
    nas_dir = base / "NAS"
    for n in range(1, 13):
        make_cbz(nas_dir / "Saga" / f"Saga {n:03d}.cbz", pages=1)

    books = store.add(books_dir, "Books")
    comics = store.add(comics_dir, "Comics")
    nas = store.add(nas_dir, "NAS · Calibre")
    for lib in (books, comics, nas):
        scanner.scan(lib.id)
    for row in store.books(books.id):
        progress = next(p for _, t, _, p in BOOKS if t == row["title"])
        if progress is not None:
            store.set_progress(row["id"], progress)
    shutil.rmtree(nas_dir)  # the NAS is unplugged in every scenario (frames 01 and 09)
    scanner.scan(nas.id)
    db.close()
    return {"library": books.id, "errors": books.id, "empty": comics.id, "offline": nas.id}[
        scenario
    ]
