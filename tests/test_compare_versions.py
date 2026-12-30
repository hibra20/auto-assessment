"""main_qt.py against the package in one run: the same request for both, honest verdicts and times."""

from __future__ import annotations

import copy
import importlib.util
import json
import os
import subprocess
import sys

import pytest

from _paths import ROOT, tool

SCRIPT = tool("compare_versions.py")
if SCRIPT is None or not (ROOT / "outage-assessment" / "main_qt.py").is_file():
    pytest.skip("development tool not in this checkout", allow_module_level=True)

SPEC = importlib.util.spec_from_file_location("compare_versions", SCRIPT)
script = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(script)


COMPLETE = '''
import runpy, sys, types
import test_outage_assessment_report as report

app, outage, lines = report._n1_only_app()
app.script.parent = app.study if sys.argv[2] == "study" else app.report
if sys.argv[3] == "saved":
    report._save_cases([{"id": "A", "name": "Case A", "outages": [report._key(outage)]}], assessments=["n-1"],
                       settings={"n1_parallel_sweep": True}, html_report=True)


class Application:
    """As in PowerFactory: when one Application object goes, every other one is deleted with it."""
    alive = []

    def __init__(self):
        self.alive.append(id(self))

    def __getattr__(self, name):
        if id(self) not in self.alive:
            raise RuntimeError("app is already deleted")
        return getattr(app, name)

    def __del__(self):
        self.alive.clear()


sys.modules["powerfactory"] = types.SimpleNamespace(GetApplication=Application)
runs = runpy.run_path(sys.argv[1], run_name="compare")["main"]()
print("RUNS", [run["kind"] for run in runs], "TABLES", len(app.report.tables))
print("\\n".join(app.messages))
'''


def _complete(tmp_path, place="study", cases="saved"):
    environment = dict(os.environ, HOME=str(tmp_path), USERPROFILE=str(tmp_path), PYTHONPATH=os.pathsep.join(
        [str(ROOT / "tests"), str(ROOT / "outage-assessment")]))
    done = subprocess.run([sys.executable, "-c", COMPLETE, str(SCRIPT), place, cases], capture_output=True, text=True,
                          env=environment, cwd=tmp_path, timeout=300)
    assert done.returncode == 0, done.stderr[-3000:]
    return done.stdout


def test_both_versions_calculate_the_saved_cases_and_agree(tmp_path):
    output = _complete(tmp_path)
    assert "RUNS ['main_qt', 'package', 'package', 'main_qt'] TABLES 0" in output, output[-3000:]
    report = next((tmp_path / "OutageAssessment" / "version_comparisons").glob("*/report.txt")).read_text(encoding="utf-8")
    assert "main_qt / package: GLEICH\n" in report, report
    assert "main_qt, Durchgang 1 / 2: GLEICH\n" in report and "package, Durchgang 1 / 2: GLEICH\n" in report
    assert "NEW " in report and "main_qt    " in report and "8.15.0" in report
    runs = json.loads(next((tmp_path / "OutageAssessment" / "version_comparisons").glob("*/runs.json")).read_text(encoding="utf-8"))
    config = json.loads(runs[0]["config"])
    assert config["assessments"] == ["n-0", "n-1", "(n-1)'"]
    assert config["settings"] == {"n1_method": "full", "n1_only_critical": False, "n1_parallel_sweep": False}
    assert runs[0]["cases"]["A"]["n0"] and runs[0]["cases"]["A"]["n1"]["counts"]["NEW"]
    saved = json.loads(next((tmp_path / "OutageAssessment" / "cases").glob("*.json")).read_text(encoding="utf-8"))
    assert saved["assessments"] == ["n-1"] and saved["settings"] == {"n1_parallel_sweep": True}, "the file stays as it is"


def test_nothing_runs_under_an_intreport_or_without_saved_cases(tmp_path):
    output = _complete(tmp_path, "report")
    assert "RUNS [] TABLES 0" in output and "unter einem IntReport" in output
    other = tmp_path / "other"
    other.mkdir()
    output = _complete(other, cases="none")
    assert "RUNS []" in output and "keine gespeicherten Planungsfälle" in output


def _run(kind="main_qt", seconds=100.0, calculation=40.0, **changes):
    violated = {"status": "NEW", "n-1": 90.0, "(n-1)'": 110.0, "contingency": "C1"}
    run = {"kind": kind, "version": "1", "seconds": seconds, "config": "{}", "ignored_variations": [], "worker": "python.exe",
           "services": {script.CALCULATION[1]: calculation, "read n-1 results": 5.0}, "counts": {},
           "cases": {"C1": {"status": "CONVERGED", "n0": {"max_loading": 95.0}, "n1": {
               "status": "EVALUATED", "reason": None, "times": 3, "method": "full", "incomplete": None,
               "counts": {"NEW": 1, "OK": 9},
               "elements": {"L1 [loading]": {"name": "L1", "worst": dict(violated), "finding": dict(violated)}}}}}}
    return dict(run, **changes)


def _changed(change):
    run = _run("package")
    change(run["cases"]["C1"]["n1"])
    return run


def test_every_kind_of_difference_is_found():
    first = _run()
    assert script.compared(first, _run("package"))["verdict"] == script.EQUAL

    def value(entry):
        entry["elements"]["L1 [loading]"]["finding"]["(n-1)'"] = 111.0

    def count(entry):
        entry["counts"]["NEW"] = 2

    def element(entry):
        entry["elements"].clear()
    for change in (value, count, element):
        assert script.compared(first, _changed(change))["verdict"] == script.DIFFERENT
    other = _run("package")
    other["cases"]["C1"]["n0"]["max_loading"] = 95.1
    assert script.compared(first, other)["verdict"] == script.DIFFERENT

    def tie(entry):
        entry["elements"]["L1 [loading]"]["finding"]["contingency"] = "C2"
        entry["elements"]["L1 [loading]"]["finding"]["n-1"] += 1e-9
    assert script.compared(first, _changed(tie))["verdict"] == script.EQUAL


def test_only_failed_is_named_apart_and_hides_no_other_difference():
    def failed(entry):
        entry["counts"]["FAILED"] = 81
        entry["elements"]["L1 [loading]"]["worst"]["status"] = "FAILED"
    run = _changed(failed)
    assert script.compared(_run(), run)["verdict"] == script.KNOWN
    run["cases"]["C1"]["n1"]["counts"]["NEW"] = 7
    assert script.compared(_run(), run)["verdict"] == script.DIFFERENT


def test_runs_that_say_nothing_are_not_called_equal():
    def empty(entry):
        entry["counts"], entry["elements"] = {}, {}
    nothing = copy.deepcopy(_run())
    empty(nothing["cases"]["C1"]["n1"])
    for first, second in ((nothing, _changed(empty)), (_run(), _run("package", cases=None)),
                          (_run(), _run("package", config="{1}")), (_run(), _run("package", cases={}))):
        assert script.compared(first, second)["verdict"] == script.NOT_COMPARABLE


def test_faster_is_said_only_when_the_runs_do_not_overlap():
    def text(*runs):
        return "\n".join(script.report_lines(list(runs)))
    clear = text(_run(), _run("package", 60.0), _run("package", 62.0), _run(seconds=104.0))
    assert "gegen main_qt, gesamt: 61.0 statt 102.0 s (-40 %), schneller" in clear
    assert "21.0 statt 62.0 s" in clear and "ACHTUNG" not in clear
    assert "nicht unterscheidbar" in text(_run(), _run("package", 60.0), _run("package", 101.0), _run(seconds=104.0))
    assert "LANGSAMER" in text(_run(), _run("package", 120.0))
    assert "Nur ein Durchgang" in text(_run(), _run("package", 60.0))
    assert "unterschiedlich belastet" in text(_run(), _run("package", 60.0, 20.0))
    assert "Kein eigener Python-Prozess" in text(_run(), _run("package", worker=""))
    assert "NICHT VERGLEICHBAR" in text(_run(), _run("package", cases=None))


def test_the_order_alternates_and_an_older_package_takes_part(monkeypatch):
    assert script.planned() == ["main_qt", "package", "package", "main_qt"]
    monkeypatch.setattr(script, "PACKAGE_BEFORE", "folder")
    assert script.planned() == ["main_qt", "vorher", "package", "package", "vorher", "main_qt"]
    text = "\n".join(script.report_lines([_run(), _run("vorher", 80.0), _run("package", 60.0)]))
    assert "vorher / package: GLEICH" in text and "gegen vorher, gesamt: 60.0 statt 80.0 s" in text
