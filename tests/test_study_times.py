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
    found = study_times.report_study_times([_case({"method": "E", "hours": hours})], [])
    assert [(row["level"], row["topology"], row["off"], row["counts"], row["states"]) for row in found] == [
        ("n-1", "A", [], [5, 4], ["part", "part"]),
        (PRIME, "A", [], [5], ["part"]),
        (PRIME, "B", ["FS L2 (L2)"], [3], ["open"])]
    assert [len(row["times"]) for row in found] == [2, 1, 1] and found[0]["method"] == "Flow estimate"


def test_a_fixed_outage_is_part_of_the_topology_of_both_sides_and_without_an_estimate_nothing_is_claimed():
    hours = [("n-1", 11 * HOUR, 4, "all"), (PRIME, 11 * HOUR, 3, "all")]
    found = study_times.report_study_times([_case({"method": "full", "hours": hours})], [_record("fixed", "L9", 0, 100)])
    assert [(row["level"], row["topology"], row["off"], row["estimate"]) for row in found] == [
        ("n-1", "A", ["FS L9 (L9)"], None), (PRIME, "B", ["FS L9 (L9)", "FS L2 (L2)"], None)]
    assert {row["method"] for row in found} == {"full AC"}


def test_a_case_without_n1_has_no_study_times():
    assert study_times.report_study_times([{"id": "REF", "name": "Reference"}, _case(None)], []) == []


NAMES = {"k1": "N-1 one", "k2": "N-1 two", "kg": "N-1 generator"}
TEN, ELEVEN, TWELVE, ONE = (hour * HOUR for hour in (10, 11, 12, 13))


def _group(ranking, fallback=None, unusable=(), moments=(TEN, ELEVEN, TWELVE, ONE)):
    scores = {TEN: (130.0, 30.0, "k2", "Line B"), ELEVEN: (104.5, 4.5, "k1", "Trafo C"),
              TWELVE: (90.0, -10.0, "k1", "Line A"), ONE: (80.0, -20.0, None, "Line A")}
    return {"level": "n-1", "side": 0, "moments": list(moments), "estimable": 3, "always": ["kg"],
            "unusable": list(unusable), "scores": {moment: scores[moment] for moment in ranking},
            "ranking": list(ranking), "chosen": list(ranking[:1]) or list(moments), "fallback": fallback or {}}


def _hours_of(entry_parts, moments=(TEN, ELEVEN, TWELVE, ONE)):
    entry = dict({"method": "E", "hours": [("n-1", moment, 0, "part") for moment in moments], "names": NAMES},
                 **entry_parts)
    [row] = study_times.report_study_times([_case(entry)], [])
    return row["estimate"]


def test_every_topology_lists_all_its_study_times_why_one_was_selected_and_the_outages_calculated_there():
    estimate = _hours_of({
        "estimate_trace": [_group([TEN, ELEVEN, TWELVE], fallback={ELEVEN: 1}, unusable=[ONE])],
        "calculated": {"n-1": {TEN: (["k1", "k2", "kg"], ["k1"]), ELEVEN: (["k1"], [])}}})

    assert (estimate["estimable"], estimate["always"], estimate["unusable"]) == (3, ["N-1 generator"], 1)
    assert [(row["position"], row["why"], row["rank"], row["value"], row["element"], row["outage"])
            for row in estimate["rows"]] == [
        (0, "worst", 1, 130.0, "Line B", "N-1 two"),
        (1, "next", 2, 104.5, "Trafo C", "N-1 one"),
        (2, "not", 3, 90.0, "Line A", "N-1 one"),
        (3, "not_flow", None, None, None, None)]
    first, second, third, last = estimate["rows"]
    assert first["calculated"] == ["N-1 generator", "N-1 one", "N-1 two"] and first["failed"] == ["N-1 one"]
    assert (second["carried"], second["calculated"], third["calculated"], last["calculated"]) == (1, ["N-1 one"], [], [])


def test_a_study_time_another_topology_selected_and_a_topology_without_flows_are_named_as_such():
    other = _hours_of({"estimate_trace": [_group([TEN, ELEVEN])],
                       "calculated": {"n-1": {TEN: (["k1"], []), ELEVEN: (["k1"], [])}}}, (TEN, ELEVEN))
    assert [row["why"] for row in other["rows"]] == ["worst", "other"]
    blind = _hours_of({"estimate_trace": [_group([], unusable=[TEN, ELEVEN], moments=(TEN, ELEVEN))],
                       "calculated": {"n-1": {TEN: (["k1"], []), ELEVEN: (["k1"], [])}}}, (TEN, ELEVEN))
    assert [row["why"] for row in blind["rows"]] == ["no_flow", "no_flow"]


def test_a_result_evaluated_again_still_shows_the_outages_calculated_at_each_study_time():
    estimate = _hours_of({"calculated": {"n-1": {TEN: (["k1", "k2"], [])}}}, (TEN, ELEVEN))
    assert [(row["why"], row["value"], row["calculated"]) for row in estimate["rows"]] == [
        ("kept", None, ["N-1 one", "N-1 two"]), ("not", None, [])]
    assert estimate["estimable"] is None


def test_without_a_selection_of_study_times_there_is_no_table_of_them():
    [row] = study_times.report_study_times([_case({"method": "full", "hours": [("n-1", 10 * HOUR, 4, "all")]})], [])
    assert row["estimate"] is None


def test_every_topology_carries_the_time_labels_the_findings_use():
    hours = [("n-1", 10 * HOUR * 1e5, 2, "all")]
    [row] = study_times.report_study_times([_case({"method": "full", "hours": hours})], [])
    assert row["stamps"] == [_format_pf_time(10 * HOUR * 1e5)]
