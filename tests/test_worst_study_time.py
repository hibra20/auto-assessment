"""Flow estimate: one worst study time per topology is calculated in AC with every contingency; a contingency that
does not converge there is calculated at the next-worst one."""

from __future__ import annotations

import pytest

from outage_assessment import settings
from outage_assessment.core import study_times
from outage_assessment.app import kept_runs
from outage_assessment.n1 import calculate, evaluate, load, screening
from outage_assessment.pf import objects
from outage_assessment.report import case_overview, states, statistics
from test_n1_core import GRID, H, START, Analysis, Keeping, _scenario, defaults  # noqa: F401 (autouse fixture)

SIDES = {"background": [], "assessments": ["n-1", "(n-1)'"]}
NINE, THREE = START + 2 * H, START + 3 * H      # the two study times of the outage window 02:00 to 04:00


class Diverging(Analysis):
    """`diverges(contingency, study time)` says which load flows never converge, with any start values."""

    diverges = staticmethod(lambda name, moment: False)

    def Execute(self):
        self.forceStd, self.iopt_init = getattr(self, "forceStd", 0), getattr(self, "iopt_init", 1)
        code = super().Execute()
        for sub in self.p_rescnt.GetContents():
            column = len(sub._columns)
            sub._columns = list(sub._columns) + [(None, "b:inoconv")]
            for row, outage in enumerate(sub._outages):
                name = getattr(outage, "loc_name", None)
                sub._cells[(row, column)] = (0, int(name is not None and self.diverges(name, sub.cnttime)))
        return code


def _case(rankings, hours=(2, 4), diverges=None, keep=None, only_critical=False):
    """_scenario() calculated with the flow estimate, whose ranking of study times is `rankings` per side."""
    plain, records, plan, outages, (fs, other) = _scenario()
    fs.endtime = START + hours[1] * H
    plan = dict(plan, windows={"fs": (START + hours[0] * H, START + hours[1] * H)})
    analysis = Diverging(outages, [fs, other], plain._lines)
    if diverges:
        analysis.diverges = diverges
    keys = {pf_objects_key(outage) for outage in outages}
    times = [START + hour * H for hour in range(*hours)]

    def screen(_method, asked, sides, _plan):
        assert asked == times
        groups = [{"side": side, "moments": list(times), "ranking": list(ranking), "chosen": list(ranking[:1]),
                   "estimable": 3, "always": [], "unusable": [],
                   "scores": {moment: (120.0 - place, 20.0 - place, None, "L1") for place, moment in enumerate(ranking)}}
                  for side, ranking in enumerate(rankings)]
        return screening.Selection({group["chosen"][0]: set(keys) for group in groups}, groups)

    settings.activate_settings({"n1_method": "E", "n1_only_critical": only_critical})
    study = Keeping([])
    named = (study, keep, "") if keep else None
    entry = calculate.calculate_n1_case(analysis, plan, SIDES, records, GRID, [], True, {}, named, screen=screen)
    elements_of = {objects.object_key(o): {objects.object_key(o.element)} for o in outages}
    return analysis, plan, entry, elements_of, study


def pf_objects_key(obj):
    return objects.object_key(obj)


def _events(result, status):
    return result["statistics"]["events"].get(status, 0)


def test_only_the_worst_study_time_is_calculated_and_there_every_contingency_on_both_sides():
    analysis, plan, entry, elements_of, _study = _case([[THREE, NINE], [THREE, NINE]])

    assert analysis.runs == [(0, (THREE,)), (1, (THREE,))]
    assert analysis.analysed == [("C1", "C2", "C3")] * 2
    result = evaluate.evaluate_n1_case(entry, plan, elements_of)
    coverage = result["statistics"]["coverage"]
    assert (coverage["times_requested"], coverage["times_calculated"], coverage["times_screened_out"]) == (2, 1, 1)
    assert coverage["times_missing"] == [] and _events(result, "NOT_EVALUATED") == 0
    # At 02:00 C1 and C3 are left out by the screening; C2 trips the line the case switches off.
    assert coverage["balance"]["pairs"]["screened_out"] == 2 and coverage["balance"]["pairs"]["missing"] == 0
    assert case_overview._n1_gaps(result) == []
    assert "1 of 2 study times left out by the flow estimate" in "; ".join(case_overview._screened_out(coverage))
    assert "1 left out by the flow estimate" in statistics._pair_coverage_text(coverage)
    c2 = objects.object_key(analysis._outages[1])
    assert result["statistics"]["register"][c2]["not_applicable"] == 2, "C2 trips the line the case switches off"
    assert ("n-1", NINE, 0, "part") in result["hours"] and ("(n-1)'", NINE, 0, "part") in result["hours"]


def test_the_study_times_of_both_sides_are_calculated_on_both_sides():
    analysis, *_ = _case([[NINE, THREE], [THREE, NINE]])
    assert analysis.runs == [(0, (NINE,)), (0, (THREE,)), (1, (NINE,)), (1, (THREE,))]


def test_a_contingency_that_does_not_converge_is_calculated_at_the_next_worst_study_time():
    analysis, plan, entry, elements_of, _study = _case(
        [[THREE, NINE], [THREE, NINE]], diverges=lambda name, moment: name == "C1" and moment == THREE)

    further = [(run, names) for run, names in zip(analysis.runs, analysis.analysed) if run[1] == (NINE,)]
    assert further == [((0, (NINE,)), ("C1",)), ((1, (NINE,)), ("C1",))], "only the failed one, on both sides"
    result = evaluate.evaluate_n1_case(entry, plan, elements_of)
    coverage = result["statistics"]["coverage"]
    assert (coverage["times_calculated"], coverage["times_screened_out"]) == (2, 0)
    assert _events(result, "NOT_EVALUATED") > 0, "C1 at the worst study time stays without a result"
    assert any("did not converge" in gap or "not evaluated" in gap for gap in case_overview._n1_gaps(result))
    assert coverage["balance"]["pairs"]["screened_out"] == 1, "C3 at the next-worst one"
    assert _events(result, "NEW") > 0
    assert [group["fallback"] for group in entry["estimate_trace"]] == [{NINE: 1}, {NINE: 1}]


def test_after_three_study_times_a_contingency_stays_not_converged():
    ranking = [START + hour * H for hour in (5, 4, 3, 2)]
    analysis, *_ = _case([ranking, ranking], hours=(2, 6), diverges=lambda name, moment: name == "C1")

    calculated = sorted({run[1] for run in analysis.runs})
    assert calculated == [(START + 3 * H,), (START + 4 * H,), (START + 5 * H,)]


def test_no_further_study_time_is_calculated_when_everything_converges():
    analysis, _plan, entry, *_ = _case([[THREE, NINE], [THREE, NINE]])
    assert len(analysis.runs) == 2
    assert [group["fallback"] for group in entry["estimate_trace"]] == [{}, {}]
    assert [group["level"] for group in entry["estimate_trace"]] == ["n-1", "(n-1)'"]


@pytest.mark.parametrize("diverges", [None, lambda name, moment: name == "C1" and moment == THREE])
def test_kept_results_of_the_chosen_study_times_can_be_evaluated_again(diverges):
    _analysis, plan, entry, elements_of, study = _case([[THREE, NINE], [THREE, NINE]], keep="OA_x_C1",
                                                       diverges=diverges)
    kept = {child.loc_name: child for child in study._children}

    for level, name in (("reference", "OA_x_C1_N1"), ("scenario", "OA_x_C1_N1P")):
        first = sorted(load.load_n1(entry[level])["times"])
        again = kept_runs._kept_sweep(kept, name, [NINE, THREE])
        assert sorted(load.load_n1(again)["times"]) == first == ([THREE] if diverges is None else [NINE, THREE])


def test_only_critical_n1_calculates_the_reference_at_the_chosen_study_times_only():
    analysis, plan, entry, elements_of, _study = _case([[THREE, NINE], [THREE, NINE]], only_critical=True)

    assert [run[1] for run in analysis.runs] == [(THREE,), (THREE,)]
    result = evaluate.evaluate_n1_case(entry, plan, elements_of)
    assert result["statistics"]["coverage"]["times_screened_out"] == 1


def test_the_html_report_gets_the_study_times_of_each_topology_with_the_outages_calculated_there():
    analysis, plan, entry, elements_of, _study = _case(
        [[THREE, NINE], [THREE, NINE]], diverges=lambda name, moment: name == "C1" and moment == THREE)
    result = evaluate.evaluate_n1_case(entry, plan, elements_of)

    blocks = study_times.report_study_times([{"id": "C1", "name": "Case 1", "n1": result, "plan": plan}], [])

    assert [block["level"] for block in blocks] == ["n-1", "(n-1)'"]
    assert [[(row["why"], len(row["calculated"])) for row in block["estimate"]["rows"]] for block in blocks] == [
        [("next", 1), ("worst", 3)], [("next", 1), ("worst", 2)]], "C2 has nothing to calculate in (n-1)'"


def test_a_study_time_without_a_result_is_never_shown_as_free_of_violations():
    _analysis, plan, entry, elements_of, _study = _case([[THREE, NINE], [THREE, NINE]])
    result = evaluate.evaluate_n1_case(entry, plan, elements_of)

    left_out, mixed = {}, {}
    gaps, _caused, beyond = states._nminus_state(left_out, result, NINE, THREE)
    assert (left_out["nminus_violation_text"], left_out["nminus_caused_text"], beyond) == (
        "not calculated", "not calculated", False)
    assert gaps == ["1 study time not calculated in n-1 (flow estimate)"]
    gaps, *_ = states._nminus_state(mixed, result, NINE, THREE + H)
    assert mixed["nminus_time_count_text"] == "1 of 2 calculated"
    assert gaps == ["1 study time not calculated in n-1 (flow estimate)"]
    [limitation] = [text for text in case_overview._method_limitations(result) if text.startswith("Flow estimate")]
    assert "study times it did not select have no AC result" in limitation
