"""Reading untrusted zip files (EPUB, CBZ, FB2.zip) without trusting their sizes."""

from __future__ import annotations

import zipfile

from avid.core.metadata import MetadataError

MAX_MEMBER = 64 * 1024 * 1024  # largest single member we read into memory
MAX_TOTAL = 512 * 1024 * 1024  # largest declared uncompressed size of the whole archive
MAX_RATIO = 200  # compression ratio beyond which a member is treated as a bomb


class SafeZip:
    def __init__(self, path: str) -> None:
        try:
            self.zip = zipfile.ZipFile(path)
        except (zipfile.BadZipFile, OSError) as exc:
            raise MetadataError(f"not a zip file: {exc}") from exc
        infos = self.zip.infolist()
        if sum(i.file_size for i in infos) > MAX_TOTAL:
            raise MetadataError("archive is too large when uncompressed")
        self.infos = {i.filename: i for i in infos}

    def __enter__(self) -> SafeZip:
        return self

    def __exit__(self, *exc: object) -> None:
        self.zip.close()

    def names(self) -> list[str]:
        return list(self.infos)

    def find(self, name: str) -> str | None:
        """The member called ``name``, matched case-insensitively if needed."""
        if name in self.infos:
            return name
        lower = name.lower()
        return next((n for n in self.infos if n.lower() == lower), None)

    def read(self, name: str, limit: int = MAX_MEMBER) -> bytes:
        info = self.infos.get(name)
        if info is None:
            raise MetadataError(f"missing {name}")
        if info.flag_bits & 0x1:
            raise MetadataError("encrypted archive")
        if info.file_size > limit:
            raise MetadataError(f"{name} is too large")
        if info.compress_size and info.file_size / info.compress_size > MAX_RATIO:
            raise MetadataError(f"{name} looks like a zip bomb")
        with self.zip.open(info) as fh:
            data = fh.read(limit + 1)
        if len(data) > limit:
            raise MetadataError(f"{name} is larger than it claims")
        return data
