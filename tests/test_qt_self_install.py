"""Without PyQt the tool installs it into the Python PowerFactory runs on; only inside PowerFactory."""

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from outage_assessment import config
from outage_assessment.gui import qt as gui_qt
from outage_assessment.runtime import environment


def test_nothing_is_installed_outside_powerfactory(monkeypatch):
    monkeypatch.setattr(environment, "run_install_command", lambda *_: (_ for _ in ()).throw(AssertionError()))
    assert environment.install_qt() is False


def test_pyqt_goes_into_the_python_of_powerfactory(monkeypatch):
    monkeypatch.setattr(environment, "in_powerfactory", lambda: True)
    run = []
    monkeypatch.setattr(environment, "run_install_command", lambda arguments, *_: run.append(arguments))
    assert environment.install_qt(lambda _text: None) is True
    assert run[0][0] == os.path.join(sys.base_prefix, "python.exe") and "-I" not in run[0]
    assert run[0][-1] == "PyQt6==" + environment.VERSIONS["PyQt6"]


def test_a_failed_installation_is_said_and_does_not_end_in_an_error(monkeypatch):
    monkeypatch.setattr(environment, "in_powerfactory", lambda: True)

    def fail(*_):
        raise environment.RuntimeSetupError("no network")
    monkeypatch.setattr(environment, "run_install_command", fail)
    said = []
    assert environment.install_qt(said.append) is False
    assert "no network" in said[-1]


def test_a_folder_an_uninstall_left_behind_is_not_an_installed_pyqt(monkeypatch, tmp_path):
    for name in gui_qt.QT_BINDINGS:
        (tmp_path / name).mkdir()
    monkeypatch.setattr(sys, "path", [str(tmp_path)])
    monkeypatch.setattr(sys, "modules", {key: module for key, module in sys.modules.items()
                                         if key.split(".")[0] not in gui_qt.QT_BINDINGS})
    monkeypatch.setattr(gui_qt, "QT_BINDING", "auto")
    sys.path_importer_cache.pop(str(tmp_path), None)
    assert gui_qt.find_qt() is None
    assert not [key for key in sys.modules if key.split(".")[0] in gui_qt.QT_BINDINGS]


def test_a_running_setup_is_stopped_with_the_programs_it_started(tmp_path):
    beat = tmp_path / "beat"
    child = "import pathlib, time\nwhile True:\n    pathlib.Path({!r}).write_text(str(time.time()))\n    time.sleep(0.05)".format(str(beat))
    runtime = environment.RuntimeSetup(tmp_path, "")
    runtime.process = subprocess.Popen(
        [sys.executable, "-c", "import subprocess, sys; subprocess.run([sys.executable, '-c', {!r}])".format(child)],
        start_new_session=os.name != "nt")
    deadline = time.monotonic() + 20
    while not beat.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    said = []
    runtime.stop(said.append)
    assert not runtime.running() and "stopped" in said[0]
    time.sleep(0.3)
    last = beat.read_text()
    time.sleep(0.5)
    assert beat.read_text() == last, "the program the setup had started still runs"


def test_the_code_is_installed_beside_the_html_reports():
    starter = Path(__file__).parent.parent / "outage-assessment" / "start_outage_assessment.py"
    assert "INSTALL_FOLDER = r'C:\\LocalData\\Outage-Assessments'" in starter.read_text(encoding="utf-8")


@pytest.mark.parametrize("external", [False, True])
def test_the_setup_runs_in_the_background_only_with_external_processes(monkeypatch, tmp_path, external):
    monkeypatch.setattr(config, "EXTERNAL_PROCESSES", external)
    started = []
    monkeypatch.setattr(environment.RuntimeSetup, "start", lambda self, _notify: started.append(self))
    assert config.EXTERNAL_PROCESSES is external
    with environment.active_runtime(tmp_path, sys.executable, print):
        assert bool(started) is external
        assert environment.worker_program() == (sys.executable if external else None)


def test_missing_packages_are_installed_when_they_are_needed(monkeypatch, tmp_path):
    ready, started = [], []
    monkeypatch.setattr(environment, "own_numerical_packages", lambda: False)
    monkeypatch.setattr(environment.RuntimeSetup, "ready", lambda self, qt_only=False: bool(ready))

    def start(_self, notify):
        started.append(notify)
        ready.append(True)
    monkeypatch.setattr(environment.RuntimeSetup, "start", start)
    with environment.active_runtime(tmp_path, sys.executable, print):
        assert not started
        environment.wait_for_numerical_packages()
        environment.wait_for_numerical_packages()
        assert started == [print]


def test_everything_runs_inside_powerfactory_by_default():
    assert config.EXTERNAL_PROCESSES is False
