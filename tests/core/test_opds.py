"""OPDS parsing, fetching, search, offers and saved catalogs, against the hand-written
fixture servers in tests/fixtures/feeds."""

from __future__ import annotations

import httpx
import pytest

from avid.core.covers import CoverCache
from avid.core.db import Database
from avid.core.libraries import LibraryStore
from avid.core.net import plain_http_to_public
from avid.core.opds.atom import ParseError, parse_atom
from avid.core.opds.catalogs import CatalogError, CatalogStore, normalize_url
from avid.core.opds.client import OpdsClient, OpdsError, probe
from avid.core.opds.match import LibraryIndex, norm_identifier, title_key
from avid.core.opds.model import offer
from avid.core.opds.opds2 import expand_template
from avid.core.scanner import Scanner
from avid.core.secrets import Secrets
from tests.core import books
from tests.fixtures.feeds.servers import BY_NAME, PASSWORD, USERNAME, transport

SE = BY_NAME["standardebooks"]
PG = BY_NAME["gutenberg"]
CALIBRE = BY_NAME["calibre"]
KAVITA = BY_NAME["kavita"]
KOMGA = BY_NAME["komga"]


def client(server, signed_in=True, log=None) -> OpdsClient:
    user, password = (USERNAME, PASSWORD) if server.auth and signed_in else ("", "")
    return OpdsClient(server.url, user, password, transport=transport(log=log))


# -- probing (frame 10) -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("server", "version", "title", "count"),
    [
        (SE, "OPDS 1.2", "Standard Ebooks", 1204),
        (PG, "OPDS 1", "Project Gutenberg", None),
        (CALIBRE, "OPDS 1", "calibre Library", None),
        (KAVITA, "OPDS 1.2", "Kavita", None),
        (KOMGA, "OPDS 2.0", "Komga", None),
    ],
)
def test_every_fixture_server_connects(server, version, title, count):
    user, password = (USERNAME, PASSWORD) if server.auth else ("", "")
    result = probe(server.url, user, password, transport=transport())
    assert result.ok, result.error
    assert (result.version, result.title, result.count) == (version, title, count)


@pytest.mark.parametrize("server", [CALIBRE, KOMGA])
def test_sign_in_is_required_and_a_wrong_password_is_reported(server):
    anonymous = probe(server.url, transport=transport())
    assert not anonymous.ok and anonymous.auth_required
    wrong = probe(server.url, USERNAME, "wrong", transport=transport())
    assert not wrong.ok and wrong.auth_required
    assert "not accepted" in wrong.error


def test_unreachable_and_not_opds_are_errors():
    gone = probe("https://nowhere.invalid/opds", transport=transport())
    assert not gone.ok and not gone.auth_required
    assert "name" in gone.error

    def web_page(request):
        return httpx.Response(200, html="<!DOCTYPE html><html><body>Hi</body></html>")

    page = probe("https://example.com/", transport=httpx.MockTransport(web_page))
    assert not page.ok and "web page" in page.error


# -- navigation and acquisition feeds (frames 11, 12) ------------------------------------


def test_standard_ebooks_root_is_navigation_with_newest():
    feed = client(SE).feed(SE.url)
    assert feed.kind == "navigation"
    assert [n.title for n in feed.navigation][:2] == [
        "Newest Standard Ebooks",
        "All Standard Ebooks",
    ]
    assert feed.navigation[1].count == 1204
    assert feed.navigation[0].href == "https://standardebooks.org/feeds/opds/new-releases"
    newest = feed.newest()
    assert newest is not None and newest.title == "Newest Standard Ebooks"


def test_standard_ebooks_books_offer_the_compatible_epub():
    feed = client(SE).feed("https://standardebooks.org/feeds/opds/new-releases")
    assert feed.kind == "acquisition" and len(feed.publications) == 5
    pub = feed.publications[0]
    assert (pub.title, pub.authors, pub.language) == (
        "Pride and Prejudice",
        ["Jane Austen"],
        "en-GB",
    )
    assert pub.cover_url.endswith("/downloads/cover.jpg")
    assert pub.thumb_url.endswith("/cover-thumbnail.jpg")
    assert "Regency England" in pub.summary
    o = offer(pub)
    assert (o.action, o.format) == ("download", "epub")
    assert o.href.endswith("jane-austen_pride-and-prejudice.epub")  # not the advanced one


def test_pagination_and_facets():
    c = client(SE)
    first = c.feed("https://standardebooks.org/feeds/opds/subjects/fiction")
    assert (first.total, first.items_per_page) == (7, 4)
    assert [f.title for f in first.facets] == ["Popular", "Newest", "Title"]
    assert first.facets[0].active and first.facets[0].group == "Sort"
    second = c.feed(first.next_url)
    assert len(second.publications) == 3 and second.next_url == ""

    pg = client(PG)
    popular = pg.feed("https://www.gutenberg.org/ebooks/search.opds/?sort_order=downloads")
    assert popular.next_url.endswith("start_index=5")
    assert len(pg.feed(popular.next_url).publications) == 4

    komga = client(KOMGA)
    latest = komga.feed("https://komga.example.net/opds/v2/books/latest")
    assert (latest.total, latest.items_per_page, len(latest.publications)) == (5, 3, 3)
    assert len(komga.feed(latest.next_url).publications) == 2


def test_gutenberg_prefers_epub_and_ignores_html():
    feed = client(PG).feed("https://www.gutenberg.org/ebooks/search.opds/?sort_order=downloads")
    pub = feed.publications[0]
    assert pub.authors == ["Austen, Jane"]
    o = offer(pub)
    assert (o.action, o.format) == ("download", "epub")
    assert o.href.endswith("/ebooks/1342.epub3.images")
    assert "urn:gutenberg:1342:2" in pub.identifiers


def test_calibre_formats_and_unsupported_books():
    feed = client(CALIBRE).feed("http://calibre.home.arpa:8080/opds/navcatalog/4f6e6577657374")
    by_title = {p.title: p for p in feed.publications}
    assert offer(by_title["Pride and Prejudice"]).format == "epub"
    assert offer(by_title["A Wizard of Earthsea"]).format == "epub"  # EPUB beats AZW3
    assert offer(by_title["Neuromancer"]).format == "mobi"
    assert offer(by_title["Watchmen"]).format == "cbz"
    assert offer(by_title["Ancillary Justice"]).action == "unavailable"  # PDF only
    assert by_title["Pride and Prejudice"].cover_url.endswith("/get/cover/12/calibre")
    assert by_title["The Name of the Wind"].series == "The Kingkiller Chronicle"
    assert feed.publications[0].summary.startswith("TAGS: Fiction")


def test_kavita_comics_and_streaming_links():
    feed = client(KAVITA).feed(f"{KAVITA.url}/recently-added")
    by_title = {p.title: p for p in feed.publications}
    saga = by_title["Saga, Vol. 1"]
    assert offer(saga).format == "cbz"
    assert all("opds-pse" not in a.rel for a in saga.acquisitions)
    assert offer(by_title["The Fifth Season"]).format == "epub"
    assert offer(by_title["Berserk Deluxe Edition 1"]).action == "unavailable"  # CBR


def test_komga_opds2_groups_and_publications():
    feed = client(KOMGA).feed(KOMGA.url)
    assert [n.title for n in feed.navigation][:2] == ["Libraries", "Collections"]
    assert [g.title for g in feed.groups] == ["Keep reading", "Recently added books"]
    recent = feed.groups[1].publications
    assert len(recent) == 5
    first = recent[0]
    assert first.title == "Monstress, Vol. 1: Awakening"
    assert first.series == "Monstress"
    assert first.thumb_url.endswith("/thumbnail") and first.cover_url.endswith("/cover")
    assert (offer(first).format, offer(first).size) == ("cbz", 48000000)
    assert first.identifiers == ["urn:isbn:9781632157096"]


PAID = b"""<feed xmlns="http://www.w3.org/2005/Atom" xmlns:opds="http://opds-spec.org/2010/catalog">
<title>Store</title>
<entry><title>Bought</title><id>a</id>
 <link rel="http://opds-spec.org/acquisition/buy" type="text/html" href="/buy/1"/>
 <link rel="alternate" type="text/html" href="/book/1"/></entry>
<entry><title>Locked</title><id>b</id>
 <link rel="http://opds-spec.org/acquisition" type="application/vnd.adobe.adept+xml" href="/acsm/2">
  <opds:indirectAcquisition type="application/epub+zip"/></link></entry>
<entry><title>Borrowed</title><id>c</id>
 <link rel="http://opds-spec.org/acquisition/borrow" type="application/atom+xml" href="/borrow/3">
  <opds:indirectAcquisition type="application/epub+zip"/></link></entry>
</feed>"""


def test_buy_borrow_and_drm_are_purchase_only():
    feed = parse_atom(PAID, "https://store.example/opds")
    offers = [offer(p) for p in feed.publications]
    assert [o.action for o in offers] == ["purchase", "purchase", "purchase"]
    assert offers[0].href == "https://store.example/book/1"  # the book's page


def test_hostile_xml_is_refused():
    bomb = b"""<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]>
<feed xmlns="http://www.w3.org/2005/Atom"><title>&b;</title></feed>"""
    with pytest.raises(ParseError):
        parse_atom(bomb, "https://x.example/")


# -- search -----------------------------------------------------------------------------


SEARCHES = [
    (SE, "austen", "https://standardebooks.org/feeds/opds/all?query=austen", "Pride and Prejudice"),
    (
        PG,
        "austen",
        "https://www.gutenberg.org/ebooks/search.opds/?query=austen",
        "Pride and Prejudice",
    ),
    (CALIBRE, "austen", "http://calibre.home.arpa:8080/opds/search/austen", "Pride and Prejudice"),
    (KAVITA, "saga", f"{KAVITA.url}/series?query=saga", "Saga, Vol. 1"),
    (
        KOMGA,
        "monstress",
        "https://komga.example.net/opds/v2/search?query=monstress",
        "Monstress, Vol. 1: Awakening",
    ),
]


@pytest.mark.parametrize(("server", "terms", "url", "first"), SEARCHES)
def test_search_on_every_server(server, terms, url, first):
    c = client(server)
    feed = c.feed(server.url)
    assert c.search_url(feed, terms) == url
    assert c.feed(url).publications[0].title == first


def test_template_expansion():
    assert expand_template("/s{?query}", "a b") == "/s?query=a%20b"
    assert expand_template("/s?q={searchTerms}&p={startPage?}", "x") == "/s?q=x"
    assert expand_template("/s/{searchTerms}", "le guin") == "/s/le%20guin"


# -- credentials, caching ---------------------------------------------------------------


def test_credentials_only_go_to_the_catalogs_own_origin():
    log: list[httpx.Request] = []
    c = client(CALIBRE, log=log)
    c.feed(CALIBRE.url)
    c.image("http://calibre.home.arpa:8080/get/cover/12/calibre")
    c.image("https://standardebooks.org/images/cover.jpg")  # another host
    with pytest.raises(OpdsError):  # another scheme and port: the mock has no such server
        c.image("https://calibre.home.arpa/get/cover/12/calibre")
    sent = [(str(r.url), "authorization" in r.headers) for r in log]
    assert sent == [
        ("http://calibre.home.arpa:8080/opds", True),
        ("http://calibre.home.arpa:8080/get/cover/12/calibre", True),
        ("https://standardebooks.org/images/cover.jpg", False),
        ("https://calibre.home.arpa/get/cover/12/calibre", False),
    ]


def test_redirect_to_another_host_drops_credentials():
    log: list[httpx.Request] = []

    def handle(request):
        log.append(request)
        if request.url.host == "a.example":
            return httpx.Response(302, headers={"Location": "https://b.example/feed"})
        return httpx.Response(200, content=PAID, headers={"Content-Type": "application/atom+xml"})

    c = OpdsClient("https://a.example/opds", "u", "p", transport=httpx.MockTransport(handle))
    c.feed("https://a.example/opds")
    assert ["authorization" in r.headers for r in log] == [True, False]


def test_feeds_are_cached_and_revalidated():
    log: list[httpx.Request] = []
    c = client(SE, log=log)
    first = c.feed(SE.url)
    assert c.feed(SE.url) is first and len(log) == 1  # from memory
    assert c.feed(SE.url, fresh=True) is first  # 304: same object
    assert log[1].headers.get("if-none-match")


def test_errors_say_what_happened():
    c = client(SE)
    with pytest.raises(OpdsError) as missing:
        c.feed("https://standardebooks.org/feeds/opds/subjects/adventure")
    assert (missing.value.kind, missing.value.status) == ("http", 404)
    with pytest.raises(OpdsError) as scheme:
        c.feed("file:///etc/passwd")
    assert scheme.value.kind == "format"


def test_plain_http_warning_is_only_for_public_hosts():
    assert not plain_http_to_public("http://calibre.home.arpa:8080/opds")
    assert not plain_http_to_public("http://192.168.1.20/opds")
    assert not plain_http_to_public("http://nas.local/opds")
    assert not plain_http_to_public("http://localhost:8083/")
    assert not plain_http_to_public("https://example.com/opds")
    assert plain_http_to_public("http://example.com/opds")
    assert plain_http_to_public("http://8.8.8.8/opds")


# -- saved catalogs ---------------------------------------------------------------------


def test_catalog_store_keeps_passwords_out_of_the_database(tmp_path):
    db = Database(tmp_path / "avid.sqlite3")
    secrets = Secrets(memory=True)
    store = CatalogStore(db, secrets)
    public = store.add("standardebooks.org/feeds/opds", version="OPDS 1.2")
    home = store.add(
        "http://calibre.home.arpa:8080/opds", "Home server", username="reader", password=PASSWORD
    )
    assert public.url == "https://standardebooks.org/feeds/opds"
    assert public.name == "standardebooks.org" and public.auth == "none"
    assert [c.name for c in store.list()] == ["standardebooks.org", "Home server"]
    assert store.password(home.id) == PASSWORD
    dump = "\n".join(db._writer.iterdump())
    assert PASSWORD not in dump

    with pytest.raises(CatalogError):
        store.add("https://standardebooks.org/feeds/opds")
    store.set_status(home.id, "locked", "The server rejected the saved password.")
    locked = store.get(home.id)
    assert locked is not None and locked.status == "locked"
    store.remove(home.id)
    assert store.password(home.id) == "" and store.get(home.id) is None


def test_normalize_url():
    assert normalize_url(" example.com ") == "https://example.com/"
    assert normalize_url("http://Host:8080/opds#x") == "http://Host:8080/opds"
    with pytest.raises(CatalogError):
        normalize_url("ftp://example.com/")
    with pytest.raises(CatalogError):
        normalize_url("")


# -- "In library" -----------------------------------------------------------------------


def test_catalog_books_already_in_a_library(tmp_path):
    db = Database(tmp_path / "avid.sqlite3")
    books.make_epub(
        tmp_path / "Books" / "pp.epub",
        "Pride and Prejudice",
        ("Jane Austen",),
        identifier="https://standardebooks.org/ebooks/jane-austen/pride-and-prejudice",
    )
    books.make_epub(
        tmp_path / "Books" / "fr.epub",
        "Frankenstein",
        ("Mary Shelley",),
        identifier="urn:uuid:11111111-2222-3333-4444-555555555555",
    )
    lib = LibraryStore(db).add(tmp_path / "Books")
    Scanner(db, CoverCache(tmp_path / "covers"), workers=1).scan(lib.id)
    index = LibraryIndex.build(db)

    se = client(SE).feed("https://standardebooks.org/feeds/opds/new-releases")
    found = {p.title: index.find(p) is not None for p in se.publications}
    assert found["Pride and Prejudice"]  # by identifier
    assert found["Frankenstein"]  # by title and author
    assert not found["The Time Machine"]

    pg = client(PG).feed("https://www.gutenberg.org/ebooks/search.opds/?sort_order=downloads")
    pg_found = {p.title: index.find(p) is not None for p in pg.publications}
    assert pg_found["Pride and Prejudice"]  # "Austen, Jane"
    assert pg_found["Frankenstein; Or, The Modern Prometheus"]  # subtitle after ';'


def test_match_normalisation():
    assert norm_identifier("urn:ISBN:978-0-441-47812-5") == "9780441478125"
    assert norm_identifier("url:https://standardebooks.org/x/") == "standardebooks.org/x"
    assert title_key("The Left Hand of Darkness", ["Le Guin, Ursula K."]) == title_key(
        "Left Hand of Darkness: A Novel", ["Ursula K. Le Guin"]
    )


def test_volumes_of_a_series_match_only_themselves(tmp_path):
    """Volumes 8–10 downloaded must not mark Volume 7 (or any other) as in the library."""
    from avid.core.db import Database
    from avid.core.libraries import LibraryStore
    from avid.core.opds.model import Publication

    db = Database(tmp_path / "avid.sqlite3")
    lib = LibraryStore(db).add(str(tmp_path), "Books")
    shelf = [
        ("The Mahabharata: Volume 8", "Bibek Debroy"),
        ("The Mahabharata: Volume 9", "Debroy, Bibek"),
        ("Dune", "Frank Herbert"),
        ("Foundation: A Novel", "Isaac Asimov"),
        ("Leviathan Wakes", "James S. A. Corey"),
    ]
    with db.write() as conn:
        for i, (title, author) in enumerate(shelf):
            conn.execute(
                "INSERT INTO books (library_id, rel_path, format, title, sort_title, authors,"
                " size, mtime, fingerprint, added_at) VALUES (?, ?, 'epub', ?, ?, ?, 1, 1, ?, 1)",
                (lib.id, f"b{i}.epub", title, title.casefold(), author, f"f{i}"),
            )
    index = LibraryIndex.build(db)

    def found(title: str, author: str) -> bool:
        return index.find(Publication(id=title, title=title, authors=[author])) is not None

    assert found("The Mahabharata: Volume 9", "Bibek Debroy")
    assert not found("The Mahabharata: Volume 7", "Bibek Debroy")
    assert not found("The Mahabharata", "Bibek Debroy")  # the collection, not a volume
    assert found("Dune: Deluxe Edition", "Frank Herbert")  # one side has no subtitle
    assert not found("Dune: Book 2", "Frank Herbert")  # a numbered subtitle is a volume
    assert found("Foundation", "Isaac Asimov")
    assert not found("Foundation: Foundation and Empire", "Isaac Asimov")
    assert found("Leviathan Wakes: The Expanse", "James S. A. Corey")
    db.close()
