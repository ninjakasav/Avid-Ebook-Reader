import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


import pytest  # noqa: E402

from avid.app import prepare_web_engine  # noqa: E402

# The avid:// scheme and WebEngine set-up must precede pytest-qt's QApplication.
prepare_web_engine()


@pytest.fixture(autouse=True)
def _isolated_data(tmp_path, monkeypatch):
    """Never touch the user's real database or cover cache."""
    monkeypatch.setenv("AVID_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("AVID_CACHE_DIR", str(tmp_path / "cache"))
