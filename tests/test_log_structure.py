"""The output window at the standard level: four steps, one progress line per run, every warning once and the result
at the end. Settings, internal names and the time measurement belong to the detailed level."""

from __future__ import annotations

from outage_assessment.app import run as app_run
from outage_assessment.runtime import logger as runtime_logger
from outage_assessment.runtime import stats as runtime_stats
from outage_assessment import config as oa_config
from outage_assessment import state as oa_state
from test_outage_assessment_report import App, PFObject, PlannedOutage, _assess_every_element  # noqa: F401 - no dialog


def run_log(monkeypatch, level):
    monkeypatch.setattr(oa_config, "RUN_REFERENCE_CASE", True)
    monkeypatch.setattr(runtime_logger.RunLogger, "level", property(lambda self: level, lambda self, value: None))
    app = App((PlannedOutage("Outage A", equipment=[PFObject("Line A", "ElmLne")]),
               PlannedOutage("Outage B", disabled=True)))
    app_run.execute_outage_assessment(app)
    return "\n".join(app.messages)


def test_the_standard_log_has_four_steps_and_ends_with_the_result(monkeypatch):
    text = run_log(monkeypatch, "standard")

    heads = ["STEP 1/4 · Setup", "STEP 2/4 · Calculation", "STEP 3/4 · Evaluation", "STEP 4/4 · Result"]
    assert [text.index(head) for head in heads] == sorted(text.index(head) for head in heads)
    result = text.index("STEP 4/4")
    assert result < text.index("Assessment", result) < text.index("Run time", result), "the result table, then the run time"


def test_every_run_has_a_counted_start_and_end_line(monkeypatch):
    text = run_log(monkeypatch, "standard")

    assert "[1/2] REF · Reference: calculating" in text and "[1/2] REF done in" in text
    assert "[2/2] OUT01 · Outage A: calculating" in text and "[2/2] OUT01 done in" in text


def test_the_standard_log_leaves_out_internals_and_the_time_tables(monkeypatch):
    text = run_log(monkeypatch, "standard")

    for internal in ("Outages: ", "Network states", "iopt_maint", "calcPeriod", "outserv", "Read back", "TEST ", "Share of the run time",
                     "What was calculated", "Quasi-dynamic simulation (ComStatsim):"):
        assert internal not in text, internal


def test_the_detailed_log_keeps_the_internals(monkeypatch):
    text = run_log(monkeypatch, "detailed")

    for kept in ("iopt_maint", "calcPeriod", "Read back", "Share of the run time"):
        assert kept in text, kept


def test_a_warning_is_shown_once_at_the_end(monkeypatch):
    text = run_log(monkeypatch, "standard")

    assert text.count("Check before using the result") == 1
    block = text[text.index("Check before using the result"):]
    assert "Outage B" in block
    assert text.count("WARNING") == 0


def test_the_same_warning_of_two_cases_is_one_line():
    oa_state.RUN_STATS = runtime_stats.RunStats()
    oa_state.reset_run_context()
    app = App()
    logger = runtime_logger.RunLogger(app, "standard")
    for case in ("Case A", "Case B"):
        logger.case(case, verbosity="detailed")
        logger.detail("no result row", "WARNING")
    logger.check_list()

    lines = [line for line in app.messages if "no result row" in line]
    assert len(lines) == 1 and "(A, B)" in lines[0]


def test_a_listed_warning_names_the_case_by_its_number():
    oa_state.reset_run_context()
    app = App()
    logger = runtime_logger.RunLogger(app, "standard")
    logger.case("Evaluation \u00b7 Case OUT01 \u00b7 NE_L1", verbosity="detailed")
    logger.detail("no result row", "WARNING")
    logger.detail("OUT01 has no time axis", "WARNING")
    logger.check_list()

    text = "\n".join(app.messages)
    assert "no result row (OUT01)" in text and "OUT01 has no time axis (" not in text


def test_a_warning_after_the_list_is_printed_at_once():
    oa_state.reset_run_context()
    app = App()
    logger = runtime_logger.RunLogger(app, "standard")
    logger.check_list()
    logger.write("X", "late", level="WARNING")

    assert any("late" in line for line in app.messages)
