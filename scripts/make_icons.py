# SPDX-License-Identifier: GPL-3.0-or-later
"""Draws the app icon and the small interface glyphs in assets/.

Needs PySide6 and Pillow. Run it only when the design changes.
"""
import io
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PySide6.QtCore import QBuffer, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen

SIZE = 1024
ASSETS = Path(__file__).resolve().parents[1] / "assets"


def draw() -> Image.Image:
    image = QImage(SIZE, SIZE, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#18222e"))
    p.drawRoundedRect(QRectF(72, 72, 880, 880), 200, 200)
    centre = QPointF(512, 548)
    # Yoke: mount post and the arm around the camera
    light = QPen(QColor("#e8edf1"), 58, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    p.setPen(light)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawLine(QPointF(512, 186), QPointF(512, 262))
    p.drawArc(QRectF(226, 262, 572, 572), 0, 180 * 16)
    # Camera
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#3d7eff"))
    p.drawEllipse(centre, 196, 196)
    p.setBrush(QColor("#0c1013"))
    p.drawEllipse(centre, 116, 116)
    p.setBrush(QColor("#86b7ff"))
    p.drawEllipse(QPointF(472, 508), 32, 32)
    # Level marks below it
    p.setPen(QPen(QColor("#5fd693"), 40, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawLine(QPointF(352, 840), QPointF(672, 840))
    p.end()
    buffer = QBuffer()
    buffer.open(QBuffer.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return Image.open(io.BytesIO(bytes(buffer.data())))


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
    icon = draw()
    glyph("check.png", [(12, 25), (21, 34), (37, 15)], "#ffffff")
    glyph("chevron.png", [(9, 17), (24, 32), (39, 17)], "#9aa7b3")
    icon.resize((512, 512), Image.LANCZOS).save(ASSETS / "icon.png")
    icon.save(ASSETS / "icon.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
    icon.save(ASSETS / "icon.icns")
