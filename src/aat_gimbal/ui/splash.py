# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AAT All About Tech
"""The opening animation.

Layers cut from the opening artwork (scripts/make_splash.py) are assembled and
lit on the fly. ``Scene.paint`` draws any moment on its own, so the same code
serves the window, the tests and a preview video.
"""
from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFont, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPen, QRadialGradient)
from PySide6.QtWidgets import QWidget

DURATION = 18.0
W, H = 1536, 1024
MAX_WIDTH = 1280  # larger windows are scaled up, which keeps the motion smooth

LAYERS = {  # top-left corner of each layer, printed by scripts/make_splash.py
    "gimbal": (408, 180), "drone_left": (0, 164), "drone_right": (858, 172), "logo": (480, 0),
    "title": (265, 468), "panel": (394, 676),
    **{f"icon{i}": (x, 764) for i, x in enumerate((213, 392, 594, 780, 964, 1165))},
}
STAGES = ("Initializing calibration engine…", "Loading supported drone models…", "Preparing USB connection…",
          "Setting up calibration steps…", "Starting live status and logs…", "Getting everything ready…")
BAR_START, BAR_END = 3.6, 16.6
WAVE = [(0, 888), (60, 893), (130, 910), (230, 955), (330, 970), (500, 979), (768, 985), (1036, 979),
        (1206, 970), (1306, 955), (1406, 910), (1476, 892), (1536, 890)]
LEDS = {"drone_left": ((160, 268), (534, 295)), "drone_right": ((967, 273), (1271, 245))}
ROTORS = {"drone_left": ((158, 206, 142, 17, -6), (523, 246, 102, 13, 5)),
          "drone_right": ((967, 244, 82, 11, -5), (1262, 206, 110, 14, 6))}
PLUS = QPainter.CompositionMode.CompositionMode_Plus
OVER = QPainter.CompositionMode.CompositionMode_SourceOver


def ramp(t: float, start: float, length: float) -> float:
    """0 before ``start``, 1 after ``length`` seconds, eased out in between."""
    x = min(1.0, max(0.0, (t - start) / length))
    return 1 - (1 - x) ** 3


def bar_progress(t: float) -> float:
    x = min(1.0, max(0.0, (t - BAR_START) / (BAR_END - BAR_START)))
    # Speeds up and slows down a little, but always moves forward
    return x + 0.022 * math.sin(x * math.pi * 6) * (1 - x)


class Scene:
    def __init__(self, folder: Path, size: QSize, version: str) -> None:
        self.size, self.scale = size, size.width() / W
        self.version = version
        self.notice = ""  # replaces the loading text, for example when a drone is found
        self._layers = {}
        for name in ("background", *LAYERS):
            path = folder / f"{name}{'.jpg' if name == 'background' else '.png'}"
            image = QImage(str(path))
            if image.isNull():
                raise FileNotFoundError(path)
            image = image.scaled(max(1, round(image.width() * self.scale)), max(1, round(image.height() * self.scale)),
                                 Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self._layers[name] = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        self._shine = {name: self._bright_parts(self._layers[name]) for name in ("logo", "title")}
        self._wave = QPainterPath(QPointF(*WAVE[0]))
        for (x0, y0), (x1, y1) in zip(WAVE, WAVE[1:]):
            middle = (x0 + x1) / 2
            self._wave.cubicTo(middle, y0, middle, y1, x1, y1)

    @staticmethod
    def _bright_parts(image: QImage) -> QImage:
        """White, as opaque as the layer is bright. Used to light up lettering."""
        mask = QImage(image.size(), QImage.Format.Format_ARGB32)
        mask.fill(Qt.GlobalColor.white)
        flat = QImage(image.size(), QImage.Format.Format_RGB32)
        flat.fill(Qt.GlobalColor.black)
        p = QPainter(flat)
        p.drawImage(0, 0, image)
        p.end()
        mask.setAlphaChannel(flat.convertToFormat(QImage.Format.Format_Grayscale8))
        return mask.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)

    # -- one moment --------------------------------------------------------

    def paint(self, p: QPainter, t: float) -> None:
        """Draw the moment ``t`` seconds in, filling ``self.size``."""
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
                         | QPainter.RenderHint.TextAntialiasing)
        p.fillRect(0, 0, self.size.width(), self.size.height(), QColor("#01060f"))
        p.setOpacity(ramp(t, 0, 1.4))
        p.drawImage(0, 0, self._layers["background"])
        p.setOpacity(1)
        p.save()
        p.scale(self.scale, self.scale)  # from here on in artwork coordinates
        self._waves(p, t)
        self._gimbal(p, t)
        self._drone(p, t, "drone_left", -1)
        self._drone(p, t, "drone_right", 1)
        self._logo(p, t)
        self._title(p, t)
        self._panel(p, t)
        self._icons(p, t)
        fade = ramp(t, DURATION - 0.7, 0.7)
        if fade:
            p.setOpacity(1)
            p.fillRect(QRectF(0, 0, W, H), QColor(1, 6, 15, int(255 * fade)))
        p.restore()

    def _layer(self, p: QPainter, name: str, opacity: float, dx: float = 0, dy: float = 0, zoom: float = 1) -> None:
        if opacity <= 0:
            return
        x, y = LAYERS[name]
        image = self._layers[name]
        w, h = image.width() / self.scale, image.height() / self.scale
        p.setOpacity(opacity)
        p.drawImage(QRectF(x + dx - w * (zoom - 1) / 2, y + dy - h * (zoom - 1) / 2, w * zoom, h * zoom), image)
        p.setOpacity(1)

    @staticmethod
    def _glow(p: QPainter, x: float, y: float, radius: float, colour: QColor, strength: float) -> None:
        if strength <= 0:
            return
        gradient = QRadialGradient(x, y, radius)
        inner, outer = QColor(colour), QColor(colour)
        inner.setAlphaF(min(1.0, strength))
        outer.setAlphaF(0)
        gradient.setColorAt(0, inner)
        gradient.setColorAt(1, outer)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(gradient)
        p.drawEllipse(QPointF(x, y), radius, radius)

    def _waves(self, p: QPainter, t: float) -> None:
        shown = ramp(t, 0.8, 1.5)
        p.setCompositionMode(PLUS)
        for i in range(5):  # pulses of light running along the waves
            at = (t * 0.11 + i / 5) % 1
            edge = min(1, at * 8, (1 - at) * 8)
            for k in range(16):
                point = self._wave.pointAtPercent(max(0.0, at - k * 0.0035))
                self._glow(p, point.x(), point.y(), 12 - k * 0.55, QColor("#8fd6ff"), shown * edge * 0.55 * (1 - k / 16))
        for i in range(26):  # dust drifting upwards in the light
            seed = math.sin(i * 12.9898) * 43758.5453
            r1, r2 = seed % 1, (seed * 7.13) % 1
            life = (t * (0.05 + 0.05 * r2) + r1) % 1
            x = 80 + (r2 * 1376 + 22 * math.sin(t * 0.6 + i)) % 1376
            self._glow(p, x, 960 - life * 700, 3 + 4 * r1, QColor("#7fd0ff"), shown * 0.55 * math.sin(life * math.pi))
        p.setCompositionMode(OVER)

    def _gimbal(self, p: QPainter, t: float) -> None:
        shown = ramp(t, 2.0, 1.4)
        self._layer(p, "gimbal", shown, dy=14 * (1 - shown), zoom=0.94 + 0.06 * shown)
        if shown < 1:
            return
        light = ramp(t, 3.3, 0.8)
        p.setCompositionMode(PLUS)
        p.setBrush(Qt.BrushStyle.NoBrush)
        # Lights circling the platform
        ring = QRectF(503, 384, 500, 104)
        for i in range(3):
            for k in range(8):
                angle = (-t * 55 + i * 120 + k * 5) % 360
                front = 0.35 + 0.65 * (angle > 180)  # dimmer where the ring passes behind
                p.setPen(QPen(QColor(110, 205, 255, int(200 * light * front * (1 - k / 8))), 5 - k * 0.45,
                              Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawArc(ring, int(angle * 16), 5 * 16)
        # Scan line sweeping between the brackets
        phase = (t - 3.3) * 0.42 % 2
        down = phase < 1
        y = 328 + 142 * (0.5 - 0.5 * math.cos(math.pi * (phase if down else 2 - phase)))
        trail = QLinearGradient(0, y - 34 if down else y + 34, 0, y)
        trail.setColorAt(0, QColor(40, 150, 255, 0))
        trail.setColorAt(1, QColor(60, 170, 255, int(95 * light)))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(trail)
        p.setClipRect(QRectF(608, 326, 292, 147))
        p.drawRect(QRectF(608, y - 34 if down else y, 292, 34))
        p.setClipping(False)
        line = QLinearGradient(608, 0, 900, 0)
        for stop, alpha in ((0, 0), (0.15, 230), (0.85, 230), (1, 0)):
            line.setColorAt(stop, QColor(150, 225, 255, int(alpha * light)))
        p.setBrush(line)
        p.drawRect(QRectF(608, y - 1, 292, 2.4))
        # Brackets and lens breathing
        pulse = 0.5 + 0.5 * math.sin(t * 3)
        for cx in (606, 901):
            for cy in (324, 473):
                self._glow(p, cx, cy, 34, QColor("#3aa8ff"), light * 0.5 * pulse)
        self._glow(p, 806, 416, 44, QColor("#2f8dff"), light * (0.25 + 0.3 * pulse))
        p.setCompositionMode(OVER)

    def _drone(self, p: QPainter, t: float, name: str, side: int) -> None:
        start = 1.0 if side < 0 else 1.35
        shown = ramp(t, start, 2.0)
        if shown <= 0:
            return
        hover = min(1.0, max(0.0, (t - start - 1) / 1.5))
        phase = 0 if side < 0 else 2.1
        dx = side * 190 * (1 - shown) + hover * 4 * math.sin(t * 0.9 + phase)
        dy = -50 * (1 - shown) + hover * 7 * math.sin(t * 1.7 + phase)
        self._layer(p, name, min(1.0, shown * 1.15), dx, dy)
        p.save()
        p.translate(dx, dy)
        p.setCompositionMode(PLUS)
        for i, (x, y, rx, ry, tilt) in enumerate(ROTORS[name]):  # spinning blades catching the light
            p.save()
            p.translate(x, y)
            p.rotate(tilt)
            p.scale(1, ry / rx)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(120, 170, 220, int(20 * shown)))
            p.drawEllipse(QPointF(0, 0), rx, rx)
            for blade in range(2):
                p.setBrush(QColor(190, 220, 255, int(34 * shown)))
                p.drawPie(QRectF(-rx, -rx, 2 * rx, 2 * rx), int((t * 820 + i * 70 + blade * 180) % 360 * 16), 34 * 16)
            p.restore()
        blink = 0.35 + 0.65 * max(0.0, math.sin(t * 4.2 + phase)) ** 2
        for x, y in LEDS[name]:
            self._glow(p, x, y, 46, QColor("#2dff4a"), shown * 0.75 * blink)
        p.restore()

    def _shine_over(self, p: QPainter, name: str, at: float, strength: float) -> None:
        """A band of light at ``at`` (0 to 1) across the lettering of a layer."""
        if not 0 < at < 1:
            return
        mask = self._shine[name]
        width, height = mask.width(), mask.height()
        band = QImage(mask.size(), QImage.Format.Format_ARGB32_Premultiplied)
        band.fill(Qt.GlobalColor.transparent)
        q = QPainter(band)
        center, half = (at * 1.4 - 0.2) * width, height * 0.45
        gradient = QLinearGradient(center - half, 0, center + half, height * 0.35)
        gradient.setColorAt(0, QColor(150, 220, 255, 0))
        gradient.setColorAt(0.5, QColor(215, 240, 255, int(255 * strength)))
        gradient.setColorAt(1, QColor(150, 220, 255, 0))
        q.fillRect(band.rect(), gradient)
        q.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        q.drawImage(0, 0, mask)
        q.end()
        x, y = LAYERS[name]
        p.setCompositionMode(PLUS)
        p.drawImage(QRectF(x, y, width / self.scale, height / self.scale), band)
        p.setCompositionMode(OVER)

    def _logo(self, p: QPainter, t: float) -> None:
        shown = ramp(t, 0.4, 1.2)
        self._layer(p, "logo", shown, zoom=1.12 - 0.12 * shown)
        self._shine_over(p, "logo", (t - 1.7) % 5.2 / 1.3 if t > 1.7 else 0, 0.9)

    def _title(self, p: QPainter, t: float) -> None:
        x, y = LAYERS["title"]
        w = self._layers["title"].width() / self.scale
        wipe = min(1.0, max(0.0, (t - 2.6) / 1.1))
        if wipe <= 0:
            return
        edge = x + w * wipe
        if wipe < 1:
            p.setClipRect(QRectF(0, y, edge, 200))
        self._layer(p, "title", 1)
        p.setClipping(False)
        if wipe < 1:
            p.setCompositionMode(PLUS)
            self._glow(p, edge, 558, 90, QColor("#59c2ff"), 0.8 * math.sin(wipe * math.pi))
            p.setCompositionMode(OVER)
        self._shine_over(p, "title", (t - 4.6) % 5.2 / 1.8 if t > 4.6 else 0, 0.8)

    def _panel(self, p: QPainter, t: float) -> None:
        shown = ramp(t, 3.0, 0.8)
        if shown <= 0:
            return
        self._layer(p, "panel", shown)
        p.setOpacity(shown)
        progress = bar_progress(t)
        inside = QRectF(428, 708, 681, 36)
        width = inside.width() * progress
        if width > 1:
            shape, fill = QPainterPath(), QPainterPath()
            shape.addRoundedRect(inside, 18, 18)
            fill.addRoundedRect(QRectF(inside.x(), inside.y(), max(width, 36), 36), 18, 18)
            p.save()
            p.setClipPath(shape.intersected(fill))
            across = QLinearGradient(inside.x(), 0, inside.x() + max(width, 36), 0)
            across.setColorAt(0, QColor("#0a6cff"))
            across.setColorAt(0.7, QColor("#0a9bff"))
            across.setColorAt(1, QColor("#2fe0ff"))
            p.fillRect(inside, across)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 46))
            shift = t * 46 % 46
            for i in range(-2, 17):
                x = inside.x() + i * 46 + shift
                p.drawPolygon([QPointF(x + 20, 706), QPointF(x + 40, 706), QPointF(x + 20, 746), QPointF(x, 746)])
            gloss = QLinearGradient(0, 708, 0, 744)
            gloss.setColorAt(0, QColor(255, 255, 255, 90))
            gloss.setColorAt(0.45, QColor(255, 255, 255, 0))
            gloss.setColorAt(1, QColor(0, 20, 80, 90))
            p.fillRect(inside, gloss)
            p.restore()
            if progress < 1:
                p.setCompositionMode(PLUS)
                self._glow(p, inside.x() + max(width, 30) - 6, 726, 50, QColor("#4fe0ff"), 0.7)
                p.setCompositionMode(OVER)
        self._text(p, QRectF(990, 704, 110, 44), f"{progress * 100:.0f}%", 28,
                   Qt.AlignmentFlag.AlignRight, bold=True, shadow=True)
        stage = min(len(STAGES) - 1, int(progress * len(STAGES)))
        text = self.notice or ("Ready" if progress >= 1 else STAGES[stage])
        self._text(p, QRectF(300, 640, 936, 56), text, 29, Qt.AlignmentFlag.AlignHCenter,
                   colour="#7dffa0" if self.notice else "#f2f6fa")
        self._text(p, QRectF(664, 928, 204, 46), f"v{self.version}", 27, Qt.AlignmentFlag.AlignHCenter,
                   colour="#a9b4cc")
        p.setOpacity(shown * 0.6)
        self._text(p, QRectF(1236, 984, 280, 28), "Click to skip", 18, Qt.AlignmentFlag.AlignRight)
        p.setOpacity(1)

    @staticmethod
    def _text(p: QPainter, box: QRectF, text: str, pixels: int, align: Qt.AlignmentFlag,
              colour: str = "#f2f6fa", bold: bool = False, shadow: bool = False) -> None:
        font = QFont(p.font())
        font.setPixelSize(pixels)
        font.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
        p.setFont(font)
        if shadow:
            p.setPen(QColor(0, 15, 50, 170))
            p.drawText(box.translated(0, 1.5), align | Qt.AlignmentFlag.AlignVCenter, text)
        p.setPen(QColor(colour))
        p.drawText(box, align | Qt.AlignmentFlag.AlignVCenter, text)

    def _icons(self, p: QPainter, t: float) -> None:
        lit = bar_progress(t) * len(STAGES)
        for i in range(6):
            shown = ramp(t, 3.2 + i * 0.12, 0.7)
            on = min(1.0, max(0.0, (lit - i) * 3)) if t > BAR_START else 0.0
            self._layer(p, f"icon{i}", shown * (0.38 + 0.62 * on), dy=16 * (1 - shown))
            flash = max(0.0, 1 - abs(lit - i - 0.35) * 1.8)
            if shown and flash:
                p.setCompositionMode(PLUS)
                self._glow(p, (300, 497, 690, 871, 1064, 1259)[i], 815, 78, QColor("#2f9dff"), 0.55 * flash)
                p.setCompositionMode(OVER)


class Splash(QWidget):
    """Plays the scene once. A click or a key ends it early."""
    finished = Signal()

    def __init__(self, folder: Path, version: str) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setWindowTitle("AAT Gimbal Calibration for Drones")
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        screen = QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        width = int(min(1100, area.width() * 0.85, area.height() * 0.85 * W / H))
        self.setFixedSize(width, round(width * H / W))
        self.move(area.center() - self.rect().center())
        pixels = min(MAX_WIDTH, round(width * screen.devicePixelRatio()))
        self.scene = Scene(folder, QSize(pixels, round(pixels * H / W)), version)
        self._frame = QImage(self.scene.size, QImage.Format.Format_ARGB32_Premultiplied)
        self._clock = QElapsedTimer()
        self._done = False
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._tick)

    def play(self) -> None:
        self._clock.start()
        self._timer.start(33)
        self.show()
        self.raise_()
        self.activateWindow()

    def _seconds(self) -> float:
        return self._clock.elapsed() / 1000 if self._clock.isValid() else 0.0

    def _tick(self) -> None:
        if self._seconds() >= DURATION:
            self.skip()
        else:
            self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self._frame)
        painter.setFont(self.font())
        self.scene.paint(painter, self._seconds())
        painter.end()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(self.rect(), self._frame)

    def skip(self) -> None:
        if not self._done:
            self._done = True
            self._timer.stop()
            self.finished.emit()  # the main window opens first, so the app does not quit
            self.close()

    def mousePressEvent(self, event) -> None:
        self.skip()

    def keyPressEvent(self, event) -> None:
        self.skip()

    def closeEvent(self, event) -> None:
        self.skip()
        event.accept()
