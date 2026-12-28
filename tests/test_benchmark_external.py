"""powerfactory_tests/benchmark_external.py with invented result objects in place of PowerFactory."""
import os
import pickle
import runpy
import subprocess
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
    # 1 + 3 stages with two comparisons each, 2 HTML files, n-1 read in blocks in two ways, QDS in one
    assert text.count("Ergebnis gleich") == 13 and "VERSCHIEDEN" not in text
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
    assert "Blockweise lesen und auswerten, Teilergebnisse: " in said
    assert said.count("Ergebnis gleich") == 13 and "VERSCHIEDEN" not in said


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
        (way, str(number)) for way in ("PowerFactory", "eigener Prozess", "eigener Prozess in Blöcken")
        for number in range(1, 6))
    assert all(run["gleich"] == "ja" and float(run["sekunden"].replace(",", ".")) >= 0 for run in stage)
    assert all(run["ram_eigener_prozess_mb"] for run in stage if run["weg"] != "PowerFactory")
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
    unmeasured = {run["weg"]: run["gleich"] for run in runs_of(tmp_path) if (run["teil"], run["schritte"]) == ("QDS", "200")}
    assert unmeasured == {"eigener Prozess": "", "eigener Prozess in Blöcken": "ja"}, "blocks are compared all the same"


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


# ---------------------------------------------------------------- blocks
@pytest.fixture
def script(powerfactory, monkeypatch):
    """The functions of the script, able to start their own process; `use(BLOCK_STEPS=2)` changes a setting."""
    _study, printed = powerfactory
    monkeypatch.setattr(sys, "argv", ["", "--parse"])
    found = types.SimpleNamespace(**runpy.run_path(str(SCRIPT)))
    settings = found.compare.__globals__
    settings["APP"] = types.SimpleNamespace(PrintPlain=printed.append)
    found.use = settings.update
    return found


@pytest.fixture
def started(monkeypatch):
    """Every process started from here on."""
    found, popen = [], subprocess.Popen

    def start(*arguments, **options):
        found.append(popen(*arguments, **options))
        return found[-1]
    monkeypatch.setattr(subprocess, "Popen", start)
    return found


def one(*values, outage="O1", element="L1"):
    """{step: {(outage, element): value}} from one value per step; "-" leaves the step out."""
    return {step: {(outage, element): value} for step, value in enumerate(values) if value != "-"}


# outage O1, line L1: [maximum, steps above, longest run, last step above, current run]
REFERENCE = one(90.0, 101.0, 101.0, 90.0, 101.0, 105.0)
SCENARIO = one(101.0, 102.0, 101.1, 104.0, 99.0, 103.0)
EXPECTED = ({"NEW": 2, "WORSENED": 1, "PRE_EXISTING": 2, "RESOLVED": 1},
            {("O1", "L1"): [104.0, 5, 4, 5, 1]},
            [(0, "O1", "L1", "NEW", 101.0), (1, "O1", "L1", "WORSENED", 102.0), (2, "O1", "L1", "PRE_EXISTING", 101.1),
             (3, "O1", "L1", "NEW", 104.0), (5, "O1", "L1", "PRE_EXISTING", 103.0)],
            ({"L1": [105.0, 4, 2, 5, 2]}, {"O1": [105.0, 4, 2, 5, 2]}),
            ({"L1": [104.0, 5, 4, 5, 1]}, {"O1": [104.0, 5, 4, 5, 1]}))


def test_the_calculation_itself_matches_values_worked_out_by_hand(script):
    assert script.compare((REFERENCE, SCENARIO)) == EXPECTED


@pytest.mark.parametrize("size", [1, 2, 3, 4, 6, 100])
def test_an_overload_lasting_across_a_block_boundary_is_one_overload(script, size):
    script.use(BLOCK_STEPS=size)

    assert script.compare_blocks(str(SCRIPT), script.blocks((REFERENCE, SCENARIO)))[0] == EXPECTED


@pytest.mark.parametrize("size", [1, 2, 3, 100])
def test_times_and_outages_on_one_side_only(script, size):
    script.use(BLOCK_STEPS=size)
    # time 1 only without, times 2 and 5 only with the switching; O2 is missing at time 3 with it, O3 without
    reference = {0: {("O1", "L1"): 110.0}, 1: {("O1", "L1"): 120.0}, 3: {("O1", "L1"): 110.0, ("O2", "L1"): 130.0},
                 4: {("O1", "L1"): None}}
    scenario = {0: {("O1", "L1"): 120.0}, 2: {("O1", "L1"): 150.0}, 3: {("O1", "L1"): 120.0, ("O3", "L1"): 101.0},
                4: {("O1", "L1"): 101.0}, 5: {("O1", "L1"): 90.0}}
    expected = (
        {"WORSENED": 2, "NOT_APPLICABLE": 2, "NEW": 2},
        {("O1", "L1"): [120.0, 3, 2, 3, 2], ("O3", "L1"): [101.0, 1, 1, 2, 1]},     # the steps of the reference count
        [(0, "O1", "L1", "WORSENED", 120.0), (3, "O1", "L1", "WORSENED", 120.0), (3, "O3", "L1", "NEW", 101.0),
         (4, "O1", "L1", "NEW", 101.0)],
        ({"L1": [130.0, 3, 3, 2, 3]}, {"O1": [120.0, 3, 3, 2, 3], "O2": [130.0, 1, 1, 2, 1]}),
        ({"L1": [150.0, 4, 4, 3, 4]}, {"O1": [150.0, 4, 4, 3, 4], "O3": [101.0, 1, 1, 2, 1]}))

    assert script.compare((reference, scenario)) == expected
    assert script.compare_blocks(str(SCRIPT), script.blocks((reference, scenario)))[0] == expected


def test_no_values_at_all_give_the_same_empty_result(script):
    assert script.compare_blocks(str(SCRIPT), script.blocks(({}, {})))[0] == script.compare(({}, {}))


def test_blocks_much_larger_than_a_pipe_arrive_and_leave_one_process(script, started):
    script.use(BLOCK_STEPS=5)
    data = tuple({step: {("Outage {}".format(outage), "Line {}".format(line)): 95.0 + shift + (step * outage + line) % 13
                         for outage in range(60) for line in range(50)} for step in range(12)} for shift in (0, 1))
    assert len(pickle.dumps(data)) > 1_000_000

    assert script.compare_blocks(str(SCRIPT), script.blocks(data))[0] == script.compare(data)
    assert len(started) == 1 and started[0].returncode == 0


def test_an_error_in_the_own_process_is_named_and_leaves_no_process(script, started):
    big = {step: {("O1", str(number)): 1.0 for number in range(50_000)} for step in range(2)}

    def parts():
        yield {0: {}}, {0: {}}
        yield {1: "no values"}, {}
        while True:     # it is gone by now: the hand-over notices, not only the end
            yield big, big

    with pytest.raises(RuntimeError, match="ValueError|AttributeError|TypeError"):
        script.compare_blocks(str(SCRIPT), parts())
    assert len(started) == 1 and started[0].returncode not in (None, 0)


@pytest.mark.parametrize("breaking", ["reading", "waiting"])
def test_an_error_in_powerfactory_ends_the_own_process(script, started, breaking):
    def parts():
        yield {0: {}}, {0: {}}
        if breaking == "reading":
            raise ValueError("broken")
        while True:
            yield ({step: {("O1", str(number)): 1.0 for number in range(20_000)} for step in range(20)}, {})

    def fail(_message):
        raise ValueError("broken")

    if breaking == "waiting":
        script.use(PROGRESS_SECONDS=0.0001, emit=fail)
    with pytest.raises(ValueError, match="broken"):
        script.compare_blocks(str(SCRIPT), parts())
    assert len(started) == 1 and started[0].returncode is not None


def test_an_unreadable_pipe_is_named_and_leaves_no_process(script, started):
    def fail():
        raise OSError("unreadable")

    with pytest.raises(OSError, match="unreadable"):
        with script.OwnProcess(str(SCRIPT), ["--compare-blocks"]) as process:
            process.start(fail, process.broken).join()
            process.send(pickle.dumps(None))
            process.finish()
    assert len(started) == 1 and started[0].returncode is not None


def edited(tmp_path, **settings):
    text = SCRIPT.read_text(encoding="utf-8")
    for name, value in settings.items():
        line, = [line for line in text.splitlines() if line.startswith(name + " = ")]
        text = text.replace(line, "{} = {}".format(name, value))
    path = tmp_path / "benchmark_edited.py"
    path.write_text(text, encoding="utf-8")
    return str(path)


@pytest.mark.parametrize("size", [1, 2, 100])
def test_n1_in_blocks_equals_reading_in_one_go(powerfactory, tmp_path, monkeypatch, size):
    study, printed = powerfactory
    reference, scenario = [result for result in study.results if result.parts]
    del scenario.parts[1]       # a time only without the switching
    scenario.parts.append(sweep("late", 8.0).parts[2])      # and one only with it
    scenario.parts[-1].cnttime = 1.8e9 + 3600 * 9
    order, load = [], Result.Load
    monkeypatch.setattr(Result, "Load", lambda self: (order.append(self), load(self))[1])

    runpy.run_path(edited(tmp_path, BLOCK_STEPS=size, RUNS=2, PROFILE=False))

    said = "\n".join(printed)
    direct = [run for run in runs_of(tmp_path) if run["teil"] == "n-1 Lesen und Auswerten"]
    assert [(run["weg"], run["lauf"], run["gleich"], run["schritte"], run["werte_je_seite"]) for run in direct] == [
        (way, number, "ja", "3", "18") for way in ("durchgehend, Spalten gemerkt", "durchgehend, rohe Spalten")
        for number in ("1", "2")]
    assert all(run["sekunden"] and run["cpu_sekunden"] and run["ram_powerfactory_mb"] and run["ram_eigener_prozess_mb"]
               for run in direct)
    assert "durchgehend, rohe Spalten: Ergebnis gleich (2 von 2 Läufen" in said
    assert "durchgehend, Spalten gemerkt: Ergebnis gleich (2 von 2 Läufen" in said and "VERSCHIEDEN" not in said
    assert said.index("Durchgehend in Blöcken") < said.index("Lese die Auslastungen aus PowerFactory")
    if size == 1:       # both sides of a time before the next time, not one side after the other
        first = order.index(reference.parts[0])
        assert order[first:first + 4] == [reference.parts[0], scenario.parts[0], reference.parts[1], reference.parts[2]]
    assert all(result.loaded == 0 for result in study.GetContents("*.ElmRes", 1))


def test_a_deviation_of_the_blocks_is_reported(powerfactory, tmp_path):
    _study, printed = powerfactory
    path = Path(edited(tmp_path, BLOCK_STEPS=1, RUNS=1, PROFILE=False))
    text = path.read_text(encoding="utf-8")
    assert text.count("self.steps[number] += len(side)") == 1
    path.write_text(text.replace("self.steps[number] += len(side)", "pass"), encoding="utf-8")   # restarts in every block

    runpy.run_path(str(path))

    said = "\n".join(printed)
    assert "eigener Prozess in Blöcken: Faktor" in said and "ERGEBNIS VERSCHIEDEN (0 von 1 Läufen" in said
    assert {run["weg"]: run["gleich"] for run in runs_of(tmp_path) if run["teil"] in ("n-1", "n-1 Lesen und Auswerten")} == {
        "PowerFactory": "ja", "eigener Prozess": "ja", "eigener Prozess in Blöcken": "nein",
        "durchgehend, rohe Spalten": "nein", "durchgehend, Spalten gemerkt": "nein"}


def test_a_read_error_later_on_keeps_the_finished_runs(powerfactory, tmp_path, monkeypatch, started):
    study, _printed = powerfactory
    broken = [result for result in study.results if result.parts][0].parts[2]
    calls, read = [], broken.GetObjectValue

    def fail_later(row):
        calls.append(row)
        if len(calls) > 4:      # three rows in the first way
            raise ValueError("broken")
        return read(row)
    monkeypatch.setattr(broken, "GetObjectValue", fail_later, raising=False)

    with pytest.raises(ValueError, match="broken"):
        runpy.run_path(edited(tmp_path, BLOCK_STEPS=1, RUNS=2))

    run, = runs_of(tmp_path)
    assert (run["weg"], run["lauf"], run["gleich"], run["werte_je_seite"]) == ("durchgehend, Spalten gemerkt", "1", "", "18")
    assert len(started) == 2 and all(process.returncode is not None for process in started)
    assert not study.vectors


def test_raw_columns_are_arranged_as_worked_out_by_hand(script):
    part = Result("part", [(LINES[0], "m:loading", [1.0, 2.0, 3.0, 4.0]), (LINES[0], "c:loading", [50.0, 95.0, 1e35, 7.0]),
                           (LINES[2], "c:loading", [50.0, float("nan"), 101.0, 8.0]), (LINES[1], "m:u", [1.0] * 4)],
                  [None, OUTAGES[0], OUTAGES[1], OUTAGES[0]], cnttime=5.0)
    o1, o2, l1, t1 = (thing.GetFullName() for thing in (*OUTAGES, LINES[0], LINES[2]))
    expected = {(o1, l1): 95.0, (o2, l1): None, (o1, t1): None, (o2, t1): 101.0}

    for vector in (None, Thing("buffer", "IntVec")):
        raw = script.read_part(part, vector)
        assert raw[:2] == (5.0, {o1: 1, o2: 2}) and raw[2][l1] == [50.0, 95.0, 1e35, 7.0], "nothing is converted yet"
        assert script.arranged(pickle.loads(pickle.dumps(raw))) == expected
        assert script.read_sweep([part], vector, 1) == {5.0: expected}
    assert part.loaded == 0


def test_writing_the_handover_file_is_shown_on_its_own(powerfactory, tmp_path):
    _study, printed = powerfactory

    runpy.run_path(edited(tmp_path, RUNS=2, PROFILE=False))

    assert "\n".join(printed).count("davon Übergabedatei schreiben (in PowerFactory) Median") == 2
    runs = [run for run in runs_of(tmp_path) if run["teil"] == "n-1 HTML, davon Übergabedatei schreiben"]
    assert [run["lauf"] for run in runs] == ["1", "2"] and all(run["sekunden"] for run in runs)


def test_an_export_without_a_readable_line_shows_its_first_lines(powerfactory, tmp_path, monkeypatch):
    study, printed = powerfactory
    execute = Export.Execute

    def with_dates(self):
        execute(self)
        path = Path(self.f_name)
        lines = path.read_text(encoding="latin-1").splitlines()
        path.write_text("\n".join(lines[:2] + ["01.01.2026 " + line for line in lines[2:]]), encoding="latin-1")
        return 0
    monkeypatch.setattr(Export, "Execute", with_dates)

    runpy.run_path(edited(tmp_path, RUNS=1))

    said = "\n".join(printed)
    assert said.count("FEHLER ComRes-Export") == 2 and "Spalten wiedergefunden" not in said
    assert "    'row;L1;L2;T1;N1'\n    '-;c:loading;c:loading;c:loading;m:u'\n    '01.01.2026 0,0;70,0;" in said
    assert printed[-1].startswith("Einzelne Läufe: ") and not study.vectors


def test_the_export_is_rated_by_the_values_that_are_needed(powerfactory, tmp_path):
    _study, printed = powerfactory

    runpy.run_path(edited(tmp_path, RUNS=1))

    said = "\n".join(printed)
    assert "Gebraucht werden davon 18 Werte." in said and "Gebraucht werden davon 600 Werte." in said


def counting(result):
    """How often GetVariable is called on a result from here on."""
    calls, read = [], result.GetVariable
    result.GetVariable = lambda column: (calls.append(column), read(column))[1]
    return calls


def test_known_columns_are_only_checked_and_a_changed_layout_is_searched(script):
    def part(columns):
        return Result("part", [(element, variable, [1.0]) for element, variable in columns])

    others = [(Thing("N{}".format(number), "ElmTerm"), "m:u") for number in range(20)]
    first = part(others + [(LINES[0], "c:loading"), (LINES[1], "c:loading")])
    moved = part([(LINES[1], "c:loading")] + others + [(LINES[0], "c:loading")])
    renamed = part(others + [(LINES[0], "c:loading"), (LINES[1], "m:P")])
    l1, l2 = LINES[0].GetFullName(), LINES[1].GetFullName()
    find = script.KnownColumns()

    assert find(first) == {l1: 20, l2: 21} and find.searches == 1
    calls = counting(first)
    assert find(first) == {l1: 20, l2: 21} and find.searches == 1 and calls == [20, 21]
    assert find(moved) == {l1: 21, l2: 0} and find(renamed) == {l1: 20} and find.searches == 3
    assert find(moved) == {l1: 21, l2: 0} and find(first) == {l1: 20, l2: 21} and find.searches == 3, "all stay known"
    assert find(part(others)) == {} and find(part([])) == {}


@pytest.mark.parametrize("size", [1, 7, 100, 1000])
@pytest.mark.parametrize("lengths", [(200, 200), (200, 150), (150, 200)])
def test_raw_series_equal_reading_in_one_go(powerfactory, tmp_path, size, lengths):
    study, printed = powerfactory
    study.results = [result for result in study.results if not result.parts]
    for result, length in zip(study.results, lengths):
        result.columns = [(element, variable, values[:length]) for element, variable, values in result.columns]
    study.results[1].columns[0][2][3] = NOT_A_VALUE

    runpy.run_path(edited(tmp_path, BLOCK_STEPS=size, RUNS=1, PROFILE=False, STAGES="()"))

    said = "\n".join(printed)
    run, = [run for run in runs_of(tmp_path) if run["teil"] == "QDS Lesen und Auswerten"]
    assert (run["weg"], run["gleich"], run["schritte"], run["werte_je_seite"]) == (
        "durchgehend, rohe Spalten", "ja", str(lengths[0]), str(3 * lengths[0]))
    assert "VERSCHIEDEN" not in said and said.index("Durchgehend in Blöcken") < said.index("Lese die Auslastungen")
    assert all(result.loaded == 0 for result in study.results)


def test_a_raw_series_block_is_arranged_as_worked_out_by_hand(script):
    assert script.arranged_series((730, 2, {"L1": [95.0, 1e35], "L2": [float("nan"), 101.0]})) == {
        730: {("n-0", "L1"): 95.0, ("n-0", "L2"): None}, 731: {("n-0", "L1"): None, ("n-0", "L2"): 101.0}}


@pytest.mark.parametrize("name, value", [
    ("STAGES", "(24)"), ("STAGES", "(24, 0)"), ("STAGES", "(24, '168')"), ("RUNS", "0"), ("BLOCK_STEPS", "730.0"),
    ("INSIDE_LIMIT_S", "'60'"), ("PROGRESS_SECONDS", "0"), ("N1_PAIR", "('a')"), ("QDS_PAIR", "('a',)")])
def test_a_wrong_setting_is_named_before_anything_is_read(powerfactory, tmp_path, name, value):
    study, printed = powerfactory

    runpy.run_path(edited(tmp_path, **{name: value}))

    assert len(printed) == 2 and "nichts gemessen" in printed[0] and printed[1].startswith("  {} = ".format(name))
    assert not study.vectors and not (tmp_path / "OutageAssessment").exists()


def test_a_wrong_qds_name_ends_the_script_before_the_n1_measurement(powerfactory, tmp_path):
    study, printed = powerfactory

    with pytest.raises(RuntimeError, match="Kein Ergebnis mit dem Namen gibt es nicht"):
        runpy.run_path(edited(tmp_path, QDS_PAIR="('gibt es nicht', '')"))
    assert not any(line.startswith("===") for line in printed) and not study.vectors


def test_the_remaining_time_starts_again_for_a_second_side_of_the_same_name(script, monkeypatch):
    said, now = [], [0.0]
    script.use(emit=said.append, PROGRESS_SECONDS=5.0)
    monkeypatch.setattr(script.time, "perf_counter", lambda: now[0])
    progress = script.Progress()
    for _side in range(2):
        for done in range(1, 101):
            progress("Lesen X", done, 100)
            now[0] += 1.0

    assert len(said) == 2 * 19 and said[0] == said[19] and "seit 5 s, noch etwa" in said[19]
