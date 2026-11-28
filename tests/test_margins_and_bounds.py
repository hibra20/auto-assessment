"""Expected time steps at the edges of the QDS period, lower bounds of intensities, coincident margin changes and the
n-1 margins of the registers. Synthetic data only; no PowerFactory."""

from __future__ import annotations

import pytest

import test_tabular_report as tr

gl = tr.gl
H = 3600.0


@pytest.fixture(autouse=True)
def _defaults():
    gl.reset_settings()
    yield
    gl.reset_settings()


def _compared(reference_series, case_series):
    reference = tr._result("REF", reference_series)
    case = tr._result("C1", case_series)
    gl.compare_case(case, reference, [(reference["hours"][0] * H, (reference["hours"][-1] + 1) * H)])
    return gl.judge_cases([reference, case])


# ---------------------------------------------------------------------------
# Expected time steps from the QDS period of the run
# ---------------------------------------------------------------------------
def test_steps_missing_before_the_first_and_after_the_last_row_are_counted():
    result = tr._result("REF", [("line", "L1", [50.0, 60.0])])
    first = result["hours"][0] * H
    # QDS period from one step before the first row to four steps after the last: the steps from one before the first
    # row up to one step before the period end are expected; whether the end itself has a row is not certain.
    result["expected_grid"] = (first - H, first + 5 * H, H)
    assert gl.edge_steps(result["hours"], result["expected_grid"]) == (1, 3)
    expected, present, *_rest = gl.time_step_counts(result)
    assert (expected, present) == (6, 2)
    assert gl.time_steps_gap_text(gl.time_step_counts(result)) == "4 of 6 time steps without a usable result (4 missing)"


def test_without_the_period_of_the_run_or_on_another_step_nothing_is_added():
    result = tr._result("REF", [("line", "L1", [50.0, 60.0])])
    assert gl.time_step_counts(result)[0] == 2
    assert gl.edge_steps(result["hours"], (result["hours"][0] * H - H, result["hours"][0] * H + 9 * H, 900.0)) == (0, 0)
    assert gl.edge_steps(result["hours"], None) == (0, 0)


# ---------------------------------------------------------------------------
# An intensity with time steps without a value is a lower bound
# ---------------------------------------------------------------------------
def test_an_intensity_of_an_element_with_steps_without_a_value_is_called_a_lower_bound():
    results = _compared([("line", "L1", [110.0, None, 50.0])], [("line", "L1", [120.0, None, 50.0])])
    payload = gl.empty_payload()
    gl._intensities(payload, results)
    row = payload["ScriptedIntensity"][0]
    assert row["case_text"] == "20.0 PP·h" and row["ref_text"] == "10.0 PP·h"
    assert row["bound_text"] == "a lower bound: REF 1 time step(s) without a value, case 1 time step(s) without a value"
    complete = _compared([("line", "L1", [110.0, 50.0])], [("line", "L1", [120.0, 50.0])])
    payload = gl.empty_payload()
    gl._intensities(payload, complete)
    assert payload["ScriptedIntensity"][0]["bound_text"] == ""


# ---------------------------------------------------------------------------
# Margins: coincident change against REF, n-1 margins per element
# ---------------------------------------------------------------------------
def test_the_margin_change_is_coincident_not_the_difference_of_two_minima():
    # REF is highest at the first step (90 %), the case at the second (95 %, REF 50 % then): the margin at the same
    # time step shrinks by 45 %-points, the difference of the lowest margins is only 5.
    results = _compared([("line", "L1", [90.0, 50.0])], [("line", "L1", [90.0, 95.0])])
    payload = gl.empty_payload()
    summary = gl._margins(payload, results)
    row = payload["ScriptedMargins"][0]
    assert row["level"] == "n-0" and row["status"] == "REDUCED"
    assert row["change_text"].startswith("-45.0 %-points at the same time step")
    assert summary["C1"]["reduced"] == 1


def test_no_reduction_where_the_case_equals_ref_at_the_same_time():
    results = _compared([("line", "L1", [95.0, 50.0])], [("line", "L1", [95.0, 50.0])])
    payload = gl.empty_payload()
    gl._margins(payload, results)
    row = payload["ScriptedMargins"][0]
    assert row["status"] == "LOW" and row["change_text"].startswith("+0.0 %-points at the same time step")


def test_the_registers_list_the_smallest_n1_margin_of_every_element_close_to_its_threshold():
    meta = {"elements": {"E1": "Line E1", "E2": "Line E2"}, "contingencies": {"K1": "Outage K1"},
            "categories": {"E1": "line", "E2": "line"}, "grids": {"E1": "North"}, "nominal_kv": {}}
    stats = {"level": gl.N1_PRIME, "meta": meta, "element_extremes": {
        "E1": {("loading", "scenario"): (-5.0, 95.0, 1760486400.0, "K1"),
               ("loading", "reference"): (-15.0, 85.0, 1760486400.0, "K1")},
        "E2": {("loading", "scenario"): (-40.0, 60.0, 1760486400.0, "K1")}}}
    case = {"id": "C1", "name": "Case 1", "n1": {"status": "EVALUATED", "statistics": stats}}
    rows = [row for _rank, _name, row in gl._n1_margins(case)]
    assert [row["element_name"] for row in rows] == ["Line E1"], "E2 lies far from its threshold"
    row = rows[0]
    assert (row["level"], row["criterion"], row["status"], row["location_text"]) == (
        gl.N1_PRIME, "thermal", "REDUCED", "North")
    assert (row["ref_text"], row["case_text"]) == ("+15.0 %-points", "+5.0 %-points")
    assert "other times or contingencies" in row["change_text"] and "Outage K1" in row["time_text"]
