"""OPDS 1.x: Atom feeds with the OPDS catalog namespace, and OpenSearch descriptions.

Feeds are untrusted, so XML goes through defusedxml (no entities, no DTDs). Every
URL is resolved against the feed's own address.
"""

from __future__ import annotations

import html
import re
from urllib.parse import urljoin
from xml.etree.ElementTree import Element

from defusedxml.ElementTree import fromstring

from avid.core.opds.model import (
    ACQUISITION,
    FACET,
    Acquisition,
    Facet,
    Feed,
    Link,
    NavEntry,
    Publication,
    is_catalog_type,
)

ATOM = "{http://www.w3.org/2005/Atom}"
OPDS = "{http://opds-spec.org/2010/catalog}"
OPENSEARCH = "{http://a9.com/-/spec/opensearch/1.1/}"
THREAD = "{http://purl.org/syndication/thread/1.0}"
DC_ELEMENTS = "{http://purl.org/dc/elements/1.1/}"
DC_TERMS = "{http://purl.org/dc/terms/}"
SCHEMA = "{http://schema.org/}"
CALIBRE = "{http://calibre.kovidgoyal.net/2009/metadata}"

IMAGE_RELS = ("http://opds-spec.org/image", "http://opds-spec.org/cover", "x-stanza-cover-image")
THUMB_RELS = (
    "http://opds-spec.org/image/thumbnail",
    "http://opds-spec.org/thumbnail",
    "x-stanza-cover-image-thumbnail",
)
NAV_RELS_SKIP = {"self", "start", "up", "next", "previous", "prev", "first", "last", "search"}

TAG = re.compile(r"<[^>]+>")
SPACE = re.compile(r"\s+")


class ParseError(ValueError):
    pass


def plain_text(text: str) -> str:
    """Markup in summaries and content becomes plain text."""
    text = re.sub(r"<\s*(br|/p|/div|/li)\b[^>]*>", " ", text, flags=re.I)
    return SPACE.sub(" ", html.unescape(TAG.sub("", text))).strip()


def _text(el: Element | None) -> str:
    if el is None:
        return ""
    return SPACE.sub(" ", "".join(el.itertext())).strip()


def _int(value: str | None) -> int | None:
    try:
        number = int((value or "").strip())
    except ValueError:
        return None
    return number if number >= 0 else None


def _link(el: Element, base: str) -> Link:
    return Link(
        href=urljoin(base, (el.get("href") or "").strip()),
        rel=(el.get("rel") or "").strip(),
        type=(el.get("type") or "").strip(),
        title=(el.get("title") or "").strip(),
        count=_int(el.get(f"{THREAD}count")),
    )


def _indirect(el: Element) -> list[str]:
    chain = []
    node = el.find(f"{OPDS}indirectAcquisition")
    while node is not None:
        chain.append(node.get("type") or "")
        node = node.find(f"{OPDS}indirectAcquisition")
    return chain


def parse_atom(data: bytes, url: str) -> Feed:
    try:
        root = fromstring(data)
    except Exception as exc:  # defusedxml raises several kinds
        raise ParseError(f"not valid XML: {exc}") from exc
    if root.tag != f"{ATOM}feed":
        raise ParseError("not an Atom feed")
    feed = Feed(url=url, version="opds1")
    feed.title = _text(root.find(f"{ATOM}title"))
    feed.subtitle = plain_text(_text(root.find(f"{ATOM}subtitle")))
    for el in root.findall(f"{ATOM}link"):
        link = _link(el, url)
        if not link.href:
            continue
        if FACET in link.rel.split():
            feed.facets.append(
                Facet(
                    group=el.get(f"{OPDS}facetGroup") or "",
                    title=link.title or link.href,
                    href=link.href,
                    active=(el.get(f"{OPDS}activeFacet") or "").lower() == "true",
                    count=link.count,
                )
            )
        else:
            feed.links.append(link)
    if any("kind=" in link.type.replace(" ", "") for link in feed.links):
        feed.spec = "1.2"
    feed.total = _int(_text(root.find(f"{OPENSEARCH}totalResults")) or None)
    feed.items_per_page = _int(_text(root.find(f"{OPENSEARCH}itemsPerPage")) or None)
    for entry in root.findall(f"{ATOM}entry"):
        item = _entry(entry, url)
        if isinstance(item, Publication):
            feed.publications.append(item)
        elif item is not None:
            feed.navigation.append(item)
    return feed


def _entry(entry: Element, base: str) -> Publication | NavEntry | None:
    title = _text(entry.find(f"{ATOM}title"))
    links = [_link(el, base) for el in entry.findall(f"{ATOM}link")]
    summary_el = entry.find(f"{ATOM}summary")
    if summary_el is None:
        summary_el = entry.find(f"{ATOM}content")
    summary = ""
    if summary_el is not None:
        kind = (summary_el.get("type") or "text").lower()
        raw = "".join(summary_el.itertext()) if kind != "text" else _text(summary_el)
        summary = plain_text(raw)
    acquisitions = [
        Acquisition(
            href=link.href,
            rel=link.rel,
            mime=link.type,
            size=_int(el.get("length")),
            indirect=_indirect(el),
        )
        for link, el in zip(links, entry.findall(f"{ATOM}link"), strict=True)
        if link.href and link.rel.startswith(ACQUISITION)
    ]
    if acquisitions:
        return _publication(entry, title, summary, links, acquisitions)
    nav = next(
        (
            link
            for link in links
            if link.href
            and is_catalog_type(link.type)
            and "type=entry" not in link.type.replace(" ", "")  # a full entry, not a feed
            and not (set(link.rel.split()) & NAV_RELS_SKIP)
        ),
        None,
    )
    if nav is None:
        return None
    return NavEntry(
        title=title or nav.title,
        href=nav.href,
        summary=summary,
        count=nav.count,
        rel=nav.rel,
        type=nav.type,
    )


def _publication(
    entry: Element, title: str, summary: str, links: list[Link], acquisitions: list[Acquisition]
) -> Publication:
    def image(rels: tuple[str, ...]) -> str:
        return next((link.href for link in links if link.rel in rels and link.href), "")

    identifiers = [
        _text(el)
        for el in [
            *entry.findall(f"{DC_ELEMENTS}identifier"),
            *entry.findall(f"{DC_TERMS}identifier"),
        ]
        if _text(el)
    ]
    atom_id = _text(entry.find(f"{ATOM}id"))
    language = _text(entry.find(f"{DC_TERMS}language")) or _text(
        entry.find(f"{DC_ELEMENTS}language")
    )
    series = _text(entry.find(f"{CALIBRE}series")) or _text(entry.find(f"{SCHEMA}Series"))
    return Publication(
        id=atom_id or (identifiers[0] if identifiers else acquisitions[0].href),
        title=title,
        authors=[
            name
            for author in entry.findall(f"{ATOM}author")
            if (name := _text(author.find(f"{ATOM}name")))
        ],
        summary=summary,
        cover_url=image(IMAGE_RELS) or image(THUMB_RELS),
        thumb_url=image(THUMB_RELS) or image(IMAGE_RELS),
        language=language,
        identifiers=[*identifiers, *([atom_id] if atom_id else [])],
        acquisitions=acquisitions,
        links=[link for link in links if not link.rel.startswith(ACQUISITION)],
        series=series,
    )


def parse_opensearch(data: bytes, url: str) -> str:
    """The search URL template from an OpenSearch description, preferring Atom results.
    Returns "" when there is none."""
    try:
        root = fromstring(data)
    except Exception as exc:
        raise ParseError(f"not valid XML: {exc}") from exc
    candidates = []
    for el in root.iter():
        if el.tag.endswith("}Url") or el.tag == "Url":
            template = (el.get("template") or "").strip()
            if template:
                kind = (el.get("type") or "").lower()
                rank = 0 if "atom" in kind else 1 if "opds" in kind or "json" in kind else 2
                candidates.append((rank, urljoin(url, template)))
    return min(candidates)[1] if candidates else ""
