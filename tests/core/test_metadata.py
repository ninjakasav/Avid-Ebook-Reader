import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from avid.core.metadata import MetadataError, format_of, read_metadata, title_from_filename
from tests.core import books


def test_epub3_metadata_and_cover(tmp_path):
    cover = books.jpeg()
    path = books.make_epub(
        tmp_path / "a.epub",
        authors=("Ursula K. Le Guin", "Someone"),
        cover=cover,
        series="Hainish",
        series_index=4,
    )
    meta = read_metadata(str(path))
    assert meta.title == "Left Hand of Darkness"
    assert meta.authors == ["Ursula K. Le Guin", "Someone"]
    assert meta.identifier == "urn:uuid:0d1b6b9e-7e0a-4a8a-9d0c-1f2e3d4c5b6a"
    assert meta.language == "en"
    assert (meta.series, meta.series_index) == ("Hainish", 4.0)
    assert meta.cover == cover


def test_epub2_cover_from_meta_name(tmp_path):
    cover = books.jpeg("#ff0000")
    meta = read_metadata(str(books.make_epub(tmp_path / "b.epub", version=2, cover=cover)))
    assert meta.cover == cover


@pytest.mark.parametrize(
    "algorithm",
    [
        "http://ns.adobe.com/pdf/enc#RC",
        "http://www.idpf.org/2008/embedding",
        "http://www.w3.org/2001/04/xmlenc#aes128-cbc",
    ],
    ids=["adobe-font-mangling", "idpf-obfuscation", "encrypted-font-only"],
)
def test_epub_with_only_fonts_encrypted_is_readable(tmp_path, algorithm):
    path = books.make_epub(tmp_path / "f.epub", font_obfuscation=algorithm)
    assert read_metadata(str(path)).title == "Left Hand of Darkness"


def test_epub_without_title_uses_file_name(tmp_path):
    meta = read_metadata(str(books.make_epub(tmp_path / "The_Dispossessed.epub", title="")))
    assert meta.title == "The Dispossessed"


@pytest.mark.parametrize(
    "make",
    [
        lambda p: books.make_epub(p / "drm.epub", drm=True),
        lambda p: books.make_zip_bomb(p / "bomb.epub"),
        lambda p: (p / "fake.epub").write_bytes(b"not a zip") and p / "fake.epub",
        lambda p: (p / "empty.cbz").write_bytes(b"") or p / "empty.cbz",
    ],
    ids=["drm", "zip-bomb", "not-a-zip", "empty"],
)
def test_unreadable_files_raise(tmp_path, make):
    with pytest.raises(MetadataError):
        read_metadata(str(make(tmp_path)))


def test_xml_entities_are_refused(tmp_path):
    path = tmp_path / "evil.fb2"
    path.write_bytes(
        b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaaaaaaaa">]>'
        b"<FictionBook><description><title-info><book-title>&a;</book-title>"
        b"</title-info></description></FictionBook>"
    )
    # The DOCTYPE is stripped, so &a; is undefined and the file is rejected.
    with pytest.raises(MetadataError):
        read_metadata(str(path))


@pytest.mark.parametrize("zipped", [False, True])
def test_fb2(tmp_path, zipped):
    cover = books.jpeg()
    name = "solaris.fb2.zip" if zipped else "solaris.fb2"
    meta = read_metadata(str(books.make_fb2(tmp_path / name, zipped=zipped, cover=cover)))
    assert meta.title == "Solaris"
    assert meta.authors == ["Stanisław Lem"]
    assert (meta.series, meta.series_index) == ("Lem Collection", 3.0)
    assert meta.identifier == "urn:isbn:9780156027601"
    assert meta.cover == cover


def test_cbz_uses_natural_order_and_comic_info(tmp_path):
    info = (
        "<ComicInfo><Series>Saga</Series><Number>12</Number>"
        "<Writer>Brian K. Vaughan, Fiona Staples</Writer></ComicInfo>"
    )
    meta = read_metadata(str(books.make_cbz(tmp_path / "saga.cbz", pages=11, comic_info=info)))
    assert meta.title == "Saga #12"
    assert meta.authors == ["Brian K. Vaughan", "Fiona Staples"]
    assert meta.cover == books.png("#aa0000", (60, 90))  # page1, not page10


def test_cbz_without_comic_info_uses_file_name(tmp_path):
    meta = read_metadata(str(books.make_cbz(tmp_path / "X-Men_001.cbz")))
    assert meta.title == "X-Men 001"
    assert meta.authors == []


def test_cbz_without_images_is_unreadable(tmp_path):
    path = tmp_path / "empty.cbz"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("readme.txt", "hi")
    with pytest.raises(MetadataError):
        read_metadata(str(path))


def test_pdf(tmp_path):
    meta = read_metadata(str(books.make_pdf(tmp_path / "c.pdf")))
    assert meta.title == "Invisible Cities"
    assert meta.authors == ["Italo Calvino"]
    assert meta.cover and meta.cover[:2] == b"\xff\xd8"


def test_formats():
    assert format_of("a/B.EPUB") == "epub"
    assert format_of("x.fb2.zip") == "fb2"
    assert format_of("x.zip") is None
    assert format_of("x.azw3") == "azw3"
    assert title_from_filename("dir/Pale_Fire.fb2.zip") == "Pale Fire"


RACE = """
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from avid.core.metadata.pdf import read
from tests.core.books import make_text_pdf
fonts = ["Garamond", "Futura-Bold", "Optima", "Palatino-Italic", "Didot", "Rockwell"]
paths = [make_text_pdf(Path(sys.argv[2]) / f"{i}.pdf", f"Doc {i}",
                       tuple(fonts[(i + k) % 6] + str(i) for k in range(4))) for i in range(64)]
with ThreadPoolExecutor(8) as pool:
    metas = list(pool.map(lambda p: read(str(p)), paths))
assert all(m.cover for m in metas)
print("ok")
"""


def test_pdfs_with_substitute_fonts_read_safely_from_many_threads(tmp_path):
    """pdfium is not thread-safe; without Avid's lock this run crashes the process."""
    root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [sys.executable, "-c", RACE, str(root), str(tmp_path)],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, f"exit {result.returncode}: {result.stderr[-2000:]}"
    assert result.stdout.strip() == "ok"


def test_text_pdf_metadata(tmp_path):
    meta = read_metadata(str(books.make_text_pdf(tmp_path / "r.pdf", "Quarterly")))
    assert meta.title == "Quarterly"
    assert meta.authors == ["Test Author"]
    assert meta.cover
