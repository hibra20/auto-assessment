"""The coverage balance: every value and every (study time, contingency) pair is in exactly one category.

theoretical = not applicable + applicable; applicable = evaluated + every category that is not evaluated.
"""

from __future__ import annotations

import pytest

from outage_assessment.core import operation as core_operation
from outage_assessment.report import statistics as report_statistics
from test_n1_random_networks import SEEDS, result
from test_reporting_core import C1, C2, H, LINE, OTHER, T0, Source, compare

CELLS = 4  # L1 and L2 loading, N1 below and above the band
TIMES = [T0, T0 + H]
NOTHING = {"evaluated": 0, "not_compared": 0, "failed": 0, "missing": 0, "screened_out": 0, "not_applicable": 0,
           "other": 0}


def cells(**found):
    return dict(NOTHING, **found)


def balance(statistics):
    return statistics["coverage"]["balance"]


class Screened(Source):
    screened = True


def both_rows(*contingencies, kind=Source, times=TIMES):
    return kind({moment: (set(contingencies), {}) for moment in times})


def assert_balanced(statistics):
    coverage = statistics["coverage"]
    found = balance(statistics)
    assert sum(found["cells"].values()) == coverage["cells_required"]
    assert sum(found["pairs"].values()) == coverage["times_requested"] * coverage["contingencies_defined"]
    assert found["cells"]["evaluated"] == coverage["cells_evaluated"]
    assert found["cells"]["other"] == 0 and found["pairs"]["other"] == 0
    assert all(value >= 0 for value in list(found["cells"].values()) + list(found["pairs"].values()))


def test_a_contingency_the_screening_left_out_has_a_category_of_its_own():
    statistics = compare(both_rows(C1), both_rows(C1, kind=Screened), TIMES)
    assert_balanced(statistics)
    assert balance(statistics)["pairs"] == cells(evaluated=2, screened_out=2)
    assert balance(statistics)["cells"] == cells(evaluated=2 * CELLS, screened_out=2 * CELLS)
    coverage = statistics["coverage"]
    assert (coverage["contingencies_applicable"], coverage["contingencies_selected"]) == (2, 1), \
        "not selected is not the same as not applicable"
    assert statistics["events"]["OK"] == 2 * CELLS, "what the screening left out is no OK"


def test_the_outage_of_equipment_already_switched_off_is_not_applicable():
    statistics = compare(both_rows(C2), both_rows(C2, kind=Screened), TIMES, switched_off={LINE},
                         contingency_elements={C1: {LINE}, C2: {OTHER}})
    assert_balanced(statistics)
    assert balance(statistics)["pairs"] == cells(evaluated=2, not_applicable=2)
    coverage = statistics["coverage"]
    assert (coverage["contingencies_applicable"], coverage["contingencies_selected"]) == (1, 1)
    assert coverage["pairs_applicable"] == {"reference": 4, "case": 2}


def test_a_contingency_out_on_both_sides_stays_in_the_theoretical_space():
    gone = {"reference": {moment: {C1} for moment in TIMES}, "scenario": {moment: {C1} for moment in TIMES}}
    statistics = compare(both_rows(C2), both_rows(C2), TIMES, gone=gone)
    assert_balanced(statistics)
    assert balance(statistics)["pairs"] == cells(evaluated=2, not_applicable=2)
    assert statistics["coverage"]["cells_required"] == 2 * 2 * CELLS


def test_a_study_time_without_result_and_a_missing_row_are_no_screening():
    reference = both_rows(C1, C2)
    scenario = Source({T0: ({C1}, {})})
    statistics = compare(reference, scenario, TIMES)
    assert_balanced(statistics)
    assert balance(statistics)["pairs"] == cells(evaluated=1, failed=1, missing=2)
    assert balance(statistics)["cells"] == cells(evaluated=CELLS, failed=CELLS, missing=2 * CELLS)


def test_n1_that_was_not_needed_is_calculated_but_not_compared():
    reference, scenario = both_rows(C1), both_rows(C1, C2)
    reference.targets = {moment: {C1} for moment in TIMES}
    statistics = compare(reference, scenario, TIMES)
    assert_balanced(statistics)
    assert balance(statistics)["pairs"] == cells(evaluated=2, not_compared=2)


def test_a_value_of_an_element_not_in_operation_is_not_applicable(monkeypatch):
    monkeypatch.setitem(core_operation.OFFLINE, LINE, [(T0, T0)])

    class Resting(Source):
        def read(self, moment):
            present, values, _absent = super().read(moment)
            return present, values, {(C1, LINE, "loading"), (C2, LINE, "loading")} if moment == T0 else set()

    statistics = compare(both_rows(C1, C2, kind=Resting), both_rows(C1, C2, kind=Resting), TIMES)
    assert_balanced(statistics)
    assert balance(statistics)["cells"] == cells(evaluated=2 * 2 * CELLS - 2, not_applicable=2)


def test_the_coverage_row_shows_screening_apart_from_applicability():
    statistics = compare(both_rows(C1), both_rows(C1, kind=Screened), TIMES)
    row = report_statistics._coverage_row(1, "Case C1", "(n-1)'", None, None, statistics["coverage"], "-")
    assert (row["cells_required"], row["applicable_cells"], row["cells_evaluated"], row["screened_out_cells"]) == (
        4 * CELLS, 4 * CELLS, 2 * CELLS, 2 * CELLS)
    assert row["applicable_cells"] == (row["cells_evaluated"] + row["not_comparable_cells"] + row["failed_cells"]
                                       + row["not_evaluated_cells"] + row["screened_out_cells"])
    assert (row["contingencies_applicable"], row["contingencies_selected"]) == (2, 1)
    assert row["evaluated_share_text"] == "50.0 %", "of everything applicable"
    text = report_statistics._pair_coverage_text(statistics["coverage"])
    assert "2 of 2 contingencies applicable, 1 selected for AC" in text
    assert "50.0 % of the applicable values evaluated (100 % of the selected ones)" in text


@pytest.mark.parametrize("chosen", [{}, {"n1_only_critical": True}, {"n1_method": "P"},
                                    {"n1_method": "P", "n1_only_critical": True}])
@pytest.mark.parametrize("seed", SEEDS)
def test_the_balance_holds_for_every_network_and_method(seed, chosen):
    assert_balanced(result(seed, **chosen)[0]["statistics"])


def test_the_coverage_row_carries_the_balance_of_the_pairs():
    statistics = compare(both_rows(C1), both_rows(C1, kind=Screened), TIMES)
    row = report_statistics._coverage_row(1, "Case C1", "(n-1)'", None, None, statistics["coverage"], "-")
    assert (row["pairs_theoretical"], row["pairs_not_applicable"], row["pairs_applicable_case"],
            row["pairs_screened_out"], row["pairs_examined"], row["pairs_not_compared"], row["pairs_failed"],
            row["pairs_missing"]) == (4, 0, 4, 2, 2, 0, 0, 0)
    assert row["pairs_theoretical"] == row["pairs_not_applicable"] + row["pairs_applicable_case"]
    assert row["pairs_applicable_reference"] == 4
    assert report_statistics._coverage_row(0, "Reference", "n-0", 336, 330, {}, "-")["pairs_theoretical"] is None


def test_an_element_without_a_usable_value_makes_its_contingency_incomplete():
    from outage_assessment.core.statistics import ScenarioAggregate
    from outage_assessment.report.findings import _register_state
    meta = {'elements': {'L1': 'L1', 'L2': 'L2'}, 'categories': {'L1': 'line', 'L2': 'line'},
            'nominal_kv': {'L1': 110.0, 'L2': 110.0}, 'contingencies': {'K1': 'K1'}}
    aggregate = ScenarioAggregate('run', 'C1', meta, ['K1'], [0.0, 3600.0])
    values = {('K1', 'L1', 'loading'): 50.0, ('K1', 'L2', 'loading'): 50.0}
    aggregate.add_time(0, 0.0, ({'K1'}, values, set()), ({'K1'}, values, set()))
    lost, unread = {('K1', 'L1', 'loading'): 50.0}, {('K1', 'L2', 'loading')}
    aggregate.add_time(1, 3600.0, ({'K1'}, lost, unread), ({'K1'}, lost, unread))
    entry = aggregate.register['K1']
    assert entry['unread'] == {'L2': (3600.0, 1)} and (entry['examined'], entry['failed'], entry['missing']) == (2, 0, 0)
    assert _register_state(entry, 0, 2, False, False) == 'incomplete'
    assert _register_state(entry, 3, 2, False, False) == 'critical, incomplete'


def test_only_a_value_beyond_the_limit_without_reference_leaves_a_contingency_open():
    from outage_assessment.core.statistics import ScenarioAggregate
    meta = {'elements': {'L1': 'L1'}, 'categories': {'L1': 'line'}, 'contingencies': {'K1': 'K1', 'K2': 'K2'}}
    aggregate = ScenarioAggregate('run', 'C1', meta, ['K1', 'K2'], [0.0])
    for contingency, size in (('K1', None), ('K2', 5.0)):
        outcome = {'status': 'NOT_COMPARABLE', 'scenario_violation': size}
        aggregate._record(0, 0.0, contingency, 'L1', 'loading', 100.0, None, None, outcome, set(), set(), set(), set())
    assert [name for name, entry in aggregate.register.items() if entry['unread']] == ['K2']


def test_what_does_not_apply_is_the_same_with_and_without_a_screening():
    gone = {"reference": {}, "scenario": {T0: {C1}}}
    full = compare(both_rows(C1, C2), Source({T0: ({C2}, {}), T0 + H: ({C1, C2}, {})}), TIMES, gone=gone)
    screened = compare(both_rows(C2), both_rows(C2, kind=Screened), TIMES, gone=gone)
    for statistics in (full, screened):
        assert_balanced(statistics)
        assert balance(statistics)["pairs"]["not_applicable"] == 1
        assert statistics["register"][C1]["not_applicable"] == 1, "the register says the same as the balance"
    assert balance(screened)["pairs"]["screened_out"] == 1


def test_a_study_time_without_a_result_does_not_make_a_resting_contingency_missing():
    gone = {"reference": {}, "scenario": {moment: {C1} for moment in TIMES}}
    statistics = compare(both_rows(C1, C2), both_rows(C2, times=TIMES[:1]), TIMES, gone=gone)
    assert_balanced(statistics)
    assert balance(statistics)["pairs"] == cells(evaluated=1, not_applicable=2, missing=1)


def test_the_reference_has_a_balance_of_its_own():
    from outage_assessment.core.statistics import sweep_balance
    data = {"times": {T0: {}}, "present": {T0: {C1, C2}}, "nonconverged": {T0: {C2}}, "contingencies": {C1: "1", C2: "2"}}
    third = {C1: "1", C2: "2", "C3": "3"}
    found = sweep_balance(data, TIMES, third, {T0: {"C3"}, T0 + H: {"C3"}})
    assert found == cells(evaluated=1, failed=1, not_applicable=2, missing=2)
    assert sweep_balance(data, TIMES, third, {}, chosen_times=True, screened=True) == cells(
        evaluated=1, failed=2, screened_out=3)
    assert sweep_balance(data, TIMES[:1], third, {}, targets={T0: {C1, C2}}) == cells(evaluated=1, failed=1, not_compared=1)


def test_the_example_counts_each_planned_outage_in_its_own_window():
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parents[1] / "ui" / "build_html_example.py"
    spec = importlib.util.spec_from_file_location("build_html_example", path)
    example = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(example)
    network = example.Network()
    for case_id, name, outages in example.CASES:
        records = [{"key": outage, "component_keys": ["\\Example\\" + equipment],
                    "window": ((example.START + first) * 3600.0, (example.START + last) * 3600.0)}
                   for outage, equipment, first, last in outages]
        plan = {"id": case_id, "name": name, "members": records, "windows": {r["key"]: r["window"] for r in records}}
        entry = example.n1_result(network, plan, outages, screened=case_id == "C2")
        expected = sum(last - first for _outage, _equipment, first, last in outages)
        assert entry["statistics"]["coverage"]["balance"]["pairs"]["not_applicable"] == expected, name
