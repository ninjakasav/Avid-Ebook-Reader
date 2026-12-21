"""OPDS 2.0: JSON feeds (Readium Web Publication Manifest based)."""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import quote, urljoin

from avid.core.opds.atom import ParseError, plain_text
from avid.core.opds.model import (
    ACQUISITION,
    Acquisition,
    Facet,
    Feed,
    Group,
    Link,
    NavEntry,
    Publication,
)


def _list(value: Any) -> list:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _str(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):  # a language map: {"en": "...", "fr": "..."}
        return next((v.strip() for v in value.values() if isinstance(v, str)), "")
    return ""


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _link(raw: Any, base: str) -> Link | None:
    if not isinstance(raw, dict) or not isinstance(raw.get("href"), str):
        return None
    rels = _list(raw.get("rel"))
    props = _dict(raw.get("properties"))
    return Link(
        href=raw["href"].strip() if raw.get("templated") else urljoin(base, raw["href"].strip()),
        rel=" ".join(r for r in rels if isinstance(r, str)),
        type=_str(raw.get("type")),
        title=_str(raw.get("title")),
        count=_int(props.get("numberOfItems")),
        templated=bool(raw.get("templated")),
    )


def _links(raw: Any, base: str) -> list[Link]:
    return [link for item in _list(raw) if (link := _link(item, base))]


def _names(value: Any) -> list[str]:
    names = []
    for item in _list(value):
        name = _str(item) if not isinstance(item, dict) else _str(item.get("name"))
        if name:
            names.append(name)
    return names


def _indirect(raw: Any) -> list[str]:
    chain: list[str] = []
    node = raw
    while isinstance(node, dict):
        items = _list(node.get("indirectAcquisition"))
        node = items[0] if items and isinstance(items[0], dict) else None
        if node is not None:
            chain.append(_str(node.get("type")))
    return chain


def _publication(raw: Any, base: str) -> Publication | None:
    if not isinstance(raw, dict) or not isinstance(raw.get("metadata"), dict):
        return None
    meta = raw["metadata"]
    acquisitions = []
    others = []
    for item in _list(raw.get("links")):
        link = _link(item, base)
        if link is None:
            continue
        if link.rel.startswith(ACQUISITION):
            props = _dict(item.get("properties"))
            acquisitions.append(
                Acquisition(
                    href=link.href,
                    rel=link.rel,
                    mime=link.type,
                    size=_int(props.get("size")) or _int(item.get("length")),
                    indirect=_indirect({"indirectAcquisition": props.get("indirectAcquisition")}),
                )
            )
        else:
            others.append(link)
    images = [link for item in _list(raw.get("images")) if (link := _link(item, base))]

    def width(item: Any) -> int:
        return _int(item.get("width")) or 0 if isinstance(item, dict) else 0

    by_size = sorted(zip(images, _list(raw.get("images")), strict=False), key=lambda p: width(p[1]))
    identifier = _str(meta.get("identifier"))
    series = ""
    belongs = meta.get("belongsTo")
    if isinstance(belongs, dict):
        series = next(iter(_names(belongs.get("series"))), "")
    return Publication(
        id=identifier or (acquisitions[0].href if acquisitions else _str(meta.get("title"))),
        title=_str(meta.get("title")),
        authors=_names(meta.get("author")),
        summary=plain_text(_str(meta.get("description"))),
        cover_url=by_size[-1][0].href if by_size else "",
        thumb_url=by_size[0][0].href if by_size else "",
        language=next(iter(_names(meta.get("language"))), ""),
        identifiers=[identifier] if identifier else [],
        acquisitions=acquisitions,
        links=others,
        series=series,
    )


def _navigation(raw: Any, base: str) -> list[NavEntry]:
    return [
        NavEntry(
            title=link.title or link.href,
            href=link.href,
            count=link.count,
            rel=link.rel,
            type=link.type,
        )
        for link in _links(raw, base)
    ]


def parse_opds2(data: bytes, url: str) -> Feed:
    try:
        root = json.loads(data)
    except (ValueError, UnicodeDecodeError) as exc:
        raise ParseError(f"not valid JSON: {exc}") from exc
    if not isinstance(root, dict) or not isinstance(root.get("metadata"), dict):
        raise ParseError("not an OPDS 2 feed")
    if not any(k in root for k in ("navigation", "publications", "groups", "links")):
        raise ParseError("not an OPDS 2 feed")
    meta = root["metadata"]
    feed = Feed(url=url, version="opds2", title=_str(meta.get("title")))
    feed.subtitle = plain_text(_str(meta.get("subtitle")))
    feed.total = _int(meta.get("numberOfItems"))
    feed.items_per_page = _int(meta.get("itemsPerPage"))
    feed.links = _links(root.get("links"), url)
    feed.navigation = _navigation(root.get("navigation"), url)
    feed.publications = [
        p for item in _list(root.get("publications")) if (p := _publication(item, url))
    ]
    for raw in _list(root.get("groups")):
        if not isinstance(raw, dict):
            continue
        gmeta = _dict(raw.get("metadata"))
        self_link = next(
            (link for link in _links(raw.get("links"), url) if "self" in link.rel.split()), None
        )
        feed.groups.append(
            Group(
                title=_str(gmeta.get("title")),
                href=self_link.href if self_link else "",
                navigation=_navigation(raw.get("navigation"), url),
                publications=[
                    p for item in _list(raw.get("publications")) if (p := _publication(item, url))
                ],
            )
        )
    for raw in _list(root.get("facets")):
        if not isinstance(raw, dict):
            continue
        group = _str(_dict(raw.get("metadata")).get("title"))
        for link in _links(raw.get("links"), url):
            feed.facets.append(
                Facet(
                    group=group,
                    title=link.title or link.href,
                    href=link.href,
                    active="self" in link.rel.split(),
                    count=link.count,
                )
            )
    # A feed with only groups: lift the groups' contents so the page shows something.
    if not feed.navigation and not feed.publications:
        for group in feed.groups:
            feed.navigation.extend(group.navigation)
    return feed


TEMPLATE = re.compile(r"\{([?&]?)([^}]*)\}")
OPTIONAL_PARAM = re.compile(r"^[^=]+=\{[^}]*\?\}$")


def expand_template(template: str, terms: str) -> str:
    """Fill a search template: RFC 6570 `{?query}`/`{query}` forms (OPDS 2) or
    OpenSearch `{searchTerms}`. Optional and unknown parameters are dropped."""

    def fill(match: re.Match[str]) -> str:
        op, names = match.group(1), match.group(2)
        params = []
        for raw in names.split(","):
            name = raw.strip().rstrip("?")
            if name.split(":")[-1] in ("searchTerms", "query", "q", "title", "term"):
                value = quote(terms, safe="")
                if op:
                    params.append(f"{name}={value}")
                else:
                    return value
            elif name in (
                "startPage",
                "startIndex",
                "count",
                "language",
                "inputEncoding",
                "outputEncoding",
            ):
                continue
        if not params:
            return ""
        return op + "&".join(params)

    base, sep, query = template.partition("?")
    if sep and "{?" not in template:
        # OpenSearch: drop `name={optional?}` pairs rather than send them empty.
        kept = [pair for pair in query.split("&") if pair and not OPTIONAL_PARAM.match(pair)]
        template = base + ("?" + "&".join(kept) if kept else "")
    return TEMPLATE.sub(fill, template)
