"""Equipment a planning case switches off for part of the time is assessed while it is back in service."""

from __future__ import annotations

import pytest

import test_n1_core as core
from outage_assessment import config as oa_config
from outage_assessment.core import compare as core_compare
from outage_assessment.core import judgement as core_judgement
from outage_assessment.core import operation as core_operation
from outage_assessment.core import series as core_series
from outage_assessment.core.statistics import element_counters
from outage_assessment.pf.objects import object_key
from test_cases import BASE, HOURS, _record, _request, _result
from test_n1_core import H, PRIME, START, run_state  # noqa: F401  (fixture)

HAFEN = "Project\\ElmLne\\L-110 Hafen.ElmLne"


# ---------------------------------------------------------------------------
# n-0: L-110 Hafen is off from 0 to 2 h, another line from 3 to 5 h
# ---------------------------------------------------------------------------
def _n0_case(values, own=(0, 2)):
    records = [_record(0, "Own", own, component_keys=[HAFEN]), _record(1, "Other", (3, 5))]
    plan = _request(records, [{"id": "C1", "name": "Case", "outages": [record["key"] for record in records]}])["cases"][0]
    reference = _result("REF", "Reference")
    case = _result("C1", "Case", plan=None)
    item = next(item for item in case["item_by_key"].values() if item["element_name"] == "L-110 Hafen")
    item["values"] = core_series.value_array(values)
    item["points"] = [(label, time, value) for (label, time, _old), value in zip(item["points"], values)]
    item["statistics"] = core_series.statistics(item)
    case["by_category"] = {category: [(one, one["statistics"]) for one, _stats in found]
                           for category, found in case["by_category"].items()}
    keys = {HAFEN: [plan["windows"][records[0]["key"]]]}
    core_compare.compare_case(case, reference, list(plan["windows"].values()), keys)
    record = next(one for one in case["comparison"]["line"] if one["item"]["element_name"] == "L-110 Hafen")
    return record, core_judgement.assess_case([reference, case], case)


def test_an_overload_after_the_own_outage_is_found():
    record, assessment = _n0_case([None, None, 65, 130, 130, 66])
    assert record["status"] == core_compare.STATUS_NEW and not record["out_of_service"]
    assert record["violation_hours"] == record["caused_hours"] == 2.0
    assert [(episode["start_row"], episode["end_row"], episode["status"]) for episode in record["episodes"]] == [
        (3, 4, core_compare.STATUS_NEW)]
    assert assessment["assessment"] == oa_config.ASSESSMENT_LOADING


@pytest.mark.parametrize("values", [
    [None, None, 65, 65, 70, 66],           # back in service, within its limit
    [None, None, None, None, None, None],   # never back
    [0.0, 0.0, 0.0, 65, 70, 66],            # switched on one step after the end of its window
])
def test_without_a_finding_in_service_the_element_stays_switched_off_by_the_case(values):
    record, assessment = _n0_case(values)
    assert record["status"] == core_compare.STATUS_OUT_OF_SERVICE and record["out_of_service"]
    assert record["episodes"] == [] and assessment["assessment"] == oa_config.ASSESSMENT_PREEXISTING, "the transformer of REF"


def test_an_outage_over_the_whole_case_is_unchanged():
    record, _assessment = _n0_case([None] * 6, own=(0, 6))
    assert record["status"] == core_compare.STATUS_OUT_OF_SERVICE


# ---------------------------------------------------------------------------
# n-1: L1 is off from 0 to 2 h, L2 from 1 to 5 h
# ---------------------------------------------------------------------------
def _n1_case(loading, assessments=PRIME, method="full"):
    lines = [core.Obj(name, "ElmLne") for name in ("L1", "L2", "L3")]
    outages = [core.Obj("C" + line.loc_name[1], "ComOutage", outserv=0, element=line) for line in lines]
    for outage in outages:
        outage.GetObject = (lambda index, element=outage.element: element if index == 0 else None)
    first, one = core._planned("FS1", lines[0], START, START + 2 * H)
    second, two = core._planned("FS2", lines[1], START + H, START + 5 * H)
    analysis = core.Analysis(outages, [first, second], lines)
    analysis.loading = loading
    request = {"background": [], "assessments": assessments}
    _study, found, _logger = core._calculated(analysis, [one, two], [core._case_of(one, two)], request,
                                              {"n1_method": method})
    return found["C1"], [object_key(line) for line in lines]


@pytest.mark.parametrize("assessments, status", [(PRIME, "NEW"), (["(n-1)'"], "PRE_EXISTING")])
def test_a_violation_after_the_own_outage_is_found_after_a_contingency(run_state, assessments, status):
    entry, (l1, l2, _l3) = _n1_case(lambda name, active: 120.0 if active else 90.0, assessments)
    statistics = entry["statistics"]
    # L1 is back from hour 2 on: three study times, and only C3 and C1 can still fail.
    assert statistics["element_status"][l1] == {("loading", status): 6}
    assert entry["comparison"]["elements"][l1, "loading"]["finding"]["status"] == status
    assert element_counters(statistics, l1, "loading")["OK"] == 0, "while it is off it is no OK"
    # L2 is off from hour 1 on, assessed at hour 0 only.
    assert statistics["element_status"][l2] == {("loading", status): 2}
    balance = statistics["coverage"]["balance"]["cells"]
    assert sum(balance.values()) == statistics["coverage"]["cells_required"]
    assert balance["evaluated"] == statistics["coverage"]["cells_evaluated"] and not balance["missing"]
    assert min(balance.values()) >= 0


def test_an_element_off_at_every_study_time_is_left_out_as_before():
    off = [({"L1"}, (0.0, 3 * H)), ({"L2"}, (H, 2 * H))]
    always, at = core_operation.switched_off_by_case(off, [0.0, H, 2 * H], {})
    assert always == {"L1"} and at == {H: {"L2"}, 2 * H: {"L2"}}, "at its end without a value: still off"


@pytest.mark.parametrize("value, still_off", [(None, True), (0.0, True), (70.0, False)])
def test_at_the_end_of_its_outage_the_value_decides_whether_an_element_is_back(value, still_off):
    off = [({"L1"}, (0.0, H)), ({"L2"}, (0.0, 2 * H))]
    _always, at = core_operation.switched_off_by_case(off, [0.0, H], {H: {("C3", "L1", "loading"): value}})
    assert ("L1" in at.get(H, ()) or "L1" in _always) is still_off


def test_the_windows_of_two_outages_of_one_element_are_joined():
    assert core_series.window_rows(HOURS, [(BASE, BASE + H), (BASE + 4 * H, BASE + 5 * H)]) == [0, 4]
