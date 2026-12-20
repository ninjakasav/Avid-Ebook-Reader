"""Small helpers for namespaced XML from books. Never resolves entities or DTDs."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from avid.core.metadata import MetadataError

_DOCTYPE = re.compile(rb"<!DOCTYPE[^>\[]*(\[[^\]]*\])?\s*>", re.IGNORECASE)


def parse(data: bytes) -> ET.Element:
    """Parse XML after stripping any DOCTYPE, so internal entities can't expand."""
    data = _DOCTYPE.sub(b"", data, count=1)
    if b"<!ENTITY" in data:
        raise MetadataError("XML entities are not allowed")
    try:
        return ET.fromstring(data)
    except ET.ParseError as exc:
        raise MetadataError(f"bad XML: {exc}") from exc


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def children(el: ET.Element, name: str) -> list[ET.Element]:
    return [c for c in el if local(c.tag) == name]


def child(el: ET.Element | None, name: str) -> ET.Element | None:
    if el is None:
        return None
    return next((c for c in el if local(c.tag) == name), None)


def descendants(el: ET.Element, name: str) -> list[ET.Element]:
    return [c for c in el.iter() if local(c.tag) == name]


def text(el: ET.Element | None) -> str:
    return "".join(el.itertext()).strip() if el is not None else ""


def attr(el: ET.Element, name: str) -> str | None:
    """An attribute by local name, ignoring its namespace."""
    for key, value in el.attrib.items():
        if local(key) == name:
            return value
    return None
