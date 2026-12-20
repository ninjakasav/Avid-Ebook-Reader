"""MOBI and AZW3. Full EXTH parsing comes in M5; until then only the title is read:
the MOBI header's full name, else the PalmDB name."""

from __future__ import annotations

import struct

from avid.core.metadata import BookMeta, MetadataError

MAX_NAME = 1024


def _full_name(fh, header: bytes) -> str:
    """The book's full name from the MOBI header in record 0, or ''."""
    record0 = struct.unpack(">I", header[78:82])[0]
    fh.seek(record0)
    rec = fh.read(16 + 0x60)
    if len(rec) < 0x5C or rec[16:20] != b"MOBI":
        return ""
    offset, length = struct.unpack(">II", rec[0x54:0x5C])
    if not 0 < length <= MAX_NAME:
        return ""
    fh.seek(record0 + offset)
    encoding = "cp1252" if struct.unpack(">I", rec[0x1C:0x20])[0] == 1252 else "utf-8"
    return fh.read(length).decode(encoding, "replace").strip()


def read(path: str) -> BookMeta:
    with open(path, "rb") as fh:
        header = fh.read(86)
        if len(header) < 78 or header[60:68] not in (b"BOOKMOBI", b"TEXtREAd"):
            raise MetadataError("not a MOBI file")
        name = header[:32].split(b"\0", 1)[0].decode("latin-1").replace("_", " ").strip()
        full = _full_name(fh, header) if len(header) >= 82 else ""
    return BookMeta(title=full or name)
