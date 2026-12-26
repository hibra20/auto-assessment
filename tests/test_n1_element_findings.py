"""One element with several findings after contingencies: the first status hides none of the others.

Synthetic data only; no PowerFactory.
"""

from __future__ import annotations

import pytest

from outage_assessment import settings
from outage_assessment.html_report import make_report
from outage_assessment.report import statistics as report_statistics
from test_tabular_report import TIMES, _n1_entry, _n1_side, _report, _row, _run


@pytest.fixture(autouse=True)
def _defaults():
    settings.reset_settings()
    yield
    settings.reset_settings()


def _payload(reference, scenario):
    calm = [("line", "L1", [50.0] * 4)]
    results, plans = _run(calm, {"C1": (calm, (0, 4))})
    results[1]["n1"] = _n1_entry(plans[0], _n1_side(reference), _n1_side(scenario))
    return _report(results, plans, ("n-0", "n-1", "(n-1)'"))


def test_a_worsened_finding_stays_visible_beside_a_new_one():
    # At the first study time the outage enlarges an overload, at the second it causes one.
    payload = _payload({TIMES[0]: 120.0, TIMES[1]: 90.0}, {TIMES[0]: 125.0, TIMES[1]: 110.0})
    row = _row(payload, "ScriptedNminusElement", element_name="L1")
    assert row["status"] == "NEW"
    assert row["observed_text"] == "NEW 1 \u00b7 WORSENED 1"
    assert row["worst_text"].startswith("125.0 %") and row["worst_text"].endswith("K1")
    assert row["worst_new_text"].startswith("110.0 %")
    assert row["worst_worsened_text"].startswith("125.0 %")
    assert row["increase_text"].startswith("+20.0 pp")


def test_the_summary_counts_elements_by_first_status_and_by_any_status():
    payload = _payload({TIMES[0]: 120.0, TIMES[1]: 90.0}, {TIMES[0]: 125.0, TIMES[1]: 110.0})
    row = _row(payload, "ScriptedNminusSummary", case_name="Case C1")
    assert (row["new_count"], row["worsened_count"]) == ("1", "0")
    assert (row["any_new_count"], row["any_worsened_count"]) == ("1", "1")
    statistics = _row(payload, "ScriptedCaseStatistics", case_name="Case C1", level="(n-1)'")
    assert str(statistics["worsened_elements"]) == row["any_worsened_count"]


def test_a_resolved_finding_is_counted_although_it_is_not_a_single_finding():
    payload = _payload({TIMES[0]: 110.0, TIMES[1]: 110.0}, {TIMES[0]: 110.0, TIMES[1]: 90.0})
    row = _row(payload, "ScriptedNminusElement", element_name="L1")
    assert row["observed_text"] == "PRE-EXISTING 1 \u00b7 RESOLVED 1"
    assert row["worst_new_text"] == row["worst_worsened_text"] == "-"


def test_coverage_counts_the_evaluated_values_against_the_applicable_ones():
    # the figures of one case: what does not apply is no gap, the rest of the difference is
    row = report_statistics._coverage_row(1, "Case C1", "(n-1)'", None, None, {
        "times_requested": 64, "times_calculated": 64, "cells_required": 196992, "cells_evaluated": 183116,
        "balance": {"pairs": {}, "cells": {"evaluated": 183116, "failed": 2268, "missing": 2212, "not_applicable": 9396}}}, "-")
    assert (row["cells_required"], row["not_applicable_cells"], row["applicable_cells"]) == (196992, 9396, 187596)
    assert row["cells_evaluated"] + row["failed_cells"] + row["not_evaluated_cells"] + row["not_comparable_cells"] \
        == row["applicable_cells"]
    assert (row["evaluated_share_text"], row["open_share_text"]) == ("97.6 %", "2.4 %")
    assert "97.6 % of the applicable values evaluated" in report_statistics._pair_coverage_text(
        dict(times_requested=64, times_calculated=64, contingencies_applicable=38, contingencies_defined=38,
             cells_required=196992, cells_evaluated=183116,
             balance={"pairs": {}, "cells": {"not_applicable": 9396, "screened_out": 0}}))


def test_a_level_without_counted_values_has_no_cell_figures():
    row = report_statistics._coverage_row(0, "Reference", "n-0", 336, 330, {}, "whole simulated period")
    assert row["cells_required"] is None and row["applicable_cells"] is None and row["failed_cells"] is None
    assert row["evaluated_share_text"] == "98.2 % of the time steps"


def test_an_element_counts_the_contingencies_and_study_times_that_make_it_critical():
    payload = _payload({TIMES[0]: 120.0, TIMES[1]: 90.0}, {TIMES[0]: 125.0, TIMES[1]: 110.0})
    row = _row(payload, "ScriptedNminusElement", element_name="L1")
    assert (row["critical_contingencies"], row["critical_times"]) == (1, 2)


def test_the_worst_findings_of_an_element_are_columns_to_sort_by():
    template = make_report.TEMPLATE.read_text(encoding="utf-8")
    table = template.split("function beyondAfter()")[1].split("const MATRIX_METRICS")[0]
    for column in ("'Critical contingencies'", "'Critical study times'", "'Worst new finding'",
                   "'Worst worsened finding'", "'Largest increase at one time'"):
        assert column in table, column
    assert "list.length ? Object.keys(list[0]) : []" in table and "In the window of a row" not in table
