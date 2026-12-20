"""PDF: document info through pdfium; page 1 rendered as the cover."""

from __future__ import annotations

import io
import threading

import pypdfium2 as pdfium

from avid.core.metadata import BookMeta, MetadataError

COVER_HEIGHT = 504  # 2× the card height, like every other cover

# pdfium is not thread-safe: its font mapper and other caches are process-wide.
# The scanner reads books on several threads, so every pdfium call goes through
# this lock. Without it, two PDFs that need substitute fonts crash the process.
PDFIUM_LOCK = threading.RLock()


def read(path: str) -> BookMeta:
    with PDFIUM_LOCK:
        return _read(path)


def _read(path: str) -> BookMeta:
    try:
        pdf = pdfium.PdfDocument(path)
    except pdfium.PdfiumError as exc:
        raise MetadataError(f"can't open PDF: {exc}") from exc
    try:
        info = pdf.get_metadata_dict(skip_empty=True)
        meta = BookMeta(title=info.get("Title", ""))
        author = info.get("Author", "")
        meta.authors = [a.strip() for a in author.replace(";", ",").split(",") if a.strip()]
        keywords = info.get("Keywords", "").replace(";", ",")
        meta.tags = [k.strip() for k in keywords.split(",") if k.strip()]
        if len(pdf) > 0:
            page = pdf[0]
            try:
                _width, height = page.get_size()
                scale = COVER_HEIGHT / height if height else 1.0
                bitmap = page.render(scale=scale)  # pyright: ignore[reportArgumentType]
                image = bitmap.to_pil()
                out = io.BytesIO()
                image.convert("RGB").save(out, format="JPEG", quality=90)
                meta.cover = out.getvalue()
                bitmap.close()
            finally:
                page.close()
        return meta
    finally:
        pdf.close()
