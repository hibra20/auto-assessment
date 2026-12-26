"""What a case is against its reference, from the calculated series to the rows of both reports.

Synthetic data only; no PowerFactory.
"""

from __future__ import annotations

import pytest

from outage_assessment import config as oa_config
from outage_assessment import settings
from outage_assessment.values import hours_text
from test_tabular_report import _report, _row, _run


@pytest.fixture(autouse=True)
def _defaults():
    settings.reset_settings()
    yield
    settings.reset_settings()


def _both(category, name, reference, case):
    """Four time steps with `reference` in the reference and `case` in the case, inside an outage over all of them."""
    return _report(*_run([(category, name, [reference] * 4)], {"C1": ([(category, name, [case] * 4)], (0, 4))}))


@pytest.mark.parametrize("reference, case, status, absolute", [
    (80.0, 110.0, "new", "LIMIT VIOLATED"),
    (110.0, 125.0, "worsened", "LIMIT VIOLATED"),
    (120.0, 110.0, "improved", "LIMIT VIOLATED"),     # smaller, and still beyond the limit
    (120.0, 90.0, "resolved", "NO VIOLATION FOUND"),
])
def test_the_status_says_the_effect_and_the_overview_the_absolute_state(reference, case, status, absolute):
    payload = _both("line", "L1", reference, case)
    assert _row(payload, "ScriptedChangeLine", element_name="L1")["status"] == status
    assert _row(payload, "ScriptedCaseOverview", case_name="Case C1", level="n-0")["absolute_text"] == absolute


def test_a_smaller_reserve_below_the_limit_is_no_violation():
    payload = _both("line", "L1", 70.0, 90.0)
    assert not [row for row in payload["ScriptedChangeLine"] if row["element_name"] == "L1"]
    reserve = _row(payload, "ScriptedReserves", case_name="Case C1", element_name="L1")
    assert (reserve["thermal_reserve_text"], reserve["change_text"], reserve["violation"]) == ("10.0 pp", "+20.0 pp", 2)
    assert _row(payload, "ScriptedCaseOverview", case_name="Case C1", level="n-0")["absolute_text"] == "NO VIOLATION FOUND"


def test_a_voltage_that_falls_below_the_band_is_new():
    payload = _both("voltage", "Bus", 0.950, 0.880)
    assert _row(payload, "ScriptedChangeVoltage", element_name="Bus")["status"] == "new"


def test_two_elements_beyond_the_limit_at_the_same_time_are_one_duration_and_two_element_durations():
    calm = [("line", "L1", [50.0] * 6), ("line", "L2", [50.0] * 6)]
    high = [("line", "L1", [110.0] * 5 + [50.0]), ("line", "L2", [110.0] * 5 + [50.0])]
    results, plans = _run(calm, {"C1": (high, (0, 5))})
    [row] = _report(results, plans)["ScriptedDurations"]
    assert row["violation_hours_text"] == hours_text(5.0)
    assert row["element_hours_text"] == hours_text(10.0)
    assert (row["affected_elements_text"], row["events_text"], row["episodes_text"], row["critical_steps_text"]) == (
        "2", "10", "2", "5")


def _without_reference_value(extra=()):
    """L1 is beyond its limit in the case and has no value in the reference (not among its series)."""
    calm = ("line", "L0", [50.0] * 4)
    case = [calm, ("line", "L1", [110.0] * 4)] + [("line", name, high) for name, _low, high in extra]
    reference = [calm] + [("line", name, low) for name, low, _high in extra]
    return _report(*_run(reference, {"C1": (case, (0, 4))}))


def test_an_element_without_a_reference_value_is_not_comparable():
    payload = _without_reference_value()
    assert _row(payload, "ScriptedChangeLine", element_name="L1")["status"] == "not comparable"
    overview = _row(payload, "ScriptedCaseOverview", case_name="Case C1", level="n-0")
    assert (overview["new_text"], overview["absolute_text"], overview["completeness_text"]) == (
        "0", "LIMIT VIOLATED", "INCOMPLETE")
    assert "1 element(s) not comparable with the reference, 1 of them beyond a limit" in overview["gap_text"]


def test_a_violation_that_is_not_comparable_is_never_reported_as_within_limits():
    summary = _row(_without_reference_value(), "ScriptedCaseSummary", case_id="C1")
    assert summary["assessment"] == oa_config.ASSESSMENT_INCOMPLETE
    assert summary["lines_text"] == "1 not comparable"
    detail = _row(_without_reference_value(), "ScriptedCases", case_id="C1")["assessment_detail"]
    assert "1 overload not comparable with REF" in detail and "no overload" not in detail


def test_an_overload_the_case_causes_still_decides_the_verdict():
    payload = _without_reference_value(extra=[("L2", [80.0] * 4, [120.0] * 4)])
    assert _row(payload, "ScriptedCaseSummary", case_id="C1")["assessment"] == oa_config.ASSESSMENT_LOADING
    assert _row(payload, "ScriptedCaseOverview", case_name="Case C1", level="n-0")["new_text"] == "1"
