"""PowerFactory checks every single write of a time period ("End date must not be before beginning of the time
period"). Neither the script nor the comparison scripts may pass through such a state, not even while restoring."""

from __future__ import annotations

import ast
import importlib.util
from pathlib import Path

import pytest

from _paths import delivered

SPEC = importlib.util.spec_from_file_location("outage_assessment_period", delivered("main_qt.py"))
gl = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gl)

COMPARISON = Path(__file__).resolve().parents[1] / "powerfactory_tests"
# (period before, period of the run): later, earlier, overlapping, inside and around the earlier one
PERIODS = [((0, 10), (20, 30)), ((20, 30), (0, 10)), ((0, 20), (10, 30)), ((10, 30), (0, 20)),
           ((0, 30), (10, 20)), ((10, 20), (0, 30))]


class Period:
    """A ComStatsim as both scripts see it: the script by attribute, the comparison scripts by SetAttribute."""

    def __init__(self, start, end):
        self.__dict__.update(calcPeriod=1, startTime=start, endTime=end, messages=0)

    def __setattr__(self, name, value):
        self.__dict__[name] = value
        if self.endTime < self.startTime:
            self.__dict__["messages"] += 1

    def GetAttribute(self, name):
        return getattr(self, name)

    def SetAttribute(self, name, value):
        setattr(self, name, value)


@pytest.mark.parametrize("before, run", PERIODS)
def test_the_script_writes_and_restores_a_period_without_an_invalid_state(before, run):
    qds = Period(*before)
    guard = gl.StateGuard()

    assert gl._write_qds_period(guard, qds, *run) is None
    assert (qds.startTime, qds.endTime) == run
    assert guard.restore() == []

    assert (qds.startTime, qds.endTime) == before
    assert qds.messages == 0


def restore_order(name):
    """restore_order() of a comparison script, without importing PowerFactory."""
    tree = ast.parse((COMPARISON / name).read_text(encoding="utf-8"))
    [node] = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "restore_order"]
    namespace = {}
    exec(compile(ast.Module([node], []), name, "exec"), namespace)
    return namespace["restore_order"]


@pytest.mark.parametrize("script", ["benchmark_n1.py", "benchmark_n1_variants.py"])
@pytest.mark.parametrize("before, run", PERIODS)
def test_a_comparison_script_restores_a_period_without_an_invalid_state(script, before, run):
    qds = Period(*run)
    saved = [("calcPeriod", 1), ("startTime", before[0]), ("endTime", before[1])]

    for name, value in restore_order(script)(saved, run[1]):
        qds.SetAttribute(name, value)

    assert (qds.startTime, qds.endTime) == before
    assert qds.messages == 0
