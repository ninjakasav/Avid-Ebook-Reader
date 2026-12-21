"""MOBI/AZW3 metadata from the EXTH block (M5), and damaged or hostile files."""

from __future__ import annotations

import struct

import pytest

from avid.core.metadata import MetadataError, read_metadata
from avid.core.metadata.mobi import read
from tests.core.books import jpeg, make_mobi, mobi_bytes

COVER = jpeg()
CALIBRE_UUID = "0d1b6b9e-7e0a-4a8a-9d0c-1f2e3d4c5b6a"


def exth(**fields) -> list[tuple[int, bytes]]:
    kinds = {
        "author": 100, "publisher": 101, "description": 103, "isbn": 104, "subject": 105,
        "date": 106, "asin": 113, "cover": 201, "thumb": 202, "title": 503, "language": 524,
    }  # fmt: skip
    out = []
    for key, value in fields.items():
        for v in value if isinstance(value, list) else [value]:
            out.append((kinds[key], struct.pack(">I", v) if isinstance(v, int) else v.encode()))
    return out


def test_exth_fields_and_cover(tmp_path):
    path = make_mobi(
        tmp_path / "book.azw3",
        exth=exth(
            author=["Ursula K. Le Guin", "Second Author"],
            publisher="Ace",
            description="<p>Winter.</p>",
            isbn="978-0-441-47812-5",
            subject=["Fiction; Science Fiction", "Classics"],
            date="1969-03-01T00:00:00+00:00",
            title="The Left Hand of Darkness (Updated)",
            language="en-GB",
            cover=1,
        ),
        images=[b"\x89PNG\r\n\x1a\nthumb", COVER],
    )
    meta = read(str(path))
    assert meta.title == "The Left Hand of Darkness (Updated)"
    assert meta.authors == ["Ursula K. Le Guin", "Second Author"]
    assert meta.publisher == "Ace" and meta.description == "<p>Winter.</p>"
    assert meta.identifier == "urn:isbn:9780441478125"
    assert meta.tags == ["Fiction", "Science Fiction", "Classics"]
    assert meta.year == 1969 and meta.language == "en-GB"
    assert meta.cover == COVER


def test_full_name_locale_and_calibre_uuid(tmp_path):
    path = make_mobi(
        tmp_path / "b.mobi",
        title="Ébène",
        exth=exth(author="A & B; C", asin=CALIBRE_UUID.upper()),
        locale=0x0C | 0x400,
    )
    meta = read_metadata(str(path))
    assert meta.title == "Ébène"
    assert meta.authors == ["A", "B", "C"]
    assert meta.identifier == f"urn:uuid:{CALIBRE_UUID}"  # as Calibre's EPUB says
    assert meta.language == "fr"
    assert meta.cover is None


def test_cp1252_and_thumbnail_fallback(tmp_path):
    path = make_mobi(
        tmp_path / "c.mobi",
        title="Caf\u00e9",
        encoding=1252,
        exth=[(100, "Bront\u00eb".encode("cp1252")), *exth(cover=5, thumb=0)],
        images=[COVER],
    )
    meta = read(str(path))
    assert (meta.title, meta.authors) == ("Café", ["Brontë"])
    assert meta.cover == COVER  # the cover offset is out of range; the thumbnail is used


def test_no_exth_uses_the_full_name(tmp_path):
    meta = read(str(make_mobi(tmp_path / "d.mobi", title="Plain")))
    assert meta.title == "Plain" and meta.authors == []


@pytest.mark.parametrize(
    "damage",
    ["not mobi", "record count", "record table", "record 0 past end"],
)
def test_damaged_files_raise(tmp_path, damage):
    data = bytearray(mobi_bytes())
    if damage == "not mobi":
        data[60:68] = b"XXXXXXXX"
    elif damage == "record count":
        struct.pack_into(">H", data, 76, 0)
    elif damage == "record table":
        data = data[:90]
    else:
        struct.pack_into(">I", data, 78, len(data) + 10)
    path = tmp_path / "bad.mobi"
    path.write_bytes(bytes(data))
    with pytest.raises(MetadataError):
        read(str(path))


def test_hostile_lengths_are_ignored(tmp_path):
    """EXTH lengths and counts that point past the record, a giant full-name length
    and a cover index past the last record: fields are dropped, nothing explodes."""
    data = bytearray(mobi_bytes(exth=exth(author="Real Author", cover=60000), images=[COVER]))
    record0 = struct.unpack(">I", data[78:82])[0]
    struct.pack_into(">I", data, record0 + 0x58, 0x7FFFFFFF)  # full-name length
    exth_at = record0 + 16 + 0xE8
    struct.pack_into(">I", data, exth_at + 8, 0xFFFFFFFF)  # record count
    path = tmp_path / "hostile.mobi"
    path.write_bytes(bytes(data))
    meta = read(str(path))
    assert meta.authors == ["Real Author"]
    assert meta.cover is None
    assert meta.title == "Left Hand of Darkness"  # the PalmDB name

    struct.pack_into(">I", data, exth_at + 4, 0xFFFFFFF0)  # EXTH length
    struct.pack_into(">I", data, exth_at + 8, 1)
    path.write_bytes(bytes(data))
    assert read(str(path)).authors == ["Real Author"]  # clipped to the record
