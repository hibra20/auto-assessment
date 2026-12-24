"""Time planner, case validation and the time-aligned comparison (tests A to E of the specification)."""

from __future__ import annotations

from datetime import datetime
import calendar
import json
import time

import pytest


from _paths import package_defines
from outage_assessment import config as oa_config
from outage_assessment import settings
from outage_assessment import values as oa_values
from outage_assessment.core import cases as core_cases
from outage_assessment.core import compare as core_compare
from outage_assessment.core import judgement as core_judgement
from outage_assessment.core import series as core_series
from outage_assessment.gui import editor as gui_editor
from outage_assessment.gui import tables as gui_tables
from outage_assessment.gui import texts as gui_texts
from outage_assessment.pf import columns as pf_columns
from outage_assessment.pf import outages as pf_outages
from outage_assessment.pf import restore as pf_restore
from outage_assessment.planning import case_config as planning_case_config
from outage_assessment.planning import requests as planning_requests
from outage_assessment.qds import effects as qds_effects
from outage_assessment.qds import extract as qds_extract
from outage_assessment.qds import outages as qds_outages
from outage_assessment.qds import period as qds_period
from outage_assessment.report import quality as report_quality
from outage_assessment.runtime import errors as runtime_errors

H = 3600.0
WEEK = 7 * 24 * H
YEAR_START = calendar.timegm((2026, 1, 1, 0, 0, 0))
PERIOD = (YEAR_START, YEAR_START + 52 * WEEK)
# The QDS period as set in ComStatsim instead of the span of the planned outages.


def kw(week):
    """Start of calendar week `week` in the test year, epoch seconds."""
    return YEAR_START + (week - 1) * WEEK


def record(name, start, end, components=None, ignored=False):
    return {"key": "Project\\Outages\\{}.IntPlannedout".format(name), "id": name, "name": name, "window": (start, end),
            "component_keys": list(components if components is not None else ["Project\\" + name + ".ElmLne"]),
            "equipment_name": name, "start_time": "", "end_time": "", "priority": 1, "originally_ignored": ignored,
            "status": oa_config.OUTAGE_CONSIDERED}


def config(cases, **extra):
    data = planning_case_config.empty_case_config("Project")
    data["cases"] = cases
    data.update(extra)
    return data


def case(identifier, *outages, **extra):
    return dict({"id": identifier, "name": "Case " + identifier, "outages": [item["key"] for item in outages]}, **extra)


def plans(request):
    return {plan["id"]: plan for plan in request["cases"]}


# ---------------------------------------------------------------------------
# Test A - coincident delta against the difference of the maxima
# ---------------------------------------------------------------------------
def _line(values_ref, values_case):
    item = {"category": "line", "key": "L", "element_name": "L", "limits": None}
    hours = [0.0, 1.0]
    labels = ["10:00", "11:00"]
    return core_compare.compare_element(item, core_series.value_array(values_case), core_series.value_array(values_ref), [0, 1],
                              core_series.row_steps(hours), labels)


def test_a_coincident_delta_is_not_the_difference_of_the_maxima():
    record_a = _line([80.0, 60.0], [70.0, 85.0])

    assert record_a["maxima_difference"] == pytest.approx(5.0)
    assert record_a["coincident_delta"] == pytest.approx(25.0)
    assert record_a["coincident_time"] == "11:00"


# ---------------------------------------------------------------------------
# Test B - overlapping outages give a changing active set
# ---------------------------------------------------------------------------
def test_b_three_overlapping_outages_pass_through_five_states():
    windows = {"FS1": (8 * H, 13 * H), "FS2": (10 * H, 15 * H), "FS3": (11 * H, 14 * H)}

    states = [(start / H, end / H, sorted(active)) for start, end, active in planning_requests.network_states(windows)]

    assert states == [(8, 10, ["FS1"]), (10, 11, ["FS1", "FS2"]), (11, 13, ["FS1", "FS2", "FS3"]),
                      (13, 14, ["FS2", "FS3"]), (14, 15, ["FS2"])]


@pytest.mark.parametrize("first, second, code, sequence", [
    ((0, 2), (3, 5), "T01", [["1"], [], ["2"]]),
    ((3, 5), (0, 2), "T02", [["2"], [], ["1"]]),
    ((0, 2), (2, 4), "T03", [["1"], ["2"]]),
    ((2, 4), (0, 2), "T04", [["2"], ["1"]]),
    ((0, 3), (2, 5), "T05", [["1"], ["1", "2"], ["2"]]),
    ((2, 5), (0, 3), "T06", [["2"], ["1", "2"], ["1"]]),
    ((0, 2), (0, 4), "T07", [["1", "2"], ["2"]]),
    ((0, 4), (0, 2), "T08", [["1", "2"], ["1"]]),
    ((1, 2), (0, 4), "T09", [["2"], ["1", "2"], ["2"]]),
    ((0, 4), (1, 2), "T10", [["1"], ["1", "2"], ["1"]]),
    ((2, 4), (0, 4), "T11", [["2"], ["1", "2"]]),
    ((0, 4), (2, 4), "T12", [["1"], ["1", "2"]]),
    ((0, 4), (0, 4), "T13", [["1", "2"]]),
])
def test_all_thirteen_interval_relations(first, second, code, sequence):
    assert planning_requests.interval_relation(first, second) == code
    states = planning_requests.network_states({"1": first, "2": second})
    assert [sorted(active) for _, _, active in states] == sequence


def test_v05_ten_sequential_outages_keep_their_order():
    windows = {"FS{:02d}".format(i): (i * 10 * H, (i * 10 + 5) * H) for i in range(10)}

    states = planning_requests.network_states(windows)

    active = [sorted(state[2]) for state in states if state[2]]
    assert active == [["FS{:02d}".format(i)] for i in range(10)]


def test_v37_fifty_outages_in_one_case_are_not_limited():
    outages = [record("FS{:02d}".format(i), kw(10) + i * H, kw(10) + (i + 30) * H) for i in range(50)]

    request = planning_requests.resolve_request(config([case("BIG", *outages)]), outages, PERIOD)

    plan = request["cases"][0]
    assert plan["status"] == oa_config.PLAN_READY
    assert len(plan["members"]) == 50
    assert max(len(active) for _, _, active in plan["states"]) == 30


# ---------------------------------------------------------------------------
# Test C - outages far apart: no time optimisation, the complete period runs
# ---------------------------------------------------------------------------
def test_c_kw10_and_kw40_run_over_the_complete_period_without_proposed_windows():
    fs1 = record("FS1", kw(10), kw(11))
    fs2 = record("FS2", kw(40), kw(41))
    request = planning_requests.resolve_request(config([case("A", fs1, fs2)], mode="optimized"), [fs1, fs2], PERIOD)

    plan = request["cases"][0]
    assert plan["status"] == oa_config.PLAN_READY and "calc_windows" not in plan
    assert "mode" not in request and "optimization" not in request
    assert report_quality.qds_mode_text(request).startswith("Every run covers the same QDS period")
    request["qds_run_period"] = "QDS period 2016-05-02 08:00 - 2016-07-29 18:00, set for the run."
    assert report_quality.qds_mode_text(request).startswith("QDS period 2016-05-02 08:00 - 2016-07-29 18:00, set for the run. Every")


def test_no_time_optimisation_remains_in_the_runtime():
    for name in ("QDS_WINDOW_MODE", "WINDOW_WARMUP_HOURS", "WINDOW_MERGE_GAP_HOURS", "calculation_windows",
                 "optimization_summary"):
        assert not package_defines(name), name
    saved = planning_case_config.empty_case_config()
    assert "mode" not in saved


# ---------------------------------------------------------------------------
# Test D and E - alternatives are never combined, joint plans only on request
# ---------------------------------------------------------------------------
def test_d_alternative_dates_stay_separate_cases():
    fs1_kw10 = record("FS1 KW10", kw(10), kw(11), ["Project\\L100.ElmLne"])
    fs1_kw40 = record("FS1 KW40", kw(40), kw(41), ["Project\\L100.ElmLne"])
    records = planning_requests.assign_definitions([fs1_kw10, fs1_kw40])
    request = planning_requests.resolve_request(config([case("A", fs1_kw10), case("B", fs1_kw40)]), records, PERIOD)

    assert [plan["id"] for plan in request["cases"]] == ["A", "B"]
    assert all(len(plan["members"]) == 1 for plan in request["cases"])
    assert fs1_kw10["definition_id"] == fs1_kw40["definition_id"], "two occurrences of one technical outage"


def test_any_explicit_combination_is_allowed():
    fs1 = record("FS1", kw(10), kw(11))
    fs2 = record("FS2", kw(40), kw(41))
    request = planning_requests.resolve_request(config([case("A", fs1), case("B", fs2), case("AB", fs1, fs2)]), [fs1, fs2], PERIOD)

    assert all(plan["status"] == oa_config.PLAN_READY for plan in request["cases"])
    assert [item["name"] for item in plans(request)["AB"]["members"]] == ["FS1", "FS2"]


def test_e_a_joint_plan_calculates_both_outages_together():
    fs1 = record("FS1", kw(10), kw(11))
    fs2 = record("FS2", kw(10), kw(11))
    request = planning_requests.resolve_request(config([case("A", fs1), case("B", fs2), case("AB", fs1, fs2)]), [fs1, fs2], PERIOD)

    joint = plans(request)["AB"]
    assert joint["status"] == oa_config.PLAN_READY
    assert [item["name"] for item in joint["members"]] == ["FS1", "FS2"]
    assert [sorted(active) for _, _, active in joint["states"]] == [[fs1["key"], fs2["key"]]]


def test_v09_the_same_outage_twice_in_one_case_is_two_real_executions():
    fs1_kw10 = record("FS1 KW10", kw(10), kw(11), ["Project\\L100.ElmLne"])
    fs1_kw40 = record("FS1 KW40", kw(40), kw(41), ["Project\\L100.ElmLne"])

    plan = planning_requests.resolve_request(config([case("A", fs1_kw10, fs1_kw40)]), [fs1_kw10, fs1_kw40], PERIOD)["cases"][0]

    assert plan["status"] == oa_config.PLAN_READY
    assert [len(active) for _, _, active in plan["states"]] == [1, 0, 1]
    assert plan["relations"] == [("FS1 KW10", "FS1 KW40", "T01")]
    assert not plan["warnings"], "the same line at different times is no conflict"


def test_shared_outage_counts_once_in_a_joint_plan():
    fs1 = record("FS1", kw(10), kw(11))
    request = planning_requests.resolve_request(config([case("A", fs1), case("B", fs1), case("AB", fs1, fs1)]), [fs1], PERIOD)

    assert len(plans(request)["AB"]["members"]) == 1


def test_no_combination_is_generated_automatically():
    outages = [record("FS{}".format(i), kw(10), kw(11)) for i in range(4)]
    request = planning_requests.resolve_request(config([case("C{}".format(i), item) for i, item in enumerate(outages)]), outages, PERIOD)

    assert len(request["cases"]) == 4


# ---------------------------------------------------------------------------
# Case rules
# ---------------------------------------------------------------------------
def test_rules_not_overlap_order_and_together():
    fs1 = record("FS1", kw(10), kw(11))
    fs2 = record("FS2", kw(10) + 24 * H, kw(12))
    fs3 = record("FS3", kw(20), kw(21))
    rules = [{"kind": "not_overlap", "first": fs1["key"], "second": fs2["key"]},
             {"kind": "order", "first": fs1["key"], "second": fs2["key"]},
             {"kind": "together", "first": fs1["key"], "second": fs3["key"]}]
    request = planning_requests.resolve_request(config([case("X", fs1, fs2), case("Y", fs1)], rules=rules), [fs1, fs2, fs3], PERIOD)

    x, y = plans(request)["X"], plans(request)["Y"]
    assert x["status"] == oa_config.PLAN_NOT_EVALUATED
    assert "must not overlap" in x["reason"] and "only start after" in x["reason"]
    assert "together" in y["reason"]


def test_removed_relations_cannot_silently_affect_current_configurations():
    fs1 = record("FS1", kw(10), kw(11))
    for field in ("includes", "requires"):
        data = config([case("A", fs1, **{field: ["missing"]})])
        with pytest.raises(runtime_errors.OutageAssessmentError, match="case relations are no longer supported"):
            planning_requests.resolve_request(data, [fs1], PERIOD)


def test_legacy_cycle_is_rejected_before_assignments_can_be_lost(tmp_path):
    fs1 = record("FS1", kw(10), kw(11))
    data = config([case("A", fs1, includes=["B"]), case("B", fs1, includes=["A"])], schema_version=1)
    path = tmp_path / "cases.json"
    original = json.dumps(data)
    path.write_text(original)

    with pytest.raises(runtime_errors.OutageAssessmentError, match="include each other"):
        planning_case_config.load_case_config(str(path))
    assert path.read_text() == original


def test_own_dates_are_calculated_as_the_case_window():
    fs1 = record("FS1", kw(10), kw(11))
    data = config([case("B", fs1, overrides={fs1["key"]: [kw(40), kw(41)]})])

    plan = planning_requests.resolve_request(data, [fs1], PERIOD)["cases"][0]

    assert plan["status"] == oa_config.PLAN_READY
    assert plan["windows"][fs1["key"]] == (kw(40), kw(41))
    assert plan["overridden"] == [fs1]


def test_v13_overlapping_outages_are_normal_planning_not_a_warning():
    fs1 = record("FS1", kw(10), kw(11), ["Project\\L100.ElmLne"])
    fs2 = record("FS2", kw(10) + 24 * H, kw(12), ["Project\\L100.ElmLne"])
    fs3 = record("FS3", kw(10), kw(12), ["Project\\L200.ElmLne"])

    plan = planning_requests.resolve_request(config([case("A", fs1, fs2, fs3)]), [fs1, fs2, fs3], PERIOD)["cases"][0]

    assert plan["status"] == oa_config.PLAN_READY and plan["warnings"] == []
    assert len(plan["relations"]) == 3, "the overlap is only recorded as a relation for the report"
    edit = gui_editor.CaseEditor([fs1, fs2, fs3], config([case("A", fs1, fs2, fs3)]), PERIOD)
    assert edit.problem_rows() == []


def test_the_check_box_adds_and_removes_one_outage(editor):
    edit, outages = editor
    marks = lambda: {key: cells[0] for key, cells in edit.outage_rows("B")}

    assert marks()[outages[0]["key"]] == gui_texts.MARK_FREE
    assert edit.toggle_outage("B", outages[0]["key"]) is None
    assert marks()[outages[0]["key"]] == gui_texts.MARK_IN_CASE
    assert edit.toggle_outage("B", outages[0]["key"]) is None
    assert marks()[outages[0]["key"]] == gui_texts.MARK_FREE
    edit.set_fixed(outages[4]["key"], True)
    assert "fixed background outage" in edit.toggle_outage("B", outages[4]["key"])
    assert edit.toggle_outage(None, outages[0]["key"]) == "Select a planning case first."


def test_a_case_outside_the_comstatsim_period_is_calculated():
    fs1 = record("FS1", PERIOD[1] + WEEK, PERIOD[1] + 2 * WEEK)

    plan = planning_requests.resolve_request(config([case("A", fs1)]), [fs1], PERIOD)["cases"][0]

    assert plan["status"] == oa_config.PLAN_READY, "the QDS period of the run follows the outages"


def test_v12_identical_cases_share_a_fingerprint_and_others_do_not():
    fs1 = record("FS1", kw(10), kw(11))
    fs2 = record("FS2", kw(10), kw(11))
    request = planning_requests.resolve_request(config([case("A", fs1, fs2), case("B", fs2, fs1), case("C", fs1)]), [fs1, fs2], PERIOD)

    a, b, c = (plans(request)[name]["fingerprint"] for name in "ABC")
    assert a == b and a != c


def test_case_ids_must_be_short_unique_and_not_ref():
    assert planning_case_config.validate_case_config(config([{"id": "REF"}, {"id": "A"}, {"id": "A"}, {"id": "x" * 17}]))


def test_per_outage_request_reproduces_one_case_per_outage():
    fs1 = record("FS1", kw(10), kw(11))
    fs2 = record("FS2", kw(60), kw(61))

    request = planning_requests.per_outage_request([fs1, fs2], [fs1], PERIOD)

    assert [plan["id"] for plan in request["cases"]] == ["OUT01"]
    assert request["skipped"] == [fs2]


# ---------------------------------------------------------------------------
# Saved configuration
# ---------------------------------------------------------------------------
def test_configuration_is_saved_with_a_revision_and_read_back(tmp_path, monkeypatch):
    monkeypatch.setattr(oa_config, "CASE_CONFIG_DIR", str(tmp_path))
    path = planning_case_config.case_config_path("Project\\Grid.IntPrj")
    data = config([{"id": "A", "name": "A", "outages": []}])

    planning_case_config.save_case_config(path, data, "operator")
    planning_case_config.save_case_config(path, data, "operator")

    stored = planning_case_config.load_case_config(path)
    assert stored["revision"] == 2 and stored["saved_by"] == "operator"
    assert path.startswith(str(tmp_path))


def test_damaged_configuration_is_reported_not_ignored(tmp_path):
    path = tmp_path / "cases.json"
    path.write_text(json.dumps({"schema": "other"}), encoding="utf-8")

    with pytest.raises(runtime_errors.OutageAssessmentError, match="invalid"):
        planning_case_config.load_case_config(str(path))


@pytest.mark.parametrize("content", ["{ not json", json.dumps({"schema": "other"}), ""])
def test_saving_keeps_a_damaged_file_beside_the_new_one(tmp_path, content):
    path = tmp_path / "cases.v2.json"
    path.write_text(content, encoding="utf-8")
    data = config([case("A")])

    stored = planning_case_config.save_case_config(str(path), data)

    copies = [item for item in tmp_path.iterdir() if item != path]
    assert [str(item) for item in copies] == [stored["damaged_copy"]] and copies[0].read_text(encoding="utf-8") == content
    assert "damaged_copy" not in planning_case_config.load_case_config(str(path))
    assert "damaged_copy" not in planning_case_config.save_case_config(str(path), data), "a sound file needs no copy"
    assert len(list(tmp_path.iterdir())) == 2


def test_a_damaged_file_that_cannot_be_kept_is_not_replaced(tmp_path, monkeypatch):
    path = tmp_path / "cases.v2.json"
    path.write_text("{ not json", encoding="utf-8")

    def refuse(*_args):
        raise OSError("disk full")
    monkeypatch.setattr(planning_case_config.shutil, "copy2", refuse)

    with pytest.raises(runtime_errors.OutageAssessmentError, match="was not saved: disk full"):
        planning_case_config.save_case_config(str(path), config([case("A")]))
    assert [item.name for item in tmp_path.iterdir()] == [path.name] and path.read_text(encoding="utf-8") == "{ not json"


# ---------------------------------------------------------------------------
# Per-step classification, durations, coverage
# ---------------------------------------------------------------------------
LINE = {"category": "line", "key": "L", "element_name": "L", "limits": None}
NODE = {"category": "voltage", "key": "N", "element_name": "N", "limits": (0.95, 1.05)}


@pytest.mark.parametrize("item, ref, value, status", [
    (LINE, 90.0, 101.0, core_compare.STATUS_NEW),
    (LINE, 101.0, 105.0, core_compare.STATUS_WORSENED),
    (LINE, 101.0, 101.05, core_compare.STATUS_PREEXISTING),
    (LINE, 105.0, 101.0, core_compare.STATUS_IMPROVED),
    (LINE, 105.0, 99.0, core_compare.STATUS_RESOLVED),
    (LINE, 90.0, 100.0, core_compare.STATUS_OK),
    (NODE, 1.0, 0.94, core_compare.STATUS_NEW),
    (NODE, 1.0, None, core_compare.STATUS_DEENERGIZED),
    (NODE, 0.90, 1.06, core_compare.STATUS_NEW),
    (NODE, 1.06, 0.90, core_compare.STATUS_NEW),
    (NODE, 0.90, 0.94, core_compare.STATUS_IMPROVED),
    (NODE, 1.0, 1.05, core_compare.STATUS_OK),
])
def test_every_time_step_is_classified(item, ref, value, status):
    result = core_compare.compare_element(item, core_series.value_array([value]), core_series.value_array([ref]), [0], [1.0], ["t0"])
    assert result["status"] == status


def test_violation_duration_weights_uneven_time_steps():
    hours = [0.0, 1.0, 1.25, 3.25]
    record_d = core_compare.compare_element(LINE, core_series.value_array([101, 101, 101, 90]), core_series.value_array([90, 90, 90, 90]), [0, 1, 2, 3],
                                  core_series.row_steps(hours), ["a", "b", "c", "d"])

    assert record_d["caused_hours"] == pytest.approx(1.0 + 0.25 + 2.0)
    assert record_d["status"] == core_compare.STATUS_NEW


def test_windows_are_half_open():
    hours = [float(hour) for hour in range(6)]

    assert core_series.window_rows(hours, [(1 * H, 3 * H)]) == [1, 2]


def test_v16_short_outage_between_time_steps_has_no_coverage():
    hours = [float(hour) for hour in range(6)]

    assert core_series.window_rows(hours, [(1.25 * H, 1.75 * H)]) == []
    assert core_series.window_coverage(hours, core_series.row_steps(hours), [(1.25 * H, 1.75 * H)]) == 0.0


def test_coverage_of_a_window_partly_after_the_period():
    hours = [float(hour) for hour in range(6)]

    assert core_series.window_coverage(hours, core_series.row_steps(hours), [(4 * H, 8 * H)]) == pytest.approx(0.5)


def _case_pair(case_values, ref_values, node_case=None, node_ref=None):
    hours = [400000.0 + hour for hour in range(6)]
    labels = ["t{}".format(hour) for hour in range(6)]

    def result(identifier, line, node):
        items = []
        for category, name, values in (("line", "L", line), ("voltage", "N", node)):
            if values is None:
                continue
            item = {"category": category, "key": name, "element_name": name, "limits": (0.95, 1.05) if category == "voltage" else None,
                    "points": [(labels[i], float(i), value) for i, value in enumerate(values)], "unit": "%"}
            item["statistics"] = core_series.statistics(item)
            item["values"] = core_series.value_array(values)
            items.append(item)
        return core_cases.case_result({"id": identifier, "name": identifier, "hours": hours, "absolute": True}, items, labels,
                              [float(i) for i in range(6)], "h")

    reference = result("REF", ref_values, node_ref or [1.0] * 6)
    case_result = result("A", case_values, node_case or [1.0] * 6)
    return reference, case_result, hours


def test_effect_after_the_window_is_assessed_as_well():
    reference, case_result, hours = _case_pair([90, 90, 105, 90, 106, 90], [90] * 6)
    window = (hours[2] * H, hours[3] * H)  # only row 2

    core_compare.compare_case(case_result, reference, [window])

    assert case_result["assessment"]["window_rows"] == 1
    assert case_result["assessment"]["spill_rows"] == 1
    assert case_result["assessment"]["caused_hours"] == pytest.approx(2.0)


def test_v26_node_cut_off_by_the_case_is_reported_not_dropped():
    reference, case_result, hours = _case_pair([90] * 6, [90] * 6, node_case=[1.0, None, None, 1.0, 1.0, 1.0])

    core_compare.compare_case(case_result, reference, [(hours[1] * H, hours[3] * H)])
    judged = core_judgement.assess_case([reference, case_result], case_result)

    assert judged["deenergized"] == 1
    assert judged["assessment"] == oa_config.ASSESSMENT_DEENERGIZED
    assert judged["violation"] == 2


def test_incomplete_coverage_is_never_reported_as_secure():
    reference, case_result, hours = _case_pair([90] * 6, [90] * 6)

    core_compare.compare_case(case_result, reference, [(hours[4] * H, (hours[5] + 4) * H)])
    judged = core_judgement.assess_case([reference, case_result], case_result)

    assert judged["assessment"] == oa_config.ASSESSMENT_INCOMPLETE


def test_v38_case_without_rows_in_its_window_is_not_assessed():
    reference, case_result, hours = _case_pair([90] * 6, [90] * 6)

    core_compare.compare_case(case_result, reference, [((hours[5] + 10) * H, (hours[5] + 20) * H)])

    assert core_judgement.assess_case([reference, case_result], case_result) is None


def test_v28_without_reference_violations_are_not_called_new():
    _, case_result, hours = _case_pair([90, 101, 90, 90, 90, 90], [90] * 6)

    core_compare.compare_case(case_result, None, [(hours[0] * H, hours[3] * H)])

    (line,) = case_result["comparison"]["line"]
    assert line["status"] == core_compare.STATUS_EXCEEDED
    assert line["coincident_delta"] is None


def test_v29_case_on_another_time_axis_is_not_compared():
    reference, case_result, hours = _case_pair([90] * 6, [90] * 6)
    case_result["labels"] = ["x{}".format(i) for i in range(6)]

    core_compare.compare_case(case_result, reference, [(hours[0] * H, hours[3] * H)])

    assert case_result["status"] == core_cases.AXIS_MISMATCH


def test_clock_change_keeps_every_time_label_unique(monkeypatch):
    if not hasattr(time, "tzset"):
        pytest.skip("time.tzset is not available")
    monkeypatch.setenv("TZ", "Europe/Berlin")
    time.tzset()
    try:
        first = calendar.timegm((2026, 10, 25, 0, 30, 0)) / H
        labels = oa_values.unique_time_labels([first, first + 1.0])
    finally:
        monkeypatch.undo()
        time.tzset()

    assert len(set(labels)) == 2
    assert labels[0].endswith("+0200") and labels[1].endswith("+0100")


# ---------------------------------------------------------------------------
# Robustness against damaged or contradictory input
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("change, message", [
    (lambda data: data.update(cases={"A": {}}), "cases must be a list"),
    (lambda data: data["cases"].append({"id": "A.1", "outages": []}), "not allowed"),
    (lambda data: data["cases"].append({"id": "B", "outages": "FS1"}), "outages must be a list"),
    (lambda data: data["cases"].append({"id": "C", "outages": [], "overrides": {"FS1": [5]}}), "own dates"),
    (lambda data: data["cases"].append({"id": "D", "outages": [], "overrides": {"FS1": [9, 5]}}), "own dates"),
    (lambda data: data.update(exclusive_groups=[["A", "B"]]), "alternatives are no longer supported"),
    (lambda data: data.update(rules=[{"kind": "order", "first": "FS1"}]), "needs a first and a second"),
    (lambda data: data.update(background="FS0"), "background"),
])
def test_damaged_configuration_is_named_before_anything_reads_it(change, message):
    data = config([])
    change(data)

    problems = planning_case_config.validate_case_config(data)

    assert any(message in problem for problem in problems), problems
    with pytest.raises(runtime_errors.OutageAssessmentError, match="cannot be used"):
        planning_requests.resolve_request(data, [], PERIOD)


def test_window_that_ends_before_it_starts_is_refused():
    broken = record("FS1", kw(11), kw(10))

    plan = planning_requests.resolve_request(config([case("A", broken)]), [broken], PERIOD)["cases"][0]

    assert plan["status"] == oa_config.PLAN_NOT_EVALUATED
    assert "ends before it starts" in plan["reason"]


def test_unknown_or_ignored_fixed_outages_are_warned_about():
    ignored = record("FS0", kw(10), kw(11), ignored=True)
    fs1 = record("FS1", kw(10), kw(11))

    request = planning_requests.resolve_request(config([case("A", fs1)], background=[ignored["key"], "gone"]), [ignored, fs1], PERIOD)

    assert [item["name"] for item in request["background"]] == ["FS0"]
    assert len(request["warnings"]) == 2


@pytest.mark.parametrize("fraction, text", [(None, "n/a"), (0.0, "0 %"), (0.0004, "0.1 %"), (0.996, "99.6 %"),
                                            (0.9989, "99.9 %"), (0.9995, "100 %"), (1.0, "100 %")])
def test_coverage_text_never_says_complete_when_the_verdict_does_not(fraction, text):
    assert oa_values.percent_text(fraction) == text


def test_comparison_of_released_series_is_refused_with_a_clear_message():
    reference, case_result, hours = _case_pair([90] * 6, [90] * 6)
    qds_effects.release_values(case_result)

    with pytest.raises(runtime_errors.OutageAssessmentError, match="already released"):
        core_compare.compare_case(case_result, reference, [(hours[0] * H, hours[2] * H)])


# ---------------------------------------------------------------------------
# Fast paths give the same results as the plain definitions
# ---------------------------------------------------------------------------
class _LongElmRes:
    """500 hourly rows: one line and one node that loses its voltage for a while."""

    def __init__(self, rows=500):
        import random
        rng = random.Random(7)
        self.rows = rows
        line = gl_obj("Line", "ElmLne")
        node = gl_obj("Bus", "ElmTerm")
        self.objects = (None, line, node, gl_obj("Quasi-Dynamic Simulation", "ComStatsim"))
        self.variables = ("b:tnow", "c:loading", "m:u", "b:noconv")
        self.units = ("h", "%", "p.u.", "")
        loading = [round(rng.uniform(40, 120), 1) for _ in range(rows)]
        loading[10] = loading[20] = max(loading) + 1  # a tie: the first time counts
        voltage = [rng.uniform(0.9, 1.1) for _ in range(rows)]
        voltage[100:130] = [0.0] * 30
        self.columns = ([float(row) for row in range(rows)], loading, voltage, [0.0] * rows)

    def GetNumberOfRows(self):
        return self.rows

    def GetNumberOfColumns(self):
        return len(self.columns)

    def GetVariable(self, column):
        return self.variables[column]

    def GetObject(self, column):
        return self.objects[column]

    def GetUnit(self, column):
        return self.units[column]

    def GetColumnValues(self, vector, column):
        vector.V = list(self.columns[column])
        return 0


@pytest.fixture(autouse=True)
def _column_buffer(monkeypatch):
    class IntVec:
        def GetClassName(self):
            return "IntVec"
    monkeypatch.setattr(pf_columns, "COLUMN_BUFFER", IntVec())


def gl_obj(name, kind):
    class Obj:
        loc_name = name
        uknom = 110.0

        def GetClassName(self):
            return kind

        def GetFullName(self):
            return "P\\{}.{}".format(name, kind)
    return Obj()


def test_extraction_keeps_no_plot_points_and_the_exact_statistics():
    # The per-series plot points were no longer read by any report but held most of the memory.
    result = _LongElmRes()

    series, labels, plot_times, *_ = qds_extract.collect_series(result)

    for item in series:
        values = [None if value == core_series.MISSING else value for value in item["values"]]
        full = {"points": [(labels[row], plot_times[row], value) for row, value in enumerate(values)]}
        assert "points" not in item
        assert item["statistics"] == core_series.statistics(full)
        assert "p95" not in item["statistics"]
    line = next(item for item in series if item["category"] == "line")
    assert line["statistics"]["time_max"] == labels[10]


@pytest.mark.parametrize("values", [[1.0, 3.0, 3.0, None, 0.5, 0.5], [None, 2.0], [5.0], [None, None]])
def test_array_statistics_equal_the_point_statistics(values):
    labels = ["t{}".format(row) for row in range(len(values))]
    points = {"points": [(label, float(row), value) for row, (label, value) in enumerate(zip(labels, values))]}

    assert core_series.array_statistics(core_series.value_array(values), labels) == core_series.statistics(points)


@pytest.mark.parametrize("item", [LINE, NODE, {"category": "voltage", "limits": (0.98, 1.02)}])
def test_excess_function_keeps_the_definition(item):
    measure = core_compare.excess_function(item)
    for value in (0.0, 0.5, 0.94, 0.95, 0.951, 1.0, 1.05, 1.0501, 1.2, 99.9, 100.0, 100.01, 150.0):
        if item["category"] == "line":
            expected = max(0.0, value - oa_config.LOADING_MAX)
        else:
            lower, upper = item["limits"]
            expected = max(0.0, lower - value, value - upper)
        assert measure(value) == pytest.approx(expected, abs=0)


def test_compare_element_agrees_with_individual_time_steps():
    import random
    rng = random.Random(3)
    for item, low, high in ((LINE, 80.0, 115.0), (NODE, 0.9, 1.1)):
        ref = [rng.uniform(low, high) for _ in range(300)]
        case_values = [value + rng.uniform(-5, 5) * (0.01 if item is NODE else 1) for value in ref]
        if item is NODE:
            case_values[50:60] = [None] * 10
        hours = [float(row) for row in range(300)]
        steps = core_series.row_steps(hours)
        record_c = core_compare.compare_element(item, core_series.value_array(case_values), core_series.value_array(ref), range(300), steps,
                                      ["t{}".format(row) for row in range(300)])

        statuses = [core_compare.compare_element(item, core_series.value_array([c]), core_series.value_array([r]), [0], [1.0], ["t0"])["status"]
                    for r, c in zip(ref, case_values)]
        assert record_c["status"] == core_compare._worst_status([status for status in statuses if status])
        caused = sum(steps[row] for row, status in enumerate(statuses) if status in core_compare.CAUSED_STATUSES)
        measure = core_compare.excess_function(item)
        violated = sum(steps[row] for row, value in enumerate(case_values) if value is not None and measure(value) > 0)
        assert record_c["caused_hours"] == pytest.approx(caused)
        assert record_c["violation_hours"] == pytest.approx(violated)


# ---------------------------------------------------------------------------
# Case editor: every step of the case manager, without a window
# (gui_NN refers to the functional checks 1-20 of the GUI specification)
# ---------------------------------------------------------------------------
@pytest.fixture
def editor():
    outages = [record("FS1", kw(10), kw(11), ["Project\\L1.ElmLne"]), record("FS2", kw(10) + 2 * 24 * H, kw(12), ["Project\\L2.ElmLne"]),
               record("FS3", kw(40), kw(41), ["Project\\L3.ElmLne"]), record("FS4 Ignored", kw(20), kw(21), ignored=True),
               record("FS0 Background", kw(9), kw(13), ["Project\\L9.ElmLne"])]
    outages[2]["equipment_name"] = "Transformer T300"
    data = config([case("A", outages[0], outages[1]), case("B", outages[2])])
    return gui_editor.CaseEditor(outages, data, PERIOD), outages


def members(edit, case_id):
    return [row[1][1] for row in edit.outage_rows(case_id, gui_texts.OUTAGE_FILTERS[1])]


def test_gui_01_to_03_each_case_shows_its_own_outages_and_switching_back_changes_nothing(editor):
    edit, _ = editor

    first = members(edit, "A")
    other = members(edit, "B")

    assert first == ["FS1", "FS2"] and other == ["FS3"]
    assert members(edit, "A") == first


def test_gui_04_and_06_adding_updates_the_case_and_an_outage_may_be_in_several_cases(editor):
    edit, outages = editor

    assert edit.add_outage("A", outages[2]["key"]) is None

    assert members(edit, "A") == ["FS1", "FS2", "FS3"]
    marks = dict((key, cells[0]) for key, cells in edit.outage_rows("A"))
    assert marks[outages[2]["key"]] == gui_texts.MARK_IN_CASE
    assert members(edit, "B") == ["FS3"]


def test_gui_no_duplicate_assignment_and_no_case_means_no_assignment(editor):
    edit, outages = editor

    assert edit.add_outage("A", outages[0]["key"]) == "FS1 is already part of Case A."
    assert edit.add_outage(None, outages[0]["key"]) == "Select a planning case first."
    assert edit.add_outage("A", "gone") == "This planned outage no longer exists in the project."
    assert members(edit, "A") == ["FS1", "FS2"]


def test_gui_05_and_09_removing_and_deleting_never_touch_the_planned_outages(editor):
    edit, outages = editor
    before = [dict(item) for item in outages]

    edit.remove_outage("A", outages[0]["key"])
    edit.delete_case("B")

    assert members(edit, "A") == ["FS2"]
    assert edit.case_ids() == ["A"]
    assert outages == before and len(edit.records) == 5
    assert [cells[1] for _, cells in edit.outage_rows("A")] == ["FS1", "FS2", "FS3", "FS4 Ignored", "FS0 Background"]


def test_gui_07_copying_a_case_copies_its_assignments_and_stays_independent(editor):
    edit, outages = editor

    identifier, problem = edit.copy_case("A")
    edit.remove_outage(identifier, outages[0]["key"])

    assert (identifier, problem) == ("C1", None)
    assert members(edit, "C1") == ["FS2"]
    assert members(edit, "A") == ["FS1", "FS2"]
    assert edit.case("C1")["name"] == "Case A (copy)"


def test_gui_08_renaming_keeps_the_id_and_other_cases(editor):
    edit, _ = editor
    other = json.loads(json.dumps(edit.case("B")))

    edit.rename_case("A", "  Summer measures  ")

    assert edit.case("A")["name"] == "Summer measures"
    assert edit.case("A")["id"] == "A"
    assert edit.case("B") == other


def test_gui_deleting_a_case_keeps_shared_assignments_in_other_cases(editor):
    edit, _ = editor
    third, _ = edit.copy_case("A")
    other = json.loads(json.dumps(edit.case(third)))

    edit.delete_case("A")

    assert edit.case("A") is None
    assert edit.case(third) == other
    assert edit.case_statuses()[third] == "ready"
    assert planning_case_config.validate_case_config(edit.config) == []


def test_gui_10_fixed_outages_stay_apart_from_case_outages(editor):
    edit, outages = editor
    background = outages[4]["key"]

    assert edit.set_fixed(background, True) is None
    assert "fixed background outage" in edit.add_outage("A", background)
    assert "remove it from that case first" in edit.set_fixed(outages[0]["key"], True)
    assert edit.outage_counts("A") == (len(outages), 2, 1)
    assert dict(edit.summary()[0])["Reference"].startswith("Rfix")
    edit.set_fixed(background, False)
    assert dict(edit.summary()[0])["Reference"].startswith("R0")


def test_gui_11_and_12_the_list_copes_with_many_outages(editor):
    _, outages = editor
    many = outages + [record("FS{:04d}".format(i), kw(10), kw(11), ["Project\\X{}.ElmLne".format(i)]) for i in range(5000)]
    edit = gui_editor.CaseEditor(many, config([case("A", many[0])]), PERIOD)

    started = time.perf_counter()
    found = edit.outage_rows("A")
    elapsed = time.perf_counter() - started

    assert len(found) == len(many)
    assert elapsed < 0.5
    assert [cells[1] for _, cells in edit.outage_rows("A") if cells[6] == "Ignored in PowerFactory"] == ["FS4 Ignored"]
    assert outages[0]["key"] in [key for key, _ in edit.outage_rows("A", gui_texts.OUTAGE_FILTERS[1])]


def test_gui_13_timeline_shows_overlaps_and_keeps_far_apart_outages_readable(editor):
    edit, outages = editor
    edit.add_outage("A", outages[2]["key"])

    items, overlaps = edit.timeline("A")
    position, breaks = gui_tables.timeline_scale([(start, end) for _, start, end, _ in items], 600)

    assert [name for name, *_ in items] == ["FS1", "FS2", "FS3"]
    assert overlaps == [(kw(10) + 2 * 24 * H, kw(11))]
    assert len(breaks) == 1, "the 29 empty weeks between KW11 and KW40 are shortened"
    widths = [position(end) - position(start) for _, start, end, _ in items]
    assert min(widths) > 100, widths
    assert [round(position(moment)) for moment in (kw(10), kw(41))] == [0, 600]


def test_timeline_scale_is_monotonic_and_needs_a_window():
    position, _ = gui_tables.timeline_scale([(0, 10), (1000, 1010)], 500)

    xs = [position(moment) for moment in (0, 5, 10, 500, 1000, 1005, 1010)]
    assert xs == sorted(xs) and xs[0] == 0 and round(xs[-1]) == 500
    assert gui_tables.timeline_scale([(None, None)], 500) == (None, [])


def test_gui_14_and_16_n1_rules_and_no_time_optimisation_remains(editor):
    edit, _ = editor

    assert edit.set_assessments(False, False) == "Select at least one assessment."
    assert edit.set_assessments(False, False, True) is None and edit.config["assessments"] == ["(n-1)'"]
    assert not planning_case_config.validate_case_config(edit.config), "(n-1)' alone: calculated, but compared with nothing"
    # n-1 only: no quasi-dynamic simulation, the n-1 time sweep runs alone.
    assert edit.set_assessments(False, True) is None and edit.config["assessments"] == ["n-1"]
    assert not planning_case_config.validate_case_config(edit.config)
    assert edit.set_assessments(False, True, True) is None and edit.config["assessments"] == ["n-1", "(n-1)'"]
    assert edit.set_assessments(True, False, True) is None and edit.config["assessments"] == ["n-0", "(n-1)'"]
    assert not planning_case_config.validate_case_config(edit.config)
    assert edit.set_assessments(True, True, True) is None
    assert edit.config["assessments"] == ["n-0", "n-1", "(n-1)'"]
    assert not planning_case_config.validate_case_config(edit.config)
    assert edit.set_assessments(True, False) is None
    assert edit.config["assessments"] == ["n-0"] and "mode" not in edit.config
    optimised = gui_editor.CaseEditor(edit.records, dict(edit.config, mode="optimized"), PERIOD)
    assert "mode" not in optimised.config
    assert not any("optimi" in (label + value).lower() or "window" in label.lower() for label, value in edit.summary()[0])


def test_gui_15_preview_names_the_comstatsim_period_and_the_runs(editor):
    edit, _ = editor

    values = dict(edit.summary()[0])

    assert values["QDS period"].startswith("planned outages ") and qds_period.qds_period_text(PERIOD) in values["QDS period"]
    assert values["Cases selected"] == "2 of 2: Case A, Case B"
    assert values["Valid cases"] == "2"
    assert values["Calculation runs"] == "1 reference + 2 case run(s)"
    assert values["Assessment"] == "n-0/(n-0)' quasi-dynamic simulation"


def test_gui_preview_and_overview_announce_no_simulation_that_will_not_run(editor):
    edit, _ = editor
    edit.set_assessments(False, True, True)

    preview = edit.calculation_preview()
    assert "separate QDS run" not in preview and "(n-0)'" not in preview
    assert "QDS period: none, no quasi-dynamic simulation in this run" in preview
    assert "n-1 and (n-1)'; study times in the outage windows; no QDS run" in preview
    assert dict(edit.summary()[0])["Calculation runs"] == "no QDS run, only n-1 and (n-1)'"

    edit.set_assessments(True, True)
    assert edit.calculation_preview().count("separate QDS run") == 2
    edit.kept_stamps = ["261220-101400"]
    edit.set_evaluate_stamp("261220-101400")
    assert "separate QDS run" not in edit.calculation_preview()
    assert dict(edit.summary()[0])["Calculation runs"].startswith("none, the kept run of ")


def test_gui_preview_lists_problems_instead_of_hiding_them(editor):
    edit, outages = editor
    edit.add_case("Empty")

    lines, problems = edit.summary()

    assert dict(lines)["Valid cases"] == "2"
    assert problems == ["Empty: Not calculated: no planned outage is assigned."]
    assert edit.problem_rows() == [("Empty", "Not calculated: no planned outage is assigned.")]


def test_gui_switched_off_cases_are_neither_calculated_nor_lost(editor):
    edit, _ = editor

    edit.set_enabled("B", False)
    request = edit.request()

    assert [plan["id"] for plan in request["cases"]] == ["A"] and request["disabled"] == ["B"]
    assert [row[0] for row in edit.case_rows()] == ["A", "B"]
    assert dict(edit.summary()[0])["Cases selected"] == "1 of 2: Case A"


def test_cases_can_freely_share_outages_without_affecting_each_other(editor):
    edit, outages = editor
    key = outages[0]["key"]
    assert edit.add_outage("B", key) is None
    before = json.loads(json.dumps(edit.case("B")))

    edit.remove_outage("A", key)
    edit.set_enabled("A", False)
    edit.delete_case("A")

    assert edit.case("B") == before
    assert key in edit.case("B")["outages"]
    assert edit.case_statuses()["B"] == "ready"


def test_gui_rules_between_outages_are_checked(editor):
    edit, outages = editor
    first, second = outages[0]["key"], outages[1]["key"]

    assert edit.add_rule("not_overlap", first, second) is None
    assert edit.add_rule("not_overlap", first, second) == "This rule exists already."
    assert edit.add_rule("order", first, first) == "A rule needs two different planned outages."
    assert edit.rule_rows() == [(0, ("FS1", "must not overlap", "FS2"))]
    assert "must not overlap" in edit.request()["cases"][0]["reason"]
    edit.remove_rule(0)
    assert edit.config["rules"] == []


def test_gui_own_dates_are_checked_and_removable(editor):
    edit, outages = editor
    key = outages[0]["key"]

    assert edit.set_own_dates("B", key, "2026-10-01 00:00", "2026-10-02 00:00") == "Select a planned outage that belongs to the selected case."
    assert edit.set_own_dates("A", key, "01.10.2026", "x") == "Use the format YYYY-MM-DD HH:MM."
    assert edit.set_own_dates("A", key, "2026-10-02 00:00", "2026-10-01 00:00") == "The end must lie after the start."
    assert edit.set_own_dates("A", key, "2026-10-01 00:00", "2026-10-02 00:00") is None
    assert dict(edit.outage_rows("A", gui_texts.OUTAGE_FILTERS[1]))[key][3].endswith(" *")
    assert edit.set_own_dates("A", key, "", "") is None and edit.case("A")["overrides"] == {}


def test_gui_ids_are_generated_and_the_engineer_only_names_cases(editor):
    edit, outages = editor

    assert edit.next_case_id() == "C1"
    first, _ = edit.add_case("")
    second, _ = edit.add_case("  Winter  ")
    edit.delete_case(first)

    assert (first, second) == ("C1", "C2")
    assert edit.case(second)["name"] == "Winter"
    assert edit.next_case_id() == "C1", "a freed number is used again"
    assert dict(edit.details(outages[0]["key"]))["Used in cases"] == "Case A"


def test_gui_at_most_five_cases(editor):
    edit, _ = editor
    created = [edit.add_case("Extra {}".format(number)) for number in range(3)]

    assert [problem for _, problem in created] == [None, None, None]
    assert len(edit.case_ids()) == oa_config.MAX_CASES == 5
    assert edit.add_case("Sixth") == (None, edit.limit_problem())
    assert edit.copy_case("A") == (None, edit.limit_problem())
    assert "At most 5 planning cases" in edit.limit_problem()
    assert len(edit.case_ids()) == 5


def test_gui_one_case_per_outage_stops_at_five(editor):
    edit, outages = editor
    edit.set_fixed(outages[4]["key"], True)

    assert edit.one_case_per_outage() is None
    assert [row[2] for row in edit.case_rows()] == ["FS1", "FS2", "FS3"], "ignored and fixed outages get no case"
    many = outages + [record("FS{:02d}".format(i), kw(10), kw(11), ["Project\\Y{}.ElmLne".format(i)]) for i in range(6)]
    crowded = gui_editor.CaseEditor(many, config([]), PERIOD)
    assert crowded.one_case_per_outage() == "Only the first 5 of 10 planned outages got a case (at most 5 cases)."
    assert crowded.case_ids() == ["C1", "C2", "C3", "C4", "C5"]


def test_the_upgrade_note_is_shown_until_the_cases_are_saved(tmp_path, monkeypatch):
    monkeypatch.setattr(oa_config, "CASE_CONFIG_DIR", str(tmp_path))
    fs1, fs2 = record("FS1", kw(10), kw(11)), record("FS2", kw(12), kw(13))
    old = config([case("A", fs1), case("B", fs2, includes=["A"])], schema_version=1, exclusive_groups=[])
    legacy = planning_case_config.legacy_case_config_path("Project")
    with open(legacy, "w", encoding="utf-8") as handle:
        json.dump(old, handle)
    path = planning_case_config.case_config_path("Project")

    edit = gui_editor.CaseEditor([fs1, fs2], planning_case_config.load_case_config(path), PERIOD)
    assert any(where == "configuration" for where, _ in edit.problem_rows()), "the note is shown once"
    planning_case_config.save_case_config(path, edit.config, "operator")

    assert "migration_note" not in edit.config
    stored = json.loads(open(path, encoding="utf-8").read())
    assert "migration_note" not in stored and stored["schema_version"] == 2
    again = gui_editor.CaseEditor([fs1, fs2], planning_case_config.load_case_config(path), PERIOD)
    assert again.problem_rows() == [] and again.case("B")["outages"] == [fs2["key"], fs1["key"]]


def test_this_version_never_overwrites_the_file_of_the_delivered_script(tmp_path, monkeypatch):
    monkeypatch.setattr(oa_config, "CASE_CONFIG_DIR", str(tmp_path))
    legacy, path = planning_case_config.legacy_case_config_path("Project\\Grid.IntPrj"), planning_case_config.case_config_path("Project\\Grid.IntPrj")
    assert path.endswith(".v2.json") and path != legacy and path[:-len(".v2.json")] == legacy[:-len(".json")]
    old = config([case("A")], schema_version=1, exclusive_groups=[])
    with open(legacy, "w", encoding="utf-8") as handle:
        json.dump(old, handle)
    before = open(legacy, encoding="utf-8").read()

    loaded = planning_case_config.load_case_config(path)  # nothing saved by this version yet: read the 8.0 file
    assert loaded["schema_version"] == 2 and loaded["cases"][0]["id"] == "A"
    planning_case_config.save_case_config(path, loaded, "operator")

    assert open(legacy, encoding="utf-8").read() == before, "the schema-1 file stays for the delivered script"
    assert planning_case_config.load_case_config(path)["revision"] == 1


def test_outage_choices_are_built_once(editor):
    edit, _ = editor
    assert edit.outage_choices() is edit.outage_choices()


def test_the_window_fits_the_screen_and_opens_centred():
    assert gui_tables.window_geometry(1920, 1080) == "1480x860+220+90"
    assert gui_tables.window_geometry(1366, 768) == "1174x660+96+34"
    assert gui_tables.window_geometry(1024, 600) == "900x600+62+0"
    for width, height in ((1920, 1080), (1366, 768), (1024, 600), (800, 500)):
        size, x, y = gui_tables.window_geometry(width, height).split("+")
        w, h = (int(part) for part in size.split("x"))
        assert w <= width and h <= height and int(x) + w <= width and int(y) + h <= height
        assert gui_tables.minimum_window_size(width, height) <= (width, height)


def test_one_case_per_outage_takes_outages_outside_the_comstatsim_period_too():
    outside = record("FS Next year", PERIOD[1] + WEEK, PERIOD[1] + 2 * WEEK)
    inside = [record("FS{}".format(i), kw(10), kw(11), ["Project\\W{}.ElmLne".format(i)]) for i in range(4)]
    edit = gui_editor.CaseEditor([outside] + inside, config([]), PERIOD)

    assert edit.one_case_per_outage() is None
    assert [row[2] for row in edit.case_rows()][0] == "FS Next year"


def test_copy_keeps_own_dates_independent(editor):
    edit, outages = editor
    key = outages[0]["key"]
    edit.case("A")["overrides"] = {key: [kw(10), kw(11)]}
    copy, _ = edit.copy_case("A")
    edit.case(copy)["overrides"][key][0] = kw(9)

    assert edit.case("A")["overrides"][key] == [kw(10), kw(11)]
    assert edit.case(copy)["overrides"][key][0] == kw(9)
    assert "includes" not in edit.case(copy) and "requires" not in edit.case(copy)


def test_legacy_cases_are_flattened_once_and_then_stay_independent(tmp_path):
    fs1, fs2 = record("FS1", kw(10), kw(11)), record("FS2", kw(10), kw(11))
    data = config([case("A", fs1, overrides={fs1["key"]: [kw(20), kw(21)]}),
                   case("B", fs2, includes=["A"], requires=["A"]),
                   case("C", includes=["B", "A"])], schema_version=1, exclusive_groups=[["A", "B"]])
    path = tmp_path / "cases.json"
    original = json.dumps(data)
    path.write_text(original)

    loaded = planning_case_config.load_case_config(str(path))
    assert path.read_text() == original, "loading or cancelling must not rewrite the saved configuration"
    assert loaded["schema_version"] == 2 and "exclusive_groups" not in loaded
    assert all("includes" not in item and "requires" not in item for item in loaded["cases"])
    assert loaded["cases"][1]["outages"] == [fs2["key"], fs1["key"]]
    assert loaded["cases"][2]["outages"] == [fs2["key"], fs1["key"]]
    assert loaded["cases"][2]["overrides"] == {fs1["key"]: [kw(20), kw(21)]}
    edit = gui_editor.CaseEditor([fs1, fs2], loaded, PERIOD)
    assert any("independent" in text for _, text in edit.problem_rows())
    edit.delete_case("A")
    edit.remove_outage("B", fs1["key"])
    assert edit.case("C")["outages"] == [fs2["key"], fs1["key"]]
    assert edit.case("B").get("enabled", True) is True
    planning_case_config.save_case_config(str(path), edit.config)
    assert planning_case_config.load_case_config(str(path)) == json.loads(path.read_text())


def test_rule_choices_keep_outages_with_the_same_name_apart():
    first = record("FS Line", kw(10), kw(11), ["Project\\A.ElmLne"])
    second = dict(record("FS Line", kw(12), kw(13), ["Project\\B.ElmLne"]), key="Project\\Other\\FS Line.IntPlannedout")
    edit = gui_editor.CaseEditor([first, second], config([]), PERIOD)
    choices = dict(edit.outage_choices())

    assert len(choices) == 2 and set(choices.values()) == {first["key"], second["key"]}
    label = next(label for label, key in choices.items() if key == second["key"])
    assert edit.add_rule("not_overlap", choices[label], first["key"]) is None
    assert edit.config["rules"] == [{"kind": "not_overlap", "first": second["key"], "second": first["key"]}]
    assert edit.rule_rows()[0][1][0] == label


def test_statuses_problems_and_preview_share_one_resolution(editor, monkeypatch):
    edit, outages = editor
    calls = []
    original = planning_requests.resolve_request
    monkeypatch.setattr(planning_requests, "resolve_request", lambda *args, **kw: calls.append(1) or original(*args, **kw))

    edit.case_statuses(), edit.problem_rows(), edit.summary(), edit.case_statuses()
    assert len(calls) == 1
    edit.remove_outage("A", outages[0]["key"])
    edit.case_statuses()
    assert len(calls) == 2, "a change resolves again"


def test_calculation_preview_lists_effective_settings_and_keeps_blocked_cases_out(editor):
    edit, outages = editor
    edit.set_fixed(outages[4]['key'], True)
    clone, _ = edit.copy_case('A')
    empty, _ = edit.add_case('Empty')
    preview = edit.calculation_preview()
    assert 'Reference: Rfix' in preview
    assert 'Shared background: FS0 Background' in preview
    assert 'reuse result from A' in preview
    assert "(n-0)'; complete QDS period" in preview
    assert 'FS1: ' + oa_values._format_pf_time(outages[0]['window'][0]) in preview
    assert 'Not calculated: Empty' in preview
    assert 'Empty ({})'.format(empty) not in preview
    edit.set_enabled('A', False)
    preview = edit.calculation_preview()
    assert 'Case A (A)' not in preview
    assert 'reuse result from A' not in preview
    assert 'Case A (copy) ({})'.format(clone) in preview


def test_more_than_five_cases_are_refused_where_engineers_define_them():
    outages = [record("FS{}".format(i), kw(10), kw(11), ["Project\\Z{}.ElmLne".format(i)]) for i in range(6)]
    data = config([case("K{}".format(i), item) for i, item in enumerate(outages)])

    assert "at most 5 planning cases" in " ".join(planning_case_config.validate_case_config(data))
    with pytest.raises(runtime_errors.OutageAssessmentError, match="at most 5 planning cases"):
        planning_requests.resolve_request(data, outages, PERIOD, "saved")
    assert len(planning_requests.resolve_request(data, outages, PERIOD, "per_outage")["cases"]) == 6, "the window-less mode keeps every outage"


def test_a_saved_file_with_too_many_cases_still_opens_so_cases_can_be_deleted(tmp_path, monkeypatch):
    monkeypatch.setattr(oa_config, "CASE_CONFIG_DIR", str(tmp_path))
    outages = [record("FS{}".format(i), kw(10), kw(11), ["Project\\Z{}.ElmLne".format(i)]) for i in range(6)]
    data = config([case("K{}".format(i), item) for i, item in enumerate(outages)])
    data["cases"][5]["enabled"] = False
    path = str(tmp_path / "old.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle)  # as Outage Assessment 8.0 saved it, without a case limit

    loaded = planning_case_config.load_case_config(path)
    edit = gui_editor.CaseEditor(outages, loaded, PERIOD)
    statuses = edit.case_statuses()
    assert statuses["K5"] == "excluded" and statuses["K0"] == "not calculated"
    assert "at most 5 planning cases" in " ".join(problem for _, problem in edit.problem_rows())
    with pytest.raises(runtime_errors.OutageAssessmentError, match="at most 5 planning cases"):
        planning_case_config.save_case_config(path, loaded, "operator")
    edit.delete_case("K5")
    assert set(edit.case_statuses().values()) == {"ready"}, "after deleting one the configuration works again"


def test_gui_20_saved_assignments_come_back_unchanged(editor, tmp_path):
    edit, outages = editor
    edit.add_outage("B", outages[0]["key"])
    edit.set_enabled("A", False)
    path = str(tmp_path / "cases.json")

    planning_case_config.save_case_config(path, edit.config, "operator")
    again = gui_editor.CaseEditor(outages, planning_case_config.load_case_config(path), PERIOD)

    assert members(again, "A") == ["FS1", "FS2"] and members(again, "B") == ["FS1", "FS3"]
    assert again.case("A")["enabled"] is False and again.config["assessments"] == ["n-0"]


def test_gui_the_editor_never_changes_the_configuration_it_was_given(editor):
    _, outages = editor
    original = planning_case_config.empty_case_config()

    edit = gui_editor.CaseEditor(outages, original, PERIOD)
    edit.add_case("A")

    assert original["cases"] == []


@pytest.mark.parametrize("change, message", [
    (lambda data: data.update(assessments=[]), "assessments must name"),
    (lambda data: data.update(assessments=["n-2"]), "assessments must name"),
    (lambda data: data["cases"].append({"id": "E", "outages": [], "enabled": "yes"}), "enabled must be"),
])
def test_assessments_and_enabled_flags_are_validated(change, message):
    data = config([])
    change(data)

    assert any(message in problem for problem in planning_case_config.validate_case_config(data))


# ---------------------------------------------------------------------------
# Table filters, sorting and column widths of the case manager
# ---------------------------------------------------------------------------
ROWS = [("a", ("FS Bedarf 1", "NE_L1", 2, "in case")), ("b", ("FS Bedarf 2", "NE_L2", 10, "")),
        ("c", ("FS Nord", "Transformer T3", 1, "fixed"))]


@pytest.mark.parametrize("filters, keys", [
    ({}, ["a", "b", "c"]),
    ({0: ("contains", "bedarf")}, ["a", "b"]),
    ({1: ("contains", "t3")}, ["c"]),
    ({0: ("contains", "bedarf"), 1: ("contains", "l2")}, ["b"]),
    ({3: ("equals", "")}, ["b"]),
    ({3: ("equals", "fixed")}, ["c"]),
    ({2: ("contains", "1")}, ["b", "c"]),  # numbers filter as text: "1" is in 10 and 1
])
def test_filter_rows_matches_every_column_filter(filters, keys):
    assert [key for key, _ in gui_tables.filter_rows(ROWS, filters)] == keys


def test_filter_rows_never_changes_the_rows():
    before = list(ROWS)
    gui_tables.filter_rows(ROWS, {0: ("contains", "x")})
    assert ROWS == before


def test_sort_rows_orders_numbers_by_value_and_text_alphabetically():
    assert [key for key, _ in gui_tables.sort_rows(ROWS, 2)] == ["c", "a", "b"]
    assert [key for key, _ in gui_tables.sort_rows(ROWS, 2, descending=True)] == ["b", "a", "c"]
    assert [key for key, _ in gui_tables.sort_rows(ROWS, 1)] == ["a", "b", "c"]
    assert [key for key, _ in gui_tables.sort_rows(ROWS, 3)] == ["b", "c", "a"], "empty first, then alphabetical"


@pytest.mark.parametrize("width", [200, 400, 532, 800, 1200])
def test_column_widths_fill_the_table_and_keep_flexible_columns_readable(width):
    columns = [(66, False), (140, True), (110, True), (106, False), (106, False), (132, False)]

    widths = gui_tables.column_widths(columns, width)

    assert sum(widths) == width
    if width >= 410 + 0.6 * 250:
        assert widths[0] == 66 and widths[3] == 106, "fixed columns keep their width while there is room"
        assert widths[1] >= 0.6 * 140 - 1
    else:
        assert widths[1] / 140.0 == pytest.approx(widths[0] / 66.0 * 0.6, rel=0.1), "everything shrinks in proportion"


@pytest.mark.parametrize("changes", [
    {"includes": "A"}, {"requires": [None]}, {"includes": ["missing"]},
])
def test_invalid_legacy_references_are_reported_without_rewriting_the_file(tmp_path, changes):
    data = config([case("A", **changes)], schema_version=1)
    path = tmp_path / "cases.json"
    original = json.dumps(data)
    path.write_text(original)
    with pytest.raises(runtime_errors.OutageAssessmentError, match="cannot be upgraded"):
        planning_case_config.load_case_config(str(path))
    assert path.read_text() == original


def test_migration_preserves_parent_first_dates_and_explicit_disabled_cases():
    fs1 = record("FS1", kw(10), kw(11))
    data = config([case("A", fs1, includes=["B"], overrides={fs1["key"]: [kw(20), kw(21)]}),
                   case("B", fs1, enabled=False, overrides={fs1["key"]: [kw(30), kw(31)]})], schema_version=1)
    upgraded = planning_case_config.upgrade_case_config(data)
    assert upgraded["cases"][0]["outages"] == [fs1["key"]]
    assert upgraded["cases"][0]["overrides"][fs1["key"]] == [kw(20), kw(21)]
    assert upgraded["cases"][1]["enabled"] is False
    assert data["schema_version"] == 1 and data["cases"][0]["includes"] == ["B"]


def test_plain_legacy_configuration_opens_without_a_migration_warning():
    data = config([case("A", includes=[], requires=[])], schema_version=1, exclusive_groups=[])
    upgraded = planning_case_config.upgrade_case_config(data)
    assert planning_case_config.validate_case_config(upgraded) == []
    assert "migration_note" not in upgraded


@pytest.mark.parametrize("start, end, days", [
    ("2032-05-03 20:00", "2032-05-03 22:59", 1),
    ("2032-07-12 07:00", "2032-08-06 20:30", 26),
    ("2032-05-03 20:00 *", "2032-05-05 00:00 *", 2),
    ("?", "2032-05-05 00:00", "-"),
])
def test_outage_days_counts_the_calendar_days_in_force(start, end, days):
    assert gui_tables.outage_days(start, end) == days


class _Outage:
    """An IntPlannedout as far as own dates need it; its folder copies it like PowerFactory."""

    def __init__(self, folder, name, components, starttime=kw(10), endtime=kw(11)):
        self.folder, self.loc_name, self.components = folder, name, components
        self.starttime, self.endtime, self.outserv = starttime, endtime, 0

    def GetParent(self):
        return self.folder

    def GetFullName(self):
        return "Project\\Outages\\" + self.loc_name

    def GetClassName(self):
        return "IntPlannedout"

    def Delete(self):
        self.folder.children.remove(self)


class _Folder:
    def __init__(self):
        self.children = []

    def GetContents(self, *args):
        return list(self.children)

    def AddCopy(self, original):
        copy = _Outage(self, original.loc_name + "(1)", original.components, original.starttime, original.endtime)
        self.children.append(copy)
        return copy


def test_own_dates_are_calculated_with_a_kept_outage_and_leave_the_original(monkeypatch):
    monkeypatch.setattr(pf_outages, "_outage_parts", lambda outage: ([], {"line": None}))
    folder = _Folder()
    original = _Outage(folder, "FS1", ["line"])
    folder.children.append(original)
    fs1 = {"key": "fs1", "name": "FS1", "_object": original, "component_keys": ["line"], "window": (kw(10), kw(11))}
    plan = {"id": "C1", "overridden": [fs1], "windows": {"fs1": (kw(40), kw(41))}}

    class Logger:
        def detail(self, *args, **kwargs):
            pass

        write = detail

    with qds_outages.case_outages(plan, [fs1], Logger()) as own:
        copy = own[0]["_object"]
        assert copy is not original and copy.loc_name == "OA_OWN_C1_FS1"
        assert (copy.starttime, copy.endtime) == (int(kw(40)), int(kw(41)))
        assert original.outserv == 1 and own[0]["key"] == "fs1"
    assert folder.children == [original, copy], "the outage with the own dates stays in the project"
    assert copy.outserv == 1
    assert (original.outserv, original.starttime, original.endtime) == (0, kw(10), kw(11))

    plan["windows"]["fs1"] = (kw(20), kw(21))
    with qds_outages.case_outages(plan, [fs1], Logger()) as own:
        assert own[0]["_object"] is copy, "the next run uses it again"
        assert (copy.starttime, copy.endtime) == (int(kw(20)), int(kw(21)))
    assert len(folder.children) == 2


@pytest.mark.parametrize("failure", [RuntimeError("no write access"), KeyboardInterrupt()])
def test_a_copy_for_own_dates_that_cannot_be_finished_does_not_stay(monkeypatch, failure):
    monkeypatch.setattr(pf_outages, "_outage_parts", lambda outage: ([], {"line": None}))
    flags = []

    class Refusing(_Outage):
        def __setattr__(self, name, value):
            if name == "loc_name" and "loc_name" in self.__dict__:
                flags.append(self.outserv)
                raise failure
            super().__setattr__(name, value)

    class Folder(_Folder):
        def AddCopy(self, original):
            self.children.append(Refusing(self, original.loc_name + "(1)", original.components))
            return self.children[-1]
    folder = Folder()
    original = _Outage(folder, "FS1", ["line"])
    folder.children.append(original)
    record = {"name": "FS1", "_object": original, "component_keys": ["line"]}

    expected = runtime_errors.OutageAssessmentError if isinstance(failure, Exception) else KeyboardInterrupt
    with pytest.raises(expected):
        qds_outages._own_dates_outage(record, kw(40), kw(41), "C1")

    assert folder.children == [original], "an active copy would act in every further case"
    assert flags == [1], "the copy is 'Ignored' before anything else is written"


def test_the_time_step_of_the_setting_is_written_and_restored():
    class Qds:
        calcPeriod, stepSize, stepUnit, date, startTime, endTime = 0, 1, 2, 20320101, 0, 0

        @property
        def stepNumber(self):
            return 24  # like PowerFactory: a new value is not taken

        @stepNumber.setter
        def stepNumber(self, value):
            pass

    class Logger:
        def write(self, *args, **kwargs):
            pass

    settings.activate_settings({"qds_step_hours": 4})
    try:
        qds = Qds()
        with pf_restore.StateGuard() as guard:
            qds_period.set_qds_step(guard, qds, Logger())
            day = datetime(2032, 1, 1).timestamp()
            assert qds_period.qds_step(qds) == 4 * 3600
            assert qds_period.qds_period(qds) == (day, day + 24 * 3600), "the period keeps its length"
        assert (qds.calcPeriod, qds.stepSize, qds.stepUnit, qds.startTime, qds.endTime) == (0, 1, 2, 0, 0)
    finally:
        settings.reset_settings()
