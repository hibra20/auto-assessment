"""Without PyQt the tool installs it into the Python PowerFactory runs on; only inside PowerFactory."""

import os
import sys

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
