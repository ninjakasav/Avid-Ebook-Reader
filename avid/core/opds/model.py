"""One model for OPDS 1 (Atom) and OPDS 2 (JSON) feeds, and the rules for what a
catalog entry offers: a download, a purchase, or nothing Avid can use."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from avid.core.metadata import FORMAT_PRIORITY

ACQUISITION = "http://opds-spec.org/acquisition"
OPEN_ACCESS = f"{ACQUISITION}/open-access"
PAID_RELS = {f"{ACQUISITION}/{kind}" for kind in ("buy", "borrow", "subscribe")}
SORT_NEW = "http://opds-spec.org/sort/new"
SORT_POPULAR = "http://opds-spec.org/sort/popular"
FACET = "http://opds-spec.org/facet"

# Book types Avid can open, by format. Servers spell some of them several ways.
MIME_FORMATS = {
    "application/epub+zip": "epub",
    "application/kepub+zip": "kepub",
    "application/x-kobo-epub+zip": "kepub",
    "application/x-mobipocket-ebook": "mobi",
    "application/x-mobi8-ebook": "azw3",
    "application/vnd.amazon.ebook": "azw3",
    "application/vnd.amazon.mobi8-ebook": "azw3",
    "application/x-fictionbook+xml": "fb2",
    "application/fb2": "fb2",
    "text/fb2+xml": "fb2",
    "application/fb2+zip": "fb2",
    "application/x-zip-compressed-fb2": "fb2",
    "application/vnd.comicbook+zip": "cbz",
    "application/x-cbz": "cbz",
    "application/x-cbr": "",  # RAR comics: not supported
}
DRM_TYPES = {
    "application/vnd.adobe.adept+xml",
    "application/vnd.readium.lcp.license.v1.0+json",
    "application/vnd.readium.license.status.v1.0+json",
}


def base_mime(mime: str | None) -> str:
    return (mime or "").split(";", 1)[0].strip().lower()


def format_of_mime(mime: str | None) -> str:
    return MIME_FORMATS.get(base_mime(mime), "")


def is_catalog_type(mime: str | None) -> bool:
    """A link to another feed: Atom with the OPDS profile (or plain Atom), or OPDS 2."""
    m = (mime or "").lower()
    return (
        m.startswith("application/atom+xml")
        or m.startswith("application/opds+json")
        or base_mime(m) == "application/json"
    )


@dataclass
class Link:
    href: str
    rel: str = ""
    type: str = ""
    title: str = ""
    count: int | None = None
    templated: bool = False


@dataclass
class Acquisition:
    href: str
    rel: str
    mime: str
    size: int | None = None
    indirect: list[str] = field(default_factory=list)  # nested types, outermost first

    @property
    def format(self) -> str:
        return format_of_mime(self.mime)

    @property
    def drm(self) -> bool:
        return any(base_mime(t) in DRM_TYPES for t in [self.mime, *self.indirect])


@dataclass
class NavEntry:
    title: str
    href: str
    summary: str = ""
    count: int | None = None
    rel: str = ""
    type: str = ""


@dataclass
class Publication:
    id: str
    title: str
    authors: list[str] = field(default_factory=list)
    summary: str = ""
    cover_url: str = ""
    thumb_url: str = ""
    language: str = ""
    identifiers: list[str] = field(default_factory=list)
    acquisitions: list[Acquisition] = field(default_factory=list)
    links: list[Link] = field(default_factory=list)  # alternate pages and the like
    series: str = ""


@dataclass
class Facet:
    group: str
    title: str
    href: str
    active: bool = False
    count: int | None = None


@dataclass
class Group:
    """An OPDS 2 group: a titled list of navigation links or publications."""

    title: str
    href: str = ""
    navigation: list[NavEntry] = field(default_factory=list)
    publications: list[Publication] = field(default_factory=list)


@dataclass
class Feed:
    url: str
    version: str  # "opds1" | "opds2"
    spec: str = ""  # "1.2" when the feed's link types carry the kind= parameter
    title: str = ""
    subtitle: str = ""
    navigation: list[NavEntry] = field(default_factory=list)
    publications: list[Publication] = field(default_factory=list)
    groups: list[Group] = field(default_factory=list)
    facets: list[Facet] = field(default_factory=list)
    links: list[Link] = field(default_factory=list)
    total: int | None = None
    items_per_page: int | None = None

    @property
    def kind(self) -> str:
        return "acquisition" if self.publications else "navigation"

    def link(self, *rels: str) -> Link | None:
        for rel in rels:
            for link in self.links:
                if rel in link.rel.split():
                    return link
        return None

    @property
    def next_url(self) -> str:
        link = self.link("next")
        return link.href if link else ""

    @property
    def search_link(self) -> Link | None:
        return self.link("search")

    @property
    def version_label(self) -> str:
        if self.version == "opds2":
            return "OPDS 2.0"
        return f"OPDS {self.spec}" if self.spec else "OPDS 1"

    def book_count(self) -> int | None:
        """How many books the catalog says it has: the feed's own total, or for a root
        navigation feed the largest count among its links to book lists ("All books ·
        1,204"). A count on a link to libraries or authors is not a book count."""
        if self.total is not None:
            return self.total
        counts = [
            n.count
            for n in self.navigation
            if n.count
            and (
                "kind=acquisition" in n.type.replace(" ", "") or n.title.lower().startswith("all ")
            )
        ]
        return max(counts) if counts else None

    def newest(self) -> NavEntry | None:
        """The navigation link to the newest books, for the NEWEST shelf (frame 11)."""
        for nav in self.navigation:
            if SORT_NEW in nav.rel.split():
                return nav
        pattern = re.compile(r"\b(newest|recent|new releases|latest|recently added)\b", re.I)
        return next((n for n in self.navigation if pattern.search(n.title)), None)


# -- what a publication offers ----------------------------------------------------------


@dataclass
class Offer:
    action: str  # "download" | "purchase" | "unavailable"
    href: str = ""
    format: str = ""
    mime: str = ""
    size: int | None = None


def offer(pub: Publication) -> Offer:
    """Download when there is a DRM-free open or plain acquisition in a format Avid
    reads (the best one by FORMAT_PRIORITY); "purchase" when the only ways in are buy,
    borrow, subscribe or DRM; otherwise unavailable."""
    usable: list[Acquisition] = []
    paid: list[Acquisition] = []
    for acq in pub.acquisitions:
        rel = acq.rel.split()[0] if acq.rel else ""
        if acq.drm or rel in PAID_RELS:
            paid.append(acq)
        elif rel in (ACQUISITION, OPEN_ACCESS) and acq.format and not acq.indirect:
            usable.append(acq)
    if usable:
        order = {fmt: i for i, fmt in enumerate(FORMAT_PRIORITY)}
        best = min(
            usable,
            key=lambda a: (order.get(a.format, 99), 0 if a.rel == OPEN_ACCESS else 1),
        )
        return Offer("download", best.href, best.format, base_mime(best.mime), best.size)
    if paid:
        page = next((link.href for link in pub.links if "alternate" in link.rel), "")
        return Offer("purchase", page or paid[0].href)
    return Offer("unavailable")
