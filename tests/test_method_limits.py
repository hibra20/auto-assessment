"""Model quality: what the method and the limits after a contingency do and do not verify.

Synthetic data only; no PowerFactory.
"""

from __future__ import annotations

import pytest

from outage_assessment import config as oa_config
from outage_assessment import settings
from test_case_overview import _with_n1


@pytest.fixture(autouse=True)
def _defaults():
    settings.reset_settings()
    yield
    settings.reset_settings()


def _method_rows(payload):
    return {row["check_id"]: row for row in payload["ScriptedModelQuality"] if row["check_id"].startswith("method_")}


def test_a_full_ac_run_says_so_and_names_what_is_not_read_from_powerfactory():
    rows = _method_rows(_with_n1(method=oa_config.N1_METHOD_FULL))
    assert rows["method_calculation"]["status"] == "INFO"
    assert "AC load flow for every contingency" in rows["method_calculation"]["message"]
    assert rows["method_voltage_limits"]["status"] == "WARNING"
    assert "post-fault voltage limits are not read" in rows["method_voltage_limits"]["message"]
    assert "0.9 to 1.1 p.u." in rows["method_voltage_limits"]["message"]
    for check in ("method_rating", "method_islanding", "method_remedial"):
        assert rows[check]["status"] == "WARNING" and "not verified" in rows[check]["message"].lower(), check
    assert all(row["check_name"].startswith("Method and limits:") for row in rows.values())


@pytest.mark.parametrize("method, word", [(oa_config.N1_METHOD_P, "DC screening"),
                                          (oa_config.N1_METHOD_E, "Flow estimate")])
def test_a_screening_is_reported_as_a_method_that_is_not_verified(method, word):
    row = _method_rows(_with_n1(method=method))["method_calculation"]
    assert row["status"] == "WARNING"
    assert "not verified" in row["message"] and word in row["message"] and "C1" in row["affected_element"]


def test_voltages_that_are_not_assessed_and_a_global_loading_limit_are_said_as_such():
    settings.activate_settings({"assess_voltage": False, "n1_limit_mode": settings.N1_LIMITS_GLOBAL,
                             "n1_limit_global": 120.0})
    rows = _method_rows(_with_n1())
    assert rows["method_voltage_limits"]["status"] == "INFO"
    assert "not assessed" in rows["method_voltage_limits"]["message"]
    assert "120 %" in rows["method_rating"]["message"]


def test_a_run_without_a_contingency_result_has_no_method_rows():
    payload = _with_n1()
    assert _method_rows(payload)
    from test_case_overview import _line
    from test_tabular_report import _report, _run
    results, plans = _run(_line(50.0, 50.0), {"C1": (_line(50.0, 50.0), (0, 2))})
    assert not _method_rows(_report(results, plans))
