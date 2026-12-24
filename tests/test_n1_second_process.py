"""Inside PowerFactory the n-1 calculations run in a Python process of their own: the same results as here, with the
active settings and the elements that are not in operation, and calculated here when that process fails."""

from __future__ import annotations

import importlib.util
import sys

import pytest

from _paths import delivered

SPEC = importlib.util.spec_from_file_location("outage_assessment_second_process", delivered("main_qt.py"))
gl = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gl)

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
            "elements_of": {c: {c} for c in CONTINGENCIES}}


@pytest.fixture(autouse=True)
def state():
    yield
    gl.reset_settings()
    gl.OFFLINE.clear()


@pytest.mark.parametrize("with_outages", [True, False])
def test_the_second_process_returns_what_the_calculation_here_returns(monkeypatch, with_outages):
    gl.activate_settings({"n1_limit_mode": gl.N1_LIMITS_GLOBAL, "n1_limit_global": 97.0})
    gl.OFFLINE["L00"] = [(TIMES[0], TIMES[0])]
    here, _ = gl.n1_calculations(job(with_outages))
    monkeypatch.setattr(gl, "n1_worker_program", lambda: sys.executable)
    messages = []

    there, seconds = gl.run_n1_calculations(job(with_outages), messages.append)

    assert messages == [] and there == here
    assert gl.N1_HANDOVER in seconds, "the second process did the work"
    if with_outages:
        assert here["comparison"]["not_in_operation"] == 1, "the check covers the elements not in operation"
        gl.reset_settings()
        assert gl.n1_calculations(job())[0] != here, "the check covers the active settings"


def test_a_second_process_that_fails_is_reported_and_the_results_are_calculated_here(monkeypatch, tmp_path):
    monkeypatch.setattr(gl, "n1_worker_program", lambda: str(tmp_path / "no-python.exe"))
    messages = []

    found, seconds = gl.run_n1_calculations(job(), messages.append)

    assert found == gl.n1_calculations(job())[0] and gl.N1_HANDOVER not in seconds
    assert len(messages) == 1 and messages[0].startswith("WARNING: the second Python process")


def test_only_the_python_inside_powerfactory_hands_the_work_over(monkeypatch):
    assert gl.n1_worker_program() is None
    monkeypatch.setattr(gl.sys, "executable", r"C:/Program Files/DIgSILENT/PowerFactory 2026 SP3/PowerFactory.exe")
    monkeypatch.setattr(gl.sys, "base_prefix", "C:/Python312")
    assert gl.n1_worker_program().replace("\\", "/") == "C:/Python312/python.exe"
