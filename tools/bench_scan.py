"""Generate a test library and time a cold and a warm scan (M1 budget: 60 s / 5 s)."""

from __future__ import annotations

import argparse
import io
import random
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from avid.core.covers import CoverCache
from avid.core.db import Database
from avid.core.libraries import LibraryStore
from avid.core.scanner import Scanner
from tests.core.books import make_epub


def cover(rng: random.Random) -> bytes:
    """A noisy 1000×1500 JPEG, about the size of a real cover."""
    image = Image.effect_noise((1000, 1500), 60).convert("RGB")
    draw = ImageDraw.Draw(image)
    for _ in range(20):
        x, y = rng.randrange(1000), rng.randrange(1500)
        draw.rectangle((x, y, x + 200, y + 120), fill=tuple(rng.randrange(256) for _ in range(3)))
    out = io.BytesIO()
    image.save(out, format="JPEG", quality=85)
    return out.getvalue()


def generate(root: Path, count: int) -> None:
    rng = random.Random(1)
    covers = [cover(rng) for _ in range(20)]
    shelves = [f"Shelf {i:02d}/Sub {j}" for i in range(25) for j in range(4)]
    for n in range(count):
        make_epub(
            root / shelves[n % len(shelves)] / f"book-{n:05d}.epub",
            title=f"Book {n}",
            authors=(f"Author {n % 300}",),
            identifier=f"urn:uuid:00000000-0000-0000-0000-{n:012d}",
            cover=covers[n % len(covers)] + n.to_bytes(4, "big"),  # unique fingerprints
        )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--books", type=int, default=5000)
    ap.add_argument("--dir", type=Path, help="reuse or create the library here")
    args = ap.parse_args()

    with tempfile.TemporaryDirectory() as tmp:
        root = args.dir or Path(tmp) / "Books"
        if not root.exists() or not any(root.iterdir()):
            t = time.monotonic()
            generate(root, args.books)
            print(f"generated {args.books} books in {time.monotonic() - t:.1f} s")
        db = Database(Path(tmp) / "avid.sqlite3")
        store = LibraryStore(db)
        scanner = Scanner(db, CoverCache(Path(tmp) / "covers"))
        lib = store.add(root)
        cold = scanner.scan(lib.id)
        print(f"cold scan: {cold.added} books in {cold.seconds:.1f} s (budget 60 s)")
        warm = scanner.scan(lib.id)
        print(f"warm scan: {warm.unchanged} unchanged in {warm.seconds:.2f} s (budget 5 s)")
        db.close()
        return 0 if cold.seconds < 60 and warm.seconds < 5 else 1


if __name__ == "__main__":
    raise SystemExit(main())
