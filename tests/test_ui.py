# SPDX-License-Identifier: GPL-3.0-or-later
"""The window, run off screen with a simulated drone on a fast clock."""
import time

import pytest

pytest.importorskip("PySide6")

from aat_gimbal.core.ports import PortInfo
from aat_gimbal.core.models import MODELS
from aat_gimbal.ui import main_window
from aat_gimbal.ui.main_window import MainWindow

DJI = PortInfo("COM9", "USB Serial Device (COM9)", True, True)
OTHER = PortInfo("COM1", "Communications Port (COM1)", False, False)


@pytest.fixture
def window(app, monkeypatch):
    class FastTransport(main_window.SimulatedTransport):
        """Same drone, a hundred times faster than the engine's timings."""
        def _later(self, delay, *args, **kwargs):
            super()._later(delay / 100, *args, **kwargs)

    monkeypatch.setattr(main_window, "SimulatedTransport", FastTransport)
    monkeypatch.setattr(main_window, "identify", lambda port: main_window.Identity())
    monkeypatch.setattr("aat_gimbal.core.calibration.PAUSE_BETWEEN_STEPS", 0.05)
    win = MainWindow()
    win.show()
    yield win
    if win._worker:
        win._worker.cancel.set()
        win._worker.wait(3000)
        app.processEvents()
        win._worker = None
    win.close()


def pick(window, code):
    window.picker.setCurrentIndex([m.code for m in MODELS].index(code))


def finish(app, window, timeout=8):
    deadline = time.monotonic() + timeout
    while window._worker is not None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.005)
    assert window._worker is None


def scan(window, *found, **extra):
    window._scanned({"ports": list(found), "assistant": False, "driver": False, "bulk": False, **extra})


def test_nothing_can_run_until_model_and_port_are_chosen(app, window):
    scan(window, OTHER)
    assert not window.full_button.isEnabled()
    pick(window, "WM160")
    assert window._port() == ""  # an unrelated port is never chosen for you
    assert not window.full_button.isEnabled()
    scan(window, OTHER, DJI)
    assert window._port() == "COM9"
    pump(app, lambda: not window._identifying)
    assert window.full_button.isEnabled()
    assert "Connected" in window.badge.text()


def test_typed_port_is_used_as_is(window):
    pick(window, "WM160")
    window.port_box.setEditText("/dev/tty.usbmodem1")
    assert window._port() == "/dev/tty.usbmodem1"
    assert window.full_button.isEnabled()


@pytest.mark.parametrize("code,first,second", [("A2", False, False), ("P3X", True, False), ("WM160", True, True)])
def test_buttons_follow_the_model(window, code, first, second):
    window.simulate.setChecked(True)
    pick(window, code)
    assert [b.isEnabled() for b in window.step_buttons.values()] == [first, second]


def test_model_specific_connection_defaults(window):
    pick(window, "MINI3")
    assert window.auto_wait.isChecked()
    pick(window, "AIR3")
    assert window._use_bulk() and not window.auto_wait.isChecked()
    assert not window.port_box.isVisible()
    pick(window, "WM160")
    assert not window._use_bulk() and window.port_box.isVisible()


@pytest.mark.parametrize("query,code", [("mini 2", "WM160"), ("wm163", "MINI3"), ("spark", "WM100"), ("air 3", "AIR3")])
def test_search_finds_names_codes_and_aliases(window, query, code):
    completer = window.picker.completer()
    completer.setCompletionPrefix(query)
    names = [completer.completionModel().index(i, 0).data() for i in range(completer.completionCount())]
    assert any(name.endswith(code) for name in names)


def test_half_typed_model_is_not_a_selection(window):
    pick(window, "WM160")
    window.picker.setEditText("Mav")
    window.picker.settle()
    assert window.picker.currentText().endswith("WM160")


def test_full_simulation_succeeds(app, window):
    window.simulate.setChecked(True)
    pick(window, "WM160")
    window.full_button.click()
    assert not window.full_button.isEnabled() and window.stop_button.isEnabled()
    finish(app, window)
    assert "Success" in window.badge.text()
    assert window.bar.value() == 1000
    assert "LinearHall: concluding report" in window.log_text()


def test_legacy_model_ends_as_warning_not_success(app, window, monkeypatch):
    monkeypatch.setattr("aat_gimbal.core.calibration.CalibrationEngine._run_legacy",
                        lambda self, request, plan: main_window.Outcome.UNCONFIRMED)
    window.simulate.setChecked(True)
    pick(window, "P3X")
    window.full_button.click()
    finish(app, window)
    assert "Warning" in window.badge.text()


def test_failure_shows_the_fix_and_clears_on_model_change(app, window):
    window.simulate.setChecked(True)
    pick(window, "WM160")
    window.scenario.setCurrentIndex(window.scenario.findData("port_busy"))
    window.full_button.click()
    finish(app, window)
    assert "Error" in window.badge.text()
    assert window.tabs.currentWidget() is window.trouble
    assert window._run_issues[0] == "PORT_BUSY"
    pick(window, "WM231")
    assert window._run_issues == []


def test_stop(app, window):
    window.simulate.setChecked(True)
    window.scenario.setCurrentIndex(window.scenario.findData("unrecognized"))  # runs for its full time
    pick(window, "WM160")
    window.full_button.click()
    deadline = time.monotonic() + 0.3
    while time.monotonic() < deadline:
        app.processEvents()
    window.stop_button.click()
    finish(app, window, timeout=2)
    assert "Stopped" in window.badge.text()


def test_warnings_from_the_scan(window):
    scan(window, DJI, assistant=True)
    assert window._env_issues == ["ASSISTANT_RUNNING"]
    assert window.hint.isVisible()
    scan(window, DJI)
    assert not window.hint.isVisible()


@pytest.fixture
def live(window, monkeypatch):
    """Live mode, with a DJI drone that reports itself as a Mini 3."""
    asked = []
    monkeypatch.setattr(main_window, "identify",
                        lambda port: asked.append(port) or main_window.Identity(MODELS[-2], "WM163"))
    window.asked = asked
    return window


def pump(app, condition, timeout=8):
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline
        app.processEvents()
        time.sleep(0.005)


def test_connecting_a_drone_pops_up_and_fills_in_the_model(app, live):
    scan(live)
    assert live._dialog is None
    scan(live, DJI)
    dialog = live._dialog
    assert isinstance(dialog, main_window.ConnectDialog)
    assert not dialog.start_button.isEnabled()  # the port is still being asked
    assert not live.full_button.isEnabled()
    pump(app, lambda: not live._identifying)
    assert live.asked == ["COM9"]
    assert dialog.picker.selected().code == "MINI3" and dialog.start_button.isEnabled()
    scan(live, DJI)
    assert live._dialog is dialog  # no second pop-up for the same drone
    scan(live)
    assert live._dialog is None


def test_no_pop_up_in_demo_or_for_other_ports(live):
    scan(live, OTHER)
    assert live._dialog is None
    live.simulate.setChecked(True)
    scan(live, OTHER, DJI)
    assert live._dialog is None and not live.asked


def test_unlisted_drone_is_not_given_a_model(app, live, monkeypatch):
    monkeypatch.setattr(main_window, "identify", lambda port: main_window.Identity(None, "WM162"))
    pick(live, "WM160")
    scan(live, DJI)
    dialog = live._dialog
    pump(app, lambda: not live._identifying)
    assert dialog.picker.selected() is None and not dialog.start_button.isEnabled()
    dialog.reject()


def test_bulk_only_device_offers_air3_but_not_a_serial_model(live):
    scan(live, bulk=True)
    assert live._dialog is None  # its serial port may still be on the way
    scan(live, bulk=True)
    dialog = live._dialog
    dialog.picker.select(MODELS[-1])
    assert dialog.start_button.isEnabled()
    dialog.picker.select(next(m for m in MODELS if m.code == "WM160"))
    assert not dialog.start_button.isEnabled()
    dialog.reject()


def test_live_guided_run_sends_step_one_then_step_two_to_the_port(app, live, monkeypatch):
    opened = []

    def open_port(port, assistant_line_states=False):
        opened.append(main_window.SimulatedTransport(live.picker.selected()))
        opened[-1].name = port
        return opened[-1]

    monkeypatch.setattr(main_window, "SerialTransport", open_port)
    scan(live)
    live._scanned_once = False  # the drone was already running, so there is no start-up wait
    scan(live, DJI)
    pump(app, lambda: not live._identifying)
    live._dialog.start_button.click()
    pump(app, lambda: isinstance(live._dialog, main_window.NextStepDialog))
    assert [p.payload for p in opened[0].sent if p.cmd_set == 4] == [b"\x01"]
    assert len(opened) == 1  # step 2 waits for the technician
    live._dialog.next_button.click()
    pump(app, lambda: isinstance(live._dialog, main_window.DoneDialog))
    assert [p.payload for p in opened[1].sent if p.cmd_set == 4] == [b"\x02"]
    assert opened[1].name == "COM9"
    live._dialog.accept()
    scan(live, DJI)
    assert live._dialog is None  # the same drone is not announced again


NEWER = main_window.updates.UpdateResult("newer", "Version v1.1.0 is available. You have 1.0.0.", "v1.1.0",
                                         "https://github.com/a/b/releases/tag/v1.1.0")


def test_new_release_pops_up_at_start(window):
    window._announce_update(NEWER)
    assert isinstance(window._dialog, main_window.UpdateDialog)
    assert not window._dialog.automatic  # this is not an installed copy
    assert "v1.1.0" in window.update_button.text()
    window._dialog.reject()


@pytest.mark.parametrize("status", ["current", "preparing", "none", "error"])
def test_other_update_results_stay_silent_at_start(window, status):
    window._announce_update(main_window.updates.UpdateResult(status, "text"))
    window._announce_update(None)
    assert window._dialog is None


def test_update_does_not_interrupt_a_connected_drone(app, window):
    scan(window, DJI)
    pump(app, lambda: not window._identifying)
    dialog = window._dialog
    window._announce_update(NEWER)
    assert window._dialog is dialog and "v1.1.0" in window.update_button.text()
    dialog.reject()


@pytest.fixture
def installed(window, monkeypatch, tmp_path):
    """Pretend to be an installed copy with an update that can be fetched."""
    import hashlib
    import io
    from aat_gimbal.core import updater
    copy = tmp_path / "App.exe"
    copy.write_bytes(b"old")
    monkeypatch.setattr(updater, "installed_app", lambda: copy)
    window.restarted = []
    monkeypatch.setattr(updater, "relaunch", window.restarted.append)
    monkeypatch.setattr(main_window.QApplication, "quit", lambda: None)
    window.served = b"new"
    monkeypatch.setattr(updater, "_open", lambda url: io.BytesIO(window.served))
    monkeypatch.setattr(updater.download, "__defaults__", (lambda url: io.BytesIO(window.served),))
    window.copy = copy
    window._announce_update(main_window.updates.UpdateResult(
        "newer", "Version v1.1.0 is available.", "v1.1.0", "https://github.com/a/b", "https://x/App.exe", 3,
        hashlib.sha256(b"new").hexdigest()))
    return window


def test_update_now_installs_and_restarts(app, installed):
    assert installed._dialog.automatic
    installed._dialog.go.click()
    pump(app, lambda: installed.restarted)
    assert installed.copy.read_bytes() == b"new"
    installed._dialog.reject()


def test_bad_update_leaves_the_app_alone(app, installed):
    installed.served = b"bad"
    installed._dialog.go.click()
    pump(app, lambda: installed._dialog.go.text() == "Try Again")
    assert installed.copy.read_bytes() == b"old" and not installed.restarted
    installed._dialog.reject()
    assert installed._dialog is None
