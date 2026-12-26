from __future__ import annotations

import getpass
import json
import time
import re
import sqlite3
import sys
import types
from datetime import datetime
from pathlib import Path

import pytest


from _paths import REPORTS, START_SCRIPT, package_reloaded, package_source, report_tree
from outage_assessment import config as oa_config
from outage_assessment import contract
from outage_assessment import settings
from outage_assessment import state as oa_state
from outage_assessment import values as oa_values
from outage_assessment import version
from outage_assessment.app import main as app_main
from outage_assessment.app import request as app_request
from outage_assessment.app import run as app_run
from outage_assessment.core import cases as core_cases
from outage_assessment.core import compare as core_compare
from outage_assessment.core import comparison_n1 as core_comparison_n1
from outage_assessment.core import judgement as core_judgement
from outage_assessment.core import operation as core_operation
from outage_assessment.core import series as core_series
from outage_assessment.gui import editor as gui_editor
from outage_assessment.gui import qt as gui_qt
from outage_assessment.gui import window as gui_window
from outage_assessment.html_report import launch as html_launch
from outage_assessment.pf import columns as pf_columns
from outage_assessment.pf import objects as pf_objects
from outage_assessment.pf import outages as pf_outages
from outage_assessment.pf import restore as pf_restore
from outage_assessment.planning import case_config as planning_case_config
from outage_assessment.planning import requests as planning_requests
from outage_assessment.qds import extract as qds_extract
from outage_assessment.qds import period as qds_period
from outage_assessment.qds import recording as qds_recording
from outage_assessment.qds import run_size as qds_run_size
from outage_assessment.qds import store as qds_store
from outage_assessment.report import cases as report_cases
from outage_assessment.report import payload as report_payload
from outage_assessment.report import publish as report_publish
from outage_assessment.runtime import errors as runtime_errors
from outage_assessment.runtime import folders as runtime_folders
from outage_assessment.runtime import logger as runtime_logger
from outage_assessment.runtime import stats as runtime_stats


@pytest.fixture(autouse=True)
def _assess_every_element(monkeypatch, tmp_path):
    """Fake elements belong to no grid; only the scope tests choose D7. No dialog opens."""
    # Log content of every level is checked here; the filter itself is tested in test_log_levels.py.
    monkeypatch.setattr(oa_config, "LOG_LEVEL", "diagnostic")
    oa_state.reset_run_context()
    monkeypatch.setattr(oa_config, "CASE_SOURCE", "per_outage")
    monkeypatch.setattr(oa_config, "CASE_CONFIG_DIR", str(tmp_path / "cases"))
    monkeypatch.setattr(app_run, "start_html_report", lambda *args: "report.html")
    # The IntVec a run creates for column reads; direct calls of collect_series use it too.
    buffer = PFObject("OutageAssessment_column_buffer", "IntVec")
    monkeypatch.setattr(pf_columns, "COLUMN_BUFFER", buffer)


class PFObject:
    def __init__(self, name, kind, **attributes):
        self.loc_name = name
        self.kind = kind
        self.desc = attributes.pop("desc", "")
        self.__dict__.update(attributes)

    def GetClassName(self):
        return self.kind

    def GetFullName(self):
        return "Project\\{}\\{}.{}".format(self.kind, self.loc_name, self.kind)

    def GetContents(self, *_args):
        return []


# The acceptance project's first outage: 2014-01-01 00:00:00 to 23:59:59 local.
OUTAGE_START = 1388530800
OUTAGE_END = 1388617199
# ComStatsim declares 2014-01-01 00:00 to 2014-01-05 00:00 for that project.
PERIOD_START = 1388530800
PERIOD_END = 1388876400


class PlannedOutage(PFObject):
    """IntPlannedout as PowerFactory 2026 exposes it: data, no Apply method."""

    def __init__(self, name, *, disabled=False, equipment=None,
                 starttime=OUTAGE_START, endtime=OUTAGE_END):
        super().__init__(name, "IntPlannedout", outserv=1 if disabled else 0)
        self.starttime = starttime
        self.endtime = endtime
        self.priority = 1
        self.components = list(equipment or ())


class ElmRes(PFObject):
    def __init__(self, name="Configured QDS Result"):
        super().__init__(name, "ElmRes")
        self.deleted = False
        self.time = PFObject("Time", "SetTime")
        self.line = PFObject("Line A", "ElmLne", outserv=0, uknom=110)
        self.term = PFObject("Bus A", "ElmTerm", outserv=0, uknom=110)
        self.variables = ("b:tnow", "c:loading", "m:u", "m:phiu")
        self.objects = (self.time, self.line, self.term, self.term)
        self.units = ("h", "%", "p.u.", "deg")
        self.columns = ([0.0, 1.0], [90.0, 110.0], [0.96, 0.94], [0.0, 2.0])
        self._record_convergence()

    def _record_convergence(self):
        """b:noconv = 0 at every step: the script assesses only steps that carry the flag."""
        self.variables = tuple(v for v in self.variables if v != "b:noconv") + ("b:noconv",)
        self.objects = self.objects[:len(self.variables) - 1] + (PFObject("Quasi-Dynamic Simulation", "ComStatsim"),)
        self.units = self.units[:len(self.variables) - 1] + ("",)
        self.columns = self.columns[:len(self.variables) - 1] + ([0] * len(self.columns[0]),)

    def clone(self):
        return ElmRes(self.loc_name)

    def GetContents(self, pattern="*", *_recursive):
        """As in PowerFactory, the result object holds its variable selection: one IntMon per class."""
        if pattern != "*.IntMon":
            return []
        return [PFObject(kind, "IntMon", classnm=kind, vars=[variable]) for kind, variable in qds_recording.DEFAULT_VARIABLES]

    def Load(self):
        return None

    def Release(self):
        return None

    def Delete(self):
        self.deleted = True
        return None

    def GetNumberOfRows(self):
        return 2

    def GetNumberOfColumns(self):
        return len(self.columns)

    def GetVariable(self, column):
        return self.variables[column]

    def GetObject(self, column):
        return self.objects[column]

    def GetUnit(self, column):
        return self.units[column]

    def GetColumnValues(self, vector, column):
        """As PowerFactory: fills the IntVec `vector` (attribute V) with the whole column and returns 0."""
        if pf_objects.class_name(vector) != "IntVec":
            raise TypeError("PowerFactory requires an IntVec argument")
        vector.V = list(self.columns[column])
        return 0

    def FindColumn(self, variable):
        return self.variables.index(variable)


class ImplicitTimeElmRes(ElmRes):
    """QDS result whose time scale is addressed through column -1."""

    def __init__(self):
        super().__init__()
        self.variables = ("c:loading", "m:u", "m:phiu")
        self.objects = (self.line, self.term, self.term)
        self.units = ("%", "p.u.", "deg")
        self.columns = ([90.0, 110.0], [0.96, 0.94], [0.0, 2.0])
        self._record_convergence()
        self.scale = [0.0, 1.0]

    def GetValue(self, row, column):
        if column == -1:
            return self.scale[row]
        return self.columns[column][row]

    def GetUnit(self, column):
        if column == -1:
            return "h"
        return super().GetUnit(column)

    def GetColumnValues(self, *_args):
        raise TypeError("PowerFactory requires an IntVec argument")

    def FindColumn(self, *_args):
        return -1


class StudyCase(PFObject):
    def __init__(self):
        super().__init__("Study", "IntCase")
        self.copies = []

    def AddCopy(self, result):
        copy = result.clone()
        self.copies.append(copy)
        return copy

    def CreateObject(self, kind, name):
        """Only the column buffer (IntVec) is created here; anything else must use AddCopy."""
        assert kind == "IntVec", kind
        vector = PFObject(name, kind)
        vector.deleted = False
        vector.Delete = lambda: setattr(vector, "deleted", True)
        self.buffers = getattr(self, "buffers", []) + [vector]
        return vector

    def GetContents(self, pattern="*", *_recursive):
        return [copy for copy in self.copies if pattern in ("*", "*." + copy.kind)]


class StudyTime(PFObject):
    def __init__(self):
        super().__init__("Study Time", "SetTime", cDate=20140501, cTime=0)


class QDS(PFObject):
    def __init__(self, result, study_time, failure=None):
        super().__init__(
            "Configured QDS", "ComStatsim", results=result,
            calcPeriod=4, stepSize=1, stepUnit=2, iEnableParal=0,
            iopt_net=0, iopt_at=1, iopt_maint=0,
            startTime=PERIOD_START, endTime=PERIOD_END,
        )
        self.study_time = study_time
        self.failure = failure
        self.execute_calls = 0
        self.start_times = []
        self.outage_options = []
        self.outages = []
        self.active_outages = []

    def Execute(self):
        self.execute_calls += 1
        self.active_outages.append(
            [item.loc_name for item in self.outages if item.outserv == 0])
        self.start_times.append((self.study_time.cDate, self.study_time.cTime))
        self.outage_options.append(self.iopt_maint)
        self.study_time.cDate = 20140531
        self.study_time.cTime = 23000000
        if self.failure:
            raise self.failure
        return 0


class Report(PFObject):
    def __init__(self):
        super().__init__("Outage Assessment", "IntReport")
        self.reset_calls = 0
        self.tables = {}

    def Reset(self):
        self.reset_calls += 1
        self.tables = {}

    def CreateTable(self, name):
        self.tables[name] = {"fields": {}, "values": {}}

    def CreateField(self, table, field, field_type):
        self.tables[table]["fields"][field] = field_type

    def SetValue(self, table, field, row, value):
        self.tables[table]["values"][row, field] = value


class Script(PFObject):
    def __init__(self, parent):
        super().__init__("Run Outage Assessment", "ComPython")
        self.parent = parent
        self.created = []

    def CreateObject(self, kind, name):
        vector = PFObject(name, kind)
        vector.deleted = False
        vector.Delete = lambda: setattr(vector, "deleted", True)
        self.created.append(vector)
        return vector

    def GetParent(self):
        return self.parent


class App:
    def __init__(self, outages=(), qds_failure=None):
        self.study = StudyCase()
        self.report = Report()
        self.script = Script(self.report)
        self.original_result = ElmRes()
        self.study_time = StudyTime()
        self.qds = QDS(self.original_result, self.study_time, qds_failure)
        self.project = PFObject("Model", "IntPrj")
        self.outage_folder = PFObject("Outages", "IntPrjfolder")
        self.outages = list(outages)
        self.qds.outages = self.outages
        self.messages = []
        self.outage_folder.GetContents = self._outage_contents
        self.project.GetContents = self._outage_contents

    def _outage_contents(self, pattern, *_args):
        return [item for item in self.outages if pattern.endswith(item.kind)]

    def PrintPlain(self, message):
        # A long message arrives wrapped over several lines; the tests read it as one line.
        self.messages.append(re.sub(r"\s*\n\s*", " ", message))

    def GetCurrentScript(self):
        return self.script

    def GetActiveStudyCase(self):
        return self.study

    def GetActiveProject(self):
        return self.project

    def GetProjectFolder(self, key):
        return self.outage_folder if key == "outage" else None

    def GetFromStudyCase(self, name):
        if name == "ComStatsim":
            return self.qds
        if name == "SetTime":
            return self.study_time
        return None

    def GetCalcRelevantObjects(self, pattern, *_args):
        return list(getattr(self, "relevant", {}).get(pattern[2:], []))


def test_table_contract_is_single_versioned_contract_seven():
    assert re.fullmatch(r"\d+\.\d+\.\d+", version.PUBLISHER_VERSION)
    assert oa_config.TEMPLATE_VERSION == "7.6.0"
    assert oa_config.DATA_CONTRACT_VERSION == "7.6"
    # No field name carries a digit: tables with such fields were missing from the PowerFactory report database.
    assert not [field for _, fields in contract.TABLES for field, _ in fields if any(char.isdigit() for char in field)]
    assert not [name for name, _ in contract.TABLES if any(char.isdigit() for char in name)], "nor table names"
    assert len(contract.TABLES) == 51
    # Contract 7.0: the statistics of the reporting core for the main (H02-H10) and the detail report (D01-D12).
    for name in ("ScriptedCaseStatistics", "ScriptedCaseStatusCounts", "ScriptedCoverage", "ScriptedScope", "ScriptedOutageWindows",
                 "ScriptedReferenceFindings", "ScriptedCriticalLines", "ScriptedCriticalTransformers", "ScriptedCriticalNodes",
                 "ScriptedDetailLines", "ScriptedDetailTransformers", "ScriptedDetailVoltageLow", "ScriptedDetailVoltageHigh",
                 "ScriptedClassificationMatrix", "ScriptedContingencyRegister",
                 "ScriptedContingencyRanking", "ScriptedContingencyEvents", "ScriptedContingencyEpisodes", "ScriptedQualityRegister",
                 "ScriptedTimeCriticality", "ScriptedTimeMatrix", "ScriptedNminusHours", "ScriptedAssessmentSettings", "ScriptedResultProvenance"):
        assert name in dict(contract.TABLES)
    tables = dict(contract.TABLES)
    for name in ("ScriptedCases", "ScriptedCaseComparison", "ScriptedCalculationRuns",
                 "ScriptedCaseCounts", "ScriptedAppendixLine", "ScriptedTopLinesByCase"):
        assert name in tables
    # The two-case outputs of earlier contracts and the LODF ranking are gone.
    for removed in ("ScriptedPlannedOutages", "ScriptedLoadingRanking",
                    "ScriptedOverview", "ScriptedVoltageViolations",
                    "ScriptedTrendLineLoading", "ScriptedLodfRanking", "ScriptedRadar", "ScriptedTrendMostLoaded",
                    "ScriptedTrendLargestDelta", "ScriptedContingencyCases", "ScriptedContingencyCounts",
                    "ScriptedContingencyFindings", "ScriptedContingencySkipped", "ScriptedReferenceExceeded"):
        assert removed not in tables
    assert "lodf_text" not in dict(tables["ScriptedReportMeta"])
    assert "coverage_statement" in dict(tables["ScriptedReportMeta"])
    assert "generated_by" in dict(tables["ScriptedReportMeta"])
    assert "run_mode" in dict(tables["ScriptedReportMeta"])
    # The cover shows no Study ID; both reports carry the run ID.
    assert "study_id" not in dict(tables["ScriptedReportMeta"]) and "run_id" in dict(tables["ScriptedReportMeta"])
    # Only what a template prints is declared and written; the script's own figures stay unpublished.
    assert "ScriptedClassificationCounts" not in tables and "new_events" not in dict(tables["ScriptedCaseStatistics"])
    assert "case_d_text" not in dict(tables["ScriptedDetailLines"]) and "case_f_text" in dict(tables["ScriptedCriticalLines"])


def test_reference_runs_without_and_every_outage_runs_as_its_own_case(monkeypatch):
    outages = (PlannedOutage("Outage A"), PlannedOutage("Outage B"),
               PlannedOutage("Outage C", disabled=True))
    app = App(outages)
    monkeypatch.setattr(oa_config, "RUN_REFERENCE_CASE", True)
    monkeypatch.setattr(getpass, "getuser", lambda: "operator")

    counts = app_run.execute_outage_assessment(app)

    assert app.qds.execute_calls == 3
    # REF is free of planned outages; each outage case has the option on.
    assert app.qds.outage_options == [0, 1, 1]
    # PowerFactory sees exactly one outage as active per outage case.
    assert app.qds.active_outages[1:] == [["Outage A"], ["Outage B"]]
    assert app.qds.iopt_maint == 0, "the original option value must come back"
    assert [item.outserv for item in outages] == [0, 0, 1], \
        "every 'Ignored' flag must come back"
    assert app.qds.start_times == [(20140501, 0)] * 3
    assert app.qds.results is app.original_result
    # Every case keeps its own result object in the study case.
    assert not any(copy.deleted for copy in app.study.copies)
    names = [copy.loc_name for copy in app.study.copies]
    assert len(names) == 3 and len(set(names)) == 3
    assert [name.rsplit("_", 1)[-1] for name in names] == ["REF", "OUT01", "OUT02"]
    assert all(name.startswith("OA_") and len(name) <= 40 for name in names)
    runs = app.report.tables["CalculationRuns"]["values"]
    assert [runs[index, "result_object"] for index in range(3)] == names
    assert (app.study_time.cDate, app.study_time.cTime) == (20140501, 0)
    assert app.report.reset_calls == 1
    assert counts["ScriptedCases"] == 4  # REF, two outage cases, one skipped
    values = app.report.tables["ReportMeta"]["values"]
    assert values[0, "generated_by"] == "operator"
    assert values[0, "run_mode"] == "REFERENCE + PLANNING CASES"
    assert any("REF · Reference: calculating (quasi-dynamic simulation)" in line
               for line in app.messages)
    # The ComStatsim settings as one block of names and values.
    found = [re.match(r"^\[OA [^\]]+\]\s+(.+?) \.{3,} (.*)$", line) for line in app.messages]
    fields = {match.group(1): match.group(2) for match in found if match}
    assert fields["Kind of time period [calcPeriod]"] == "4"
    assert fields["Time step [stepSize, stepUnit]"] == "1 h"
    assert fields["Planned outages [iopt_maint]"] == "0"
    assert fields["Simulated period"].startswith("2014-01-01 00:00 .. 2014-01-05 00:00 [startTime .. endTime")
    assert fields["Initial study time"] == "2014-05-01 00:00:00"
    assert any("Calculation options: iopt_at=1, iopt_maint=0, iopt_net=0" in line
               for line in app.messages)
    cases = app.report.tables["Cases"]["values"]
    assert [cases[index, "case_name"] for index in range(4)] == [
        "Reference", "Outage A", "Outage B", "Outage C"]
    assert cases[3, "assessment"] == oa_config.ASSESSMENT_SKIPPED


def test_the_html_report_of_a_complete_run_is_written_to_the_default_folder(monkeypatch, tmp_path):
    """From the calculation to the finished file in the study's default folder."""
    app = App((PlannedOutage("Outage A"),))
    monkeypatch.setattr(oa_config, "RUN_REFERENCE_CASE", True)
    reports = tmp_path / "LocalData" / "Outage-Assessments"
    target = reports / "Winter_2027"
    work = tmp_path / "report-work"
    monkeypatch.setattr(runtime_folders, "REPORTS_FOLDER", str(reports))
    monkeypatch.setattr(app_run, "start_html_report", html_launch.start_html_report)
    monkeypatch.setattr(html_launch, "work_folder", lambda: str(work))
    monkeypatch.setattr(html_launch, "ENVIRONMENT", str(tmp_path / "report_env"))
    ask = app_request.obtain_case_request
    monkeypatch.setattr(app_request, "obtain_case_request", lambda *values: dict(ask(*values), study_name="Winter 2027"))

    counts = app_run.execute_outage_assessment(app)

    assert counts["ScriptedCases"] == 2 and app.report.reset_calls == 1
    deadline = time.monotonic() + 60
    # The program removes the saved tables last.
    while time.monotonic() < deadline and not (list(target.glob("*.html")) and not list(work.glob("*.json"))):
        time.sleep(0.05)
    report, = target.glob("*.html")
    assert any(report.name in line for line in app.messages)
    data = re.search(r'id="data">(.*?)</script>', report.read_text(encoding="utf-8"), re.S).group(1)
    data = json.loads(data)
    assert {name: len(table["rows"]) for name, table in data["tables"].items()} == counts
    assert report.name.startswith("Winter_2027_") and data["study"] == "Winter 2027"
    reference, case = data["profiles"]["runs"]
    assert reference["reference"] and not case["reference"]
    assert set(case["elements"]) == set(reference["elements"]) and case["courses"]
    # The kept results carry the study: shortened in the name, in full in the description.
    assert all(re.match(r"OA_\d{6}-\d{6}_Winter-20_(REF|OUT)", copy.loc_name) for copy in app.study.copies)
    assert all("; study Winter 2027" in copy.desc[0] for copy in app.study.copies)


def test_direct_mode_with_no_outage_in_scope_does_not_calculate(monkeypatch):
    app = App((PlannedOutage("Disabled", disabled=True),))
    monkeypatch.setattr(oa_config, "RUN_REFERENCE_CASE", False)

    counts = app_run.execute_outage_assessment(app)

    assert app.qds.execute_calls == 0
    assert app.qds.results is app.original_result
    assert app.qds.iopt_maint == 0
    assert counts["ScriptedCases"] == 1  # only the skipped outage is listed
    values = app.report.tables["ReportMeta"]["values"]
    assert values[0, "run_mode"] == (
        "NO CALCULATION - NO PLANNING CASE TO CALCULATE")


def test_reference_failure_still_restores_option_and_result_binding(monkeypatch):
    outage = PlannedOutage("Outage")
    app = App((outage,), qds_failure=RuntimeError("solver stopped"))
    monkeypatch.setattr(oa_config, "RUN_REFERENCE_CASE", True)

    with pytest.raises(runtime_errors.OutageAssessmentError, match="solver stopped"):
        app_run.execute_outage_assessment(app)

    assert app.qds.iopt_maint == 0
    assert outage.outserv == 0
    assert app.qds.results is app.original_result
    assert (app.study_time.cDate, app.study_time.cTime) == (20140501, 0)


def test_failed_outage_case_is_reported_and_state_is_restored(monkeypatch):
    outages = (PlannedOutage("Outage A"), PlannedOutage("Outage B"))
    app = App(outages)
    monkeypatch.setattr(oa_config, "RUN_REFERENCE_CASE", True)
    real_execute = app.qds.Execute

    def execute():
        if app.qds.execute_calls == 1:  # the first outage case
            app.qds.execute_calls += 1
            app.qds.active_outages.append([])
            raise RuntimeError("solver stopped")
        return real_execute()
    app.qds.Execute = execute

    app_run.execute_outage_assessment(app)

    assert [item.outserv for item in outages] == [0, 0]
    assert app.qds.iopt_maint == 0
    assert app.qds.results is app.original_result
    cases = app.report.tables["Cases"]["values"]
    assert cases[1, "assessment"] == oa_config.ASSESSMENT_NOT_EVALUATED
    assert "solver stopped" in cases[1, "assessment_detail"]
    quality = app.report.tables["ModelQuality"]["values"]
    assert any(value == "FAIL" for (index, field), value in quality.items() if field == "status")


def test_ignored_flag_that_cannot_be_restored_stops_the_run(monkeypatch):
    class Stubborn(PlannedOutage):
        def __setattr__(self, name, value):
            if name == "outserv" and self.__dict__.get("locked"):
                return
            super().__setattr__(name, value)

    stubborn = Stubborn("Outage B")
    other = PlannedOutage("Outage A")
    app = App((other, stubborn))
    monkeypatch.setattr(oa_config, "RUN_REFERENCE_CASE", False)
    original = app.qds.Execute

    def execute():
        stubborn.locked = True  # PowerFactory refuses to write the flag back
        return original()
    app.qds.Execute = execute

    with pytest.raises(pf_restore.StateRestoreError, match="expected 0, read back 1"):
        app_run.execute_outage_assessment(app)


def test_the_failure_report_names_an_outage_that_stays_ignored(monkeypatch):
    class Stubborn(PlannedOutage):
        def __setattr__(self, name, value):
            if name == "outserv" and self.__dict__.get("locked"):
                return
            super().__setattr__(name, value)

    stubborn = Stubborn("Outage B")
    app = App((PlannedOutage("Outage A"), stubborn))
    original = app.qds.Execute

    def execute():
        stubborn.locked = app.qds.execute_calls > 0
        return original()
    app.qds.Execute = execute
    monkeypatch.setitem(sys.modules, "powerfactory", types.SimpleNamespace(GetApplication=lambda: app))

    assert app_main.main() is False

    state = "\n".join(app.messages).split("PowerFactory state:")[1]
    assert "NOT fully restored: 'Ignored' flag of outage 'Outage B': expected 0, read back 1" in state
    assert "restored and verified" not in "\n".join(app.messages)


def test_after_a_stop_the_log_names_what_could_not_be_put_back(monkeypatch):
    class Locked(QDS):
        def __setattr__(self, name, value):
            if name == "iopt_maint" and value == 0 and self.__dict__.get("execute_calls", 0) > 1:
                raise RuntimeError("no write access")
            super().__setattr__(name, value)
    app = App((PlannedOutage("Outage A"),))
    app.qds = Locked(app.original_result, app.study_time)
    original = app.qds.Execute

    def execute():
        original()
        if app.qds.execute_calls > 1:
            raise KeyboardInterrupt
        return 0
    app.qds.Execute = execute
    monkeypatch.setitem(sys.modules, "powerfactory", types.SimpleNamespace(GetApplication=lambda: app))

    assert app_main.main() is False

    assert app.qds.iopt_maint == 1
    assert any("ERROR  PowerFactory state could not be restored: the 'Planned Outages' option [iopt_maint]: expected 0, "
               "read back 1." in line for line in app.messages)
    assert any("ABORTED" in line for line in app.messages)


def test_a_stop_after_any_write_leaves_the_project_as_it_was(monkeypatch):
    """KeyboardInterrupt right after the k-th change of a PowerFactory object, for every k of a run."""
    class Count:
        seen, at = 0, None

    def counted():
        Count.seen += 1
        if Count.seen == Count.at:
            raise KeyboardInterrupt

    def written(obj, name, value):
        object.__setattr__(obj, name, value)
        if name in ("outserv", "iopt_maint", "iEnableParal", "calcPeriod", "startTime", "endTime", "cDate", "cTime", "classnm"):
            counted()
    delete = Monitor.Delete

    def deleted(monitor):
        delete(monitor)
        counted()
    monkeypatch.setattr(Monitor, "Delete", deleted)
    monkeypatch.setattr(Monitor, "IsDeleted", lambda monitor: int(monitor not in monitor.owner.monitors), raising=False)

    def run(stop_at):
        Count.at = None
        app = App((PlannedOutage("Outage A"), PlannedOutage("Outage B", starttime=OUTAGE_START + 86400,
                                                            endtime=OUTAGE_END + 86400)))
        result = app.original_result = app.qds.results = MonitoredResult([])

        def state():
            return ([outage.outserv for outage in app.outages], app.study_time.cDate, app.study_time.cTime, list(result.monitors),
                    [getattr(app.qds, name) for name in ("iopt_maint", "iEnableParal", "calcPeriod", "startTime", "endTime")])
        before, stopped = state(), False
        Count.seen, Count.at = 0, stop_at
        with monkeypatch.context() as patch:
            patch.setattr(PFObject, "__setattr__", written)
            try:
                app_run.execute_outage_assessment(app)
            except KeyboardInterrupt:
                stopped = True
        assert state() == before, stop_at
        return stopped

    assert not run(None)
    total = Count.seen
    assert total > 30
    assert all(run(number) for number in range(1, total + 1))


def test_production_script_has_no_obsolete_runtime_dependencies():
    text = package_source()
    forbidden = (
        "outage_assessment_pf", "IntScenario", "GetActiveScenario",
        "SCAN_VARIATIONS", ".Activate(", ".Deactivate(", '"Activate"', '"Deactivate"', "import traceback", "print_exc",
    )
    assert not [value for value in forbidden if value in text]


def test_user_facing_runtime_text_is_english():
    text = package_source()
    forbidden = (
        "Zeitachse", "Auslastung", "Spannung", "Referenzfall",
        "Grenzwert", "Nicht konvergiert", "Freischaltung", "Ergebnisreihe",
    )
    assert not [value for value in forbidden if value in text]


def test_qds_result_reads_implicit_time_scale_from_column_minus_one():
    series, labels, plot_times, time_unit, absolute, _ = qds_extract.collect_series(
        ImplicitTimeElmRes())

    assert absolute is False
    assert labels == ["00:00", "01:00"]
    assert plot_times == [0.0, 1.0]
    assert time_unit == "h"
    # Voltage angles are no longer read.
    assert {item["category"] for item in series} == {"line", "voltage"}


def test_friendly_exception_respects_suppressed_context():
    try:
        try:
            raise RuntimeError("low-level failure")
        except RuntimeError:
            raise runtime_errors.OutageAssessmentError("Readable operator message") from None
    except runtime_errors.OutageAssessmentError as exc:
        message = runtime_errors._friendly_exception(exc)

    assert message == "OutageAssessmentError: Readable operator message"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None), (True, None), (False, None), (float("nan"), None),
        (float("inf"), None), ("", None), ("1,25", 1.25), ("2.5", 2.5),
        (7, 7.0), ((0, 5), None),
    ],
)
def test_finite_number_rejects_special_and_ambiguous_values(value, expected):
    assert oa_values.finite_number(value) == expected


@pytest.mark.parametrize(
    ("returned", "expected"),
    [(None, 0.0), (0, 0.0), ((0, "detail"), 0.0), (3, 3.0), ([], None)],
)
def test_powerfactory_return_code_normalization(returned, expected):
    assert pf_objects.return_code(returned) == expected


def _series(category, key, values):
    kind = {"line": "ElmLne", "transformer": "ElmTr2",
            "voltage": "ElmTerm", "voltage_angle": "ElmTerm"}[category]
    obj = PFObject(key, kind, uknom=110)
    variable = {"line": "c:loading", "transformer": "c:loading",
                "voltage": "m:u", "voltage_angle": "m:phiu"}[category]
    unit = "%" if category in ("line", "transformer") else (
        "p.u." if category == "voltage" else "deg")
    return {
        "category": category, "object": obj, "key": obj.GetFullName(),
        "element_id": key, "element_name": key, "voltage_level": "110 kV",
        "variable_id": variable, "variable": variable, "unit": unit,
        "points": [("00:00", 0.0, values[0]), ("01:00", 1.0, values[1])],
    }


def test_thresholds_are_strict_at_exact_limits():
    line = _series("line", "Line", [99.0, 100.0])
    voltage = _series("voltage", "Bus", [0.9, 1.1])
    assert core_cases.is_critical(line, core_series.statistics(line)) is False
    assert core_cases.is_critical(voltage, core_series.statistics(voltage)) is False
    line["points"][1] = ("01:00", 1.0, 100.0001)
    voltage["points"][0] = ("00:00", 0.0, 0.8999)
    assert core_cases.is_critical(line, core_series.statistics(line)) is True
    assert core_cases.is_critical(voltage, core_series.statistics(voltage)) is True


def test_reference_delta_requires_same_internal_object_key():
    reference_item = _series("line", "Shared name", [80.0, 90.0])
    outage_item = _series("line", "Shared name", [90.0, 110.0])
    outage_item["key"] = "Project\\Other\\Shared name.ElmLne"
    reference = core_cases.case_result(
        {"id": "REF", "name": "Reference", "out_of_service": []},
        [reference_item], ["00:00", "01:00"], [0.0, 1.0], "h")
    outage = core_cases.case_result(
        {"id": "OUTAGE", "name": "Outage", "out_of_service": []},
        [outage_item], ["00:00", "01:00"], [0.0, 1.0], "h")

    core_cases.apply_reference([reference, outage])

    stats = outage["by_category"]["line"][0][1]
    assert stats["ref_max"] is None
    assert stats["delta_max"] is None


def test_outages_are_classified_against_the_simulated_period():
    inside = PlannedOutage("Inside")
    before = PlannedOutage("Before", starttime=PERIOD_START - 172800,
                           endtime=PERIOD_START - 3600)
    after = PlannedOutage("After", starttime=PERIOD_END + 3600,
                          endtime=PERIOD_END + 172800)
    disabled = PlannedOutage("Disabled", disabled=True)
    app = App((inside, before, after, disabled))

    records, candidates = pf_outages.classify_planned_outages(
        app, runtime_logger.RunLogger(app), (PERIOD_START, PERIOD_END))

    assert [record["name"] for record in candidates] == ["Inside"]
    statuses = {record["name"]: (record["status"], record["skip_reason"])
                for record in records}
    assert statuses["Inside"] == (oa_config.OUTAGE_CONSIDERED, "")
    assert "disabled" in statuses["Disabled"][1]
    assert "outside the simulated period" in statuses["Before"][1]
    assert "outside the simulated period" in statuses["After"][1]


def test_outage_touching_the_period_boundary_stays_in_scope():
    touching = PlannedOutage("Touching", starttime=PERIOD_END,
                             endtime=PERIOD_END + 86400)
    app = App((touching,))

    _, candidates = pf_outages.classify_planned_outages(
        app, runtime_logger.RunLogger(app), (PERIOD_START, PERIOD_END))

    assert [record["name"] for record in candidates] == ["Touching"]


def test_unknown_period_keeps_every_enabled_outage_in_scope():
    app = App((PlannedOutage("Enabled"), PlannedOutage("Disabled", disabled=True)))

    records, candidates = pf_outages.classify_planned_outages(app, runtime_logger.RunLogger(app))

    assert [record["name"] for record in candidates] == ["Enabled"]
    statuses = {record["name"]: record["status"] for record in records}
    assert statuses == {"Enabled": oa_config.OUTAGE_CONSIDERED,
                        "Disabled": oa_config.OUTAGE_SKIPPED}


def test_outage_without_a_readable_window_is_reported_with_its_surface():
    unreadable = PlannedOutage("Unreadable")
    del unreadable.starttime
    del unreadable.endtime
    app = App((unreadable,))

    records, candidates = pf_outages.classify_planned_outages(
        app, runtime_logger.RunLogger(app), (PERIOD_START, PERIOD_END))

    assert [record["name"] for record in candidates] == ["Unreadable"]
    assert "could not be compared" in records[0]["skip_reason"]
    diagnostics = [line for line in app.messages if "DIAGNOSTIC" in line]
    assert len(diagnostics) == 1
    assert "class=IntPlannedout" in diagnostics[0]


def test_outage_in_scope_produces_no_diagnostic_noise():
    app = App((PlannedOutage("Inside"),))

    pf_outages.classify_planned_outages(app, runtime_logger.RunLogger(app), (PERIOD_START, PERIOD_END))

    assert [line for line in app.messages if "DIAGNOSTIC" in line] == []


def test_duplicate_outage_names_receive_distinct_short_ids():
    first = PlannedOutage("Duplicate")
    second = PlannedOutage("Duplicate")
    second.GetFullName = lambda: "Project\\Other\\Duplicate.IntPlannedout"
    app = App((first, second))

    records, _ = pf_outages.classify_planned_outages(app, runtime_logger.RunLogger(app))

    assert len({record["id"] for record in records}) == 2
    assert all(record["id"].startswith("Duplicate (") for record in records)


def test_only_planned_outages_are_read_not_demand_transfers():
    outage = PlannedOutage("FS Line A")
    transfer = PFObject("Demand transfer Load 1 -> Load 2", "IntOutage", outserv=0)
    transfer.starttime, transfer.endtime = OUTAGE_START, OUTAGE_END
    app = App((outage, transfer))
    asked = []
    contents = app._outage_contents
    app.outage_folder.GetContents = app.project.GetContents = lambda pattern, *args: asked.append(pattern) or contents(pattern, *args)

    records, _ = pf_outages.classify_planned_outages(app, runtime_logger.RunLogger(app), (PERIOD_START, PERIOD_END))

    assert [record["name"] for record in records] == ["FS Line A"]
    assert oa_config.OUTAGE_CLASSES == ("IntPlannedout",) and set(asked) == {"*.IntPlannedout"}


def test_complete_outage_discovery_failure_is_not_reported_as_empty():
    app = App(())
    app.outage_folder.GetContents = lambda *_args: (_ for _ in ()).throw(
        RuntimeError("folder unavailable"))
    app.project.GetContents = lambda *_args: (_ for _ in ()).throw(
        RuntimeError("project unavailable"))

    with pytest.raises(runtime_errors.OutageAssessmentError, match="discovery could not query"):
        pf_outages.classify_planned_outages(app, runtime_logger.RunLogger(app))


def test_equipment_is_read_from_the_components_attribute():
    line = PFObject("Line 09 - 39", "ElmLne", outserv=0)
    outage = PlannedOutage("Line 04 - 14", equipment=[line])

    equipment, kinds, _, start, end = pf_outages._outage_details(outage)

    assert equipment == "Line 09 - 39"
    assert kinds == "ElmLne"
    assert start.startswith("2014-01-01")
    assert end.startswith("2014-01-01")


def test_qds_period_is_read_from_the_command():
    app = App(())

    assert qds_period.qds_period(app.qds) == (float(PERIOD_START), float(PERIOD_END))

    del app.qds.startTime
    assert qds_period.qds_period(app.qds) == (None, None)


def test_qds_period_follows_the_kind_of_time_period():
    """calcPeriod 0 runs stepNumber steps from the day in `date`; startTime/endTime then keep old values."""
    qds = PFObject("QDS", "ComStatsim", calcPeriod=0, date=20280115, stepNumber=24, stepSize=1, stepUnit=2,
                   startTime=int(datetime(2002, 1, 1).timestamp()), endTime=int(datetime(2003, 1, 1).timestamp()))
    start = datetime(2028, 1, 15).timestamp()

    assert qds_period.qds_period(qds) == (start, start + 24 * 3600)
    assert "date" in qds_period.qds_period_source(qds)

    qds.stepSize, qds.stepUnit = 15, 1
    assert qds_period.qds_period(qds) == (start, start + 24 * 15 * 60)

    for broken in ({"date": 20281399}, {"date": None}, {"stepNumber": 0}, {"stepUnit": 9}):
        attributes = {key: value for key, value in vars(qds).items() if key not in ("loc_name", "kind", "desc")}
        bad = PFObject("QDS", "ComStatsim", **dict(attributes, **broken))
        assert qds_period.qds_period(bad) == (None, None), broken

    qds.calcPeriod = 4
    assert qds_period.qds_period(qds) == (datetime(2002, 1, 1).timestamp(), datetime(2003, 1, 1).timestamp())


def test_an_unverified_kind_of_time_period_leaves_the_period_unknown():
    """Outages are then judged against the result time axis instead of a period Outage Assessment guessed."""
    qds = PFObject("QDS", "ComStatsim", calcPeriod=2, startTime=PERIOD_START, endTime=PERIOD_END)

    assert qds_period.qds_period(qds) == (None, None)
    assert "calcPeriod 2" in qds_period.qds_period_source(qds)


def test_payload_validation_rejects_unknown_fields_and_booleans():
    payload = {name: [] for name, _ in contract.TABLES}
    payload["ScriptedReportMeta"] = [{
        "run_id": "R", "study_name": "S", "model_name": "M",
        "model_version": "PowerFactory 2026", "generation_date": "now",
        "generated_by": "user", "run_mode": "test",
        "template_name": oa_config.TEMPLATE_NAME,
        "template_version": oa_config.TEMPLATE_VERSION,
        "data_contract_version": oa_config.DATA_CONTRACT_VERSION,
        "result_name": "R", "assessment_scope": "test",
        "assessment_status": "test", "voltage_limits": "x",
        "has_cases": "0", "case_source_text": "x",
        "reference_text": "x", "qds_mode_text": "x", "coverage_statement": "x", "has_contingency": "0", "contingency_text": "x",
        "unknown": "bad",
    }]
    with pytest.raises(ValueError, match="unknown fields"):
        report_publish.validate_payload(payload)
    payload["ScriptedReportMeta"][0].pop("unknown")
    payload["ScriptedCases"] = [{
        "case_order": 0, "case_id": "REF", "case_name": "Reference",
        "is_reference": 1, "simulation_status": "CONVERGED",
        "assessment": "BASELINE", "violation": True,
    }]
    with pytest.raises(ValueError, match="boolean"):
        report_publish.validate_payload(payload)


class HostileObject(PFObject):
    """Outage whose attribute access fails the way a broken proxy would."""

    def __init__(self):
        super().__init__("Hostile", "IntPlannedout", outserv=0)

    def __getattr__(self, name):
        raise RuntimeError("attribute access exploded: " + name)


def test_api_description_separates_methods_from_parameters():
    description = pf_objects.describe_object_api(PlannedOutage("Probe"))

    assert "class=IntPlannedout" in description
    methods, parameters = description.split("parameters:")
    assert "GetClassName" in methods
    assert "starttime" in parameters
    assert "endtime" in parameters
    assert "priority" in parameters
    assert "outserv" in parameters


def test_api_description_omits_methods_powerfactory_does_not_expose():
    # PowerFactory 2026 offers no Apply, Reset or Check on IntPlannedout.
    methods = pf_objects.describe_object_api(
        PlannedOutage("Probe")).split("parameters:")[0]

    assert "Apply" not in methods
    assert "Reset" not in methods
    assert "IsInStudyTime" not in methods


def test_api_description_survives_objects_that_raise_on_access():
    description = pf_objects.describe_object_api(HostileObject())

    assert isinstance(description, str)
    assert description


def test_api_description_reports_powerfactory_declared_attributes():
    outage = PlannedOutage("Probe")
    outage.GetAttributeNames = lambda: ["tEnd", "outserv"]
    outage.tEnd = 20140102

    description = pf_objects.describe_object_api(outage)

    assert "declared attributes: outserv=0, tEnd=20140102" in description


def test_api_description_is_bounded_for_the_output_window():
    outage = PlannedOutage("Probe")
    for index in range(400):
        setattr(outage, "parameter_with_a_long_name_{}".format(index), index)

    assert len(pf_objects.describe_object_api(outage)) <= oa_config.MAX_DIAGNOSTIC_LENGTH


def test_extraction_logs_the_time_axis_span(monkeypatch):
    app = App((PlannedOutage("Applicable"),))
    monkeypatch.setattr(oa_config, "RUN_REFERENCE_CASE", True)

    app_run.execute_outage_assessment(app)

    spans = [line for line in app.messages if "Time axis" in line]
    assert spans
    assert "unit 'h'" in spans[0]
    assert "first 00:00" in spans[0]
    assert "last 01:00" in spans[0]


EPOCH_2014_06_15_12_UTC = 1402833600.0


class EpochTimeElmRes(ElmRes):
    """QDS result whose implicit time scale holds absolute epoch seconds.

    This is what PowerFactory 2026 returns for a quasi-dynamic run: the unit
    reads 's', but the values are not elapsed time since the simulation start.
    """

    def __init__(self, points=48):
        super().__init__()
        self.points = points
        self.variables = ("c:loading", "m:u", "m:phiu")
        self.objects = (self.line, self.term, self.term)
        self.units = ("%", "p.u.", "deg")
        self.scale = [EPOCH_2014_06_15_12_UTC + 3600.0 * index
                      for index in range(points)]
        self.columns = (
            [90.0 + index for index in range(points)],
            [0.96 for _ in range(points)],
            [0.0 for _ in range(points)],
        )
        self._record_convergence()

    def clone(self):
        return EpochTimeElmRes(self.points)

    def GetNumberOfRows(self):
        return self.points

    def GetValue(self, row, column):
        if column == -1:
            return self.scale[row]
        return self.columns[column][row]

    def GetUnit(self, column):
        return "s" if column == -1 else super().GetUnit(column)

    def GetColumnValues(self, *_args):
        raise TypeError("PowerFactory requires an IntVec argument")

    def FindColumn(self, *_args):
        return -1


def test_absolute_epoch_axis_is_detected():
    assert oa_values.is_absolute_time_axis([385703.0, 385704.0]) is True
    assert oa_values.is_absolute_time_axis([0.0, 1.0, 47.0]) is False
    assert oa_values.is_absolute_time_axis([]) is False


def test_epoch_axis_is_labelled_as_a_calendar_time():
    _, labels, _, _, absolute, _ = qds_extract.collect_series(EpochTimeElmRes())

    assert absolute is True
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}", labels[0])
    assert labels[0].startswith("2014-06-")
    assert "d " not in labels[0]


def test_epoch_axis_plot_times_are_relative_to_the_first_sample():
    _, _, plot_times, _, _, origin = qds_extract.collect_series(EpochTimeElmRes())

    assert plot_times[0] == 0.0
    assert plot_times[-1] == pytest.approx(47.0)
    assert origin == pytest.approx(EPOCH_2014_06_15_12_UTC / 3600.0)


def test_relative_axis_keeps_elapsed_clock_labels():
    _, labels, plot_times, _, absolute, origin = qds_extract.collect_series(ElmRes())

    assert absolute is False
    assert origin is None
    assert labels == ["00:00", "01:00"]
    assert plot_times == [0.0, 1.0]


def test_epoch_axis_span_is_reported_in_hours(monkeypatch):
    app = App((PlannedOutage("Applicable"),))
    app.original_result = EpochTimeElmRes()
    app.qds.startTime = EPOCH_2014_06_15_12_UTC
    app.qds.endTime = EPOCH_2014_06_15_12_UTC + 47 * 3600
    app.qds.results = app.original_result
    monkeypatch.setattr(oa_config, "RUN_REFERENCE_CASE", True)

    app_run.execute_outage_assessment(app)

    spans = [line for line in app.messages if "Time axis" in line]
    assert spans
    assert "span 47 h" in spans[0]
    assert "absolute" in spans[0]


def test_api_description_reads_attributes_through_getattributes():
    outage = PlannedOutage("Probe")
    outage.GetAttributes = lambda: ["tStart", "outserv"]
    outage.tStart = 20140101

    description = pf_objects.describe_object_api(outage)

    assert "tStart=20140101" in description
    assert "outserv=0" in description


def test_study_time_renders_powerfactory_six_digit_clock():
    # PowerFactory stores SetTime.cTime as HHMMSS, so 230000 is 23:00:00.
    assert pf_restore._format_study_time(20140102, 230000) == "2014-01-02 23:00:00"
    assert pf_restore._format_study_time(20140102, 93000) == "2014-01-02 09:30:00"
    assert pf_restore._format_study_time(20140102, 0) == "2014-01-02 00:00:00"
    assert pf_restore._format_study_time("20140102", "230000") == "2014-01-02 23:00:00"


def test_study_time_rendering_survives_unreadable_values():
    assert "date=" in pf_restore._format_study_time(None, 230000)


def test_outage_times_are_rendered_compactly_for_the_report():
    # The report cell is 3.1 cm wide; ISO with a timezone offset does not fit,
    # and the time-axis labels already read this way.
    assert oa_values._format_pf_time(OUTAGE_START) == "2014-01-01 00:00"
    assert oa_values._format_pf_time(OUTAGE_END) == "2014-01-01 23:59"


def test_outage_time_rendering_leaves_other_values_alone():
    assert oa_values._format_pf_time("2014-01-01") == "2014-01-01"
    assert oa_values._format_pf_time(None) == ""
    assert oa_values._format_pf_time(42) == "42"


WINDOW_HOURS = [392000.0, 392001.0]
WINDOW_LABELS = ["2014-01-01 07:00", "2014-01-01 08:00"]


def _window_result(case_id, series):
    """A converged case on a two-step absolute axis; series are (category, name, values)."""
    items = []
    for category, name, values in series:
        item = {"category": category, "key": name, "element_id": name, "element_name": name, "voltage_level": "345 kV",
                "unit": "p.u." if category == "voltage" else "%", "variable": "Loading",
                "limits": (0.95, 1.05) if category == "voltage" else None,
                "points": [(WINDOW_LABELS[i], float(i), value) for i, value in enumerate(values)]}
        item["statistics"] = core_series.statistics(item)
        item["values"] = core_series.value_array(values)
        items.append(item)
    return core_cases.case_result({"id": case_id, "name": case_id, "hours": WINDOW_HOURS, "absolute": True},
                          items, WINDOW_LABELS, [0.0, 1.0], "h")


def _judge(reference_series, case_series, window=(WINDOW_HOURS[0] * 3600.0, (WINDOW_HOURS[1] + 1) * 3600.0)):
    reference = _window_result("REF", reference_series) if reference_series is not None else None
    case = _window_result("OUT01", case_series)
    core_compare.compare_case(case, reference, [window])
    results = ([reference] if reference else []) + [case]
    return core_judgement.assess_case(results, case)


def test_overload_inside_the_window_is_reported_with_its_element():
    judged = _judge([("line", "Line A", [50.0, 96.1])], [("line", "Line A", [60.0, 112.4])])

    assert judged['assessment'] == oa_config.ASSESSMENT_LOADING
    assert judged['violation'] == 1
    assert judged['max_loading'] == 112.4
    assert judged['max_loading_element'] == 'Line A'
    assert judged['reference_max_loading'] == 96.1
    detail = report_cases.assessment_detail(judged)
    assert detail.startswith("Loading max 112.4 % on Line A at 2014-01-01 08:00 (REF at the same time 96.1 %; "
                             "highest REF value of the element 96.1 % at 2014-01-01 08:00)")
    assert "largest coincident increase +16.3 pp" in detail
    assert "1 overload: 1 new" in detail


def test_voltage_band_violation_is_reported_separately():
    judged = _judge([("line", "Line A", [50.0, 80.0]), ("voltage", "Bus 7", [1.0, 1.0])],
                    [("line", "Line A", [50.0, 80.0]), ("voltage", "Bus 7", [0.931, 1.01])])

    assert judged['assessment'] == oa_config.ASSESSMENT_VOLTAGE
    assert judged['violation'] == 1
    assert judged['min_voltage'] == 0.931
    detail = report_cases.assessment_detail(judged)
    # Loading comes first, voltage second.
    assert detail.index("Loading") < detail.index("Voltage 0.931 to 1.010 p.u.")
    assert "1 node outside the band" in detail


def test_both_kinds_of_violation_are_named_together():
    judged = _judge([("line", "Line A", [50.0, 80.0]), ("voltage", "Bus 7", [1.0, 1.0])],
                    [("line", "Line A", [50.0, 130.0]), ("voltage", "Bus 7", [0.90, 1.09])])

    assert judged['assessment'] == oa_config.ASSESSMENT_BOTH


def test_clean_window_is_reported_as_no_limit_exceeded():
    judged = _judge([("line", "Line A", [50.0, 90.0]), ("voltage", "Bus 7", [1.0, 1.0])],
                    [("line", "Line A", [50.0, 100.0]), ("voltage", "Bus 7", [0.95, 1.05])])

    # Values exactly on the limit are not violations.
    assert judged['assessment'] == oa_config.ASSESSMENT_OK
    assert judged['violation'] == 0


def test_pre_existing_violation_is_no_additional_violation():
    judged = _judge([("line", "Line A", [101.0, 103.0])], [("line", "Line A", [101.0, 103.05])])

    assert judged['assessment'] == oa_config.ASSESSMENT_PREEXISTING
    assert judged['violation'] == 2


def test_window_with_no_result_rows_is_not_assessed():
    window = ((WINDOW_HOURS[1] + 5) * 3600.0, (WINDOW_HOURS[1] + 6) * 3600.0)

    assert _judge([("line", "Line A", [50.0, 50.0])], [("line", "Line A", [50.0, 50.0])], window) is None


def test_report_row_carries_the_verdict_for_each_outage(monkeypatch):
    app = App((PlannedOutage("Outage A"),))
    monkeypatch.setattr(oa_config, "RUN_REFERENCE_CASE", True)

    app_run.execute_outage_assessment(app)

    values = app.report.tables["Cases"]["values"]
    assert values[0, "case_name"] == "Reference"
    assert values[0, "assessment"] == "BASELINE"
    assert values[1, "case_name"] == "Outage A"
    assert values[1, "priority"] == 1
    assert values[1, "assessment"] in (
        oa_config.ASSESSMENT_OK, oa_config.ASSESSMENT_LOADING, oa_config.ASSESSMENT_VOLTAGE,
        oa_config.ASSESSMENT_BOTH, oa_config.ASSESSMENT_NO_DATA, oa_config.ASSESSMENT_PREEXISTING)
    assert (1, "assessment_detail") in values


def test_skipped_outage_shows_its_reason_as_the_detail(monkeypatch):
    app = App((PlannedOutage("Disabled", disabled=True),))
    monkeypatch.setattr(oa_config, "RUN_REFERENCE_CASE", True)

    app_run.execute_outage_assessment(app)

    values = app.report.tables["Cases"]["values"]
    assert values[1, "assessment"] == oa_config.ASSESSMENT_SKIPPED
    assert values[1, "violation"] == 0
    assert "disabled" in values[1, "assessment_detail"]


def _publication_payload():
    payload = report_payload.build_cases_payload(
        PFObject("Study", "IntCase"), [], "Model", "Result", [],
        "operator", "TEST")
    payload["ScriptedCases"] = [
        {"case_order": index, "case_id": "C{}".format(index),
         "case_name": "Case", "is_reference": 0,
         "simulation_status": "CONVERGED", "assessment": "BASELINE",
         "violation": 0}
        for index in range(10)
    ]
    return payload


def test_publication_heartbeat_reports_progress_without_changing_data(monkeypatch):
    payload = _publication_payload()
    expected = Report()
    report_publish.publish_report(expected, payload)
    clock = [0.0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    messages = []

    class SlowReport(Report):
        def CreateField(self, *args):
            clock[0] += 1.0
            return super().CreateField(*args)

        def SetValue(self, *args):
            clock[0] += 1.0
            return super().SetValue(*args)

    report = SlowReport()
    counts = report_publish.publish_report(
        report, payload,
        log=lambda message: messages.append((clock[0], message)))

    assert report.tables == expected.tables
    assert report.reset_calls == 1
    assert counts["ScriptedCases"] == 10
    heartbeats = [(stamp, message) for stamp, message in messages
                  if "Publication heartbeat:" in message]
    assert any("CREATE FIELDS" in message for _, message in heartbeats)
    assert any("WRITE CELLS" in message and "Cases" in message
               and "rows complete" in message for _, message in heartbeats)
    assert all(right[0] - left[0] >= 5.0
               for left, right in zip(heartbeats, heartbeats[1:]))
    for previous, current in zip(messages, messages[1:]):
        assert current[0] - previous[0] <= 5.0
    assert any("cells/s" in message for _, message in messages)
    assert "Publication finished:" in messages[-1][1]


def test_publication_times_reset_and_announces_it_before_blocking(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    messages = []

    class SlowResetReport(Report):
        def Reset(self):
            assert messages[-1] == "Resetting report database."
            clock[0] += 12.0
            return super().Reset()

    report = SlowResetReport()
    report_publish.publish_report(report, _publication_payload(), log=messages.append)

    assert "Report database reset completed in 12.0s." in messages
    assert report.reset_calls == 1


def test_publication_validation_failure_does_not_reset_or_claim_validated():
    report = Report()
    messages = []
    payload = _publication_payload()
    payload["ScriptedCases"][0]["violation"] = True

    with pytest.raises(ValueError, match="boolean"):
        report_publish.publish_report(report, payload, log=messages.append)

    assert report.reset_calls == 0
    assert messages == ["Validating report tables before publication."]


def test_publication_write_failure_keeps_cell_context_and_clears_partial_data():
    class FailingReport(Report):
        def SetValue(self, table, field, row, value):
            if table == "Cases" and row == 2:
                return 7
            return super().SetValue(table, field, row, value)

    report = FailingReport()
    messages = []
    with pytest.raises(RuntimeError, match=r"SetValue\(Cases.case_order, row 2\)"):
        report_publish.publish_report(report, _publication_payload(), log=messages.append)

    assert report.reset_calls == 2
    assert report.tables == {}
    assert not any("Publication finished:" in message for message in messages)


def _check_emitted_report_against_mrt(report):
    """Replay recorded IntReport writes into SQLite, not the TABLES constant; both reports, from their pages.

    The host's single Scripted prefix and field type mapping are modeled here;
    this does not exercise PowerFactory's export/merge or Stimulsoft compiler.
    """
    for name in REPORTS:
        _check_emitted_report_against_template(report, report_tree(name))


def _check_emitted_report_against_template(report, root):
    sources = list(root.find("./Dictionary/DataSources"))
    emitted = {"Scripted" + name: table
               for name, table in report.tables.items()}
    assert set(emitted) == {source.findtext("Name") for source in sources}
    sql_types = {0: "TEXT", 1: "INTEGER", 2: "REAL"}
    mrt_types = {"System.String": "TEXT", "System.Int32": "INTEGER",
                 "System.Double": "REAL"}

    def quote(identifier):
        return '"' + identifier.replace('"', '""') + '"'

    db = sqlite3.connect(":memory:")
    try:
        for name, table in emitted.items():
            fields = table["fields"]
            definition = ", ".join(
                "{} {}".format(quote(field), sql_types[kind])
                for field, kind in fields.items())
            db.execute("CREATE TABLE {} ({})".format(quote(name), definition))
            row_indices = sorted({index for index, _ in table["values"]})
            for index in row_indices:
                values = [table["values"].get((index, field)) for field in fields]
                db.execute("INSERT INTO {} VALUES ({})".format(
                    quote(name), ", ".join("?" for _ in fields)), values)

        for source in sources:
            name = source.findtext("Name")
            expected = []
            for column in source.findall("./Columns/value"):
                field, kind = column.text.split(",", 1)
                expected.append((field, mrt_types[kind]))
            actual = [(row[1], row[2]) for row in
                      db.execute("PRAGMA table_info({})".format(quote(name)))]
            assert actual == expected, "Emitted fields do not match MRT: " + name
            cursor = db.execute(source.findtext("SqlCommand"))
            assert [column[0] for column in cursor.description] == [
                field for field, _ in expected]
            cursor.fetchall()

        # Includes group conditions, chart expressions, encoded filters and
        # highlighting rules, not just visible Text components.
        for element in root.iter():
            decoded = re.sub(
                r"_x([0-9A-Fa-f]{4})_",
                lambda match: chr(int(match[1], 16)), element.text or "")
            for table, field in re.findall(r"\b(Scripted\w+)\.(\w+)\b", decoded):
                assert table in emitted, "Unknown expression table: " + table
                assert field in emitted[table]["fields"], (
                    "Unknown expression field: {}.{}".format(table, field))
            if element.tag == "DataSourceName" and decoded:
                assert decoded in emitted, "Unknown data band source: " + decoded

        sources_by_ref = {source.attrib["Ref"]: source.findtext("Name")
                          for source in sources}
        for relation in root.findall("./Dictionary/Relations/*"):
            for side in ("Parent", "Child"):
                reference = relation.find(side + "Source").attrib["isRef"]
                fields = emitted[sources_by_ref[reference]]["fields"]
                for column in relation.findall("./" + side + "Columns/value"):
                    assert column.text in fields
    finally:
        db.close()


@pytest.mark.parametrize("reference,enabled", [
    (True, True), (False, True), (True, False), (False, False),
])
def test_executed_publisher_output_matches_mrt_and_all_sql_queries(
        monkeypatch, reference, enabled):
    app = App((PlannedOutage("Outage A", disabled=not enabled),))
    monkeypatch.setattr(oa_config, "RUN_REFERENCE_CASE", reference)
    app_run.execute_outage_assessment(app)

    _check_emitted_report_against_mrt(app.report)

    # Empty tables must still expose the full schema during rendering.
    if not reference and not enabled:
        assert app.report.tables["CaseComparison"]["values"] == {}
        assert app.report.tables["CaseComparison"]["fields"]["block"] == 1
    outage = app.report.tables["Cases"]
    assert outage["fields"]["priority"] == 1
    assert outage["fields"]["violation"] == 1
    assert outage["fields"]["assessment"] == 0
    assert outage["fields"]["assessment_detail"] == 0
    for field in ("priority", "violation", "assessment", "assessment_detail"):
        assert (0, field) in outage["values"]


@pytest.mark.parametrize("table,field", [
    ("Cases", "priority"),
    ("Cases", "violation"),
    ("Cases", "assessment"),
    ("Cases", "assessment_detail"),
    ("Cases", None),
    ("CaseComparison", None),
    ("CalculationRuns", "result_object"),
    ("AppendixVoltage", None),
])
def test_emitted_schema_check_catches_missing_tables_and_fields_from_export_log(
        monkeypatch, table, field):
    app = App((PlannedOutage("Outage A"),))
    monkeypatch.setattr(oa_config, "RUN_REFERENCE_CASE", True)
    app_run.execute_outage_assessment(app)
    if field is None:
        del app.report.tables[table]
    else:
        del app.report.tables[table]["fields"][field]

    with pytest.raises(AssertionError):
        _check_emitted_report_against_mrt(app.report)






def test_powerfactory_writes_into_its_own_result_object_and_outage_assessment_keeps_a_copy_after_each_run():
    # As probed on 24 October 2026: the bound object is a temporary one without variable selection; on Execute
    # PowerFactory binds its own result object of the study case and writes into it, every run into the same one.
    app = App((PlannedOutage("Outage A"),))
    temporary, own = app.original_result, ElmRes("Quasi-Dynamic Simulation AC")
    execute = app.qds.Execute

    def execute_like_powerfactory():
        app.qds.results = own
        return execute()
    app.qds.Execute = execute_like_powerfactory
    copied = []
    add_copy = app.study.AddCopy
    app.study.AddCopy = lambda result: (copied.append(result), add_copy(result))[1]

    app_run.execute_outage_assessment(app)

    assert app.qds.execute_calls == 2 and copied == [own, own], "each run is copied from the object written into"
    assert [copy.loc_name.rsplit("_", 1)[-1] for copy in app.study.copies] == ["REF", "OUT01"]
    assert app.qds.results is own, "PowerFactory's own binding is left as a run by hand leaves it"
    assert temporary.deleted is False
    text = "\n".join(app.messages)
    assert "PowerFactory wrote REF into 'Quasi-Dynamic Simulation AC'; kept as 'OA_" in text
    assert "PowerFactory bound its own result object 'Quasi-Dynamic Simulation AC'" in text


def test_a_binding_to_a_kept_outage_assessment_result_stops_before_any_calculation(monkeypatch):
    # The QDS writes into the bound result object; a kept run must not be overwritten.
    app = App((PlannedOutage("Outage"),))
    leftover = app.original_result
    leftover.loc_name = "OA_260928-145610_REF"
    monkeypatch.setattr(oa_config, "RUN_REFERENCE_CASE", True)

    with pytest.raises(runtime_errors.OutageAssessmentError, match="kept result object of an earlier Outage Assessment run") as raised:
        app_run.execute_outage_assessment(app)

    assert app.qds.execute_calls == 0
    assert app.qds.results is leftover and leftover.deleted is False
    assert "run the quasi-dynamic simulation once by hand" in raised.value.hint



D7_GRID = PFObject("D7 Westnetz", "ElmNet")
FOREIGN_GRID = PFObject("NL TenneT", "ElmNet")


class ScopedElmRes(ElmRes):
    """One D7 line, one foreign line and one D7 bus; counts value reads.

    The names deliberately do not contain D7: the scope is decided by the
    element's grid (PowerFactory attribute cpGrid), not by its name.
    """

    def __init__(self):
        super().__init__()
        self.own = PFObject("Ltg Bollenacker", "ElmLne", outserv=0, uknom=110, cpGrid=D7_GRID)
        self.foreign = PFObject("Line 380", "ElmLne", outserv=0, uknom=380, cpGrid=FOREIGN_GRID)
        self.bus = PFObject("Sammelschiene 3", "ElmTerm", outserv=0, uknom=110, cpGrid=D7_GRID)
        self.variables = ("b:tnow", "c:loading", "c:loading", "m:u")
        self.objects = (self.time, self.own, self.foreign, self.bus)
        self.units = ("h", "%", "%", "p.u.")
        self.columns = ([0.0, 1.0], [90.0, 95.0], [383.4, 383.4], [0.99, 1.0])
        self._record_convergence()
        self.reads = []

    def clone(self):
        return ScopedElmRes()

    def GetColumnValues(self, vector, column):
        self.reads.append(column)
        return super().GetColumnValues(vector, column)


def _scope(monkeypatch, grid):
    """The grid chosen for the report, for direct calls and for a whole run; undone after the test."""
    monkeypatch.setattr(settings, "_ACTIVE_SETTINGS", settings._ACTIVE_SETTINGS)
    settings.activate_settings({"monitoring_grids": [grid]})
    original = app_request.obtain_case_request
    monkeypatch.setattr(app_request, "obtain_case_request", lambda *args, **kwargs: dict(
        original(*args, **kwargs), settings={"monitoring_grids": [grid]}))


def test_scope_is_decided_by_the_grid_not_the_name(monkeypatch):
    _scope(monkeypatch, "D7 Westnetz")

    assert pf_objects.element_in_scope(PFObject("Ltg Bollenacker", "ElmLne", cpGrid=D7_GRID))
    assert not pf_objects.element_in_scope(PFObject("D7_L12", "ElmLne", cpGrid=FOREIGN_GRID))
    assert pf_objects.element_grid_name(PFObject("x", "ElmLne", cpGrid=D7_GRID)) == "D7 Westnetz"


def test_grid_falls_back_to_the_elmnet_in_the_element_path(monkeypatch):
    _scope(monkeypatch, "D7 Westnetz")
    element = PFObject("Ltg 5", "ElmLne")
    element.GetFullName = lambda: ("\\User\\Model.IntPrj\\Network Model.IntPrjfolder\\"
                                   "Network Data.IntPrjfolder\\D7 Westnetz.ElmNet\\Ltg 5.ElmLne")

    assert pf_objects.element_grid_name(element) == "D7 Westnetz"
    assert pf_objects.element_in_scope(element)


def test_element_without_any_grid_is_out_of_scope(monkeypatch):
    _scope(monkeypatch, "D7 Westnetz")

    assert pf_objects.element_grid_name(PFObject("D7 orphan", "ElmLne")) == ""
    assert not pf_objects.element_in_scope(PFObject("D7 orphan", "ElmLne"))


def test_empty_grid_filter_assesses_every_element(monkeypatch):

    assert pf_objects.element_in_scope(PFObject("Line 380", "ElmLne", cpGrid=FOREIGN_GRID))


def test_foreign_elements_are_neither_assessed_nor_read(monkeypatch):
    _scope(monkeypatch, "D7 Westnetz")
    result = ScopedElmRes()
    counters = {}

    series = qds_extract.collect_series(result, counters=counters)[0]

    assert sorted(item["element_name"] for item in series) == [
        "Ltg Bollenacker", "Sammelschiene 3"]
    assert 2 not in result.reads, "the foreign line's values must not be read"
    assert counters["out_of_scope"] == 1


def test_no_element_in_scope_names_the_filter(monkeypatch):
    _scope(monkeypatch, "D9")

    with pytest.raises(RuntimeError, match="Equipment in the report") as failure:
        qds_extract.collect_series(ScopedElmRes())
    # The message says which grids the result file does hold.
    assert "Grids in the result:" in str(failure.value)


def test_report_states_which_elements_were_assessed(monkeypatch):
    _scope(monkeypatch, "D7 Westnetz")
    app = App(())
    app.original_result = ScopedElmRes()
    app.qds.results = app.original_result
    app.study.AddCopy = lambda result: ScopedElmRes()
    monkeypatch.setattr(oa_config, "RUN_REFERENCE_CASE", True)

    app_run.execute_outage_assessment(app)

    scope = app.report.tables["ReportMeta"]["values"][0, "assessment_scope"]
    assert "the grid D7 Westnetz" in scope
    assert any("Grid scope (elements in the grid D7 Westnetz): 2 series assessed, 1 out of scope" in line
               for line in app.messages)





























# --- Loading first, statuses against REF, names only ---------------------









def test_log_text_is_shortened_with_an_ellipsis_but_report_text_never():
    assert oa_values.clip_text('x' * 90, 80) == 'x' * 79 + '…'
    # names and texts of the report are published complete.
    long_name = 'Leitung ' + 'x' * 300
    assert report_publish.coerce_value(long_name, 'string', ('test', 0, 'element_name')) == long_name




def test_one_voltage_band_in_pu_applies_to_every_voltage_level():
    for nominal in (380.0, 220.0, 110.0, 20.0, None):
        assert settings.voltage_band(nominal) == (oa_config.VOLTAGE_MIN, oa_config.VOLTAGE_MAX)
    item = {'category': 'voltage', 'limits': settings.voltage_band(380.0)}
    assert not core_cases.is_critical(item, {'min': 0.9, 'max': 1.1}), "on the limit is no violation"
    assert core_cases.is_critical(item, {'min': 1.0, 'max': 1.101})
    assert "for every voltage level" in settings.voltage_limits_text()


class VoltageElmRes(ElmRes):
    """An AC bus that is de-energised for one step, a dead bus, a DC bus."""

    def __init__(self):
        super().__init__()
        self.ac = PFObject("Bus AC", "ElmTerm", uknom=110, systype=0)
        self.dead = PFObject("Bus dead", "ElmTerm", uknom=110, systype=0)
        self.dc = PFObject("Bus DC", "ElmTerm", uknom=320, systype=1)
        self.variables = ("b:tnow", "m:u", "m:u", "m:u")
        self.objects = (self.time, self.ac, self.dead, self.dc)
        self.units = ("h", "p.u.", "p.u.", "p.u.")
        self.columns = ([0.0, 1.0], [1.01, 0.0], [0.0, 0.0], [-1.01, -1.0])
        self._record_convergence()


def test_zero_and_dc_voltages_are_not_counted_as_violations():
    counters = {}

    series = qds_extract.collect_series(VoltageElmRes(), counters=counters)[0]

    (bus,) = series
    assert bus['element_name'] == 'Bus AC'
    assert (bus['statistics']['min'], bus['statistics']['max']) == (1.01, 1.01)
    assert counters['dc_nodes'] == 1
    assert counters['deenergized_nodes'] == 1
    assert counters['deenergized_steps'] == 3


class InternalNodeElmRes(ElmRes):
    """A busbar, a junction node and an internal node of the station (an imported connectivity node)."""

    def __init__(self):
        super().__init__()
        self.busbar = PFObject("Busbar", "ElmTerm", uknom=110, systype=0, iUsage=0)
        self.junction = PFObject("Junction", "ElmTerm", uknom=110, systype=0, iUsage=1)
        self.internal = PFObject("1_CN", "ElmTerm", uknom=110, systype=0, iUsage=2)
        self.variables = ("b:tnow", "m:u", "m:u", "m:u")
        self.objects = (self.time, self.busbar, self.junction, self.internal)
        self.units = ("h", "p.u.", "p.u.", "p.u.")
        self.columns = ([0.0, 1.0], [0.93, 0.94], [0.93, 0.94], [0.93, 0.94])
        self._record_convergence()


def test_internal_station_nodes_are_not_assessed_on_their_own():
    # the *_CN nodes repeated their busbar's voltage violations.
    counters = {}

    series = qds_extract.collect_series(InternalNodeElmRes(), counters=counters)[0]

    assert [item['element_name'] for item in series] == ['Busbar', 'Junction']
    assert counters['internal_nodes'] == 1


def test_run_output_is_structured_in_steps_cases_and_tables(monkeypatch):
    outages = (PlannedOutage("Outage A", equipment=[PFObject("Line A", "ElmLne")]),
               PlannedOutage("Outage B", disabled=True))
    app = App(outages)
    monkeypatch.setattr(oa_config, "RUN_REFERENCE_CASE", True)

    app_run.execute_outage_assessment(app)

    text = "\n".join(app.messages)
    for step in ("STEP 1/4 \u00b7 Setup", "STEP 2/4 \u00b7 Calculation", "STEP 3/4 \u00b7 Evaluation", "STEP 4/4 \u00b7 Result"):
        assert step in text
    assert (text.index("STEP 1/4") < text.index("STEP 2/4") < text.index("STEP 3/4")
            < text.index("STEP 4/4")), "every calculation comes before every evaluation"
    assert "-- Case REF \u00b7 Reference" in text
    assert "-- Case OUT01 \u00b7 Outage A" in text
    assert "Outages: Outage A (" in text
    assert "Planning cases from ... one case per planned outage in the simulated period" in text
    # Tables: outages, series per case, results per case, published tables.
    for heading in ("Planned outage  Status", "Result series  Count", "Case   Name", "Table  Rows"):
        assert heading.split("  ")[0] in text
    assert "Grids in the result file" not in text, "without a grid selection no grid is looked up"
    assert "SKIPPED" in text and "CONSIDERED" in text
    assert not any("LODF" in line for line in app.messages)
    assert "Kept result object 'OA_" in text
    # What PowerFactory applies is read back before the case run, and whether n-1 runs is always said.
    assert "Read back before the calculation: 'Planned outages' [iopt_maint] = 1; planned outages applied: Outage A." in text
    assert "n-1/(n-1)' is not calculated: it is not ticked in the case manager" in text
    assert "Outage 'Outage A': " in text
    # The outage objects, the switch states around each QDS and the end of each outage are logged.
    assert "What each outage object holds (its data and the actions below it):" in text
    assert "below it: " in text
    assert "Switch state" in text


class NanVoltageElmRes(VoltageElmRes):
    """An outage cuts the bus off: PowerFactory writes NaN instead of 0."""

    def __init__(self):
        super().__init__()
        self.columns = ([0.0, 1.0], [1.01, float("nan")], [0.0, 0.0], [-1.01, -1.0])
        self._record_convergence()


def test_nan_voltage_is_a_de_energised_node_and_does_not_stop_the_case():
    counters = {}

    (bus,) = qds_extract.collect_series(NanVoltageElmRes(), counters=counters)[0]

    assert bus['element_name'] == 'Bus AC'
    assert (bus['statistics']['min'], bus['statistics']['max']) == (1.01, 1.01)
    assert counters['deenergized_steps'] == 3


NAN = float("nan")


class StagedElmRes(ElmRes):
    """Four hourly steps; a second line is put into operation at step 2 (an expansion stage): NaN before."""

    def __init__(self, line_a=(90.0, 95.0, 110.0, 80.0), line_b=(NAN, NAN, 60.0, 70.0)):
        super().__init__()
        self.line_b = PFObject("Line B", "ElmLne", outserv=0, uknom=110)
        self.variables = ("b:tnow", "c:loading", "c:loading", "m:u")
        self.objects = (self.time, self.line, self.line_b, self.term)
        self.units = ("h", "%", "%", "p.u.")
        self.columns = ([0.0, 1.0, 2.0, 3.0], list(line_a), list(line_b), [1.0, 1.0, 1.0, 1.0])
        self._record_convergence()

    def GetNumberOfRows(self):
        return len(self.columns[0])


def test_a_loading_without_value_at_some_steps_is_no_value_there_and_does_not_stop():
    counters = {}

    series = qds_extract.collect_series(StagedElmRes(), counters=counters)[0]

    line_b = next(item for item in series if item["element_name"] == "Line B")
    assert line_b["gaps"] == [(0, 1)], "rows 0 and 1 have no value"
    assert [core_series.array_value(line_b["values"], row) for row in range(4)] == [None, None, 60.0, 70.0]
    assert line_b["statistics"]["max"] == 70.0, "missing values never count, never as 0"
    assert counters["loading_gap_steps"] == 2 and counters["partial_series"] == 1


def test_a_loading_never_valued_is_left_out_and_counted():
    counters = {}

    series = qds_extract.collect_series(StagedElmRes(line_b=(NAN,) * 4), counters=counters)[0]

    assert "Line B" not in [item["element_name"] for item in series]
    assert counters["unvalued_branches"] == 1


def test_a_branch_a_case_cuts_off_for_the_whole_period_is_de_energised():
    def read(identifier, elmres):
        counters = {}
        series, labels, plot_times, unit, hours = qds_extract.collect_series(elmres, counters=counters)[:5]
        return core_cases.case_result({"id": identifier, "name": identifier, "hours": hours, "counters": counters},
                                      series, labels, plot_times, unit)
    reference, case = read("REF", StagedElmRes(line_b=(50.0,) * 4)), read("A", StagedElmRes(line_b=(NAN,) * 4))
    core_compare.compare_case(case, reference, [])
    statuses = {record["item"]["element_name"]: record["status"] for record in case["comparison"]["line"]}
    assert statuses["Line B"] == core_compare.STATUS_DEENERGIZED


def test_a_converged_time_step_without_any_loading_value_is_unvalued_not_non_converged():
    # Convergence comes from b:noconv only: missing loadings never make a step "not converged".
    counters = {}
    series = qds_extract.collect_series(StagedElmRes(line_a=(90.0, NAN, 110.0, 80.0), line_b=(NAN, NAN, 60.0, 70.0)),
                               counters=counters)[0]
    assert counters["unvalued_rows"] == [1] and counters["nonconverged_rows"] == []
    assert counters["convergence_unknown_rows"] == [] and counters["nonconverged_flag"] is True
    bus = next(item for item in series if item["category"] == "voltage")
    assert core_series.array_value(bus["values"], 1) == 1.0, "the value recorded at a converged step stays"


def test_a_result_without_the_convergence_flag_has_no_assessable_time_step():
    result = StagedElmRes()
    result.variables, result.objects = result.variables[:-1], result.objects[:-1]
    result.units, result.columns = result.units[:-1], result.columns[:-1]
    with pytest.raises(RuntimeError, match="the convergence flag b:noconv has no value at 4 of its 4 time steps"):
        qds_extract.collect_series(result)


class FlaggedElmRes(StagedElmRes):
    """As PowerFactory records it: b:noconv is 1 at the steps whose load flow did not converge."""

    def __init__(self, flags=(0, 0, 1, 0), line_a=(90.0, 95.0, 300.0, 80.0)):
        super().__init__(line_a=line_a)
        self.columns = self.columns[:-1] + (list(flags),)


def test_steps_flagged_as_not_converged_are_no_value_of_any_element():
    counters = {}

    series = qds_extract.collect_series(FlaggedElmRes(), counters=counters)[0]

    line_a = next(item for item in series if item["element_name"] == "Line A")
    assert core_series.array_value(line_a["values"], 2) is None and line_a["statistics"]["max"] == 95.0, (
        "the 300 % of the unconverged step is no result")
    assert counters["nonconverged_rows"] == [2] and counters["nonconverged_flagged"] == 1
    assert counters["deenergized_steps"] == 0, "a step without convergence is no de-energised node"


def test_a_run_that_converges_at_no_step_stops_with_its_reason():
    with pytest.raises(RuntimeError, match="converged at none of its 4 time steps"):
        qds_extract.collect_series(FlaggedElmRes(flags=(1, 1, 1, 1)))


def test_a_step_that_did_not_converge_in_ref_or_the_case_is_not_compared():
    def result(case_id, flags):
        counters = {}
        series, labels, plot_times, unit, absolute, origin = qds_extract.collect_series(FlaggedElmRes(flags=flags), counters)
        return core_cases.case_result({"id": case_id, "name": case_id, "counters": counters, "hours": list(plot_times),
                               "absolute": False}, series, labels, plot_times, unit)
    reference = result("REF", (0, 0, 0, 0))
    case = result("C1", (0, 0, 1, 0))

    core_compare.compare_case(case, reference, [(None, None)])

    assert case["assessment"]["nonconverged_rows"] == 1
    line = next(record for record in case["comparison"]["line"] if record["item"]["element_name"] == "Line A")
    assert line["status"] != core_compare.STATUS_DEENERGIZED, "a missing value of a step that did not converge is no finding"


def test_steps_without_convergence_are_named_in_the_log_and_on_the_quality_page():
    app = App((PlannedOutage("FS1"),))
    app.original_result = app.qds.results = FlaggedElmRes()
    app.study.AddCopy = lambda result: FlaggedElmRes()

    app_run.execute_outage_assessment(app)

    text = "\n".join(app.messages)
    assert "The load flow did not converge at 1 of 4 time step(s) of REF" in text
    quality = app.report.tables["ModelQuality"]["values"]
    names = [value for (_row, field), value in quality.items() if field == "check_name"]
    assert "Load flow not converged" in names


def test_the_changes_of_operation_are_listed_by_time():
    series, labels = qds_extract.collect_series(StagedElmRes())[0:2]

    changes = core_operation.operation_changes(series, labels)

    assert changes == [(labels[2], ["Line B"], [])], "put into operation at the third step"
    rows = core_operation.operation_change_rows(series, labels)
    assert rows == [(labels[2], "Line B", "-")]


def test_a_branch_without_value_only_in_the_case_is_de_energised_and_never_improved():
    item = {"category": "line", "element_name": "Line B", "key": "B", "nominal_kv": 110}
    ref = core_series.value_array([120.0, 120.0, 50.0])
    case = core_series.value_array([None, 130.0, None])
    record = core_compare.compare_element(item, case, ref, [0, 1, 2], [1.0, 1.0, 1.0], ["t0", "t1", "t2"])

    assert record["status"] == core_compare.STATUS_WORSENED
    only_missing = core_compare.compare_element(item, core_series.value_array([None, None, None]), ref, [0, 1, 2], [1.0] * 3, ["a", "b", "c"])
    assert only_missing["status"] == core_compare.STATUS_DEENERGIZED, "cut off by the case, not RESOLVED"
    new = core_compare.compare_element(item, core_series.value_array([None, 130.0, None]), core_series.value_array([None, None, None]),
                             [0, 1, 2], [1.0] * 3, ["a", "b", "c"])
    assert new["status"] == core_compare.STATUS_NOT_COMPARABLE and new["violation_hours"] == 1.0, (
        "an overloaded element without REF value is neither new nor overlooked")


def test_outage_checks_never_read_a_missing_value_as_no_load():
    assert core_series._magnitude(core_series.MISSING) is None and core_series._magnitude(None) is None and core_series._magnitude(-5.0) == 5.0


def _n1_data(values, absent=()):
    moment = 3600.0
    return {"times": {moment: dict(values)}, "absent": {moment: set(absent)}, "present": {moment: {"C1"}},
            "elements": {"L1": "Line 1", "L2": "Line 2"}, "contingencies": {"C1": "Contingency 1"},
            "categories": {"L1": "line", "L2": "line"}, "nominal_kv": {}, "grids": {}}


def test_n1_a_value_missing_where_ref_has_none_is_not_in_operation_and_not_assessed(monkeypatch):
    monkeypatch.setattr(core_operation, "OFFLINE", {"L2": [(0.0, 7200.0)]})
    reference = _n1_data({("C1", "L1", "loading"): 50.0}, absent={("C1", "L2", "loading")})
    scenario = _n1_data({("C1", "L1", "loading"): 55.0}, absent={("C1", "L2", "loading")})

    comparison = core_comparison_n1.compare_n1(reference, scenario)

    assert comparison["not_in_operation"] == 1
    assert "NOT_EVALUATED" not in comparison["counts"]
    assert set(entry["element"] for entry in comparison["elements"].values()) == {"L1"}


def test_n1_a_value_missing_only_in_the_scenario_is_not_evaluated_with_its_cause(monkeypatch):
    monkeypatch.setattr(core_operation, "OFFLINE", {})
    reference = _n1_data({("C1", "L1", "loading"): 120.0})
    scenario = _n1_data({}, absent={("C1", "L1", "loading")})

    comparison = core_comparison_n1.compare_n1(reference, scenario)

    worst = comparison["elements"][("L1", "loading")]["worst"]
    assert worst["status"] == "NOT_EVALUATED", "never IMPROVED or RESOLVED"
    assert any("cut off" in reason for reason in worst["reasons"])


def test_a_result_object_without_loading_or_voltage_says_what_is_missing_and_what_to_do():
    result = ElmRes()
    load = PFObject("Load 1", "ElmLod", outserv=0)
    result.variables = ("b:tnow", "m:P:bus1", "m:Q:bus1", "m:phiu")
    result.objects = (result.time, load, load, result.term)
    result.units = ("h", "MW", "Mvar", "deg")
    result.columns = ([0.0, 1.0], [5.0, 6.0], [1.0, 1.0], [0.0, 2.0])
    result._record_convergence()

    with pytest.raises(RuntimeError) as raised:
        qds_extract.collect_series(result)

    message = str(raised.value)
    assert "records none of the results Outage Assessment assesses" in message
    assert "c:loading" in message and "m:u" in message, "names what is needed"
    assert "ElmLod m:P:bus1 (1 column)" in message and "ElmTerm m:phiu (1 column)" in message, "names what is there"
    assert "b:tnow" not in message, "the time column is no result"
    assert "Result Variables" in message, "says what to do"


def test_a_run_without_publication_says_that_the_report_cannot_be_generated(monkeypatch):
    import sys
    import types
    app = App((PlannedOutage("FS1"),))

    def angles_only():
        copy = ElmRes(app.original_result.loc_name)
        copy.variables, copy.objects = ("b:tnow", "m:phiu"), (copy.time, copy.term)
        copy.units, copy.columns = ("h", "deg"), ([0.0, 1.0], [0.0, 2.0])
        return copy
    app.original_result.clone = angles_only
    monkeypatch.setitem(sys.modules, "powerfactory", types.SimpleNamespace(GetApplication=lambda: app))

    assert app_main.main() is False

    failed = [line for line in app.messages if "FAILED" in line]
    assert failed and "No report tables were published" in failed[-1] and "ReportsNet.log" in failed[-1]
    assert app.report.tables == {}, "nothing was published"
    # The failure report says what, where, why, which state PowerFactory holds and what to do.
    text = "\n".join(app.messages)
    report = text[text.index("FAILURE REPORT"):text.index("RUN SUMMARY")]
    for heading in ("Error:", "Where:", "Details:", "Code location in Outage Assessment", "PowerFactory state:",
                    "Result objects kept in the study case:", "What to do:"):
        assert heading in report, heading
    assert "RecordingError: REF was calculated" in report
    assert "STEP 2/4" in report and "case: Case REF" in report
    assert "restored and verified" in report
    assert "OA_" in report.split("Result objects kept in the study case:")[1]
    assert "qds.recording: check_recording() line" in report
    assert "Send this" in report.split("What to do:")[1]


def test_cancel_or_a_failure_ends_the_script_with_an_error_code_so_no_report_is_rendered(monkeypatch):
    import runpy
    import sys
    import types
    monkeypatch.setitem(sys.modules, "powerfactory", types.SimpleNamespace(GetApplication=lambda: None))

    with pytest.raises(SystemExit) as stopped:
        with package_reloaded():
            runpy.run_path(str(START_SCRIPT), run_name="__main__")

    assert stopped.value.code == app_main.NO_REPORT_EXIT_CODE == 1
    assert app_main.exit_code(True) == 0 and app_main.exit_code(False) == 1


def test_cancel_says_that_the_report_is_not_generated(monkeypatch):
    import sys
    import types
    app = App((PlannedOutage("FS1"),))
    monkeypatch.setitem(sys.modules, "powerfactory", types.SimpleNamespace(GetApplication=lambda: app))

    def cancelled(_app):
        raise runtime_errors.OutageAssessmentCancelled("Cancelled in the case manager. Nothing was calculated and nothing was changed.")
    monkeypatch.setattr(app_run, "execute_outage_assessment", cancelled)

    # a cancel ends the script quietly (main() returns False); the log says no report is made.
    assert app_main.main() is False
    line = [message for message in app.messages if "CANCELLED" in message][-1]
    assert "Report generation cancelled" in line
    assert app.report.tables == {}


def test_a_successful_run_names_the_report_to_generate():
    app = App((PlannedOutage("FS1"),))

    app_run.execute_outage_assessment(app)

    assert any("Generate the report now from the IntReport '{}'".format(app.report.loc_name) in line
               for line in app.messages)


def test_without_an_intreport_the_run_calculates_and_builds_the_tables_but_publishes_nothing():
    app = App((PlannedOutage("FS1"),))
    folder = PFObject("Scripts", "IntFolder")
    app.script.parent = folder

    counts = app_run.execute_outage_assessment(app)

    assert counts["ScriptedReportMeta"] >= 1 and counts["ScriptedModelQuality"] >= 1
    assert app.report.tables == {} and app.report.reset_calls == 0
    assert any("standalone run" in line for line in app.messages)
    assert any("Standalone run finished" in line for line in app.messages)


def test_every_run_ends_with_the_time_per_service_and_the_number_of_calculations():
    app = App((PlannedOutage("FS1"),))

    app_run.execute_outage_assessment(app)

    text = "\n".join(app.messages)
    # the summary reads at working level, without script or PowerFactory internals.
    assert "RUN SUMMARY · where the run time went" in text and "Share of the run time" in text
    for work in ("Read the planned outages", "Quasi-dynamic simulation (QDS)", "Read the simulation results",
                 "Build the report tables", "Hand the tables over to the report", "Total run time"):
        assert work in text, work
    assert "Quasi-dynamic simulations run" in text and "Result values read" in text
    summary = text[text.index("RUN SUMMARY"):]
    for internal in ("ElmRes", "GetColumnValues", "ComStatsim.Execute", "Calls", "(Python)"):
        assert internal not in summary, internal
    assert oa_state.RUN_STATS.counts["qds_runs"] >= 1 and oa_state.RUN_STATS.counts["values"] > 0


def test_every_restore_write_is_timed_on_its_own():
    # "restore PowerFactory state" took hours; the summary must say which write took the time.
    app = App((PlannedOutage("FS1"),))

    app_run.execute_outage_assessment(app)

    parts = oa_state.RUN_STATS.parts[pf_restore.RESTORE_SERVICE]
    assert set(parts) == {pf_restore.RESTORE_STUDY_TIME, pf_restore.RESTORE_OPTION, pf_restore.RESTORE_PERIOD}
    assert oa_state.RUN_STATS.services["put the study time back after a run"][0] == 2, "after REF and after the case"
    text = "\n".join(app.messages)
    assert "of which: Put the study time back" in text and "Put the study time back after each run" in text
    assert "Restoring the original PowerFactory state." in text, "shown with its time when the restore begins"


def test_a_failed_run_also_ends_with_the_summary(monkeypatch):
    import sys
    import types
    app = App((PlannedOutage("FS1"),), qds_failure=RuntimeError("method call failed"))
    monkeypatch.setitem(sys.modules, "powerfactory", types.SimpleNamespace(GetApplication=lambda: app))

    assert app_main.main() is False

    text = "\n".join(app.messages)
    assert "PowerFactory names the cause in its own message" in text, "a refused command points at PowerFactory"
    assert text.index("FAILED") < text.index("RUN SUMMARY")
    assert "Quasi-dynamic simulation (QDS)" in text


def test_results_are_read_a_whole_column_per_call_and_the_buffer_is_deleted_after_the_run():
    app = App((PlannedOutage("FS1"),))
    pf_columns.COLUMN_BUFFER = None

    app_run.execute_outage_assessment(app)

    # the script may lie in a folder without write access; the study case takes the buffer.
    buffers = app.study.buffers
    assert len(buffers) == 1 and buffers[0].deleted and pf_columns.COLUMN_BUFFER is None
    assert not [item for item in app.script.created if item.kind == "IntVec"]
    assert oa_state.RUN_STATS.counts.get("columns_bulk", 0) > 0 and not oa_state.RUN_STATS.counts.get("values_cellwise")
    assert "Result curves read in one go (fast)" in "\n".join(app.messages)


def test_the_buffer_falls_back_to_the_script_when_the_study_case_refuses_it(monkeypatch):
    app = App((PlannedOutage("FS1"),))

    def refused(kind, name):
        raise RuntimeError("Object cannot be modified, no write access!")
    monkeypatch.setattr(app.study, "CreateObject", refused)

    buffer = pf_columns.open_column_buffer(app)
    pf_columns.close_column_buffer()

    assert buffer is not None and buffer in app.script.created and buffer.deleted


def test_without_a_buffer_every_value_is_read_alone_and_the_summary_says_so():
    class Cells(ElmRes):
        def GetValue(self, row, column):
            return [0, self.columns[column][row]]
    oa_state.RUN_STATS = runtime_stats.RunStats()
    pf_columns.COLUMN_BUFFER = None
    values = pf_columns.read_column(Cells(), 1, 2)
    assert values == [90.0, 110.0] and oa_state.RUN_STATS.counts["values_cellwise"] == 2


def test_a_kept_run_is_re_evaluated_without_any_calculation(monkeypatch):
    app = App((PlannedOutage("FS1"),))
    app_run.execute_outage_assessment(app)
    stamps = qds_store.kept_stamps(app.study)
    assert len(stamps) == 1 and all(copy.loc_name.startswith("OA_" + stamps[0]) for copy in app.study.copies)
    calculations, copies = app.qds.execute_calls, len(app.study.copies)

    real = app_request.obtain_case_request

    def choose_kept_run(*args, **kwargs):
        request = real(*args, **kwargs)
        request["evaluate_stamp"] = stamps[0]
        return request
    monkeypatch.setattr(app_request, "obtain_case_request", choose_kept_run)
    app.messages.clear()
    app_run.execute_outage_assessment(app)

    assert app.qds.execute_calls == calculations and len(app.study.copies) == copies, "nothing calculated or copied"
    text = "\n".join(app.messages)
    assert "Re-evaluating the kept results of the run {}".format(stamps[0]) in text
    assert "Report published successfully" in text


def test_a_kept_run_with_a_study_name_is_found_again(monkeypatch):
    app = App((PlannedOutage("FS1"),))
    real, chosen = app_request.obtain_case_request, {"study_name": "Winter maintenance of the northern grid 2027"}
    monkeypatch.setattr(app_request, "obtain_case_request", lambda *args, **kwargs: dict(real(*args, **kwargs), **chosen))
    app_run.execute_outage_assessment(app)
    (stamp, (study, part)), = qds_store.kept_studies(app.study).items()
    assert study == chosen["study_name"] and part and study.replace(" ", "-").startswith(part)
    assert all(len(copy.loc_name) <= 40 - qds_store.LONGEST_ENDING for copy in app.study.copies)
    calculations = app.qds.execute_calls

    chosen.update(study_name="", evaluate_stamp=stamp)
    app.messages.clear()
    app_run.execute_outage_assessment(app)
    text = "\n".join(app.messages)
    assert app.qds.execute_calls == calculations and "Report published successfully" in text
    assert "kept no result object" not in text


@pytest.mark.parametrize("study, ids, part", [
    ("", ["C1"], ""), ("Ä/B  c", ["C1"], "Ä-B-c"), ("Winter maintenance 2027", ["C1"], "Winter-main"),
    ("Winter", ["A" * 16], ""), ("a; method P {}", ["C1"], "a-method-P")])
def test_the_study_name_never_makes_an_object_name_too_long(study, ids, part):
    store = qds_store.ResultStore("261225-101500", study=study, case_ids=ids)
    assert store.study_part == part
    assert all(len(store.name_for(case_id) + "_N1PR_99") <= 41 for case_id in ids)
    assert not set("{}") & set(store.study_mark()) and "; method" not in store.study_mark()


def test_a_case_that_changed_since_the_kept_run_is_not_evaluated(monkeypatch):
    app = App((PlannedOutage("FS1"),))
    app_run.execute_outage_assessment(app)
    stamp = qds_store.kept_stamps(app.study)[0]
    for copy in app.study.copies:
        if not copy.loc_name.endswith("_REF"):
            copy.desc = ["Outage Assessment 8.0.0; case X; fingerprint another"]
    real = app_request.obtain_case_request

    def choose_kept_run(*args, **kwargs):
        request = real(*args, **kwargs)
        request["evaluate_stamp"] = stamp
        return request
    monkeypatch.setattr(app_request, "obtain_case_request", choose_kept_run)
    app.messages.clear()
    app_run.execute_outage_assessment(app)

    assert any("changed since the run {}".format(stamp) in line for line in app.messages)


def test_a_result_object_with_only_dead_terminals_says_so():
    result = ElmRes()
    result.variables = ("b:tnow", "m:u")
    result.objects = (result.time, result.term)
    result.units = ("h", "p.u.")
    result.columns = ([0.0, 1.0], [0.0, float("nan")])
    result._record_convergence()

    with pytest.raises(RuntimeError, match="all 1 recorded terminal voltages are 0 or not a number"):
        qds_extract.collect_series(result)


def test_an_unusable_result_object_is_named_in_the_run_error():
    app = App((PlannedOutage("FS1"),))

    def angles_only():
        copy = ElmRes(app.original_result.loc_name)
        copy.variables, copy.objects = ("b:tnow", "m:phiu"), (copy.time, copy.term)
        copy.units, copy.columns = ("h", "deg"), ([0.0, 1.0], [0.0, 2.0])
        return copy
    app.original_result.clone = angles_only

    with pytest.raises(runtime_errors.OutageAssessmentError) as raised:
        app_run.execute_outage_assessment(app)

    # Found right after REF, before any other run, with what the copy and the configured object record.
    error = raised.value
    assert isinstance(error, runtime_errors.RecordingError)
    assert "REF was calculated, but its kept result object 'OA_" in str(error)
    assert "records none of the variables Outage Assessment assesses" in str(error)
    assert app.qds.execute_calls == 1
    assert any(line.startswith("Recorded in the kept result object: 2 column(s): ") and "m:phiu x1" in line
               for line in error.details)
    assert any(line.startswith("Its variable selection: ") for line in error.details)
    # PowerFactory's own result object records the loading, the copy made after the run does not.
    assert any(line.startswith("Recorded there: ") and "c:loading" in line for line in error.details)
    assert any(line.startswith("Probable cause: PowerFactory's result object records the assessed variables")
               for line in error.details)
    assert "Send this report" in error.hint


# ---------------------------------------------------------------------------
# Planning cases through the complete run
# ---------------------------------------------------------------------------
def _key(outage):
    return outage.GetFullName()


def _save_cases(cases, **extra):
    config = planning_case_config.empty_case_config()
    config["cases"] = cases
    config.update(extra)
    planning_case_config.save_case_config(planning_case_config.case_config_path(_key(App().project)), config, "operator")


def test_a_case_with_two_outages_runs_them_together(monkeypatch):
    outages = (PlannedOutage("FS1"), PlannedOutage("FS2"), PlannedOutage("FS3"))
    app = App(outages)
    monkeypatch.setattr(oa_config, "CASE_SOURCE", "saved")
    _save_cases([{"id": "A", "name": "Case A", "outages": [_key(outages[0]), _key(outages[1])]}])

    app_run.execute_outage_assessment(app)

    assert app.qds.outage_options == [0, 1]
    assert app.qds.active_outages[1] == ["FS1", "FS2"], "FS3 is not part of the case"
    assert [item.outserv for item in outages] == [0, 0, 0]
    cases = app.report.tables["Cases"]["values"]
    assert cases[1, "case_name"] == "Case A"
    assert cases[1, "outage_names"] == "FS1, FS2"


def test_saved_legacy_relations_become_independent_case_runs(monkeypatch):
    import json

    outages = (PlannedOutage("FS1"), PlannedOutage("FS2"))
    app = App(outages)
    monkeypatch.setattr(oa_config, "CASE_SOURCE", "saved")
    data = planning_case_config.empty_case_config()
    data.update(schema_version=1, exclusive_groups=[["A", "B"]], cases=[
        {"id": "A", "name": "North", "outages": [_key(outages[0])]},
        {"id": "B", "name": "South", "outages": [_key(outages[1])], "requires": ["A"]},
        {"id": "AB", "name": "Both", "outages": [], "includes": ["A", "B"]},
    ])
    path = planning_case_config.case_config_path(_key(app.project))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    original = json.dumps(data)
    Path(path).write_text(original)

    app_run.execute_outage_assessment(app)

    assert app.qds.active_outages == [["FS1", "FS2"], ["FS1"], ["FS2"], ["FS1", "FS2"]]
    assert app.qds.outage_options == [0, 1, 1, 1]
    assert Path(path).read_text() == original
    assert any("Cases are now independent" in line for line in app.messages)
    assert app.report.tables["Cases"]["values"][3, "case_name"] == "Both"


def test_identical_cases_are_calculated_once_and_say_so(monkeypatch):
    outages = (PlannedOutage("FS1"), PlannedOutage("FS2"))
    app = App(outages)
    monkeypatch.setattr(oa_config, "CASE_SOURCE", "saved")
    keys = [_key(item) for item in outages]
    _save_cases([{"id": "A", "name": "A", "outages": keys}, {"id": "B", "name": "B", "outages": keys[::-1]}])

    app_run.execute_outage_assessment(app)

    assert app.qds.execute_calls == 2  # REF and A; B reuses A
    runs = app.report.tables["CalculationRuns"]["values"]
    assert runs[2, "run_kind"] == "CASE (reused)"
    # The provenance text stays in the script (log); the report shows the run kind.


def test_fixed_outages_stay_active_in_the_reference_and_every_case(monkeypatch):
    outages = (PlannedOutage("FS0"), PlannedOutage("FS1"), PlannedOutage("FS2"))
    app = App(outages)
    monkeypatch.setattr(oa_config, "CASE_SOURCE", "saved")
    _save_cases([{"id": "N", "name": "New FS1", "outages": [_key(outages[1])]}], background=[_key(outages[0])])

    app_run.execute_outage_assessment(app)

    assert app.qds.outage_options == [1, 1]
    assert app.qds.active_outages == [["FS0"], ["FS0", "FS1"]]
    assert app.qds.iopt_maint == 0 and [item.outserv for item in outages] == [0, 0, 0]
    meta = app.report.tables["ReportMeta"]["values"]
    assert meta[0, "reference_text"] == "Rfix: fixed outages FS0"


def test_v30_cancel_in_the_case_manager_changes_and_calculates_nothing(monkeypatch):
    app = App((PlannedOutage("FS1"),))
    monkeypatch.setattr(oa_config, "CASE_SOURCE", "gui")
    monkeypatch.setattr(gui_window, "run_case_manager", lambda *args, **kwargs: None)

    with pytest.raises(runtime_errors.OutageAssessmentCancelled):
        app_run.execute_outage_assessment(app)

    assert app.qds.execute_calls == 0
    assert app.study.copies == []
    assert app.report.reset_calls == 0


@pytest.mark.parametrize("previous_report", [False, True])
def test_cancel_returns_false_and_changes_nothing(monkeypatch, previous_report):
    import sys
    import types
    from copy import deepcopy

    app = App((PlannedOutage("FS1"),))
    if previous_report:
        app_run.execute_outage_assessment(app)
    tables = deepcopy(app.report.tables)
    reset_calls = app.report.reset_calls
    execute_calls = app.qds.execute_calls
    copies = list(app.study.copies)
    original_clock = (app.study_time.cDate, app.study_time.cTime)
    monkeypatch.setitem(sys.modules, "powerfactory", types.SimpleNamespace(GetApplication=lambda: app))
    monkeypatch.setattr(oa_config, "CASE_SOURCE", "gui")
    monkeypatch.setattr(gui_window, "run_case_manager", lambda *args, **kwargs: None)

    assert app_main.main() is False

    assert app.qds.execute_calls == execute_calls
    assert app.study.copies == copies
    assert app.report.reset_calls == reset_calls
    assert app.report.tables == tables, "Cancel must neither publish nor overwrite an earlier report"
    assert app.qds.results is app.original_result
    assert app.qds.iopt_maint == 0 and app.outages[0].outserv == 0
    assert (app.study_time.cDate, app.study_time.cTime) == original_clock
    assert "CANCELLED" in app.messages[-1] and "Report generation cancelled" in app.messages[-1]
    assert "ReportsNet.log" not in app.messages[-1]
    assert not any("FAILED" in line for line in app.messages)


def test_main_still_returns_success_after_publishing_a_report(monkeypatch):
    import sys
    import types

    app = App((PlannedOutage("FS1"),))
    monkeypatch.setitem(sys.modules, "powerfactory", types.SimpleNamespace(GetApplication=lambda: app))

    assert app_main.main() is True
    assert app.report.reset_calls == 1
    assert app.report.tables


def test_v31_without_tkinter_the_saved_configuration_is_used(monkeypatch):
    outages = (PlannedOutage("FS1"), PlannedOutage("FS2"))
    app = App(outages)
    monkeypatch.setattr(oa_config, "CASE_SOURCE", "gui")
    _save_cases([{"id": "A", "name": "A", "outages": [_key(outages[1])]}])

    def unavailable(*_args, **_kwargs):
        raise gui_qt.CaseManagerUnavailable("no display")
    monkeypatch.setattr(gui_window, "run_case_manager", unavailable)

    app_run.execute_outage_assessment(app)

    assert app.qds.active_outages[1] == ["FS2"]
    assert any("Using the saved configuration revision 1" in line for line in app.messages)


def test_v31_without_tkinter_and_without_configuration_falls_back_to_one_case_per_outage(monkeypatch):
    app = App((PlannedOutage("FS1"), PlannedOutage("FS2")))
    monkeypatch.setattr(oa_config, "CASE_SOURCE", "gui")

    def unavailable(*_args, **_kwargs):
        raise gui_qt.CaseManagerUnavailable("no display")
    monkeypatch.setattr(gui_window, "run_case_manager", unavailable)

    app_run.execute_outage_assessment(app)

    assert app.qds.active_outages[1:] == [["FS1"], ["FS2"]]
    meta = app.report.tables["ReportMeta"]["values"]
    assert "case manager unavailable" in meta[0, "case_source_text"]


def _damaged_cases():
    path = Path(planning_case_config.case_config_path(_key(App().project)))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{ not json", encoding="utf-8")
    return path


def test_the_case_manager_opens_when_the_saved_cases_are_damaged(monkeypatch):
    outage = PlannedOutage("FS1")
    app, path = App((outage,)), _damaged_cases()
    monkeypatch.setattr(oa_config, "CASE_SOURCE", "gui")
    opened = {}

    def window(_records, config, *_args, **kwargs):
        opened.update(kwargs, cases=list(config["cases"]))
        return dict(config, cases=[{"id": "A", "name": "A", "outages": [_key(outage)]}])
    monkeypatch.setattr(gui_window, "run_case_manager", window)

    app_run.execute_outage_assessment(app)

    assert opened["cases"] == [] and str(path) in opened["damage"] and "cannot be read" in opened["damage"]
    assert path.read_text(encoding="utf-8") == "{ not json" and list(path.parent.glob(path.name + "*")) == [path]
    assert any("WARNING" in line and str(path) in line for line in app.messages)
    assert "with unsaved changes" in app.report.tables["ReportMeta"]["values"][0, "case_source_text"]


@pytest.mark.parametrize("source", ["gui", "saved"])
def test_without_the_window_damaged_cases_stop_the_run_before_any_calculation(monkeypatch, source):
    app, path = App((PlannedOutage("FS1"),)), _damaged_cases()
    monkeypatch.setattr(oa_config, "CASE_SOURCE", source)

    def unavailable(*_args, **_kwargs):
        raise gui_qt.CaseManagerUnavailable("no display")
    monkeypatch.setattr(gui_window, "run_case_manager", unavailable)

    with pytest.raises(runtime_errors.OutageAssessmentError, match="cannot be read") as error:
        app_run.execute_outage_assessment(app)
    assert str(path) in str(error.value) and app.qds.execute_calls == 0


@pytest.mark.parametrize("change, unsaved", [
    ({}, False), ({"assessments": ["n-0", "n-1"]}, True), ({"settings": {"monitoring_grids": ("D7",)}}, False),
    ({"settings": {"monitoring_grids": ("D8",)}}, True), ({"background": ["FS1"]}, True)])
def test_the_source_of_the_cases_names_unsaved_changes_and_only_those(monkeypatch, change, unsaved):
    _save_cases([], settings={"monitoring_grids": ["D7"]})
    monkeypatch.setattr(oa_config, "CASE_SOURCE", "gui")
    monkeypatch.setattr(gui_window, "run_case_manager", lambda _records, config, *_args, **_kwargs: dict(config, **change))
    request = app_request.obtain_case_request(App(()), [], [], (None, None), runtime_logger.RunLogger(App(())))
    assert ("with unsaved changes" in request["source_text"]) is unsaved


def test_case_with_a_rule_conflict_is_reported_and_not_calculated(monkeypatch):
    outages = (PlannedOutage("FS1"), PlannedOutage("FS2"))
    app = App(outages)
    monkeypatch.setattr(oa_config, "CASE_SOURCE", "saved")
    keys = [_key(item) for item in outages]
    _save_cases([{"id": "A", "name": "A", "outages": keys}],
                rules=[{"kind": "not_overlap", "first": keys[0], "second": keys[1]}])

    app_run.execute_outage_assessment(app)

    assert app.qds.execute_calls == 1  # the reference only
    cases = app.report.tables["Cases"]["values"]
    assert cases[1, "assessment"] == oa_config.ASSESSMENT_NOT_EVALUATED
    assert "must not overlap" in cases[1, "assessment_detail"]


def test_a_failing_comparison_fails_only_its_own_case(monkeypatch):
    outages = (PlannedOutage("FS1"), PlannedOutage("FS2"))
    app = App(outages)
    monkeypatch.setattr(oa_config, "CASE_SOURCE", "saved")
    _save_cases([{"id": "A", "name": "A", "outages": [_key(outages[0])]},
                 {"id": "B", "name": "B", "outages": [_key(outages[1])]}])
    real = core_compare.compare_case

    def compare(result, *args, **kwargs):
        if result["id"] == "A":
            raise KeyError("broken element")
        return real(result, *args, **kwargs)
    monkeypatch.setattr(core_compare, "compare_case", compare)

    app_run.execute_outage_assessment(app)

    assert app.qds.execute_calls == 3, "B still runs after A failed"
    cases = app.report.tables["Cases"]["values"]
    assert cases[1, "assessment"] == oa_config.ASSESSMENT_NOT_EVALUATED
    assert "comparison with the reference failed" in cases[1, "assessment_detail"]
    assert cases[2, "assessment"] != oa_config.ASSESSMENT_NOT_EVALUATED
    runs = app.report.tables["CalculationRuns"]["values"]
    assert runs[1, "result_object"].endswith("_A"), "the ElmRes of the failed comparison is kept"
    assert [item.outserv for item in outages] == [0, 0] and app.qds.iopt_maint == 0


class Monitor(PFObject):
    """An IntMon as PowerFactory has it: AddVar appends to vars; Delete takes it out of its result object."""

    def __init__(self, name, owner=None, **attributes):
        attributes.setdefault("vars", [])
        super().__init__(name, "IntMon", **attributes)
        self.owner = owner

    def AddVar(self, variable):
        self.vars = list(self.vars) + [variable]

    def Delete(self):
        self.owner.monitors.remove(self)


class MonitoredResult(ElmRes):
    """A bound result object whose variable selection (IntMon objects) can be read and extended."""

    def __init__(self, monitors, writable=True):
        super().__init__()
        self.monitors = list(monitors)
        self.writable = writable

    def GetContents(self, pattern="*", *_recursive):
        return list(self.monitors) if pattern == "*.IntMon" else []

    def CreateObject(self, kind, name):
        if not self.writable:
            raise RuntimeError("Object cannot be modified, no write access!")
        monitor = Monitor(name, self)
        self.monitors.append(monitor)
        return monitor


def test_without_assessed_variables_the_default_variables_are_added_for_the_run_and_removed_afterwards():
    # the script adds PowerFactory's default variables itself; the engineer does nothing.
    app = App((PlannedOutage("FS1"),))
    result = app.original_result = app.qds.results = MonitoredResult([])
    selections = []
    execute = app.qds.Execute

    def watched():
        selections.append(sorted((monitor.classnm, tuple(monitor.vars)) for monitor in result.monitors))
        return execute()
    app.qds.Execute = watched

    app_run.execute_outage_assessment(app)

    assert selections[0] == [("ElmLne", ("c:loading",)), ("ElmTerm", ("m:u",)), ("ElmTr2", ("c:loading",)),
                             ("ElmTr3", ("c:loading",))], "every run records loading and voltage"
    assert result.monitors == [], "the result object is as before the run"
    text = "\n".join(app.messages)
    assert ("Added the default variables the result object 'Configured QDS Result' did not select yet, for this run: "
            "ElmLne c:loading, ElmTr2 c:loading, ElmTr3 c:loading, ElmTerm m:u.") in text
    assert app.qds.execute_calls == 2


def test_default_variables_that_cannot_be_added_stop_before_any_calculation():
    app = App((PlannedOutage("FS1"),))
    app.original_result = app.qds.results = MonitoredResult([Monitor("Bus", classnm="ElmTerm", vars=["m:P"])],
                                                            writable=False)

    with pytest.raises(runtime_errors.RecordingError, match="could not add the default variables") as error:
        app_run.execute_outage_assessment(app)

    assert "Add default variables" in error.value.hint
    assert app.qds.execute_calls == 0 and app.study.copies == []
    assert app.qds.iopt_maint == 0 and app.qds.results is app.original_result


@pytest.mark.parametrize("answer", [1, RuntimeError("Object is locked")])
def test_default_variables_that_cannot_be_removed_are_reported_and_stop_the_run(monkeypatch, answer):
    app = App((PlannedOutage("FS1"),))
    result = app.original_result = app.qds.results = MonitoredResult([])

    def refused(monitor):
        if isinstance(answer, Exception):
            raise answer
        return answer
    monkeypatch.setattr(Monitor, "Delete", refused)

    with pytest.raises(runtime_errors.OutageAssessmentError, match="could not fully restore PowerFactory state"):
        app_run.execute_outage_assessment(app)

    assert len(result.monitors) == 4 and app.qds.iopt_maint == 0 and app.qds.iEnableParal == 0
    text = "\n".join(app.messages)
    assert "Original PowerFactory state restored and verified" not in text
    assert text.count("ERROR  PowerFactory state could not be restored") == 4
    assert oa_state.RUN_CONTEXT["restore"].startswith("NOT fully restored: ")


def test_a_result_object_made_for_an_empty_binding_records_the_default_variables():
    app = App((PlannedOutage("FS1"),))
    app.qds.results = None
    selections = []
    execute = app.qds.Execute

    def watched():
        if app.qds.results is not None:
            selections.append(len(app.qds.results.monitors))
        return execute()
    app.qds.Execute = watched
    app.study.CreateObject = lambda kind, name: MonitoredResult([])

    app_run.execute_outage_assessment(app)

    assert selections == [4, 4], "REF once more, then the case"
    assert app.qds.results.monitors == [], "it stays bound, without the variables of the run"


def test_an_unreadable_result_binding_is_not_taken_for_an_empty_one():
    class Unreadable(QDS):
        def __getattribute__(self, name):
            if name == "results" and object.__getattribute__(self, "execute_calls"):
                raise RuntimeError("method call failed")
            return super().__getattribute__(name)
    app = App((PlannedOutage("FS1"),))
    app.qds = Unreadable(app.original_result, app.study_time)

    with pytest.raises(runtime_errors.OutageAssessmentError, match="results could not be read afterwards"):
        app_run.execute_outage_assessment(app)

    assert app.qds.__dict__["results"] is app.original_result and app.study.copies == []


def test_only_the_default_variables_not_selected_yet_are_added_in_every_run():
    # the default variables are created in every run, not only without loading or voltage.
    app = App((PlannedOutage("FS1"),))
    lines = Monitor("Lines", classnm="ElmLne", vars=["c:loading", "m:P:bus1"])
    one_line = Monitor("One transformer", obj_id=PFObject("T1", "ElmTr2"), classnm="ElmTr2", vars=["c:loading"])
    result = app.original_result = app.qds.results = MonitoredResult([lines, one_line])
    selections = []
    execute = app.qds.Execute

    def watched():
        selections.append(sorted((monitor.classnm, tuple(monitor.vars)) for monitor in result.monitors
                                 if monitor.loc_name.startswith("OA_default_")))
        return execute()
    app.qds.Execute = watched

    app_run.execute_outage_assessment(app)

    # A set for one transformer does not record the others: ElmTr2 is added class-wide as well.
    assert selections[0] == [("ElmTerm", ("m:u",)), ("ElmTr2", ("c:loading",)), ("ElmTr3", ("c:loading",))]
    assert result.monitors == [lines, one_line] and app.qds.execute_calls == 2
    assert "already selected: ElmLne c:loading" in "\n".join(app.messages)


def test_missing_default_variables_that_cannot_be_added_warn_when_loading_is_recorded():
    app = App((PlannedOutage("FS1"),))
    lines = Monitor("Lines", classnm="ElmLne", vars=["c:loading"])
    result = app.original_result = app.qds.results = MonitoredResult([lines], writable=False)

    app_run.execute_outage_assessment(app)

    assert app.qds.execute_calls == 2 and result.monitors == [lines]
    assert any("WARNING" in line and "Not every default variable could be added" in line for line in app.messages)


def test_parallel_computation_is_switched_on_for_the_run_and_put_back():
    # 'Parallel computation' (iEnableParal) is off by default.
    app = App((PlannedOutage("FS1"),))
    seen = []
    execute = app.qds.Execute

    def watched():
        seen.append(app.qds.iEnableParal)
        return execute()
    app.qds.Execute = watched

    app_run.execute_outage_assessment(app)

    assert seen == [1, 1] and app.qds.iEnableParal == 0
    assert any("Switched parallel computation [iEnableParal] on for this run (it was 0)" in line for line in app.messages)
    assert pf_restore.RESTORE_PERIOD in oa_state.RUN_STATS.parts[pf_restore.RESTORE_SERVICE]


def test_an_unreadable_variable_selection_is_left_to_the_check_after_the_first_run():
    logger = runtime_logger.RunLogger(App(()), "standard")
    guard = pf_restore.StateGuard()
    assert qds_recording.ensure_default_variables(guard, None, logger) == []
    assert qds_recording.ensure_default_variables(guard, ElmRes(), logger) == []
    odd = MonitoredResult([Monitor("Odd", vars=None)])
    assert qds_recording.ensure_default_variables(guard, odd, logger) == [] and len(odd.monitors) == 1

    class NoContents:
        loc_name = "Result"
    assert qds_recording.selected_variables(NoContents()) is None


def test_a_run_too_large_for_the_free_memory_stops_before_any_calculation(monkeypatch):
    # a run failed on a fixed cell limit only after its QDS had run for 40 minutes.
    app = App((PlannedOutage("FS1"), PlannedOutage("FS2")))
    app.relevant = {"ElmLne": [PFObject("L{}".format(n), "ElmLne") for n in range(100)],
                    "ElmTerm": [PFObject("B", "ElmTerm", systype=0, iUsage=0),
                                PFObject("1_CN", "ElmTerm", systype=0, iUsage=2)]}
    monkeypatch.setattr(qds_run_size, "available_memory_bytes", lambda: 1000)

    with pytest.raises(runtime_errors.OutageAssessmentError, match="needs about .* of memory, but only 0 MB of memory are free") as error:
        app_run.execute_outage_assessment(app)

    assert "Equipment in the network scope: 101 (100 lines, 1 nodes)" in "\n".join(error.value.details)
    assert app.qds.execute_calls == 0 and app.study.copies == []
    assert app.qds.iopt_maint == 0 and app.qds.results is app.original_result
    assert (app.study_time.cDate, app.study_time.cTime) == (20140501, 0)


def test_a_run_that_fits_logs_its_size_and_is_calculated(monkeypatch):
    app = App((PlannedOutage("FS1"),))
    app.relevant = {"ElmLne": [PFObject("L", "ElmLne")]}
    monkeypatch.setattr(qds_run_size, "available_memory_bytes", lambda: 16 * 10 ** 9)

    app_run.execute_outage_assessment(app)

    assert any("Size of the run: 1 elements in the network scope (1 lines)" in line and "of 16.0 GB free" in line
               for line in app.messages)
    assert app.qds.execute_calls == 2


def test_reading_a_result_object_checks_the_free_memory_instead_of_a_cell_limit(monkeypatch):
    monkeypatch.setattr(qds_run_size, "available_memory_bytes", lambda: 10)
    with pytest.raises(RuntimeError, match="Reading this result object needs about .* series x 2 time steps"):
        qds_extract.collect_series(ElmRes())
    monkeypatch.setattr(qds_run_size, "available_memory_bytes", lambda: None)
    assert qds_extract.collect_series(ElmRes())[0], "without a known free memory the read goes ahead"


def test_the_memory_estimate_holds_two_value_arrays_and_the_cases():
    assert qds_run_size.run_memory_estimate(1000, 100, 3) == 1000 * (2 * 8 * 100 + oa_config.RESULT_SERIES_BYTES + 3 * oa_config.CASE_SERIES_BYTES)
    assert oa_values.memory_text(2.5e9) == "2.5 GB" and oa_values.memory_text(3.5e8) == "350 MB"
    free = qds_run_size.available_memory_bytes()
    assert free is None or (isinstance(free, int) and free > 0)


def test_reused_case_names_the_result_object_it_shares(monkeypatch):
    outages = (PlannedOutage("FS1"),)
    app = App(outages)
    monkeypatch.setattr(oa_config, "CASE_SOURCE", "saved")
    _save_cases([{"id": "A", "name": "A", "outages": [_key(outages[0])]},
                 {"id": "B", "name": "B", "outages": [_key(outages[0])]}])

    app_run.execute_outage_assessment(app)

    runs = app.report.tables["CalculationRuns"]["values"]
    assert runs[2, "result_object"].endswith("_A (shared with A)")


def test_every_case_is_judged_once_and_all_pages_show_that_verdict(monkeypatch):
    app = App((PlannedOutage("FS1"), PlannedOutage("FS2")))
    calls = []
    real = core_judgement.assess_case
    monkeypatch.setattr(core_judgement, "assess_case", lambda results, case: calls.append(case["id"]) or real(results, case))

    app_run.execute_outage_assessment(app)

    assert sorted(calls) == ["OUT01", "OUT02"]
    cases = app.report.tables["Cases"]["values"]
    comparison = app.report.tables["CaseComparison"]["values"]
    last = max(row for row, field in comparison if field == "element_name")
    assert comparison[last, "element_name"] == "Assessment"
    assert [comparison[last, "case_a_text"], comparison[last, "case_b_text"]] == [cases[1, "assessment"], cases[2, "assessment"]]


def test_windows_off_the_time_axis_are_compared_in_full_and_said_so(monkeypatch):
    app = App((PlannedOutage("FS1", starttime=None, endtime=None),))

    app_run.execute_outage_assessment(app)

    assert any("cannot be placed on the time axis" in line for line in app.messages)


H = 3600


def test_outage_span_runs_from_the_first_start_to_one_step_after_the_last_end():
    """No step before the first start: it may fall into another network state (a loading without a value)."""
    first, second = (OUTAGE_START + 600, OUTAGE_START + 2 * H + 600), (OUTAGE_START + 5 * H, OUTAGE_START + 6 * H)

    assert qds_period.outage_span([second, first], H) == (OUTAGE_START, OUTAGE_START + 7 * H)
    assert qds_period.outage_span([(OUTAGE_START, OUTAGE_END)], H) == (OUTAGE_START, OUTAGE_END + 1 + H)
    assert qds_period.outage_span([(OUTAGE_START, None)], H) is None, "an unreadable window leaves the span unknown"
    assert qds_period.outage_span([], H) is None
    assert qds_period.outage_span([first], None) is None


def _watch_periods(app):
    seen, real = [], app.qds.Execute

    def execute():
        seen.append((app.qds.calcPeriod, app.qds.startTime, app.qds.endTime))
        return real()
    app.qds.Execute = execute
    return seen


def test_every_run_calculates_the_span_of_the_planned_outages_and_the_qds_is_restored(monkeypatch):
    """calcPeriod 0 with an old user-defined period: REF and the case run over the outage span, then all is back."""
    early = PlannedOutage("FS1", starttime=OUTAGE_START + 2 * H, endtime=OUTAGE_START + 4 * H)
    late = PlannedOutage("FS2", starttime=OUTAGE_START + 30 * H, endtime=OUTAGE_START + 31 * H)
    app = App((early, late))
    app.qds.calcPeriod, app.qds.date, app.qds.stepNumber = 0, 20140101, 24
    original = (app.qds.calcPeriod, app.qds.startTime, app.qds.endTime, app.qds.stepNumber)
    seen = _watch_periods(app)
    monkeypatch.setattr(oa_config, "CASE_SOURCE", "saved")
    _save_cases([{"id": "A", "name": "A", "outages": [_key(early), _key(late)]}])

    app_run.execute_outage_assessment(app)

    span = (4, OUTAGE_START + 2 * H, OUTAGE_START + 32 * H)
    assert seen == [span, span], "REF and the case calculate the same period"
    assert (app.qds.calcPeriod, app.qds.startTime, app.qds.endTime, app.qds.stepNumber) == original
    text = "\n".join(app.messages)
    assert "QDS period for every run: " in text and "restored afterwards" in text
    assert "Restored the QDS period" in text
    assert app.report.tables["Cases"]["values"][1, "assessment"] not in (oa_config.ASSESSMENT_NOT_EVALUATED, oa_config.ASSESSMENT_SKIPPED)


def test_with_the_outage_span_no_outage_lies_outside_the_simulated_period():
    """The ComStatsim period would put the outage outside; the span follows the outages, so the case can run."""
    outage = PlannedOutage("FS1", starttime=PERIOD_END + 10 * H, endtime=PERIOD_END + 12 * H)
    records = [pf_outages._outage_record(outage)]
    config = planning_case_config.empty_case_config()
    config["cases"] = [{"id": "A", "name": "A", "outages": [records[0]["key"]]}]

    assert planning_requests.resolve_request(config, records, (PERIOD_START, PERIOD_END))["cases"][0]["status"] == oa_config.PLAN_READY

    editor = gui_editor.CaseEditor(records, planning_case_config.empty_case_config(), (PERIOD_START, PERIOD_END))
    assert editor.outage_status(records[0]) == "in simulated period"
    assert "first to the last planned outage" in editor.qds_text


class StrictQds(PFObject):
    """ComStatsim that checks every write as PowerFactory does: the end must not lie before the beginning."""

    def __init__(self, **attributes):
        object.__setattr__(self, "violations", [])
        super().__init__("QDS", "ComStatsim", **attributes)

    def __setattr__(self, name, value):
        object.__setattr__(self, name, value)
        start, end = getattr(self, "startTime", None), getattr(self, "endTime", None)
        if name in ("startTime", "endTime") and start is not None and end is not None and end < start:
            self.violations.append((name, start, end))


@pytest.mark.parametrize("old", [(PERIOD_START - 400 * 86400, PERIOD_START - 300 * 86400),  # old period years before
                                 (PERIOD_START + 400 * 86400, PERIOD_START + 500 * 86400)])  # and years after
def test_the_qds_period_is_written_without_an_invalid_state_in_between(old):
    qds = StrictQds(calcPeriod=0, date=20140101, stepNumber=24, stepSize=1, stepUnit=2, startTime=old[0], endTime=old[1])
    plan = {"windows": {"FS1": (OUTAGE_START, OUTAGE_START + 2 * H)}}
    guard = pf_restore.StateGuard()
    settings.activate_settings({})
    try:
        span = qds_period.set_qds_span(guard, qds, [plan], runtime_logger.RunLogger(App()))
        assert span["span"] == (OUTAGE_START, OUTAGE_START + 3 * H)
        assert qds.violations == [], "PowerFactory reports 'Inconsistent data' for every such write"
        assert guard.restore() == []
    finally:
        settings.reset_settings()
    assert (qds.calcPeriod, qds.startTime, qds.endTime, qds.stepNumber) == (0, old[0], old[1], 24)
    assert qds.violations == [], "nor while restoring"


def test_a_run_with_an_expansion_stage_logs_the_change_and_names_it_on_the_quality_page(monkeypatch):
    app = App((PlannedOutage("FS1"),))
    monkeypatch.setattr(ElmRes, "clone", lambda self: StagedElmRes())

    app_run.execute_outage_assessment(app)

    text = "\n".join(app.messages)
    assert "Time-dependent operation: " in text and "Line B" in text
    quality = app.report.tables["ModelQuality"]["values"]
    checks = {quality[row, "check_name"]: quality[row, "message"] for (row, field) in quality if field == "check_name"}
    assert "not in operation" in checks["Time-dependent operation"]


def test_an_empty_result_binding_does_not_stop_the_run_when_powerfactory_binds_its_own(monkeypatch):
    app = App((PlannedOutage("FS1"),))
    app.qds.results = None
    real = app.qds.Execute

    def execute():
        if app.qds.results is None:
            app.qds.results = ElmRes("Quasi-Dynamic Simulation AC")  # PowerFactory binds its default object
        return real()
    app.qds.Execute = execute

    app_run.execute_outage_assessment(app)

    assert app.qds.execute_calls == 2, "REF and the case, nothing calculated twice"
    assert app.report.tables
    assert any("ComStatsim.results is empty" in line for line in app.messages)


def test_an_empty_result_binding_gets_an_empty_result_object_when_powerfactory_binds_none(monkeypatch):
    app = App((PlannedOutage("FS1"),))
    app.qds.results = None
    created = []

    def create(kind, name):
        assert kind == "ElmRes"
        obj = ElmRes(name)
        created.append(obj)
        return obj
    app.study.CreateObject = create

    app_run.execute_outage_assessment(app)

    assert len(created) == 1 and app.qds.results is created[0], "created once, left bound for the next runs"
    assert app.qds.execute_calls == 3, "REF once more after binding, then the case"
    assert any("created the empty result object" in line for line in app.messages)


# ---------------------------------------------------------------------------
# n-1 only: the contingency analysis with its own time sweep, no quasi-dynamic simulation
# ---------------------------------------------------------------------------
class N1Sub(PFObject):
    """One sub-result of the time sweep: rows are contingencies, columns line loadings."""

    def __init__(self, moment, rows, lines, loading):
        super().__init__("sub", "ElmRes", cnttime=moment)
        self._rows, self._lines, self._loading = rows, lines, loading

    def Load(self):
        return None

    def Release(self):
        return None

    def GetNumberOfRows(self):
        return len(self._rows)

    def GetNumberOfColumns(self):
        return len(self._lines)

    def GetObject(self, column):
        return self._lines[column]

    def GetVariable(self, column):
        return "c:loading"

    def GetObjectValue(self, row):
        return [0, self._rows[row]]

    def GetValue(self, row, column):
        return [0, self._loading]


class N1Folder(PFObject):
    def __init__(self, subs):
        super().__init__("Contingency Analysis AC", "ElmRes")
        self._subs = subs

    def GetContents(self, pattern="*", *_args):
        return list(self._subs)

    def clone(self):
        return N1Folder(list(self._subs))


class N1Outage(PFObject):
    def SetObjs(self, elements):
        self.elements = list(elements)
        return 0

    def GetObject(self, index):
        return self.elements[index] if index < len(self.elements) else None


class TimeSweep(PFObject):
    """A ComSimoutage as PowerFactory 2026 runs it: with calcPeriod 4 the study times are startTime..endTime
    (exclusive); a planned outage applies inside its window when isPlannedOutages is set and it is not Ignored."""

    def __init__(self, name, planned, lines):
        super().__init__(name, "ComSimoutage", iEnableTS=0, isPlannedOutages=0, calcPeriod=0, startTime=0, endTime=0,
                         stepSize=1, stepUnit=2, stepNumber=1, studyTime=[0], bIgnoreTime=[0.0], loadmax=80.0,
                         vlmin=0.95, vlmax=1.05, p_rescnt=None)
        self._planned, self._lines, self._outages, self.runs = planned, lines, [], []

    def CreateObject(self, kind, name):
        outage = N1Outage(name, kind, outserv=0)
        self._outages.append(outage)
        return outage

    def GetContents(self, pattern="*", *_args):
        return list(self._outages) if pattern in ("*", "*.ComOutage") else []

    def Execute(self):
        step = self.stepSize * {0: 1, 1: 60, 2: 3600, 3: 86400}[self.stepUnit]
        times = [float(moment) for moment in range(int(self.startTime), int(self.endTime), int(step))]
        self.runs.append((self.isPlannedOutages, len(times)))
        subs = []
        for moment in times:
            active = [fs for fs in self._planned if self.isPlannedOutages and fs.outserv == 0
                      and fs.starttime <= moment < fs.endtime]
            off = {id(item) for fs in active for item in fs.components}
            rows = [outage for outage in self._outages if outage.outserv == 0 and id(outage.elements[0]) not in off]
            lines = [line for line in self._lines if id(line) not in off]
            subs.append(N1Sub(moment, rows, lines, 110.0 if active else 90.0))
        self.p_rescnt = N1Folder(subs)
        return 0


class N1StudyCase(StudyCase):
    def __init__(self, app):
        super().__init__()
        self.app = app

    def CreateObject(self, kind, name):
        assert kind == "ComSimoutage"
        command = TimeSweep(name, self.app.outages, self.app.lines)
        self.copies.append(command)
        return command


def _n1_only_app(with_qds=True):
    lines = [PFObject("Line {}".format(number), "ElmLne") for number in (1, 2, 3)]
    outage = PlannedOutage("FS1", equipment=[lines[1]])
    app = App((outage,))
    app.lines = lines
    app.study = N1StudyCase(app)
    app.GetCalcRelevantObjects = lambda pattern, *_args: [line for line in lines if pattern == "*.ElmLne"]
    if not with_qds:
        app.qds = None
    # PowerFactory's own contingency analysis, empty as after opening its dialog: it is never used.
    app.study.copies.append(TimeSweep("Contingency Analysis", [], []))
    return app, outage, lines


@pytest.mark.parametrize("with_qds", [True, False], ids=["comstatsim-untouched", "no-comstatsim"])
def test_n1_only_runs_the_time_sweep_over_the_outage_windows_without_any_qds(monkeypatch, with_qds):
    app, outage, lines = _n1_only_app(with_qds)
    monkeypatch.setattr(oa_config, "CASE_SOURCE", "saved")
    _save_cases([{"id": "A", "name": "Case A", "outages": [_key(outage)]}], assessments=["n-1", "(n-1)'"],
                settings={"n1_method": "full"})

    counts = app_run.execute_outage_assessment(app)

    if with_qds:
        assert app.qds.execute_calls == 0 and app.qds.iopt_maint == 0, "the QDS is neither run nor changed"
        assert (app.qds.startTime, app.qds.endTime, app.qds.calcPeriod) == (PERIOD_START, PERIOD_END, 4)
    created = [item for item in app.study.copies if item.kind == "ComSimoutage" and item.loc_name.startswith("OA_")]
    assert len(created) == 1 and [item.loc_name for item in created[0]._outages] == ["Line 1", "Line 2", "Line 3"]
    own = next(item for item in app.study.copies if item.loc_name == "Contingency Analysis")
    assert own.runs == [], "the study case's own contingency analysis is not used"
    # n-1 (no planned outage) and (n-1)' (FS1 active) over the window, every 60 min: 24 study times each.
    assert created[0].runs == [(0, 24), (1, 24)]
    assert outage.outserv == 0 and created[0].isPlannedOutages == 0, "everything written is restored"
    assert counts["ScriptedCases"] == 1
    cases = app.report.tables["Cases"]["values"]
    assert cases[0, "case_name"] == "Case A" and cases[0, "assessment"] == oa_config.ASSESSMENT_SKIPPED
    assert "n-1 only" in cases[0, "assessment_detail"]
    meta = app.report.tables["ReportMeta"]["values"]
    assert meta[0, "run_mode"] == "n-1/(n-1)' ONLY - NO QUASI-DYNAMIC SIMULATION"
    quality = app.report.tables["ModelQuality"]["values"]
    rows = {quality[row, "check_name"]: row for (row, field) in quality if field == "check_name"}
    n1 = rows["n-1 A"]
    assert quality[n1, "status"] == "FAIL" and "NEW" in quality[n1, "message"], "FS1 overloads lines 1 and 3 under n-1"
    assert "at the n-1/(n-1)' time steps inside the outage windows" in quality[rows["Assessment scope"], "message"]
    assert "could not be evaluated" not in meta[0, "contingency_text"] and quality[rows["Evaluated cases"], "status"] == "INFO"
    assert any("n-0/(n-0)' is not ticked: no quasi-dynamic simulation" in line for line in app.messages)


def test_n0_without_a_comstatsim_stops_before_anything_is_calculated(monkeypatch):
    app, outage, _ = _n1_only_app(with_qds=False)
    monkeypatch.setattr(oa_config, "CASE_SOURCE", "saved")
    _save_cases([{"id": "A", "name": "Case A", "outages": [_key(outage)]}], assessments=["n-0", "n-1"])

    with pytest.raises(runtime_errors.OutageAssessmentError, match="n-0/\\(n-0\\)' \\(the quasi-dynamic simulation\\) cannot be calculated"):
        app_run.execute_outage_assessment(app)
    assert not [item for item in app.study.copies if item.loc_name.startswith("OA_")]


@pytest.fixture
def voltages_off():
    settings.activate_settings({"assess_voltage": False})
    yield
    settings.reset_settings()


def test_with_voltages_off_no_node_voltage_is_selected_for_recording(voltages_off):
    logger = runtime_logger.RunLogger(App(()), "standard")
    result = MonitoredResult([])

    qds_recording.ensure_default_variables(pf_restore.StateGuard(), result, logger)

    assert [monitor.classnm for monitor in result.monitors] == ["ElmLne", "ElmTr2", "ElmTr3"]


def test_with_voltages_off_the_node_columns_are_not_read(voltages_off):
    result, read = ElmRes(), []
    fill = result.GetColumnValues
    result.GetColumnValues = lambda vector, column: read.append(result.variables[column]) or fill(vector, column)

    series = qds_extract.collect_series(result)[0]

    assert [item["category"] for item in series] == ["line"]
    assert "m:u" not in read and "c:loading" in read


def test_with_voltages_off_the_nodes_do_not_count_for_the_size_of_the_run(voltages_off):
    app = App(())
    app.relevant = {"ElmLne": [PFObject("L", "ElmLne")], "ElmTerm": [PFObject("B", "ElmTerm", systype=0, iUsage=0)]}

    assert qds_run_size.assessed_element_counts(app) == {"ElmLne": 1}


def test_the_reference_beside_the_case_maximum_is_the_one_of_the_same_time():
    # REF is highest at the first step, the case at the second one, where REF is low.
    judged = _judge([("line", "Line A", [24.4, 14.5])], [("line", "Line A", [20.0, 126.4])])

    assert (judged['reference_coincident_loading'], judged['reference_max_loading']) == (14.5, 24.4)
    detail = report_cases.assessment_detail(judged)
    assert detail.startswith("Loading max 126.4 % on Line A at 2014-01-01 08:00 (REF at the same time 14.5 %; "
                             "highest REF value of the element 24.4 % at 2014-01-01 07:00)")
