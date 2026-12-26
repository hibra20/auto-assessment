"""Log levels chosen in the case manager and the run time measurement."""

from __future__ import annotations

import re
import time
import pytest

from _paths import package_fingerprint, package_source
from outage_assessment import state as oa_state
from outage_assessment import version
from outage_assessment.gui import editor as gui_editor
from outage_assessment.pf import columns as pf_columns
from outage_assessment.planning import case_config as planning_case_config
from outage_assessment.runtime import errors as runtime_errors
from outage_assessment.runtime import logger as runtime_logger
from outage_assessment.runtime import stats as runtime_stats



class App:
    def __init__(self):
        self.lines = []

    def PrintPlain(self, line):
        # A long message arrives wrapped over several lines; the tests read it as one line.
        self.lines.append(re.sub(r"\s*\n\s*", " ", line))


@pytest.fixture(autouse=True)
def _fresh_run():
    oa_state.RUN_STATS = runtime_stats.RunStats()
    oa_state.reset_run_context()
    yield
    oa_state.reset_run_context()


def _emit_all(level):
    app = App()
    logger = runtime_logger.RunLogger(app, level)
    logger.write("X", "compact line", 1, verbosity=runtime_logger.LOG_COMPACT)
    logger.write("X", "standard line", 1)
    logger.detail("detailed line", verbosity=runtime_logger.LOG_DETAILED)
    logger.detail("diagnostic line", verbosity=runtime_logger.LOG_DIAGNOSTIC)
    logger.detail("a warning", "WARNING", verbosity=runtime_logger.LOG_DIAGNOSTIC)
    logger.write("X", "an error", 1, "ERROR", verbosity=runtime_logger.LOG_DIAGNOSTIC)
    logger.table(("A", "B"), [("1", "2")], verbosity=runtime_logger.LOG_DETAILED)
    return "\n".join(app.lines)


@pytest.mark.parametrize("level, shown, hidden", [
    ("compact", ["compact line"], ["standard line", "detailed line", "diagnostic line", "A  B"]),
    ("standard", ["compact line", "standard line"], ["detailed line", "diagnostic line", "A  B"]),
    ("detailed", ["standard line", "detailed line", "A  B"], ["diagnostic line"]),
    ("diagnostic", ["compact line", "standard line", "detailed line", "diagnostic line", "A  B"], []),
])
def test_each_level_shows_its_lines_and_never_hides_errors(level, shown, hidden):
    text = _emit_all(level)
    # Below the detailed level a warning waits for the list at the end of the run.
    listed = level in ("detailed", "diagnostic")
    assert ("a warning" in text) is listed, level
    for line in shown + ["an error"]:
        assert line in text, (level, line)
    for line in hidden:
        assert line not in text, (level, line)


def test_an_unknown_level_falls_back_to_standard():
    assert runtime_logger.RunLogger(App(), "loud").level == runtime_logger.LOG_STANDARD
    assert runtime_logger.normalized_log_level("detailed") == runtime_logger.LOG_DETAILED and runtime_logger.normalized_log_level(None) == runtime_logger.LOG_STANDARD


def test_the_level_of_the_run_reaches_every_logger():
    runtime_logger.set_log_level("compact")
    assert runtime_logger.RunLogger(App()).level == runtime_logger.LOG_COMPACT, "also the logger of main() that reports a failure"


def test_sections_and_case_heads_are_always_shown():
    app = App()
    logger = runtime_logger.RunLogger(app, "compact")
    logger.step(4, "Calculation")
    logger.case("Case C1 · A")
    text = "\n".join(app.lines)
    assert "STEP 4/4 · Calculation" in text and "Case C1 · A" in text


def test_the_case_manager_window_is_no_run_time():
    stats = runtime_stats.RunStats()
    stats.started -= 110.0  # the run started 110 s ago
    with stats.wait():
        stats._wait_started -= 100.0  # the window stood open for 100 s of it
    assert 9.5 < stats.run_time() < 11.0
    assert 99.5 < stats.waited < 101.0


def test_log_lines_carry_clock_time_and_run_time():
    app = App()
    runtime_logger.RunLogger(app, "standard").write("X", "message", 2)
    line = app.lines[-1]
    assert re.search(r"^\[OA " + re.escape(version.PUBLISHER_VERSION) + r"\] \d\d:\d\d:\d\d \+\d+\.\ds +message$",
                        line), line
    assert runtime_logger.elapsed_text(12.34) == "+12.3s" and runtime_logger.elapsed_text(245) == "+4m05s" and runtime_logger.elapsed_text(7380) == "+2h03m"


def test_long_messages_wrap_under_themselves_and_warnings_are_marked():
    # Blocks stand apart and stay readable; nothing gets lost in dense lines.
    printed = []

    class Window:
        def PrintPlain(self, text):
            printed.append(text)
    logger = runtime_logger.RunLogger(Window(), "detailed")
    logger.write("X", "word " * 60, 2, "WARNING")
    lines = printed[-1].split("\n")
    assert len(lines) > 1 and "WARNING  word" in lines[0], "one call, several lines"
    column = lines[0].index("WARNING")
    assert all(line.startswith(" " * column) for line in lines[1:]), "continued under the message"
    logger.fields("Settings of this run", [("Assessments", "n-0"), ("Log", "standard")])
    assert printed[-3].strip() == "[OA {}]                   Settings of this run:".format(version.PUBLISHER_VERSION).strip()
    assert printed[-2].endswith("Assessments ... n-0") and printed[-1].endswith("Log ........... standard"), (
        "names and values aligned")


def test_the_summary_shows_steps_cases_and_the_window_apart():
    stats = oa_state.RUN_STATS
    stats.start_step(1, "Startup")
    stats.start_step(4, "Calculation")
    stats.case_add("REF", "calculation", 3.0)
    stats.case_add("C1", "calculation", 3.5)
    stats.case_add("C1", "reading", 20.0)
    with stats.wait():
        stats._wait_started -= 50.0
    stats.finish_step()
    app = App()
    runtime_logger.log_run_summary(runtime_logger.RunLogger(app, "detailed"), stats)
    text = "\n".join(app.lines)
    assert "STEP 1/4" in text and "STEP 4/4" in text, "time per step"
    assert "C1" in text and "20 s" in text, "time per case and phase"
    assert "case manager window stood open for 50 s" in text and "not counted" in text

    app = App()
    runtime_logger.log_run_summary(runtime_logger.RunLogger(app, "compact"), stats)
    assert len([line for line in app.lines if line.strip()]) <= 3, "compact: one summary line"
    assert any("Run time" in line for line in app.lines)


def test_the_log_level_is_saved_with_the_cases_and_checked():
    config = planning_case_config.empty_case_config("P")
    assert config["log_level"] == runtime_logger.LOG_STANDARD
    config["log_level"] = "loud"
    assert any("log_level" in problem for problem in planning_case_config.validate_case_config(config))
    editor = gui_editor.CaseEditor([], planning_case_config.empty_case_config("P"), (None, None))
    assert editor.set_log_level("detailed") is None
    assert editor.config["log_level"] == "detailed" and editor.request()["log_level"] == "detailed"
    assert editor.set_log_level("loud") is not None
    assert "Log: Detailed" in editor.calculation_preview()


def test_warnings_of_the_same_kind_are_grouped_below_detailed():
    app = App()
    logger = runtime_logger.RunLogger(app, "standard")
    group = runtime_logger.WarningGroup(logger, "OUTAGES", 3)
    for name in ("A", "B", "C"):
        group.add("could not be compared with the simulated period", "Outage '{}': not comparable".format(name), name)
    group.flush()
    logger.check_list()
    warnings = [line for line in app.lines if "planned outage(s)" in line]
    assert len(warnings) == 1 and "3 planned outage(s)" in warnings[0] and "A, B, C" in warnings[0]

    app = App()
    logger = runtime_logger.RunLogger(app, "detailed")
    group = runtime_logger.WarningGroup(logger, "OUTAGES", 3)
    for name in ("A", "B"):
        group.add("could not be compared", "Outage '{}': not comparable".format(name), name)
    group.flush()
    assert len([line for line in app.lines if "WARNING" in line]) == 2, "one line each from detailed on"


def test_a_warning_is_marked_only_once():
    app = App()
    runtime_logger.RunLogger(app, "detailed").write("CALCULATION", "WARNING: the screening failed", 4, "WARNING")
    assert "".join(app.lines).count("WARNING") == 1


def test_a_fresh_run_has_no_run_time_yet():
    assert runtime_stats.RunStats().run_time() < 1.0


def test_parts_of_a_service_are_shown_below_it_and_not_counted_twice():
    stats = runtime_stats.RunStats()
    stats.add(pf_columns.READ_SERVICE, 10.0)
    stats.part(pf_columns.READ_SERVICE, pf_columns.READ_COLUMNS, 6.0, 450)
    stats.part(pf_columns.READ_SERVICE, pf_columns.READ_CONVERT, 3.0, 450)
    stats.started -= 12.0
    rows = stats.rows()
    names = [row[0] for row in rows]
    at = names.index("  Read the simulation results")
    assert names[at - 1] == "Reading the results", "grouped by what the work is for"
    assert names[at + 1:at + 3] == ["      of which: PowerFactory hands over the values, a whole curve at a time",
                                    "      of which: Outage Assessment takes over the values"]
    assert rows[at + 1][1] == "450 \u00d7"
    other = next(row for row in rows if row[0].startswith("Not measured"))
    assert other[2] == "2.0 s", "only the work counts, not its parts as well"


def test_nested_work_counts_once_and_every_step_shows_its_rest(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])

    def spend(seconds):
        now[0] += seconds

    oa_state.RUN_STATS = stats = runtime_stats.RunStats()

    @oa_state.timed("n-1: screening")
    def screening():
        spend(5)

    stats.start_step(4, "Calculation")
    with stats.measure("n-1: other work of the calculation"):
        spend(1)
        screening()
        stats.add("QDS calculation (PowerFactory)", 0.0)
        with stats.wait():
            spend(100)
        spend(2)
    spend(4)
    stats.finish_step()
    assert stats.services["n-1: screening"] == [1, 5.0]
    assert stats.services["n-1: other work of the calculation"] == [1, 3.0]
    shown = {row[0].strip(): row[2] for row in stats.rows()}
    assert shown["Screen the n-1/(n-1)' contingencies (DC screening or Flow estimate)"] == "5.0 s"
    assert shown["Rest of STEP 4/4 \u00b7 Calculation"] == "4.0 s"
    assert shown["Not measured at all (outside the steps)"] == "0.0 s"
    assert {group for group, _label in runtime_stats.RunStats.WORK_LABELS.values()} <= set(runtime_stats.RunStats.WORK_GROUPS)


def test_durations_and_counts_read_like_a_clock():
    assert [runtime_stats.duration_text(value) for value in (0.04, 9.94, 12.4, 245.0, 3725.0)] == [
        "0.0 s", "9.9 s", "12 s", "4 min 05 s", "1 h 02 min"]
    assert runtime_stats.count_text(52800) == "52 800 \u00d7"
    stats = runtime_stats.RunStats()
    stats.add("QDS calculation (PowerFactory)", 30.0, 3)
    stats.add("a new piece of work", 1.0)
    assert stats.longest_work() == ("Quasi-dynamic simulation (QDS)", 30.0)
    assert stats.work("a new piece of work") == ("Other work", "A new piece of work"), "unknown work keeps its name"
    # Every measured service of the script has a plain wording.
    source = package_source()
    measured = set(re.findall(r'(?:RUN_STATS\.(?:measure|add)|@timed)\("([^"]+)"', source)) | {pf_columns.READ_SERVICE}
    assert measured <= set(runtime_stats.RunStats.WORK_LABELS), measured - set(runtime_stats.RunStats.WORK_LABELS)
    parts = {pf_columns.READ_HEADERS, pf_columns.READ_COLUMNS, pf_columns.READ_CELLS, pf_columns.READ_CONVERT, pf_columns.READ_CHECK}
    assert parts <= set(runtime_stats.RunStats.PART_LABELS)


def test_every_log_line_and_the_failure_report_name_the_version():
    # A copied part of the log must say which script wrote it.
    app = App()
    logger = runtime_logger.RunLogger(app, "diagnostic")
    logger.section("STEP 1/7 · Startup")
    logger.write("X", "message", 1)
    logger.detail("detail")
    logger.fields("Settings", [("Log", "diagnostic")])
    try:
        raise runtime_errors.OutageAssessmentError("broken")
    except runtime_errors.OutageAssessmentError as exc:
        runtime_logger.log_failure(logger, exc)
    printed = [line for line in app.lines if line.strip()]
    prefix = "[OA {}]".format(version.PUBLISHER_VERSION)
    assert printed and all(line.startswith(prefix) for line in printed), printed
    report = "\n".join(app.lines)
    assert "Version:" in report and version.VERSION_TEXT in report


def test_the_version_names_the_package_and_the_fingerprint_of_all_its_files():
    digest = package_fingerprint()
    assert version.SCRIPT_IDENTITY == "outage_assessment · sha256 {}".format(digest)
    assert version.VERSION_TEXT == "{} (outage_assessment · sha256 {})".format(version.PUBLISHER_VERSION, digest)
