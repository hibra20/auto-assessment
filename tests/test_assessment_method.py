"""The technical verdict per planning case and the vertical comparisons of the four network states.

Verdict rules (VERDICT_RULES_VERSION): NEW and WORSENED are not admissible, incomplete or not comparable results are
not conclusive, remaining PRE-EXISTING or IMPROVED violations are conditionally admissible, OK and RESOLVED are
admissible; one element is never offset against another, and no verdict is an operational release. A vertical
comparison counts only comparable study times, elements and criteria. Synthetic data only; no PowerFactory.
"""

from __future__ import annotations

import pytest

import test_tabular_report as tr

gl = tr.gl


@pytest.fixture(autouse=True)
def _defaults():
    gl.reset_settings()
    yield
    gl.reset_settings()


def _case(reference_series, case_series, counters=None, checks=None, n1=None):
    reference = tr._result("REF", reference_series)
    case = tr._result("C1", case_series)
    if counters:
        case["counters"] = counters
    gl.compare_case(case, reference, [(reference["hours"][0] * 3600.0, (reference["hours"][-1] + 1) * 3600.0)])
    case["outage_checks"] = checks or [("Outage A", gl.OUTAGE_APPLIED, "without load in its window: L0")]
    if n1 is not None:
        case["n1"] = n1
    results = gl.judge_cases([reference, case])
    return results, results[1]


def _n1(events=None, coverage=None):
    stats = {"level": gl.N1_PRIME, "events": events or {}, "critical": {"line": 0},
             "coverage": dict({"times_calculated": 4, "times_requested": 4}, **(coverage or {}))}
    return {"status": "EVALUATED", "statistics": stats}


# ---------------------------------------------------------------------------
# Technical verdict
# ---------------------------------------------------------------------------
def test_a_new_violation_is_not_admissible():
    results, case = _case([("line", "L1", [50.0] * 4)], [("line", "L1", [50.0, 110.0, 50.0, 50.0])])
    verdict, reasons, scope = gl.technical_verdict(results, case)
    assert (verdict, scope) == (gl.VERDICT_NOT_ADMISSIBLE, "n-0'")
    assert reasons == ["n-0': 1 NEW element(s)"]


def test_a_new_violation_is_never_offset_by_an_element_that_improves():
    results, case = _case([("line", "L1", [50.0] * 4), ("line", "L2", [120.0] * 4)],
                          [("line", "L1", [50.0, 110.0, 50.0, 50.0]), ("line", "L2", [80.0] * 4)])
    assert gl.technical_verdict(results, case)[0] == gl.VERDICT_NOT_ADMISSIBLE


def test_a_remaining_violation_is_conditionally_admissible():
    results, case = _case([("line", "L1", [120.0] * 4)], [("line", "L1", [120.0] * 4)])
    verdict, reasons, _scope = gl.technical_verdict(results, case)
    assert verdict == gl.VERDICT_CONDITIONAL
    assert reasons == ["n-0': 1 PRE-EXISTING element(s) with a remaining violation"]


def test_ok_and_resolved_are_technically_admissible():
    results, case = _case([("line", "L1", [120.0] * 4), ("line", "L2", [50.0] * 4)],
                          [("line", "L1", [80.0] * 4), ("line", "L2", [50.0] * 4)])
    verdict, reasons, _scope = gl.technical_verdict(results, case)
    assert verdict == gl.VERDICT_ADMISSIBLE
    assert reasons == ["no NEW, WORSENED or remaining violation in the assessed states"]


def test_incomplete_results_are_not_conclusive_but_a_certain_violation_stays_not_admissible():
    results, case = _case([("line", "L1", [50.0] * 4)], [("line", "L1", [60.0] * 4)],
                          counters={"convergence_unknown_rows": [2]})
    verdict, reasons, _scope = gl.technical_verdict(results, case)
    assert verdict == gl.VERDICT_NOT_CONCLUSIVE and "1 without a convergence flag" in reasons[0]
    results, case = _case([("line", "L1", [50.0] * 4)], [("line", "L1", [110.0, 60.0, 60.0, 60.0])],
                          counters={"nonconverged_rows": [2]})
    verdict, reasons, _scope = gl.technical_verdict(results, case)
    assert verdict == gl.VERDICT_NOT_ADMISSIBLE
    assert any("incomplete" in reason for reason in reasons), "the open point is named, not hidden"


@pytest.mark.parametrize("n1, expected", [
    (_n1(events={"NEW": 2}), gl.VERDICT_NOT_ADMISSIBLE),
    (_n1(events={"WORSENED": 1}, coverage={"pairs_failed": 3}), gl.VERDICT_NOT_ADMISSIBLE),
    (_n1(coverage={"cells_quality": {"NOT_EVALUATED": 5}}), gl.VERDICT_NOT_CONCLUSIVE),
    (_n1(events={"PRE_EXISTING": 4, "IMPROVED": 1}), gl.VERDICT_CONDITIONAL),
    (_n1(events={"RESOLVED": 2, "OK": 100}), gl.VERDICT_ADMISSIBLE),
    ({"status": "NOT EVALUATED", "reason": "no result object"}, gl.VERDICT_NOT_CONCLUSIVE),
])
def test_the_contingency_findings_enter_the_verdict(n1, expected):
    results, case = _case([("line", "L1", [50.0] * 4)], [("line", "L1", [60.0] * 4)], n1=n1)
    verdict, _reasons, scope = gl.technical_verdict(results, case)
    assert verdict == expected
    if n1.get("status") == "EVALUATED":
        assert scope == "n-0', (n-1)'"


@pytest.mark.parametrize("status, expected", [(gl.OUTAGE_NO_EFFECT, gl.VERDICT_NOT_CONCLUSIVE),
                                              (gl.OUTAGE_UNCHECKED, gl.VERDICT_CONDITIONAL),
                                              (gl.OUTAGE_EFFECT, gl.VERDICT_ADMISSIBLE)])
def test_the_effect_of_the_planned_outage_enters_the_verdict(status, expected):
    results, case = _case([("line", "L1", [50.0] * 4)], [("line", "L1", [60.0] * 4)],
                          checks=[("Outage A", status, "reason")])
    assert gl.technical_verdict(results, case)[0] == expected


def test_without_a_reference_no_case_is_conclusive():
    case = tr._result("C1", [("line", "L1", [60.0] * 4)])
    verdict, reasons, scope = gl.technical_verdict([case], case)
    assert (verdict, scope) == (gl.VERDICT_NOT_CONCLUSIVE, "none")
    assert "no reference" in reasons[0]


def test_the_summary_names_every_verdict_with_its_cases_and_the_rules_version():
    payload = {"ScriptedStateMatrix": [{"case_name": "A", "technical_verdict": gl.VERDICT_NOT_ADMISSIBLE},
                                       {"case_name": "B", "technical_verdict": gl.VERDICT_CONDITIONAL},
                                       {"case_name": "C", "technical_verdict": gl.VERDICT_NOT_ADMISSIBLE}]}
    assert gl.verdict_summary(payload) == (
        "Technical verdict per planning case (rules {}, each case on its own, no operational release): A, C NOT "
        "ADMISSIBLE; B CONDITIONALLY ADMISSIBLE. ".format(gl.VERDICT_RULES_VERSION))


# ---------------------------------------------------------------------------
# Vertical comparison n-0 -> n-1 and n-0' -> (n-1)'
# ---------------------------------------------------------------------------
def _vertical_inputs(n1_times_offset=0.0):
    """A QDS result with a line and a node over the limit at the second step, and (n-1)' statistics at its steps."""
    result = tr._result("C1", [("line", "\\P\\L1", [50.0, 110.0, 50.0]), ("voltage", "\\P\\N1", [1.0, 0.92, 1.0]),
                               ("line", "\\P\\L2", [50.0, 50.0, 50.0])])
    keys = {item["element_name"]: item["key"] for item in result["item_by_key"].values()}
    moments = [hour * 3600.0 + n1_times_offset for hour in result["hours"]]
    rows = [{"time": moments[0], "critical_set": {keys["\\P\\L2"]}, "reference_set": set()},
            {"time": moments[1], "critical_set": {keys["\\P\\L1"], keys["\\P\\N1"], keys["\\P\\L2"]},
             "reference_set": {keys["\\P\\N1"]}},
            {"time": moments[2], "critical_set": set(), "reference_set": set()}]
    stats = {"level": gl.N1_PRIME, "meta": {"categories": {keys["\\P\\L1"]: "line", keys["\\P\\L2"]: "line",
                                                           keys["\\P\\N1"]: "voltage"}},
             "time_criticality": rows}
    return result, {"status": "EVALUATED", "statistics": stats}


def test_loading_is_not_compared_vertically_against_the_powerfactory_rating():
    result, entry = _vertical_inputs()
    text = gl.vertical_comparison(result, entry, True)
    assert text.startswith("3 of 3 study times, 1 elements (nodes): 0 critical only with a contingency, "
                           "1 critical already without one")
    assert "loading not comparable: n-1 uses the PowerFactory rating" in text


def test_with_equal_limits_loading_is_compared_at_the_same_study_times():
    gl.activate_settings({"n1_limit_mode": gl.N1_LIMITS_GLOBAL, "n1_limit_global": 100.0})
    result, entry = _vertical_inputs()
    text = gl.vertical_comparison(result, entry, True)
    # L2 is critical only with a contingency; L1 and N1 are already critical in n-0' at that study time.
    assert text == ("3 of 3 study times, 3 elements (lines, transformers, nodes): 1 critical only with a contingency, "
                    "2 critical already without one")
    reference_text = gl.vertical_comparison(result, entry, False)
    assert reference_text.endswith("0 critical only with a contingency, 1 critical already without one")


def test_a_different_global_limit_is_no_comparable_criterion():
    gl.activate_settings({"n1_limit_mode": gl.N1_LIMITS_GLOBAL, "n1_limit_global": 120.0})
    result, entry = _vertical_inputs()
    assert "the global n-1 limit 120 % or its tolerance differs" in gl.vertical_comparison(result, entry, True)


def test_study_times_that_are_no_qds_step_are_not_compared():
    result, entry = _vertical_inputs(n1_times_offset=600.0)
    assert gl.vertical_comparison(result, entry, True) == (
        "not comparable: no (n-1)' study time is a QDS time step with a usable result")


def test_unusable_qds_steps_are_not_compared():
    result, entry = _vertical_inputs()
    result["counters"] = {"nonconverged_rows": [1]}
    assert gl.vertical_comparison(result, entry, True).startswith("2 of 3 study times")


def test_a_missing_state_is_named_instead_of_compared():
    result, _entry = _vertical_inputs()
    assert gl.vertical_comparison(result, None, True) == "not comparable: (n-1)' not requested"
    assert gl.vertical_comparison(result, {"status": "NOT EVALUATED"}, False) == "not comparable: n-1 not evaluated"
    assert gl.vertical_comparison(None, _entry, True) == "not comparable: no QDS result"


def test_n1_outside_the_windows_where_n0_shows_an_effect_is_a_condition():
    results, case = _case([("line", "L1", [50.0] * 4)], [("line", "L1", [60.0] * 4)], n1=_n1())
    case["outage_persistence"] = [("Outage A", 2.0, 2.0, "t", "")]
    verdict, reasons, _scope = gl.technical_verdict(results, case)
    assert verdict == gl.VERDICT_CONDITIONAL
    assert reasons == ["(n-1)': not assessed outside the outage windows, where n-0' differs from REF for 2.00 h "
                       "(spill-over 0.00 h, lasting after a window 2.00 h)"]
