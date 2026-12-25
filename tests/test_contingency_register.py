"""Contingency register: every defined contingency with what is known about it.

Synthetic data only; no PowerFactory.
"""

from __future__ import annotations

import pytest

from outage_assessment import settings
from outage_assessment.n1 import evaluate as n1_evaluate
from test_tabular_report import TIMES, _n1_side, _report, _run
from outage_assessment import config as oa_config


@pytest.fixture(autouse=True)
def _defaults():
    settings.reset_settings()
    yield
    settings.reset_settings()


def _register(scenario_values=None, defined=("K1",)):
    calm = [("line", "L1", [50.0] * 4)]
    results, plans = _run(calm, {"C1": (calm, (0, 4))})
    raw = {"status": "CALCULATED", "kind": oa_config.N1_PRIME, "reference": _n1_side(),
           "scenario": _n1_side(scenario_values), "times": len(TIMES), "method": oa_config.N1_METHOD_FULL,
           "defined": set(defined), "off": {oa_config.N1_REFERENCE: [], oa_config.N1_PRIME: []}}
    results[1]["n1"] = n1_evaluate.evaluate_n1_case(raw, plans[0], {}, "T")
    return _report(results, plans, ("n-0", "n-1", "(n-1)'"))["ScriptedContingencyRegister"]


def test_a_contingency_without_a_finding_is_listed_as_examined():
    [row] = _register()
    assert (row["contingency_name"], row["status_text"], row["violation"]) == ("K1", "examined, not critical", 0)
    assert (row["study_times"], row["examined_times"], row["failed_times"]) == (4, 4, 0)
    assert row["worst_text"] == row["worst_new_text"] == "-"


def test_a_contingency_that_failed_is_never_called_uncritical_and_the_critical_one_comes_first():
    rows = _register({TIMES[0]: 110.0, TIMES[1]: 105.0}, defined=("K1", "K2"))
    assert [(row["contingency_name"], row["status_text"]) for row in rows] == [("K1", "critical"), ("K2", "incomplete")]
    critical, broken = rows
    assert critical["critical_times"] == 2 and critical["violation"] == 1
    assert critical["worst_new_text"].startswith("L1 loading 10.0 pp at ")
    assert critical["worst_text"] == critical["worst_new_text"] and critical["worst_worsened_text"] == "-"
    assert (broken["failed_times"], broken["examined_times"], broken["violation"]) == (4, 0, 2)
