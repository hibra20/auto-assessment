"""Missing values, missing time steps and incomplete results never count as a measurement or as a good result.

A value without a result is no value, never zero; a time step missing from the axis of a QDS belongs to no row;
a state without a violation but with missing results is INCOMPLETE, never within limits; an unknown reference value
proves no worsening. Synthetic data only; no PowerFactory.
"""

from __future__ import annotations

import pytest

import test_cases as tc
import test_tabular_report as tr

gl = tc.gl


@pytest.fixture(autouse=True)
def _defaults():
    gl.reset_settings()
    yield
    gl.reset_settings()


# ---------------------------------------------------------------------------
# Time grid
# ---------------------------------------------------------------------------
def test_a_missing_time_step_is_not_counted_for_the_step_before_it():
    hours = [0.0, 1.0, 4.0, 5.0]
    assert gl.nominal_step(hours) == 1.0
    assert gl.row_steps(hours) == [1.0, 1.0, 1.0, 1.0], "hours 2 and 3 are missing, hour 1 stands for one hour"
    assert gl.axis_gap_rows(hours) == {1}


def test_an_axis_without_a_regular_grid_keeps_each_step_up_to_the_next_row():
    hours = [0.0, 1.0, 1.25, 3.25]
    assert gl.nominal_step(hours) == 0.0
    assert gl.row_steps(hours) == [1.0, 0.25, 2.0, 2.0] and gl.axis_gap_rows(hours) == set()


def test_a_regular_axis_has_no_gap_and_a_small_jitter_is_none():
    assert gl.axis_gap_rows([0.0, 1.0, 2.0, 3.0]) == set()
    assert gl.row_steps([0.0, 1.0, 2.0, 3.0]) == [1.0] * 4
    assert gl.axis_gap_rows([0.0, 1.0, 2.0, 3.2, 4.2, 5.2]) == set()


def test_expected_present_flagged_unknown_and_unvalued_time_steps_are_counted_apart():
    result = {"hours": [0.0, 1.0, 4.0, 5.0, 6.0, 7.0],
              "counters": {"nonconverged_rows": [3], "convergence_unknown_rows": [4], "unvalued_rows": [5]}}
    counts = gl.time_step_counts(result)
    assert counts == (8, 6, 1, 1, 1) and gl.usable_steps(counts) == 3
    assert gl.time_steps_gap_text(counts) == (
        "5 of 8 time steps without a usable result (2 missing, 1 not converged (b:noconv flag), 1 convergence not "
        "recorded, 1 converged without any branch value)")
    assert gl.time_step_counts({"hours": []}) == (0, 0, 0, 0, 0)


def test_window_coverage_does_not_count_missing_time_steps():
    hours = [0.0, 1.0, 4.0, 5.0]
    window = [(0.0, 6.0 * 3600.0)]
    assert gl.window_coverage(hours, gl.row_steps(hours), window) == pytest.approx(4.0 / 6.0)


# ---------------------------------------------------------------------------
# Episodes and durations
# ---------------------------------------------------------------------------
def test_a_missing_time_step_ends_an_episode():
    item = {"category": "line", "element_name": "L1"}
    findings = [(row, gl.STATUS_NEW, 105.0, 90.0) for row in (0, 1, 2, 3)]
    steps = gl.row_steps([0.0, 1.0, 4.0, 5.0])
    episodes = gl.build_episodes(item, findings, steps, gaps={1})
    assert [(episode["start_row"], episode["end_row"], episode["hours"]) for episode in episodes] == [
        (0, 1, 2.0), (2, 3, 2.0)]


def test_a_case_episode_does_not_bridge_missing_time_steps():
    reference = tr._result("REF", [("line", "L1", [50.0] * 4)])
    case = tr._result("C1", [("line", "L1", [101.0, 102.0, 103.0, 104.0])])
    for result in (reference, case):
        result["hours"] = [result["hours"][0] + offset for offset in (0.0, 1.0, 4.0, 5.0)]
    window = (reference["hours"][0] * 3600.0, (reference["hours"][-1] + 1) * 3600.0)
    gl.compare_case(case, reference, [window])
    [record] = case["comparison"]["line"]
    assert [(episode["start_row"], episode["end_row"]) for episode in record["episodes"]] == [(0, 1), (2, 3)]
    assert record["caused_hours"] == pytest.approx(4.0), "four hours with a result, not six"


# ---------------------------------------------------------------------------
# Outage effectiveness and persistence
# ---------------------------------------------------------------------------
def test_missing_values_are_no_measurement_of_zero_load():
    assert gl._magnitude(gl.MISSING) is None and gl._magnitude(None) is None and gl._magnitude(-5.0) == 5.0
    assert gl._without_load(0.2) is True and gl._without_load(50.0) is False and gl._without_load(gl.MISSING) is None


def test_a_component_without_values_in_its_window_is_no_proof_that_the_outage_took_effect():
    plan = tc._effect_plan([tc.LINE_KEY])
    case = tc._effect_result("OUT01", {"L-220 Nordring": [76, None, None, 82, 88, 84]})
    [(_name, status, reason)] = gl.outage_effects(case, tc._effect_result("REF"), plan)
    assert status != gl.OUTAGE_APPLIED
    assert status == gl.OUTAGE_UNCHECKED and "with a value in the case and REF" in reason, reason


def test_steps_without_a_value_beside_steps_without_load_are_named_and_not_counted():
    plan = tc._effect_plan([tc.LINE_KEY])
    case = tc._effect_result("OUT01", {"L-220 Nordring": [76, 0, None, 82, 88, 84]})
    [(_name, status, reason)] = gl.outage_effects(case, tc._effect_result("REF"), plan)
    assert status == gl.OUTAGE_APPLIED
    assert "1 component step(s) in the window without a value" in reason


def test_a_missing_value_after_the_window_ends_the_persistence_stretch():
    plan = tc._effect_plan([tc.LINE_KEY])
    case = tc._effect_result("OUT01", {"L-220 Nordring": [76, 0, 0, None, 0, 84]})
    [(_name, stretch, total, _until, _back)] = gl.outage_persistence(case, tc._effect_result("REF"), plan)
    assert stretch == 0.0, "the first step after the window has no value: nothing is known to last"
    assert total == pytest.approx(1.0), "only the step with a value and without load counts"


# ---------------------------------------------------------------------------
# Verdicts with incomplete results
# ---------------------------------------------------------------------------
FIGURES_OK = {"line": 0, "transformer": 0, "node": 0, "max_loading": 80.0, "voltage": (0.98, 1.02)}


def test_an_n0_state_without_violation_but_with_missing_time_steps_is_incomplete():
    status, text = gl._n0_state(FIGURES_OK, "whole simulated period", (6, 4, 1, 0, 0))
    assert status == gl.STATE_INCOMPLETE
    assert "3 of 6 time steps without a usable result (2 missing, 1 not converged (b:noconv flag))" in text
    assert gl._n0_state(FIGURES_OK, "whole simulated period", (6, 6, 0, 0, 0))[0] == gl.STATE_WITHIN
    assert gl._n0_state(FIGURES_OK, "p", (6, 6, 0, 1, 0))[0] == gl.STATE_INCOMPLETE, "unknown convergence"
    assert gl._n0_state(FIGURES_OK, "p", (6, 6, 0, 0, 1))[0] == gl.STATE_INCOMPLETE, "converged without values"
    assert gl._n0_state(dict(FIGURES_OK, line=1), "p", (6, 4, 1, 0, 0))[0] == gl.STATE_VIOLATION, "a violation is certain"


def _n1_stats(events=None, critical=None, coverage=None, times=(4, 4)):
    return {"level": gl.N1_PRIME, "events": events or {}, "critical": critical or {"line": 0},
            "coverage": dict({"times_calculated": times[0], "times_requested": times[1]}, **(coverage or {}))}


def test_an_n1_state_with_failed_or_missing_cells_is_incomplete_not_within_limits():
    entry = {"status": "EVALUATED", "statistics": _n1_stats(coverage={"cells_quality": {"NOT_EVALUATED": 3}})}
    status, text, _stats = gl._n1_state(entry, True)
    assert status == gl.STATE_INCOMPLETE and "3 cell(s) NOT EVALUATED" in text
    entry = {"status": "EVALUATED", "statistics": _n1_stats(times=(3, 4))}
    assert gl._n1_state(entry, True)[0] == gl.STATE_INCOMPLETE
    entry = {"status": "EVALUATED", "statistics": _n1_stats(coverage={"cells_quality": {"NOT_APPLICABLE": 9}})}
    assert gl._n1_state(entry, True)[0] == gl.STATE_WITHIN, "a contingency that does not apply is no gap"


def test_the_prime_verdict_is_never_positive_with_incomplete_results():
    incomplete = {"pairs_failed": 1}
    assert gl._prime_verdict(_n1_stats(coverage=incomplete)) == gl.PRIME_NOT_CONCLUSIVE
    assert gl._prime_verdict(_n1_stats(critical={"line": 2}, coverage=incomplete)) == gl.PRIME_NOT_CONCLUSIVE
    assert gl._prime_verdict(_n1_stats(events={"NEW": 1}, coverage=incomplete)) == "NEW OR WORSENED FINDINGS"
    assert gl._prime_verdict(_n1_stats()) == "NO LIMIT EXCEEDED"
    assert gl._prime_verdict(_n1_stats(critical={"line": 2})) == "VIOLATIONS REMAIN (PRE-EXISTING OR IMPROVED)"


def test_a_case_with_non_converged_steps_in_its_window_is_not_assessed_as_ok():
    reference = tr._result("REF", [("line", "L1", [50.0] * 4)])
    case = tr._result("C1", [("line", "L1", [60.0] * 4)])
    case["counters"] = {"nonconverged_rows": [2]}
    gl.compare_case(case, reference, [(reference["hours"][0] * 3600.0, (reference["hours"][-1] + 1) * 3600.0)])
    assert gl.assess_case([reference, case], case)["assessment"] == gl.ASSESSMENT_INCOMPLETE


@pytest.mark.parametrize("counter", ["nonconverged_rows", "convergence_unknown_rows", "unvalued_rows"])
def test_a_case_with_unusable_steps_in_its_window_is_not_assessed_as_ok(counter):
    reference = tr._result("REF", [("line", "L1", [50.0] * 4)])
    case = tr._result("C1", [("line", "L1", [60.0] * 4)])
    case["counters"] = {counter: [2]}
    gl.compare_case(case, reference, [(reference["hours"][0] * 3600.0, (reference["hours"][-1] + 1) * 3600.0)])
    assert case["assessment"][counter] == 1
    assert gl.assess_case([reference, case], case)["assessment"] == gl.ASSESSMENT_INCOMPLETE


def test_the_coverage_table_counts_missing_reference_time_steps():
    reference = tr._result("REF", [("line", "L1", [50.0] * 4)])
    reference["hours"] = [reference["hours"][0] + offset for offset in (0.0, 1.0, 4.0, 5.0)]
    payload = gl.empty_payload()
    gl._coverage(payload, [reference])
    [row] = payload["ScriptedCoverage"]
    assert (row["times_requested"], row["times_calculated"], row["violation"]) == (6, 4, 2)
    assert "2 of 6 time steps without a usable result (2 missing)" in row["coverage_text"]


# ---------------------------------------------------------------------------
# Intensities and margins against an unknown reference
# ---------------------------------------------------------------------------
def _without_reference_value():
    """REF has no series of L9 (not in operation the whole period), the case overloads it."""
    reference = tr._result("REF", [("line", "L1", [50.0, 50.0])])
    case = tr._result("C1", [("line", "L1", [50.0, 50.0]), ("line", "L9", [110.0, 50.0])])
    gl.compare_case(case, reference, [(reference["hours"][0] * 3600.0, (reference["hours"][-1] + 1) * 3600.0)])
    return [reference, case]


def test_an_unknown_reference_intensity_is_not_summed_as_zero_nor_called_higher():
    results = _without_reference_value()
    payload = gl.empty_payload()
    totals = gl._intensities(payload, results)
    assert totals["C1"]["over"] == [0.0, pytest.approx(10.0), 1, 0]
    [row] = payload["ScriptedIntensity"]
    assert row["ref_text"] == "-" and row["delta_text"].startswith("not comparable") and row["violation"] == 2


def test_an_unknown_reference_margin_is_no_margin_turning_negative():
    results = _without_reference_value()
    payload = gl.empty_payload()
    summary = gl._margins(payload, results)
    assert summary["C1"]["newly"] == {"thermal": 0, "voltage": 0}
    [row] = [row for row in payload["ScriptedMargins"] if row["element_name"] == "L9"]
    assert (row["status"], row["violation"]) == ("NEGATIVE", 2)
    assert row["change_text"] == "not comparable: no reference value"


def test_the_criterion_totals_name_the_elements_without_a_reference_value():
    results = gl.judge_cases(_without_reference_value())
    payload = gl.empty_payload()
    intensity = gl._intensities(payload, results)
    gl._criterion_totals(payload, results, intensity, gl._margins(gl.empty_payload(), results))
    thermal = next(row for row in payload["ScriptedCriterionTotals"] if row["criterion_group"] == "thermal")
    assert "not comparable: 1 element(s) without a REF value" in thermal["intensity_text"]
    assert "1 element(s) without a REF value not included" in thermal["intensity_text"]
