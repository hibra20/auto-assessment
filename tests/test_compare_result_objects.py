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

    def GetParent(self):
        return self.parent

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
    assert "1  Reference" in report and "Ergebnis: GLEICH" in report
    assert "OK   gleiche Zeitschritte" in report and "OK   alle Werte innerhalb der Toleranz" in report
    assert "Gesamt: GLEICH" in app.messages[-1]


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
    assert window["steps"] == 2 and window["series"] == 1 and window["worst_series"] == "Leitung L1 | c:loading"
    assert window["from"] == probe.time_label(START + 2 * HOUR, True)
    largest = pair["largest_deviation"]
    assert largest["manual"] == 50.0 and largest["automatic"] == 80.0 and largest["abs"] == 30.0
    cells = read_csv(folder / "01_OA_261123-101500_C1" / "deviating_cells.csv")
    assert [row["automatic"] for row in cells] == ["75.0", "80.0"]
    series = {row["name"]: row for row in read_csv(folder / "01_OA_261123-101500_C1" / "series.csv")}
    assert series["L1"]["status"] == probe.SERIES_DEVIATING and series["T1"]["status"] == probe.SERIES_EQUAL
    report = (folder / "report.txt").read_text(encoding="utf-8")
    values = report.split("Größte Abweichungen (1)")[1]
    assert "Leitung L1 | c:loading" in values and "50 %" in values and "80 %" in values and "30 %" in values


def test_values_on_one_side_only_and_on_neither_side(app, tmp_path):
    Result("MAN", app.case, times(3), columns(app, [None, 50.0, 50.0], [None, 1.0, 1.0], [1.0] * 3))
    Result("AUTO", app.case, times(3), columns(app, [None, None, 50.0], [None, 1.0, 1.0], [1.0] * 3))

    summary, _ = run(app, tmp_path, [("MAN", "AUTO")])

    pair = summary["pairs"][0]
    assert pair["verdict"] == probe.VERDICT_DIFFERENT
    assert pair["cells"][probe.ONLY_MANUAL] == 1 and pair["cells"][probe.BOTH_MISSING] == 2
    assert pair["missing_series"] == 1 and pair["deviating_series"] == 0


def test_structure_and_time_axis_differences_are_listed(app, tmp_path):
    only_manual = Obj("L2", "ElmLne", app.grid)
    only_automatic = Obj("T2", "ElmTr2", app.grid)
    manual_columns = columns(app, [50.0] * 4, [10.0] * 4, [1.0] * 4)
    manual_columns += [("c:loading", "%", only_manual, [5.0] * 4), ("m:i1", "kA", only_manual, [0.1] * 4),
                       ("m:P:bus1", "MW", app.line, [3.0] * 4)]
    automatic_columns = columns(app, [50.0] * 4, [10.0] * 4, [1.0] * 4)
    automatic_columns.append(("c:loading", "%", only_automatic, [7.0] * 4))
    Result("MAN", app.case, times(4), manual_columns)
    Result("AUTO", app.case, times(5)[1:], automatic_columns)

    summary, folder = run(app, tmp_path, [("MAN", "AUTO")])

    pair = summary["pairs"][0]
    assert pair["verdict"] == probe.VERDICT_STRUCTURE
    assert pair["equipment_only_manual"] == 1 and pair["equipment_only_automatic"] == 1
    assert pair["series_only_manual"] == 3 and pair["series_only_automatic"] == 1
    assert pair["common_steps"] == 3 and pair["steps_only_manual"] == 1 and pair["steps_only_automatic"] == 1
    equipment = read_csv(folder / "01_AUTO" / "equipment_only_manual.csv")
    assert [(row["class"], row["name"], row["grid"], row["variables"]) for row in equipment] == [
        ("ElmLne", "L2", "Grid", "c:loading m:i1")]
    assert [row["name"] for row in read_csv(folder / "01_AUTO" / "equipment_only_automatic.csv")] == ["T2"]
    assert [row["name"] for row in read_csv(folder / "01_AUTO" / "series_only_manual.csv")] == ["L1", "L2", "L2"]
    report = (folder / "report.txt").read_text(encoding="utf-8")
    section = report.split("Betriebsmittel nur in einem Ergebnis")[1].split("Werte")[0]
    assert "nur manuell (1)" in section and "Leitung L2" in section and "c:loading m:i1" in section
    assert "nur automatisch (1)" in section and "Trafo T2" in section
    # A line both results record, missing one variable, is no missing equipment: only counted.
    assert "Außerdem fehlende Variablen bei Betriebsmitteln, die beide Ergebnisse haben: 1" in section
    assert "!!   3 Schritte gemeinsam, 1 nur manuell, 1 nur automatisch" in report
    assert "Betriebsmittel nur manuell 1, nur automatisch 1" in app.messages[-2]


def test_variable_tolerance_and_cell_by_cell_reading(app, tmp_path, monkeypatch):
    monkeypatch.setattr(probe, "VARIABLE_TOLERANCES", {"m:u": (1e-3, 0.0)})
    Result("MAN", app.case, times(2), columns(app, [50.0] * 2, [10.0] * 2, [1.0, 1.0]), bulk=False)
    Result("AUTO", app.case, times(2), columns(app, [50.0] * 2, [10.0] * 2, [1.0005, 1.002]), bulk=False)

    summary, _ = run(app, tmp_path, [("MAN", "AUTO")])

    pair = summary["pairs"][0]
    assert pair["cells"][probe.DEVIATION] == 1
    assert pair["largest_deviation"]["series"] == "Knoten N1 | m:u"
    assert summary["bulk_columns"] == 0 and summary["cell_columns"] > 0


def test_unknown_names_become_an_error_and_the_run_continues(app, tmp_path):
    Result("MAN", app.case, times(2), columns(app, [1.0] * 2, [1.0] * 2, [1.0] * 2))
    Result("AUTO", app.case, times(2), columns(app, [1.0] * 2, [1.0] * 2, [1.0] * 2))

    summary, folder = run(app, tmp_path, [("MISSING", "AUTO", "Missing"), ("MAN", "AUTO", "Fine")])

    assert [pair["verdict"] for pair in summary["pairs"]] == [probe.VERDICT_ERROR, probe.VERDICT_EQUAL]
    assert summary["verdict"] == probe.VERDICT_ERROR
    assert "Kein ElmRes namens 'MISSING'" in summary["pairs"][0]["error"]
    json.loads((folder / "summary.json").read_text(encoding="utf-8"))


def test_empty_pairs_list_the_available_results(app, tmp_path):
    Result("OA_261123-101500_REF", app.case, times(1), [])

    assert probe.main(app, pairs=[], output_directory=str(tmp_path)) is None
    assert any("OA_261123-101500_REF" in message for message in app.messages)
    assert not list(tmp_path.iterdir())


def test_switched_off_equipment_and_period_are_reported(app, tmp_path):
    # L1 is out at steps 2..3 in both runs; T1 only in the automatic run at step 4; N1 is de-energised with L1.
    Result("MAN_C1", app.case, times(6), columns(
        app, [50.0, 50.0, None, None, 50.0, 50.0], [10.0] * 6, [1.0, 1.0, 0.0, 0.0, 1.0, 1.0]))
    Result("OA_C1", app.case, times(6), columns(
        app, [50.0, 50.0, None, None, 50.0, 50.0], [10.0, 10.0, 10.0, 10.0, 0.2, 10.0],
        [1.0, 1.0, 0.0, 0.0, 1.0, 1.0]))

    summary, folder = run(app, tmp_path, [("MAN_C1", "OA_C1", "C1")])

    pair = summary["pairs"][0]
    assert pair["switched_off"] == 3 and pair["switched_off_differing"] == 1
    rows = {row["name"]: row for row in read_csv(folder / "01_C1" / "switched_off.csv")}
    assert rows["L1"]["status"] == probe.OFF_SAME and rows["N1"]["status"] == probe.OFF_SAME
    assert rows["T1"]["status"] == probe.OFF_ONLY_AUTOMATIC and rows["T1"]["manual_steps"] == "0"
    report = (folder / "report.txt").read_text(encoding="utf-8")
    switched = report.split("Freigeschaltete Betriebsmittel")[1].split("Nicht konvergierte")[0]
    window = probe.span_label(probe.time_label(START + 2 * HOUR, True), probe.time_label(START + 3 * HOUR, True))
    assert "Leitung L1" in switched and window in switched
    assert "!!   1 von 3 unterschiedlich freigeschaltet" in switched
    # The differing element comes first.
    assert switched.index("Trafo T1") < switched.index("Leitung L1")
    period = report.split("Simulationszeitraum")[1].split("Freigeschaltete")[0]
    assert "6 Schritte à 1 h" in period
    assert "1 von 3 abweichend" in report.split("ÜBERSICHT")[1].split("=" * 78)[0]


def test_equipment_off_the_whole_period_is_only_counted(app, tmp_path):
    Result("MAN", app.case, times(3), columns(app, [None] * 3, [10.0] * 3, [1.0] * 3))
    Result("AUTO", app.case, times(3), columns(app, [None] * 3, [10.0] * 3, [1.0] * 3))

    summary, folder = run(app, tmp_path, [("MAN", "AUTO")])

    pair = summary["pairs"][0]
    assert pair["switched_off"] == 0 and pair["off_whole_period"] == 1
    report = (folder / "report.txt").read_text(encoding="utf-8")
    assert "im ganzen Zeitraum ohne Last oder spannungslos, auf beiden Seiten: 1" in report
