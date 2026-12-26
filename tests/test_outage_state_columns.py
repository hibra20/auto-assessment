"""Outage states: the highest and lowest values of each state and what of it was calculated, compared and screened."""

from __future__ import annotations

from test_tabular_report import START_HOUR, TIMES, _n1_entry, _n1_side, _report, _row, _run

CALM = [("line", "L1", [50.0, 60.0, 90.0, 95.0]), ("transformer", "T1", [40.0, 41.0, 42.0, 43.0]),
        ("voltage", "Bus", [1.0, 1.0, 1.0, 1.0])]
BUSY = [("line", "L1", [50.0, 60.0, 101.0, 112.4]), ("transformer", "T1", [40.0, 77.0, 42.0, 43.0]),
        ("voltage", "Bus", [1.0, 0.97, 1.02, 1.0])]
ALL = ("n-0", "n-1", "(n-1)'")


def _state(counters=None, scenario=None):
    results, plans = _run(CALM, {"C1": (BUSY, (0, 4))}, counters)
    if scenario is not None:
        results[1]["n1"] = _n1_entry(plans[0], _n1_side(), scenario)
    payload = _report(results, plans, ALL if scenario is not None else ("n-0",))
    return _row(payload, "ScriptedOutageStates", case_name="Case C1")


def test_a_state_has_its_highest_loadings_and_its_voltage_range_before_and_after_a_contingency():
    row = _state(scenario=_n1_side({TIMES[0]: 110.0, TIMES[1]: 90.0}))

    assert (row["max_line_text"], row["max_transformer_text"]) == ("112.4 % L1", "77.0 % T1")
    assert (row["min_voltage_text"], row["max_voltage_text"]) == ("0.970 p.u. Bus", "1.020 p.u. Bus")
    assert row["nminus_max_line_text"] == "110.0 % L1"
    assert row["nminus_max_transformer_text"] == row["nminus_min_voltage_text"] == "no value recorded"


def test_a_state_says_apart_what_was_calculated_compared_and_screened():
    row = _state(scenario=_n1_side({TIMES[0]: 110.0}))
    assert (row["valid_steps_text"], row["n0_quality_text"], row["nminus_quality_text"]) == (
        "4 of 4", "complete", "complete")
    assert row["comparability_text"] == "(n-0)': 4 of 4 time steps comparable; (n-1)': every value compared"
    assert row["screening_text"] == "full AC"

    gaps = _state({"C1": {"nonconverged_rows": [2]}}, scenario=_n1_side(unreadable=(TIMES[1],)))
    assert (gaps["valid_steps_text"], gaps["n0_quality_text"]) == ("3 of 4", "incomplete: 3 of 4 time steps usable")
    assert gaps["comparability_text"].startswith("(n-0)': 3 of 4 time steps comparable")
    assert gaps["nminus_quality_text"].startswith("incomplete: ") and "not evaluated" in gaps["nminus_quality_text"]


def test_without_n1_the_n1_columns_say_so_and_never_complete():
    row = _state()
    assert {row[name] for name in ("nminus_max_line_text", "nminus_quality_text", "screening_text")} == {
        "not calculated"}
    assert row["comparability_text"] == "(n-0)': 4 of 4 time steps comparable"
    assert row["n0_quality_text"] == "complete"


def test_a_state_names_the_elements_that_are_beyond_a_limit_in_it():
    calm = [("line", "L1", [50.0] * 6), ("line", "L2", [50.0] * 6)]
    results, plans = _run(calm, {"C1": ([("line", "L1", [50.0, 110.0, 50.0, 50.0, 50.0, 50.0]),
                                         ("line", "L2", [50.0] * 6)], (0, 5))})
    at = lambda hour: (START_HOUR + hour) * 3600.0
    members = [{"key": "A", "id": "A", "name": "A", "equipment_name": "A", "window": (at(0), at(3))}]
    plans[0].update(members=members, windows={"A": (at(0), at(3))})
    [row] = _report(results, plans)["ScriptedOutageStates"]
    assert row["elements_text"] == "new: L1"
    assert row["nminus_elements_text"] == "not calculated"
    assert len(row["element_keys"].split("\n")) == 1 and "L1" in row["element_keys"]
