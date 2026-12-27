"""powerfactory_tests/benchmark_external.py with invented result objects in place of PowerFactory."""
import os
import runpy
import sys
import types
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "powerfactory_tests" / "benchmark_external.py"
NOT_A_VALUE = 1e35


class Thing:
    def __init__(self, name, kind="ElmLne"):
        self.loc_name, self.kind = name, kind

    def GetFullName(self):
        return "Project\\{}.{}".format(self.loc_name, self.kind)

    def GetClassName(self):
        return self.kind

    def GetContents(self, _pattern, _recursive=0):
        return []


class Result(Thing):
    """`columns` = [(element, variable, values)]; `outages` = the outage of every row of a contingency result."""

    def __init__(self, name, columns=(), outages=None, parts=(), cnttime=None):
        super().__init__(name, "ElmRes")
        self.columns, self.outages, self.parts, self.cnttime = list(columns), outages, list(parts), cnttime
        self.loaded = 0

    def GetContents(self, _pattern, _recursive=0):
        return self.parts

    def Load(self):
        self.loaded += 1

    def Release(self):
        self.loaded -= 1

    def GetNumberOfRows(self):
        return len(self.columns[0][2]) if self.columns else 0

    def GetNumberOfColumns(self):
        return len(self.columns)

    def GetVariable(self, column):
        return self.columns[column][1]

    def GetObject(self, column):
        return self.columns[column][0]

    def GetValue(self, row, column):
        return [0, self.columns[column][2][row]]

    def GetObjectValue(self, row):
        return [0, self.outages[row]]

    def GetColumnValues(self, vector, column):
        vector.V = list(self.columns[column][2])
        return 0


class Export(Thing):
    """ComRes writing what PowerFactory would: two header rows, then a row number and every column."""

    def SetAttribute(self, name, value):
        setattr(self, name, value)

    def Execute(self):
        assert (self.iopt_exp, self.col_Sep, self.dec_Sep) == (6, ";", ",")
        rows = [["row"] + [column[0].loc_name for column in self.pResult.columns],
                ["-"] + [column[1] for column in self.pResult.columns]]
        rows += [["{},0".format(row)] + [str(column[2][row]).replace(".", ",") for column in self.pResult.columns]
                 for row in range(self.pResult.GetNumberOfRows())]
        Path(self.f_name).write_text("".join(";".join(row) + "\n" for row in rows), encoding="latin-1")
        return 0


class Study(Thing):
    def __init__(self, results):
        super().__init__("Study", "IntCase")
        self.results, self.vectors = results, []

    def GetContents(self, _pattern, _recursive=0):
        return self.results + [part for result in self.results for part in result.parts]

    def CreateObject(self, kind, name):
        vector = Export(name, kind) if kind == "ComRes" else Thing(name, kind)
        vector.Delete = lambda: self.vectors.remove(vector)
        self.vectors.append(vector)
        return vector


LINES = [Thing("L1"), Thing("L2"), Thing("T1", "ElmTr2")]
OUTAGES = [Thing("O1", "ComOutage"), Thing("O2", "ComOutage")]


def series(name, shift):
    return Result(name, [(line, "c:loading", [60.0 + shift + hour % 50 + index for hour in range(200)])
                         for index, line in enumerate(LINES)] + [(Thing("N1", "ElmTerm"), "m:u", [1.0] * 200)])


def sweep(name, shift):
    # row 0 is the base case without an outage, as PowerFactory 2026 writes it
    parts = [Result("{}_{}".format(name, step), [(line, "c:loading", [NOT_A_VALUE, 95.0 + shift + step, 101.0 + shift])
                                                for line in LINES], [None] + OUTAGES, cnttime=1.8e9 + 3600 * step)
             for step in range(3)]
    return Result(name, parts=parts)


@pytest.fixture
def powerfactory(tmp_path, monkeypatch):
    study = Study([series("OA_261227-100000_REF", 0.0), series("OA_261227-100000_C1", 10.0),
                   sweep("OA_261227-100000_C1_N1", 0.0), sweep("OA_261227-100000_C1_N1P", 8.0)])
    printed = []
    app = types.SimpleNamespace(PrintPlain=printed.append, GetActiveStudyCase=lambda: study)
    monkeypatch.setitem(sys.modules, "powerfactory", types.SimpleNamespace(GetApplication=lambda: app))
    monkeypatch.setattr(sys, "argv", [""])
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    if os.name != "nt":     # the script starts python.exe beside the base Python, as on Windows
        (tmp_path / "python.exe").symlink_to(sys.executable)
        monkeypatch.setattr(sys, "base_prefix", str(tmp_path))
    return study, printed


def test_the_kept_results_are_read_and_evaluated_both_ways(powerfactory):
    study, printed = powerfactory

    runpy.run_path(str(SCRIPT))

    text = "\n".join(printed)
    assert "n-1-Ergebnisse: OA_261227-100000_C1_N1P gegen OA_261227-100000_C1_N1\n" in text
    assert "QDS-Zeitreihen: OA_261227-100000_C1 gegen OA_261227-100000_REF\n" in text
    # n-1: 3 times x 2 outages x 3 branches on both sides; QDS: 200 steps x 3 branches
    assert "36 Werte" in text and "1200 Werte" in text
    assert "Einordnung aller Werte: NEW 9, WORSENED 9\n" in text, "O1 goes over 100 % only with the outage, O2 is over without"
    assert text.count("Ergebnis gleich") == 6 and "VERSCHIEDEN" not in text
    assert not study.vectors, "the temporary IntVec is deleted"
    assert all(result.loaded == 0 for result in study.GetContents("*.ElmRes", 1))


def test_a_study_case_without_results_says_what_to_do(powerfactory):
    study, printed = powerfactory
    study.results = []

    runpy.run_path(str(SCRIPT))

    assert printed[-1].startswith("Keine Ergebnisse") and not study.vectors


def test_every_step_is_announced_and_a_long_one_says_how_far_it_is(powerfactory, tmp_path):
    study, printed = powerfactory
    often = tmp_path / "benchmark_often.py"     # the same script, reporting at every step
    text = SCRIPT.read_text(encoding="utf-8")
    assert "PROGRESS_SECONDS = 5.0" in text
    often.write_text(text.replace("PROGRESS_SECONDS = 5.0", "PROGRESS_SECONDS = 0.000001"), encoding="utf-8")

    runpy.run_path(str(often))

    said = "\n".join(printed)
    assert "Lese die Auslastungen aus PowerFactory, Lauf 1 von 5 ..." in said and "Stufe 3 von 3: 200 Zeitschritte" in said
    assert "Lesen OA_261227-100000_C1_N1, Zeitpunkte: " in said
    assert "Vergleich mit und ohne Freischaltung: " in said and "noch etwa" in said
    assert "der eigene Prozess arbeitet seit" in said, "the wait for the own process is visible"
    assert said.count("Ergebnis gleich") == 6 and "VERSCHIEDEN" not in said


def runs_of(home):
    path, = (home / "OutageAssessment" / "benchmark").glob("laeufe_*.csv")
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    return [dict(zip(lines[0].split(";"), line.split(";"))) for line in lines[1:]]


def test_every_case_runs_five_times_with_statistics_and_resources(powerfactory, tmp_path):
    _study, printed = powerfactory

    runpy.run_path(str(SCRIPT))

    runs = runs_of(tmp_path)
    stage = [run for run in runs if (run["teil"], run["schritte"]) == ("QDS", "168")]
    assert sorted((run["weg"], run["lauf"]) for run in stage) == sorted(
        (way, str(number)) for way in ("PowerFactory", "eigener Prozess") for number in range(1, 6))
    assert all(run["gleich"] == "ja" and float(run["sekunden"].replace(",", ".")) >= 0 for run in stage)
    assert all(run["ram_eigener_prozess_mb"] for run in stage if run["weg"] == "eigener Prozess")
    assert [run["lauf"] for run in runs if run["teil"] == "n-1 Lesen"] == ["1", "2", "3", "4", "5"]
    said = "\n".join(printed)
    assert "Median" in said and "Streuung" in said and "1. Lauf" in said and "Kerne" in said
    assert "5 von 5 Läufen, abweichende Einträge 0" in said and "Vollständigkeit: 18 von 18" in said


def test_a_stage_that_takes_too_long_is_marked_and_not_compared(powerfactory, tmp_path):
    _study, printed = powerfactory
    short = tmp_path / "benchmark_short.py"
    text = SCRIPT.read_text(encoding="utf-8")
    assert "INSIDE_LIMIT_S = 3600 " in text
    short.write_text(text.replace("INSIDE_LIMIT_S = 3600 ", "INSIDE_LIMIT_S = 0 "), encoding="utf-8")

    runpy.run_path(str(short))

    said = "\n".join(printed)
    assert "s hochgerechnet, nicht gemessen)" in said
    assert not [run for run in runs_of(tmp_path) if (run["teil"], run["schritte"], run["weg"]) == ("QDS", "200",
                                                                                                 "PowerFactory")]


def test_the_data_access_is_profiled_and_the_export_checked(powerfactory):
    study, printed = powerfactory

    runpy.run_path(str(SCRIPT))

    said = "\n".join(printed)
    assert "Zelle für Zelle" in said and "ganze Spalte" in said and "GetColumnValues" in said
    assert said.count("Werte gleich auf beiden Wegen: ja") == 2
    assert "ComRes-Export (CSV): 3 Execute" in said and "9 von 9 Spalten wiedergefunden" in said
    assert "3 von 3 Spalten wiedergefunden" in said
    assert not study.vectors, "IntVec and ComRes are deleted"


def test_an_export_that_fails_is_reported_and_the_benchmark_ends(powerfactory, monkeypatch):
    study, printed = powerfactory
    monkeypatch.setattr(Export, "Execute", lambda self: 1)

    runpy.run_path(str(SCRIPT))

    assert "ComRes-Export nicht möglich: RuntimeError" in "\n".join(printed)
    assert printed[-1].startswith("Einzelne Läufe: ") and not study.vectors


def test_differing_results_are_counted_with_their_size(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["", "--parse"])       # a child with nothing to do: only the functions
    script = runpy.run_path(str(SCRIPT))
    check = script["check"]

    assert check({"a": [1.0, 2]}, {"a": [1.0, 2]}) == (True, 0, 0.0)
    assert check((1.0,), (1.0 + 1e-12,))[:2] == (True, 0), "within the tolerance"
    assert check({"a": 1.0, "b": 2}, {"a": 1.5}) == (False, 2, 0.5)
