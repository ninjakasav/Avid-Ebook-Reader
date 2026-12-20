from PySide6.QtCore import QSize
from PySide6.QtGui import QColor

from avid.app import ICONS_DIR
from avid.ui.icon_provider import IconProvider


def _opaque_colors(image):
    colors = set()
    for y in range(image.height()):
        for x in range(image.width()):
            c = image.pixelColor(x, y)
            if c.alpha() == 255:
                colors.add(c.name())
    return colors


def test_every_icon_renders(qapp):
    provider = IconProvider(ICONS_DIR)
    for svg in ICONS_DIR.glob("*.svg"):
        image = provider.requestImage(f"{svg.stem}/d9a03c", QSize(), QSize(32, 32))
        assert image.size() == QSize(32, 32), svg.name
        assert _opaque_colors(image) == {"#d9a03c"}, svg.name


def test_default_size_is_the_svg_size(qapp):
    image = IconProvider(ICONS_DIR).render("plus", QColor("#ffffff"), QSize())
    assert image.size() == QSize(16, 16)


def test_unknown_or_unsafe_names_give_a_blank_image(qapp):
    provider = IconProvider(ICONS_DIR)
    for name in ("nope", "../../etc/passwd", "PLUS"):
        image = provider.requestImage(f"{name}/ffffff", QSize(), QSize(16, 16))
        assert image.size() == QSize(16, 16)
        assert _opaque_colors(image) == set()
