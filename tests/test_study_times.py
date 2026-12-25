"""Which study times of which topology n-1 was calculated at, and what the flow estimate picked there."""

from __future__ import annotations

from outage_assessment.core import study_times
from outage_assessment.values import _format_pf_time

HOUR = 3600.0
PRIME = "(n-1)'"


def _record(key, equipment, first, last):
    return {"key": key, "name": "FS " + equipment, "equipment_name": equipment, "component_keys": [equipment],
            "window": (first * HOUR, last * HOUR)}


def _case(n1):
    member = _record("case", "L2", 11, 12)
    return {"id": "C1", "name": "Case 1", "n1": n1,
            "plan": {"members": [member], "windows": {"case": member["window"]}}}


def test_every_topology_lists_its_study_times_with_what_was_calculated_there():
    hours = [("n-1", 10 * HOUR, 5, "part"), ("n-1", 11 * HOUR, 4, "part"),
             (PRIME, 10 * HOUR, 5, "part"), (PRIME, 11 * HOUR, 3, "open")]
    found = study_times.report_study_times(
        [_case({"method": "E", "estimated": {10 * HOUR: 2}, "hours": hours})], [])
    assert [(row["level"], row["topology"], row["off"], row["counts"], row["states"], row["found"])
            for row in found] == [
        ("n-1", "A", [], [5, 4], ["part", "part"], [2, 0]),
        (PRIME, "A", [], [5], ["part"], [2]),
        (PRIME, "B", ["FS L2 (L2)"], [3], ["open"], [0])]
    assert [len(row["times"]) for row in found] == [2, 1, 1] and found[0]["method"] == "Flow estimate"


def test_a_fixed_outage_is_part_of_the_topology_of_both_sides_and_without_an_estimate_nothing_is_claimed():
    hours = [("n-1", 11 * HOUR, 4, "all"), (PRIME, 11 * HOUR, 3, "all")]
    found = study_times.report_study_times([_case({"method": "full", "hours": hours})], [_record("fixed", "L9", 0, 100)])
    assert [(row["level"], row["topology"], row["off"], row["found"]) for row in found] == [
        ("n-1", "A", ["FS L9 (L9)"], None), (PRIME, "B", ["FS L9 (L9)", "FS L2 (L2)"], None)]
    assert {row["method"] for row in found} == {"full AC"}


def test_a_case_without_n1_has_no_study_times():
    assert study_times.report_study_times([{"id": "REF", "name": "Reference"}, _case(None)], []) == []


def _traced(level, moments, picked, unusable=()):
    return {"level": level, "side": 0, "moments": moments, "estimable": 3, "always": ["kg"],
            "unusable": list(unusable), "picked": picked}


def test_every_topology_says_which_outages_the_estimate_picked_when_and_because_of_which_element():
    hours = [("n-1", 10 * HOUR, 3, "part"), ("n-1", 11 * HOUR, 2, "part"), ("n-1", 12 * HOUR, 4, "part")]
    trace = [_traced("n-1", [10 * HOUR, 11 * HOUR, 12 * HOUR], {
        10 * HOUR: {"k1": (92.0, "Line A"), "k2": (130.0, "Line B")},
        11 * HOUR: {"k1": (104.5, "Trafo C")}}, unusable=[12 * HOUR])]
    entry = {"method": "E", "hours": hours, "estimate_trace": trace,
             "names": {"k1": "N-1 one", "k2": "N-1 two", "kg": "N-1 generator"}}
    [row] = study_times.report_study_times([_case(entry)], [])
    estimate = row["estimate"]
    assert (estimate["estimable"], estimate["always"], estimate["unusable"]) == (3, ["N-1 generator"], 1)
    assert (estimate["pairs"], estimate["picked_pairs"]) == (6, 3), "3 outages at the 2 usable study times"
    assert estimate["rows"] == [
        {"outage": "N-1 two", "element": "Line B", "value": 130.0, "worst": 0, "at": [0]},
        {"outage": "N-1 one", "element": "Trafo C", "value": 104.5, "worst": 1, "at": [0, 1]}]


def test_without_a_trace_nothing_is_said_about_picks():
    [row] = study_times.report_study_times([_case({"method": "full", "hours": [("n-1", 10 * HOUR, 4, "all")]})], [])
    assert row["estimate"] is None


def test_every_topology_carries_the_time_labels_the_findings_use():
    hours = [("n-1", 10 * HOUR * 1e5, 2, "all")]
    [row] = study_times.report_study_times([_case({"method": "full", "hours": hours})], [])
    assert row["stamps"] == [_format_pf_time(10 * HOUR * 1e5)]
