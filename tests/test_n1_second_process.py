"""Inside PowerFactory the n-1 calculations run in a Python process of their own: the same results as here, with the
active settings and the elements that are not in operation, and calculated here when that process fails."""

from __future__ import annotations

import sys

import pytest

from outage_assessment import settings
from outage_assessment.core import operation as core_operation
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

    there, seconds = n1_worker.run_n1_calculations(job(with_outages), messages.append)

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

    found, seconds = n1_worker.run_n1_calculations(job(), messages.append)

    assert found == n1_worker.n1_calculations(job())[0] and n1_worker.N1_HANDOVER not in seconds
    assert len(messages) == 1 and messages[0].startswith("WARNING: the second Python process")


def test_only_the_python_inside_powerfactory_hands_the_work_over(monkeypatch):
    assert n1_worker.n1_worker_program() is None
    monkeypatch.setattr(sys, "executable", r"C:/Program Files/DIgSILENT/PowerFactory 2026 SP3/PowerFactory.exe")
    monkeypatch.setattr(sys, "base_prefix", "C:/Python312")
    assert n1_worker.n1_worker_program().replace("\\", "/") == "C:/Python312/python.exe"
