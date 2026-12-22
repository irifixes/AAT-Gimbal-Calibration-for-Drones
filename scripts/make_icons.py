# SPDX-License-Identifier: GPL-3.0-or-later
"""Builds the app icons from assets/icon-artwork.png, and the small glyphs.

Up to 48 pixels the lettering in the artwork cannot be read, so those sizes
show a close-up of its gimbal instead. Needs PySide6 and Pillow.
"""
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image, ImageDraw, ImageEnhance
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen

ASSETS = Path(__file__).resolve().parents[1] / "assets"
CLOSE_UP = (396, 388, 852, 844)  # the gimbal, in artwork pixels
SMALL = 48


def close_up(art: Image.Image) -> Image.Image:
    side = 1024
    picture = art.convert("RGB").crop(CLOSE_UP).resize((side, side), Image.LANCZOS)
    picture = ImageEnhance.Brightness(picture).enhance(1.35)
    box, radius = (24, 24, side - 24, side - 24), 220
    mask = Image.new("L", (side, side), 0)
    ImageDraw.Draw(mask).rounded_rectangle(box, radius, fill=255)
    icon = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    icon.paste(picture, (0, 0), mask)
    ImageDraw.Draw(icon).rounded_rectangle(box, radius, outline=(20, 160, 255, 255), width=54)
    return icon


def padded(art: Image.Image, share: float) -> Image.Image:
    """Mac icons leave a margin, so that they match their neighbors."""
    side = round(art.width / share)
    icon = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    icon.paste(art, ((side - art.width) // 2,) * 2)
    return icon


def sizes(large: Image.Image, small: Image.Image, wanted: tuple[int, ...],
          up_to: int = SMALL) -> list[Image.Image]:
    return [(small if s <= up_to else large).resize((s, s), Image.LANCZOS) for s in wanted]


def glyph(name: str, points: list[tuple[int, int]], colour: str) -> None:
    image = QImage(48, 48, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(colour), 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                  Qt.PenJoinStyle.RoundJoin))
    p.drawPolyline([QPointF(x, y) for x, y in points])
    p.end()
    image.save(str(ASSETS / name))


if __name__ == "__main__":
    app = QGuiApplication([])
    glyph("check.png", [(12, 25), (21, 34), (37, 15)], "#ffffff")
    glyph("chevron.png", [(9, 17), (24, 32), (39, 17)], "#9aa7b3")
    art = Image.open(ASSETS / "icon-artwork.png").convert("RGBA")
    small = close_up(art)
    art.resize((512, 512), Image.LANCZOS).save(ASSETS / "icon.png")
    small.resize((SMALL, SMALL), Image.LANCZOS).save(ASSETS / "icon-small.png")
    windows = sizes(art, small, (256, 128, 64, 48, 32, 24, 16))
    windows[0].save(ASSETS / "icon.ico", sizes=[i.size for i in windows], append_images=windows[1:])
    mac = sizes(padded(art, 0.9), padded(small, 0.9), (1024, 512, 256, 128, 64, 32, 16),
                up_to=64)  # on a Mac's screen, 64 pixels are shown 32 points wide
    mac[0].save(ASSETS / "icon.icns", append_images=mac[1:])
