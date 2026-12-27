"""The formats Avid reads are also named in texts, which can't be derived from the table."""

from pathlib import Path

import pytest

from avid.core.formats import FORMATS

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    "file",
    [
        "README.md",
        "packaging/io.github.ninjakasav.Avid.metainfo.xml",
        "avid/qml/Avid/EmptyLibrary.qml",
        "avid/qml/Avid/LibraryPlaceholder.qml",
    ],
)
def test_the_text_names_every_format(file):
    text = (ROOT / file).read_text(encoding="utf-8")
    assert [f.label for f in FORMATS if f.label not in text] == []
