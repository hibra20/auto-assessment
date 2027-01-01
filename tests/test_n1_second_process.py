"""Inside PowerFactory the n-1 calculations run in a Python process of their own: the same results as here, with the
active settings and the elements that are not in operation, and calculated here when that process fails."""

from __future__ import annotations

import sys

import pytest

from outage_assessment import config, settings
from outage_assessment.core import operation as core_operation
from outage_assessment.n1 import evaluate as n1_evaluate
from outage_assessment.n1 import run as n1_run
from outage_assessment.n1 import worker as n1_worker


TIMES = [1388534400.0, 1388538000.0]
CONTINGENCIES = ["C%02d" % number for number in range(6)]
ELEMENTS = ["L%02d" % number for number in range(5)]


def sweep(value, present=CONTINGENCIES):
    return {"times": {moment: {(c, e, "loading"): None if e == "L04" else value + index
                               for index, c in enumerate(present) for e in ELEMENTS} for moment in TIMES},
            "present": {moment: set(present) for moment in TIMES},
            "absent": {TIMES[0]: {("C00", "L00", "loading")}, TIMES[1]: set()},
            "elements": {e: e for e in ELEMENTS}, "categories": {e: "line" for e in ELEMENTS},
            "contingencies": {c: c for c in CONTINGENCIES}, "nominal_kv": {}, "grids": {},
            "recording_limits": {"loading": (80.0, 80.0), "voltage": None}}


def job(with_outages=True):
    return {"reference": sweep(95.0), "scenario": sweep(101.0, CONTINGENCIES[:5]) if with_outages else None,
            "run_id": "RUN", "case_id": "C1", "requested": TIMES, "screened": False, "targets": None, "switched_off": set(),
            "elements_of": {c: {c} for c in CONTINGENCIES}, "contingencies": {c: c for c in CONTINGENCIES + ["C06"]},
            "gone": {"reference": {}, "scenario": {TIMES[0]: {"C05"}}}}


@pytest.fixture(autouse=True)
def state():
    yield
    settings.reset_settings()
    core_operation.OFFLINE.clear()


@pytest.mark.parametrize("with_outages", [True, False])
def test_the_second_process_returns_what_the_calculation_here_returns(monkeypatch, with_outages):
    settings.activate_settings({"n1_limit_mode": settings.N1_LIMITS_GLOBAL, "n1_limit_global": 97.0})
    core_operation.OFFLINE["L00"] = [(TIMES[0], TIMES[0])]
    here, _ = n1_worker.n1_calculations(job(with_outages))
    monkeypatch.setattr(n1_worker, "n1_worker_program", lambda: sys.executable)
    messages = []

    there, seconds = n1_worker.N1Calculation(job(with_outages), messages.append).result()

    assert messages == [] and there == here
    assert n1_worker.N1_HANDOVER in seconds, "the second process did the work"
    if with_outages:
        assert here["comparison"]["not_in_operation"] == 1, "the check covers the elements not in operation"
        counts = here["comparison"]["counts"]
        assert counts["NOT_APPLICABLE"] and counts["FAILED"], "the check covers what is missing with and without a cause"
        settings.reset_settings()
        assert n1_worker.n1_calculations(job())[0] != here, "the check covers the active settings"


def test_a_second_process_that_fails_is_reported_and_the_results_are_calculated_here(monkeypatch, tmp_path):
    monkeypatch.setattr(n1_worker, "n1_worker_program", lambda: str(tmp_path / "no-python.exe"))
    messages = []

    found, seconds = n1_worker.N1Calculation(job(), messages.append).result()

    assert found == n1_worker.n1_calculations(job())[0] and n1_worker.N1_HANDOVER not in seconds
    assert len(messages) == 1 and messages[0].startswith("WARNING: the second Python process")


def test_only_the_python_inside_powerfactory_hands_the_work_over_and_only_when_chosen(monkeypatch):
    monkeypatch.setattr(config, "EXTERNAL_PROCESSES", True)
    assert n1_worker.n1_worker_program() is None
    monkeypatch.setattr(sys, "executable", r"C:/Program Files/DIgSILENT/PowerFactory 2026 SP3/PowerFactory.exe")
    monkeypatch.setattr(sys, "base_prefix", "C:/Python312")
    monkeypatch.setattr(config, "EXTERNAL_PROCESSES", False)
    assert n1_worker.n1_worker_program() is None and not n1_worker.N1Calculation(job()).running()
    monkeypatch.setattr(config, "EXTERNAL_PROCESSES", True)
    assert n1_worker.n1_worker_program().replace("\\", "/") == "C:/Python312/python.exe"


def _cases(monkeypatch, program, count=3):
    """`count` cases evaluated by evaluate_n1 with stubbed reading; (results, log, events in order)."""
    events, lines = [], []
    if program:
        monkeypatch.setattr(n1_worker, "n1_worker_program", lambda: program)

    class Log:
        def case(self, title):
            lines.append(title)

        def detail(self, message, level="INFO", **_options):
            lines.append(level + ": " + message)

        def write(self, _category, message, *_rest, **_options):
            lines.append(message)

    def read(entry, plan, elements_of, run_id="", notify=None, wait=True, without_ref=False):
        events.append("read " + plan["id"])
        calculation = n1_worker.N1Calculation(dict(job(), case_id=plan["id"]), notify)
        texts = {"alone": False, "compared": True, "screened": False, "partial": False, "method": "x"}
        pending = n1_evaluate.PendingCase(calculation, {"status": "EVALUATED", "times": 2, "kind": "x"}, texts, lambda text: None)
        original = pending.result
        pending.result = lambda: events.append("result " + plan["id"]) or original()
        return pending if calculation.running() else pending.result()
    monkeypatch.setattr(n1_run, "evaluate_n1_case", read)
    ready = [{"id": "C{}".format(number), "name": "Case"} for number in range(1, count + 1)]
    entries = {plan["id"]: {"status": "CALCULATED"} for plan in ready}
    results = [{"id": plan["id"]} for plan in ready]
    n1_run.evaluate_n1(entries, {}, ready, results, Log())
    return results, lines, events


def test_the_next_case_is_read_while_the_previous_one_is_compared(monkeypatch):
    here, _lines, events = _cases(monkeypatch, None)
    assert events == ["read C1", "result C1", "read C2", "result C2", "read C3", "result C3"]
    monkeypatch.setattr(n1_run, "memory_problem", lambda needed: "")
    there, lines, events = _cases(monkeypatch, sys.executable)
    assert events == ["read C1", "read C2", "result C1", "read C3", "result C2", "result C3"]
    assert there == here, "the same results whichever process compares and in whatever order"
    # Each result stands below a heading of its own case.
    summaries = [index for index, line in enumerate(lines) if "against n-1" in line]
    headings = [next(line for line in reversed(lines[:index]) if "evaluation" in line) for index in summaries]
    assert ["C1" in headings[0], "C2" in headings[1], "C3" in headings[2]] == [True] * 3


def test_cases_wait_for_each_other_when_the_memory_does_not_hold_two(monkeypatch):
    asked = []
    monkeypatch.setattr(n1_run, "memory_problem", lambda needed: asked.append(needed) or "too little")
    _results, _lines, events = _cases(monkeypatch, sys.executable)
    assert events == ["read C1", "result C1", "read C2", "result C2", "read C3", "result C3"]
    assert all(needed > 0 for needed in asked)


def test_a_comparison_process_that_fails_leaves_the_other_cases(monkeypatch, tmp_path):
    here, _lines, _events = _cases(monkeypatch, None)
    monkeypatch.setattr(n1_worker, "N1_WORKER_CODE", "raise SystemExit(3)")
    there, lines, _events = _cases(monkeypatch, sys.executable)
    assert there == here
    assert sum(line.startswith("WARNING: the second Python process") for line in lines) == 3


def test_a_stop_while_reading_ends_the_comparison_process(monkeypatch):
    started = []
    monkeypatch.setattr(n1_worker, "n1_worker_program", lambda: sys.executable)
    monkeypatch.setattr(n1_worker, "N1_WORKER_CODE", "import time; time.sleep(60)")
    monkeypatch.setattr(n1_run, "memory_problem", lambda needed: "")

    def read(_entry, plan, *_arguments, **_options):
        if started:
            raise KeyboardInterrupt
        started.append(n1_worker.N1Calculation(job()))
        return n1_evaluate.PendingCase(started[0], {}, {}, lambda text: None)
    monkeypatch.setattr(n1_run, "evaluate_n1_case", read)
    ready = [{"id": "C1", "name": "a"}, {"id": "C2", "name": "b"}]
    with pytest.raises(KeyboardInterrupt):
        n1_run.evaluate_n1({plan["id"]: {} for plan in ready}, {}, ready, [dict(plan) for plan in ready],
                           type("Log", (), {"case": lambda *_: None, "detail": lambda *_a, **_k: None})())
    assert started[0].process.wait(10) != 0
