"""PowerFactory's DC screening fails while the DC base case already reaches maxLoadAbs. The benchmark has to raise the
limit and run again, as the tool does."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "powerfactory_tests" / "benchmark_n1.py"


def load():
    spec = importlib.util.spec_from_file_location("benchmark_n1_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Base:
    """The DC base case of a screening: row 0 of one result object."""

    def __init__(self, loading):
        self.loading = loading

    def GetContents(self, _pattern):
        return [self]

    def Load(self):
        pass

    def Release(self):
        pass

    def GetNumberOfRows(self):
        return 1

    def GetNumberOfColumns(self):
        return 1

    def GetVariable(self, _column):
        return "c:loading"

    def GetValue(self, _row, _column):
        return 0, self.loading


class Command:
    """A ComSimoutage whose screening returns 1 while the DC base case reaches maxLoadAbs."""

    def __init__(self, base):
        self.values = {"p_rescntDC": Base(base)}
        self.executed = []

    def CreateObject(self, _class, _name):
        return Outage()

    def SetAttribute(self, name, value):
        self.values[name] = value

    def GetAttribute(self, name):
        return self.values[name]

    def Execute(self):
        self.executed.append(self.values["maxLoadAbs"])
        return 1 if self.values["p_rescntDC"].loading >= self.values["maxLoadAbs"] else 0

    def Delete(self):
        pass


class Outage:
    def SetObjs(self, _objects):
        return 0

    def SetAttribute(self, _name, _value):
        pass


class StudyCase:
    def __init__(self, command):
        self.command = command

    def CreateObject(self, _class, _name):
        return self.command


def run(command):
    return load().run_native(StudyCase(command), [], "vector", 0, 24, 3, 0, 100.0)


def test_the_screening_is_repeated_above_the_dc_base_case():
    command = Command(101.9)

    run(command)

    assert command.executed == [100.0, 103.0]


def test_a_base_case_below_the_limit_runs_once():
    command = Command(99.0)

    run(command)

    assert command.executed == [100.0]


def test_the_screening_uses_the_same_change_limit_as_the_tool():
    command = Command(99.0)

    run(command)

    assert command.values["stepLoad"] == 5.0


def test_another_failure_is_still_reported():
    command = Command(50.0)
    command.Execute = lambda: 1

    with pytest.raises(RuntimeError, match="returned 1"):
        run(command)
