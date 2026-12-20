"""EPUB 2 and 3: container.xml → OPF → Dublin Core metadata and the cover image."""

from __future__ import annotations

import posixpath
from urllib.parse import unquote

from avid.core.metadata import BookMeta, MetadataError, year_of
from avid.core.metadata.safezip import SafeZip
from avid.core.metadata.xmlutil import attr, child, children, descendants, local, parse, text

IMAGE_TYPES = ("image/jpeg", "image/png", "image/gif", "image/webp")


def read(path: str) -> BookMeta:
    with SafeZip(path) as z:
        if z.find("META-INF/encryption.xml") and _has_drm(z):
            raise MetadataError("DRM-protected")
        container = z.find("META-INF/container.xml")
        if container is None:
            raise MetadataError("no META-INF/container.xml")
        root = parse(z.read(container, 1 << 20))
        rootfile = next(iter(descendants(root, "rootfile")), None)
        opf_path = attr(rootfile, "full-path") if rootfile is not None else None
        opf_name = z.find(opf_path) if opf_path else None
        if opf_name is None:
            raise MetadataError("OPF package not found")
        opf = parse(z.read(opf_name, 8 << 20))
        meta = metadata_from_opf(opf)
        meta.cover = _cover(z, opf, posixpath.dirname(opf_name))
        return meta


# Ways publishers scramble embedded fonts. The book text stays readable.
FONT_OBFUSCATION = (
    "http://www.idpf.org/2008/embedding",  # IDPF font obfuscation
    "http://ns.adobe.com/pdf/enc#RC",  # Adobe font mangling
)
FONT_EXTENSIONS = (".ttf", ".otf", ".woff", ".woff2")


def _has_drm(z: SafeZip) -> bool:
    """True if anything but fonts is encrypted with a real cipher (Adobe ADEPT, etc.)."""
    name = z.find("META-INF/encryption.xml")
    assert name is not None
    root = parse(z.read(name, 1 << 20))
    for data in descendants(root, "EncryptedData"):
        method = next(iter(descendants(data, "EncryptionMethod")), None)
        algorithm = (attr(method, "Algorithm") or "") if method is not None else ""
        reference = next(iter(descendants(data, "CipherReference")), None)
        uri = (attr(reference, "URI") or "") if reference is not None else ""
        if algorithm in FONT_OBFUSCATION or uri.lower().endswith(FONT_EXTENSIONS):
            continue
        return True
    return False


def metadata_from_opf(opf) -> BookMeta:
    """Metadata from an OPF package: inside an EPUB, or a Calibre metadata.opf."""
    md = child(opf, "metadata")
    if md is None:
        raise MetadataError("OPF has no metadata")
    meta = BookMeta()
    meta.title = text(next(iter(children(md, "title")), None))
    meta.authors = [text(c) for c in children(md, "creator") if _is_author(md, c)]
    meta.language = text(child(md, "language")) or None
    meta.publisher = text(child(md, "publisher")) or None
    meta.description = text(child(md, "description")) or None
    meta.identifier = _identifier(opf, md)
    meta.tags = [text(s) for s in children(md, "subject") if text(s)]
    meta.year = year_of(text(next(iter(children(md, "date")), None)))
    authors = [c for c in children(md, "creator") if _is_author(md, c)]
    if authors:
        meta.author_sort = _file_as(md, authors[0])
    for m in children(md, "meta"):
        name, content = attr(m, "name"), attr(m, "content")
        if name == "calibre:series" and content:
            meta.series = content
        elif name == "calibre:series_index" and content:
            meta.series_index = _float(content)
        elif attr(m, "property") == "belongs-to-collection" and not meta.series:
            meta.series = text(m) or None
        elif attr(m, "property") == "group-position" and meta.series_index is None:
            meta.series_index = _float(text(m))
    return meta


def _file_as(md, creator) -> str | None:
    file_as = attr(creator, "file-as")
    if file_as is None and creator.get("id"):  # EPUB 3: a refining <meta>
        for m in children(md, "meta"):
            if attr(m, "property") == "file-as" and attr(m, "refines") == f"#{creator.get('id')}":
                file_as = text(m)
    return file_as or None


def _is_author(md, creator) -> bool:
    role = attr(creator, "role")
    if role is None:  # EPUB 3 puts the role in a refining <meta>
        cid = creator.get("id")
        for m in children(md, "meta"):
            if attr(m, "property") == "role" and attr(m, "refines") == f"#{cid}":
                role = text(m)
    return role in (None, "", "aut")


def _identifier(opf, md) -> str | None:
    ids = children(md, "identifier")
    unique = opf.get("unique-identifier")
    ordered = sorted(ids, key=lambda el: el.get("id") != unique)
    for el in ordered:
        value = text(el)
        scheme = (attr(el, "scheme") or "").lower()
        if value.lower().startswith(("urn:uuid:", "urn:isbn:")):
            return value.lower() if value.lower().startswith("urn:uuid:") else value
        if scheme == "isbn":
            return f"urn:isbn:{value}"
        if scheme == "uuid":
            return f"urn:uuid:{value}".lower()
    return text(ordered[0]) or None if ordered else None


def _float(value: str) -> float | None:
    try:
        return float(value)
    except ValueError:
        return None


def _cover(z: SafeZip, opf, base: str) -> bytes | None:
    manifest = child(opf, "manifest")
    if manifest is None:
        return None
    items = [i for i in manifest if local(i.tag) == "item"]
    by_id = {i.get("id"): i for i in items}

    candidate = next(
        (i for i in items if "cover-image" in (i.get("properties") or "").split()), None
    )
    if candidate is None:
        md = child(opf, "metadata")
        cover_id = (
            next(
                (attr(m, "content") for m in children(md, "meta") if attr(m, "name") == "cover"),
                None,
            )
            if md is not None
            else None
        )
        candidate = by_id.get(cover_id) if cover_id else None
    if candidate is None or candidate.get("media-type") not in IMAGE_TYPES:
        candidate = next(
            (
                i
                for i in items
                if i.get("media-type") in IMAGE_TYPES and "cover" in (i.get("href") or "").lower()
            ),
            None,
        ) or next((i for i in items if i.get("media-type") in IMAGE_TYPES), None)
    if candidate is None:
        return None
    href = unquote(candidate.get("href") or "")
    name = z.find(posixpath.normpath(posixpath.join(base, href)))
    if name is None:
        return None
    try:
        return z.read(name, 16 << 20)
    except MetadataError:
        return None
