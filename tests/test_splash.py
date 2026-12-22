# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QSize
from PySide6.QtGui import QImage, QPainter

from aat_gimbal.ui import main_window, splash
from aat_gimbal.ui.main_window import MainWindow, asset
from test_ui import DJI, pump, scan


def frame(scene, moment):
    image = QImage(scene.size, QImage.Format.Format_ARGB32_Premultiplied)
    painter = QPainter(image)
    scene.paint(painter, moment)
    painter.end()
    return image


def test_animation_moves_from_black_to_picture_and_back(app):
    scene = splash.Scene(asset("splash"), QSize(480, 320), "1.0.0")
    first, middle, later, last = (frame(scene, t) for t in (0, 9, 9.5, splash.DURATION))

    def light(image):
        return sum(image.pixelColor(x, y).lightness() for x in range(0, 480, 24) for y in range(0, 320, 16))
    assert light(middle) > 5 * light(first) and light(middle) > 5 * light(last)
    assert middle != later


def test_bar_only_moves_forward():
    values = [splash.bar_progress(i / 50) for i in range(int(splash.DURATION * 50))]
    assert values == sorted(values) and values[0] == 0 and values[-1] == 1
    assert splash.DURATION <= 18


def test_animation_ends_by_itself_once(app, monkeypatch):
    monkeypatch.setattr(splash, "DURATION", 0.3)
    ended = []
    screen = splash.Splash(asset("splash"), "1.0.0")
    screen.finished.connect(lambda: ended.append(1))
    screen.play()
    pump(app, lambda: ended, timeout=3)
    screen.skip()
    assert ended == [1] and not screen.isVisible()


def test_drone_found_during_the_animation_pops_up_after_it(app, monkeypatch):
    monkeypatch.setattr(main_window, "identify", lambda port: main_window.Identity())
    window = MainWindow()  # not shown yet
    seen = []
    window.drone_connected.connect(lambda: seen.append(1))
    scan(window, DJI)
    pump(app, lambda: not window._identifying)
    assert seen and window._dialog is not None and not window._dialog.isVisible()
    window.show()
    pump(app, lambda: window._dialog.isVisible(), timeout=2)
    window._dialog.reject()
    window.close()
