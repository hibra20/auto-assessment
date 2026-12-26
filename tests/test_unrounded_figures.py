"""Every count and ranking uses the unrounded figures; rounding happens only where a figure is shown."""

from __future__ import annotations

import pytest

from outage_assessment.html_report import make_report
from outage_assessment.report import texts as report_texts
from test_html_report import _block, _event, _page_data
from test_tabular_report import TIMES, _n1_entry, _n1_side, _report, _row, _run


@pytest.mark.parametrize("criterion, size, text", [
    ("loading", 0.034, "< 0.1 pp"), ("loading", 0.06, "0.1 pp"), ("voltage_low", 0.0002, "< 0.001 p.u."),
    ("voltage_high", 0.0012, "0.001 p.u."), ("loading", 0.0, "-"), ("loading", None, "-")])
def test_a_violation_is_never_shown_as_zero(criterion, size, text):
    assert report_texts.violation_amount_text(criterion, size) == text


def test_the_rows_of_a_violation_just_over_the_limit_carry_the_unrounded_figures():
    calm = [("line", "L1", [50.0] * 4)]
    results, plans = _run(calm, {"C1": (calm, (0, 4))})
    results[1]["n1"] = _n1_entry(plans[0], _n1_side({TIMES[0]: 90.0}), _n1_side({TIMES[0]: 100.034}))
    payload = _report(results, plans, ("n-0", "n-1", "(n-1)'"))
    event = _row(payload, "ScriptedContingencyEvents", level="(n-1)'")
    assert event["excess"] == pytest.approx(0.034) and event["violation_text"] == "< 0.1 pp"
    assert (event["scenario_value"], event["reference_value"], event["limit_value"]) == (100.034, 90.0, 100.0)
    assert _row(payload, "ScriptedNminusElement", element_name="L1")["excess"] == pytest.approx(0.034)


def test_the_page_counts_a_violation_too_small_to_show_as_one(tmp_path):
    events = [dict(_event("K1", 0.034, "L1", "NEW"), violation_text="< 0.1 pp", criterion="Loading")]
    data = _page_data(tmp_path, {"ScriptedContingencyEvents": events})
    [matrix] = data["aggregates"]["matrix"]
    assert matrix["findings"] == 1 and matrix["rows"][0]["cells"][0]["excess"] == "< 0.1 pp"
    [block] = make_report.topology_summaries(events, [], [_block("(n-1)'", "B", ["2027-02-01 10:00"], [1])])
    assert (block["findings"], block["contingencies"], block["elements"]) == (1, 1, 1)
    assert make_report._overload_summary(events)["total"] == {"contingency_name": 1, "element_name": 1}
