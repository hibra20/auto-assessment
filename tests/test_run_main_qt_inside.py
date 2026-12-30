"""The reference run: main_qt.py as it is, with every calculation inside PowerFactory."""

from __future__ import annotations

import hashlib
import importlib.util
import runpy
import subprocess
import sys

import pytest

from _paths import ROOT, tool

SCRIPT = tool("run_main_qt_inside.py")
MAIN_QT = ROOT / "outage-assessment" / "main_qt.py"
if SCRIPT is None or not MAIN_QT.is_file():
    pytest.skip("development tool not in this checkout", allow_module_level=True)

SPEC = importlib.util.spec_from_file_location("run_main_qt_inside", SCRIPT)
script = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(script)


@pytest.fixture(autouse=True)
def modules():
    yield
    sys.modules.pop(script.MODULE, None)


def test_inside_powerfactory_no_second_process_is_started_and_the_file_stays_as_it_is(monkeypatch):
    before = hashlib.sha256(MAIN_QT.read_bytes()).hexdigest()
    monkeypatch.setattr(sys, "executable", "C:/PowerFactory 2026 SP3/PowerFactory.exe")
    module = script.load_inside(script.main_qt_path())
    original = importlib.util.spec_from_file_location("main_qt_original", MAIN_QT)
    untouched = importlib.util.module_from_spec(original)
    original.loader.exec_module(untouched)
    assert untouched.EXTERNAL_PROCESSES is False and untouched.n1_worker_program() is None, "inside is the default"
    untouched.EXTERNAL_PROCESSES = True
    assert untouched.n1_worker_program(), "switched on, the original would start a process here"

    module.EXTERNAL_PROCESSES = True      # the reference run stays inside whatever the file says
    monkeypatch.setattr(module, "n1_calculations", lambda job: ("calculated here", job))
    monkeypatch.setattr(subprocess, "run", lambda *_a, **_k: pytest.fail("a process was started"))
    assert module.run_n1_calculations("job", pytest.fail) == ("calculated here", "job")
    assert hashlib.sha256(MAIN_QT.read_bytes()).hexdigest() == before


@pytest.mark.parametrize("published, code", [(True, None), (False, 7)])
def test_the_exit_code_is_the_one_of_main_qt(tmp_path, capsys, published, code):
    copy = tmp_path / "powerfactory_tests" / SCRIPT.name
    target = tmp_path / "outage-assessment" / "main_qt.py"
    for path in (copy, target):
        path.parent.mkdir()
    copy.write_bytes(SCRIPT.read_bytes())
    target.write_text("PUBLISHER_VERSION = '8'\ndef n1_worker_program(): return 'python.exe'\n"
                      "def main(): return n1_worker_program() is None and {}\n"
                      "def exit_code(published): return 0 if published else 7\n".format(published), encoding="utf-8")
    if code is None:
        runpy.run_path(str(copy), run_name="__main__")
    else:
        with pytest.raises(SystemExit) as stopped:
            runpy.run_path(str(copy), run_name="__main__")
        assert stopped.value.code == code
    assert "main_qt.py 8: alle Berechnungen in PowerFactory" in capsys.readouterr().out


def test_a_wrong_path_or_another_file_is_no_reference_run(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(script, "MAIN_QT", str(tmp_path / "main_qt.py"))
    assert script.start() == 1 and "nicht gefunden" in capsys.readouterr().out
    (tmp_path / "main_qt.py").write_text("PUBLISHER_VERSION = '9'\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="n1_worker_program"):
        script.start()


def test_the_qt_application_of_an_earlier_run_survives_the_next_one(tmp_path):
    path = tmp_path / "main_qt.py"
    path.write_text("_QT_APPLICATION = None\ndef n1_worker_program(): return 1\n", encoding="utf-8")
    first = script.load_inside(str(path))
    first._QT_APPLICATION = window = object()
    path.write_text("raise ValueError('damaged')\n", encoding="utf-8")
    with pytest.raises(ValueError):
        script.load_inside(str(path))
    path.write_text("_QT_APPLICATION = None  # again\ndef n1_worker_program(): return 1\n", encoding="utf-8")
    assert script.load_inside(str(path))._QT_APPLICATION is window
