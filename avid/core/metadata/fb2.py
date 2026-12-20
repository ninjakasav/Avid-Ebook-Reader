"""FictionBook 2 (.fb2 and .fb2.zip): <title-info> and the <coverpage> binary."""

from __future__ import annotations

import base64
import binascii
import contextlib

from avid.core.metadata import BookMeta, MetadataError, year_of
from avid.core.metadata.safezip import SafeZip
from avid.core.metadata.xmlutil import attr, child, children, descendants, parse, text

MAX_FB2 = 64 * 1024 * 1024

# The commonest FB2 genre codes; others are shown with underscores as spaces.
FB2_GENRES = {
    "sf": "Science Fiction",
    "sf_fantasy": "Fantasy",
    "sf_horror": "Horror",
    "sf_space": "Space Opera",
    "sf_cyberpunk": "Cyberpunk",
    "sf_humor": "Humour",
    "det_classic": "Mystery",
    "detective": "Mystery",
    "thriller": "Thriller",
    "prose_classic": "Classics",
    "prose_contemporary": "Contemporary Fiction",
    "prose_history": "Historical Fiction",
    "love_contemporary": "Romance",
    "love_history": "Historical Romance",
    "adventure": "Adventure",
    "adv_history": "Historical Adventure",
    "child_tale": "Fairy Tales",
    "children": "Childrens",
    "poetry": "Poetry",
    "humor": "Humour",
    "nonf_biography": "Biography",
    "sci_history": "History",
    "science": "Science",
    "religion": "Religion",
    "reference": "Reference",
}


def fb2_genre(code: str) -> str:
    return FB2_GENRES.get(code, code.replace("_", " ").strip().capitalize())


def read(path: str) -> BookMeta:
    if path.lower().endswith(".zip"):
        with SafeZip(path) as z:
            name = next((n for n in z.names() if n.lower().endswith(".fb2")), None)
            if name is None:
                raise MetadataError("no .fb2 inside the zip")
            data = z.read(name, MAX_FB2)
    else:
        with open(path, "rb") as fh:
            data = fh.read(MAX_FB2 + 1)
        if len(data) > MAX_FB2:
            raise MetadataError("file is too large")
    return parse_fb2(data)


def parse_fb2(data: bytes) -> BookMeta:
    root = parse(data)
    info = child(child(root, "description"), "title-info")
    if info is None:
        raise MetadataError("no <title-info>")
    meta = BookMeta(title=text(child(info, "book-title")))
    for author in children(info, "author"):
        parts = [text(child(author, p)) for p in ("first-name", "middle-name", "last-name")]
        name = " ".join(p for p in parts if p) or text(child(author, "nickname"))
        if name:
            meta.authors.append(name)
            last = text(child(author, "last-name"))
            if last and meta.author_sort is None:
                rest = " ".join(p for p in parts[:2] if p)
                meta.author_sort = f"{last}, {rest}" if rest else last
    meta.language = text(child(info, "lang")) or None
    meta.tags = [fb2_genre(text(g)) for g in children(info, "genre") if text(g)]
    sequence = child(info, "sequence")
    if sequence is not None:
        meta.series = sequence.get("name") or None
        with contextlib.suppress(ValueError):
            meta.series_index = float(sequence.get("number") or "")
    annotation = child(info, "annotation")
    meta.description = text(annotation) or None
    doc_info = child(child(root, "description"), "document-info")
    doc_id = text(child(doc_info, "id"))
    publish = child(child(root, "description"), "publish-info")
    isbn = text(child(publish, "isbn"))
    meta.publisher = text(child(publish, "publisher")) or None
    date = child(info, "date")
    meta.year = (
        year_of(date.get("value") if date is not None else None)
        or year_of(text(date))
        or year_of(text(child(publish, "year")))
    )
    meta.identifier = f"urn:isbn:{isbn}" if isbn else (doc_id or None)

    coverpage = child(info, "coverpage")
    image = next(iter(descendants(coverpage if coverpage is not None else info, "image")), None)
    href = (attr(image, "href") or "").lstrip("#") if image is not None else ""
    if href:
        for binary in children(root, "binary"):
            if binary.get("id") == href:
                try:
                    meta.cover = base64.b64decode("".join((binary.text or "").split()))
                except (binascii.Error, ValueError):
                    meta.cover = None
                break
    return meta
