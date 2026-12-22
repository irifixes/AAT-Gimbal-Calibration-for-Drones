# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AAT All About Tech
"""Background threads. Results come back to the GUI thread as signals."""
from __future__ import annotations

import tempfile
import threading
import traceback
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QObject, QThread, Signal

from ..core.calibration import CalibrationEngine, Step
from ..core import updater
from ..core.errors import CalibrationError, Cancelled
from ..core.updates import UpdateResult


class CalibrationWorker(QThread):
    event = Signal(object)
    succeeded = Signal(object)  # not dict: Qt would convert it and lose the Step keys
    failed = Signal(str, str)
    stopped = Signal()

    def __init__(self, build_engine: Callable[..., CalibrationEngine], steps: tuple[Step, ...],
                 parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.cancel = threading.Event()
        self._build, self._steps = build_engine, steps

    def run(self) -> None:
        try:
            engine = self._build(self.event.emit, self.cancel)
            self.succeeded.emit(engine.run(self._steps))
        except Cancelled:
            self.stopped.emit()
        except CalibrationError as exc:
            self.failed.emit(exc.code, str(exc))
        except Exception as exc:
            traceback.print_exc()
            self.failed.emit("UNEXPECTED", f"{type(exc).__name__}: {exc}")


class UpdateWorker(QThread):
    """Downloads an update and puts it in place of the running app."""
    progress = Signal(int, int)
    installing = Signal()
    installed = Signal()
    failed = Signal(str)  # empty when the user cancelled

    def __init__(self, update: UpdateResult, app: Path, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.cancel = threading.Event()
        self._update, self._app = update, app

    def run(self) -> None:
        update = self._update
        try:
            with tempfile.TemporaryDirectory(prefix="aat-update-") as folder:
                package = Path(folder) / update.asset_url.rsplit("/", 1)[-1]
                updater.download(update.asset_url, update.asset_size, update.asset_sha256, package,
                                 self.progress.emit, self.cancel)
                self.installing.emit()
                updater.install(package, self._app)
            self.installed.emit()
        except Cancelled:
            self.failed.emit("")
        except updater.UpdateError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            self.failed.emit(f"The update failed. ({type(exc).__name__}: {exc})")


class Task(QObject):
    """Runs ``function`` on a daemon thread and hands its result to ``then``.

    One run at a time: start() does nothing while a run is still going. If the
    function raises, ``then`` receives None.
    """
    _done = Signal(object)

    def __init__(self, function: Callable[[], object], then: Callable[[object], None],
                 parent: QObject) -> None:
        super().__init__(parent)
        self._function, self._then = function, then
        self._running = False
        self._done.connect(self._finish)

    def start(self) -> None:
        if not self._running:
            self._running = True
            threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        try:
            result = self._function()
        except Exception:
            result = None
        try:
            self._done.emit(result)
        except RuntimeError:
            pass  # the window closed while this was running

    def _finish(self, result: object) -> None:
        self._running = False
        self._then(result)
