import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
QMLLINT = Path(sys.executable).parent / "pyside6-qmllint"


@pytest.mark.skipif(
    not QMLLINT.exists() and not shutil.which("pyside6-qmllint"),
    reason="pyside6-qmllint not installed",
)
def test_qml_module_lints_clean():
    module = ROOT / "avid" / "qml" / "Avid"
    result = subprocess.run(
        [
            str(QMLLINT),
            "-I",
            str(ROOT / "avid" / "qml"),
            "-i",
            str(module / "qmldir"),
            *sorted(str(p) for p in module.glob("*.qml")),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
