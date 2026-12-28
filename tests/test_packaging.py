"""The packaging files agree with each other and with the app (M5)."""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

import pytest

from avid import __version__
from avid.app import APP_ID

ROOT = Path(__file__).resolve().parent.parent
PACKAGING = ROOT / "packaging"


def test_ids_and_files_agree():
    for suffix in (".desktop", ".metainfo.xml", ".svg"):
        assert (PACKAGING / f"{APP_ID}{suffix}").is_file(), suffix
    metainfo = (PACKAGING / f"{APP_ID}.metainfo.xml").read_text()
    assert f"<id>{APP_ID}</id>" in metainfo
    assert f'<release version="{__version__}"' in metainfo
    manifest = (PACKAGING / "flatpak" / f"{APP_ID}.yml").read_text()
    assert f"id: {APP_ID}" in manifest
    for path in re.findall(r"packaging/[\w./-]+", manifest):
        assert (ROOT / path).exists(), path
    assert (ROOT / "avid" / "assets" / "avid.svg").read_bytes() == (
        PACKAGING / f"{APP_ID}.svg"
    ).read_bytes()


def test_flatpak_deps_cover_the_runtime_dependencies():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    needed = {re.split(r"[<>=!~\[ ;]", d)[0].lower() for d in project["dependencies"]} - {"pyside6"}
    module = json.loads((PACKAGING / "flatpak" / "python3-deps.json").read_text())
    installed = set(module["build-commands"][0].split("--no-build-isolation", 1)[1].split())
    assert needed <= installed
    for source in module["sources"]:
        assert source["url"].startswith("https://files.pythonhosted.org/")
        assert re.fullmatch(r"[0-9a-f]{64}", source["sha256"])


@pytest.mark.parametrize("launcher", ["flatpak/avid.sh", "appimage/build.sh"])
def test_the_launchers_ignore_the_folder_avid_is_started_in(launcher):
    text = (PACKAGING / launcher).read_text(encoding="utf-8")
    (line,) = [line for line in text.splitlines() if line.startswith("exec ") and "avid" in line]
    assert " -P -m avid" in line
