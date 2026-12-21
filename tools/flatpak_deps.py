"""Write packaging/flatpak/python3-deps.json: the Python packages Avid needs beyond
the PySide6 BaseApp, at the versions installed in this venv (the tested ones).

Each package is a wheel from PyPI with its sha256, so flatpak-builder can fetch and
check it and the build itself runs offline. Pure-Python wheels serve every arch;
compiled ones (Pillow, cryptography, cffi, watchdog's none) get an x86_64 and an
aarch64 wheel for the runtime's Python (cp313). Run it after changing dependencies:

    .venv/bin/python tools/flatpak_deps.py
"""

from __future__ import annotations

import json
import re
import sys
import urllib.request
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path

ROOTS = ["Pillow", "watchdog", "httpx", "defusedxml", "keyring"]
PROVIDED = {"pyside6", "shiboken6", "pyside6-essentials", "pyside6-addons"}  # the BaseApp
PYTHON = "cp313"
ARCHES = {"x86_64": "x86_64", "aarch64": "aarch64"}
OUT = Path(__file__).resolve().parent.parent / "packaging" / "flatpak" / "python3-deps.json"


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def skip(requirement: str) -> bool:
    """Requirements that don't apply on Linux with Python 3.13, or are extras."""
    if ";" not in requirement:
        return False
    marker = requirement.split(";", 1)[1]
    return (
        "extra ==" in marker
        or 'sys_platform == "win32"' in marker
        or 'platform_system == "Windows"' in marker
        or "darwin" in marker.lower()
        or re.search(r'python_version\s*<\s*"3\.(1[0-2]|[0-9])"', marker) is not None
    )


def tree() -> dict[str, str]:
    found: dict[str, str] = {}

    def walk(name: str) -> None:
        try:
            dist = distribution(name)
        except PackageNotFoundError:
            sys.exit(f"{name} is not installed in this venv")
        key = norm(dist.metadata["Name"])
        if key in found or key in PROVIDED:
            return
        found[key] = dist.version
        for requirement in dist.requires or []:
            if not skip(requirement):
                walk(re.split(r"[ ;<>=!~\[(]", requirement.strip())[0])

    for root in ROOTS:
        walk(root)
    return found


def wheels(name: str, version: str) -> list[dict]:
    with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=30) as r:
        files = json.load(r)["urls"]
    pure = [f for f in files if f["filename"].endswith("-none-any.whl")]
    if pure:
        return [{"type": "file", "url": pure[0]["url"], "sha256": pure[0]["digests"]["sha256"]}]
    out = []
    for arch, tag in ARCHES.items():
        candidates = [
            f
            for f in files
            if f["filename"].endswith(".whl")
            and "manylinux" in f["filename"]
            and tag in f["filename"]
            and any(t in f["filename"] for t in (f"-{PYTHON}-", "-abi3-", "-py3-none-"))
        ]
        if not candidates:
            sys.exit(f"no {arch} wheel for {name} {version}")
        # Prefer the oldest manylinux tag that fits: it needs the least from the runtime.
        best = sorted(candidates, key=lambda f: f["filename"])[0]
        out.append(
            {
                "type": "file",
                "url": best["url"],
                "sha256": best["digests"]["sha256"],
                "only-arches": [arch],
            }
        )
    return out


def main() -> None:
    packages = tree()
    sources = []
    for name, version in sorted(packages.items()):
        sources += wheels(name, version)
        print(f"{name} {version}")
    names = " ".join(sorted(packages))
    module = {
        "name": "python3-deps",
        "buildsystem": "simple",
        "build-commands": [
            "pip3 install --verbose --exists-action=i --no-index --find-links=file://${PWD}"
            f" --prefix=${{FLATPAK_DEST}} --no-build-isolation {names}"
        ],
        "sources": sources,
    }
    OUT.write_text(json.dumps(module, indent=4) + "\n")
    print(f"wrote {OUT.relative_to(Path.cwd()) if OUT.is_relative_to(Path.cwd()) else OUT}")


if __name__ == "__main__":
    main()
