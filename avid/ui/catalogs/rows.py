"""The catalog view's list models, and how a feed's entries become their rows."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from avid.core.formats import format_label
from avid.core.opds.catalogs import Catalog
from avid.core.opds.match import LibraryIndex
from avid.core.opds.model import Facet, NavEntry, Publication, offer
from avid.ui.format import palette_index, size_text
from avid.ui.models import DictListModel


class CatalogListModel(DictListModel):
    ROLES = ("catalogId", "name", "host", "url", "status", "error", "version", "signIn", "username")


class NavListModel(DictListModel):
    ROLES = ("title", "summary", "countText", "href")


class PublicationListModel(DictListModel):
    ROLES = (
        "pubId",
        "title",
        "authors",
        "coverSource",
        "paletteIndex",
        "action",
        "formatText",
        "href",
        "pageUrl",
        "bookId",
        "summary",
        "downloadState",  # "" | queued | active | failed
        "downloadFraction",
    )


class FacetListModel(DictListModel):
    ROLES = ("group", "title", "href", "active", "countText")


def catalog_row(c: Catalog) -> dict[str, Any]:
    return {
        "catalogId": c.id,
        "name": c.name,
        "host": c.host,
        "url": c.url,
        "status": c.status,
        "error": c.error,
        "version": c.version,
        "signIn": c.auth == "basic",
        "username": c.username,
    }


def navigation_row(n: NavEntry) -> dict[str, Any]:
    return {"title": n.title, "summary": n.summary, "countText": _count(n.count), "href": n.href}


def facet_row(f: Facet) -> dict[str, Any]:
    return {
        "group": f.group,
        "title": f.title,
        "href": f.href,
        "active": f.active,
        "countText": _count(f.count),
    }


def facet_groups(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Facet rows as one menu per group: its options and the one in use."""
    groups: dict[str, dict[str, Any]] = {}
    for f in rows:
        group = groups.setdefault(
            f["group"], {"group": f["group"] or "Show", "options": [], "current": ""}
        )
        group["options"].append({"text": f["title"], "value": f["href"]})
        if f["active"]:
            group["current"] = f["href"]
    return list(groups.values())


def publication_rows(
    catalog_id: int,
    pubs: list[Publication],
    index: LibraryIndex,
    cover_fields: Callable[[str], dict[str, str]],
    download_state: Callable[[int, str], tuple[str, float]],
) -> list[dict[str, Any]]:
    """The cards for these books: what can be done with each, and its download."""
    rows = []
    for i, pub in enumerate(pubs):
        o = offer(pub)
        book_id = index.find(pub)
        action = "inLibrary" if book_id is not None else o.action
        pub_id = pub.id or f"{catalog_id}:{i}:{pub.title}"
        state, fraction = ("", 0.0)
        if action == "download":
            state, fraction = download_state(catalog_id, pub_id)
        rows.append(
            {
                "pubId": pub_id,
                "title": pub.title,
                "authors": ", ".join(pub.authors),
                **cover_fields(pub.thumb_url or pub.cover_url),
                "paletteIndex": palette_index(pub.title),
                "action": action,
                "formatText": " · ".join(
                    x for x in (format_label(o.format), size_text(o.size)) if x
                ),
                "href": o.href if o.action == "download" else "",
                "pageUrl": o.href if o.action == "purchase" else "",
                "bookId": book_id if book_id is not None else -1,
                "summary": pub.summary,
                "downloadState": state,
                "downloadFraction": fraction,
                "format": o.format,
                "mime": o.mime,
                "size": o.size,
            }
        )
    return rows


def _count(n: int | None) -> str:
    return f"{n:,}" if n is not None else ""
