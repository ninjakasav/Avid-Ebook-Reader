"""Book metadata, one module per format, all returning BookMeta."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

# Formats Avid indexes. MOBI/AZW are indexed by their PalmDB name until M5.
FORMAT_BY_SUFFIX = {
    ".epub": "epub",
    ".kepub": "kepub",
    ".fb2": "fb2",
    ".fb2.zip": "fb2",
    ".cbz": "cbz",
    ".pdf": "pdf",
    ".mobi": "mobi",
    ".azw": "mobi",
    ".azw3": "azw3",
}


class MetadataError(Exception):
    """The file is damaged, encrypted or not what its extension says."""


@dataclass
class BookMeta:
    title: str = ""
    authors: list[str] = field(default_factory=list)
    series: str | None = None
    series_index: float | None = None
    language: str | None = None
    identifier: str | None = None
    publisher: str | None = None
    description: str | None = None
    tags: list[str] = field(default_factory=list)
    year: int | None = None  # of publication
    author_sort: str | None = None  # "Pratchett, Terry", when the file says so
    # Files with the same hint are formats of one book (e.g. a Calibre book's uuid).
    work_hint: str | None = None
    cover: bytes | None = field(default=None, repr=False)


# Order used to pick which file of a book opens, after the user's own choice.
FORMAT_PRIORITY = ("epub", "kepub", "azw3", "mobi", "fb2", "pdf", "cbz")
MAX_TAGS = 40
SIDECAR = "metadata.opf"  # Calibre writes one into every book folder, with cover.jpg
SIDECAR_COVER = "cover.jpg"
MAX_SIDECAR = 4 * 1024 * 1024


def year_of(value: str | None) -> int | None:
    """The year in a date like '2013-10-08T06:00:00+00:00' or '1965'.

    Years before 1000 are dropped: Calibre writes 0101-01-01 for "no date".
    """
    match = re.match(r"\s*(\d{4})", value or "")
    year = int(match.group(1)) if match else None
    return year if year is not None and 1000 <= year <= 2999 else None


def author_sort_of(authors: list[str]) -> str:
    """'Pratchett, Terry' from 'Terry Pratchett'. Names already with a comma are kept."""
    if not authors:
        return ""
    name = authors[0].strip()
    if "," in name:
        return name
    parts = name.split()
    suffixes = {"jr", "jr.", "sr", "sr.", "ii", "iii", "iv"}
    if len(parts) > 2 and parts[-1].lower() in suffixes:
        parts = [*parts[:-2], parts[-2] + " " + parts[-1]]
    return f"{parts[-1]}, {' '.join(parts[:-1])}" if len(parts) > 1 else name


def clean_tags(raw: list[str]) -> list[str]:
    """Trim, de-duplicate (ignoring case) and turn 'Fiction / Fantasy' into 'Fiction/Fantasy'."""
    seen: set[str] = set()
    tags: list[str] = []
    for value in raw:
        parts = [" ".join(p.split()) for p in value.split("/")]
        tag = "/".join(p for p in parts if p)[:120]
        if tag and tag.casefold() not in seen:
            seen.add(tag.casefold())
            tags.append(tag)
    return tags[:MAX_TAGS]


def suffix_of(name: str) -> str | None:
    lower = name.lower()
    if lower.endswith(".fb2.zip"):
        return ".fb2.zip"
    ext = os.path.splitext(lower)[1]
    return ext if ext in FORMAT_BY_SUFFIX else None


def format_of(name: str) -> str | None:
    suffix = suffix_of(name)
    return FORMAT_BY_SUFFIX.get(suffix) if suffix else None


def title_from_filename(name: str) -> str:
    base = os.path.basename(name)
    suffix = suffix_of(base)
    if suffix:
        base = base[: -len(suffix)]
    base = re.sub(r"_+", " ", base).strip()
    return base or os.path.basename(name)


def read_metadata(path: str) -> BookMeta:
    """Read a book's metadata and cover. Raises MetadataError for unreadable files."""
    fmt = format_of(path)
    if fmt in ("epub", "kepub"):
        from avid.core.metadata.epub import read
    elif fmt == "fb2":
        from avid.core.metadata.fb2 import read
    elif fmt == "cbz":
        from avid.core.metadata.cbz import read
    elif fmt == "pdf":
        from avid.core.metadata.pdf import read
    elif fmt in ("mobi", "azw3"):
        from avid.core.metadata.mobi import read
    else:
        raise MetadataError(f"unsupported file type: {path}")
    try:
        meta = read(path)
    except MetadataError:
        raise
    except Exception as exc:  # any parser failure means the file can't be read
        raise MetadataError(f"{type(exc).__name__}: {exc}") from exc
    _apply_sidecar(path, meta)
    meta.title = " ".join(meta.title.split()) or title_from_filename(path)
    meta.authors = [" ".join(a.split()) for a in meta.authors if a and a.strip()]
    meta.tags = clean_tags(meta.tags)
    meta.author_sort = (meta.author_sort or "").strip() or author_sort_of(meta.authors)
    return meta


def _apply_sidecar(path: str, meta: BookMeta) -> None:
    """Calibre's metadata.opf describes every format in the folder, PDFs included,
    and its cover.jpg is the cover the user chose. Both win over the file's own."""
    folder = os.path.dirname(path)
    opf_path = os.path.join(folder, SIDECAR)
    try:
        if os.path.getsize(opf_path) > MAX_SIDECAR:
            return
        with open(opf_path, "rb") as fh:
            data = fh.read()
    except OSError:
        return
    from avid.core.metadata.epub import metadata_from_opf
    from avid.core.metadata.xmlutil import parse

    try:
        side = metadata_from_opf(parse(data))
    except MetadataError:
        return
    for name in (
        "title",
        "series",
        "series_index",
        "language",
        "identifier",
        "publisher",
        "description",
        "year",
        "author_sort",
    ):
        value = getattr(side, name)
        if value:
            setattr(meta, name, value)
    if side.authors:
        meta.authors = side.authors
        meta.author_sort = side.author_sort
    if side.tags:
        meta.tags = side.tags
    if side.identifier:
        meta.work_hint = f"id:{side.identifier}"
    cover = os.path.join(folder, SIDECAR_COVER)
    try:
        if os.path.getsize(cover) <= 32 * 1024 * 1024:
            with open(cover, "rb") as fh:
                meta.cover = fh.read()
    except OSError:
        pass
