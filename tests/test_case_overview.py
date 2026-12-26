"""Case overview: absolute state, effect of the planned outages and completeness, each said on its own.

Synthetic data only; no PowerFactory.
"""

from __future__ import annotations

import pytest

from outage_assessment import config as oa_config
from outage_assessment import settings
from test_tabular_report import TIMES, _n1_entry, _n1_side, _plan, _report, _row, _run


@pytest.fixture(autouse=True)
def _defaults():
    settings.reset_settings()
    yield
    settings.reset_settings()


def _line(*values):
    return [("line", "L1", list(values))]


def _with_n1(reference_values=None, scenario_values=None, unreadable=(), n0=(50.0,) * 4, **entry):
    results, plans = _run(_line(*n0), {"C1": (_line(*n0), (0, 4))})
    results[1]["n1"] = _n1_entry(plans[0], _n1_side(reference_values), _n1_side(scenario_values, unreadable))
    results[1]["n1"].update(entry)
    return _report(results, plans, ("n-0", "n-1", "(n-1)'"))


def test_a_violation_the_outage_reduces_stays_a_violation_and_is_complete():
    payload = _report(*_run(_line(115.0, 115.0), {"C1": (_line(110.0, 110.0), (0, 2))}))
    row = _row(payload, "ScriptedCaseOverview", case_name="Case C1", level="n-0")
    assert (row["absolute_text"], row["impact_text"], row["completeness_text"]) == (
        "LIMIT VIOLATED", "1 improved", "COMPLETE")
    assert row["summary_text"] == "EXISTING VIOLATIONS"
    assert (row["max_line_text"], row["max_line_element"], row["max_transformer_text"]) == ("110.0 %", "L1", "-")


def test_the_reference_shows_its_violations_after_a_contingency():
    payload = _with_n1({TIMES[0]: 112.3}, {TIMES[0]: 112.3})
    n0 = _row(payload, "ScriptedCaseOverview", case_order=0, level="n-0")
    n1 = _row(payload, "ScriptedCaseOverview", case_order=0, level="n-1")
    assert (n0["absolute_text"], n0["impact_text"]) == ("NO VIOLATION FOUND", "is the reference")
    assert (n1["absolute_text"], n1["summary_text"]) == ("LIMIT VIOLATED", "LIMIT VIOLATIONS")
    assert (n1["max_line_text"], n1["max_line_element"]) == ("112.3 %", "L1")
    assert (n1["critical_text"], n1["contingency_count_text"], n1["time_count_text"]) == ("1 line", "1", "1")
    assert n1["contingency_name"] == "K1"
    assert "outage windows" in n1["period_text"]


def test_new_findings_do_not_hide_that_the_assessment_is_incomplete():
    payload = _with_n1({}, {TIMES[0]: 110.0}, unreadable=TIMES[1:2])
    row = _row(payload, "ScriptedCaseOverview", case_name="Case C1", level="(n-1)'")
    assert (row["absolute_text"], row["completeness_text"]) == ("LIMIT VIOLATED", "FULL AC \u2013 INCOMPLETE")
    assert row["impact_text"] == "1 new"
    assert (row["new_text"], row["worsened_text"]) == ("1", "0")
    assert row["summary_text"] == "NEW OR WORSENED FINDINGS \u2013 ASSESSMENT INCOMPLETE"
    assert row["violation"] == 1 and row["gap_text"]


def test_a_screened_result_is_complete_only_for_what_was_selected():
    payload = _with_n1(method=oa_config.N1_METHOD_E)
    row = _row(payload, "ScriptedCaseOverview", case_name="Case C1", level="(n-1)'")
    assert (row["absolute_text"], row["completeness_text"]) == ("NO VIOLATION FOUND", "SCREENED \u2013 SELECTED AC COMPLETE")
    assert row["summary_text"] == "NO VIOLATION FOUND \u2013 SCREENED"
    assert "screen" in row["limitation_text"].lower()


def test_an_incomplete_screened_result_says_both():
    payload = _with_n1({}, {TIMES[0]: 110.0}, unreadable=TIMES[1:2], method=oa_config.N1_METHOD_E)
    row = _row(payload, "ScriptedCaseOverview", case_name="Case C1", level="(n-1)'")
    assert row["completeness_text"] == "SCREENED \u2013 SELECTED AC INCOMPLETE"
    assert row["summary_text"] == "NEW OR WORSENED FINDINGS \u2013 ASSESSMENT INCOMPLETE (SCREENED)"


def test_a_full_calculation_says_full_ac():
    row = _row(_with_n1(), "ScriptedCaseOverview", case_name="Case C1", level="(n-1)'")
    assert (row["completeness_text"], row["summary_text"]) == ("FULL AC \u2013 COMPLETE", "NO VIOLATION FOUND")


def test_without_n1_in_the_run_the_rows_say_not_calculated():
    payload = _report(*_run(_line(50.0, 50.0), {"C1": (_line(50.0, 50.0), (0, 2))}))
    rows = [row for row in payload["ScriptedCaseOverview"] if row["level"] != "n-0"]
    assert [row["completeness_text"] for row in rows] == ["NOT CALCULATED", "NOT CALCULATED"]
    assert [row["absolute_text"] for row in rows] == ["NOT CALCULATED", "NOT CALCULATED"]


def test_a_case_that_could_not_be_calculated_says_why():
    results, plans = _run(_line(50.0, 50.0), {"C1": (_line(50.0, 50.0), (0, 2))})
    blocked = dict(_plan("C2", oa_config.PLAN_NOT_EVALUATED, "no outage assigned"), windows={}, description="", states=[],
                   relations=[], warnings=[])
    payload = _report(results, plans + [blocked])
    row = _row(payload, "ScriptedCaseOverview", case_name="Case C2", level="n-0")
    assert (row["completeness_text"], row["summary_text"], row["absolute_text"]) == (
        "NOT EVALUATED", "NOT EVALUATED", "NOT CALCULATED")
    assert "no outage assigned" in row["gap_text"]


def test_the_violating_hours_of_a_case_are_counted_once_however_many_elements():
    series = [("line", "L1", [110.0, 110.0, 50.0, 50.0]), ("line", "L2", [50.0, 110.0, 50.0, 50.0])]
    calm = [("line", "L1", [50.0] * 4), ("line", "L2", [50.0] * 4)]
    payload = _report(*_run(calm, {"C1": (series, (0, 4))}))
    row = _row(payload, "ScriptedCaseOverview", case_name="Case C1", level="n-0")
    assert (row["violation_hours_text"], row["new_text"]) == ("2.00 h", "2")


def test_node_voltages_the_result_does_not_hold_are_not_reported_as_within_the_band():
    # A run with 'Assess voltages' off records none; a later re-evaluation with it on must say so.
    results, plans = _run(_line(50.0, 50.0), {"C1": (_line(50.0, 50.0), (0, 2))})
    for result in results:
        result["counters"]["columns_by_variable"] = {"c:loading": 1}
    payload = _report(results, plans)
    for row in [row for row in payload["ScriptedCaseOverview"] if row["level"] == "n-0"]:
        assert row["completeness_text"] == "INCOMPLETE" and "no node voltage" in row["gap_text"]
        assert row["min_voltage_text"] == row["max_voltage_text"] == "not recorded"
    assert {row["voltage_range_text"] for row in payload["ScriptedCaseSummary"]} == {"not recorded"}


def test_with_voltages_off_the_model_quality_says_not_assessed_instead_of_warning():
    settings.activate_settings({"assess_voltage": False})
    payload = _report(*_run(_line(50.0, 50.0), {}))
    row = _row(payload, "ScriptedModelQuality", check_id="series_voltage")
    assert (row["status"], row["message"]) == ("INFO", "Voltages not assessed ('Assess voltages' is off).")


@pytest.mark.parametrize("violations, verdict", [({}, "NO LIMIT EXCEEDED IN SELECTED"),
                                                 ({TIMES[0]: 110.0}, "NO ADDITIONAL VIOLATION IN SELECTED")])
def test_a_screened_case_without_findings_is_not_called_within_its_limits(violations, verdict):
    results, plans = _run(_line(50.0, 50.0, 50.0, 50.0), {"C1": (_line(50.0, 50.0, 50.0, 50.0), (0, 4))})
    results[1]["n1"] = _n1_entry(plans[0], _n1_side(violations), _n1_side(violations))
    results[1]["n1"]["statistics"]["coverage"]["balance"]["cells"]["screened_out"] = 3
    row = _row(_report(results, plans, ("n-0", "n-1", "(n-1)'")), "ScriptedCaseStatistics", level="(n-1)'")
    assert (row["assessment"], row["violation"]) == (verdict, 2)
