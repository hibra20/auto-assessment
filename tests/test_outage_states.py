"""Outage states: the stretches of time with one set of active planned outages, and how long violations last.

Synthetic data only; no PowerFactory.
"""

from __future__ import annotations

import pytest

from outage_assessment import settings
from outage_assessment.core.outage_states import outage_states
from outage_assessment.values import hours_text
from test_tabular_report import START_HOUR, TIMES, _n1_entry, _n1_side, _report, _run


@pytest.fixture(autouse=True)
def _defaults():
    settings.reset_settings()
    yield
    settings.reset_settings()


def test_the_time_is_split_where_the_set_of_active_outages_changes():
    states = outage_states([("A", 0, 30), ("B", 20, 50), ("C", 60, 70)], 0, 100)
    assert states == [(0, 20, (0,)), (20, 30, (0, 1)), (30, 50, (1,)), (60, 70, (2,))]


def test_outages_that_follow_each_other_directly_stay_two_states_and_open_windows_run_to_the_bounds():
    assert outage_states([("A", 0, 10), ("B", 10, 20)], 0, 40) == [(0, 10, (0,)), (10, 20, (1,))]
    assert outage_states([("A", None, 10), ("B", 30, None)], 0, 40) == [(0, 10, (0,)), (30, 40, (1,))]
    assert outage_states([], 0, 40) == []


def _two_outages(values, **n1):
    """One case with the outages A (hours 0-3) and B (hours 2-5) and line L1 with `values` in the case."""
    calm = [("line", "L1", [50.0] * len(values))]
    results, plans = _run(calm, {"C1": ([("line", "L1", values)], (0, 5))})
    at = lambda hour: (START_HOUR + hour) * 3600.0
    members = [{"key": name, "id": name, "name": name, "equipment_name": "line " + name, "window": window}
               for name, window in (("A", (at(0), at(3))), ("B", (at(2), at(5))))]
    plans[0].update(members=members, windows={member["key"]: member["window"] for member in members})
    if n1:
        results[1]["n1"] = _n1_entry(plans[0], _n1_side(n1.get("reference")), _n1_side(n1.get("scenario")))
        results[1]["n1"]["requested_times"] = list(TIMES)
        return _report(results, plans, ("n-0", "n-1", "(n-1)'"))
    return _report(results, plans)


def test_each_state_names_its_outages_and_what_is_beyond_a_limit_in_it():
    rows = _two_outages([50.0, 50.0, 110.0, 120.0, 50.0, 50.0])["ScriptedOutageStates"]
    assert [(row["outage_text"], row["duration_text"], row["step_count_text"]) for row in rows] == [
        ("A", hours_text(2.0), "2"), ("A, B", hours_text(1.0), "1"), ("B", hours_text(2.0), "2")]
    assert [row["outage_count_text"] for row in rows] == ["1", "2", "1"]
    assert rows[1]["equipment_text"] == "line A, line B"
    assert [row["violation_text"] for row in rows] == [
        "none", "1 element, " + hours_text(1.0), "1 element, " + hours_text(1.0)]
    assert [row["caused_text"] for row in rows] == ["none", "1 new", "1 new"]
    assert [row["violation"] for row in rows] == [0, 1, 1]
    assert rows[0]["nminus_time_count_text"] == "not calculated"


def test_the_durations_of_a_case_count_every_hour_once():
    [row] = _two_outages([50.0, 50.0, 110.0, 120.0, 50.0, 50.0])["ScriptedDurations"]
    assert row["case_name"] == "Case C1"
    assert row["period_text"] == hours_text(6.0)
    assert row["outage_window_text"] == hours_text(5.0), "the hour with both outages counts once"
    assert row["violation_hours_text"] == row["new_hours_text"] == hours_text(2.0)
    assert row["worsened_hours_text"] == hours_text(0.0)
    assert row["element_hours_text"] == hours_text(2.0)
    assert (row["period_share_text"], row["window_share_text"]) == ("33.3 %", "40.0 %")


def test_the_contingency_findings_fall_into_the_state_of_their_study_time():
    rows = _two_outages([50.0] * 6, scenario={TIMES[2]: 110.0})["ScriptedOutageStates"]
    assert rows[0]["nminus_time_count_text"] == "2" and rows[0]["nminus_violation_text"] == "none"
    assert rows[1]["nminus_violation_text"] == "1 critical study time, 1 element"
    assert rows[1]["nminus_caused_text"] == "1 new"
    assert rows[1]["contingency_name"] == "K1"
    assert rows[1]["violation"] == 1


def test_outage_bounds_between_two_time_steps_are_shown_as_they_are_and_a_state_without_a_step_says_so():
    calm = [("line", "L1", [50.0] * 6)]
    results, plans = _run(calm, {"C1": (calm, (0, 5))})
    at = lambda hour: (START_HOUR + hour) * 3600.0
    members = [{"key": name, "id": name, "name": name, "equipment_name": name, "window": window}
               for name, window in (("A", (at(0.5), at(2.25))), ("B", (at(2.25), at(2.75))))]
    plans[0].update(members=members, windows={member["key"]: member["window"] for member in members})

    rows = _report(results, plans)["ScriptedOutageStates"]

    assert [(row["outage_text"], row["duration_text"]) for row in rows] == [
        ("A", hours_text(1.75)), ("B", hours_text(0.5))]
    assert rows[1]["step_count_text"] == "0, shorter than a time step"
    assert rows[1]["violation_text"] == "none"


def test_elements_events_episodes_steps_and_contingencies_are_counted_apart():
    [row] = _two_outages([50.0, 50.0, 110.0, 120.0, 50.0, 110.0],
                         scenario={TIMES[1]: 110.0, TIMES[2]: 110.0})["ScriptedDurations"]
    assert row["affected_elements_text"] == "1"
    assert row["events_text"] == "3", "one element at three time steps"
    assert row["episodes_text"] == "2", "two stretches without a step in between"
    assert row["critical_steps_text"] == "3"
    assert row["nminus_contingency_count_text"] == "1"
