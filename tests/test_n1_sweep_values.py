"""The n-1 results pass through PowerFactory as whole columns: they read like the dict of their values, the columns are
searched once per sweep and a sub-result that is built otherwise is noticed."""

from __future__ import annotations

import pickle
from array import array

import pytest

import test_n1_core as native
from outage_assessment import state as oa_state
from outage_assessment.core import sweep_values
from outage_assessment.core.sweep_values import UNREADABLE, UNRECORDED, SweepValues
from outage_assessment.n1 import contingencies as n1_contingencies
from outage_assessment.n1 import results as n1_results
from outage_assessment.pf import columns as pf_columns
from outage_assessment.pf.objects import object_key
from outage_assessment.runtime import stats as runtime_stats

A, B, BUS, C1, C2 = (object_key(obj) for obj in (native.LINE_A, native.LINE_B, native.BUS, native.C1, native.C2))
FLAG = (native.Obj("Result", "ElmRes"), "b:inoconv")
COLUMNS = [(native.LINE_A, "c:loading"), (native.LINE_A, "m:P:bus1"), (native.LINE_B, "c:loading"), (native.BUS, "m:u"), FLAG]
T = [native.START + hour * native.H for hour in range(4)]
VALUES = {("C1", "L1", "loading"): 95.0, ("C2", "L1", "loading"): None, ("C1", "L2", "loading"): 0.0}


def compact():
    """VALUES as columns; C2 at L2 was not readable."""
    return SweepValues(("C1", "C2"), (("L1", "loading"), ("L2", "loading")),
                       [array("d", [95.0, UNRECORDED]), array("d", [0.0, UNREADABLE])])


class Counting(native.BulkSub):
    """A sub-result that counts how often a column header is asked for."""
    asked = 0

    def GetVariable(self, column):
        type(self).asked += 1
        return super().GetVariable(column)


@pytest.fixture(autouse=True)
def run(monkeypatch):
    monkeypatch.setattr(pf_columns, "COLUMN_BUFFER", native.Vector())
    monkeypatch.setattr(oa_state, "RUN_STATS", runtime_stats.RunStats())
    monkeypatch.setattr(Counting, "asked", 0)


def read(subs, **options):
    return n1_results.read_n1_results(native.Folder(subs), **options)


def sub(moment, cells, columns=COLUMNS, outages=(native.C1, native.C2), kind=native.BulkSub):
    """`cells` = {(row, column): value}; every other cell lies inside the recording limits, every flag says converged."""
    flags = [column for column, (_obj, variable) in enumerate(columns) if variable == "b:inoconv"]
    codes = {(row, column): (3, 0.0) for row in range(len(outages)) for column in range(len(columns))}
    codes.update({(row, column): (0, 0) for row in range(len(outages)) for column in flags})
    codes.update({place: (0, value) for place, value in cells.items()})
    return kind(moment, list(outages), list(columns), codes)


def test_the_columns_read_like_the_dict_of_their_values():
    for values in (compact(), pickle.loads(pickle.dumps(compact()))):
        assert values == VALUES and dict(values.items()) == VALUES and set(values) == set(VALUES)
        assert len(values) == 3 and list(values.values()).count(None) == values.unrecorded() == 1
        assert values["C1", "L2", "loading"] == 0.0 and values["C2", "L1", "loading"] is None
        assert ("C2", "L2", "loading") not in values and ("C9", "L1", "loading") not in values
    assert not SweepValues((), (), [])


def test_every_helper_gives_the_same_for_columns_and_for_a_dict():
    for helper, more in ((sweep_values.plain_values, ()), (sweep_values.recorded_values, ()),
                         (sweep_values.unrecorded_count, ()), (sweep_values.contingencies_with_values, ()),
                         (sweep_values.values_of_contingencies, ({"C2"},)), (sweep_values.values_of_contingencies, (set(),))):
        assert helper(compact(), *more) == helper(VALUES, *more), helper.__name__
    unreadable = SweepValues(("C1", "C2"), (("L1", "loading"),), [array("d", [95.0, UNREADABLE])])
    assert sweep_values.contingencies_with_values(unreadable) == {"C1"}


def test_a_repeated_contingency_replaces_its_row_and_the_values_stay_columns():
    """C2 is taken from the repetition, which has L2 in another place, L3 in addition and no L1."""
    again = SweepValues(("C2", "C3"), (("L3", "loading"), ("L2", "loading")),
                        [array("d", [UNRECORDED, 1.0]), array("d", [88.0, 2.0])])
    expected = {("C1", "L1", "loading"): 95.0, ("C1", "L2", "loading"): 0.0, ("C2", "L2", "loading"): 88.0,
                ("C2", "L3", "loading"): None}
    found = sweep_values.with_contingencies(compact(), again, {"C2"})
    assert isinstance(found, SweepValues) and found == expected
    assert sweep_values.with_contingencies(VALUES, dict(again.items()), {"C2"}) == expected
    assert compact() == VALUES and sweep_values.contingencies_with_values(found) == {"C1", "C2"}


def test_a_contingency_without_convergence_is_found_without_going_through_every_value(monkeypatch):
    failed = SweepValues(("C1", "C2"), (("L1", "loading"), ("L2", "loading")),
                         [array("d", [95.0, UNREADABLE]), array("d", [UNREADABLE, UNREADABLE])])
    monkeypatch.setattr(SweepValues, "as_dict", lambda *_a, **_k: pytest.fail("every value was looked at"))
    assert sweep_values.contingencies_with_values(failed) == {"C1"}


def test_the_columns_are_searched_once_per_sweep():
    found = read([sub(moment, {(0, 0): 90.0 + index, (1, 3): 0.9}, kind=Counting) for index, moment in enumerate(T)])
    assert [found["times"][moment][C1, A, "loading"] for moment in T] == [90.0, 91.0, 92.0, 93.0]
    assert all(found["times"][moment][C2, BUS, "voltage"] == 0.9 for moment in T)
    # Five headers once; afterwards the three assessed columns and the flag.
    assert Counting.asked == 5 + 3 * 4


def test_a_sub_result_with_moved_or_other_columns_is_searched_again():
    moved = [COLUMNS[2], COLUMNS[1], COLUMNS[0], COLUMNS[3], COLUMNS[4]]
    without_b = [COLUMNS[0], COLUMNS[1], COLUMNS[3], COLUMNS[4]]
    late_flag = [COLUMNS[0], COLUMNS[2], COLUMNS[3], COLUMNS[4], COLUMNS[1]]
    found = read([sub(T[0], {(0, 0): 91.0, (0, 2): 81.0}), sub(T[1], {(0, 0): 82.0, (0, 2): 92.0}, moved),
                  sub(T[2], {(0, 0): 93.0}, without_b), sub(T[3], {(0, 0): 94.0, (0, 1): 84.0, (1, 3): 1}, late_flag)])
    loading = {moment: {element: found["times"][moment].get((C1, element, "loading"), "none") for element in (A, B)}
               for moment in T}
    assert loading == {T[0]: {A: 91.0, B: 81.0}, T[1]: {A: 92.0, B: 82.0}, T[2]: {A: 93.0, B: "none"},
                       T[3]: {A: 94.0, B: 84.0}}
    assert found["nonconverged"] == {T[3]: {C2}}
    assert found["absent"][T[3]] == {(C2, A, "loading"), (C2, B, "loading"), (C2, BUS, "voltage")}


def test_a_flag_that_appears_later_is_not_missed():
    other = COLUMNS[:4] + [(native.LINE_A, "m:Q:bus1")]
    found = read([sub(T[0], {}, other), sub(T[1], {(0, 4): 1})])
    assert found["nonconverged"] == {T[1]: {C1}}


def test_an_element_outside_the_scope_is_named_as_such_and_its_place_is_checked():
    swapped = [COLUMNS[2], COLUMNS[1], COLUMNS[0], COLUMNS[3], COLUMNS[4]]
    found = read([sub(T[0], {(0, 0): 91.0}), sub(T[1], {(0, 2): 92.0}, swapped)], in_scope=lambda obj: obj is native.LINE_A)
    assert found["outside_scope"] and set(found["elements"]) == {A}
    assert [found["times"][moment][C1, A, "loading"] for moment in T[:2]] == [91.0, 92.0]


@pytest.mark.parametrize("repeated, kept", [(96.0, True), (97.0, False)])
def test_the_base_case_and_the_repeated_last_row_are_no_contingencies(repeated, kept):
    rows = (None, native.C1, native.C2, native.C2)
    result = sub(T[0], {(0, 0): 99.0, (1, 0): 95.0, (2, 0): 96.0, (3, 0): repeated}, outages=rows)
    if not kept:
        with pytest.raises(n1_results.OutageAssessmentError, match="contingency row"):
            read([result])
        return
    found = read([result])
    assert {key[0]: value for key, value in found["times"][T[0]].items() if key[1] == A} == {C1: 95.0, C2: 96.0}
    assert found["present"][T[0]] == {C1, C2}


def test_a_screening_without_a_contingency_repeats_the_base_case():
    found = read([sub(T[0], {(0, 0): 99.0, (1, 0): 99.0}, outages=(None, None))])
    assert found["present"][T[0]] == set() and not found["times"][T[0]]


def test_a_full_column_needs_no_single_cell_and_a_missing_value_does():
    columns = [COLUMNS[0], FLAG]
    read([sub(T[0], {(0, 0): 95.0, (1, 0): 96.0}, columns)])
    assert "values_cellwise" not in oa_state.RUN_STATS.counts
    found = read([sub(T[0], {(0, 0): 95.0, (1, 0): float("nan")}, columns)])
    assert found["absent"][T[0]] == {(C2, A, "loading")} and dict(found["times"][T[0]]) == {(C1, A, "loading"): 95.0}


def test_leaving_out_a_contingency_keeps_the_columns():
    found = read([sub(T[0], {(0, 0): 95.0, (1, 0): 96.0})])
    left, dropped = n1_contingencies.drop_contingencies(found, {C1})
    assert dropped == ["C1"] and isinstance(left["times"][T[0]], SweepValues)
    assert set(key[0] for key in left["times"][T[0]]) == {C2} and left["times"][T[0]][C2, A, "loading"] == 96.0
