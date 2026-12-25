"""The distributions and courses of the HTML report: complete, missing values apart, the outages beside the reference."""

from __future__ import annotations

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
    _low, high, _mean, hours, _at_low, at_high, classes, outages = case["elements"][0]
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
