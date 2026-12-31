"""Handing the results of a run to the dashboard: what it gets, when, and that a failure changes nothing else."""

from __future__ import annotations

import pytest

from outage_assessment import config as oa_config
from outage_assessment.app import request as app_request, run as app_run
from outage_assessment.pf import restore as pf_restore
from outage_assessment.planning.case_config import empty_case_config, validate_case_config
from outage_assessment.qds import recording
from outage_assessment.runtime import dashboard
from test_outage_assessment_report import App, PlannedOutage, _assess_every_element  # noqa: F401  (a fixture)


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(oa_config, "RUN_REFERENCE_CASE", True)
    return App((PlannedOutage("Outage A"),))


def choose_export(monkeypatch, folder, database=""):
    ask = app_request.obtain_case_request
    monkeypatch.setattr(app_request, "obtain_case_request", lambda *values: dict(
        ask(*values), dashboard_export=True, dashboard_folder=str(folder), dashboard_database=str(database)))


def write_exporter(folder, body, runs=(), problem=""):
    """A dashboard whose own database is results.sqlite3 in its folder."""
    (folder / "powerfactory").mkdir(exist_ok=True)
    (folder / dashboard.EXPORTER).write_text(
        "import os\ndef default_database():\n    return {!r}\n"
        "def describe_database(path):\n    return {!r}\n"
        "def export(native):\n    {}\n".format(
            str(folder / "results.sqlite3"), {"runs": list(runs), "problem": problem}, body), encoding="utf-8")


def test_a_consumer_gets_the_restored_native_results_and_nothing_is_evaluated(app, monkeypatch):
    monkeypatch.setattr(app_run, "evaluate_runs", lambda *a: pytest.fail("the results are only handed over"))
    got = {}

    def consume(native):
        got.update(native, option=app.qds.iopt_maint, outages=[item.outserv for item in app.outages])
        return "stored"

    assert app_run.execute_outage_assessment(app, consume) == "stored"
    assert [run["id"] for run in got["runs"]] == ["REF", got["request"]["cases"][0]["id"]]
    assert all(run["snapshot"] is not None for run in got["runs"])
    assert (got["option"], got["outages"]) == (0, [0]), "PowerFactory is as before the run"
    assert app.report.reset_calls == 0


def test_warnings_of_the_consumer_are_listed_at_the_end(app):
    app_run.execute_outage_assessment(app, lambda native: native["logger"].write("DASHBOARD", "Disk almost full.", 6, "WARNING"))
    assert any("Disk almost full." in line for line in app.messages)


def test_the_export_passes_the_results_to_the_program_of_the_dashboard(app, monkeypatch, tmp_path):
    write_exporter(tmp_path, "return 'results.sqlite3 with {} runs'.format(len(native['runs']))")
    choose_export(monkeypatch, tmp_path)
    assert app_run.execute_outage_assessment(app)["ScriptedCases"] == 2
    assert app.report.reset_calls == 1
    assert any("results.sqlite3 with 2 runs" in line for line in app.messages)


@pytest.mark.parametrize("body", ["raise OSError('disk full')", None])
def test_a_failed_export_is_a_warning_and_the_report_is_published(app, monkeypatch, tmp_path, body):
    if body:
        write_exporter(tmp_path, body)
    choose_export(monkeypatch, tmp_path)
    assert app_run.execute_outage_assessment(app)["ScriptedCases"] == 2
    assert any("WARNING" in line and ("disk full" if body else "dashboard was not found") in line for line in app.messages)
    assert any("will not work" in line for line in app.messages) is not bool(body), "known before the calculation"


def test_the_target_is_named_before_the_calculation(app, monkeypatch, tmp_path):
    write_exporter(tmp_path, "return native['request']['dashboard_database']")
    choose_export(monkeypatch, tmp_path, tmp_path / "chosen.sqlite3")
    app_run.execute_outage_assessment(app)
    lines = [" ".join(line.split()) for line in app.messages]
    announced = next(number for number, line in enumerate(lines) if "will be exported to" in line)
    exported = next(number for number, line in enumerate(lines) if "Results exported" in line)
    calculated = next(number for number, line in enumerate(lines) if "Calculation" in line and number > announced)
    assert announced < calculated < exported
    assert "chosen.sqlite3" in "".join(lines[announced:announced + 4])


def test_what_happens_to_the_chosen_database(tmp_path):
    write_exporter(tmp_path, "pass", runs=["261225-101500", "261226-101500"])
    folder, database = str(tmp_path), tmp_path / "results.sqlite3"
    assert dashboard.database_target(folder, "") == (str(database), "New database, created by the first export.")
    assert "together with its folder" in dashboard.database_target(folder, str(tmp_path / "new" / "deep" / "a.sqlite3"))[1]
    assert not (tmp_path / "new").exists(), "looking creates nothing"
    database.write_text("")
    assert dashboard.database_target(folder, "")[1] == "Existing database, 2 studies. This run is added as a new one."
    assert dashboard.database_target(folder, "", "261224-101500")[1].endswith("added as a new one.")
    assert "2026-12-25 10:15:00 is already in it" in dashboard.database_target(folder, "", "261225-101500")[1]


@pytest.mark.parametrize("database, reason", [
    ("results.sqlite3", "not a complete path"), ("{}", "is a folder"), ("{}/file/a.sqlite3", "no file can be written")])
def test_a_place_that_cannot_hold_the_database_is_refused(tmp_path, monkeypatch, database, reason):
    write_exporter(tmp_path, "pass")
    if "file" in database:
        monkeypatch.setattr(dashboard.os, "access", lambda *_values: False)
    with pytest.raises(dashboard.DashboardProblem, match=reason):
        dashboard.database_target(str(tmp_path), database.format(tmp_path))


def test_a_file_of_something_else_is_refused(tmp_path):
    write_exporter(tmp_path, "pass", problem="results.sqlite3 cannot be used (file is not a database)")
    (tmp_path / "results.sqlite3").write_text("text")
    with pytest.raises(dashboard.DashboardProblem, match="not a database"):
        dashboard.database_target(str(tmp_path), "")
    with pytest.raises(dashboard.DashboardProblem, match="dashboard was not found in"):
        dashboard.database_target(str(tmp_path / "gone"), "")


def test_a_new_database_gets_the_usual_ending(tmp_path):
    existing = tmp_path / "Study 1.5"
    existing.write_text("")
    assert dashboard.database_path(str(existing)) == str(existing)
    assert dashboard.database_path(str(tmp_path / "Winter 1.5")) == str(tmp_path / "Winter 1.5.sqlite3")
    assert dashboard.database_path(" a.DB ") == "a.DB" and dashboard.database_path(None) == ""


def test_power_and_current_are_recorded_for_the_database_only():
    assert recording.default_variables() == recording.DEFAULT_VARIABLES
    recording.RUN_CONTEXT["for_database"] = True
    found = recording.default_variables()
    assert found[:4] == recording.DEFAULT_VARIABLES
    assert ("ElmLne", "m:P:bus1") in found and ("ElmTr2", "m:I:bushv") in found


def test_the_choice_is_checked_like_every_other_field_of_the_case_file():
    config = empty_case_config()
    assert config["dashboard_export"] is False and not validate_case_config(config)
    assert validate_case_config(dict(config, dashboard_export="yes"))
    assert validate_case_config(dict(config, dashboard_database=1)) and validate_case_config(dict(config, dashboard_folder="a\nb"))
    for name in ("dashboard_export", "dashboard_folder", "dashboard_database"):
        config.pop(name)
    assert not validate_case_config(config)


def test_a_watcher_hears_of_every_change_and_that_it_is_back(app, monkeypatch):
    open_changes, heard = {}, []

    class Watcher:
        def written(self, obj, attribute, original, values):
            open_changes[id(obj), attribute] = original
            heard.append(attribute)

        def added(self, owner, kind, name):
            open_changes[id(owner), kind, name] = None

        def undone(self, change):
            if hasattr(change, "attribute"):
                open_changes.pop((id(change.obj), change.attribute), None)
            else:
                open_changes.pop((id(change.owner), change.kind, change.name), None)

    monkeypatch.setattr(pf_restore.StateGuard, "watcher", Watcher())
    app_run.execute_outage_assessment(app, lambda native: None)
    assert "iopt_maint" in heard and not open_changes
