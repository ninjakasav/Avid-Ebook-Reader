import subprocess
import sys

import pytest

from avid.core import net
from avid.core.kosync import KosyncClient, KosyncError
from avid.core.notesync import NoteSyncError, create


@pytest.mark.parametrize("server", ["http://example.com", "HTTP://example.com"])
def test_credentials_never_go_to_a_public_host_over_plain_http(server):
    with pytest.raises(KosyncError) as kosync:
        KosyncClient(server, "reader", "key")
    with pytest.raises(NoteSyncError) as notes:
        create("blinko", server, "token")
    assert kosync.value.kind == notes.value.kind == "insecure"


def test_addresses_are_cleaned():
    assert net.normalize_server(" sync.example.com/ ") == "https://sync.example.com"
    assert net.normalize_server("http://nas.local:81") == "http://nas.local:81"
    assert net.normalize_server("  ") == ""


def test_urls_are_logged_without_their_query():
    assert net.loggable("https://x.test/opds?apikey=1") == "x.test/opds?…"


def test_the_core_does_not_import_qt():
    code = (
        "import pkgutil, importlib, sys, avid.core as c\n"
        "for m in pkgutil.walk_packages(c.__path__, 'avid.core.'):\n"
        "    importlib.import_module(m.name)\n"
        "sys.exit(any(n.startswith(('PySide6', 'avid.ui')) for n in sys.modules))"
    )
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0
