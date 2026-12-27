"""The bottleneck of an outage state, and what counts as a gap."""

from outage_assessment.html_report import make_report
from outage_assessment.report.case_overview import _reference_lacks
from outage_assessment.report.findings import _register_state


def _event(time, element, contingency, excess, status="NEW", criterion="Loading"):
    return {"case_name": "A", "level": "(n-1)'", "status": status, "time_label": time, "element_name": element,
            "contingency_name": contingency, "criterion": criterion, "excess": excess,
            "scenario_text": "{} %".format(100 + excess), "limit_text": "max 100 %",
            "violation_text": "{} pp".format(excess), "reference_text": "80.0 %"}


def _state(number, start, end):
    return {"case_order": 1, "case_name": "A", "row_order": number, "start_text": start, "end_text": end}


def test_the_bottleneck_of_a_state_is_its_largest_caused_loading():
    events = [_event("2027-02-01 10:00", "L1", "K1", 20.0), _event("2027-02-01 11:00", "L1", "K1", 30.0),
              _event("2027-02-01 11:00", "L2", "K2", 10.0),
              _event("2027-02-01 11:00", "L3", "K3", 90.0, status="PRE-EXISTING"),
              _event("2027-02-02 10:00", "L4", "K4", 50.0)]
    episodes = [{"case_order": 1, "row_kind": "episode", "status": "NEW", "element_name": "L9", "criterion": "loading",
                 "start_text": "2027-01-31 20:00", "end_text": "2027-02-01 02:00", "peak_text": "126.4 %",
                 "delta_text": "+40.0 pp"}]
    # a larger change to a lower peak: the peak loading decides
    episodes.append(dict(episodes[0], element_name="L8", peak_text="105.0 %", delta_text="+60.0 pp"))
    found = make_report.bottlenecks(events, episodes, [
        _state(1, "2027-02-01 00:00", "2027-02-02 00:00"), _state(2, "2027-02-03 00:00", "2027-02-04 00:00")])
    assert set(found) == {"1|1"}, "a state without a new or worsened finding has no entry"
    worst = found["1|1"]["n1"]
    assert (worst["element_name"], worst["contingency_name"], worst["time_label"]) == ("L1", "K1", "2027-02-01 11:00")
    assert worst["times"] == 2, "the study times of the state with the same element after the same contingency"
    assert found["1|1"]["n0"]["element_name"] == "L9", "a violation period that reaches into the state counts"


def _entry(balance, failed=0):
    coverage = {"times_requested": 4, "times_calculated": 4, "pairs_failed": failed, "reference_balance": balance}
    return {"status": "EVALUATED", "statistics": {"coverage": coverage}}


def test_the_reference_is_not_incomplete_for_what_only_a_planning_case_lacks():
    clean = {"failed": 0, "missing": 0, "other": 0}
    assert not _reference_lacks(_entry(clean, failed=28))
    assert _reference_lacks(_entry(dict(clean, failed=1)))
    assert _reference_lacks({"status": "NOT EVALUATED"})


def test_no_contingency_is_clear_where_the_recording_limits_prove_nothing():
    register = {"failed": 0, "missing": 0, "examined": 2, "not_applicable": 0}
    assert _register_state(register, 0, 2, False, False) == "examined, not critical"
    assert _register_state(register, 0, 2, False, False, unproven=True) == "incomplete"
    assert _register_state(dict(register, examined=0, not_applicable=2), 0, 2, False, False, True) == "not applicable"
