import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


import keyring  # noqa: E402
import pytest  # noqa: E402
from keyring.backend import KeyringBackend  # noqa: E402

from avid.app import prepare_web_engine  # noqa: E402

# The avid:// scheme and WebEngine set-up must precede pytest-qt's QApplication.
prepare_web_engine()


class NoKeyring(KeyringBackend):
    """In place of the user's keyring, which a test once overwrote their password in. Not
    a KeyringError, which the app would take for a locked keyring and pass over."""

    priority = 1  # type: ignore

    def get_password(self, service, username):
        raise AssertionError("a test reached for the real keyring")

    def set_password(self, service, username, password):
        raise AssertionError("a test reached for the real keyring")

    def delete_password(self, service, username):
        raise AssertionError("a test reached for the real keyring")


keyring.set_keyring(NoKeyring())


@pytest.fixture(autouse=True)
def _isolated_data(tmp_path, monkeypatch):
    """Never touch the user's real database, cover cache or passwords."""
    monkeypatch.setenv("AVID_KEYRING", "memory")
    monkeypatch.setenv("AVID_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("AVID_CACHE_DIR", str(tmp_path / "cache"))
