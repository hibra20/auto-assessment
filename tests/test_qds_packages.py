"""The time steps of the parallel QDS are shared out to every process PowerFactory uses. No PowerFactory."""

import importlib.util
import json
from pathlib import Path

import pytest

from outage_assessment.pf.restore import StateGuard
from outage_assessment.qds import recording

MAIN_QT = Path(recording.__file__).parents[2] / "main_qt.py"
WEEK = (0.0, 158 * 3600.0, 3600.0)      # 159 time steps


class QDS:
    def __init__(self, package=100, minimum=50):
        self.package, self.minimum, self.name = package, minimum, "text"


class App:
    LABELS = {"package": "Package size", "minimum": "Minimum points in time", "name": "Package name", "gone": "Package"}

    def __init__(self, processes=7, labels=None):
        self.processes, self.labels = processes, self.LABELS if labels is None else labels

    def GetAvailableAttributesAsJson(self, kind, _calculation, _balanced, namespace, _properties):
        assert (kind, namespace) == ("ComStatsim", "e")
        return json.dumps({"class": kind, "attributes": [
            {"namespace": "e", "name": "e:" + name, "instances": [{"description": label}]}
            for name, label in self.labels.items()]})

    def GetUserSettings(self):
        return self

    def GetNumProcesses(self):
        return self.processes


class Log:
    def __init__(self):
        self.text = ""

    def write(self, _stage, text, *_rest, **_options):
        self.text += text + "\n"


@pytest.fixture(params=["package", "main_qt"])
def code(request):
    """(divide_parallel_work, StateGuard) of the package and of main_qt.py"""
    if request.param == "package":
        return recording.divide_parallel_work, StateGuard
    spec = importlib.util.spec_from_file_location("main_qt_packages", MAIN_QT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.divide_parallel_work, module.StateGuard


def test_a_package_size_for_two_processes_is_lowered_for_the_run_and_comes_back(code):
    divide_parallel_work, guard_class = code
    qds, log = QDS(), Log()
    with guard_class() as guard:
        divide_parallel_work(App(), guard, qds, WEEK, log)
        assert qds.package == 23 and qds.minimum == 50, "seven packages of 159 steps"
    assert qds.package == 100
    assert "7 process(es), 159 time steps per run." in log.text
    assert "Package size [package] set to 23 for this run (it was 100); put back afterwards." in log.text
    assert "Minimum points in time [minimum] stays at 50." in log.text and "Not found" not in log.text


@pytest.mark.parametrize("minimum, during", [(200, 158), (159, 158), (158, 158)])
def test_a_minimum_the_run_does_not_exceed_is_lowered_and_comes_back(code, minimum, during):
    divide_parallel_work, guard_class = code
    qds, log = QDS(minimum=minimum), Log()
    with guard_class() as guard:
        divide_parallel_work(App(), guard, qds, WEEK, log)
        assert qds.minimum == during
    assert qds.minimum == minimum
    assert ("Minimum points in time [minimum] set to 158 for this run (it was {})".format(minimum) in log.text) == (
        minimum > during)


@pytest.mark.parametrize("app, package, grid", [
    (App(), 10, WEEK), (App(processes=1), 100, WEEK), (App(), 100, None), (App(labels={}), 100, WEEK), (object(), 100, WEEK)])
def test_nothing_is_written_when_it_would_not_help_or_too_little_is_known(code, app, package, grid):
    divide_parallel_work, guard_class = code
    qds = QDS(package)
    with guard_class() as guard:
        divide_parallel_work(app, guard, qds, grid, Log())
        assert (qds.package, qds.minimum) == (package, 50)


def test_the_log_names_a_setting_that_was_not_found(code):
    divide_parallel_work, guard_class = code
    log = Log()
    with guard_class() as guard:
        divide_parallel_work(App(labels={"minimum": "Minimum points in time"}), guard, QDS(), WEEK, log)
    assert "Not found in ComStatsim and left as set: package size." in log.text


def test_the_log_names_a_value_powerfactory_does_not_take(code):
    class Fixed(QDS):
        def __setattr__(self, name, value):
            if name != "package" or not hasattr(self, name):
                super().__setattr__(name, value)
    divide_parallel_work, guard_class = code
    log = Log()
    with guard_class() as guard:
        divide_parallel_work(App(), guard, Fixed(), WEEK, log)
    assert "Package size [package] could not be set to 23 (it was 100)." in log.text
