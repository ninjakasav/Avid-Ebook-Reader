"""Small generated books for tests: EPUB 2/3, FB2, CBZ, PDF, plus broken ones."""

from __future__ import annotations

import base64
import io
import zipfile
from pathlib import Path

from PIL import Image


def jpeg(color: str = "#34455a", size: tuple[int, int] = (600, 900)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, format="JPEG")
    return out.getvalue()


def png(color: str = "#4a3a46", size: tuple[int, int] = (400, 600)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, format="PNG")
    return out.getvalue()


def make_epub(
    path: Path,
    title: str = "Left Hand of Darkness",
    authors: tuple[str, ...] = ("Ursula K. Le Guin",),
    *,
    version: int = 3,
    cover: bytes | None = None,
    identifier: str = "urn:uuid:0d1b6b9e-7e0a-4a8a-9d0c-1f2e3d4c5b6a",
    series: str | None = None,
    series_index: float | None = None,
    drm: bool = False,
    font_obfuscation: str | None = None,
    body: str = "",
    language: str = "en",
    date: str | None = None,
    subjects: tuple[str, ...] = (),
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    creators = "".join(
        f'<dc:creator id="c{i}">{a}</dc:creator>'
        + (
            f'<meta refines="#c{i}" property="role" scheme="marc:relators">aut</meta>'
            if version == 3
            else ""
        )
        for i, a in enumerate(authors)
    )
    extra = ""
    if series:
        extra += f'<meta name="calibre:series" content="{series}"/>'
        if series_index is not None:
            extra += f'<meta name="calibre:series_index" content="{series_index}"/>'
    manifest = '<item id="text" href="text.xhtml" media-type="application/xhtml+xml"/>'
    if cover is not None:
        if version == 3:
            manifest += (
                '<item id="img" href="images/front.jpg" media-type="image/jpeg"'
                ' properties="cover-image"/>'
            )
        else:
            manifest += '<item id="img" href="images/front.jpg" media-type="image/jpeg"/>'
            extra += '<meta name="cover" content="img"/>'
    if date:
        extra += f"<dc:date>{date}</dc:date>"
    extra += "".join(f"<dc:subject>{s}</dc:subject>" for s in subjects)
    opf = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="{version}.0" unique-identifier="uid">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:opf="http://www.idpf.org/2007/opf">
    <dc:title>{title}</dc:title>{creators}
    <dc:identifier id="uid">{identifier}</dc:identifier>
    <dc:language>{language}</dc:language>{extra}
  </metadata>
  <manifest>{manifest}</manifest>
  <spine><itemref idref="text"/></spine>
</package>"""
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr(
            "META-INF/container.xml",
            '<?xml version="1.0"?><container version="1.0" '
            'xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
            '<rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
            "</rootfiles></container>",
        )
        z.writestr("OEBPS/content.opf", opf)
        z.writestr("OEBPS/text.xhtml", f"<html><body><p>{body or title}</p></body></html>")
        if cover is not None:
            z.writestr("OEBPS/images/front.jpg", cover)
        if font_obfuscation:
            z.writestr("OEBPS/fonts/00001.ttf", b"\0" * 64)
            z.writestr(
                "META-INF/encryption.xml",
                '<encryption xmlns="urn:oasis:names:tc:opendocument:xmlns:container" '
                'xmlns:enc="http://www.w3.org/2001/04/xmlenc#"><enc:EncryptedData>'
                f'<enc:EncryptionMethod Algorithm="{font_obfuscation}"/>'
                '<enc:CipherData><enc:CipherReference URI="OEBPS/fonts/00001.ttf"/>'
                "</enc:CipherData></enc:EncryptedData></encryption>",
            )
        if drm:
            z.writestr(
                "META-INF/encryption.xml",
                '<encryption xmlns="urn:oasis:names:tc:opendocument:xmlns:container" '
                'xmlns:enc="http://www.w3.org/2001/04/xmlenc#"><enc:EncryptedData>'
                '<enc:EncryptionMethod Algorithm="http://www.w3.org/2001/04/xmlenc#aes128-cbc"/>'
                "</enc:EncryptedData></encryption>",
            )
    return path


def fb2_bytes(
    title: str = "Solaris", first: str = "Stanisław", last: str = "Lem", cover: bytes | None = None
) -> bytes:
    cover_xml = '<coverpage><image l:href="#cover.jpg"/></coverpage>' if cover else ""
    binary = (
        (
            f'<binary id="cover.jpg" content-type="image/jpeg">'
            f"{base64.b64encode(cover).decode()}</binary>"
        )
        if cover
        else ""
    )
    return f"""<?xml version="1.0" encoding="utf-8"?>
<FictionBook xmlns="http://www.gribuser.ru/xml/fictionbook/2.0" xmlns:l="http://www.w3.org/1999/xlink">
  <description><title-info>
    <author><first-name>{first}</first-name><last-name>{last}</last-name></author>
    <book-title>{title}</book-title><lang>pl</lang>
    <sequence name="Lem Collection" number="3"/>{cover_xml}
  </title-info>
  <publish-info><isbn>9780156027601</isbn></publish-info></description>
  <body><section><p>Text</p></section></body>{binary}
</FictionBook>""".encode()


def make_fb2(path: Path, zipped: bool = False, **kw) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = fb2_bytes(**kw)
    if zipped:
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("book.fb2", data)
    else:
        path.write_bytes(data)
    return path


def make_cbz(path: Path, pages: int = 3, comic_info: str | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    colors = ["#aa0000", "#00aa00", "#0000aa", "#aaaa00"]
    with zipfile.ZipFile(path, "w") as z:
        # Written out of order: page 10 must not sort before page 2.
        for i in reversed(range(1, pages + 1)):
            z.writestr(f"page{i}.png", png(colors[(i - 1) % 4], (60, 90)))
        if comic_info:
            z.writestr("ComicInfo.xml", comic_info)
    return path


def make_pdf(path: Path, title: str = "Invisible Cities", author: str = "Italo Calvino") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (300, 450), "#2f4a45").save(path, format="PDF", title=title, author=author)
    return path


def make_zip_bomb(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.writestr("META-INF/container.xml", b"\0" * (80 * 1024 * 1024))
    return path


def make_text_pdf(path: Path, title: str = "Report", fonts: tuple[str, ...] = ()) -> Path:
    """A PDF whose text uses non-embedded fonts, so pdfium has to find substitutes.

    That substitution scans the system fonts through a process-wide cache, which is
    what crashed when two scanner threads rendered PDFs at once.
    """
    fonts = fonts or ("Garamond", "Futura-Bold", "Optima", "Palatino-Italic")
    path.parent.mkdir(parents=True, exist_ok=True)
    objects: list[bytes] = []
    font_refs = " ".join(f"/F{i} {5 + i} 0 R" for i in range(len(fonts)))
    content = b"".join(
        f"BT /F{i} 18 Tf 40 {700 - 40 * i} Td ({title} in {name}) Tj ET\n".encode()
        for i, name in enumerate(fonts)
    )
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
    objects.append(
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        f"/Resources << /Font << {font_refs} >> >> >>".encode()
    )
    objects.append(b"<< /Length %d >>\nstream\n" % len(content) + content + b"endstream")
    for name in fonts:
        objects.append(f"<< /Type /Font /Subtype /TrueType /BaseFont /{name} >>".encode())
    objects.append(f"<< /Title ({title}) /Author (Test Author) >>".encode())
    info_id = len(objects)

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R /Info %d 0 R >>\n" % (len(objects) + 1, info_id)
    out += b"startxref\n%d\n%%%%EOF\n" % xref
    path.write_bytes(bytes(out))
    return path
