"""The distributions and courses of the HTML report: complete, missing values apart, the outages beside the reference."""

from __future__ import annotations

from array import array

import pytest
from test_tabular_report import _result

from outage_assessment.core import profiles

HOUR = 3600.0


def _runs(reference, case, first=1, last=3):
    ref, own = _result("REF", reference), _result("C1", case)
    start = own["hours"][0]
    own["plan"] = {"windows": {"outage": ((start + first) * HOUR, (start + last) * HOUR)}}
    return ref, own


def _table(ref, own):
    own["profile"] = profiles.run_profile(own, profiles.notable_keys(ref), ref)
    ref["profile"] = profiles.run_profile(ref, set(own["profile"]["courses"]))
    return profiles.report_profiles([ref, own])


@pytest.mark.parametrize("category, values, classes", [
    ("line", [0.0, 9.9, 10.0, 12.5, 12.9], [0, 1] + [0] * 8 + [1, 1, 0, 2]),
    ("voltage", [1.0, 1.004, 1.005], [200, 2, 1]), ("line", [profiles.MISSING], [])])
def test_every_value_falls_into_its_class_and_a_missing_one_into_none(category, values, classes):
    assert profiles.value_classes(category, values) == classes


def test_the_outages_are_compared_with_the_reference_at_the_same_time_steps():
    ref, own = _runs([("line", "L1", [90.0, 50.0, 60.0, 90.0])], [("line", "L1", [90.0, 70.0, 101.0, 90.0])])
    found = _table(ref, own)
    case = found["runs"][1]
    _low, high, _mean, hours, _at_low, at_high, classes, outages, change = case["elements"][0]
    assert change == 41.0, 'the largest change at one time step, not the difference of the highest values (31.0)'
    assert (high, hours) == (101.0, 1.0) and at_high.endswith("02:00") and sum(classes[1:]) == 4
    assert [side[1:] for side in outages] == [[70.0, 101.0], [50.0, 60.0]]
    assert case["windows"] == [[1.0, 3.0]]
    assert case["courses"][0] == [900, 700, 1010, 900]


def test_the_highest_value_of_every_step_names_its_element_and_a_gap_stays_a_gap():
    series = [("line", "L1", [10.0, None, 30.0]), ("line", "L2", [20.0, None, 5.0]),
              ("voltage", "B1", [1.0, None, 0.95]), ("voltage", "B2", [0.98, None, None])]
    ref, own = _runs(series, series)
    outer = _table(ref, own)["runs"][0]["outer"]
    assert outer["line high"] == [[200, None, 300], [1, None, 0]]
    assert outer["voltage low"] == [[9800, None, 9500], [3, None, 2]]
    assert outer["voltage high"] == [[10000, None, 9500], [2, None, 2]]


def test_a_large_run_keeps_the_courses_of_the_elements_near_their_limit(monkeypatch):
    monkeypatch.setattr(profiles, "COURSE_VALUES", 1)
    ref, own = _runs([("line", "L1", [50.0] * 4), ("line", "L2", [50.0] * 4)],
                     [("line", "L1", [50.0, 81.0, 50.0, 50.0]), ("line", "L2", [50.0] * 4)])
    runs = _table(ref, own)["runs"]
    assert [list(run["courses"]) for run in runs] == [[0], [0]], "the reference shows what the case drives up"
    assert all(len(run["elements"]) == 2 for run in runs), "every element keeps its distribution"


@pytest.mark.parametrize("pick, missing", [(max, profiles.MISSING), (min, float("inf"))])
def test_the_outermost_value_of_each_step_equals_a_comparison_element_by_element(pick, missing):
    """Ties (the first element is named), negative values, a step without any value and elements without values."""
    gap = profiles.MISSING
    columns = [[1.0, -2.0, gap, gap, 0.0], [1.0, -1.0, gap, 3.0, -0.0], [0.5, -2.0, gap, gap, 0.0]]
    values, places = profiles._outermost([{"values": array("d", column)} for column in columns], pick, missing)
    for row, step in enumerate(zip(*columns)):
        present = [(value, place) for place, value in enumerate(step) if value != gap]
        expected = pick(value for value, _ in present) if present else None
        assert values[row] == expected
        assert places[row] == next((place for value, place in present if value == expected), None)
    assert profiles._outermost([], pick, missing) == ([], [])


@pytest.mark.parametrize("category", ["line", "transformer", "voltage"])
def test_numpy_counts_the_same_classes(category):
    """Missing values, class borders, values just below them, negative values and nothing to count."""
    numpy = pytest.importorskip("numpy")
    gap = profiles.MISSING
    values = [0.0, -0.0, 0.999999, 1.0, 1.005, 1.00499999999, 9.9, 10.0, -1.5, 101.0, gap]
    values += [index / 997.0 for index in range(2000)]
    for given in (array("d", values), values, [1.0], [gap, gap], []):
        found = profiles.value_classes(category, given, numpy)
        assert found == profiles.value_classes(category, given)
        assert all(type(number) is int for number in found)


def test_the_report_is_the_same_with_and_without_numpy(monkeypatch):
    pytest.importorskip("numpy")
    series = [("line", "L1", [10.0, None, 30.0, 101.0]), ("voltage", "B1", [1.0, 1.005, None, 0.95])]
    with_numpy = _table(*_runs(series, series))
    monkeypatch.setattr(profiles, "_numpy", lambda: None)
    assert _table(*_runs(series, series)) == with_numpy


def test_the_stretches_beyond_a_limit_are_taken_from_the_unrounded_values():
    """The report splits them by time of day; they have to add up to the hours the assessment names."""
    series = [("line", "L1", [101.0, 100.0, None, 120.0]), ("line", "L2", [100.04, 101.0, 50.0, 101.0]),
              ("line", "L3", [50.0] * 4), ("voltage", "B1", [0.5, None, 1.0, 1.5])]
    ref, own = _runs(series, series)
    found = _table(ref, own)
    run = found["runs"][1]
    names = [element["name"] for element in found["elements"]]
    assert {names[number]: stretches for number, stretches in run["beyond"].items()} == {
        "L1": [0, 1, 3, 1], "L2": [0, 2, 3, 1], "B1": [0, 1, 3, 1]}
    steps = found["axes"][run["axis"]]["steps"]
    for number, stretches in run["beyond"].items():
        hours = sum(sum(steps[first:first + rows]) for first, rows in zip(stretches[::2], stretches[1::2]))
        assert hours == run["elements"][number][3]


def test_a_large_network_lists_its_most_critical_elements_and_still_counts_every_one(monkeypatch):
    monkeypatch.setattr(profiles, "REPORT_ELEMENTS", 1)
    calm = [("line", "L1", [50.0] * 4), ("line", "L2", [40.0] * 4), ("line", "L3", [30.0] * 4)]
    ref, own = _runs(calm, [("line", "L1", [50.0] * 4), ("line", "L2", [40.0, 120.0, 40.0, 40.0]),
                            ("line", "L3", [30.0, 30.0, 110.0, 30.0])])
    found = _table(ref, own)
    case = found["runs"][1]
    names = [element["name"] for element in found["elements"]]
    assert [names[number] for number in case["elements"]] == ["L2"], "the highest violating line has its own values"
    assert sorted(names[number] for number in case["beyond"]) == ["L2", "L3"], "no violation is left out"
    assert found["totals"] == {"line": 3} and found["listed"] == {"line": 1}
    (first, *counts), (low_peak, *peaks) = next(iter(case["spread"]["line"].values()))["all"]["own"]
    assert sum(counts) == 12 and sum(peaks) == 3 and (first, low_peak) == (30, 50)


def test_a_long_run_keeps_only_as_many_courses_as_the_page_can_hold(monkeypatch):
    monkeypatch.setattr(profiles, "COURSE_VALUES", 4)
    monkeypatch.setattr(profiles, "MIN_COURSES", 1)
    series = [("line", "L1", [85.0] * 4), ("line", "L2", [95.0] * 4)]
    ref, own = _runs(series, series)
    found = _table(ref, own)
    names = [element["name"] for element in found["elements"]]
    assert [names[number] for number in found["runs"][1]["courses"]] == ["L2"]


def test_the_convergence_flags_of_every_time_step_travel_with_the_run():
    ref, own = _runs([("line", "L1", [50.0] * 4)], [("line", "L1", [50.0, None, None, 50.0])])
    own["counters"] = {"nonconverged_rows": [1], "convergence_unknown_rows": [2], "unvalued_rows": []}
    assert [run["flags"] for run in _table(ref, own)["runs"]] == [
        {"nonconverged": [], "unknown": [], "unvalued": []},
        {"nonconverged": [1], "unknown": [2], "unvalued": []}]
