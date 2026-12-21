"""MOBI, AZW and AZW3: the PalmDB container, the MOBI header in record 0 and its EXTH
block (PLAN §5): title, authors, publisher, description, ISBN/ASIN, subjects, date,
language, and the cover image the EXTH points to.

Every offset and length read from the file is checked before it is used: a damaged
or hostile file ends as a MetadataError or a missing field, never a huge read.
"""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass, field
from typing import BinaryIO

from avid.core.metadata import BookMeta, MetadataError, year_of

MAX_NAME = 1024
MAX_RECORD0 = 2 * 1024 * 1024  # record 0 holds the headers and EXTH; real ones are KBs
MAX_EXTH_RECORDS = 2000
MAX_COVER = 8 * 1024 * 1024
MAX_RECORDS = 65535
NO_INDEX = 0xFFFFFFFF
UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")

# EXTH record types (MobileRead wiki, "MOBI" page).
AUTHOR, PUBLISHER, DESCRIPTION, ISBN, SUBJECT, DATE = 100, 101, 103, 104, 105, 106
ASIN, COVER_OFFSET, THUMB_OFFSET, UPDATED_TITLE, LANGUAGE = 113, 201, 202, 503, 524

# Windows locale ids for the languages MOBI writers set most (low 10 bits = language).
LOCALES = {
    0x09: "en", 0x07: "de", 0x0C: "fr", 0x0A: "es", 0x10: "it", 0x13: "nl",
    0x16: "pt", 0x19: "ru", 0x11: "ja", 0x04: "zh", 0x15: "pl", 0x1D: "sv",
    0x06: "da", 0x14: "no", 0x0B: "fi", 0x05: "cs", 0x0E: "hu", 0x1F: "tr",
    0x08: "el", 0x12: "ko", 0x39: "hi", 0x01: "ar", 0x0D: "he",
}  # fmt: skip


@dataclass
class _Exth:
    values: dict[int, list[bytes]] = field(default_factory=dict)

    def all(self, kind: int, encoding: str) -> list[str]:
        out = []
        for raw in self.values.get(kind, []):
            text = raw.decode(encoding, "replace").strip("\0 \t\r\n")
            if text:
                out.append(text)
        return out

    def first(self, kind: int, encoding: str) -> str | None:
        found = self.all(kind, encoding)
        return found[0] if found else None

    def number(self, kind: int) -> int | None:
        raw = self.values.get(kind, [b""])[0]
        return struct.unpack(">I", raw)[0] if len(raw) == 4 else None


class _Palm:
    """The PalmDB record table: where each record starts and ends in the file."""

    def __init__(self, fh: BinaryIO, size: int) -> None:
        self.fh = fh
        self.size = size
        header = fh.read(78)
        if len(header) < 78 or header[60:68] not in (b"BOOKMOBI", b"TEXtREAd"):
            raise MetadataError("not a MOBI file")
        self.name = header[:32].split(b"\0", 1)[0].decode("latin-1").replace("_", " ").strip()
        count = struct.unpack(">H", header[76:78])[0]
        if not 0 < count <= MAX_RECORDS:
            raise MetadataError("damaged MOBI file (record count)")
        table = fh.read(8 * count)
        if len(table) < 8 * count:
            raise MetadataError("damaged MOBI file (record table)")
        self.offsets = [struct.unpack(">I", table[i * 8 : i * 8 + 4])[0] for i in range(count)]

    def read(self, index: int, limit: int) -> bytes | None:
        """Record `index`, or None when it is out of the file or larger than `limit`."""
        if not 0 <= index < len(self.offsets):
            return None
        start = self.offsets[index]
        end = self.offsets[index + 1] if index + 1 < len(self.offsets) else self.size
        if not 0 <= start < end <= self.size or end - start > limit:
            return None
        self.fh.seek(start)
        return self.fh.read(end - start)


def _exth(record0: bytes, header_length: int) -> _Exth:
    exth = _Exth()
    start = 16 + header_length
    if record0[start : start + 4] != b"EXTH" or len(record0) < start + 12:
        return exth
    length, count = struct.unpack(">II", record0[start + 4 : start + 12])
    if length < 12:
        return exth
    end = min(start + length, len(record0))  # a length past the record is clipped
    pos = start + 12
    for _ in range(min(count, MAX_EXTH_RECORDS)):
        if pos + 8 > end:
            break
        kind, size = struct.unpack(">II", record0[pos : pos + 8])
        if size < 8 or pos + size > end:
            break
        exth.values.setdefault(kind, []).append(record0[pos + 8 : pos + size])
        pos += size
    return exth


def _is_image(data: bytes) -> bool:
    return data.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n", b"GIF8"))


def _cover(palm: _Palm, first_image: int, exth: _Exth) -> bytes | None:
    if first_image in (0, NO_INDEX) or first_image >= len(palm.offsets):
        return None
    for kind in (COVER_OFFSET, THUMB_OFFSET):
        offset = exth.number(kind)
        if offset is None or offset == NO_INDEX:
            continue
        data = palm.read(first_image + offset, MAX_COVER)
        if data and _is_image(data):
            return data
    return None


def _isbn(values: list[str]) -> str | None:
    for value in values:
        digits = "".join(c for c in value if c.isdigit() or c in "Xx")
        if len(digits) in (10, 13):
            return f"urn:isbn:{digits.upper()}"
    return None


def _asin(value: str | None) -> str | None:
    """Calibre stores its book uuid here for books not from Amazon: the same uuid its
    EPUBs carry, so both formats count as one book."""
    if not value:
        return None
    if UUID.fullmatch(value):
        return f"urn:uuid:{value.lower()}"
    return f"asin:{value}"


def _subjects(values: list[str]) -> list[str]:
    """One record per subject, or several joined with ';' (Calibre)."""
    return [s.strip() for v in values for s in v.split(";") if s.strip()]


def _authors(values: list[str]) -> list[str]:
    """Calibre writes one record per author; other tools join them with '&' or ';'."""
    out: list[str] = []
    for value in values:
        for part in value.replace(";", "&").split("&"):
            name = part.strip()
            if name and name not in out:
                out.append(name)
    return out


def read(path: str) -> BookMeta:
    with open(path, "rb") as fh:
        fh.seek(0, 2)
        size = fh.tell()
        fh.seek(0)
        palm = _Palm(fh, size)
        record0 = palm.read(0, MAX_RECORD0)
        if record0 is None:
            raise MetadataError("damaged MOBI file (record 0)")
        if len(record0) < 0x84 or record0[16:20] != b"MOBI":
            # Old PalmDOC (TEXtREAd) books have no MOBI header: only the name.
            return BookMeta(title=palm.name)

        def u32(at: int) -> int:
            return struct.unpack(">I", record0[at : at + 4])[0]

        header_length = u32(20)
        encoding = "cp1252" if u32(28) == 1252 else "utf-8"
        title = ""
        name_offset, name_length = u32(0x54), u32(0x58)
        if 0 < name_length <= MAX_NAME:
            raw = record0[name_offset : name_offset + name_length]
            title = raw.decode(encoding, "replace").strip()
        exth = _exth(record0, header_length) if u32(0x80) & 0x40 else _Exth()
        cover = _cover(palm, u32(0x6C), exth)
        locale = u32(0x5C)

    language = exth.first(LANGUAGE, encoding) or LOCALES.get(locale & 0x3FF)
    return BookMeta(
        title=exth.first(UPDATED_TITLE, encoding) or title or palm.name,
        authors=_authors(exth.all(AUTHOR, encoding)),
        publisher=exth.first(PUBLISHER, encoding),
        description=exth.first(DESCRIPTION, encoding),
        identifier=_isbn(exth.all(ISBN, encoding)) or _asin(exth.first(ASIN, encoding)),
        tags=_subjects(exth.all(SUBJECT, encoding)),
        year=year_of(exth.first(DATE, encoding)),
        language=language,
        cover=cover,
    )
