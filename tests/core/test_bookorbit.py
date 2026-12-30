"""BookOrbit's highlight exchange: asking for a book's highlights and confirming them."""

import hashlib
import json

import httpx
import pytest

from avid.core.annotsync.bookorbit import (
    MAX_RESPONSE,
    BookOrbitClient,
    Confirmation,
    HighlightsError,
)

DEVICE = "0" * 32
DOC = "0123456789abcdef0123456789abcdef"
PATH = "/api/v1/koreader/plugin/annotations/exchange"


def entry(n: int, **changes) -> dict:
    """An entry as BookOrbit 3.14 sends it."""
    return {
        "serverId": n,
        "version": 1,
        "datetime": "2026-12-28 10:00:00",
        "datetimeUpdated": None,
        "drawer": "lighten",
        "color": "yellow",
        "text": f"Passage {n}",
        "note": None,
        "chapter": "One",
        "posFormat": "xpointer",
        "pos0": "/body/DocFragment[2]/body/p[1]/text().0",
        "pos1": "/body/DocFragment[2]/body/p[1]/text().9",
        "pageno": None,
        **changes,
    }


ENTRY_FIELDS = ("datetime", "datetimeUpdated", "drawer", "color", "text", "posFormat", "pos0")


def key(e: dict) -> str:
    return hashlib.md5(f"{e['datetime']}|{e['pos0']}".encode()).hexdigest()


class BookOrbit:
    """The server's side, by its rules: it repeats what a device hasn't confirmed, offers a
    new version as an edit, converts only some positions per request, and takes a highlight
    missing from a complete list for deleted."""

    def __init__(self, entries=(), *, per_request: int = 100) -> None:
        self.entries = {e["serverId"]: dict(e) for e in entries if isinstance(e, dict)}
        self.per_request = per_request
        self.requests: list[httpx.Request] = []
        self.confirmed: dict[tuple[str, int], int] = {}  # device, server id → version
        self.gone: set[int] = set()  # in the trash
        self.acked: set[tuple[str, int]] = set()  # device, server id: knows it is deleted

    def edit(self, server_id: int, **changes) -> None:
        self.entries[server_id].update(changes)
        self.entries[server_id]["version"] += 1

    def asked(self) -> list[dict]:
        """The exchanges so far, without the confirmations."""
        return [json.loads(r.content) for r in self.requests if r.url.path == PATH]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path not in (PATH, PATH + "-ack"):
            return httpx.Response(404, json={"message": "Cannot POST"})
        if request.headers.get("x-auth-user") != "reader":
            return httpx.Response(401)
        body = json.loads(request.content)
        [book] = body["books"]
        device = body["deviceId"]
        if request.url.path == PATH:
            result = self._exchange(device, book)
        else:
            result = {"acked": self._confirm(device, book)}
        result["hash"] = book["hash"]
        return httpx.Response(
            201, json={"results": [result], "unmatched": [], "positionIncompatible": []}
        )

    def _exchange(self, device: str, book: dict) -> dict:
        if book["sidecarState"] == "new":
            assert not book["keysComplete"]
            self.confirmed = {k: 0 if k[0] == device else v for k, v in self.confirmed.items()}
        assert len(book["changes"]) <= 50
        for change in book["changes"]:
            self._ingest(device, change)
        trashed = self._missing(device, book["keys"]) if book["keysComplete"] else 0
        adds, edits, deletes = [], [], []
        for n, e in self.entries.items():
            version = self.confirmed.get((device, n))
            if n in self.gone:
                if version is not None and (device, n) not in self.acked:
                    deletes.append({"serverId": n, "key": key(e), "datetime": e["datetime"]})
            elif not version:
                adds.append(e)
            elif version < e["version"]:
                keep = {k: v for k, v in e.items() if k not in ("pos0", "pos1", "posFormat")}
                edits.append({**keep, "key": key(e)})
        return {
            "bookId": 1,
            "applied": {"deviceDeleted": trashed},
            "toApply": {"add": adds[: self.per_request], "edit": edits, "delete": deletes},
            "more": len(adds) > self.per_request,
            "skippedNoPosition": 0,
        }

    def _missing(self, device: str, keys: list[dict]) -> int:
        """To the trash with all that this device confirmed and doesn't list."""
        assert all(set(k) == {"k", "dt"} and len(k["k"]) == 32 for k in keys)
        listed = {k["k"] for k in keys} | {k["dt"] for k in keys}
        missing = [
            n
            for n, e in self.entries.items()
            if self.confirmed.get((device, n)) and n not in self.gone
            if key(e) not in listed and e["datetime"] not in listed
        ]
        self.gone.update(missing)
        self.acked.update((device, n) for n in missing)
        return len(missing)

    def restore(self, server_id: int) -> None:
        """Out of the trash: offered to every device again."""
        self.gone.remove(server_id)
        self.entries[server_id]["version"] += 1
        self.acked = {k for k in self.acked if k[1] != server_id}
        self.confirmed = {k: v for k, v in self.confirmed.items() if k[1] != server_id}

    def _ingest(self, device: str, change: dict) -> None:
        """By key or by its time and place, whichever device it came from; and a highlight
        with a known time at a new place is that one, moved."""
        assert set(change) <= {*ENTRY_FIELDS, "note", "chapter", "pos1"}
        known = next((n for n, e in self.entries.items() if key(e) == key(change)), None)
        if known in self.gone:
            self.confirmed.setdefault((device, known), 1)
            return
        if known is None:
            same_second = [e for e in self.entries.values() if e["datetime"] == change["datetime"]]
            assert not same_second, "this would move another highlight"
            known = max(self.entries, default=0) + 1
            self.entries[known] = {
                **entry(known, note=None, chapter=None, pos1=None),
                **change,
            }
            self.confirmed[device, known] = 1
            return
        e = self.entries[known]
        new = {k: change.get(k) for k in ("note", "color", "drawer", "text")}
        new["chapter"] = change.get("chapter", e["chapter"])
        if any(e[k] != v for k, v in new.items()):
            in_step = self.confirmed.get((device, known)) == e["version"]
            self.edit(known, **new)
            if in_step:
                self.confirmed[device, known] = e["version"]

    def _confirm(self, device: str, book: dict) -> int:
        count = 0
        for a in book["applied"]:
            if a["version"] != self.entries[a["serverId"]]["version"]:
                continue
            count += 1
            if a["status"] == "applied":
                assert a.get("verified") is not False and "corrected" not in a
                self.confirmed[device, a["serverId"]] = a["version"]
        for d in book["deleted"]:
            assert d["serverId"] in self.gone and d["status"] == "applied"
            self.acked.add((device, d["serverId"]))
        return count


def client(handler, server="https://books.test/api/v1/koreader/", user="reader"):
    return BookOrbitClient(server, user, "key", transport=httpx.MockTransport(handler))


def test_it_asks_without_being_able_to_delete_anything():
    server = BookOrbit([entry(1, note="Mine")])
    with client(server) as c:
        offer = c.exchange(DEVICE, DOC, [], new=True)
        [highlight] = offer.highlights
        assert (highlight.text, highlight.note, highlight.color) == ("Passage 1", "Mine", "yellow")
        assert highlight.start.endswith(".0") and highlight.end.endswith(".9")
        assert highlight.datetime == "2026-12-28 10:00:00"
        assert (offer.unplaced, offer.more) == (0, False)
        c.exchange(DEVICE, DOC, [])
    first, second = server.asked()
    assert first["books"] == [
        {"hash": DOC, "keys": [], "keysComplete": False, "sidecarState": "new", "changes": []}
    ]
    assert second["books"][0]["sidecarState"] == "known"
    assert second["books"][0]["keysComplete"] is False
    assert first["deviceId"] == DEVICE and len(first["pluginVersion"]) <= 20


def test_what_is_confirmed_is_not_offered_again():
    server = BookOrbit([entry(1), entry(2)])
    with client(server) as c:
        c.exchange(DEVICE, DOC, [], new=True)
        c.confirm(
            DEVICE,
            DOC,
            [
                Confirmation(1, 1, applied=True, verified=True, start="a", end="b"),
                Confirmation(2, 1, applied=False, verified=False, start="a", end="b"),
            ],
        )
        assert [h.server_id for h in c.exchange(DEVICE, DOC, []).highlights] == [2]
        server.edit(1, note="Changed")
        edited = {h.server_id: h for h in c.exchange(DEVICE, DOC, []).highlights}[1]
    assert (edited.version, edited.note, edited.start) == (2, "Changed", "")


def test_many_confirmations_go_in_parts():
    server = BookOrbit([entry(n) for n in range(1, 251)])
    with client(server) as c:
        every = [Confirmation(n, 1, True, True, "a", "b") for n in range(1, 251)]
        c.confirm(DEVICE, DOC, every)
    assert [len(json.loads(r.content)["books"][0]["applied"]) for r in server.requests] == [200, 50]


def answering(status=201, **json_or_content):
    return lambda _request: httpx.Response(status, **json_or_content)


@pytest.mark.parametrize(
    ("handler", "kind"),
    [
        (answering(401), "auth"),
        (answering(403), "auth"),
        (answering(404), "unsupported"),
        (answering(500), "server"),
        (answering(302, headers={"location": "https://elsewhere.test/"}), "server"),
        (answering(200, text="<html>"), "server"),
        (answering(200, json=[1]), "server"),
        (answering(200, json={}), "server"),
        (answering(200, json={"results": None, "unmatched": 3}), "server"),
        (answering(200, json={"results": [], "unmatched": [DOC]}), "unmatched"),
        (answering(200, json={"results": [], "positionIncompatible": [DOC]}), "different"),
        (answering(200, content=b" " * (MAX_RESPONSE + 1)), "server"),
    ],
)
def test_what_can_go_wrong(handler, kind):
    with client(handler) as c, pytest.raises(HighlightsError) as error:
        c.exchange(DEVICE, DOC, [], new=True)
    assert error.value.kind == kind


def test_no_connection_and_plain_http():
    def down(_request):
        raise httpx.ConnectError("no route")

    with client(down) as c, pytest.raises(HighlightsError) as error:
        c.exchange(DEVICE, DOC, [], new=True)
    assert error.value.kind == "network"
    with pytest.raises(HighlightsError) as error:
        client(down, server="http://books.example.com")
    assert error.value.kind == "insecure"


def test_entries_it_cannot_read_are_left_out():
    odd = [None, "x", {}, entry(1, serverId="1"), entry(True), entry(2, posFormat="pdf")]
    odd.append(entry(3, note=5, color=None, pos1=None))
    result = {"hash": DOC, "toApply": {"add": odd, "edit": 7}, "more": "yes"}
    with client(answering(200, json={"results": [result]})) as c:
        [highlight] = c.exchange(DEVICE, DOC, [], new=True).highlights
    assert (highlight.server_id, highlight.note, highlight.color, highlight.end) == (3, "", "", "")


def test_only_a_complete_list_deletes():
    server = BookOrbit([entry(1), entry(2, datetime="2026-12-28 10:00:01")])
    with client(server) as c:
        offered = c.exchange(DEVICE, DOC, [], new=True).highlights
        c.confirm(
            DEVICE,
            DOC,
            [Confirmation(h.server_id, 1, True, True, h.start, h.end) for h in offered],
        )
        with pytest.raises(ValueError):
            c.exchange(DEVICE, DOC, [], new=True, keep=[])
        with pytest.raises(ValueError):
            c.exchange(DEVICE, DOC, [], keep=[("0" * 32, "")] * 5001)
        offer = c.exchange(DEVICE, DOC, [], keep=[(key(server.entries[1]), "2026-12-28 10:00:00")])
    assert offer.trashed == 1 and server.gone == {2}
