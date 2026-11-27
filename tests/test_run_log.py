"""The run log files of every run: run ID, text log, JSON Lines events, performance, configuration, result inventory,
restore protocol, report manifest, outcome and diagnosis.

The runs use the PowerFactory stand-ins of test_outage_assessment_report.py; nothing here runs in PowerFactory.
conftest.py points OUTAGE_ASSESSMENT_LOG_DIR at a temporary folder for every test.
"""

from __future__ import annotations

import json
import os
import sys
import time
import types
from pathlib import Path

import pytest

import test_outage_assessment_report as base

gl = base.gl
App, PlannedOutage, PFObject = base.App, base.PlannedOutage, base.PFObject


@pytest.fixture(autouse=True)
def _per_outage_cases(monkeypatch, tmp_path):
    """As in test_outage_assessment_report.py: one case per outage, every element assessed, no dialog."""
    monkeypatch.setattr(gl, "LOG_LEVEL", "standard")
    monkeypatch.setattr(gl, "CASE_SOURCE", "per_outage")
    monkeypatch.setattr(gl, "CASE_CONFIG_DIR", str(tmp_path / "cases"))
    monkeypatch.setattr(gl, "COLUMN_BUFFER", PFObject("OutageAssessment_column_buffer", "IntVec"))
    yield
    gl.RUN_JOURNAL = None


def _folder():
    """The log folder of the last run."""
    return Path(gl.RUN_JOURNAL.folder)


def _events(folder):
    return [json.loads(line) for line in (folder / "events.jsonl").read_text(encoding="utf-8").splitlines()]


def _json(folder, name):
    return json.loads((folder / name).read_text(encoding="utf-8"))


def _main(monkeypatch, app):
    monkeypatch.setitem(sys.modules, "powerfactory", types.SimpleNamespace(GetApplication=lambda: app))
    return gl.main()


def test_a_published_run_keeps_every_log_file_in_a_folder_named_after_its_run_id(monkeypatch):
    app = App((PlannedOutage("FS1"),))

    assert _main(monkeypatch, app) is True

    folder = _folder()
    assert folder.parent == Path(os.environ["OUTAGE_ASSESSMENT_LOG_DIR"])
    assert folder.name == gl.RUN_JOURNAL.run_id
    for name in gl.RUN_LOG_FILES:
        assert (folder / name).is_file(), name
    assert not list(folder.glob("*.part")), "every JSON file was put in place whole"
    summary = _json(folder, "summary.json")
    assert summary["outcome"] == "SUCCESS" and summary["run_id"] == folder.name
    assert summary["versions"]["publisher"] == gl.PUBLISHER_VERSION
    assert summary["versions"]["log_schema"] == gl.LOG_SCHEMA_VERSION
    assert summary["phases"]["calculation"].startswith("done")
    assert summary["phases"]["evaluation"].startswith("done")
    assert summary["phases"]["publication"].startswith("done")
    assert "not part of this script" in summary["pdf_rendering"], "the PDF is rendered in PowerFactory, not timed"
    assert summary["diagnosis"] is None
    # The window names the run ID at the start and the outcome with the log folder at the end.
    text = "\n".join(app.messages)
    assert "run {}".format(folder.name) in text and "Run outcome:" in text and str(folder) in text


def test_the_text_log_is_the_output_window_line_for_line(monkeypatch):
    app = App((PlannedOutage("FS1"),))

    _main(monkeypatch, app)

    logged = (_folder() / "run.log").read_text(encoding="utf-8")
    # The stand-in joins wrapped lines; the file keeps them as PowerFactory printed them.
    shown = [line for line in app.messages if line.strip()]
    flat = gl.re.sub(r"\s*\n\s*", " ", logged)
    for line in shown:
        assert line in flat, line
    assert gl.RunLogger.PREFIX in logged and "RUN SUMMARY" in logged and "Run outcome:" in logged


def test_every_event_is_one_json_object_with_the_schema_fields(monkeypatch):
    _main(monkeypatch, App((PlannedOutage("FS1"),)))

    events = _events(_folder())
    assert [event["event"] for event in events] == list(range(1, len(events) + 1)), "numbered without a gap"
    for event in events:
        for field in ("schema", "schema_version", "run_id", "event", "time", "elapsed_s", "wall_s", "step", "case",
                      "calculation", "severity", "kind", "message"):
            assert field in event, (field, event)
        assert event["run_id"] == gl.RUN_JOURNAL.run_id and event["severity"] in ("INFO", "WARNING", "ERROR")
    kinds = {event["kind"] for event in events}
    assert {"STEP", "CASE", "STARTUP", "CALCULATION", "RESTORE", "OUTCOME"} <= kinds
    # The calculation an event belongs to is named while PowerFactory calculates.
    assert any(event["calculation"].startswith("n-0 quasi-dynamic simulation") for event in events)
    assert events[-1]["kind"] == "OUTCOME" and events[-1]["outcome"] == "SUCCESS"


def test_the_log_level_hides_lines_from_the_window_but_not_from_the_events(monkeypatch):
    monkeypatch.setattr(gl, "LOG_LEVEL", "compact")
    app = App((PlannedOutage("FS1"),))

    gl.execute_outage_assessment(app)

    events = _events(_folder())
    hidden = [event for event in events if event.get("shown") is False]
    assert hidden, "the compact level hides standard lines; they are still events"
    window = "\n".join(app.messages)
    assert all(event["message"][:60] not in window for event in hidden[:20])
    assert all(event["verbosity"] in gl.LOG_LEVELS for event in events if "verbosity" in event)


def test_warnings_and_errors_show_at_every_level_and_reach_the_file_at_once():
    journal = gl.RUN_JOURNAL = gl.RunJournal()
    logger = gl.RunLogger(base.App(), "compact")
    logger.write("X", "an information", 1, verbosity=gl.LOG_STANDARD)
    assert not (Path(journal.folder) / "events.jsonl").exists(), "information waits for the next batch"
    logger.write("X", "a warning", 1, "WARNING", verbosity=gl.LOG_DIAGNOSTIC)
    events = _events(Path(journal.folder))
    assert [event["message"] for event in events] == ["an information", "a warning"], "a warning is written at once"
    logger.detail("an error in a detail", "ERROR", verbosity=gl.LOG_DIAGNOSTIC)
    assert _events(Path(journal.folder))[-1]["severity"] == "ERROR"
    assert any("a warning" in line for line in logger.app.messages)


def test_two_runs_in_the_same_second_get_their_own_run_id_and_folder(tmp_path):
    first, second = gl.RunJournal(root=str(tmp_path)), gl.RunJournal(root=str(tmp_path))
    assert first.run_id != second.run_id and first.folder != second.folder
    assert gl.re.fullmatch(r"\d{8}-\d{6}-[0-9a-f]{6}", first.run_id)
    clash = gl.RunJournal(root=str(tmp_path), run_id=first.run_id)
    assert clash.run_id != first.run_id and not clash.error, "a taken run ID is replaced, not shared"


def test_a_log_folder_that_cannot_be_written_is_said_once_and_the_run_goes_on(monkeypatch, tmp_path):
    blocker = tmp_path / "not-a-folder"
    blocker.write_text("a file where the log folder should be", encoding="utf-8")
    monkeypatch.setenv("OUTAGE_ASSESSMENT_LOG_DIR", str(blocker))
    monkeypatch.setattr(gl, "LOG_LEVEL", "compact")
    app = App((PlannedOutage("FS1"),))

    assert _main(monkeypatch, app) is True

    warnings = [line for line in app.messages if "run log files cannot be written" in line]
    assert len(warnings) == 1 and "WARNING" in warnings[0], "once, at the compact level too"
    assert any("Run log" in line and "NOT saved" in line for line in app.messages)
    assert app.report.tables, "the report is published all the same"


def test_a_failed_run_keeps_its_log_and_a_diagnosis(monkeypatch):
    app = App((PlannedOutage("FS1"),), qds_failure=RuntimeError("method call failed"))

    assert _main(monkeypatch, app) is False

    folder = _folder()
    summary = _json(folder, "summary.json")
    assert summary["outcome"] == "FAILED"
    assert summary["phases"]["calculation"].startswith("failed")
    assert summary["phases"]["evaluation"] == summary["phases"]["publication"] == "not reached"
    diagnosis = summary["diagnosis"]
    assert diagnosis["type"] == "OutageAssessmentError" and "method call failed" in diagnosis["error"]
    assert diagnosis["step"].startswith("STEP 4/7") and diagnosis["case"] == "Case REF · Reference"
    assert diagnosis["calculation"].startswith("n-0 quasi-dynamic simulation"), "the calculation that failed"
    assert any("_calculate_qds() line" in frame for frame in diagnosis["code_location"])
    assert diagnosis["last_events"] and "restored and verified" in diagnosis["powerfactory_state"]
    assert "FAILURE REPORT" in (folder / "run.log").read_text(encoding="utf-8")
    text = "\n".join(app.messages)
    assert "Last events before the failure:" in text and "Run:" in text
    assert _events(folder)[-1]["outcome"] == "FAILED"


def test_a_failure_while_publishing_is_told_apart_from_one_while_calculating(monkeypatch):
    app = App((PlannedOutage("FS1"),))

    def refused(*_args, **_kwargs):
        raise gl.OutageAssessmentError("IntReport refused a table")
    monkeypatch.setattr(gl, "publish_report", refused)

    assert _main(monkeypatch, app) is False

    phases = _json(_folder(), "summary.json")["phases"]
    assert phases["calculation"].startswith("done") and phases["evaluation"].startswith("done")
    assert phases["publication"].startswith("failed") and "IntReport refused a table" in phases["publication"]


def test_a_failure_while_evaluating_is_named_as_such(monkeypatch):
    app = App((PlannedOutage("FS1"),))

    def broken(*_args, **_kwargs):
        raise ValueError("unreadable result")
    monkeypatch.setattr(gl, "evaluate_runs", broken)

    assert _main(monkeypatch, app) is False

    summary = _json(_folder(), "summary.json")
    assert summary["phases"]["calculation"].startswith("done")
    assert summary["phases"]["evaluation"].startswith("failed") and summary["phases"]["publication"] == "not reached"
    assert summary["diagnosis"]["phase"] == "evaluation"


def test_a_cancelled_run_keeps_its_log_without_a_diagnosis(monkeypatch):
    app = App((PlannedOutage("FS1"),))
    monkeypatch.setattr(gl, "CASE_SOURCE", "gui")
    monkeypatch.setattr(gl, "run_case_manager", lambda *args, **kwargs: None)

    assert _main(monkeypatch, app) is False

    summary = _json(_folder(), "summary.json")
    assert summary["outcome"] == "CANCELLED" and summary["diagnosis"] is None
    assert summary["phases"]["calculation"] == "not reached"
    assert "CANCELLED" in (_folder() / "run.log").read_text(encoding="utf-8")


def test_an_interrupted_run_is_aborted_not_failed(monkeypatch):
    app = App((PlannedOutage("FS1"),), qds_failure=KeyboardInterrupt())

    assert _main(monkeypatch, app) is False

    summary = _json(_folder(), "summary.json")
    assert summary["outcome"] == "ABORTED"
    assert "restored and verified" in summary["powerfactory_state"], "restored before the run stopped"


def test_the_restore_protocol_names_every_value_changed_for_the_run(monkeypatch):
    app = App((PlannedOutage("FS1"),))

    _main(monkeypatch, app)

    protocol = _json(_folder(), "restore_protocol.json")
    entries = {(entry["label"], entry["attribute"]): entry for entry in protocol["entries"]}
    option = entries[(gl.PLANNED_OUTAGE_LABEL, gl.PLANNED_OUTAGE_OPTION)]
    assert (option["original"], option["expected"], option["actual"], option["status"]) == ("0", "0", "0", "VERIFIED")
    assert option["temporary"] == "1" and option["writes"] >= 2, "off for REF, on for the case"
    clock = entries[("Study Case time [SetTime.cDate]", "cDate")]
    assert clock["original"] == "20140501" and clock["temporary"] == "20140531", "the QDS left the clock on its end"
    assert clock["actual"] == "20140501" and clock["status"] == "VERIFIED"
    assert any(attribute == "outserv" for _label, attribute in entries), "the 'Ignored' flags of the outages"
    assert protocol["counts"].get("FAILED", 0) == 0 and protocol["counts"].get("NOT CHECKED", 0) == 0
    assert all(entry["status"] in ("VERIFIED", "LEFT ON PURPOSE") for entry in protocol["entries"])
    text = "\n".join(app.messages)
    assert "Restore protocol:" in text and "Read back afterwards" in text


class _Stubborn(PFObject):
    """A setting that takes the value for the run but refuses to go back."""

    def __setattr__(self, name, value):
        if name == "iEnableParal" and getattr(self, "_locked", False) and value == 0:
            raise RuntimeError("refused")
        super().__setattr__(name, value)


def test_a_value_that_does_not_go_back_fails_the_restore_and_the_run():
    gl.reset_run_context()
    qds = _Stubborn("QDS", "ComStatsim", iEnableParal=0)
    guard = gl.StateGuard()
    assert guard.set(qds, "iEnableParal", 1, "Parallel computation [iEnableParal]")
    qds._locked = True

    errors = guard.restore()

    assert errors and "expected 0, read back 1" in errors[0]
    entry = gl.restore_protocol().problems()[0]
    assert (entry["original"], entry["temporary"], entry["actual"], entry["status"]) == ("0", "1", "1", "FAILED")
    assert gl.run_outcome() == "RESTORE_FAILED", "a run whose restore failed is never a success"
    assert "RESTORE_FAILED" in gl.RUN_OUTCOMES


def test_a_value_written_and_never_checked_is_a_restore_problem():
    gl.reset_run_context()
    qds = PFObject("QDS", "ComStatsim", iopt_maint=0)
    assert gl.tracked_set(qds, "iopt_maint", 1, gl.PLANNED_OUTAGE_LABEL)

    assert [entry["status"] for entry in gl.restore_protocol().problems()] == ["NOT CHECKED"]
    assert "never checked" in gl.restore_protocol().problem_texts()[0]
    assert gl.restore_protocol().checked(qds, "iopt_maint", 0, gl.PLANNED_OUTAGE_LABEL) is False, "still 1"
    qds.iopt_maint = 0
    assert gl.restore_protocol().checked(qds, "iopt_maint", 0, gl.PLANNED_OUTAGE_LABEL) is True
    assert not gl.restore_protocol().problems()


def test_objects_created_for_the_run_are_entered_and_their_removal_checked():
    gl.reset_run_context()
    monitor = PFObject("OA_default_ElmLne", "IntMon")
    gl.restore_protocol().created(monitor, "Default variables ElmLne c:loading added to the QDS result object")
    assert gl.restore_protocol().problems(), "not removed yet"
    gl.restore_protocol().removed(monitor, True)
    assert not gl.restore_protocol().problems()


def test_an_incomplete_run_is_partial_and_a_standalone_run_says_it_published_nothing():
    gl.reset_run_context()
    gl.RUN_CONTEXT["incomplete"] = ["case A: failed"]
    assert gl.run_outcome() == "PARTIAL"
    gl.reset_run_context()
    gl.set_phase("publication", "built and validated, not published (standalone run)")
    assert gl.run_outcome() == "SUCCESS_STANDALONE"
    gl.reset_run_context()
    assert gl.run_outcome() == "SUCCESS"


def test_a_standalone_run_writes_its_manifest_as_not_published():
    app = App((PlannedOutage("FS1"),))
    app.script.parent = PFObject("Scripts", "IntFolder")

    counts = gl.execute_outage_assessment(app)

    folder = _folder()
    assert _json(folder, "summary.json")["outcome"] == "SUCCESS_STANDALONE"
    manifest = _json(folder, "report_manifest.json")
    assert manifest["published"] is False and manifest["validated"] is True
    assert {table["table"]: table["rows"] for table in manifest["tables"]} == counts


def test_the_manifest_counts_the_published_rows_and_cells(monkeypatch):
    app = App((PlannedOutage("FS1"),))

    _main(monkeypatch, app)

    manifest = _json(_folder(), "report_manifest.json")
    assert manifest["published"] is True and manifest["versions"]["data_contract"] == gl.DATA_CONTRACT_VERSION
    # PowerFactory names the tables without the host prefix ('Scripted').
    published = {name: len({row for row, _field in table["values"]}) for name, table in app.report.tables.items()}
    for table in manifest["tables"]:
        assert published.get(table["table"][len(gl.HOST_TABLE_PREFIX):], 0) == table["written_rows"], table["table"]
        # Built rows of a table no printed chapter reads are counted, but not written (compact: the registers).
        assert table["written_rows"] == (table["rows"] if table["printed"] else 0), table["table"]
        assert table["cells"] == table["rows"] * table["fields"]
    assert manifest["chapters"] == gl.included_chapters() and manifest["report_profile"] == "compact"
    assert manifest["written_rows"] < manifest["rows"], "compact writes no register rows"


def test_configuration_and_result_inventory_name_what_the_run_worked_on(monkeypatch):
    app = App((PlannedOutage("FS1"), PlannedOutage("FS2")))

    _main(monkeypatch, app)

    folder = _folder()
    configuration = _json(folder, "configuration.json")
    assert configuration["project"] == "Model" and configuration["study_case"] == app.study.loc_name
    assert configuration["versions"]["template_version"] == gl.MASTER_TEMPLATE_VERSION
    assert configuration["qds_settings"]["iopt_maint"] == "0", "the value before the run"
    assert [case["outages"][0]["name"] for case in configuration["cases"]] == ["FS1", "FS2"]
    assert all(case["fingerprint"] for case in configuration["cases"])
    assert "user" not in json.dumps(configuration).lower(), "no user name in the log files"
    inventory = _json(folder, "result_inventory.json")
    kept = [entry["name"] for entry in inventory["kept"]]
    assert kept and all(name.startswith(gl.SNAPSHOT_PREFIX + inventory["result_stamp"]) for name in kept)
    assert set(kept) == set(gl.RUN_CONTEXT["kept"])


def test_performance_names_the_time_split_the_counts_and_the_logging_overhead(monkeypatch):
    _main(monkeypatch, App((PlannedOutage("FS1"),)))

    performance = _json(_folder(), "performance.json")
    split = performance["split_s"]
    for key in ("powerfactory_calculation", "reading_results", "python_assessment", "report_tables_built",
                "report_publication", "restore", "logging_files"):
        assert isinstance(split[key], float) and split[key] >= 0, key
    assert split["pdf_rendering"] is None, "never invented"
    assert [step["step"] for step in performance["steps"]] == [1, 2, 3, 4, 5, 6, 7]
    assert performance["counts"]["qds_runs"] >= 1 and performance["counts"]["values"] > 0
    assert any(work["work"] == "QDS calculation (PowerFactory)" for work in performance["work"])
    assert performance["log"]["events"] > 0 and performance["log"]["lines"] > 0
    assert performance["peak_memory_bytes"] is None or performance["peak_memory_bytes"] > 0
    assert performance["peak_memory_measured"]


def test_nested_measurements_count_once_in_the_run_time():
    stats = gl.RunStats()
    with stats.measure("outer work"):
        time.sleep(0.02)
        with stats.measure("inner work"):
            time.sleep(0.02)

    inner = stats.services["inner work"][1]
    assert stats.nested == {"inner work": pytest.approx(inner)}
    rows = {row[0].strip(): row for row in stats.rows()}
    assert "Inner work (inside other work, counted once)" in rows
    measured = sum(seconds for _calls, seconds in stats.services.values()) - sum(stats.nested.values())
    assert measured == pytest.approx(stats.services["outer work"][1])


def test_logging_stays_fast(tmp_path):
    gl.RUN_JOURNAL = journal = gl.RunJournal(root=str(tmp_path))
    logger = gl.RunLogger(base.App(), "compact")
    started = time.monotonic()
    for number in range(5000):
        logger.write("X", "event {}".format(number), 4, verbosity=gl.LOG_DETAILED)
    elapsed = time.monotonic() - started
    journal.flush()

    assert len(_events(Path(journal.folder))) == 5000
    assert elapsed < 3.0, "5000 hidden messages took {:.2f}s".format(elapsed)
    assert 0 < journal.overhead <= elapsed + 0.1


def test_json_values_never_break_the_log():
    assert gl.json_value({"a": float("nan"), "_object": object(), "b": {3, 1, 2}, "c": (1, "x")}) == {
        "a": None, "b": [1, 2, 3], "c": [1, "x"]}
    assert gl.json_value(PFObject("L1", "ElmLne")) == "L1.ElmLne"


def test_a_single_log_file_that_fails_leaves_the_other_files_and_is_named(tmp_path, monkeypatch):
    gl.RUN_JOURNAL = journal = gl.RunJournal(root=str(tmp_path))
    app = base.App()
    logger = gl.RunLogger(app, "compact")
    # events.jsonl is a folder: it cannot be appended to, run.log and the JSON files still can.
    (Path(journal.folder) / "events.jsonl").mkdir()
    logger.write("X", "a warning", 1, "WARNING")
    journal.flush()
    assert journal.write_json("summary.json", {"ok": True})
    assert "events.jsonl" in journal.file_errors and not journal.folder_error
    assert "a warning" in (Path(journal.folder) / "run.log").read_text(encoding="utf-8")
    shown = [line for line in app.messages if "run log file events.jsonl cannot be written" in line]
    assert len(shown) == 1 and "the other log files are still written" in shown[0]
    assert journal.where().startswith("saved in ") and "except events.jsonl" in journal.where()


def test_memory_is_reported_as_now_start_and_process_peak_apart(monkeypatch):
    monkeypatch.setattr(gl, "current_memory", lambda: (2 * 1024 ** 3, "working set"))
    monkeypatch.setattr(gl, "peak_memory", lambda: (5 * 1024 ** 3, "highest working set since start"))
    journal = types.SimpleNamespace(memory_at_start=1024 ** 3)
    text = gl.memory_report(journal)
    assert "now" in text and "at the start of the run" in text and "highest since PowerFactory started" in text
    monkeypatch.setattr(gl, "current_memory", lambda: (None, "not readable"))
    monkeypatch.setattr(gl, "peak_memory", lambda: (None, "not readable"))
    assert gl.memory_report(types.SimpleNamespace(memory_at_start=None)) == "not readable on this system"
