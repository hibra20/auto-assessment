"""The n-1 core: study times on the QDS grid, reading the contingency results and classifying (n-1)' against n-1."""

from __future__ import annotations

from datetime import datetime

import inspect
import sys
import types

import pytest

from _paths import package_defines
from outage_assessment import config as oa_config
from outage_assessment import contract
from outage_assessment import settings
from outage_assessment import state as oa_state
from outage_assessment.app import kept_runs as app_kept_runs
from outage_assessment.core import cases as core_cases
from outage_assessment.core import comparison_n1 as core_comparison_n1
from outage_assessment.core import operation as core_operation
from outage_assessment.core import statistics as core_statistics
from outage_assessment.core import sweep_values
from outage_assessment.n1 import calculate as n1_calculate
from outage_assessment.n1 import contingencies as n1_contingencies
from outage_assessment.n1 import describe as n1_describe
from outage_assessment.n1 import evaluate as n1_evaluate
from outage_assessment.n1 import load as n1_load
from outage_assessment.n1 import results as n1_results
from outage_assessment.n1 import run as n1_run
from outage_assessment.n1 import screening as n1_screening
from outage_assessment.n1 import time_series as n1_time_series
from outage_assessment.n1 import sweep as n1_sweep
from outage_assessment.pf import columns as pf_columns
from outage_assessment.pf import objects as pf_objects
from outage_assessment.planning import scope as planning_scope
from outage_assessment.qds import period as qds_period
from outage_assessment.qds import run_size
from outage_assessment.qds import store as qds_store
from outage_assessment.report import elements as report_elements
from outage_assessment.report import findings as report_findings
from outage_assessment.report import payload as report_payload
from outage_assessment.report import quality as report_quality
from outage_assessment.report import registers as report_registers
from outage_assessment.report import statistics as report_statistics
from outage_assessment.report import summary as report_summary
from outage_assessment.runtime import errors as runtime_errors
from outage_assessment.runtime import stats as runtime_stats
from outage_assessment.runtime.logger import LOG_STANDARD


H = 3600.0
START = 1462060800.0
GRID = (START, START + 23 * H, H)


@pytest.fixture(autouse=True)
def defaults(monkeypatch):
    # These tests read log content of every level; the filter itself is tested in test_log_levels.py.
    monkeypatch.setattr(oa_config, "LOG_LEVEL", "diagnostic")
    settings.reset_settings()
    yield
    settings.reset_settings()


class Obj:
    def __init__(self, name, kind, **attributes):
        self.loc_name, self._kind = name, kind
        self.__dict__.update(attributes)

    def GetClassName(self):
        return self._kind

    def GetFullName(self):
        return "\\Grid\\" + self.loc_name + "." + self._kind


class Sub(Obj):
    """One sub-result: rows are contingencies, columns (element, variable); cells {(row, column): (code, value)}."""

    def __init__(self, moment, outages, columns, cells):
        super().__init__("sub", "ElmRes", cnttime=moment)
        self._outages, self._columns, self._cells = outages, columns, cells

    def Load(self):
        return None

    def Release(self):
        return None

    def GetNumberOfRows(self):
        return len(self._outages)

    def GetNumberOfColumns(self):
        return len(self._columns)

    def GetObject(self, column):
        return self._columns[column][0]

    def GetVariable(self, column):
        return self._columns[column][1]

    def GetObjectValue(self, row):
        return [0, self._outages[row]]

    def GetValue(self, row, column):
        return list(self._cells.get((row, column), (1, 0.0)))


class Folder(Obj):
    def __init__(self, subs):
        super().__init__("results", "ElmRes")
        self._subs = subs

    def GetContents(self, pattern="*"):
        return list(self._subs)


LINE_A, LINE_B = Obj("Line A", "ElmLne"), Obj("Line B", "ElmLne")
BUS = Obj("Bus 1", "ElmTerm", uknom=380.0)
C1, C2 = Obj("C1", "ComOutage"), Obj("C2", "ComOutage")
COLUMNS = [(LINE_A, "c:loading"), (LINE_B, "c:loading"), (BUS, "m:u"), (LINE_A, "c:maxCntcy")]


def command(cells_by_time, outages=(C1, C2), loadmax=80.0):
    subs = [Sub(moment, list(outages), COLUMNS, cells) for moment, cells in cells_by_time.items()]
    return Obj("CA", "ComSimoutage", p_rescnt=Folder(subs), loadmax=loadmax, vlmin=0.95, vlmax=1.05)


def test_study_times_are_the_qds_steps_inside_the_windows():
    windows = [(START + 2.5 * H, START + 5 * H), (START + 4 * H, START + 6 * H), (START + 22 * H, START + 30 * H)]
    assert n1_describe.n1_study_times(windows, GRID) == [START + step * H for step in (3, 4, 5, 22, 23)]
    assert n1_describe.n1_study_times([(START + 2.2 * H, START + 2.8 * H)], GRID) == [], "no QDS step inside the window"
    assert len(n1_describe.n1_study_times([(None, None)], GRID)) == 24, "an unknown window covers the QDS period"


def test_qds_grid_reads_period_and_step():
    qds = Obj("QDS", "ComStatsim", startTime=START, endTime=START + 23 * H, stepSize=15, stepUnit=1)
    assert qds_period.qds_grid(qds) == (START, START + 23 * H, 900.0)
    assert qds_period.qds_grid(Obj("QDS", "ComStatsim", startTime=START, endTime=START + H, stepSize=1, stepUnit=5)) is None


def test_results_are_read_per_study_time_with_code_3_kept_apart():
    cells = {(0, 0): (0, 95.0), (0, 1): (3, 0.0), (0, 2): (0, 0.99), (0, 3): (0, 7.0), (1, 0): (0, 60.0)}
    found = n1_results.read_n1_results(command({START: cells}))

    values = found["times"][START]
    a, b, bus, c1, c2 = (pf_objects.object_key(obj) for obj in (LINE_A, LINE_B, BUS, C1, C2))
    assert values[(c1, a, "loading")] == 95.0 and values[(c1, b, "loading")] is None
    assert values[(c1, bus, "voltage")] == 0.99 and values[(c2, a, "loading")] == 60.0
    assert (c2, b, "loading") not in values, "neither written nor code 3: left out, never zero"
    assert all(key[2] in ("loading", "voltage") for key in values), "c:maxCntcy is not read"
    assert found["categories"][bus] == "voltage" and found["nominal_kv"][bus] == 380.0
    assert found["contingencies"][c1] == "C1" and found["recording_limits"]["loading"] == (80.0,)


def test_the_monitoring_grid_filter_applies_to_n1_results():
    found = n1_results.read_n1_results(command({START: {(0, 0): (0, 95.0), (0, 1): (0, 50.0)}}),
                               in_scope=lambda obj: obj is not LINE_B)
    assert pf_objects.object_key(LINE_B) not in found["elements"]


def _read(cells, outages=(C1, C2), loadmax=80.0):
    return n1_results.read_n1_results(command({START: cells}, outages, loadmax))


def test_a_new_overload_in_the_scenario_is_new_and_unchanged_values_are_ok():
    reference = _read({(0, 0): (0, 90.0), (1, 0): (0, 85.0)})
    scenario = _read({(0, 0): (0, 112.0), (1, 0): (0, 85.0)})

    comparison = core_comparison_n1.compare_n1(reference, scenario)

    worst = comparison["elements"][(pf_objects.object_key(LINE_A), "loading")]["worst"]
    assert worst["status"] == "NEW" and worst["contingency_name"] == "C1" and worst["delta"] == pytest.approx(22.0)
    # Four other native cells return read errors; they must remain visible.
    assert comparison["counts"] == {"NEW": 1, "OK": 1, "NOT_EVALUATED": 4}
    assert core_comparison_n1.n1_summary(comparison) == "NEW 1, NOT_EVALUATED 4, OK 1"


def test_a_contingency_the_case_already_switches_off_is_not_applicable_others_failed():
    reference = _read({(0, 0): (0, 90.0), (1, 0): (0, 85.0)})
    scenario = _read({(0, 0): (0, 95.0)}, outages=(C1,))
    line_b = pf_objects.object_key(LINE_B)
    c2 = pf_objects.object_key(C2)

    applicable = core_comparison_n1.compare_n1(reference, scenario, switched_off={line_b}, contingency_elements={c2: {line_b}})
    assert applicable["counts"] == {"OK": 1, "NOT_APPLICABLE": 2, "NOT_EVALUATED": 1}

    other = core_comparison_n1.compare_n1(reference, scenario, switched_off={line_b}, contingency_elements={c2: {"elsewhere"}})
    assert other["counts"] == {"OK": 1, "FAILED": 2, "NOT_EVALUATED": 1}, "a missing contingency without a reason is never OK"


def test_elements_the_case_switches_off_are_not_assessed():
    reference = _read({(0, 0): (0, 90.0), (0, 1): (0, 70.0)})
    scenario = _read({(0, 0): (0, 90.0)})
    comparison = core_comparison_n1.compare_n1(reference, scenario, switched_off={pf_objects.object_key(LINE_B)})
    assert (pf_objects.object_key(LINE_B), "loading") not in comparison["elements"]


def test_values_inside_the_recording_limit_count_only_when_the_limit_proves_them():
    reference = _read({(0, 0): (3, 0.0)})
    scenario = _read({(0, 0): (0, 110.0)})
    worst = core_comparison_n1.compare_n1(reference, scenario)["elements"][(pf_objects.object_key(LINE_A), "loading")]["worst"]
    assert worst["status"] == "NEW" and worst["delta"] is None

    both = core_comparison_n1.compare_n1(reference, _read({(0, 0): (3, 0.0)}))
    assert both["counts"] == {"OK": 1, "NOT_EVALUATED": 5}

    unproven = core_comparison_n1.compare_n1(_read({(0, 0): (3, 0.0)}, loadmax=120.0), _read({(0, 0): (0, 110.0)}, loadmax=120.0))
    assert unproven["counts"] == {"NOT_EVALUATED": 6}, "a recording limit above 100 % proves nothing"


def test_voltage_uses_the_p_u_band():
    reference = _read({(0, 2): (0, 1.0)})
    scenario = _read({(0, 2): (0, 0.89)})
    worst = core_comparison_n1.compare_n1(reference, scenario)["elements"][(pf_objects.object_key(BUS), "voltage")]["worst"]
    assert worst["status"] == "NEW" and worst["limit"]["min"] == pytest.approx(oa_config.VOLTAGE_MIN)


def test_a_study_time_missing_in_the_scenario_is_failed():
    reference = n1_results.read_n1_results(command({START: {(0, 0): (0, 90.0)}, START + H: {(0, 0): (0, 90.0)}}))
    scenario = n1_results.read_n1_results(command({START: {(0, 0): (0, 90.0)}}))
    assert core_comparison_n1.compare_n1(reference, scenario)["counts"] == {"OK": 1, "FAILED": 6, "NOT_EVALUATED": 5}


# --- the run against an artificial contingency analysis -------------------------------------------
class Analysis(Obj):
    """A ComSimoutage that calculates like PowerFactory 2026 (probe of 24 October 2026): with calcPeriod 4 the
    period startTime..endTime (exclusive) decides the study times and studyTime is ignored; every planned outage
    not Ignored applies inside its window; a contingency on switched-off equipment has no row.

    With its screening (iopt_Linear 3, probe of 24 December 2026) row 0 is the base case, only the `critical`
    contingencies have a row, and the run fails while the DC base case reaches maxLoadAbs."""

    def __init__(self, outages, planned, lines, fail=False):
        # As found in the project: a period elsewhere, and a studyTime list the sweep does not follow.
        super().__init__("CA", "ComSimoutage", isPlannedOutages=1, studyTime=[START], bIgnoreTime=[0.0], loadmax=80.0,
                         vlmin=0.95, vlmax=1.05, calcPeriod=4, iopt_Linear=0, startTime=int(START + 10 * H),
                         endTime=int(START + 14 * H), stepSize=1, stepUnit=2, stepNumber=4,
                         screeningMeth=0, maxLoad=80.0, maxLoadAbs=100.0, stepLoad=5.0)
        self.dc_base, self.critical, self.screening_broken = 90.0, None, False
        self.methods, self.screen_seen = [], []
        # loading(contingency name, outages active) in %; `analysed` names the contingencies of every run.
        self.loading, self.analysed = None, []
        self.iEnableParalTS, self.parallel_seen = 0, []
        self._outages, self._planned, self._lines, self._fail, self.runs = outages, planned, lines, fail, []
        self.p_rescnt = Folder([])

    def GetContents(self, pattern="*"):
        return list(self._outages) if pattern in ("*", "*.ComOutage") else []

    def study_times(self):
        if self.calcPeriod != 4:
            return [moment for moment, skip in zip(self.studyTime, self.bIgnoreTime) if not skip]
        step = self.stepSize * {0: 1, 1: 60, 2: 3600, 3: 86400}[self.stepUnit]
        return [float(moment) for moment in range(int(self.startTime), int(self.endTime), int(step))]

    def Execute(self):
        times = self.study_times()
        self.runs.append((self.isPlannedOutages, tuple(times)))
        self.methods.append(self.iopt_Linear)
        self.parallel_seen.append(getattr(self, "iEnableParalTS", None))
        self.analysed.append(tuple(outage.loc_name for outage in self._outages if outage.outserv == 0))
        screening = self.iopt_Linear == 3
        if screening:
            self.screen_seen.append((self.screeningMeth, self.maxLoad, self.maxLoadAbs, self.stepLoad))
        if self._fail or (screening and self.screening_broken):
            return 1
        if screening:
            columns = [(line, "c:loading") for line in self._lines]
            cells = {(0, column): (0, self.dc_base) for column in range(len(columns))}
            self.p_rescntDC = Folder([Sub(times[0], [None, None], columns, cells)])
            if self.dc_base >= self.maxLoadAbs:
                return 1
        subs = []
        for moment in times:
            active = [fs for fs in self._planned if self.isPlannedOutages and fs.outserv == 0
                      and fs.starttime <= moment < fs.endtime]
            off = {pf_objects.object_key(item) for fs in active for item in fs.components}
            rows = [outage for outage in self._outages if outage.outserv == 0 and pf_objects.object_key(outage.element) not in off]
            columns = [(line, "c:loading") for line in self._lines if pf_objects.object_key(line) not in off]
            if screening:
                chosen = [o for o in rows if self.critical is None or self.critical(o.loc_name, bool(active))]
                rows = [None] + (chosen or [None])
            def value(outage):
                if self.loading is None or outage is None:
                    return 90.0 + (20.0 if active else 0.0)
                return self.loading(outage.loc_name, bool(active))
            cells = {(row, column): (0, value(rows[row])) for row in range(len(rows))
                     for column in range(len(columns)) if not (screening and row and rows[row] is None)}
            subs.append(Sub(moment, rows, columns, cells))
        self.p_rescnt = Folder(subs)
        return 0


class Study(Obj):
    def __init__(self, children):
        super().__init__("Study", "IntCase")
        self._children = children

    def GetContents(self, pattern="*"):
        return [child for child in self._children if pattern in ("*", "*." + child.GetClassName())]


def _run_n1_case(command, plan, request, records, grid, excluded, elements_of, prime, references):
    """Both phases of one case at once (no kept copies)."""
    return n1_evaluate.evaluate_n1_case(n1_calculate.calculate_n1_case(command, plan, request, records, grid, excluded, prime, references),
                               plan, elements_of)


def _scenario(fail=False, grid_b=False):
    lines = [Obj("L1", "ElmLne"), Obj("L2", "ElmLne"), Obj("L3", "ElmLne", cpGrid=Obj("Grid B", "ElmNet")) if grid_b
             else Obj("L3", "ElmLne")]
    outages = [Obj("C{}".format(number), "ComOutage", outserv=0, element=line) for number, line in enumerate(lines, 1)]
    for outage in outages:
        outage.GetObject = (lambda index, element=outage.element: element if index == 0 else None)
    fs = Obj("FS", "IntPlannedout", outserv=1, starttime=START + 2 * H, endtime=START + 4 * H, components=[lines[1]])
    other = Obj("Other", "IntPlannedout", outserv=0, starttime=START, endtime=START + 23 * H, components=[lines[2]])
    analysis = Analysis(outages, [fs, other], lines, fail)
    records = [{"key": "fs", "name": "FS", "_object": fs, "component_keys": [pf_objects.object_key(lines[1])]},
               {"key": "other", "name": "Other", "_object": other, "component_keys": [pf_objects.object_key(lines[2])]}]
    plan = {"id": "C1", "name": "Case 1", "members": [records[0]], "windows": {"fs": (START + 2 * H, START + 4 * H)},
            "fingerprint": "f1"}
    return analysis, records, plan, outages, (fs, other)


class Logger:
    def __init__(self):
        self.lines = []

    def write(self, stage, message, step=0, level="INFO", verbosity=None):
        self.lines.append((level, message))

    def shows(self, verbosity):
        return True  # records every line, whatever its level

    def case(self, message):
        self.lines.append(("CASE", message))

    def detail(self, message, level="INFO", verbosity=None):
        self.lines.append((level, message))


def test_a_case_runs_n1_and_n1_prime_on_the_qds_steps_of_its_windows_and_restores_everything():
    analysis, records, plan, outages, (fs, other) = _scenario()
    request = {"background": [], "assessments": ["n-0", "n-1", "(n-1)'"]}
    equipment = n1_contingencies.contingency_equipment(analysis)
    elements_of = {pf_objects.object_key(o): {pf_objects.object_key(e) for e in els} for o, els in equipment}

    entry = _run_n1_case(analysis, plan, request, records, GRID, [], elements_of, True, {})

    assert analysis.runs == [(0, (START + 2 * H, START + 3 * H)), (1, (START + 2 * H, START + 3 * H))]
    assert entry["status"] == "EVALUATED" and entry["kind"] == "(n-1)'" and entry["times"] == 2
    # 2 study times x contingencies C1, C3 x lines L1, L3 are NEW; C2 trips L2, which the case switches off.
    assert entry["comparison"]["counts"] == {"NEW": 8, "NOT_APPLICABLE": 4}
    assert entry["summary"] == "(n-1)' against n-1: NEW 8, NOT_APPLICABLE 4 (DC screening, screened)"
    # The log names what each result holds; (n-1)' lacks the contingency of the switched-off line.
    method_text, reference_text, scenario_text = entry["details"]
    assert method_text.startswith("Method DC screening")
    assert "contingencies x equipment with a value per study time: " in reference_text
    assert scenario_text.endswith("Contingencies of n-1 missing here: C2 (their equipment is switched off by the case).")
    assert (analysis.isPlannedOutages, analysis.studyTime, analysis.bIgnoreTime) == (1, [START], [0.0])
    # The period Outage Assessment wrote for the run is undone: the sweep settings are those found before.
    assert (analysis.calcPeriod, analysis.startTime, analysis.endTime, analysis.stepNumber) == (
        4, int(START + 10 * H), int(START + 14 * H), 4)
    assert (fs.outserv, other.outserv) == (1, 0), "only the case's outage was active, and both are restored"


def test_windows_that_lie_apart_are_calculated_as_one_period_and_only_the_windows_are_assessed():
    analysis, records, plan, *_ = _scenario()
    second = {"key": "late", "name": "Late", "_object": records[0]["_object"], "component_keys": []}
    plan = dict(plan, members=plan["members"] + [second],
                windows=dict(plan["windows"], late=(START + 7 * H, START + 8 * H)))
    entry = _run_n1_case(analysis, plan, {"background": []}, records, GRID, [], {}, False, {})
    # 02:00 to 07:00 calculated (6 steps), 02:00, 03:00 and 07:00 assessed.
    assert analysis.runs == [(0, tuple(START + hour * H for hour in range(2, 8)))]
    assert entry["times"] == 3


def test_windows_far_apart_are_swept_block_by_block_and_kept_for_a_later_evaluation():
    analysis, records, plan, *_ = _scenario()
    second = {"key": "late", "name": "Late", "_object": records[0]["_object"], "component_keys": []}
    plan = dict(plan, members=plan["members"] + [second],
                windows=dict(plan["windows"], late=(START + 12 * H, START + 13 * H)))
    study = Keeping([])
    request = {"background": []}
    messages = []
    entry = n1_calculate.calculate_n1_case(analysis, plan, request, records, GRID, [], False, {}, (study, "OA_261223-000000_C1", ""),
                                 notify=messages.append)
    messages = [message for message in messages if not message.startswith("DC screening")]
    assert "block 1 of 2): 2 study time(s) x 3 contingencies = up to 6 load flows" in messages[0]
    assert messages[1].startswith("Finished") and len(messages) == 4

    assert analysis.runs == [(0, (START + 2 * H, START + 3 * H)), (0, (START + 12 * H,))]
    names = [child.loc_name for child in study._children]
    assert names == ["OA_261223-000000_C1_N1", "OA_261223-000000_C1_N1_2"]
    evaluated = n1_evaluate.evaluate_n1_case(entry, plan, {})
    assert evaluated["times"] == 3 and len(evaluated["result_objects"]) == 2

    again = app_kept_runs._kept_sweep({child.loc_name: child for child in study._children}, names[0],
                           [START + hour * H for hour in (2, 3, 12)])
    assert sorted(n1_load.load_n1(again)["times"]) == [START + hour * H for hour in (2, 3, 12)]


def test_short_gaps_are_bridged():
    assert n1_sweep.sweep_blocks([START, START + 5 * H], H) == [[START, START + 5 * H]]
    assert n1_sweep.sweep_blocks([START, START + 6 * H], H) == [[START], [START + 6 * H]]


def test_a_long_period_is_swept_completely():
    assert len(n1_sweep.sweep_period([START, START + 5000 * H], H)) == 5001
    assert qds_period.step_setting(3600.0) == (1, 2) and qds_period.step_setting(900.0) == (15, 1) and qds_period.step_setting(86400.0) == (1, 3)


def test_cases_with_the_same_study_times_share_one_reference_sweep():
    analysis, records, plan, *_ = _scenario()
    references = {}
    request = {"background": [], "assessments": ["n-0", "n-1"]}
    first = _run_n1_case(analysis, plan, request, records, GRID, [], {}, False, references)
    _run_n1_case(analysis, dict(plan, id="C2"), request, records, GRID, [], {}, False, references)
    assert len(analysis.runs) == 1 and first["kind"] == "n-1"
    assert first["summary"] == "n-1 reference: 0 element(s) with a post-fault violation (DC screening, screened)"
    assert first["details"][1].startswith("n-1 result 'read at once': 2 study time(s) assessed (2 calculated, of 23 "
                                          "QDS steps in the period; the others are not calculated)")


def test_a_failed_calculation_or_other_study_times_are_errors_and_settings_are_restored():
    analysis, records, plan, *_ = _scenario(fail=True)
    with pytest.raises(runtime_errors.OutageAssessmentError, match="error code 1"):
        _run_n1_case(analysis, plan, {"background": []}, records, GRID, [], {}, True, {})
    assert analysis.studyTime == [START]

    analysis, records, plan, *_ = _scenario()
    analysis.Execute = lambda: (setattr(analysis, "p_rescnt", Folder([])), 0)[1]
    with pytest.raises(runtime_errors.OutageAssessmentError, match="did not calculate 2 of the 2 study times inside the outage") as raised:
        _run_n1_case(analysis, plan, {"background": []}, records, GRID, [], {}, False, {})
    # The report names the wanted, missing and calculated times, the written period and the settings read back.
    wanted, missing, period, calculated, before, _ = raised.value.details
    assert wanted.startswith("Wanted (QDS steps inside the outage windows): ") and wanted.endswith("(2)")
    assert missing.endswith("(2)") and period.endswith("2 step(s)")
    assert calculated == "Calculated by PowerFactory (cnttime of the sub-results): none (0)"
    assert "calcPeriod = 4" in before and "isPlannedOutages = 0" in before
    assert analysis.startTime == int(START + 10 * H), "restored after the error"


def test_contingencies_set_to_not_analysed_for_a_sweep_are_restored():
    analysis, records, plan, outages, _ = _scenario(grid_b=True)
    excluded = [outage for outage, _elements in n1_contingencies.contingency_equipment(analysis) if outage.loc_name in ("C1", "C2")]
    assert len(excluded) == 2

    n1_sweep.run_n1_sweep(analysis, [START], H, set(), records, excluded, "test")
    assert all(outage.outserv == 0 for outage in outages), "'Not analysed' is restored"


def _kept(analysis, stamp="261023-110000"):
    """Makes `analysis` one an earlier run defined and kept (OA_<stamp>_N1); returns an App whose candidates are
    exactly its lines, so that the n-1 filter asks for the same contingencies and the analysis is used again."""
    analysis.loc_name = "OA_{}_N1".format(stamp)
    return App(list(analysis._lines))


def _run_n1(app, study, qds, request, records, ready, results, logger, clock, store=None):
    """Both n-1 phases as a run does them: calculate (keeping copies where possible), then evaluate."""
    entries = n1_run.calculate_n1(app, study, qds, request, records, ready, logger, clock,
                              store or qds_store.ResultStore("261023-120000"))
    n1_run.evaluate_n1(entries, request, ready, results, logger)
    return entries


def test_run_n1_marks_every_case_when_no_contingency_analysis_exists_and_reports_on_the_qa_page():
    analysis, records, plan, *_ = _scenario()
    results = [{"id": "C1"}]
    qds = Obj("QDS", "ComStatsim", startTime=START, endTime=START + 23 * H, stepSize=1, stepUnit=2)
    clock = {"object": Obj("time", "SetTime", cDate=1, cTime=2), "date": 1, "time": 2}
    request = {"background": [], "assessments": ["n-0", "n-1", "(n-1)'"]}

    _run_n1(App([]), Study([]), qds, request, records, [plan], results, Logger(), clock)
    assert results[0]["n1"]["status"] == "NOT EVALUATED" and "no contingency can be defined" in results[0]["n1"]["reason"]
    # A contingency analysis of the study case is never used, however many contingencies it holds.
    _run_n1(App([]), Study([analysis]), qds, request, records, [plan], results, Logger(), clock)
    assert "no contingency can be defined" in results[0]["n1"]["reason"] and analysis.runs == []

    logger = Logger()
    app = _kept(analysis)
    _run_n1(app, Study([analysis]), qds, request, records, [plan, dict(plan, id="C2")], results + [{"id": "C2"}], logger, clock)
    assert any("Using the contingency analysis 'OA_261023-110000_N1' of an earlier run again" in message
               for _, message in logger.lines)
    assert results[0]["n1"]["summary"].startswith("(n-1)' against n-1: NEW")
    assert len(analysis.runs) == 2, "C2 has the same outages and windows: evaluated once"
    read_back = [message for _, message in logger.lines if "Read back before the calculation" in message]
    assert read_back == ["n-1: Read back before the calculation: 'Planned outages' [isPlannedOutages] = 0; "
                         "planned outages applied: none, the option is off.",
                         "(n-1)': Read back before the calculation: 'Planned outages' [isPlannedOutages] = 1; "
                         "planned outages applied: FS."]

    payload = report_payload.empty_payload()
    report_quality.n1_quality(payload, results)
    row = payload["ScriptedModelQuality"][0]
    assert row["check_id"] == "n1_C1" and row["status"] == "FAIL" and "Caused: NEW L" in row["message"]



class App:
    def __init__(self, objects):
        self._objects = objects

    def GetCalcRelevantObjects(self, pattern):
        return [obj for obj in self._objects if pattern == "*." + obj.GetClassName()]


class NewOutage(Obj):
    def SetObjs(self, elements):
        self.element = elements[0]
        self.GetObject = lambda index: elements[index] if index < len(elements) else None
        return 0


class Creating(Study):
    """A study case without a contingency analysis; CreateObject makes one that can hold ComOutage objects."""

    def CreateObject(self, kind, name):
        assert kind == "ComSimoutage"
        lines = [obj for obj in self._app._objects if obj.GetClassName() == "ElmLne"]
        command = Analysis([], self._planned, lines)
        command.loc_name, command.iEnableTS = name, 0

        def create(kind, name):
            outage = NewOutage(name, kind, outserv=0)
            command._outages.append(outage)
            return outage
        command.CreateObject = create
        self._children.append(command)
        return command


def test_without_a_contingency_analysis_outage_assessment_defines_one_for_the_selected_grids_and_keeps_it():
    grid_a, grid_b = Obj("Grid A", "ElmNet"), Obj("Grid B", "ElmNet")
    line, branch_line = Obj("L1", "ElmLne", cpGrid=grid_a), Obj("L2", "ElmLne", cpGrid=grid_a)
    branch = Obj("Branch", "ElmBranch", cpGrid=grid_a)
    branch_line.GetParent = lambda: branch
    transformer, foreign = Obj("T1", "ElmTr2", cpGrid=grid_a), Obj("T2", "ElmTr2", cpGrid=grid_b)
    others = [Obj("G1", "ElmSym", cpGrid=grid_a), Obj("Load", "ElmLod", cpGrid=grid_a), Obj("Bus", "ElmTerm", cpGrid=grid_a)]
    app = App([line, branch_line, branch, transformer, foreign] + others)

    assert [obj.loc_name for obj in n1_contingencies.contingency_candidates(app, ("Grid A",))] == ["L1", "Branch", "T1", "G1", "Load"]
    assert len(n1_contingencies.contingency_candidates(app, ())) == 6, "generators and loads too, no busbars; the branch replaces its line"

    _, records, plan, _, planned = _scenario()
    study = Creating([])
    study._app, study._planned = app, list(planned)
    # The n-1 grid filter selects the contingencies; the report filter alone would not.
    settings.activate_settings({"contingency_grids": ["Grid A"]})
    results = [{"id": "C1"}]
    logger = Logger()
    qds = Obj("QDS", "ComStatsim", startTime=START, endTime=START + 23 * H, stepSize=1, stepUnit=2)
    clock = {"object": Obj("time", "SetTime", cDate=1, cTime=2), "date": 1, "time": 2}
    _run_n1(app, study, qds, {"background": [], "assessments": ["n-0", "n-1"]}, records, [plan], results, logger, clock)

    created = study._children[0]
    assert created.loc_name.startswith("OA_") and created.loc_name.endswith("_N1") and created.iEnableTS == 1
    assert [outage.loc_name for outage in created._outages] == ["L1", "Branch", "T1", "G1", "Load"], "only Grid A"
    assert results[0]["n1"]["status"] == "EVALUATED"
    assert any("Outage Assessment created" in message and "5 contingencies" in message for _, message in logger.lines)



class Vector(Obj):
    def __init__(self):
        super().__init__("buffer", "IntVec")


class BulkSub(Sub):
    """A sub-result that also answers GetColumnValues; code-3 cells come back as 0, as PowerFactory might."""

    def GetColumnValues(self, vector, column):
        vector.V = [self._cells.get((row, column), (1, 0.0))[1] if self._cells.get((row, column), (1,))[0] == 0 else 0.0
                    for row in range(len(self._outages))]
        return 0


def test_n1_columns_keep_sparse_zeros_apart_from_measured_values(monkeypatch):
    monkeypatch.setattr(pf_columns, "COLUMN_BUFFER", Vector())
    oa_state.RUN_STATS = runtime_stats.RunStats()
    loading = BulkSub(START, [C1, C2], COLUMNS, {(0, 0): (0, 95.0), (1, 0): (3, 0.0)})
    assert list(n1_results._n1_column(loading, 0, 2)) == [95.0, sweep_values.UNRECORDED], "code 3 is not a measured 0 %"
    assert oa_state.RUN_STATS.counts == {"columns_bulk": 1, "values_cellwise": 1}

    dense = BulkSub(START, [C1, C2], COLUMNS, {(0, 0): (0, 95.0), (1, 0): (0, 92.0)})
    assert list(n1_results._n1_column(dense, 0, 2)) == [95.0, 92.0]
    assert oa_state.RUN_STATS.counts['columns_bulk'] == 2

    voltage = BulkSub(START, [C1, C2], COLUMNS, {(0, 2): (0, 0.99), (1, 2): (3, 0.0)})
    assert list(n1_results._n1_column(voltage, 2, 2)) == [0.99, sweep_values.UNRECORDED], "code 3 is read cell by cell, never a 0 p.u. value"
    assert oa_state.RUN_STATS.counts["values_cellwise"] == 2, "only the doubtful cells"

    unwritten = BulkSub(START, [C1, C2], COLUMNS, {(0, 0): (0, 95.0), (1, 0): (3, 1e35)})
    assert list(n1_results._n1_column(unwritten, 0, 2)) == [95.0, sweep_values.UNRECORDED], "1e35 marks a cell without a value"
    assert oa_state.RUN_STATS.counts["values_cellwise"] == 3



class Keeping(Study):
    """A study case whose AddCopy keeps a copy of an n-1 result object, as PowerFactory should."""

    def AddCopy(self, obj):
        copy = Folder(list(obj._subs))
        self._children.append(copy)
        return copy


def test_n1_results_are_kept_as_copies_and_evaluated_from_them_also_later_without_a_calculation():
    analysis, records, plan, *_ = _scenario(grid_b=True)
    study = Keeping([analysis])
    qds = Obj("QDS", "ComStatsim", startTime=START, endTime=START + 23 * H, stepSize=1, stepUnit=2)
    clock = {"object": Obj("time", "SetTime", cDate=1, cTime=2), "date": 1, "time": 2}
    request = {"background": [], "assessments": ["n-0", "n-1", "(n-1)'"]}
    results = [{"id": "C1"}]

    entries = _run_n1(_kept(analysis), study, qds, request, records, [plan], results, Logger(), clock)

    kept = [child for child in study._children if child.GetClassName() == "ElmRes"]
    assert [child.loc_name for child in kept] == ["OA_261023-120000_C1_N1", "OA_261023-120000_C1_N1P"]
    assert entries["C1"]["reference"]["kept"] is kept[0], "phase 2 reads the kept copy, not the contingency analysis"
    assert "recording 80,0.95,1.05" in kept[0].desc[0] and "fingerprint f1" in kept[0].desc[0]
    first = results[0]["n1"]["summary"]
    assert first.startswith("(n-1)' against n-1: NEW")

    # Later: the same kept copies are evaluated again, PowerFactory calculates nothing.
    calls = len(analysis.runs)
    settings.activate_settings({"run_reference": False})
    try:
        runs, n1 = app_kept_runs.kept_runs(study, "261023-120000", request, [plan], Logger())
    finally:
        settings.reset_settings()
    again = [{"id": "C1"}]
    n1_run.evaluate_n1(n1, request, [plan], again, Logger())
    assert again[0]["n1"]["summary"] == first and len(analysis.runs) == calls
    assert runs[0]["failed"].startswith("the run 261023-120000 kept no result object"), "no QDS object in this study"
    assert kept[0].desc[0].endswith("n-1 filter: grids every grid")

    # Re-evaluated with a grid selection set afterwards: only L3 lies in Grid B, C1 and C2 are left out.
    settings.activate_settings({"run_reference": False, "contingency_grids": ["Grid B"]})
    try:
        _, n1 = app_kept_runs.kept_runs(study, "261023-120000", request, [plan], Logger())
        narrowed = [{"id": "C1"}]
        logger = Logger()
        n1_run.evaluate_n1(n1, request, [plan], narrowed, logger)
    finally:
        settings.reset_settings()
    assert len(analysis.runs) == calls
    notes = [message for _, message in logger.lines]
    assert any(message.startswith("Kept n-1 result calculated with the grids every grid; now: the n-1 filter: grids "
                                  "Grid B.") for message in notes)
    assert any("Left out of the evaluation by the current n-1 filters: 2 contingencies (C1, C2)" in message
               for message in notes)
    assert narrowed[0]["n1"]["summary"] != first


class EmptyAnalysis(Obj):
    """The contingency analysis PowerFactory creates in the study case when its dialog is opened: no contingency."""

    def __init__(self):
        super().__init__("Contingency Analysis", "ComSimoutage")
        self.runs = []

    def GetContents(self, pattern="*"):
        return []

    def Execute(self):
        self.runs.append("executed")
        return 0


def test_the_study_cases_own_contingency_analysis_is_never_used_every_line_of_the_grid_gets_a_contingency():
    # Seen in a PowerFactory log: "with contingency analysis 'Contingency Analysis': 0 contingencies" - PowerFactory then
    # warned "Could not find contingency cases". Now Outage Assessment defines one contingency per line of the grid.
    grid_a, grid_b = Obj("Grid A", "ElmNet"), Obj("Grid B", "ElmNet")
    lines = [Obj("L{}".format(number), "ElmLne", cpGrid=grid_a) for number in (1, 2, 3)]
    app = App(lines + [Obj("L9", "ElmLne", cpGrid=grid_b)])
    _, records, plan, _, planned = _scenario()
    empty = EmptyAnalysis()
    study = Creating([empty])
    study._app, study._planned = app, list(planned)
    qds = Obj("QDS", "ComStatsim", startTime=START, endTime=START + 23 * H, stepSize=1, stepUnit=2)
    clock = {"object": Obj("time", "SetTime", cDate=1, cTime=2), "date": 1, "time": 2}
    request = {"background": [], "assessments": ["n-0", "n-1"]}
    settings.activate_settings({"contingency_grids": ["Grid A"], "n1_method": "full"})
    try:
        logger = Logger()
        _run_n1(app, study, qds, request, records, [plan], [{"id": "C1"}], logger, clock)
        created = study._children[1]
        assert empty.runs == [], "PowerFactory's own analysis is not executed"
        assert [outage.loc_name for outage in created._outages] == ["L1", "L2", "L3"], "every line of Grid A, none of B"
        assert any("created '{}' with 3 contingencies".format(created.loc_name) in message
                   and "'Contingency Analysis' of the study case is not used" in message for _, message in logger.lines)

        # The next run with the same n-1 filter uses the kept analysis again instead of defining another one.
        logger = Logger()
        _run_n1(app, study, qds, request, records, [plan], [{"id": "C1"}], logger, clock)
        assert len(study._children) == 2 and any("of an earlier run again" in message for _, message in logger.lines)

        # Another grid asks for other contingencies: a new analysis, again only with those.
        settings.activate_settings({"contingency_grids": ["Grid B"], "n1_method": "full"})
        _run_n1(app, study, qds, request, records, [plan], [{"id": "C1"}], Logger(), clock)
        assert [outage.loc_name for outage in study._children[2]._outages] == ["L9"]
    finally:
        settings.reset_settings()


def test_the_case_manager_previews_the_contingencies_outage_assessment_defines():
    grid_a, grid_b = Obj("Grid A", "ElmNet"), Obj("Grid B", "ElmNet")
    app = App([Obj("L1", "ElmLne", cpGrid=grid_a), Obj("L2", "ElmLne", cpGrid=grid_a), Obj("T1", "ElmTr2", cpGrid=grid_b)])
    info = n1_contingencies.defined_contingencies(app)
    assert [item["name"] for item in info["contingencies"]] == ["L1", "L2", "T1"]
    assert planning_scope.contingency_scope_text(info, ("Grid A",)).startswith("2 contingencies in scope (Grid A), 2 of 3 in the network")


def test_the_contract_seven_tables_of_one_case_come_from_the_reporting_core():
    analysis, records, plan, *_ = _scenario()
    request = {"background": [], "assessments": ["n-0", "n-1", "(n-1)'"]}
    equipment = n1_contingencies.contingency_equipment(analysis)
    elements_of = {pf_objects.object_key(o): {pf_objects.object_key(e) for e in els} for o, els in equipment}
    entry = _run_n1_case(analysis, plan, request, records, GRID, [], elements_of, True, {})
    results = [{"id": "REF", "name": "Reference", "status": core_cases.CONVERGED},
               {"id": "C1", "name": "Case 1", "status": core_cases.CONVERGED, "n1": entry},
               {"id": "C2", "name": "Case 2", "status": core_cases.CONVERGED, "n1": {"status": "NOT EVALUATED", "reason": "no window"}}]
    payload, notes = report_payload.empty_payload(), {}
    view = report_elements._element_view(results)
    report_elements._critical_elements(payload, results, view, notes)
    report_findings._contingency_register(payload, results)
    report_findings._contingency_events(payload, results, notes)
    report_findings._episodes(payload, results)
    report_findings._quality_register(payload, results)
    report_registers._time_criticality(payload, results, notes)

    # L1 and L3 become overloaded under C1 and C3 at both study times (NEW); L2 is switched off by the case.
    events = entry["statistics"]["events"]
    assert (events["NEW"], events["WORSENED"], events["IMPROVED"], events["RESOLVED"]) == (8, 0, 0, 0)
    critical = payload["ScriptedCriticalLines"]
    assert [(row["element_name"], row["ref_text"], row["case_a_text"], row["violation"]) for row in critical] == [
        ("L1", "90.0 % (max 100 %)", "110.0 %\nN 4", 1), ("L3", "90.0 % (max 100 %)", "110.0 %\nN 4", 1)]
    assert notes["line"] == (2, 2) and "2 of 2 lines" in report_payload.critical_note(notes)
    l1 = next(key for key, name in entry["statistics"]["meta"]["elements"].items() if name == "L1")
    counts = core_statistics.element_counters(entry["statistics"], l1, "loading")
    assert counts["NEW"] == 4 and counts["NOT_APPLICABLE"] == 2 and counts["OK"] == 0
    register = {row["contingency_name"]: row for row in payload["ScriptedContingencyRegister"]}
    assert register["C1"]["new_events"] == 4 and register["C2"]["not_applicable_times"] == 2
    assert payload["ScriptedContingencyRanking"] == [{"rank": 1, "contingency_name": "C1", "finding_count": 4},
                                                     {"rank": 2, "contingency_name": "C3", "finding_count": 4}]
    events = payload["ScriptedContingencyEvents"]
    assert len(events) == 8 and {row["status"] for row in events} == {"NEW"}
    assert sorted(row["main_rank"] for row in events) == list(range(1, 9))
    assert events[0]["reference_text"] == "90.0 %" and events[0]["scenario_text"] == "110.0 %"
    assert events[0]["change_text"] == "+20.0 pp" and events[0]["limit_text"] == "max 100 %"
    assert notes["events"] == (8, 8)
    episodes = payload["ScriptedContingencyEpisodes"]
    assert len(episodes) == 4 and {row["points"] for row in episodes} == {2}
    quality = payload["ScriptedQualityRegister"]
    assert [(row["case_name"], row["status"], row["contingency_name"]) for row in quality] == [
        ("Case 1", "NOT-APPLICABLE", "C2"), ("Case 2", "NOT-EVALUATED", "every contingency")]
    # Not applicable at both study times, for every monitored element and criterion; equals the NOT_APPLICABLE count.
    assert quality[0]["cells"] == entry["statistics"]["coverage"]["cells_quality"]["NOT_APPLICABLE"] > 0
    assert quality[0]["time_text"].endswith("(2 study times)") and quality[0]["violation"] == 0
    times = payload["ScriptedTimeCriticality"]
    assert [(row["value_ref"], row["value_a"]) for row in times] == [(0.0, 2.0), (0.0, 2.0)]
    assert [row["case_a_text"] for row in payload["ScriptedTimeMatrix"]] == ["E 2 · C 2", "E 2 · C 2"]
    flag, text = report_payload.n1_meta_text(results)
    assert flag == "1" and text.startswith("Contingency analysis with one contingency per branch element, generator and load of the n-1 grids, at the "
                                    "QDS steps")
    assert report_payload.n1_meta_text(results[:1])[0] == "0"


def test_block_tables_publish_every_row_in_every_block():
    # Tables and calculated results are never cut.
    payload = report_payload.empty_payload()
    columns = [("C{}".format(n), "Case {}".format(n)) for n in range(1, 5)]
    entries = [("E{}".format(n), "-", {}, 0) for n in range(1, 7000)]
    report_elements._block_rows(payload, "ScriptedCriticalLines", columns, entries, 3)

    rows = payload["ScriptedCriticalLines"]
    assert len(rows) == 2 * len(entries) and {row["block"] for row in rows} == {1, 2}
    assert not payload["ScriptedModelQuality"]
    assert not package_defines("MAX_TABLE_ROWS") and not package_defines("_fair_cut")


def test_the_base_case_row_and_an_empty_repeated_row_are_skipped():
    cells = {(0, 0): (0, 40.0), (1, 0): (0, 95.0), (2, 0): (0, 92.0), (3, 0): (3, 1e35)}
    sub = Sub(START, [None, C1, C2, C2], COLUMNS, cells)
    found = n1_results.read_n1_results(Folder([sub]), in_scope=lambda _obj: True)
    values = {key[0]: value for key, value in found["times"][START].items() if key[1] == pf_objects.object_key(LINE_A)}
    assert found["present"][START] == {pf_objects.object_key(C1), pf_objects.object_key(C2)}
    assert values == {pf_objects.object_key(C1): 95.0, pf_objects.object_key(C2): 92.0}


def test_a_repeated_row_with_values_is_still_refused():
    sub = Sub(START, [C1, C1], COLUMNS, {(0, 0): (0, 95.0), (1, 0): (0, 92.0)})
    with pytest.raises(runtime_errors.OutageAssessmentError, match="duplicate contingency row"):
        n1_results.read_n1_results(Folder([sub]), in_scope=lambda _obj: True)


def test_base_case_and_trailing_row_are_skipped_when_every_value_is_inside_the_limits():
    empty = {(row, column): (3, 1e35) for row in range(4) for column in range(len(COLUMNS))}
    found = n1_results.read_n1_results(Folder([Sub(START, [None, C1, C2, C2], COLUMNS, empty)]), in_scope=lambda _obj: True)
    assert found["present"][START] == {pf_objects.object_key(C1), pf_objects.object_key(C2)}


class _Item:
    def __init__(self, name, kind, terminals=()):
        self.loc_name, self.kind, self.on_off = name, kind, 1
        for attribute, terminal in zip(("bus1", "bus2"), terminals):
            cubicle = type("Cubicle", (), {"cterm": terminal, "obj_id": self})()
            setattr(self, attribute, cubicle)
            terminal.cubicles.append(cubicle)

    def GetClassName(self):
        return self.kind

    def GetFullName(self):
        return self.loc_name


class _Terminal(_Item):
    def __init__(self, name):
        super().__init__(name, "ElmTerm")
        self.cubicles = []

    def GetContents(self, *args):
        return self.cubicles


def test_equipment_at_the_dead_end_of_a_switched_off_line_is_cut_off():
    station, line_end, other = _Terminal("station"), _Terminal("line end"), _Terminal("other")
    _Item("Grid", "ElmXnet", (station,))
    line = _Item("L1", "ElmLne", (station, line_end))
    remaining = _Item("L2", "ElmLne", (station, other))
    compensation = _Item("LneComp_L1", "ElmShnt", (line_end,))
    bus_reactor = _Item("Reactor", "ElmShnt", (station,))
    load_behind_coupler = _Item("Load", "ElmLod", (line_end,))
    equipment = [(element, [element]) for element in (line, remaining, compensation, bus_reactor, load_behind_coupler)]

    cut = n1_contingencies.cut_off_contingencies(equipment, {pf_objects.object_key(line)})
    assert sorted(cut.values()) == ["LneComp_L1", "Load"]
    assert n1_contingencies.cut_off_contingencies(equipment, set()) == {}

    coupler = _Item("Coupler", "ElmCoup", (line_end, station))
    assert n1_contingencies.cut_off_contingencies(equipment, {pf_objects.object_key(line)}) == {}, "fed through the closed coupler"
    coupler.on_off = 0
    assert len(n1_contingencies.cut_off_contingencies(equipment, {pf_objects.object_key(line)})) == 2


def test_a_contingency_that_did_not_converge_is_not_read_as_inside_the_limits():
    class Sub:
        """Rows: a converged contingency and one that did not converge; neither has a recorded loading."""
        cnttime = 100.0
        line = type("Line", (), {"loc_name": "L1", "GetClassName": lambda self: "ElmLne",
                                 "GetFullName": lambda self: "L1"})()
        outages = [type("Outage", (), {"loc_name": name, "GetFullName": lambda self: self.loc_name})()
                   for name in ("C ok", "C failed")]
        flags = (0, 1)

        def Load(self):
            pass

        Release = Load

        def GetNumberOfColumns(self):
            return 2

        def GetNumberOfRows(self):
            return 2

        def GetObject(self, column):
            return self.line if column == 0 else None

        def GetVariable(self, column):
            return ("c:loading", "b:inoconv")[column]

        def GetObjectValue(self, row):
            return 0, self.outages[row]

        def GetValue(self, row, column):
            return (3, 0.0) if column == 0 else (0, self.flags[row])

    meta = {"elements": {}, "contingencies": {}, "categories": {}, "nominal_kv": {}, "grids": {}}
    _present, values, absent = n1_results._read_n1_sub(Sub(), {"c:loading": "loading"}, lambda obj: True, meta, {})

    assert values == {("C ok", "L1", "loading"): None}
    assert absent == {("C failed", "L1", "loading")}
    assert meta["nonconverged"] == {100.0: {"C failed"}}


# --- screening methods P and E ----------------------------------------------------------------
def _selected(keys):
    """A flow estimate that selects every study time, with the contingencies `keys`."""
    def screen(method, times, sides, plan):
        return n1_screening.Selection({moment: set(keys) for moment in times}, [])
    return screen


def _screened_case(screen, method):
    analysis, records, plan, outages, _ = _scenario()
    settings.activate_settings({"n1_method": method})
    messages = []
    entry = n1_calculate.calculate_n1_case(analysis, plan, {"background": [], "assessments": ["n-1", "(n-1)'"]}, records, GRID, [],
                                 True, {}, notify=messages.append, screen=screen)
    return analysis, plan, outages, entry, messages


def test_a_screened_contingency_has_no_result_and_is_not_a_failure():
    selected = {}

    def screen(method, times, sides, plan):
        assert sides == [set(), {"fs"}]
        first = pf_objects.object_key(analysis_outages[0])
        selected.update({moment: {first} for moment in times})
        return n1_screening.Selection(selected, [])

    analysis, records, plan, analysis_outages, _ = _scenario()
    settings.activate_settings({"n1_method": "E"})
    entry = n1_calculate.calculate_n1_case(analysis, plan, {"background": [], "assessments": ["n-1", "(n-1)'"]}, records, GRID, [],
                                 True, {}, screen=screen)
    result = n1_evaluate.evaluate_n1_case(entry, plan, {})

    assert entry["method"] == "E"
    assert all(outage.outserv == 0 for outage in analysis_outages), "'Not analysed' is restored"
    assert "FAILED" not in result["comparison"]["counts"]
    assert "(Flow estimate, screened)" in result["summary"]
    assert result["details"][0].startswith("Method Flow estimate: per topology only the study time")


def test_full_ac_does_not_screen():
    def screen(*_arguments):
        raise AssertionError("full AC must not screen")

    _analysis, _plan, _outages, entry, _messages = _screened_case(screen, "full")
    assert entry["method"] == "full"


def test_a_failing_screening_falls_back_to_full_ac_and_says_so():
    def screen(*_arguments):
        raise RuntimeError("no result")

    analysis, _plan, _outages, entry, messages = _screened_case(screen, "E")
    assert entry["method"] == "full" and analysis.runs
    assert any(message.startswith("WARNING: Flow estimate of") for message in messages)


@pytest.mark.parametrize("method", ["P", "E", "T", "full"])
def test_a_run_uses_the_chosen_method_and_calls_its_screening_with_fitting_arguments(monkeypatch, method):
    analysis, records, plan, _, planned = _scenario()
    study = Creating([])
    study._app, study._planned = App(analysis._lines), list(planned)
    called = []

    def fake(key, real):
        def screen(*arguments):
            inspect.signature(real).bind(*arguments)  # the run passes what the real screening takes
            called.append(key)
            times = arguments[4]
            return n1_screening.Selection({moment: set() for moment in times[:1]},
                                          [{"side": 0, "moments": list(times), "ranking": times[:1], "chosen": times[:1]}])
        return screen

    monkeypatch.setattr(n1_screening, "screen_n1_e", fake("E", n1_screening.screen_n1_e))
    estimate_time_series = n1_time_series.estimate_time_series

    def series(*arguments):
        inspect.signature(estimate_time_series).bind(*arguments)
        called.append("T")
        return {"levels": ["n-1"], "study_times": 1, "evaluated_times": 1, "unusable_times": 0, "topologies": [1],
                "outages": 0, "not_estimated": [], "times_over": [0], "elements": []}

    monkeypatch.setattr(n1_time_series, "estimate_time_series", series)
    qds = Obj("QDS", "ComStatsim", startTime=START, endTime=START + 23 * H, stepSize=1, stepUnit=2)
    clock = {"object": Obj("time", "SetTime", cDate=1, cTime=2), "date": 1, "time": 2}
    settings.activate_settings({"n1_method": method})
    try:
        entries = _run_n1(study._app, study, qds, {"background": [], "assessments": ["n-0", "n-1"]}, records, [plan],
                          [{"id": "C1"}], Logger(), clock)
    finally:
        settings.reset_settings()

    assert called == ([method] if method in ("E", "T") else []), "DC screening runs inside the contingency analysis itself"
    assert entries["C1"]["method"] == method
    assert [item["level"] for item in entries["C1"].get("estimate_trace") or ()] == (["n-1"] if method == "E" else [])


def test_dc_screening_is_the_default_and_every_method_can_be_chosen_and_stays():
    assert settings.default_settings()["n1_method"] == "P"
    assert [value for value, _label in oa_config.N1_METHOD_CHOICES] == ["P", "E", "T", "full"]
    assert settings.clean_overrides({"n1_method": "P"}) == {}
    for method in ("E", "T", "full"):
        assert settings.validate_settings({"n1_method": method}) == []
        assert settings.clean_overrides({"n1_method": method}) == {"n1_method": method}


def _native(critical=None, **attributes):
    """A case calculated with 'DC screening'; `critical(name, outages active)` is what PowerFactory picks."""
    analysis, records, plan, outages, _ = _scenario()
    analysis.critical = critical
    analysis.__dict__.update(attributes)
    messages = []
    oa_state.reset_run_context()
    settings.activate_settings({"n1_method": "P"})
    try:
        entry = n1_calculate.calculate_n1_case(analysis, plan, {"background": [], "assessments": ["n-1", "(n-1)'"]}, records, GRID,
                                     [], True, {}, notify=messages.append)
        result = n1_evaluate.evaluate_n1_case(entry, plan, {pf_objects.object_key(o): {pf_objects.object_key(o.element)} for o in outages})
    finally:
        settings.reset_settings()
    return analysis, entry, result, messages


def test_dc_screening_is_powerfactorys_own_and_its_settings_are_put_back():
    analysis, entry, result, _messages = _native(maxLoad=50.0, maxLoadAbs=60.0 + 40.0, stepLoad=1.0)
    assert analysis.methods == [3, 3] and entry["method"] == "P"
    assert analysis.screen_seen == [(0, 80.0, 100.0, 5.0)] * 2
    assert (analysis.iopt_Linear, analysis.maxLoad, analysis.maxLoadAbs, analysis.stepLoad) == (0, 50.0, 100.0, 1.0)
    assert "(DC screening, screened)" in result["summary"] and "FAILED" not in result["comparison"]["counts"]


@pytest.mark.parametrize("critical", [lambda name, active: name == "C1" or active,
                                      lambda name, active: name == "C1" or not active])
def test_a_contingency_screened_out_on_one_side_only_is_calculated_there_in_full_ac(critical):
    analysis, entry, result, _messages = _native(critical)
    # Both sides screened, then exactly one full AC run on the side that lacks C3.
    assert analysis.methods == [3, 3, 0]
    assert result["comparison"]["counts"]["NEW"] == 8, "C1 and C3 are compared on both sides"
    assert "FAILED" not in result["comparison"]["counts"]
    assert all(outage.outserv == 0 for outage in analysis._outages)


def test_dc_screening_raises_its_absolute_limit_above_a_highly_loaded_base_case():
    analysis, entry, _result, messages = _native(dc_base=101.9)
    assert analysis.methods == [3, 3, 3], "the first run fails, the second side starts with the raised limit"
    assert [seen[2] for seen in analysis.screen_seen] == [100.0, 103.0, 103.0]
    assert analysis.maxLoadAbs == 100.0
    assert any("101.9 %" in message and "103 %" in message for message in messages)


def test_dc_screening_that_finds_nothing_critical_still_gives_a_result():
    analysis, _entry, result, _messages = _native(lambda name, active: False)
    assert analysis.methods == [3, 3] and result["status"] == "EVALUATED"
    assert result["comparison"]["counts"] == {}


def test_a_screening_powerfactory_refuses_is_calculated_in_full_ac_and_says_so():
    analysis, _entry, result, messages = _native(screening_broken=True)
    assert analysis.methods == [3, 0, 3, 0] and result["comparison"]["counts"]["NEW"] == 8
    assert any(message.startswith("WARNING: the screening of") for message in messages)


def test_the_repetition_of_a_screened_run_is_full_ac():
    plain, records, plan, outages, planned = _scenario()
    analysis = Stubborn(outages, list(planned), plain._lines)
    oa_state.reset_run_context()
    settings.activate_settings({"n1_method": "P"})
    try:
        n1_calculate.calculate_n1_case(analysis, plan, {"background": [], "assessments": ["n-1", "(n-1)'"]}, records, GRID, [],
                             True, {})
    finally:
        settings.reset_settings()
    assert analysis.methods == [3, 0, 3, 0]


def test_the_added_runs_of_a_screening_are_kept_and_evaluated_again_later():
    analysis, records, plan, *_ = _scenario()
    analysis.critical = lambda name, active: name == "C1" or active
    study = Keeping([analysis])
    qds = Obj("QDS", "ComStatsim", startTime=START, endTime=START + 23 * H, stepSize=1, stepUnit=2)
    clock = {"object": Obj("time", "SetTime", cDate=1, cTime=2), "date": 1, "time": 2}
    request = {"background": [], "assessments": ["n-0", "n-1", "(n-1)'"]}
    results = [{"id": "C1"}]
    settings.activate_settings({"n1_method": "P"})
    try:
        _run_n1(_kept(analysis), study, qds, request, records, [plan], results, Logger(), clock)
        kept = [child.loc_name for child in study._children if child.GetClassName() == "ElmRes"]
        settings.activate_settings({"run_reference": False, "n1_method": "P"})
        _runs, n1 = app_kept_runs.kept_runs(study, "261023-120000", request, [plan], Logger())
        again = [{"id": "C1"}]
        n1_run.evaluate_n1(n1, request, [plan], again, Logger())
    finally:
        settings.reset_settings()
    assert kept == ["OA_261023-120000_C1_N1", "OA_261023-120000_C1_N1P", "OA_261023-120000_C1_N1A"]
    assert again[0]["n1"]["summary"] == results[0]["n1"]["summary"]
    assert "NEW 8" in again[0]["n1"]["summary"]


# --- n-1 only where (n-1)' is critical --------------------------------------------------------
def _only(loading=None, method="full", only=True, assessments=("n-1", "(n-1)'"), analysis=None, **attributes):
    """A case calculated with the option; `loading(name, outages active)` gives each contingency its own loading."""
    plain, records, plan, outages, planned = _scenario()
    if analysis is None:
        analysis = plain
    else:
        analysis = analysis(outages, list(planned), plain._lines)
    analysis.loading = loading
    analysis.__dict__.update(attributes)
    messages = []
    oa_state.reset_run_context()
    settings.activate_settings({"n1_method": method, "n1_only_critical": only})
    try:
        entry = n1_calculate.calculate_n1_case(analysis, plan, {"background": [], "assessments": list(assessments)}, records, GRID,
                                     [], "(n-1)'" in assessments, {}, notify=messages.append)
        result = n1_evaluate.evaluate_n1_case(entry, plan, {pf_objects.object_key(o): {pf_objects.object_key(o.element)} for o in outages})
    finally:
        settings.reset_settings()
    return analysis, entry, result, messages


def _c1_critical(name, active):
    """n-1 is below the limit everywhere; with the planned outages only C1 goes beyond it."""
    return 110.0 if name == "C1" and active else 90.0


ONLY_NOTE = "n-1 only where (n-1)' is critical"


def test_n1_for_every_contingency_is_the_default():
    assert settings.default_settings()["n1_only_critical"] is False
    analysis, entry, result, _messages = _only(_c1_critical, only=False)
    assert analysis.analysed == [("C1", "C2", "C3")] * 2 and [planned for planned, _ in analysis.runs] == [0, 1]
    assert ONLY_NOTE not in result["summary"] and result["statistics"]["coverage"]["pairs_examined"] == 4


def test_with_the_option_n1_is_calculated_only_for_what_n1_prime_makes_critical():
    analysis, entry, result, messages = _only(_c1_critical)
    assert [planned for planned, _ in analysis.runs] == [1, 0], "(n-1)' first"
    assert analysis.analysed == [("C1", "C2", "C3"), ("C1",)]
    assert all(outage.outserv == 0 for outage in analysis._outages), "'Not analysed' is restored"
    counts = result["comparison"]["counts"]
    assert counts["NEW"] == 4 and "FAILED" not in counts and "NOT_EVALUATED" not in counts
    coverage = result["statistics"]["coverage"]
    assert (coverage["pairs_examined"], coverage["pairs_failed"], coverage["pairs_missing_time"],
            coverage["pairs_not_applicable"]) == (2, 0, 0, 0), "C3 and the cut-off C2 are left out, not failed"
    assert result["statistics"]["events"]["FAILED"] == 0
    assert result["summary"].endswith("({})".format(ONLY_NOTE))
    assert any(ONLY_NOTE in detail for detail in result["details"])
    assert any("is critical for 1 of 3 contingencies" in message for message in messages)
    assert [state for level, _moment, _count, state in result["hours"] if level == "n-1"] == ["part", "part"]


def test_the_option_finds_the_same_violations_as_n1_for_everything():
    def loading(name, active):
        return {"C1": (90.0, 110.0), "C2": (95.0, 95.0), "C3": (105.0, 115.0)}[name][active]

    findings = []
    for only in (False, True):
        _analysis, _entry, result, _messages = _only(loading, only=only)
        events = result["statistics"]["events"]
        findings.append({status: events[status] for status in ("NEW", "WORSENED", "PRE_EXISTING", "IMPROVED")})
    assert findings[0] == findings[1] and findings[0]["NEW"] and findings[0]["WORSENED"]


def test_a_contingency_that_does_not_converge_in_n1_prime_gets_its_n1():
    analysis, _entry, _result, _messages = _only(lambda name, active: 90.0, analysis=lambda *parts: Stubborn(
        *parts, hopeless=True))
    assert analysis.analysed[-1] == ("C1",) and analysis.runs[-1][0] == 0


def test_nothing_critical_in_n1_prime_leaves_one_contingency_for_the_sweep():
    analysis, _entry, result, messages = _only(lambda name, active: 90.0)
    assert [len(names) for names in analysis.analysed] == [3, 1]
    assert result["status"] == "EVALUATED" and "FAILED" not in result["comparison"]["counts"]
    assert result["statistics"]["events"]["FAILED"] == 0
    assert any("selected no contingency" in message or "is critical for no contingency" in message
               for message in messages)


def test_recording_limits_that_prove_nothing_keep_n1_for_every_contingency():
    analysis, _entry, _result, messages = _only(_c1_critical, loadmax=110.0)
    assert analysis.analysed == [("C1", "C2", "C3")] * 2
    assert any("recording limits" in message for message in messages)


def test_the_option_screens_n1_prime_only_and_calculates_n1_in_full_ac():
    analysis, entry, result, _messages = _only(_c1_critical, method="P",
                                               critical=lambda name, active: name == "C1" or not active)
    assert analysis.methods == [3, 0] and entry["method"] == "P"
    assert analysis.analysed[-1] == ("C1",)
    assert result["comparison"]["counts"]["NEW"] == 4 and "FAILED" not in result["comparison"]["counts"]


def test_without_n1_prime_the_option_does_nothing():
    analysis, _entry, result, _messages = _only(_c1_critical, assessments=("n-1",))
    assert analysis.analysed == [("C1", "C2", "C3")] and ONLY_NOTE not in result["summary"]


def test_a_run_with_the_option_is_evaluated_the_same_again_later_and_says_what_is_missing():
    analysis, records, plan, *_ = _scenario()
    analysis.loading = lambda name, active: {"C1": (90.0, 110.0), "C2": (90.0, 90.0), "C3": (90.0, 97.0)}[name][active]
    study = Keeping([analysis])
    qds = Obj("QDS", "ComStatsim", startTime=START, endTime=START + 23 * H, stepSize=1, stepUnit=2)
    clock = {"object": Obj("time", "SetTime", cDate=1, cTime=2), "date": 1, "time": 2}
    request = {"background": [], "assessments": ["n-0", "n-1", "(n-1)'"]}
    results = [{"id": "C1"}]
    settings.activate_settings({"n1_method": "full", "n1_only_critical": True})
    try:
        _run_n1(_kept(analysis), study, qds, request, records, [plan], results, Logger(), clock)
        # Re-evaluated with the option off: the kept n-1 is still the partial one.
        settings.activate_settings({"run_reference": False})
        _runs, n1 = app_kept_runs.kept_runs(study, "261023-120000", request, [plan], Logger())
        again = [{"id": "C1"}]
        n1_run.evaluate_n1(n1, request, [plan], again, Logger())
        # A tighter limit makes C3 critical in (n-1)', and its n-1 was never calculated.
        settings.activate_settings({"run_reference": False, "n1_limit_mode": "global", "n1_limit_global": 95.0})
        _runs, n1 = app_kept_runs.kept_runs(study, "261023-120000", request, [plan], Logger())
        tighter = [{"id": "C1"}]
        n1_run.evaluate_n1(n1, request, [plan], tighter, Logger())
    finally:
        settings.reset_settings()
    assert again[0]["n1"]["summary"] == results[0]["n1"]["summary"] and ONLY_NOTE in again[0]["n1"]["summary"]
    assert again[0]["n1"]["statistics"]["events"]["FAILED"] == 0
    found = tighter[0]["n1"]
    assert found["statistics"]["events"]["FAILED"] == 0 and found["statistics"]["events"]["NOT_EVALUATED"]
    assert any("have no n-1 result" in detail for detail in found["details"])


def test_the_report_says_that_n1_covers_only_what_n1_prime_made_critical():
    _analysis, _entry, result, _messages = _only(_c1_critical)
    results = [{"id": "REF", "name": "Reference", "status": core_cases.CONVERGED},
               {"id": "C1", "name": "Case 1", "status": core_cases.CONVERGED, "n1": result, "planning": True}]
    payload = report_payload.empty_payload()
    report_summary._n1_tables(payload, results)
    assert ONLY_NOTE in payload["ScriptedNminusSummary"][0]["basis_text"]
    assert ONLY_NOTE in report_payload.n1_meta_text(results)[1]

    report_statistics._case_statistics(payload, [dict(results[1], status="FAILED", message="no QDS")], {"run_id": "r"})
    reference_row = next(row for row in payload["ScriptedCaseStatistics"] if row["level"] == "n-1")
    assert ONLY_NOTE in str(reference_row)


# --- (n-1)' without n-1 ----------------------------------------------------------------------
ALONE = "(n-1)' only"


def _alone(method="full", loading=_c1_critical):
    return _only(loading, method=method, only=False, assessments=("(n-1)'",))


@pytest.mark.parametrize("method", ["full", "P"])
def test_n1_prime_without_n1_calculates_only_the_scenario_and_compares_with_nothing(method):
    analysis, entry, result, _messages = _alone(method)
    assert [planned for planned, _ in analysis.runs] == [1], "no run without the planned outages"
    assert entry["reference"] is None and entry["kind"] == result["kind"] == ALONE
    counts = result["comparison"]["counts"]
    assert counts["PRE_EXISTING"] and not set(counts) & {"NEW", "WORSENED", "FAILED", "NOT_EVALUATED"}
    assert result["summary"].startswith("(n-1)' without n-1: ") and "1 element(s)" not in result["summary"]
    assert "element(s) with a post-fault violation" in result["summary"]
    assert result["statistics"]["level"] == ALONE and result["reference_statistics"] is None
    assert result["statistics"]["events"]["FAILED"] == 0, "the outage that the case switches off is not applicable"
    assert [kind for kind, _ in result["result_objects"]] == ["(n-1)'"]
    assert {row[0] for row in result["hours"]} == {"(n-1)'"}


def test_the_only_critical_option_needs_n1_and_does_nothing_without_it():
    analysis, _entry, result, _messages = _only(_c1_critical, assessments=("(n-1)'",))
    assert analysis.analysed == [("C1", "C2", "C3")] and ONLY_NOTE not in result["summary"]


def _alone_payload():
    _analysis, _entry, result, _messages = _alone()
    results = [{"id": "C1", "name": "Case 1", "status": "FAILED", "message": "no QDS", "n1": result, "planning": True}]
    payload = report_payload.empty_payload()
    report_payload._reporting_tables(payload, results, {"run_id": "r", "assessments": ["(n-1)'"]})
    return payload, results


def test_the_report_of_n1_prime_without_n1_never_calls_a_violation_pre_existing_or_n1():
    payload, results = _alone_payload()
    for name in ("ScriptedContingencyEvents", "ScriptedContingencyEpisodes", "ScriptedContingencyRegister"):
        assert payload[name], name
        assert {row["level"] for row in payload[name]} == {ALONE}
        assert "PRE-EXISTING" not in str(payload[name]), name
    assert {row["status"] for row in payload["ScriptedContingencyEvents"]} == {"EXCEEDED"}
    assert not [row for row in payload["ScriptedReferenceFindings"] if row["level"] == "n-1"]
    assert [row["level"] for row in payload["ScriptedCaseStatistics"] if row["level"] != "n-0"] == [ALONE]
    assert payload["ScriptedContingencyRanking"]
    lines = payload["ScriptedCriticalLines"]
    assert lines and {row["ref_text"] for row in lines} == {"n-1 not calculated"} and lines[0]["violation"] == 2
    assert {row[contract.series_value_field(0)] for row in payload["ScriptedTimeCriticality"]} == {None}
    meta = report_payload.n1_meta_text([dict(results[0], status=core_cases.CONVERGED)])[1]
    assert "without n-1" in meta and "PRE-EXISTING" not in meta
    assert "not split into new and pre-existing" in report_payload.overall_text(payload)


def test_the_n1_tables_of_n1_prime_without_n1_show_the_value_on_the_case_side():
    _analysis, _entry, result, _messages = _alone()
    results = [{"id": "C1", "name": "Case 1", "status": core_cases.CONVERGED, "n1": result, "planning": True}]
    payload = report_payload.empty_payload()
    report_summary._n1_tables(payload, results)
    summary, = payload["ScriptedNminusSummary"]
    assert summary["level_text"] == "(n-1)' without n-1" and summary["preexisting_count"] == "-"
    assert "element(s) exceeded" in summary["basis_text"]
    element = payload["ScriptedNminusElement"][0]
    assert element["status"] == "EXCEEDED" and element["reference_text"] == "-" and element["case_text"] != "-"
    hint, colour = report_summary._n1_hint(result, True)
    assert hint.startswith("(n-1)' without n-1: ") and "exceeded" in hint and colour == 2


def test_a_run_of_n1_prime_alone_is_kept_and_evaluated_again_later():
    analysis, records, plan, *_ = _scenario()
    analysis.loading = _c1_critical
    study = Keeping([analysis])
    qds = Obj("QDS", "ComStatsim", startTime=START, endTime=START + 23 * H, stepSize=1, stepUnit=2)
    clock = {"object": Obj("time", "SetTime", cDate=1, cTime=2), "date": 1, "time": 2}
    request = {"background": [], "assessments": ["n-0", "(n-1)'"]}
    results, logger = [{"id": "C1"}], Logger()
    settings.activate_settings({"n1_method": "full"})
    try:
        _run_n1(_kept(analysis), study, qds, request, records, [plan], results, logger, clock)
        settings.activate_settings({"run_reference": False})
        _runs, n1 = app_kept_runs.kept_runs(study, "261023-120000", request, [plan], Logger())
        again = [{"id": "C1"}]
        n1_run.evaluate_n1(n1, request, [plan], again, Logger())
    finally:
        settings.reset_settings()
    kept = [child.loc_name for child in study._children if child.loc_name.startswith("OA_261023-120000_C1")]
    assert kept == ["OA_261023-120000_C1_N1P"]
    assert again[0]["n1"]["summary"] == results[0]["n1"]["summary"] and again[0]["n1"]["kind"] == ALONE
    assert any("(n-1)' without n-1" in message for _, message in logger.lines)


# --- parallel computation of the time sweep --------------------------------------------------
def _sweeps(parallel, found=0, missing=False):
    analysis, records, plan, *_ = _scenario()
    if missing:
        del analysis.iEnableParalTS
    else:
        analysis.iEnableParalTS = found
    messages = []
    settings.activate_settings({"n1_method": "full", "n1_parallel_sweep": parallel})
    try:
        n1_calculate.calculate_n1_case(analysis, plan, {"background": [], "assessments": ["n-1", "(n-1)'"]}, records, GRID, [], True,
                             {}, notify=messages.append)
    finally:
        settings.reset_settings()
    return analysis, messages


@pytest.mark.parametrize("parallel, found", [(True, 0), (False, 0), (False, 1)])
def test_the_time_sweep_runs_parallel_only_when_the_user_chooses_it(parallel, found):
    assert settings.default_settings()["n1_parallel_sweep"] is False
    analysis, messages = _sweeps(parallel, found)
    assert analysis.parallel_seen == [int(parallel)] * 2, "n-1 and (n-1)'"
    assert analysis.iEnableParalTS == found, "put back"
    assert not any("parallel" in message for message in messages)


def test_a_contingency_analysis_without_the_parallel_option_is_calculated_and_says_so():
    analysis, messages = _sweeps(True, missing=True)
    assert len(analysis.runs) == 2
    assert any(message.startswith("WARNING: parallel computation of the time sweep") for message in messages)
    _analysis, silent = _sweeps(False, missing=True)
    assert not any("parallel" in message for message in silent)


def test_lodf_estimate_adds_the_flow_of_the_outaged_branch_to_the_parallel_one():
    numpy = pytest.importorskip("numpy")
    pytest.importorskip("scipy")
    lodf, bridges = n1_screening.lodf_matrix([(0, 1), (0, 1), (1, 2)], 3, [0.1, 0.1, 0.1])
    estimate = n1_screening.lodf_estimate(numpy.array([30.0, 30.0, 10.0]), numpy.zeros(3), numpy.array([30.0, 30.0, 10.0]), lodf,
                                [100.0, 100.0, 100.0])
    assert bridges == {2}
    assert estimate[0, 1] == pytest.approx(60.0) and estimate[0, 0] == 0.0


def test_the_worked_estimate_names_per_outage_the_branch_it_loads_most_with_its_numbers():
    numpy = pytest.importorskip("numpy")
    branches = [Obj(name, "ElmLne") for name in ("L0", "L1", "L2")]
    lodf = numpy.array([[-1.0, 0.5, 0.0], [0.4, -1.0, 0.0], [0.6, 0.5, -1.0]])
    estimate = numpy.array([[0.0, 90.0, 120.0], [110.0, 0.0, 70.0], [10.0, 20.0, 0.0]])
    found = n1_screening.worked_estimate(numpy.array([30.0, 40.0, 50.0]), estimate, [100.0, 100.0, 130.0], lodf,
                                         {"a": 0, "b": 1}, branches)
    assert found == [("b", "L0", 30.0, 0.5, 40.0, 110.0), ("a", "L1", 40.0, 0.4, 30.0, 90.0)]


def test_the_highest_factor_names_the_outage_and_the_branch_and_leaves_out_the_outage_itself():
    numpy = pytest.importorskip("numpy")
    branches = [Obj(name, "ElmLne") for name in ("L0", "L1", "L2")]
    lodf = numpy.array([[-1.0, 0.2, 0.9], [-0.7, -1.0, 0.1], [0.3, 0.4, -1.0]])
    assert n1_screening.highest_lodf(lodf, [0, 1], branches) == (-0.7, "L0", "L1")
    assert n1_screening.highest_lodf(lodf, [0, 2], branches) == (0.9, "L2", "L0")
    assert n1_screening.highest_lodf(lodf, [], branches) is None


class SimulationResult(Obj):
    """A result object: it records what has a monitor at the time of the calculation."""

    def __init__(self, name):
        super().__init__(name, "ElmRes")
        self.monitors, self.columns, self.rows = [], [], 0

    def CreateObject(self, kind, name):
        monitor = Obj(name, kind)
        monitor.SetAttribute = lambda attribute, value: setattr(monitor, attribute, value)
        monitor.Delete = lambda: self.monitors.remove(monitor)
        self.monitors.append(monitor)
        return monitor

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


class OwnResultSimulation(Obj):
    """ComStatsim as observed: without a result object bound it writes into one of its own."""

    def __init__(self):
        super().__init__("Quasi-Dynamic Simulation", "ComStatsim", results=None, stepUnit=2, stepSize=1.0,
                         iopt_maint=0, calcPeriod=0, startTime=int(START), endTime=int(START + 24 * H))
        self.own, self.runs = SimulationResult("Quasi-Dynamic Simulation AC"), 0

    def Execute(self):
        self.runs += 1
        self.results = self.own
        self.own.rows = int(round((self.endTime - self.startTime) / H))
        self.own.columns = [(monitor.obj_id, variable) for monitor in self.own.monitors for variable in monitor.vars]
        return 0


def test_n0_flows_are_recorded_in_the_result_object_powerfactory_writes_into():
    pytest.importorskip("numpy")
    made = []

    class Cases:
        def CreateObject(self, kind, name):
            result = SimulationResult(name)
            result.Delete = lambda: made.append("deleted")
            return result

    qds = OwnResultSimulation()
    lines = [Obj("L1", "ElmLne"), Obj("L2", "ElmLne")]

    _first, p, q, loading, unusable = n1_screening._n0_flows(Cases(), qds, lines, [START, START + H], H, set(), [])

    assert qds.runs == 2 and p.shape == q.shape == loading.shape == (2, 2)
    assert loading.min() == 25.0 and not unusable.any()
    assert qds.own.monitors == [] and made == ["deleted"]
    assert qds.results is None and qds.calcPeriod == 0 and qds.endTime == int(START + 24 * H)


def test_one_refused_deletion_leaves_only_that_object_of_the_flow_estimate(run_state, monkeypatch):
    monkeypatch.setitem(sys.modules, "numpy", types.ModuleType("numpy"))  # not used before the simulation ends
    result = SimulationResult("Result")
    create = result.CreateObject

    def with_a_locked_one(kind, name):
        monitor = create(kind, name)
        if name.endswith("1"):
            monitor.Delete = lambda: 1
        return monitor
    result.CreateObject = with_a_locked_one
    qds = OwnResultSimulation()
    qds.results = qds.own = result
    qds.Execute = lambda: 1
    lines = [Obj(name, "ElmLne") for name in ("L0", "L1", "L2")]

    with pytest.raises(n1_run.StateRestoreError, match="'OA_screen_00001' could not be deleted"):
        n1_screening._n0_flows(None, qds, lines, [START, START + H], H, set(), [])

    assert [monitor.loc_name for monitor in result.monitors] == ["OA_screen_00001"]


class Stubborn(Analysis):
    """C1 converges only with the settings of the repetition, or never with `hopeless`."""

    def __init__(self, *arguments, hopeless=False):
        super().__init__(*arguments)
        self.forceStd, self.iopt_init, self.hopeless, self.settings = 0, 1, hopeless, []

    def Execute(self):
        code = super().Execute()
        self.settings.append((self.forceStd, self.iopt_init, tuple(o.loc_name for o in self._outages if o.outserv == 0)))
        repeated = (self.forceStd, self.iopt_init) == (1, 0) and not self.hopeless
        for sub in self.p_rescnt.GetContents():
            column = len(sub._columns)
            sub._columns = list(sub._columns) + [(None, "b:inoconv")]
            for row, outage in enumerate(sub._outages):
                sub._cells[(row, column)] = (0, int(getattr(outage, "loc_name", None) == "C1" and not repeated))
        return code


def _stubborn_case(**options):
    plain, records, plan, outages, planned = _scenario()
    analysis = Stubborn(outages, list(planned), plain._lines, **options)
    messages = []
    entry = n1_calculate.calculate_n1_case(analysis, plan, {"background": [], "assessments": ["n-1", "(n-1)'"]}, records, GRID, [],
                                 True, {}, notify=messages.append)
    return analysis, plan, outages, entry, messages


def test_a_contingency_that_does_not_converge_is_repeated_with_other_start_values():
    analysis, plan, outages, entry, messages = _stubborn_case()
    elements_of = {pf_objects.object_key(o): {pf_objects.object_key(o.element)} for o in outages}
    result = n1_evaluate.evaluate_n1_case(entry, plan, elements_of)

    repeated = [run for run in analysis.settings if run[:2] == (1, 0)]
    assert len(repeated) == 2 and all(run[2] == ("C1",) for run in repeated), "only the failed one, on both sides"
    assert (analysis.forceStd, analysis.iopt_init) == (0, 1) and all(outage.outserv == 0 for outage in outages)
    assert "FAILED" not in result["comparison"]["counts"] and "NOT_EVALUATED" not in result["comparison"]["counts"]
    assert not any("NOT CONVERGED" in line for line in result["details"])
    assert any("other start values" in line and "C1" in line for line in result["details"])


def test_a_contingency_that_fails_twice_stays_not_converged():
    _analysis, plan, _outages, entry, _messages = _stubborn_case(hopeless=True)
    result = n1_evaluate.evaluate_n1_case(entry, plan, {})

    assert any("NOT CONVERGED" in line and "C1" in line for line in result["details"])
    assert not any("other start values" in line for line in result["details"])


def test_a_repetition_that_cannot_be_set_up_is_reported_and_the_case_keeps_its_first_result():
    plain, records, plan, outages, planned = _scenario()

    class NoSwitch(Stubborn):
        def __setattr__(self, name, value):
            if name != "forceStd" or "forceStd" not in self.__dict__:
                super().__setattr__(name, value)

    analysis = NoSwitch(outages, list(planned), plain._lines)
    messages = []
    entry = n1_calculate.calculate_n1_case(analysis, plan, {"background": [], "assessments": ["n-1"]}, records, GRID, [], False,
                                 {}, notify=messages.append)

    assert entry["status"] == "CALCULATED" and "retry" not in entry["reference"]
    assert any(message.startswith("WARNING: ") and "forceStd" in message for message in messages)


def test_a_kept_repetition_is_found_again_for_a_later_evaluation():
    objects = {name: Obj(name, "ElmRes", desc=[""]) for name in ("x_N1", "x_N1R", "x_N1R_2", "x_N1P")}

    reference, scenario = app_kept_runs._kept_sweep(objects, "x_N1", None), app_kept_runs._kept_sweep(objects, "x_N1P", None)

    assert [part["kept"].loc_name for part in reference["retry"]["parts"]] == ["x_N1R", "x_N1R_2"]
    assert "retry" not in scenario


def test_a_failed_contingency_hides_no_violation_of_the_same_element():
    reference = _read({(0, 0): (0, 112.0), (1, 0): (0, 85.0)})
    scenario = _read({(0, 0): (0, 112.0)})          # the second contingency has no row here
    element = core_comparison_n1.compare_n1(reference, scenario)["elements"][(pf_objects.object_key(LINE_A), "loading")]
    assert element["worst"]["status"] == "NOT_EVALUATED", "the unassessable cell ranks first"
    assert element["finding"]["status"] == "PRE_EXISTING" and element["open"] is True


def test_the_n1_tables_and_the_case_summary_hint_list_every_violation_and_name_what_is_missing():
    analysis, records, plan, *_ = _scenario()
    request = {"background": [], "assessments": ["n-0", "n-1", "(n-1)'"]}
    elements_of = {pf_objects.object_key(o): {pf_objects.object_key(e) for e in els} for o, els in n1_contingencies.contingency_equipment(analysis)}
    entry = _run_n1_case(analysis, plan, request, records, GRID, [], elements_of, True, {})
    failed = {"status": "NOT EVALUATED", "reason": "no window", "times": 0}
    payload = report_payload.empty_payload()
    report_summary._n1_tables(payload, [{"id": "REF", "name": "Reference", "status": core_cases.CONVERGED},
                            {"id": "C1", "name": "Case 1", "status": core_cases.CONVERGED, "n1": entry},
                            {"id": "C2", "name": "Case 2", "status": core_cases.CONVERGED, "n1": failed}])

    first, second = payload["ScriptedNminusSummary"]
    assert (first["new_count"], first["open_count"], first["violation"]) == ("2", "0", 1)
    assert (second["new_count"], second["basis_text"]) == ("-", "NOT EVALUATED: no window")
    assert [(row["element_name"], row["status"], row["reference_text"], row["case_text"], row["change_text"])
            for row in payload["ScriptedNminusElement"]] == [
        ("L1", "NEW", "90.0 %", "110.0 %", "+20.0 pp"), ("L3", "NEW", "90.0 %", "110.0 %", "+20.0 pp")]
    assert report_summary._n1_hint(entry, True) == ("n-1: 2 new", 1)
    assert report_summary._n1_hint(failed, True) == ("n-1: NOT EVALUATED", 2)
    assert report_summary._n1_hint(None, True) == ("n-1: NOT EVALUATED", 2)
    assert report_summary._n1_hint(None, False) == ("n-1: not assessed", 0)


def test_study_time_page_names_every_hour_and_tells_full_screened_and_open_apart():
    moment = datetime(2026, 3, 2, 7, 0).timestamp()
    data = {"times": {moment: {}, moment + 3600.0: {}}, "present": {moment: {"a", "b"}, moment + 3600.0: {"a"}},
            "nonconverged": {moment: {"b"}}}
    full = core_operation.n1_hour_states(oa_config.N1_REFERENCE, data, {"a", "b"}, False)
    assert [(row[2], row[3]) for row in full] == [(1, "open"), (1, "open")]
    screened = core_operation.n1_hour_states(oa_config.N1_REFERENCE, data, {"a", "b"}, True)
    assert [row[3] for row in screened] == ["open", "part"]
    cut = core_operation.n1_hour_states(oa_config.N1_PRIME, data, {"a", "b"}, False, {moment: {"b"}, moment + 3600.0: {"b"}})
    assert cut[1][2:] == (1, "all"), "a contingency the planned outages switch off is not missing"

    rows = report_summary._n1_hour_rows(1, "Case A", {"hours": screened + cut, "defined_count": 2})
    assert [(row["level_text"], row["day_text"], row["defined_text"]) for row in rows] == [
        ("n-1", "2026-03-02", "2"), ("(n-1)'", "2026-03-02", "2")]
    assert (rows[0]["hour_h"], rows[0]["state_h"], rows[0]["hour_i"], rows[0]["state_i"]) == ("1", "open", "1", "part")
    assert (rows[0]["hour_a"], rows[0]["state_a"]) == ("", ""), "an hour that was not studied stays empty"


def test_a_contingency_of_a_fixed_outage_is_not_a_missing_result_while_that_outage_lasts():
    elements_of = {"a": {"L1"}, "b": {"L2"}}
    off = [({"L2"}, (100.0, 200.0))]
    assert core_operation.n1_not_in_operation(elements_of, off, [150.0]) == {150.0: {"b"}}
    assert core_operation.n1_not_in_operation(elements_of, off, [250.0]) == {250.0: set()}, "after its window it is calculated"
    data = {"times": {150.0: {}}, "present": {150.0: {"a"}}}
    states = core_operation.n1_hour_states(oa_config.N1_REFERENCE, data, {"a", "b"}, False,
                               core_operation.n1_not_in_operation(elements_of, off, [150.0]))
    assert states[0][2:] == (1, "all")



# --- one state of every contingency, calculated or evaluated again ----------------------------
PRIME = ["n-0", "n-1", "(n-1)'"]


@pytest.fixture
def run_state():
    oa_state.reset_run_context()
    core_operation.OFFLINE.clear()


def _calculated(analysis, records, plans, request, chosen):
    """Both phases with kept copies: (study case, {case: n-1 entry}, logger)."""
    study = Keeping([analysis])
    qds = Obj("QDS", "ComStatsim", startTime=START, endTime=START + 23 * H, stepSize=1, stepUnit=2)
    clock = {"object": Obj("time", "SetTime", cDate=1, cTime=2), "date": 1, "time": 2}
    results, logger = [{"id": plan["id"]} for plan in plans], Logger()
    settings.activate_settings(chosen)
    app = _kept(analysis)
    app._objects = [outage.element for outage in analysis._outages]
    _run_n1(app, study, qds, request, records, plans, results, logger, clock)
    return study, {result["id"]: result["n1"] for result in results}, logger


def _evaluated_again(study, plans, request, chosen=None, n0=True):
    settings.activate_settings(dict(chosen or {}, run_reference=False))
    _runs, entries = app_kept_runs.kept_runs(study, "261023-120000", request, plans, Logger(), None, n0)
    results = [{"id": plan["id"]} for plan in plans]
    n1_run.evaluate_n1(entries, request, plans, results, Logger())
    return {result["id"]: result["n1"] for result in results}


class HourlyScreening(Analysis):
    """A screening whose choice depends on the hour: rule(contingency, outages active, hour since the window began)."""
    rule = None

    def Execute(self):
        code = super().Execute()
        if self.iopt_Linear == 3 and code == 0:
            for sub in self.p_rescnt.GetContents():
                hour = int((sub.cnttime - START) / H) - 2
                keep = [row for row, outage in enumerate(sub._outages)
                        if outage is not None and self.rule(outage.loc_name, bool(self.isPlannedOutages), hour)]
                cells = {(new, column): sub._cells[(old, column)] for new, old in enumerate(keep, 1)
                         for column in range(len(sub._columns))}
                cells.update({(0, column): (0, 60.0) for column in range(len(sub._columns))})
                sub._outages, sub._cells = [None] + ([sub._outages[row] for row in keep] or [None]), cells
        return code


def _hourly(rule, hours):
    plain, records, plan, outages, (fs, other) = _scenario()
    fs.endtime = START + (2 + hours) * H
    plan["windows"]["fs"] = (START + 2 * H, fs.endtime)
    analysis = HourlyScreening(outages, [fs, other], plain._lines)
    analysis.rule = rule
    request = {"background": [], "assessments": PRIME}
    study, found, _logger = _calculated(analysis, records, [plan], request, {"n1_method": "P"})
    return study, plan, request, found["C1"]


def test_an_added_contingency_is_compared_only_at_the_times_one_side_selected(run_state):
    # C1 is critical in (n-1)' in the first hour only, C3 in the second: the added run calculates both in both hours.
    *_rest, found = _hourly(lambda name, active, hour: active and (name, hour) in (("C1", 0), ("C3", 1)), 2)
    events = found["statistics"]["events"]
    assert (events["NEW"], events["FAILED"]) == (4, 0)
    assert found["comparison"]["counts"] == {"NEW": 4}


def test_a_bridged_hour_of_an_added_run_is_not_compared_when_it_is_evaluated_again(run_state):
    study, plan, request, first = _hourly(lambda name, active, hour: active and name == "C1" and hour in (0, 2), 3)
    again = _evaluated_again(study, [plan], request)["C1"]
    assert first["statistics"]["events"]["FAILED"] == 0
    assert again["statistics"]["events"] == first["statistics"]["events"]


class Screening(Analysis):
    """The documented rule: AC from maxLoadAbs on, or from maxLoad on with a change of stepLoad against the base case."""

    def Execute(self):
        active = [fs for fs in self._planned if self.isPlannedOutages and fs.outserv == 0]
        self.dc_base = 129.0 if any(fs.loc_name == "FS a" for fs in active) else 99.5
        self.critical = lambda name, on: self.loading(name, on) >= self.maxLoadAbs or (
            self.loading(name, on) >= self.maxLoad and abs(self.loading(name, on) - self.dc_base) >= self.stepLoad)
        return super().Execute()


def _screened_cases(order):
    """Case A loads the DC base case beyond the limit; in case B only C1 is violated, close to its base case."""
    lines = [Obj("L{}".format(number), "ElmLne") for number in (1, 2, 3, 4)]
    outages = [Obj("C{}".format(number), "ComOutage", outserv=0, element=line) for number, line in enumerate(lines, 1)]
    for outage in outages:
        outage.GetObject = (lambda index, element=outage.element: element if index == 0 else None)
    records, plans = [], []
    for name, line, hour in (("a", lines[2], 0), ("b", lines[3], 6)):
        window = (START + hour * H, START + (hour + 2) * H)
        fs = Obj("FS " + name, "IntPlannedout", outserv=0, starttime=window[0], endtime=window[1], components=[line])
        records.append({"key": name, "name": name, "_object": fs, "component_keys": [pf_objects.object_key(line)]})
        plans.append({"id": "C" + name.upper(), "name": name, "members": [records[-1]], "fingerprint": name,
                      "windows": {name: window}})
    analysis = Screening(outages, [record["_object"] for record in records], lines)
    analysis.loading = lambda name, active: 103.0 if name == "C1" and active else 95.0
    request = {"background": [], "assessments": PRIME}
    plans = [plan for letter in order for plan in plans if plan["name"] == letter]
    return (analysis,) + _calculated(analysis, records, plans, request, {"n1_method": "P"}) + (plans, request)


def test_the_result_of_a_case_does_not_depend_on_the_case_calculated_before_it(run_state):
    _analysis, _study, alone, *_ = _screened_cases("b")
    analysis, study, found, _logger, plans, request = _screened_cases("ab")
    assert alone["CB"]["statistics"]["events"]["NEW"] > 0
    assert found["CB"]["statistics"] == alone["CB"]["statistics"]
    # Only the run whose own base case is beyond the limit is repeated: (n-1)' of case A.
    assert [limits[2] for limits in analysis.screen_seen] == [100.0, 100.0, 130.0, 100.0, 100.0]
    # The raised limit is said, now and when the kept results are evaluated again.
    for entries in (found, _evaluated_again(study, plans, request)):
        assert any("(n-1)'" in line and "raised to 130 %" in line for line in entries["CA"]["details"])
        assert not any("raised" in line for line in entries["CB"]["details"])


def test_a_screened_result_says_that_it_does_not_answer_for_a_lower_limit(run_state):
    analysis, records, plan, *_ = _scenario()
    analysis.loading = lambda name, active: 92.0 if active else 88.0
    analysis.critical = lambda name, active: analysis.loading(name, active) >= analysis.maxLoadAbs
    request = {"background": [], "assessments": PRIME}
    lower = {"n1_limit_mode": "global", "n1_limit_global": 90.0}
    study, first, _logger = _calculated(analysis, records, [plan], request, {"n1_method": "P"})
    assert "incomplete" not in first["C1"]
    assert "incomplete" not in _evaluated_again(study, [plan], request)["C1"], "the limit is the same"

    found = _evaluated_again(study, [plan], request, lower)["C1"]
    assert "limit of 100 %, the limit is now 90 %" in found["incomplete"] and "Calculate again" in found["summary"]
    assert any(found["incomplete"] in line for line in found["details"])
    hint, colour = report_summary._n1_hint(found, True)
    assert "no violation found" not in hint and colour == 2
    results = [{"id": "C1", "name": "Case 1", "status": "FAILED", "message": "no QDS", "n1": found, "planning": True}]
    payload = report_payload.empty_payload()
    report_quality.n1_quality(payload, results)
    report_summary._n1_tables(payload, results)
    report_statistics._case_statistics(payload, results, {"run_id": "r"})
    assert payload["ScriptedModelQuality"][0]["status"] == "WARNING"
    assert payload["ScriptedNminusSummary"][0]["violation"] == 2
    assert "INCOMPLETE" in payload["ScriptedNminusSummary"][0]["basis_text"]
    assert payload["ScriptedCaseStatistics"][-1]["assessment"] == "INCOMPLETE COVERAGE"

    # The description of a result kept before the limits were part of it does not say: neither does the report.
    for kept in study._children[1:]:
        kept.desc = [text.replace("; screening limit 100, absolute 100", "") for text in kept.desc]
    older = _evaluated_again(study, [plan], request)["C1"]
    assert older["status"] == "EVALUATED" and "earlier version does not say" in older["incomplete"]


def test_the_worst_study_time_holds_every_contingency_so_a_lower_limit_leaves_nothing_open(run_state):
    analysis, records, plan, *_ = _scenario()
    study = Keeping([analysis])
    request = {"background": [], "assessments": PRIME}
    settings.activate_settings({"n1_method": "E"})
    n1_calculate.calculate_n1_case(analysis, plan, request, records, GRID, [], True, {}, (study, "OA_261023-120000_C1", ""),
                                   screen=_selected(set()))
    found = _evaluated_again(study, [plan], request, {"n1_limit_mode": "global", "n1_limit_global": 90.0})["C1"]
    assert "incomplete" not in found and found["details"][0].startswith("Method Flow estimate: per topology only")


@pytest.mark.parametrize("n0", [True, False])
@pytest.mark.parametrize("assessments", [PRIME, ["n-1"], ["(n-1)'"]])
def test_a_kept_n1_result_of_other_outages_is_refused_like_the_qds_result(run_state, n0, assessments):
    analysis, records, plan, *_ = _scenario()
    request = {"background": [], "assessments": assessments}
    study, _found, _logger = _calculated(analysis, records, [plan], request, {"n1_method": "full"})
    assert _evaluated_again(study, [plan], request, n0=n0)["C1"]["status"] == "EVALUATED"
    changed = dict(plan, members=[records[1]], windows={"other": plan["windows"]["fs"]}, fingerprint="f2")
    found = _evaluated_again(study, [changed], request, n0=n0)["C1"]
    assert found["status"] == "NOT EVALUATED" and "changed since the run 261023-120000" in found["reason"]
    for kept in study._children[1:]:
        kept.desc = [""]
    found = _evaluated_again(study, [plan], request, n0=n0)["C1"]
    assert found["status"] == "NOT EVALUATED" and "no verifiable fingerprint" in found["reason"]


@pytest.mark.parametrize("ending", ["", "; method P", "; n-1 only where critical; recording 80,0.95,1.05"])
def test_the_fingerprint_of_a_kept_result_ends_before_the_next_statement(ending):
    kept = Obj("OA_261023-120000_C1_N1", "ElmRes", desc=["Outage Assessment 8.15.0; case C1; fingerprint 12ab" + ending])
    assert qds_store.result_fingerprint(kept) == "12ab"


def test_two_equal_cases_of_an_n1_only_run_are_evaluated_again_from_the_one_kept_result(run_state):
    analysis, records, plan, *_ = _scenario()
    plans = [plan, dict(plan, id="C2", name="Case 2")]
    request = {"background": [], "assessments": ["n-1", "(n-1)'"]}
    study, first, _logger = _calculated(analysis, records, plans, request, {"n1_method": "full"})
    again = _evaluated_again(study, plans, request, n0=False)
    assert again["C2"]["status"] == first["C2"]["status"] == "EVALUATED"
    assert again["C2"]["statistics"] == first["C2"]["statistics"]


def test_the_added_rows_of_a_screening_survive_an_option_that_could_not_be_applied(run_state):
    options = dict(method="P", loadmax=110.0, critical=lambda name, active: name == "C1" or not active)
    _analysis, _entry, without, _messages = _only(_c1_critical, only=False, **options)
    analysis, entry, result, _messages = _only(_c1_critical, **options)
    assert analysis.methods == [3, 3, 0] and entry["scenario"].get("added"), "C3 was added to (n-1)'"
    assert result["comparison"]["counts"] == without["comparison"]["counts"]
    assert result["statistics"]["events"] == without["statistics"]["events"]


def test_n1_that_was_never_calculated_is_not_evaluated_under_a_limit_below_the_recording_limit(run_state):
    analysis, records, plan, *_ = _scenario()
    analysis.loading = _c1_critical
    request = {"background": [], "assessments": PRIME}
    study, _found, _logger = _calculated(analysis, records, [plan], request, {"n1_method": "full", "n1_only_critical": True})
    found = _evaluated_again(study, [plan], request, {"n1_limit_mode": "global", "n1_limit_global": 75.0})["C1"]
    assert found["statistics"]["events"]["FAILED"] == 0 and found["statistics"]["events"]["NOT_EVALUATED"]
    assert found["comparison"]["counts"]["NOT_EVALUATED"] and "FAILED" not in found["comparison"]["counts"]
    assert any("have no n-1 result" in line for line in found["details"])


def test_an_element_without_a_value_in_n1_prime_is_reported_with_and_without_the_option(run_state):
    class CutsL1(Analysis):
        """In (n-1)' the contingency C3 converges and leaves L1 without a value."""

        def Execute(self):
            code = super().Execute()
            for sub in self.p_rescnt.GetContents() if self.isPlannedOutages else ():
                column = next(number for number, (line, _variable) in enumerate(sub._columns) if line.loc_name == "L1")
                del sub._cells[(1, column)]
            return code

    found = {}
    for only in (False, True):
        analysis, _entry, result, _messages = _only(lambda name, active: 90.0, only=only, analysis=CutsL1)
        payload = report_payload.empty_payload()
        report_statistics._case_statistics(payload, [{"id": "C1", "name": "Case 1", "status": "FAILED", "message": "-",
                                                      "n1": result, "planning": True}], {"run_id": "r"})
        row = next(row for row in payload["ScriptedCaseStatistics"] if row["level"] == "(n-1)'")
        found[only] = (row["assessment"], result["statistics"]["events"]["NOT_EVALUATED"],
                       result["comparison"]["counts"]["NOT_EVALUATED"])
        line = pf_objects.object_key(analysis._lines[0])
        counters = core_statistics.element_counters(result["statistics"], line, "loading")
        assert counters["NOT_EVALUATED"] == 2 and counters["OK"] == result["statistics"]["coverage"]["pairs_examined"] - (
            0 if only else 2)
    assert found[True] == found[False] == ("INCOMPLETE COVERAGE", 2, 2)
    assert analysis.analysed[-1] == ("C1",), "no n-1 is calculated for it: one contingency stands for the block"


def _compensated_line(two_lines=False):
    """A line, or two parallel ones, with a compensation at the far end that has no row once the lines are off."""
    station, end, other = _Terminal("station"), _Terminal("end"), _Terminal("other")
    _Item("Grid", "ElmXnet", (station,))
    lines = [_Item(name, "ElmLne", (station, end)) for name in ("L1", "L2")[:1 + two_lines]]
    lines.append(_Item("L9", "ElmLne", (station, other)))
    compensation = _Item("Comp", "ElmShnt", (end,))
    outages = [Obj("C " + item.loc_name, "ComOutage", outserv=0, element=item) for item in lines + [compensation]]
    for outage in outages:
        outage.GetObject = (lambda index, element=outage.element: element if index == 0 else None)
    feeding = {pf_objects.object_key(line) for line in lines[:-1]}

    class CutOff(Analysis):
        def Execute(self):
            code = super().Execute()
            for sub in self.p_rescnt.GetContents():
                off = {pf_objects.object_key(item) for fs in self._planned if self.isPlannedOutages and fs.outserv == 0
                       and fs.starttime <= sub.cnttime < fs.endtime for item in fs.components}
                if feeding <= off:
                    keep = [row for row, outage in enumerate(sub._outages) if outage.element is not compensation]
                    sub._cells = {(new, column): sub._cells[(old, column)] for new, old in enumerate(keep)
                                  for column in range(len(sub._columns))}
                    sub._outages = [sub._outages[row] for row in keep]
            return code
    return CutOff, lines, outages


def _planned(name, line, begin=START, end=START + 2 * H):
    fs = Obj(name, "IntPlannedout", outserv=0, starttime=begin, endtime=end, components=[line])
    return fs, {"key": name, "name": name, "_object": fs, "component_keys": [pf_objects.object_key(line)],
                "window": (begin, end)}


def _case_of(*records):
    return {"id": "C1", "name": "Case 1", "members": list(records), "fingerprint": "f",
            "windows": {record["key"]: record["window"] for record in records}}


def test_cut_off_equipment_stays_not_applicable_when_evaluated_again(run_state):
    kind, lines, outages = _compensated_line()
    fs, record = _planned("FS", lines[0])
    request = {"background": [], "assessments": PRIME}
    study, first, logger = _calculated(kind(outages, [fs], lines), [record], [_case_of(record)], request, {"n1_method": "full"})
    again = _evaluated_again(study, [_case_of(record)], request)["C1"]
    counts = first["C1"]["comparison"]["counts"]
    assert counts["NOT_APPLICABLE"] and "FAILED" not in counts and again["comparison"]["counts"] == counts
    assert again["statistics"] == first["C1"]["statistics"] and again["hours"] == first["C1"]["hours"]
    assert any("cut off by the planned outages of case C1: C Comp." in message for _, message in logger.lines)


def test_equipment_cut_off_by_a_fixed_and_a_case_outage_together_is_not_applicable(run_state):
    kind, lines, outages = _compensated_line(two_lines=True)
    (fs1, fixed), (fs2, own) = _planned("Fixed", lines[0]), _planned("Own", lines[1])
    _study, found, _logger = _calculated(kind(outages, [fs1, fs2], lines), [fixed, own], [_case_of(own)],
                                         {"background": [fixed], "assessments": PRIME}, {"n1_method": "full"})
    counts = found["C1"]["comparison"]["counts"]
    assert counts["NOT_APPLICABLE"] and "FAILED" not in counts
    assert {state for _level, _time, _count, state in found["C1"]["hours"]} == {"all"}


def test_equipment_is_cut_off_only_while_the_outages_that_do_it_overlap(run_state):
    _kind, lines, outages = _compensated_line(two_lines=True)
    equipment = [(outage, [outage.element]) for outage in outages]
    l1, l2 = (pf_objects.object_key(line) for line in lines[:2])
    off = [({l1}, (START, START + 2 * H)), ({l2}, (START + H, START + 3 * H))]
    times = [START, START + H, START + 2 * H, START + 3 * H]
    cut = n1_contingencies.cut_off_by_state(equipment, [[], off], times)
    comp = pf_objects.object_key(outages[-1])
    assert {state for state, cut_off in cut.items() if comp in cut_off} == {frozenset({l1, l2})} and len(cut) == 3
    elements_of = {pf_objects.object_key(outage): {pf_objects.object_key(outage.element)} for outage in outages}
    gone = core_operation.n1_not_in_operation(elements_of, off, times, cut)
    assert [comp in gone[moment] for moment in times] == [False, True, False, False]


@pytest.mark.parametrize("again", [False, True])
def test_a_fixed_outage_lasting_only_part_of_the_time_gives_no_failed_contingency(run_state, again):
    analysis, records, plan, _outages, (_fs, other) = _scenario()
    other.endtime = START + 3 * H
    records[1]["window"] = (START, START + 3 * H)
    request = {"background": [records[1]], "assessments": PRIME}
    study, found, _logger = _calculated(analysis, records, [plan], request, {"n1_method": "full"})
    entry = _evaluated_again(study, [plan], request)["C1"] if again else found["C1"]
    coverage = entry["statistics"]["coverage"]
    assert {state for _level, _time, _count, state in entry["hours"]} == {"all"}
    assert coverage["pairs_failed"] == 0 and "FAILED" not in entry["comparison"]["counts"]
    # Everything that is not evaluated does not apply: the fixed outage is out on both sides while it lasts.
    assert coverage["cells_required"] == coverage["cells_evaluated"] + coverage["balance"]["cells"]["not_applicable"]


@pytest.mark.parametrize("assessments", [PRIME, ["(n-1)'"]])
def test_an_outage_of_the_case_counts_only_in_its_window(run_state, assessments):
    """Outside its window the contingency has to have a row; inside it is not applicable, and never failed."""
    analysis, records, plan, _outages, (fs, other) = _scenario()
    other.starttime, other.endtime, other.outserv = START + 3 * H, START + 4 * H, 1
    plan = dict(plan, members=records, windows=dict(plan["windows"], other=(START + 3 * H, START + 4 * H)))
    request = {"background": [], "assessments": assessments}
    _study, found, _logger = _calculated(analysis, records, [plan], request, {"n1_method": "full"})
    assert found["C1"]["statistics"]["events"]["FAILED"] == 0
    assert {state for _level, _time, _count, state in found["C1"]["hours"]} == {"all"}

    class Silent(Analysis):
        """C3 has no row in the first hour, when nothing switches it off."""

        def Execute(self):
            code = super().Execute()
            sub = self.p_rescnt.GetContents()[0]
            if self.isPlannedOutages:
                sub._outages = [outage for outage in sub._outages if outage.loc_name != "C3"]
            return code

    silent = Silent(_outages, [fs, other], analysis._lines)
    _study, found, _logger = _calculated(silent, records, [plan], request, {"n1_method": "full"})
    assert found["C1"]["statistics"]["coverage"]["pairs_failed"] == 1 and found["C1"]["comparison"]["counts"]["FAILED"]


@pytest.mark.parametrize("missing_in, again", [("n-1", False), ("both", False), ("both", True)])
def test_a_contingency_without_a_row_is_never_free_of_violations(run_state, missing_in, again):
    plain, records, plan, outages, planned = _scenario()

    class Silent(Analysis):
        def Execute(self):
            code = super().Execute()
            for sub in self.p_rescnt.GetContents():
                if missing_in == "both" or not self.isPlannedOutages:
                    sub._outages = [outage for outage in sub._outages if outage.loc_name != "C3"]
            return code

    analysis = Silent(outages, list(planned), plain._lines)
    analysis.loading = lambda name, active: 130.0 if name == "C3" else 60.0
    request = {"background": [], "assessments": PRIME}
    study, found, _logger = _calculated(analysis, records, [plan], request, {"n1_method": "full"})
    entry = _evaluated_again(study, [plan], request)["C1"] if again else found["C1"]
    assert entry["comparison"]["counts"]["FAILED"] == entry["statistics"]["events"]["FAILED"] == 4
    assert entry["defined_count"] == entry["statistics"]["coverage"]["contingencies_defined"] == 3
    hint, colour = report_summary._n1_hint(entry, True)
    assert hint == "n-1: 2 not assessable" and colour == 2
    payload = report_payload.empty_payload()
    results = [{"id": "C1", "name": "Case 1", "status": core_cases.CONVERGED, "n1": entry, "planning": True}]
    report_quality.n1_quality(payload, results)
    report_findings._quality_register(payload, results)
    report_summary._n1_tables(payload, results)
    assert payload["ScriptedModelQuality"][0]["status"] == "WARNING"
    assert payload["ScriptedNminusSummary"][0]["violation"] == 2
    assert [row["contingency_name"] for row in payload["ScriptedQualityRegister"] if row["status"] == "FAILED"] == ["C3"]


def _sweep_data(values, elements, failed=()):
    return {"times": {START: values}, "present": {START: {"C1"}}, "nonconverged": {START: set(failed)},
            "absent": {START: {("C1", element, "loading") for element in elements if failed}},
            "elements": {element: element for element in elements}, "categories": {element: "line" for element in elements},
            "contingencies": {"C1": "C1"}, "nominal_kv": {}, "grids": {}, "recording_limits": {"loading": (80.0,)}}


def test_an_element_without_a_column_in_n1_counts_in_the_comparison_and_in_the_statistics():
    reference = _sweep_data({("C1", "L1", "loading"): 85.0}, ("L1",))
    scenario = _sweep_data({("C1", "L1", "loading"): 85.0, ("C1", "L2", "loading"): 120.0}, ("L1", "L2"))

    def both(reference, scenario):
        events = core_statistics.compare_scenario("r", "s", n1_results.LoadedSweep(reference),
                                                  n1_results.LoadedSweep(scenario), [START])["events"]
        return core_comparison_n1.compare_n1(reference, scenario)["counts"], {k: v for k, v in events.items() if v}

    assert both(reference, scenario) == ({"NEW": 1, "OK": 1}, {"NEW": 1, "OK": 1})
    # Without convergence in n-1 nothing is known about the element there: it is not inside the recording limits.
    failed = _sweep_data({}, ("L1",), ("C1",))
    assert both(*n1_load.load_sides(failed, scenario)) == ({"NOT_EVALUATED": 2}, {"NOT_EVALUATED": 2})


def test_study_times_a_fraction_of_a_second_beside_the_step_are_compared():
    held = _sweep_data({("C1", "L1", "loading"): 85.0}, ("L1",))
    for name in ("times", "present", "absent", "nonconverged"):
        held[name] = {START + 0.4: held[name][START]}
    held["window_times"] = [START]
    entry = {"status": "CALCULATED", "kind": "n-1", "reference": held, "scenario": None}
    result = n1_evaluate.evaluate_n1_case(entry, {"id": "C1", "name": "x", "members": [], "windows": {}}, {})
    assert result["statistics"]["coverage"]["times_calculated"] == 1


@pytest.mark.parametrize("method", ["full", "P"])
def test_a_result_without_an_assessed_element_is_not_evaluated(run_state, method):
    analysis, records, plan, *_ = _scenario()
    request = {"background": [], "assessments": PRIME}
    study, _found, _logger = _calculated(analysis, records, [plan], request, {"n1_method": method})
    found = _evaluated_again(study, [plan], request, {"monitoring_grids": ["Renamed grid"]})["C1"]
    assert found["status"] == "NOT EVALUATED" and "Renamed grid" in found["reason"]
    payload = report_payload.empty_payload()
    report_quality.n1_quality(payload, [{"id": "C1", "n1": found}])
    assert payload["ScriptedModelQuality"][0]["status"] == "WARNING"
    assert report_summary._n1_hint(found, True) == ("n-1: NOT EVALUATED", 2)


def test_the_reference_text_counts_a_violation_beside_a_contingency_that_did_not_converge():
    data = _sweep_data({("C1", "L1", "loading"): 130.0}, ("L1",))
    data["present"][START].add("C2")
    data["contingencies"]["C2"] = "C2"
    data["absent"][START] = {("C2", "L1", "loading")}
    comparison = core_comparison_n1.compare_n1(data, data)
    assert n1_describe._n1_reference_text(comparison).startswith("1 element(s) with a post-fault violation")


@pytest.mark.parametrize("phase", ["calculation", "evaluation"])
def test_a_read_error_in_the_n1_of_one_case_leaves_the_others(run_state, monkeypatch, phase):
    _analysis, _study, whole, *_ = _screened_cases("ab")
    real = {"calculation": n1_run.calculate_n1_case, "evaluation": n1_run.evaluate_n1_case}[phase]

    def refused(*arguments, **options):
        if arguments[1]["id"] == "CA":
            raise RuntimeError("method call failed")
        return real(*arguments, **options)
    monkeypatch.setattr(n1_run, real.__name__, refused)
    _analysis, _study, found, logger, *_ = _screened_cases("ab")
    assert found["CA"]["status"] == "NOT EVALUATED" and "RuntimeError: method call failed" in found["CA"]["reason"]
    assert found["CB"]["statistics"] == whole["CB"]["statistics"]
    assert any(level == "WARNING" and "method call failed" in message for level, message in logger.lines)


def test_a_setting_that_cannot_be_restored_still_stops_the_n1_calculation(run_state, monkeypatch):
    def broken(*_arguments, **_options):
        raise n1_run.StateRestoreError("not restored")
    monkeypatch.setattr(n1_run, "calculate_n1_case", broken)
    with pytest.raises(n1_run.StateRestoreError):
        _screened_cases("ab")


def test_an_empty_contingency_that_cannot_be_deleted_is_not_calculated():
    outage = NewOutage("L1", "ComOutage")
    outage.SetObjs, outage.Delete, outage.outserv = (lambda elements: 1), (lambda: 1), 0
    command = Obj("OA_N1", "ComSimoutage", iEnableTS=0, CreateObject=lambda kind, name: outage)
    study = Obj("Study", "IntCase", CreateObject=lambda kind, name: command)
    with pytest.raises(runtime_errors.OutageAssessmentError, match="refused all 1 elements"):
        n1_contingencies.create_contingency_analysis(study, [Obj("L1", "ElmLne")], "OA_N1")
    assert outage.outserv == 1


def test_a_refused_element_leaves_no_empty_contingency_and_is_named():
    class Command(Obj):
        iEnableTS = 0

        def CreateObject(self, kind, name):
            outage = NewOutage(name, kind)
            outage.Delete = lambda: made.remove(outage)
            if name == "L3":
                outage.SetObjs = lambda elements: 1
            made.append(outage)
            return outage

        def GetContents(self, pattern="*"):
            return list(made)

    made, study, logger = [], Study([]), Logger()
    study.CreateObject = lambda kind, name: Command(name, kind)
    app = App([Obj(name, "ElmLne") for name in ("L1", "L2", "L3")])
    command, reason = n1_run._n1_command(app, study, GRID, logger)
    assert reason is None and [outage.loc_name for outage in made] == ["L1", "L2"]
    assert len(n1_contingencies.defined_elements(command)) == 2
    assert any(level == "WARNING" and "their outage: L3. To try again, delete" in message for level, message in logger.lines)
    # The next run takes the same analysis, and still says what is missing.
    command.loc_name, again = "OA_270101-120000_N1", Logger()
    study._children = [command]
    assert n1_run._n1_command(app, study, GRID, again) == (command, None)
    assert any(level == "WARNING" and "their outage: L3." in message for level, message in again.lines)
    # Refused for other equipment than now: defined anew.
    more = App([Obj(name, "ElmLne") for name in ("L1", "L2", "L3", "L4")])
    made.clear()
    assert n1_run._n1_command(more, study, GRID, Logger())[0] is not command


class Rows(list):     # the estimate [outage, branch] of one study time; stands for the numpy matrix
    def __sub__(self, thresholds):
        return Rows([value - limit for value, limit in zip(row, thresholds)] for row in self)

    def argmax(self, axis):
        return [max(range(len(row)), key=row.__getitem__) for row in self]


def _estimated_screening(monkeypatch, loadings, always=(), unusable=()):
    """screen_n1_e over two lines (their outages first) and generator outages `always`; `loadings` = per study time the
    estimate [outage][branch] in %, `unusable` = positions of study times without a flow result."""
    lines = [Obj(name, "ElmLne") for name in ("L0", "L1")]
    elements = lines + [Obj(name, "ElmSym") for name in always]
    outages = [(Obj("fail " + element.loc_name, "ComOutage"), [element]) for element in elements]
    times = [START + index * H for index in range(len(loadings))]
    monkeypatch.setattr(n1_screening, "contingency_equipment", lambda _command: outages)
    monkeypatch.setattr(n1_screening, "network_model", lambda *_a: (lines, None, None, None, None))
    monkeypatch.setattr(n1_screening, "lodf_matrix", lambda *_a: (None, set()))
    monkeypatch.setattr(n1_screening, "highest_lodf", lambda *_a: None)
    monkeypatch.setattr(n1_screening, "worked_estimate", lambda *_a: [])
    rows = list(range(len(loadings)))
    broken = [row in unusable for row in rows]
    flat = [[row, row] for row in rows]     # the n-0 loading of both lines
    monkeypatch.setattr(n1_screening, "_n0_flows", lambda *_a: (START, rows, rows, flat, broken))
    monkeypatch.setattr(n1_screening, "lodf_estimate", lambda row, *_a: Rows(loadings[row]))
    app = types.SimpleNamespace(GetCalcRelevantObjects=lambda kind: lines if kind == "*.ElmLne" else [])
    selection = n1_screening.screen_n1_e(app, None, object(), None, times, H, [set()], [], {}, [], None)
    return selection, times, [pf_objects.object_key(outage) for outage, _elements in outages]


def test_the_flow_estimate_selects_one_worst_study_time_with_every_contingency(monkeypatch):
    loadings = [[[0.0, 97.0], [50.0, 0.0]], [[0.0, 130.0], [50.0, 0.0]], [[0.0, 120.0], [50.0, 0.0]]]

    selection, times, keys = _estimated_screening(monkeypatch, loadings, always=("G",))

    assert dict(selection) == {times[1]: set(keys)}, "one study time, the generator outage with all others"
    [topology] = selection.groups
    assert (topology["side"], topology["moments"], topology["estimable"]) == (0, times, 2)
    assert topology["always"] == [keys[2]] and topology["unusable"] == []
    assert topology["ranking"] == [times[1], times[2], times[0]] and topology["chosen"] == [times[1]]
    value, _excess, outage, element = topology["scores"][times[1]]
    assert (value, outage, element) == (130.0, keys[0], "L1")


def test_the_worst_study_time_is_chosen_even_far_below_the_limit(monkeypatch):
    selection, times, keys = _estimated_screening(monkeypatch, [[[0.0, 20.0], [5.0, 0.0]], [[0.0, 30.0], [5.0, 0.0]]])
    assert dict(selection) == {times[1]: set(keys)}


def test_a_study_time_without_flows_is_never_the_worst_and_is_named(monkeypatch):
    selection, times, keys = _estimated_screening(
        monkeypatch, [[[0.0, 200.0], [5.0, 0.0]], [[0.0, 30.0], [5.0, 0.0]]], unusable=(0,))
    assert dict(selection) == {times[1]: set(keys)}
    assert selection.groups[0]["unusable"] == [times[0]]


def test_without_any_flow_result_every_study_time_of_the_topology_is_calculated(monkeypatch):
    selection, times, keys = _estimated_screening(
        monkeypatch, [[[0.0, 20.0], [5.0, 0.0]], [[0.0, 30.0], [5.0, 0.0]]], unusable=(0, 1))
    assert dict(selection) == {moment: set(keys) for moment in times}
    assert selection.groups[0]["chosen"] == times


def test_the_evaluation_passes_on_what_the_estimate_picked_and_the_names_of_the_outages():
    analysis, records, plan, *_ = _scenario()
    entry = n1_calculate.calculate_n1_case(analysis, plan, {"background": [], "assessments": ["n-0", "n-1", "(n-1)'"]},
                                           records, GRID, [], True, {})
    entry.update(estimated={START: 1}, estimate_trace=[{"level": "n-1"}], names={"k": "Outage K"})
    result = n1_evaluate.evaluate_n1_case(entry, plan, {})
    assert (result["estimate_trace"], result["names"]) == ([{"level": "n-1"}], {"k": "Outage K"})


def test_the_dc_time_series_calculates_nothing_in_ac_and_does_not_fall_back_to_it():
    asked = []

    def screen(method, times, levels, _plan):
        asked.append((method, [level for level, _keys in levels], len(times)))
        return {"elements": []}

    analysis, _plan, _outages, entry, _messages = _screened_case(screen, "T")
    assert not analysis.runs and asked == [("T", ["n-1", "(n-1)'"], asked[0][2])]
    assert (entry["status"], entry["times"], entry["method"]) == ("NOT EVALUATED", 0, "T")
    assert entry["dc_series"] == {"elements": []} and entry["reason"] == oa_config.N1_ESTIMATE_ONLY_TEXT

    def failing(*_arguments):
        raise RuntimeError("no result")

    analysis, _plan, _outages, entry, _messages = _screened_case(failing, "T")
    assert not analysis.runs and "no result" in entry["reason"] and "dc_series" not in entry


def _parallel_lines(monkeypatch, sides, broken=()):
    """estimate_time_series over three equal parallel lines of 100 MVA carrying 150 MW together, one generator
    outage without estimate and one planned outage of line L2; `sides` = the levels to estimate."""
    numpy = pytest.importorskip("numpy")
    pytest.importorskip("scipy")
    lines = [Obj(name, "ElmLne") for name in ("L0", "L1", "L2")]
    generator = Obj("G", "ElmSym")
    outages = [(Obj("fail " + element.loc_name, "ComOutage"), [element]) for element in lines + [generator]]

    def network(_app, branches, switched_off):
        modelled = [line for line in branches if pf_objects.object_key(line) not in switched_off]
        return modelled, [(0, 1)] * len(modelled), 2, [0.1] * len(modelled), [100.0] * len(modelled)

    def flows(_study_case, _qds, branches, moments, step, _keys, _records):
        rows = int(round((max(moments) - min(moments)) / step)) + 1
        p = numpy.full((rows, len(branches)), 150.0 / len(branches))
        unusable = numpy.array([row in broken for row in range(rows)])
        return min(moments), p, numpy.zeros_like(p), p.copy(), unusable

    monkeypatch.setattr(n1_screening, "contingency_equipment", lambda _command: outages)
    monkeypatch.setattr(n1_screening, "network_model", network)
    monkeypatch.setattr(n1_screening, "_n0_flows", flows)
    app = types.SimpleNamespace(GetCalcRelevantObjects=lambda kind: lines if kind == "*.ElmLne" else [])
    key = pf_objects.object_key(lines[2])
    records = [{"key": "O1", "component_keys": [key]}]
    levels = [(level, set() if level == "n-1" else {"O1"}) for level in sides]
    return n1_time_series.estimate_time_series(app, None, object(), None, [START, START + H, START + 2 * H], H, levels,
                                               records, {"O1": (None, None)}, [])


def test_the_dc_time_series_compares_each_element_after_the_same_outage_at_the_same_time(monkeypatch):
    found = _parallel_lines(monkeypatch, ("n-1", "(n-1)'"), broken=(1,))

    assert (found["study_times"], found["evaluated_times"], found["unusable_times"]) == (3, 2, 1)
    assert found["topologies"] == [1, 1] and found["times_over"] == [0, 2]
    # without the planned outage 50 + 50 % of 50 = 75 %; with it 75 + 75 = 150 %; L2 is switched off in (n-1)'
    assert [row["element"] for row in found["elements"]] == ["L0", "L1"]
    row = found["elements"][0]
    assert (row["status"], row["times"], row["new_times"], row["limit"]) == ("NEW", 2, 2, 100.0)
    before, after = row["sides"]
    assert (round(before["value"], 3), before["times_over"], before["outage"]) == (75.0, 0, "fail L1")
    assert (round(after["value"], 3), after["times_over"], after["outage"]) == (150.0, 2, "fail L1")
    assert [(item["outage"], item["why"], item["levels"]) for item in found["not_estimated"]] == [
        ("fail G", n1_time_series.NO_MODEL, ["n-1", "(n-1)'"])]
    text = " ".join(line for line, _warning in n1_time_series.series_lines(found))
    assert "2 element(s) newly beyond the limit: L0, L1" in text and "not evaluated: fail G" in text


def test_the_dc_time_series_of_one_side_names_what_is_beyond_its_limit(monkeypatch):
    found = _parallel_lines(monkeypatch, ("(n-1)'",))

    assert found["levels"] == ["(n-1)'"] and found["times_over"] == [3]
    assert [row["status"] for row in found["elements"]] == ["EXCEEDED", "EXCEEDED"]
    assert all(row["new_times"] == 0 and len(row["sides"]) == 1 for row in found["elements"])


def test_a_flow_estimate_ranks_only_what_the_report_assesses(monkeypatch):
    numpy = pytest.importorskip("numpy")
    foreign, mine, failing = (Obj(name, "ElmLne") for name in ("Foreign", "Mine", "K"))
    p = numpy.array([[150.0, 40.0, 40.0], [90.0, 90.0, 60.0]])      # Mine after K: 60 %, then 120 %

    def walk(*_arguments, **_options):
        yield {"side": 0, "moments": [START, START + H], "modelled": [foreign, mine, failing], "outages": {"K": 2},
               "lodf": numpy.array([[-1, 0, 0.0], [0, -1, 0.5], [0, 0.5, -1]]), "rating": [100.0] * 3,
               "limits": [100.0] * 3, "always": set(), "every": [(failing, [failing])], "first": START, "p": p,
               "q": numpy.zeros_like(p), "loading": p, "unusable": numpy.zeros(2, bool)}

    def chosen(assessed):
        monkeypatch.setattr(n1_screening, "element_in_scope", lambda branch: branch in assessed)
        found = n1_screening.screen_n1_e(None, None, None, None, [START, START + H], H, [set()], [], {}, [])
        return sorted(found), found.groups[0]["scores"][START + H][3], found.groups[0]["worked"][0][1]

    monkeypatch.setattr(n1_screening, "lodf_topologies", walk)
    assert chosen([mine, failing]) == ([START + H], "Mine", "Mine")
    assert chosen([foreign, mine, failing])[0] == [START]
    assert chosen([])[0] == [START], "without an assessed line or transformer every one counts"


def test_full_ac_is_written_into_a_kept_analysis_that_was_switched_to_dc():
    analysis, records, _plan, *_ = _scenario()
    analysis.iopt_Linear = 1
    n1_sweep.run_n1_sweep(analysis, [START], H, set(), records, [], "test")
    assert analysis.methods == [0] and analysis.iopt_Linear == 1, "calculated in AC, then restored"


class HourlyBase(Analysis):
    """A screening whose DC base case is loaded differently in every run: `bases` in %, the last one for all further."""
    bases = (90.0,)

    def Execute(self):
        self.dc_base = self.bases[min(len([each for each in self.methods if each == 3]), len(self.bases) - 1)]
        return super().Execute()


def _screened_sweep(bases, absolute=None):
    plain, records, _plan, outages, planned = _scenario()
    analysis = HourlyBase(outages, list(planned), plain._lines)
    analysis.bases = bases
    found = n1_sweep.run_n1_sweep(analysis, [START], H, set(), records, [], "test", native=True, absolute=absolute)
    return found, [seen[2] for seen in analysis.screen_seen], analysis.methods


def test_a_raised_screening_limit_is_not_inherited_by_a_base_case_that_needs_less():
    assert _screened_sweep((90.0,), 130.0)[0]["screening"] == {"limit": 100.0, "absolute": 100.0}
    assert _screened_sweep((90.0,), 130.0)[1] == [130.0, 100.0]
    assert _screened_sweep((104.5,), 130.0)[1] == [130.0, 106.0]
    assert _screened_sweep((128.5,), 130.0)[1] == [130.0], "needed here as well: no further run"
    assert _screened_sweep((90.0,))[1] == [100.0]


def test_raising_the_screening_limit_ends_even_when_the_base_case_grows_with_every_run():
    found, limits, methods = _screened_sweep([100.0 + 10 * number for number in range(50)])
    assert limits == [100.0, 101.0, 111.0, 121.0], "raised three times at most"
    assert methods == [3, 3, 3, 3, 0] and found["screening"] == n1_sweep.NOTHING_SCREENED, "then full AC"


def test_a_raised_screening_limit_makes_the_result_incomplete(run_state):
    _analysis, study, found, _logger, plans, request = _screened_cases("ab")
    for entries in (found, _evaluated_again(study, plans, request)):
        assert "raised to 130 %" in entries["CA"]["incomplete"] and "may be missing" in entries["CA"]["summary"]
        assert "incomplete" not in entries["CB"]


@pytest.mark.parametrize("sides, cause", [
    (("scenario",), "the load flow of the contingency did not converge in (n-1)'"),
    (("reference",), "the load flow of the contingency did not converge in n-1"),
    (("reference", "scenario"), "the load flow of the contingency did not converge"),
    ((), core_comparison_n1.CUT_OFF_REASON)])
def test_the_cause_of_a_missing_value_names_the_side_that_did_not_converge(sides, cause):
    def data(side):
        lost = side in sides or (not sides and side == "scenario")
        return {"times": {START: {} if lost else {("C1", "L1", "loading"): 90.0}}, "present": {START: {"C1"}},
                "absent": {START: {("C1", "L1", "loading")} if lost else set()},
                "nonconverged": {START: {"C1"}} if side in sides else {}, "elements": {"L1": "L1"},
                "contingencies": {"C1": "C1"}, "categories": {"L1": "line"}, "nominal_kv": {}, "grids": {},
                "recording_limits": {"loading": (80.0,), "voltage": (0.95, 1.05)}}
    reference, scenario = data("reference"), data("scenario")
    worst = core_comparison_n1.compare_n1(reference, scenario)["elements"]["L1", "loading"]["worst"]
    assert worst["status"] == "NOT_EVALUATED" and any(reason.endswith(cause) for reason in worst["reasons"])
    statistics = core_statistics.compare_scenario("r", "c", n1_results.LoadedSweep(reference),
                                                  n1_results.LoadedSweep(scenario), [START])
    assert [(row["status"], row["cause"]) for row in statistics["quality"]] == [("NOT_EVALUATED", cause)]


# --- equipment that is switched on one step after the end of its outage ------------------------------
class LateSwitching(Analysis):
    """PowerFactory keeps equipment off at the end of its outage, too: no row for its contingency, no value for it. A study
    time without any contingency still holds its base case, in the first and the last row."""

    def Execute(self):
        for fs in self._planned:
            fs.endtime += 1
        try:
            code = super().Execute()
        finally:
            for fs in self._planned:
                fs.endtime -= 1
        columns = [(line, "c:loading") for line in self._lines]
        self.p_rescnt = Folder([sub if sub.GetNumberOfRows() else Sub(
            sub.cnttime, [None, None], columns, {(0, column): (0, 90.0) for column in range(len(columns))})
            for sub in self.p_rescnt.GetContents()])
        return code


@pytest.mark.parametrize("method", ["full", "P"])
def test_at_the_end_of_an_outage_the_contingency_of_its_equipment_is_not_applicable(run_state, method):
    lines = [Obj(name, "ElmLne") for name in ("L1", "L2", "L3")]
    outages = [Obj("C" + line.loc_name[1], "ComOutage", outserv=0, element=line) for line in lines]
    for outage in outages:
        outage.GetObject = (lambda index, element=outage.element: element if index == 0 else None)
    first, one = _planned("FS1", lines[0], START, START + 2 * H)
    second, two = _planned("FS2", lines[1], START + H, START + 5 * H)
    _study, found, _logger = _calculated(LateSwitching(outages, [first, second], lines), [one, two], [_case_of(one, two)],
                                         {"background": [], "assessments": PRIME}, {"n1_method": method})
    entry = found["C1"]
    assert "FAILED" not in entry["comparison"]["counts"] and entry["comparison"]["counts"]["NOT_APPLICABLE"]
    assert not entry["statistics"]["coverage"]["balance"]["cells"]["failed"]


def test_a_missing_row_at_another_time_still_fails():
    off = [({"L1"}, (0.0, H))]
    elements = {"C1": {"L1"}, "C2": {"L2"}}
    found = core_operation.n1_not_in_operation(elements, off, [0.0, H, 2 * H], present={0.0: set(), H: set(), 2 * H: set()})
    assert found == {0.0: {"C1"}, H: {"C1"}, 2 * H: frozenset()}
    assert core_operation.n1_not_in_operation(elements, off, [H], present={H: {"C1", "C2"}}) == {H: frozenset()}, "it is back"


# --- without the n-0 reference the n-1 reference shows when equipment is not in operation ------------
def test_without_ref_n1_shows_which_equipment_is_not_in_operation_at_a_time(run_state):
    def data(lacking):
        contingencies = {"C1", "C2", "C3"}
        return {"times": dict.fromkeys(times, {}), "elements": {"L1": "L1", "L2": "L2", "L3": "L3"},
                "present": {moment: contingencies for moment in times}, "nonconverged": {times[1]: {"C3"}},
                "absent": {moment: {(c, e, "loading") for c, e in found} for moment, found in zip(times, lacking)}}
    times = [START, START + H, START + 2 * H]
    elements_of = {"C1": {"L1"}, "C2": {"L2"}, "C3": {"L3"}}
    own = {("C1", "L1"), ("C2", "L2"), ("C3", "L3")}
    l2_off = {("C1", "L2"), ("C3", "L2")}
    never = {(c, "L3") for c in ("C1", "C2")}
    core_operation.OFFLINE.clear()
    try:
        core_operation.set_offline_from_n1(data([own | l2_off | never, own | l2_off | never, own | never]), elements_of, times)
        assert core_operation.OFFLINE == {"L2": [(times[0], times[1])]}, "L1 is in operation; L3 never has a value: open"
        core_operation.set_offline_from_n1(data([own | l2_off | never, own | l2_off | never, own | never]), elements_of, times)
        assert core_operation.OFFLINE["L2"] == [(times[0], times[1])], "another case with the same times adds nothing"
    finally:
        core_operation.OFFLINE.clear()


# --- a long evaluation says how far it is -------------------------------------------------------------
def test_a_long_step_says_how_far_it_is_and_a_short_one_nothing(run_state, monkeypatch):
    clock, said = [0.0], []
    monkeypatch.setattr(oa_state.time, "monotonic", lambda: clock[0])

    def steps(seconds):
        for item in oa_state.with_progress(range(10), "comparing"):
            clock[0] += seconds
            yield item
    assert list(steps(20)) == list(range(10)), "nobody listens"
    monkeypatch.setitem(oa_state.RUN_CONTEXT, "say", said.append)
    assert list(steps(1)) == list(range(10)) and said == []
    assert list(steps(20)) == list(range(10))
    assert said[0] == "Still comparing: 2 of 10 study times after 40 s." and len(said) == 4
    assert n1_run.n1_message_level(said[0]) == LOG_STANDARD


# --- before the calculation ----------------------------------------------------------------------------
def test_a_comparison_that_will_not_fit_into_the_memory_is_said_before_and_calculated_all_the_same(run_state, monkeypatch):
    def run():
        analysis, records, plan, *_ = _scenario()
        request = {"background": [], "assessments": PRIME}
        _study, found, logger = _calculated(analysis, records, [plan], request, {"n1_method": "full"})
        return found["C1"]["status"], [text for level, text in logger.lines if level == "WARNING" and "of memory" in text]
    assert run() == ("EVALUATED", [])
    monkeypatch.setattr(run_size, "available_memory_bytes", lambda: 100)
    status, warnings = run()
    assert status == "EVALUATED" and len(warnings) == 1
    assert "2 study times x 3 contingencies x 3 elements" in warnings[0]


def test_a_load_flow_method_that_cannot_be_read_is_a_warning(run_state):
    class Older(Analysis):
        def Execute(self):
            self.iopt_Linear = 0
            code = super().Execute()
            del self.iopt_Linear
            return code
    first, records, _plan, *_ = _scenario()
    analysis = Older(first._outages, first._planned, first._lines)
    del analysis.iopt_Linear
    found = n1_sweep.run_n1_sweep(analysis, [START], H, set(), records, [], "the run")
    assert [note for note in found["notes"] if "load flow method [iopt_Linear]" in note] and len(analysis.runs) == 1
