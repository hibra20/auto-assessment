"""The two peaks of a case and its reference, each with the value of the other side at the same time step.

Synthetic data only; no PowerFactory.
"""

from __future__ import annotations

import pytest

from outage_assessment import settings
from test_tabular_report import _report, _row, _run


@pytest.fixture(autouse=True)
def _defaults():
    settings.reset_settings()
    yield
    settings.reset_settings()


def _change(reference, case, table="ScriptedChangeLine", category="line", name="L1"):
    payload = _report(*_run([(category, name, reference)], {"C1": ([(category, name, case)], (0, len(case)))}))
    return _row(payload, table, element_name=name)


def test_peaks_at_different_times_are_compared_at_the_same_time_and_as_maxima():
    # The case peaks in the third hour, when the reference has 14.5 %; the reference peaks in the first.
    row = _change([24.4, 20.0, 14.5], [30.0, 40.0, 126.4])
    assert (row["case_peak_text"], row["reference_peak_text"]) == ("126.4 %", "24.4 %")
    assert row["case_time"].endswith("02:00") and row["reference_time"].endswith("00:00")
    assert (row["reference_at_case_text"], row["peak_change_text"]) == ("14.5 %", "+111.9 pp")
    assert row["maxima_difference_text"] == "+102.0 pp"
    assert row["case_at_reference_text"] == "30.0 %"
    assert (row["change_text"], row["change_time"]) == ("+111.9 pp", row["case_time"])


def test_the_largest_change_at_one_time_need_not_be_at_a_peak():
    row = _change([10.0, 90.0, 120.0], [70.0, 95.0, 121.0])
    assert (row["change_text"], row["peak_change_text"], row["maxima_difference_text"]) == (
        "+60.0 pp", "+1.0 pp", "+1.0 pp")


def test_the_peak_of_a_node_is_the_voltage_furthest_from_its_band():
    row = _change([1.0, 0.94, 1.06], [0.90, 1.0, 1.02], "ScriptedChangeVoltage", "voltage", "N1")
    assert (row["case_peak_text"], row["reference_at_case_text"], row["peak_change_text"]) == (
        "0.900 p.u.", "1.000 p.u.", "-0.100 p.u.")
    assert row["case_at_reference_text"] != "-"


def test_a_value_that_is_missing_on_the_other_side_is_not_replaced():
    row = _change([50.0, 60.0, None], [50.0, 60.0, 126.4])
    assert (row["reference_at_case_text"], row["peak_change_text"]) == ("no value", "-")
