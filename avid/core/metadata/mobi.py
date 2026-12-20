"""MOBI and AZW3. Full EXTH parsing comes in M5; until then only the PalmDB name is read."""

from __future__ import annotations

from avid.core.metadata import BookMeta, MetadataError


def read(path: str) -> BookMeta:
    with open(path, "rb") as fh:
        header = fh.read(78)
    if len(header) < 78 or header[60:68] not in (b"BOOKMOBI", b"TEXtREAd"):
        raise MetadataError("not a MOBI file")
    name = header[:32].split(b"\0", 1)[0].decode("latin-1").replace("_", " ").strip()
    return BookMeta(title=name)
