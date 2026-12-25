"""Which study times of which topology n-1 was calculated at, and what the flow estimate picked there."""

from __future__ import annotations

from outage_assessment.core import study_times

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
