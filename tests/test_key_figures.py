"""The key figures of the HTML report: which elements are beyond a limit in each of the four network states."""

from __future__ import annotations

from outage_assessment.config import N1_PRIME, N1_PRIME_ALONE, N1_REFERENCE
from outage_assessment.core.key_figures import report_key_figures


def _record(name, hours, reference=0.0, change=0.0, category="line", out=False):
    return {"item": {"key": name, "element_name": name, "category": category}, "out_of_service": out,
            "violation_hours": hours, "ref_violation_hours": reference, "coincident_delta": change,
            "coincident_time": "10:00"}


def _case(name, records, n1=None):
    return {"name": name, "plan": {"id": name}, "hours": [float(hour) for hour in range(10)],
            "comparison": {"line": records}, "assessment": {"rows": [0, 1]}, "n1": n1}


def _n1(case, reference=None, level=N1_PRIME, **more):
    events = [{"element": element, "criterion": "loading", "violation": 5.0, "time": time}
              for element, times in case.items() for time in times]
    statistics = {"level": level, "register": {"c": {"elements": list(case)}}, "events_top": events,
                  "max_worsening": {"loading": {"change": 30.0, "element": "A", "contingency": "c"}},
                  "meta": {"elements": {"A": "Line A"}, "contingencies": {"c": "Fail C"}},
                  "coverage": {"times_calculated": 4}}
    return dict({"status": "EVALUATED", "statistics": statistics,
                 "reference_statistics": None if reference is None else {"critical_set": reference}}, **more)


def _figures(*cases):
    found = report_key_figures([{"name": "Reference"}, *cases])
    return found, found["cases"][cases[0]["name"]]


def test_every_step_counts_what_is_added_and_what_is_gone():
    records = [_record("A", 3.0, change=40.0), _record("B", 2.0, reference=2.0), _record("C", 0.0, reference=1.0),
               _record("U", 5.0, category="voltage")]
    _, case = _figures(_case("one", records, _n1({"A": [1, 2], "B": [1], "U": []}, {"B", "D"})))
    assert case["states"] == {"n0": 2, "n0_case": 3, "n1": 2, "n1_case": 3}
    assert case["moves"] == {"outage": [2, 1], "outage_after": [2, 1], "contingency": [1, 1], "contingency_case": [0, 0]}


def test_the_tiles_name_the_element_and_count_no_voltage_as_overload():
    records = [_record("A", 3.0, change=40.0), _record("U", 5.0, category="voltage")]
    _, case = _figures(_case("one", records, _n1({"A": [1, 2], "B": [1]}, set())))
    assert case["n0"] == {"overloaded": 1, "longest": {"hours": 3.0, "element": "A", "share": 0.3},
                          "change": {"value": 40.0, "element": "A", "time": "10:00"}}
    assert case["n1"] == {"overloaded": 2, "longest": {"times": 2, "element": "Line A", "of": 4},
                          "change": {"value": 30.0, "element": "Line A", "contingency": "Fail C"}}


def test_an_element_switched_off_in_the_case_is_gone_and_no_overload():
    _, case = _figures(_case("one", [_record("A", 3.0, reference=2.0, change=9.0, out=True)]))
    assert case["moves"]["outage"] == [0, 1] and case["n0"] == {"overloaded": 0}


def test_an_unknown_state_is_no_zero():
    _, case = _figures(_case("one", [_record("A", 3.0)]))
    assert (case["states"]["n1"], case["states"]["n1_case"], case["moves"]["contingency"]) == (None, None, None)
    _, alone = _figures(_case("one", [], _n1({"A": [1]}, level=N1_PRIME_ALONE)))
    assert (alone["states"]["n1"], alone["states"]["n1_case"]) == (None, 1) and "change" not in alone["n1"]
    _, only = _figures(_case("one", [], _n1({"A": [1]}, {"A"}, level=N1_REFERENCE)))
    assert (only["states"]["n1"], only["states"]["n1_case"]) == (1, None)
    unread = _case("one", [])
    unread["assessment"] = {"rows": []}
    assert _figures(unread)[1]["states"]["n0_case"] is None


def test_equipment_of_several_cases_counts_once_and_is_named_as_shared():
    found, _ = _figures(_case("one", [_record("A", 1.0), _record("B", 1.0)]), _case("two", [_record("A", 2.0)]))
    assert found["overloaded"] == {"n0": 2, "n1": 0} and found["shared"] == {"n0": 1, "n1": 0}


def test_the_largest_factor_of_all_topologies_is_shown_whatever_its_sign():
    groups = [{"lodf": (0.4, "a", "b")}, {"lodf": (-0.8, "c", "d")}, {"lodf": None}, {}]
    _, case = _figures(_case("one", [], _n1({}, set(), estimate_trace=groups)))
    assert case["lodf"] == {"value": -0.8, "outage": "c", "element": "d"}
    assert _figures(_case("one", [], _n1({}, set())))[1]["lodf"] is None
