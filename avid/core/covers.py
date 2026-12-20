"""Cover cache: every cover resized to fit 2× the card (336×504) and stored as WebP."""

from __future__ import annotations

import io
import os
import tempfile
import warnings
from pathlib import Path

from PIL import Image

COVER_SIZE = (336, 504)
MAX_PIXELS = 60_000_000  # refuse decompression bombs before decoding them

Image.MAX_IMAGE_PIXELS = MAX_PIXELS


class CoverCache:
    def __init__(self, directory: Path | str) -> None:
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    def path(self, key: str) -> Path:
        return self.directory / f"{key}.webp"

    def has(self, key: str) -> bool:
        return self.path(key).exists()

    def store(self, key: str, data: bytes) -> bool:
        """Resize and save a cover. False if the image can't be decoded."""
        if self.has(key):
            return True
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                image = Image.open(io.BytesIO(data))
                image.draft("RGB", COVER_SIZE)  # JPEG: decode at reduced size, much faster
                image = image.convert("RGB")
            image.thumbnail(COVER_SIZE, Image.Resampling.LANCZOS)
        except (OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning):
            return False
        fd, tmp = tempfile.mkstemp(dir=self.directory, suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as fh:
                image.save(fh, format="WEBP", quality=82, method=3)
            os.replace(tmp, self.path(key))
        except OSError:
            Path(tmp).unlink(missing_ok=True)
            return False
        return True

    def remove(self, key: str) -> None:
        self.path(key).unlink(missing_ok=True)
