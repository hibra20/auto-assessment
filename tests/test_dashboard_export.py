"""Handing the results of a run to the dashboard: what it gets, when, and that a failure changes nothing else."""

from __future__ import annotations

import pytest

from outage_assessment import config as oa_config
from outage_assessment.app import dashboard, request as app_request, run as app_run
from outage_assessment.pf import restore as pf_restore
from outage_assessment.planning.case_config import empty_case_config, validate_case_config
from outage_assessment.qds import recording
from test_outage_assessment_report import App, PlannedOutage, _assess_every_element  # noqa: F401  (a fixture)


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(oa_config, "RUN_REFERENCE_CASE", True)
    return App((PlannedOutage("Outage A"),))


def choose_export(monkeypatch, folder):
    ask = app_request.obtain_case_request
    monkeypatch.setattr(app_request, "obtain_case_request", lambda *values: dict(ask(*values), dashboard_export=True))
    monkeypatch.setattr(oa_config, "DASHBOARD_FOLDER", str(folder))


def write_exporter(folder, body):
    (folder / "powerfactory").mkdir()
    (folder / dashboard.EXPORTER).write_text("def export(native):\n    " + body + "\n", encoding="utf-8")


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
    if not body:
        monkeypatch.setattr(dashboard, "EXPORTER", "missing.py")
    assert app_run.execute_outage_assessment(app)["ScriptedCases"] == 2
    assert any("WARNING" in line and ("disk full" if body else "dashboard was not found") in line for line in app.messages)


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
    config.pop("dashboard_export")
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
