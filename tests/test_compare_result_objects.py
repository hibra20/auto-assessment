"""Result comparison against a synthetic PowerFactory API; no real project needed."""

import csv
import importlib.util
import json
import math

import pytest

from _paths import tool

SCRIPT = tool("compare_result_objects.py")
if SCRIPT is None:
    pytest.skip("development tool powerfactory_tests/compare_result_objects.py is not part of this checkout",
                allow_module_level=True)
SPEC = importlib.util.spec_from_file_location("result_comparison", SCRIPT)
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)

HOUR = 3600.0
START = 1767225600.0  # 2026-01-01 00:00 UTC: absolute epoch seconds as PowerFactory 2026 writes them


class Obj:
    def __init__(self, name, kind, parent=None):
        self.loc_name, self.kind, self.parent = name, kind, parent
        self.children = []
        if parent is not None:
            parent.children.append(self)

    def GetClassName(self):
        return self.kind

    def GetFullName(self):
        return (self.parent.GetFullName() + "\\" if self.parent else "\\") + self.loc_name + "." + self.kind

    def GetContents(self, pattern, recursive=0):
        found = []
        for child in self.children:
            if pattern == "*" or child.kind == pattern.split(".")[-1]:
                found.append(child)
            if recursive:
                found.extend(child.GetContents(pattern, 1))
        return found


class Vector(Obj):
    def __init__(self, name, parent):
        super().__init__(name, "IntVec", parent)
        self.V = []
        self.deleted = False

    def Delete(self):
        self.deleted = True
        self.parent.children.remove(self)


class Result(Obj):
    """columns: (variable, unit, owner, values); the time axis is the implicit column -1 in seconds."""

    def __init__(self, name, parent, times, columns, bulk=True):
        super().__init__(name, "ElmRes", parent)
        self.times, self.columns, self.bulk = list(times), list(columns), bulk
        self.loaded = self.released = 0

    def Load(self):
        self.loaded += 1

    def Release(self):
        self.released += 1

    def GetNumberOfRows(self):
        return len(self.times)

    def GetNumberOfColumns(self):
        return len(self.columns)

    def GetVariable(self, col):
        return "b:tnow" if col == -1 else self.columns[col][0]

    def GetUnit(self, col):
        return "s" if col == -1 else self.columns[col][1]

    def GetObject(self, col):
        return self if col == -1 else self.columns[col][2]

    def _column(self, col):
        return self.times if col == -1 else self.columns[col][3]

    def GetValue(self, row, col):
        value = self._column(col)[row]
        return (3, 0.0) if value is None else (0, value)

    def GetColumnValues(self, vector, col):
        if not self.bulk:
            return 1
        vector.V = [math.nan if value is None else value for value in self._column(col)]
        return 0


class App:
    def __init__(self):
        self.project = Obj("Project", "IntPrj")
        self.case = Obj("Study", "IntCase", self.project)
        self.grid = Obj("Grid", "ElmNet", self.project)
        self.line = Obj("L1", "ElmLne", self.grid)
        self.trafo = Obj("T1", "ElmTr2", self.grid)
        self.node = Obj("N1", "ElmTerm", self.grid)
        self.messages = []

    def GetActiveStudyCase(self):
        return self.case

    def GetActiveProject(self):
        return self.project

    def PrintPlain(self, text):
        self.messages.append(text)


def create_object(case):
    def create(kind, name):
        return Vector(name, case) if kind == "IntVec" else None
    return create


@pytest.fixture
def app():
    application = App()
    application.case.CreateObject = create_object(application.case)
    return application


def columns(app, line, trafo, node, noconv=None, calc_owner=None):
    found = [("c:loading", "%", app.line, line), ("c:loading", "%", app.trafo, trafo), ("m:u", "p.u.", app.node, node)]
    if noconv is not None:
        found.append(("b:noconv", "", calc_owner, noconv))
    return found


def times(steps):
    return [START + step * HOUR for step in range(steps)]


def run(app, tmp_path, pairs):
    summary = probe.main(app, pairs=pairs, output_directory=str(tmp_path))
    folder = tmp_path / next(path.name for path in tmp_path.iterdir())
    return summary, folder


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def test_identical_results_are_equal_and_the_buffer_is_removed(app, tmp_path):
    values = columns(app, [50.0, 60.0, 70.0], [10.0, 20.0, 30.0], [1.0, 0.99, 0.98], [0, 0, 0])
    manual = Result("MAN_REF", app.case, times(3), values)
    auto_values = columns(app, [50.0, 60.0, 70.0000001], [10.0, 20.0, 30.0], [1.0, 0.99, 0.98], [0, 0, 0])
    automatic = Result("OA_261123-101500_REF", app.case, times(3), auto_values)
    # b:noconv belongs to each result's own calculation: different owners, still the same series.
    manual.columns[3] = ("b:noconv", "", manual, [0, 0, 0])
    automatic.columns[3] = ("b:noconv", "", automatic, [0, 0, 0])

    summary, folder = run(app, tmp_path, [("MAN_REF", "OA_261123-101500_REF", "Reference")])

    pair = summary["pairs"][0]
    assert summary["verdict"] == pair["verdict"] == probe.VERDICT_EQUAL
    assert pair["common_series"] == 4 and pair["common_steps"] == 3
    assert pair["cells"][probe.EQUAL] == 12 and pair["cells"][probe.DEVIATION] == 0
    assert manual.loaded == manual.released == 1 and automatic.loaded == automatic.released == 1
    assert not [child for child in app.case.children if child.kind == "IntVec"]
    assert summary["bulk_columns"] > 0 and summary["cell_columns"] == 0
    report = (folder / "report.txt").read_text(encoding="utf-8")
    assert "PAIR 1: Reference" in report and "Verdict: EQUAL" in report
    assert "Overall: EQUAL" in app.messages[-1]


def test_deviation_in_an_outage_window_is_located(app, tmp_path):
    reference = [50.0] * 6
    shifted = [50.0, 50.0, 75.0, 80.0, 50.0, 50.0]  # the case's outage is applied at steps 2..3 only in the copy
    Result("MAN_C1", app.case, times(6), columns(app, reference, [10.0] * 6, [1.0] * 6))
    Result("OA_261123-101500_C1", app.case, times(6), columns(app, shifted, [10.0] * 6, [1.0] * 6))

    summary, folder = run(app, tmp_path, [("MAN_C1", "OA_261123-101500_C1")])

    pair = summary["pairs"][0]
    assert pair["verdict"] == probe.VERDICT_DIFFERENT
    assert pair["cells"][probe.DEVIATION] == 2 and pair["deviating_series"] == 1
    [window] = pair["difference_windows"]
    assert window["steps"] == 2 and window["series"] == 1 and window["worst_series"] == "ElmLne L1 | c:loading"
    assert window["from"] == probe.time_label(START + 2 * HOUR, True)
    largest = pair["largest_deviation"]
    assert largest["manual"] == 50.0 and largest["automatic"] == 80.0 and largest["abs"] == 30.0
    cells = read_csv(folder / "01_OA_261123-101500_C1" / "deviating_cells.csv")
    assert [row["automatic"] for row in cells] == ["75.0", "80.0"]
    series = {row["name"]: row for row in read_csv(folder / "01_OA_261123-101500_C1" / "series.csv")}
    assert series["L1"]["status"] == probe.SERIES_DEVIATING and series["T1"]["status"] == probe.SERIES_EQUAL
    report = (folder / "report.txt").read_text(encoding="utf-8")
    assert "8. SERIES WITH DIFFERENCES (1" in report and "[1] ElmLne L1 | c:loading" in report


def test_values_on_one_side_only_and_on_neither_side(app, tmp_path):
    Result("MAN", app.case, times(3), columns(app, [None, 50.0, 50.0], [None, 1.0, 1.0], [1.0] * 3))
    Result("AUTO", app.case, times(3), columns(app, [None, None, 50.0], [None, 1.0, 1.0], [1.0] * 3))

    summary, _ = run(app, tmp_path, [("MAN", "AUTO")])

    pair = summary["pairs"][0]
    assert pair["verdict"] == probe.VERDICT_DIFFERENT
    assert pair["cells"][probe.ONLY_MANUAL] == 1 and pair["cells"][probe.BOTH_MISSING] == 2
    assert pair["missing_series"] == 1 and pair["deviating_series"] == 0


def test_structure_and_time_axis_differences_are_listed(app, tmp_path):
    extra = Obj("L2", "ElmLne", app.grid)
    manual_columns = columns(app, [50.0] * 4, [10.0] * 4, [1.0] * 4)
    manual_columns.append(("c:loading", "%", extra, [5.0] * 4))
    Result("MAN", app.case, times(4), manual_columns)
    Result("AUTO", app.case, times(5)[1:], columns(app, [50.0] * 4, [10.0] * 4, [1.0] * 4))

    summary, folder = run(app, tmp_path, [("MAN", "AUTO")])

    pair = summary["pairs"][0]
    assert pair["verdict"] == probe.VERDICT_STRUCTURE
    assert pair["series_only_manual"] == 1 and pair["series_only_automatic"] == 0
    assert pair["common_steps"] == 3 and pair["steps_only_manual"] == 1 and pair["steps_only_automatic"] == 1
    only = read_csv(folder / "01_AUTO" / "series_only_manual.csv")
    assert [row["name"] for row in only] == ["L2"]
    report = (folder / "report.txt").read_text(encoding="utf-8")
    assert "Series only in the manual result (1)" in report
    assert "Time steps only in the automatic result" in report


def test_variable_tolerance_and_cell_by_cell_reading(app, tmp_path, monkeypatch):
    monkeypatch.setattr(probe, "VARIABLE_TOLERANCES", {"m:u": (1e-3, 0.0)})
    Result("MAN", app.case, times(2), columns(app, [50.0] * 2, [10.0] * 2, [1.0, 1.0]), bulk=False)
    Result("AUTO", app.case, times(2), columns(app, [50.0] * 2, [10.0] * 2, [1.0005, 1.002]), bulk=False)

    summary, _ = run(app, tmp_path, [("MAN", "AUTO")])

    pair = summary["pairs"][0]
    assert pair["cells"][probe.DEVIATION] == 1
    assert pair["largest_deviation"]["series"] == "ElmTerm N1 | m:u"
    assert summary["bulk_columns"] == 0 and summary["cell_columns"] > 0


def test_unknown_names_become_an_error_and_the_run_continues(app, tmp_path):
    Result("MAN", app.case, times(2), columns(app, [1.0] * 2, [1.0] * 2, [1.0] * 2))
    Result("AUTO", app.case, times(2), columns(app, [1.0] * 2, [1.0] * 2, [1.0] * 2))

    summary, folder = run(app, tmp_path, [("MISSING", "AUTO", "Missing"), ("MAN", "AUTO", "Fine")])

    assert [pair["verdict"] for pair in summary["pairs"]] == [probe.VERDICT_ERROR, probe.VERDICT_EQUAL]
    assert summary["verdict"] == probe.VERDICT_ERROR
    assert "No ElmRes named 'MISSING'" in summary["pairs"][0]["error"]
    json.loads((folder / "summary.json").read_text(encoding="utf-8"))


def test_empty_pairs_list_the_available_results(app, tmp_path):
    Result("OA_261123-101500_REF", app.case, times(1), [])

    assert probe.main(app, pairs=[], output_directory=str(tmp_path)) is None
    assert any("OA_261123-101500_REF" in message for message in app.messages)
    assert not list(tmp_path.iterdir())
