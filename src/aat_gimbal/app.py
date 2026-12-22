# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AAT All About Tech
"""Starts the app, or checks a finished build with --self-test."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from .version import __version__


def create_app(argv: list[str]):
    from PySide6.QtGui import QColor, QIcon, QPalette
    from PySide6.QtWidgets import QApplication

    from .ui import theme
    from .ui.main_window import asset

    app = QApplication(argv)
    app.setApplicationName("AAT Gimbal Calibration")
    app.setOrganizationName("AAT All About Tech")
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")  # same look on every system; native styles ignore parts of the theme
    palette = QPalette()
    role = QPalette.ColorRole
    for key, colour in ((role.Window, theme.BG), (role.Base, theme.FIELD), (role.Button, theme.PANEL),
                        (role.WindowText, theme.TEXT), (role.Text, theme.TEXT), (role.ButtonText, theme.TEXT),
                        (role.PlaceholderText, theme.MUTED), (role.Highlight, theme.ACCENT),
                        (role.HighlightedText, "#ffffff"), (role.Link, "#86b7ff")):
        palette.setColor(key, QColor(colour))
    app.setPalette(palette)
    app.setStyleSheet(theme.STYLE.replace("@ASSETS@", asset("").as_posix().rstrip("/")))
    icon = QIcon(str(asset("icon.png")))
    icon.addFile(str(asset("icon-small.png")))
    app.setWindowIcon(icon)
    return app


def open_splash(splash_class):
    """The opening animation, or None: a missing picture must not stop the app."""
    from .ui.main_window import asset
    try:
        return splash_class(asset("splash"), __version__)
    except Exception:
        return None


def self_test(report: str | None) -> int:
    """Exercise a packaged build without a drone or a screen."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    checks: dict[str, str] = {}

    def check(name, function) -> None:
        try:
            checks[name] = f"ok {function() or ''}".strip()
        except Exception as exc:
            checks[name] = f"FAILED {type(exc).__name__}: {exc}"

    def serial_ports():
        from .core.ports import list_ports
        return f"({len(list_ports())} found)"

    def usb():
        from .core.transport import usb_backends
        backends = usb_backends()
        if not backends:
            raise RuntimeError("no USB backend loaded")
        return f"({len(backends)} backends)"

    def processes():
        from .core.ports import assistant_running
        assistant_running()

    def certificates():
        import certifi
        if not Path(certifi.where()).is_file():
            raise RuntimeError("certificate bundle missing")

    def simulation():
        from .core.calibration import CalibrationEngine, Outcome, Step
        from .core.models import BY_CODE
        from .core.simulator import SimulatedTransport
        model = BY_CODE["WM160"]
        result = CalibrationEngine(model, lambda: SimulatedTransport(model), lambda e: None).run(
            (Step.JOINT_COARSE,))
        if result != {Step.JOINT_COARSE: Outcome.CONFIRMED}:
            raise RuntimeError(f"unexpected result {result}")

    def window():
        from PySide6.QtWidgets import QApplication
        from .ui.main_window import MainWindow, asset
        app = QApplication.instance() or create_app(sys.argv[:1])
        main = MainWindow()
        main.show()
        app.processEvents()
        if not asset("icon.png").is_file():
            raise RuntimeError("icon missing")
        main.close()

    def animation():
        from .ui.splash import DURATION, Splash
        from PySide6.QtGui import QImage, QPainter
        from PySide6.QtWidgets import QApplication
        from .ui.main_window import asset
        app = QApplication.instance() or create_app(sys.argv[:1])
        scene = Splash(asset("splash"), __version__).scene
        frame = QImage(scene.size, QImage.Format.Format_ARGB32_Premultiplied)
        for moment in (0.5, DURATION / 2, DURATION - 0.1):
            painter = QPainter(frame)
            painter.setFont(app.font())
            scene.paint(painter, moment)
            painter.end()

    for name, function in (("serial ports", serial_ports), ("usb bulk", usb), ("process list", processes),
                           ("certificates", certificates), ("simulation", simulation), ("window", window),
                           ("opening animation", animation)):
        check(name, function)
    text = json.dumps({"version": __version__, "checks": checks}, indent=2)
    if report:
        Path(report).write_text(text, encoding="utf-8")
    elif sys.stdout is not None:  # None in a windowed Windows build
        print(text)
    return int(any(result.startswith("FAILED") for result in checks.values()))


def self_test_update(package: str, report: str) -> int:
    """Install ``package`` over this copy, as the update button does, and let
    the new copy write its self-test to ``report``. Used by the build scripts."""
    from .core import updater
    app = updater.installed_app()
    problem = updater.obstacle(app)
    if problem:
        Path(report).write_text(f"FAILED {problem}", encoding="utf-8")
        return 1
    try:
        updater.install(Path(package), app)
        updater.relaunch(app, "--self-test", report)
    except updater.UpdateError as exc:
        Path(report).write_text(f"FAILED {exc}", encoding="utf-8")
        return 1
    return 0


def main() -> int:
    if "--self-test-update" in sys.argv:
        return self_test_update(*sys.argv[sys.argv.index("--self-test-update") + 1:][:2])
    if "--self-test" in sys.argv:
        rest = sys.argv[sys.argv.index("--self-test") + 1:]
        return self_test(rest[0] if rest else None)
    from .ui.splash import Splash
    app = create_app(sys.argv)
    splash = open_splash(Splash)
    if splash is not None:
        splash.play()
        app.processEvents()  # put the first frame up before loading the rest
    from .ui.main_window import MainWindow
    window = MainWindow()
    # The search for a drone starts now, behind the animation. That matters for
    # Mini 3, whose serial port goes away soon after power-on.
    window.start_scanning()
    if splash is None:
        window.show()
    else:
        splash.finished.connect(window.show)
        window.drone_connected.connect(lambda: setattr(splash.scene, "notice", "DJI drone connected"))
    return app.exec()
