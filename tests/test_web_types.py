"""The reader page's own modules pass TypeScript's checks: no misspelt or unimported names,
no wrong arguments. Skipped without Deno, whose checker this uses."""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "avid" / "web"
PLACE = re.compile(r"at file://\S*/avid/web/([\w-]+\.js):\d+")  # not foliate-js/ below it


def problems(web: Path) -> list[str]:
    result = subprocess.run(
        [
            *("deno", "check", "--no-remote", "--no-npm", "--no-lock"),
            *("--config", str(ROOT / "tools" / "web-check.json"), str(web / "reader.js")),
        ],
        capture_output=True,
        text=True,
        check=False,
        env=os.environ | {"NO_COLOR": "1"},
    )
    assert "Check" in result.stderr, result.stderr  # it ran
    return [e for e in re.split(r"\n\n+", result.stderr) if PLACE.search(e)]


@pytest.mark.skipif(not shutil.which("deno"), reason="deno not installed")
def test_the_page_s_modules_type_check(tmp_path):
    assert problems(WEB) == []

    # The check does notice a name that was never imported.
    broken = tmp_path / "avid" / "web"
    shutil.copytree(WEB, broken)
    moves = broken / "moves.js"
    moves.write_text(moves.read_text().replace("import { $, sleep, state }", "import { $, state }"))
    assert any("sleep" in p for p in problems(broken))
