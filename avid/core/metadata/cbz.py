"""Comic book zips: ComicInfo.xml if present, else the file name; first image is the cover."""

from __future__ import annotations

import contextlib
import os
import re

from avid.core.metadata import BookMeta, MetadataError, title_from_filename, year_of
from avid.core.metadata.safezip import SafeZip
from avid.core.metadata.xmlutil import child, parse, text

IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".gif", ".webp")


def natural_key(name: str) -> list:
    return [int(part) if part.isdigit() else part.casefold() for part in re.split(r"(\d+)", name)]


def read(path: str) -> BookMeta:
    with SafeZip(path) as z:
        images = sorted(
            (
                n
                for n in z.names()
                if n.lower().endswith(IMAGE_EXTS)
                and not os.path.basename(n).startswith(".")
                and "__MACOSX" not in n
            ),
            key=natural_key,
        )
        if not images:
            raise MetadataError("no images in the archive")
        meta = BookMeta(title=title_from_filename(path))
        info_name = next(
            (n for n in z.names() if os.path.basename(n).lower() == "comicinfo.xml"), None
        )
        if info_name:
            # A broken ComicInfo.xml doesn't make the comic unreadable.
            with contextlib.suppress(MetadataError):
                _comic_info(meta, parse(z.read(info_name, 1 << 20)))
        meta.cover = z.read(images[0], 32 << 20)
        return meta


def _comic_info(meta: BookMeta, root) -> None:
    series = text(child(root, "Series"))
    number = text(child(root, "Number"))
    title = text(child(root, "Title"))
    if series:
        meta.series = series
        with contextlib.suppress(ValueError):
            meta.series_index = float(number)
    if title:
        meta.title = title
    elif series:
        meta.title = f"{series} #{number}" if number else series
    writers = text(child(root, "Writer"))
    if writers:
        meta.authors = [w.strip() for w in writers.split(",") if w.strip()]
    meta.publisher = text(child(root, "Publisher")) or None
    meta.language = text(child(root, "LanguageISO")) or None
    meta.description = text(child(root, "Summary")) or None
    for field_name in ("Genre", "Tags"):
        meta.tags += [t.strip() for t in text(child(root, field_name)).split(",") if t.strip()]
    meta.year = year_of(text(child(root, "Year")))
    gtin = text(child(root, "GTIN"))
    if gtin:
        meta.identifier = f"urn:isbn:{gtin}"
