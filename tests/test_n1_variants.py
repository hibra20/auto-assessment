"""Hour selection of powerfactory_tests/benchmark_n1_variants.py."""

import importlib.util
from pathlib import Path

import pytest

PATH = Path(__file__).resolve().parents[1] / "powerfactory_tests" / "benchmark_n1_variants.py"
SPEC = importlib.util.spec_from_file_location("benchmark_n1_variants", PATH)
variants = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(variants)

# Contingency 0: element 0 is worst in hour 0, element 1 in hour 2. Contingency 1 splits the network.
SEVERITY = {0: [[110.0, 20.0], [50.0, 50.0], [60.0, 95.0]]}
FLOWS = {1: [1.0, 3.0, 2.0]}
USABLE = [True, True, True]


def requests(name):
    return variants.requests_for(name, SEVERITY, FLOWS, USABLE, 90.0)


def test_hours_per_variant():
    assert [(j, order[0]) for j, order in requests("A")] == [(0, 0), (1, 0)]
    assert [(j, order[0]) for j, order in requests("B")] == [(0, 0), (1, 1)]
    assert [(j, order[0]) for j, order in requests("C")] == [(0, 0), (0, 2), (1, 1)]


def test_hours_without_n0_result_are_not_ranked():
    assert variants.ranking([9.0, 5.0, 7.0], [False, True, True]) == [2, 1]


def test_next_hour_when_not_converged_and_limit_of_attempts():
    calculated, used, lost = variants.pick([(0, [0, 2, 1]), (1, [1, 0, 2])], lambda hour, j: j == 0 and hour == 2, 2)
    assert calculated == {(0, 0), (2, 0), (1, 1), (0, 1)}
    assert used == {(2, 0)}
    assert lost == {1}


def test_score_counts_missed_pairs():
    reference = {(0, 0, "a"): 110.0, (2, 0, "b"): 105.0, (0, 0, "b"): 80.0}
    truth, missed = variants.score({(0, 0)}, reference, 100.0)
    assert set(truth) == {(0, "a"), (0, "b")}
    assert missed == [(0, "b", 105.0, 80.0)]


def test_a_piece_calculates_every_contingency_selected_in_it():
    assert variants.pieces({(0, 1), (3, 2)}, 4, 2) == {(0, 1), (1, 1), (2, 2), (3, 2)}


def test_first_converged_takes_the_wanted_hours_and_gives_up_after_the_attempts():
    converged = lambda hour, j: hour != 2
    assert variants.first_converged([2, 0, 1, 3], converged, 7, 2, 3) == ({(2, 7), (0, 7), (1, 7)}, {(0, 7), (1, 7)})
    assert variants.first_converged([2, 0], converged, 7, 1, 1) == ({(2, 7)}, set())


def test_scan_finds_the_overload_of_a_splitting_contingency_with_a_second_hour():
    reference = {(0, 1, "a"): 80.0, (2, 1, "a"): 120.0}
    loading_n0 = [[10.0], [20.0], [30.0]]
    rows = variants.scan(SEVERITY, FLOWS, loading_n0, USABLE, lambda hour, j: hour != 1, reference, 100.0, {0, 1})
    by_label = {row[0]: row for row in rows}
    assert by_label["split hours  1, attempts  3"][2] == 0, "hour 1 does not converge, hour 2 is next"
    assert variants.shortfall({(0, 1)}, reference, {(1, "a"): 120.0}) == 40.0


class Item:
    """A PowerFactory object with the attribute access the script uses."""

    def __init__(self, name, kind, **attributes):
        self.values = dict(attributes, loc_name=name)
        self.kind, self.children = kind, []

    def GetAttribute(self, name):
        return self.values[name]

    def SetAttribute(self, name, value):
        self.values[name] = value
        return 0

    def GetClassName(self):
        return self.kind

    def GetFullName(self):
        return "\\" + self.values["loc_name"]

    def CreateObject(self, kind, name):
        child = Item(name, kind)
        child.Delete = lambda: self.children.remove(child)
        self.children.append(child)
        return child


class Recorded(Item):
    columns, rows = (), 0

    def Load(self):
        return 0

    def Release(self):
        return 0

    def GetNumberOfRows(self):
        return self.rows

    def GetNumberOfColumns(self):
        return len(self.columns)

    def GetVariable(self, index):
        return self.columns[index][1]

    def GetObject(self, index):
        return self.columns[index][0]

    def GetValue(self, row, index):
        return 0, 25.0


def test_n0_flows_are_read_from_the_result_object_powerfactory_writes_into(monkeypatch):
    pytest.importorskip("numpy")
    own, runs = Recorded("Quasi-Dynamic Simulation AC", "ElmRes"), []

    class Simulation(Item):
        def Execute(self):
            runs.append(self.values["results"])
            self.values["results"] = own
            own.rows = int((self.values["endTime"] - self.values["startTime"]) // 3600)
            own.columns = [(monitor.values["obj_id"], variable)
                           for monitor in own.children for variable in monitor.values["vars"]]
            return 0

    qds = Simulation("qds", "ComStatsim", results=None, calcPeriod=0, stepSize=1, stepUnit=2, startTime=0,
                     endTime=86400, iopt_maint=0, iEnableParal=0)

    class Cases:
        def CreateObject(self, kind, name):
            result = Recorded(name, kind)
            result.Delete = lambda: None
            return result

    monkeypatch.setattr(variants, "APP", type("App", (), {"GetFromStudyCase": lambda self, kind: qds})())
    monkeypatch.setattr(variants, "report", lambda status, action, evidence="": status == "OK")
    monkeypatch.setattr(variants, "emit", lambda message: None)

    p, q, loading, unusable = variants.base_flows(Cases(), [Item("L1", "ElmLne"), Item("L2", "ElmLne")], None, 0, 2)

    assert len(runs) == 2 and p.shape == q.shape == loading.shape == (2, 2)
    assert loading.min() == 25.0 and not unusable.any() and own.children == []
