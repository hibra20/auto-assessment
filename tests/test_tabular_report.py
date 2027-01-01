"""The tabular report: location of every element, n-0 violation episodes and the case summary.

Synthetic data only; no PowerFactory.
"""

from __future__ import annotations

import sys
import types

import pytest

from _paths import ROOT
from outage_assessment import config as oa_config
from outage_assessment import contract
from outage_assessment import settings
from outage_assessment import values as oa_values
from outage_assessment.version import PUBLISHER_VERSION
from outage_assessment.core import cases as core_cases
from outage_assessment.core import compare as core_compare
from outage_assessment.core import judgement as core_judgement
from outage_assessment.core import series as core_series
from outage_assessment.n1 import evaluate as n1_evaluate
from outage_assessment.n1 import results as n1_results
from outage_assessment.pf import objects as pf_objects
from outage_assessment.report import changes as report_changes
from outage_assessment.report import overview as report_overview
from outage_assessment.report import payload as report_payload
from outage_assessment.report import publish as report_publish
from outage_assessment.report import registers as report_registers
from outage_assessment.report import summary as report_summary



@pytest.fixture(autouse=True)
def _defaults():
    settings.reset_settings()
    yield
    settings.reset_settings()


class Obj:
    def __init__(self, name, kind, path=None, **attributes):
        self.loc_name, self._kind = name, kind
        self._path = path or "\\P\\{}.{}".format(name, kind)
        self.__dict__.update(attributes)

    def GetClassName(self):
        return self._kind

    def GetFullName(self):
        return self._path


# ---------------------------------------------------------------------------
# Location
# ---------------------------------------------------------------------------
def test_element_location_names_grid_and_station():
    grid = Obj("D7", "ElmNet")
    transformer = Obj("TR1", "ElmTr2", "\\P\\D7.ElmNet\\UW Nord.ElmSubstat\\TR1.ElmTr2", cpGrid=grid)
    assert pf_objects.element_location(transformer) == "D7 / UW Nord"
    line = Obj("L1", "ElmLne", "\\P\\D7.ElmNet\\L1.ElmLne", cpGrid=grid)
    assert pf_objects.element_location(line) == "D7"
    assert pf_objects.element_location(Obj("X", "ElmLne", "\\P\\X.ElmLne")) == "-"
    station = Obj("TR2", "ElmTr2", "\\P\\D7.ElmNet\\Site.ElmSite\\Ost.ElmTrfstat\\TR2.ElmTr2")
    assert pf_objects.element_location(station) == "D7 / Ost", "the nearest station; the grid from the path"
    # A variant element lies in an expansion stage, without a station in its path: cpSubstat names it.
    variant = Obj("TR3", "ElmTr2", "\\P\\Stage.IntSstage\\TR3.ElmTr2", cpGrid=grid, cpSubstat=Obj("UW Süd", "ElmSubstat"))
    assert pf_objects.element_location(variant) == "D7 / UW Süd"


# ---------------------------------------------------------------------------
# Violation episodes (n-0)
# ---------------------------------------------------------------------------
START_HOUR = 1388530800.0 / 3600.0  # 2014-01-01 00:00 local in the acceptance project


def _result(case_id, series, absolute=True, steps=None):
    """A converged result; series are (category, name, values) with one value per hourly step (None: no value)."""
    count = len(series[0][2])
    hours = [START_HOUR + row for row in range(count)] if absolute else [float(row) for row in range(count)]
    labels = oa_values.unique_time_labels(hours) if absolute else [oa_values.format_clock(value) for value in hours]
    items = []
    for category, name, values in series:
        item = {"category": category, "key": "\\P\\" + name, "element_id": name, "element_name": name,
                "location": "D7 / UW " + name, "voltage_level": "110 kV", "nominal_kv": 110.0,
                "unit": "p.u." if category == "voltage" else "%", "variable": "Loading",
                "limits": (0.95, 1.05) if category == "voltage" else None,
                "points": [(labels[row], float(row), value) for row, value in enumerate(values)]}
        item["statistics"] = core_series.statistics(item)
        item["values"] = core_series.value_array(values)
        items.append(item)
    return core_cases.case_result({"id": case_id, "name": "Case " + case_id if case_id != "REF" else "Reference",
                           "hours": hours, "absolute": absolute}, items, labels, [h - hours[0] for h in hours], "h")


def _compared(reference_series, case_series, absolute=True):
    reference = _result("REF", reference_series, absolute)
    case = _result("C1", case_series, absolute)
    window = (reference["hours"][0] * 3600.0, (reference["hours"][-1] + 1) * 3600.0) if absolute else (None, None)
    core_compare.reference_episodes(reference)
    core_compare.compare_case(case, reference, [window])
    return reference, case


def _rows(results, request=None):
    payload = report_payload.empty_payload()
    report_changes._n0_episodes(payload, results)
    return payload["ScriptedEpisodes"]


def test_episodes_have_start_end_duration_peak_and_the_reference_at_the_peak():
    reference, case = _compared([("line", "L1", [50.0, 60.0, 90.0, 95.0, 90.0, 60.0])],
                                [("line", "L1", [50.0, 60.0, 101.0, 112.4, 104.0, 60.0])])
    rows = _rows([reference, case])
    assert [row["row_kind"] for row in rows] == ["case", "episode"], "REF has no violation: no REF section"
    header, episode = rows
    assert header["case_name"] == "C1 · Case C1" and header["element_name"] == ""
    assert (episode["start_text"], episode["end_text"], episode["duration_text"]) == (
        "2014-01-01 02:00", "2014-01-01 05:00", "3.00 h")
    assert (episode["peak_text"], episode["peak_time"]) == ("112.4 %", "2014-01-01 03:00")
    assert (episode["reference_text"], episode["delta_text"]) == ("95.0 %", "+17.4 pp")
    assert (episode["criterion"], episode["status"], episode["violation"]) == ("loading", "NEW", 1)
    assert (episode["element_name"], episode["location_text"], episode["element_type"]) == ("L1", "D7 / UW L1", "Line")


def test_a_missing_value_ends_an_episode():
    reference, case = _compared([("line", "L1", [50.0] * 6)], [("line", "L1", [101.0, 102.0, None, 103.0, 50.0, 50.0])])
    episodes = [row for row in _rows([reference, case]) if row["row_kind"] == "episode"]
    assert [(row["start_text"][-5:], row["end_text"][-5:]) for row in episodes] == [("00:00", "02:00"), ("03:00", "04:00")]


def test_an_episode_at_the_end_of_the_axis_ends_one_step_later():
    reference, case = _compared([("line", "L1", [50.0] * 3)], [("line", "L1", [50.0, 101.0, 102.0])])
    episode = _rows([reference, case])[1]
    assert (episode["start_text"], episode["end_text"], episode["duration_text"]) == (
        "2014-01-01 01:00", "2014-01-01 03:00", "2.00 h")


def test_reference_episodes_come_first_and_have_no_delta():
    reference, case = _compared([("transformer", "TR1", [99.0, 104.0, 104.0, 99.0])],
                                [("transformer", "TR1", [99.0, 104.0, 104.0, 99.0])])
    rows = _rows([reference, case])
    assert [(row["case_order"], row["row_kind"]) for row in rows] == [(0, "case"), (0, "episode"), (1, "case"), (1, "episode")]
    ref_episode, case_episode = rows[1], rows[3]
    assert rows[0]["case_name"] == "REF · Reference"
    assert (ref_episode["status"], ref_episode["reference_text"], ref_episode["delta_text"], ref_episode["violation"]) == (
        "EXCEEDED", "", "", 2)
    assert (case_episode["status"], case_episode["violation"]) == ("PRE-EXISTING", 2)


def test_voltage_low_and_high_are_separate_episodes_with_their_own_peak():
    reference, case = _compared([("voltage", "Bus", [1.0] * 4)], [("voltage", "Bus", [0.93, 0.92, 1.07, 1.0])])
    episodes = [row for row in _rows([reference, case]) if row["row_kind"] == "episode"]
    assert [(row["criterion"], row["peak_text"], row["delta_text"]) for row in episodes] == [
        ("voltage low", "0.920 p.u.", "-0.080 p.u."), ("voltage high", "1.070 p.u.", "+0.070 p.u.")]
    assert {row["element_type"] for row in episodes} == {"Node"}


def test_an_element_only_in_the_case_is_not_comparable_without_a_reference_value():
    reference = _result("REF", [("line", "L1", [50.0, 50.0])])
    case = _result("C1", [("line", "L1", [50.0, 50.0]), ("line", "L9", [101.0, 50.0])])
    core_compare.reference_episodes(reference)
    core_compare.compare_case(case, reference, [(reference["hours"][0] * 3600.0, (reference["hours"][-1] + 1) * 3600.0)])
    episode = _rows([reference, case])[1]
    assert (episode["element_name"], episode["status"], episode["reference_text"], episode["delta_text"]) == (
        "L9", "NOT COMPARABLE", "", "")


def test_a_relative_time_axis_uses_clock_labels():
    reference, case = _compared([("line", "L1", [50.0] * 3)], [("line", "L1", [50.0, 101.0, 50.0])], absolute=False)
    episode = _rows([reference, case])[1]
    assert (episode["start_text"], episode["end_text"]) == (oa_values.format_clock(1.0), oa_values.format_clock(2.0))


def test_every_episode_is_published_with_its_case_rows():
    # tables and calculated results are never cut.
    series = [("line", "L{}".format(number), [101.0 + number, 50.0]) for number in range(6)]
    reference = _result("REF", [("line", name, [50.0, 50.0]) for _, name, _ in series])
    cases = [_result(case_id, series) for case_id in ("C1", "C2")]
    core_compare.reference_episodes(reference)
    for case in cases:
        core_compare.compare_case(case, reference, [(reference["hours"][0] * 3600.0, (reference["hours"][-1] + 1) * 3600.0)])
    payload = report_payload.empty_payload()
    report_changes._n0_episodes(payload, [reference] + cases)
    rows = payload["ScriptedEpisodes"]
    assert len(rows) == 14 and [row["row_kind"] for row in rows].count("case") == 2
    assert [row["element_name"] for row in rows if row["case_order"] == 1][1:] == ["L5", "L4", "L3", "L2", "L1", "L0"]
    assert [row["row_order"] for row in rows] == list(range(1, 15))
    assert not payload["ScriptedModelQuality"], "no cut, so no note about one"


# ---------------------------------------------------------------------------
# Case summary
# ---------------------------------------------------------------------------
def _plan(case_id, status=None, reason=""):
    return {"id": case_id, "name": "Case " + case_id, "status": status or oa_config.PLAN_READY, "reason": reason, "members": []}


def test_case_summary_has_one_row_per_case_with_reference_first():
    reference, case = _compared([("line", "L1", [50.0, 60.0, 90.0, 95.0]), ("voltage", "Bus", [1.0, 1.0, 1.0, 1.0])],
                                [("line", "L1", [50.0, 60.0, 101.0, 112.4]), ("voltage", "Bus", [1.0, 0.97, 0.99, 1.0])])
    results = core_judgement.judge_cases([reference, case])
    payload = report_payload.empty_payload()
    report_summary._case_summary(payload, results, {"cases": [_plan("C1"), _plan("C2", oa_config.PLAN_NOT_EVALUATED, "no outage assigned")]})
    ref_row, case_row, skipped = payload["ScriptedCaseSummary"]
    assert (ref_row["case_order"], ref_row["case_id"], ref_row["assessment"]) == (0, "REF", "BASELINE")
    assert (ref_row["max_loading_text"], ref_row["max_loading_element"], ref_row["max_loading_location"]) == (
        "95.0 %", "L1", "D7 / UW L1")
    assert ref_row["coincident_delta_text"] == "" and ref_row["lines_text"] == "none"
    assert (case_row["assessment"], case_row["violation"]) == (oa_config.ASSESSMENT_LOADING, 1)
    assert (case_row["max_loading_text"], case_row["max_loading_time"], case_row["max_loading_location"]) == (
        "112.4 %", "2014-01-01 03:00", "D7 / UW L1")
    assert (case_row["coincident_delta_text"], case_row["coincident_delta_element"]) == ("+17.4 pp", "L1")
    assert case_row["lines_text"] == "1 new" and case_row["nodes_text"] == "none"
    assert (case_row["violation_hours_text"], case_row["voltage_range_text"], case_row["coverage_text"]) == (
        "2.00 h", "0.970 - 1.000 p.u.", "100 %")
    assert (skipped["case_order"], skipped["assessment"], skipped["assessment_reason"]) == (
        2, oa_config.ASSESSMENT_NOT_EVALUATED, "no outage assigned")
    assert skipped["max_loading_text"] == "", "nothing but the reason for a case that was not calculated"


def test_case_summary_names_why_a_calculated_case_was_not_assessed():
    reference = _result("REF", [("line", "L1", [50.0, 50.0])])
    failed = core_cases.failed_case({"id": "C1", "name": "Case C1"}, "solver stopped")
    skipped = core_cases.n0_skipped_case({"id": "C2", "name": "Case C2"})
    payload = report_payload.empty_payload()
    report_summary._case_summary(payload, [reference, failed, skipped], {"cases": [_plan("C1"), _plan("C2")]})
    rows = payload["ScriptedCaseSummary"][1:]
    assert [(row["assessment"], row["assessment_reason"]) for row in rows] == [
        (oa_config.ASSESSMENT_NOT_EVALUATED, "solver stopped"), (oa_config.ASSESSMENT_SKIPPED, core_cases.N0_SKIPPED_TEXT)]


def test_case_summary_shows_no_increase_within_the_tolerance_and_names_reference_violations_exceeded():
    reference, case = _compared([("transformer", "TR1", [99.0, 104.0])], [("transformer", "TR1", [99.0, 104.0])])
    payload = report_payload.empty_payload()
    report_summary._case_summary(payload, core_judgement.judge_cases([reference, case]), {"cases": [_plan("C1")]})
    ref_row, case_row = payload["ScriptedCaseSummary"]
    assert ref_row["transformers_text"] == "1 exceeded"
    assert (case_row["coincident_delta_text"], case_row["coincident_delta_element"]) == ("-", "")
    assert case_row["transformers_text"] == "1 pre-existing"


# ---------------------------------------------------------------------------
# Element tables (lines, transformers, nodes) and the histograms
# ---------------------------------------------------------------------------
def _with_outage(reference_series, case_series, switched_off=()):
    """REF and one case compared over the whole period; `switched_off` names the case's own outaged elements."""
    reference = _result("REF", reference_series)
    case = _result("C1", case_series)
    window = (reference["hours"][0] * 3600.0, (reference["hours"][-1] + 1) * 3600.0)
    core_compare.compare_case(case, reference, [window], {"\\P\\" + name for name in switched_off})
    return [reference, case]


def test_element_tables_list_only_violations_ranked_with_their_share_of_the_period():
    # no warning threshold - everything over 100 %, ranked, with the share of the time.
    results = _with_outage(
        [("line", "Low", [50.0] * 4), ("line", "Warn", [95.0] * 4), ("line", "Over", [101.0, 50.0, 50.0, 50.0]),
         ("line", "Worst", [50.0] * 4)],
        [("line", "Low", [50.0] * 4), ("line", "Warn", [99.9] * 4), ("line", "Over", [101.0, 50.0, 50.0, 50.0]),
         ("line", "Worst", [120.0, 130.0, 50.0, 50.0])])
    payload = report_payload.empty_payload()
    report_overview._loading_appendix(payload, results, "line", "ScriptedAppendixLine")
    rows = payload["ScriptedAppendixLine"]
    assert [(row["rank"], row["element_name"]) for row in rows] == [(1, "Worst"), (2, "Over")]
    worst, over = rows
    assert (worst["ref_text"], worst["case_a_text"]) == ("50.0 %", "130.0 % · 50 %")
    assert (over["ref_text"], over["case_a_text"]) == ("101.0 % · 25 %", "101.0 % · 25 %")
    assert worst["location_text"] == "D7 / UW Worst"


def test_an_element_the_case_switches_off_is_no_finding_of_that_case():
    results = _with_outage([("line", "Outaged", [104.0] * 4), ("line", "Other", [60.0] * 4)],
                           [("line", "Outaged", [0.0, 0.0, 0.0, 0.0]), ("line", "Other", [60.0] * 4)],
                           switched_off=("Outaged",))
    payload = report_payload.empty_payload()
    report_overview._loading_appendix(payload, results, "line", "ScriptedAppendixLine")
    (row,) = payload["ScriptedAppendixLine"]
    assert (row["element_name"], row["ref_text"], row["case_a_text"]) == ("Outaged", "104.0 % · 100 %", "switched off")
    # Without the violation in REF the switched-off element is not listed at all, whatever its change.
    results = _with_outage([("line", "Outaged", [90.0] * 4)], [("line", "Outaged", [0.0] * 4)], switched_off=("Outaged",))
    payload = report_payload.empty_payload()
    report_overview._loading_appendix(payload, results, "line", "ScriptedAppendixLine")
    assert payload["ScriptedAppendixLine"] == []
    assert report_overview._violation_counts(results[1]) == (0, 0, 0)


def test_the_node_table_shows_the_voltage_furthest_from_the_band():
    results = _with_outage([("voltage", "Bus", [1.0, 1.0, 1.0, 1.0])], [("voltage", "Bus", [0.93, 1.0, 1.01, 1.0])])
    payload = report_payload.empty_payload()
    report_overview._voltage_appendix(payload, results)
    (row,) = payload["ScriptedAppendixVoltage"]
    assert (row["ref_text"], row["case_a_text"], row["violation"]) == ("1.000", "0.930 · 25 %", 1)


def test_time_share_counts_lines_and_transformers_by_the_share_of_the_period_over_the_limit():
    hours = 20
    over = lambda steps: [101.0] * steps + [50.0] * (hours - steps)
    results = _with_outage(
        [("line", "A", over(1)), ("line", "B", over(4)), ("transformer", "T", over(9)), ("line", "C", over(11)),
         ("voltage", "Bus", [0.9] * hours)],
        [("line", "A", over(2)), ("line", "B", over(5)), ("transformer", "T", over(10)), ("line", "C", over(20)),
         ("voltage", "Bus", [0.9] * hours)], switched_off=("C",))
    payload = report_payload.empty_payload()
    report_overview._time_share(payload, results)
    shares = [(row["case_name"], row["share_low"], row["share_mid"], row["share_high"], row["share_top"])
              for row in payload["ScriptedTimeShare"]]
    # REF: 5 %, 20 %, 45 %, 55 %; the case: 10 % (on the bound), 25 %, 50 % and C switched off. Nodes do not count.
    assert shares == [("Reference", 1, 1, 1, 1), ("Case C1", 1, 1, 1, 0)]


def test_retired_appendix_settings_in_a_saved_file_are_ignored():
    assert settings.validate_settings({"loading_appendix_delta": 2.0, "voltage_appendix_delta": 0.01}) == []
    assert "loading_appendix_delta" not in settings.effective_settings({"loading_appendix_delta": 2.0})


def test_voltages_switched_off_are_named_as_not_assessed_and_never_as_within_limits():
    payload = {name: [] for name, _fields in contract.TABLES}
    row = report_summary._summary_row(1, "A", "Case A", oa_config.ASSESSMENT_OK)
    row.update(nodes_text="none", voltage_range_text="0.98-1.02 p.u.")
    payload["ScriptedCaseSummary"] = [row]
    try:
        settings.activate_settings({"assess_voltage": False})
        assert "voltage" not in n1_results.n1_wanted_variables().values()
        assert settings.voltage_limits_text() == settings.VOLTAGES_OFF_TEXT
        report_payload._mark_voltages_off(payload)
    finally:
        settings.reset_settings()
    assert (row["nodes_text"], row["voltage_range_text"]) == ("not assessed", "not assessed")
    assert row["assessment_reason"] == settings.VOLTAGES_OFF_TEXT
    assert [item["element_name"] for item in payload["ScriptedChangeVoltage"]] == [settings.VOLTAGES_OFF_TEXT]
    assert "voltage" in n1_results.n1_wanted_variables().values()


# ---------------------------------------------------------------------------
# The complete report of small runs: verdicts, statuses and colours agree in every table
# ---------------------------------------------------------------------------
def _run(reference_series, cases, counters=None):
    """(results, plans) as a run leaves them; `cases` = {id: (series, (first, last) hour of its outage)}."""
    reference = _result("REF", reference_series)
    core_compare.reference_episodes(reference)
    results, plans = [reference], []
    for case_id, (series, hours) in cases.items():
        case = _result(case_id, series)
        case["counters"].update((counters or {}).get(case_id, {}))
        window = tuple((START_HOUR + hour) * 3600.0 for hour in hours)
        core_compare.compare_case(case, reference, [window])
        results.append(case)
        member = {"key": "FS " + case_id, "id": "FS " + case_id, "name": "FS " + case_id, "window": window}
        plans.append(dict(_plan(case_id), members=[member], windows={member["key"]: window}, description="", states=[],
                          relations=[], warnings=[]))
    return results, plans


def _report(results, plans, assessments=("n-0",), **request):
    core_cases.apply_reference(results)
    core_judgement.judge_cases(results)
    payload = report_payload.build_cases_payload(
        Obj("Study", "IntCase"), results, "Project", "Results",
        {"cases": plans, "records": [], "assessments": list(assessments), "run_id": "T", **request}, "Test", "TEST")
    report_publish.validate_payload(payload)
    return payload


def _row(payload, table, **fields):
    return next(row for row in payload[table] if all(row[name] == value for name, value in fields.items()))


def test_a_case_just_over_the_limit_outside_its_window_is_new_however_small_the_difference():
    # Row 4 lies outside the window and differs from REF by less than the change tolerance.
    payload = _report(*_run([("line", "L1", [99.98] * 6)],
                            {"C1": ([("line", "L1", [99.98, 99.98, 99.98, 99.98, 100.02, 99.98])], (0, 3))}))
    row = _row(payload, "ScriptedChangeLine", element_name="L1")
    assert (row["status"], row["violation"]) == ("new", 1)
    assert _row(payload, "ScriptedCaseSummary", case_id="C1")["assessment"] == oa_config.ASSESSMENT_LOADING


def test_small_differences_of_an_element_reference_violates_too_stay_unassessed_outside_the_window():
    results, plans = _run([("line", "L1", [90.0, 90.0, 90.0, 99.98, 105.0, 105.0])],
                          {"C1": ([("line", "L1", [90.0, 90.0, 90.0, 100.02, 105.0, 105.0])], (0, 2))})
    assert results[1]["assessment"]["spill_rows"] == 0
    assert _row(_report(results, plans), "ScriptedChangeLine", element_name="L1")["status"] == "pre-existing"


def test_an_element_only_the_case_has_is_assessed_where_it_violates_outside_the_window():
    payload = _report(*_run([("line", "L2", [50.0] * 5)],
                            {"C1": ([("line", "L2", [50.0] * 5), ("line", "L1", [50.0, 50.0, 50.0, 50.0, 120.0])], (0, 2))}))
    assert _row(payload, "ScriptedChangeLine", element_name="L1")["status"] == "not comparable"
    assert _row(payload, "ScriptedCaseSummary", case_id="C1")["assessment"] == oa_config.ASSESSMENT_INCOMPLETE


def test_a_line_the_case_cuts_off_is_not_reported_as_no_limit_exceeded():
    settings.activate_settings({"assess_voltage": False})
    payload = _report(*_run([("line", "L1", [50.0] * 4), ("line", "L2", [50.0] * 4)],
                            {"C1": ([("line", "L1", [50.0, None, None, 50.0]), ("line", "L2", [50.0] * 4)], (0, 4))}))
    row = _row(payload, "ScriptedCaseSummary", case_id="C1")
    assert (row["assessment"], row["violation"], row["lines_text"]) == (oa_config.ASSESSMENT_CUT_OFF, 2, "1 de-energised")
    assert "1 line or transformer cut off by the case" in _row(payload, "ScriptedCases", case_id="C1")["assessment_detail"]
    assert _row(payload, "ScriptedChangeLine", element_name="L1")["violation"] == 1


def test_a_case_without_result_rows_has_the_same_colour_in_every_table():
    payload = _report(*_run([("line", "L1", [50.0] * 4)], {"C1": ([("line", "L1", [50.0] * 4)], (10, 12))}))
    rows = [_row(payload, table, case_name="Case C1") for table in ("ScriptedCaseSummary", "ScriptedCases", "ScriptedCaseStatistics")]
    assert [(row["assessment"], row["violation"]) for row in rows] == [(oa_config.ASSESSMENT_NO_DATA, 2)] * 3


def test_a_case_that_failed_is_not_neutral_in_the_list_of_cases():
    reference = _result("REF", [("line", "L1", [50.0] * 2)])
    failed = core_cases.failed_case({"id": "C1", "name": "Case C1"}, "solver stopped")
    plan = dict(_plan("C1"), windows={}, description="", states=[], relations=[], warnings=[])
    row = _row(_report([reference, failed], [plan]), "ScriptedCases", case_id="C1")
    assert (row["assessment"], row["violation"]) == (oa_config.ASSESSMENT_NOT_EVALUATED, 2)


def test_the_episodes_number_a_case_like_every_other_table():
    calm, high = [("line", "L1", [50.0] * 4)], [("line", "L1", [50.0, 110.0, 50.0, 50.0])]
    payload = _report(*_run(calm, {"C1": (calm, (0, 4)), "C2": (high, (0, 4))}))
    assert {row["case_order"] for row in payload["ScriptedEpisodes"]} == {2}
    assert _row(payload, "ScriptedCaseSummary", case_id="C2")["case_order"] == 2


@pytest.mark.parametrize("before, after", [(0.89, 1.11), (1.11, 0.89)])
def test_an_undervoltage_that_becomes_an_overvoltage_is_new_and_the_other_way_round(before, after):
    payload = _report(*_run([("voltage", "N1", [1.0, before, 1.0, 1.0])],
                            {"C1": ([("voltage", "N1", [1.0, after, 1.0, 1.0])], (0, 4))}))
    row = _row(payload, "ScriptedCaseSummary", case_id="C1")
    assert (row["assessment"], row["violation"], row["nodes_text"]) == (oa_config.ASSESSMENT_VOLTAGE, 1, "1 new")
    assert _row(payload, "ScriptedEpisodes", row_kind="episode", case_order=1)["status"] == core_compare.STATUS_NEW


def test_an_undervoltage_at_another_time_step_stays_worsened():
    payload = _report(*_run([("voltage", "N1", [1.0, 0.89, 1.0, 1.0])],
                            {"C1": ([("voltage", "N1", [1.0, 0.89, 0.88, 1.0])], (0, 4))}))
    assert _row(payload, "ScriptedCaseSummary", case_id="C1")["nodes_text"] == "1 worsened"


@pytest.mark.parametrize("counter", ["nonconverged_rows", "convergence_unknown_rows", "unvalued_rows"])
def test_a_time_step_without_a_usable_result_has_no_number_of_critical_elements(counter):
    payload = _report(*_run([("line", "L1", [50.0, 110.0, 50.0, 110.0])],
                            {"C1": ([("line", "L1", [50.0, None, 50.0, 50.0])], (0, 4))}, {"C1": {counter: [1]}}))
    assert [row["case_a_text"] for row in payload["ScriptedTimeMatrix"]] == ["not assessed", "E 0"]
    assert [row["value_a"] for row in payload["ScriptedTimeCriticality"]] == [0.0, None, 0.0, 0.0]


# --- n-1 ---------------------------------------------------------------------
TIMES = [START_HOUR * 3600.0 + 3600.0 * number for number in range(4)]


def _n1_side(values=None, unreadable=()):
    """One side of the n-1 comparison: line L1 under contingency K1 at every study time, inside the recording limits
    where `values` names nothing."""
    cell = ("K1", "L1", "loading")
    return {"times": {moment: {} if moment in unreadable else {cell: (values or {}).get(moment)} for moment in TIMES},
            "elements": {"L1": "L1"}, "categories": {"L1": "line"}, "contingencies": {"K1": "K1"}, "nominal_kv": {},
            "grids": {"L1": "D7"}, "present": {moment: {"K1"} for moment in TIMES},
            "absent": {moment: {cell} for moment in unreadable}, "nonconverged": {moment: {"K1"} for moment in unreadable},
            "recording_limits": {"loading": (80.0,), "voltage": (0.95, 1.05)}}


def _n1_entry(plan, reference, scenario):
    raw = {"status": "CALCULATED", "kind": oa_config.N1_PRIME, "reference": reference, "scenario": scenario,
           "times": len(TIMES), "method": oa_config.N1_METHOD_FULL, "defined": {"K1"},
           "off": {oa_config.N1_REFERENCE: [], oa_config.N1_PRIME: []}}
    return n1_evaluate.evaluate_n1_case(raw, plan, {}, "T")


def _n1_only_report(reference, scenario):
    calm = [("line", "L1", [50.0] * 4)]
    _results, plans = _run(calm, {"C1": (calm, (0, 4))})
    case = core_cases.n0_skipped_case({"id": "C1", "name": "Case C1", "plan": plans[0]})
    case["n1"] = _n1_entry(plans[0], reference, scenario)
    assert case["n1"]["status"] == "EVALUATED"
    return _report([case], plans, ("n-1", "(n-1)'"))


def test_an_n1_only_run_reports_its_n1_and_no_failed_simulation():
    payload = _n1_only_report(_n1_side({TIMES[0]: 110.0}), _n1_side({TIMES[0]: 110.0}))
    meta = payload["ScriptedReportMeta"][0]
    assert meta["has_contingency"] == "1" and "is classified against n-1" in meta["contingency_text"]
    assert "could not be evaluated" not in meta["overall_text"]
    assert not [row for row in payload["ScriptedQualityRegister"] if row["status"] == "FAILED"]
    assert not [row for row in payload["ScriptedModelQuality"] if row["status"] == "FAIL"]
    row = _row(payload, "ScriptedCaseStatistics", level=oa_config.LEVEL_N0)
    assert (row["assessment"], row["violation"]) == (oa_config.ASSESSMENT_SKIPPED, 0)
    assert _row(payload, "ScriptedCoverage", level=oa_config.LEVEL_N0)["violation"] == 0


def test_the_n1_of_a_case_whose_simulation_failed_is_reported_beside_the_failure():
    calm = [("line", "L1", [50.0] * 4)]
    _results, plans = _run(calm, {"C1": (calm, (0, 4))})
    case = core_cases.failed_case({"id": "C1", "name": "Case C1", "plan": plans[0]}, "solver stopped")
    case["n1"] = _n1_entry(plans[0], _n1_side(), _n1_side())
    payload = _report([case], plans, ("n-0", "n-1", "(n-1)'"))
    meta = payload["ScriptedReportMeta"][0]
    assert meta["has_contingency"] == "1" and "The QDS of 1 case(s) could not be evaluated" in meta["overall_text"]
    assert _row(payload, "ScriptedQualityRegister", status="FAILED")["cause"] == "solver stopped"
    assert _row(payload, "ScriptedModelQuality", check_name="Evaluated cases")["status"] == "FAIL"


@pytest.mark.parametrize("unreadable, case_text, reference_text", [
    (TIMES, "not evaluated", "no value recorded"),
    (TIMES[:1], "inside recording limits where evaluated", "no value recorded")])
def test_a_result_that_could_not_be_read_is_not_called_inside_the_recording_limits(unreadable, case_text, reference_text):
    payload = _n1_only_report(_n1_side(unreadable=unreadable), _n1_side(unreadable=unreadable))
    row = payload["ScriptedDetailLines"][0]
    assert (row["case_a_text"], row["ref_text"]) == (case_text, reference_text)
    assert payload["ScriptedCriticalLines"][0]["case_a_text"] == "{}\nQ {}".format(case_text, len(unreadable))


def test_every_table_gives_a_case_its_place_in_the_list_of_cases():
    calm, high = [("line", "L1", [50.0] * 4)], [("line", "L1", [50.0, 110.0, 50.0, 50.0])]
    results, plans = _run(calm, {"C2": (high, (0, 4)), "C4": (high, (0, 4))})
    refused = dict(_plan("C1"), windows={}, description="", states=[], relations=[], warnings=[], status="NOT_EVALUATED",
                   reason="a rule is broken")
    failed = dict(_plan("C3"), windows={}, description="", states=[], relations=[], warnings=[])
    results.insert(2, core_cases.failed_case({"id": "C3", "name": "Case C3"}, "solver stopped"))
    payload = _report(results, [refused, plans[0], failed, plans[1]])
    place = {row["case_name"]: row["case_order"] for row in payload["ScriptedCaseSummary"]}
    assert [place["Case " + name] for name in ("C1", "C2", "C3", "C4")] == [1, 2, 3, 4]
    seen = set()
    for table, rows in payload.items():
        for row in rows:
            name = str(row.get("case_name") or "").split(" \u00b7 ")[-1]
            if "case_order" in row and name in place:
                assert row["case_order"] == place[name], (table, row)
                seen.add(table)
    assert {"ScriptedChangeLine", "ScriptedCaseMetrics", "ScriptedCaseCounts", "ScriptedTimeShare", "ScriptedEpisodes"} <= seen


# ---------------------------------------------------------------------------
# Quality page and settings
# ---------------------------------------------------------------------------
def _outage_check(records, plans):
    payload = {'ScriptedModelQuality': []}
    report_payload._planned_outage_quality(payload, {'records': records, 'cases': plans})
    row, = payload['ScriptedModelQuality']
    return row['status'], row['message']


def _checked_plan(status, *keys):
    return {'status': status, 'members': [{'key': key} for key in keys]}


def test_planned_outages_are_never_counted_below_zero():
    """An outage of a case counts as found, also when the list of the project's outages lacks it."""
    assert _outage_check([], [_checked_plan(oa_config.PLAN_READY, 'a', 'b', 'c')]) == (
        'PASS', '3 found; 3 in a calculated planning case; 0 not calculated.')


def test_an_outage_of_a_case_that_is_not_calculated_is_no_pass():
    records = [{'key': key} for key in 'abcd']
    plans = [_checked_plan(oa_config.PLAN_READY, 'a', 'b'), _checked_plan(oa_config.PLAN_NOT_EVALUATED, 'b', 'c')]
    assert _outage_check(records, plans) == (
        'WARNING', '4 found; 2 in a calculated planning case; 2 not calculated.')
    assert _outage_check(records, [])[0] == 'WARNING'


def test_the_post_fault_voltage_row_names_the_band_that_is_applied():
    payload = {'ScriptedAssessmentSettings': []}
    report_registers._assessment_settings(payload, {'assessments': ['n-0', 'n-1']})
    row, = [row for row in payload['ScriptedAssessmentSettings'] if row['setting_key'] == 'post_fault_voltage']
    lower, upper = settings.default_voltage_limits()
    assert row['value_text'] == 'not read from PowerFactory'
    assert row['status'] == "not applied: n-1/(n-1)' use the voltage band {:g} to {:g} p.u.".format(lower, upper)


def test_the_time_steps_of_a_case_are_counted_apart_from_their_quality():
    # Six steps, the outage covers the second to the fourth; one step inside and one outside did not converge.
    calm = [("line", "L1", [50.0] * 6)]
    payload = _report(*_run(calm, {"C1": (calm, (1, 4))}, {"C1": {"nonconverged_rows": [2, 5]}}))
    row = _row(payload, "ScriptedCoverage", case_name="Case C1", level=oa_config.LEVEL_N0)
    assert (row["times_requested"], row["times_present"], row["times_converged"], row["times_calculated"],
            row["times_comparable"]) == (6, 6, 4, 4, 4)
    assert (row["times_in_window"], row["times_usable_in_window"]) == (3, 2)
    assert ("6 of 6 time steps present (100 %), 4 usable (66.7 %); in the outage period 2 of 3 usable (66.7 %)"
            in row["coverage_text"])
    assert "2 not converged" in row["coverage_text"]
    reference = _row(payload, "ScriptedCoverage", case_order=0, level=oa_config.LEVEL_N0)
    assert (reference["times_present"], reference["times_converged"]) == (6, 6)
    assert reference["times_in_window"] is None and "outage period" not in reference["coverage_text"]


def test_the_versions_of_the_run_are_stated_or_said_to_be_unknown(monkeypatch):
    calm = [("line", "L1", [50.0] * 4)]
    monkeypatch.delitem(sys.modules, "powerfactory", raising=False)
    [meta] = _report(*_run(calm, {"C1": (calm, (0, 4))}))["ScriptedReportMeta"]
    assert meta["powerfactory_version"] == "not determined"
    assert meta["tool_version"] == PUBLISHER_VERSION
    assert meta["screening_basis_text"] == "not used: n-1 not calculated"
    monkeypatch.setitem(sys.modules, "powerfactory", types.SimpleNamespace(__version__="26.0.1"))
    [meta] = _report(*_run(calm, {"C1": (calm, (0, 4))}))["ScriptedReportMeta"]
    assert meta["powerfactory_version"] == "26.0.1"


def test_a_dc_screened_contingency_says_on_which_side_it_was_calculated():
    calm = [("line", "L1", [50.0] * 4)]
    results, plans = _run(calm, {"C1": (calm, (0, 4))})
    reference, scenario = _n1_side(), _n1_side()
    for side, selected in ((reference, TIMES[:2]), (scenario, TIMES[1:4])):
        for moment in TIMES:
            if moment not in selected:
                side["times"][moment], side["present"][moment] = {}, set()
    raw = {"status": "CALCULATED", "kind": oa_config.N1_PRIME, "reference": reference, "scenario": scenario,
           "times": len(TIMES), "method": oa_config.N1_METHOD_P, "defined": {"K1"},
           "off": {oa_config.N1_REFERENCE: [], oa_config.N1_PRIME: []}}
    results[1]["n1"] = n1_evaluate.evaluate_n1_case(raw, plans[0], {}, "T")
    payload = _report(results, plans, ("n-0", "n-1", "(n-1)'"))
    row = _row(payload, "ScriptedContingencyRegister", contingency_name="K1", level="(n-1)'")
    never = len(TIMES) - 4
    assert row["selection_text"] == "both 1, case only 2, reference only 1" + (
        ", neither {}".format(never) if never else "") + " study times"


def test_the_page_header_reads_a_data_source_that_no_band_filters():
    # A band whose filter leaves no row empties its data source for everything printed later, page headers included.
    pages = sorted((ROOT / "designer-pages" / "MASTER_OUTAGE_ASSESSMENT_TABLES").glob("*.pg"))
    assert len(pages) == 13
    for page in pages:
        text = page.read_text(encoding="utf-8-sig")
        assert "<DataSourceName>ScriptedReportHeader<" not in text
        assert text.count("Run: {ScriptedReportHeader.run_id}") == (0 if page.name.startswith("00_") else 1), page.name
