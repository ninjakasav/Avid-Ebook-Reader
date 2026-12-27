import re
from pathlib import Path

import avid
from avid.ui import format as fmt


def test_texts():
    assert fmt.count_text(1, "book") == "1 book"
    assert fmt.count_text(1204, "book") == "1,204 books"
    assert fmt.count_text(2, "series", "series") == "2 series"
    assert [fmt.size_text(n) for n in (None, 10, 2048, 3 << 20)] == ["", "1 KB", "2 KB", "3.0 MB"]


def test_there_are_as_many_cover_palettes_as_the_index_expects():
    tokens = (Path(avid.__file__).parent / "qml" / "Avid" / "DesignTokens.qml").read_text()
    line = next(x for x in tokens.splitlines() if "coverPalette:" in x)
    assert len(re.findall(r'\["#\w+", "#\w+"\]', line)) == fmt.PALETTE_SIZE
