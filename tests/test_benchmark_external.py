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


class Study(Thing):
    def __init__(self, results):
        super().__init__("Study", "IntCase")
        self.results, self.vectors = results, []

    def GetContents(self, _pattern, _recursive=0):
        return self.results + [part for result in self.results for part in result.parts]

    def CreateObject(self, kind, name):
        vector = Thing(name, kind)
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
    assert "Lese die Auslastungen aus PowerFactory ..." in said and "Stufe 3 von 3: 200 Zeitschritte" in said
    assert "Lesen OA_261227-100000_C1_N1, Zeitpunkte: " in said
    assert "Vergleich mit und ohne Freischaltung: " in said and "noch etwa" in said
    assert "der eigene Prozess arbeitet seit" in said, "the wait for the own process is visible"
    assert said.count("Ergebnis gleich") == 6 and "VERSCHIEDEN" not in said
