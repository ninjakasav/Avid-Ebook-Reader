"""KOReader sync: the book hash and the sync server client (M6)."""

import hashlib
import json

import httpx
import pytest

from avid.core import kosync
from avid.core.kosync import KosyncClient, KosyncError


def expected_md5(data: bytes) -> str:
    # KOReader's util.partialMD5, written out: samples at 0, then 1024 << 2i.
    digest = hashlib.md5()
    for offset in (0, *(1024 << (2 * i) for i in range(11))):
        sample = data[offset : offset + 1024]
        if not sample:
            break
        digest.update(sample)
    return digest.hexdigest()


@pytest.mark.parametrize("size", [0, 10, 1024, 1025, 5000, 70_000, 3_000_000])
def test_partial_md5_samples_like_koreader(tmp_path, size):
    data = bytes((i * 7 + i // 1024) % 251 for i in range(size))
    path = tmp_path / "book.epub"
    path.write_bytes(data)
    assert kosync.partial_md5(path) == expected_md5(data)


def test_partial_md5_reads_only_the_samples(tmp_path):
    path = tmp_path / "book.epub"
    data = bytearray(b"a" * 200_000)
    path.write_bytes(bytes(data))
    before = kosync.partial_md5(path)
    data[3000] = ord("b")  # between the samples at 1 KB (to 2 KB) and 4 KB
    path.write_bytes(bytes(data))
    assert kosync.partial_md5(path) == before
    data[4100] = ord("b")  # inside the 4 KB sample
    path.write_bytes(bytes(data))
    assert kosync.partial_md5(path) != before


def test_password_key_is_md5():
    assert kosync.password_key("secret") == "5ebe2294ecd0e0f08eab7690d2a6ee69"


class Server:
    """A koreader-sync-server double: users, progress and the request log."""

    def __init__(self) -> None:
        self.users: dict[str, str] = {}
        self.progress: dict[tuple[str, str], dict] = {}
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if path == "/users/create" and request.method == "POST":
            body = json.loads(request.content)
            if body["username"] in self.users:
                return httpx.Response(402, json={"code": 2002, "message": "taken"})
            self.users[body["username"]] = body["password"]
            return httpx.Response(201, json={"username": body["username"]})
        user = request.headers.get("x-auth-user", "")
        if self.users.get(user) != request.headers.get("x-auth-key") or not user:
            return httpx.Response(401, json={"code": 2001, "message": "Unauthorized"})
        if path == "/users/auth":
            return httpx.Response(200, json={"authorized": "OK"})
        if path == "/syncs/progress" and request.method == "PUT":
            body = json.loads(request.content)
            self.progress[(user, body["document"])] = {**body, "timestamp": 1_700_000_000}
            return httpx.Response(200, json={"document": body["document"], "timestamp": 1})
        if path.startswith("/syncs/progress/"):
            return httpx.Response(200, json=self.progress.get((user, path.rsplit("/", 1)[1]), {}))
        return httpx.Response(404)


def client(server: Server, user="reader", password="secret", url="https://sync.test"):
    return KosyncClient(
        url, user, kosync.password_key(password), transport=httpx.MockTransport(server)
    )


def test_register_sign_in_push_and_pull():
    server = Server()
    key = kosync.password_key("secret")
    with client(server) as c:
        c.register(key)
        c.authorize()
        assert c.get_progress("abc") is None
        c.update_progress("abc", "/body/DocFragment[3]/body/p/text().4", 0.4567891, "Desk", "D1")
        got = c.get_progress("abc")
    assert got is not None
    assert got.progress == "/body/DocFragment[3]/body/p/text().4"
    assert (got.percentage, got.device, got.device_id) == (0.4568, "Desk", "D1")
    assert got.timestamp == 1_700_000_000
    sent = server.requests[-2]
    assert sent.headers["accept"] == kosync.ACCEPT
    assert sent.headers["x-auth-key"] == key
    assert server.users["reader"] == key  # never the password itself


def test_errors_say_what_went_wrong():
    server = Server()
    with client(server) as c:
        c.register(kosync.password_key("secret"))
        with pytest.raises(KosyncError) as taken:
            c.register(kosync.password_key("secret"))
    assert taken.value.kind == "exists"
    with client(server, password="wrong") as c, pytest.raises(KosyncError) as wrong:
        c.authorize()
    assert wrong.value.kind == "auth"

    def offline(request):
        raise httpx.ConnectError("refused", request=request)

    c = KosyncClient("https://sync.test", "u", "k", transport=httpx.MockTransport(offline))
    with pytest.raises(KosyncError) as net:
        c.authorize()
    assert net.value.kind == "network"


def test_plain_http_only_on_the_local_network():
    with pytest.raises(KosyncError) as insecure:
        KosyncClient("http://sync.example.com", "u", "k")
    assert insecure.value.kind == "insecure"
    KosyncClient("http://192.168.1.20:7200", "u", "k").close()
    assert kosync.normalize_server("sync.koreader.rocks/") == "https://sync.koreader.rocks"


def test_odd_progress_records_are_ignored_or_clamped():
    assert kosync.Progress.from_json({}) is None
    assert kosync.Progress.from_json({"document": "d", "percentage": "x"}) is None
    p = kosync.Progress.from_json({"document": "d", "percentage": 7, "progress": None})
    assert p is not None and p.percentage == 1.0 and p.progress == ""
