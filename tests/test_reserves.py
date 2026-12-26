"""Reserves: how far an element stays from its limit, which is not a violation and not a warning.

Synthetic data only; no PowerFactory.
"""

from __future__ import annotations

import pytest

from outage_assessment import settings
from test_tabular_report import TIMES, _n1_entry, _n1_side, _report, _run


@pytest.fixture(autouse=True)
def _defaults():
    settings.reset_settings()
    yield
    settings.reset_settings()


def _series(case):
    """L1 near its limit, L3 beyond it, twelve quiet lines and one node just inside its band."""
    lines = [("line", "L1", [50.0, 95.0 if case else 50.0]), ("line", "L3", [50.0, 110.0 if case else 50.0])]
    lines += [("line", "Q{:02d}".format(number), [10.0 + number] * 2) for number in range(12)]
    return lines + [("voltage", "Bus", [1.0, 0.952 if case else 1.0])]


def _rows(payload, **fields):
    return [row for row in payload["ScriptedReserves"] if all(row[name] == value for name, value in fields.items())]


def test_the_reserve_is_the_limit_minus_the_highest_loading_and_may_be_negative():
    payload = _report(*_run(_series(False), {"C1": (_series(True), (0, 2))}))
    rows = {row["element_name"]: row for row in _rows(payload, case_name="Case C1", level="n-0")}
    assert rows["L1"]["thermal_reserve_text"] == "5.0 pp" and rows["L1"]["violation"] == 2
    assert rows["L3"]["thermal_reserve_text"] == "-10.0 pp" and rows["L3"]["violation"] == 1
    assert rows["L1"]["change_text"] == "+45.0 pp"
    assert rows["L1"]["lower_reserve_text"] == "-"


def test_a_node_has_a_reserve_to_each_edge_of_its_band():
    payload = _report(*_run(_series(False), {"C1": (_series(True), (0, 2))}))
    [row] = _rows(payload, case_name="Case C1", element_name="Bus", level="n-0")
    assert (row["lower_reserve_text"], row["upper_reserve_text"]) == ("0.002 p.u.", "0.050 p.u.")
    assert row["thermal_reserve_text"] == "-" and row["violation"] == 2, "near the band, no violation"


def test_only_the_elements_that_matter_are_listed_the_smallest_reserve_first():
    payload = _report(*_run(_series(False), {"C1": (_series(True), (0, 2))}))
    lines = _rows(payload, case_name="Case C1", element_type="Line", level="n-0")
    assert len(lines) == 10, "the two near the limit and the eight next smallest"
    assert [row["element_name"] for row in lines[:3]] == ["L3", "L1", "Q11"]
    assert [row["rank_in_group"] for row in lines[:3]] == [1, 2, 3]
    assert _rows(payload, case_name="Reference", level="n-0"), "the reference has its reserves too"


def test_after_a_contingency_the_reserve_comes_from_the_highest_value_and_names_the_contingency():
    calm = [("line", "L1", [50.0] * 4)]
    results, plans = _run(calm, {"C1": (calm, (0, 4))})
    results[1]["n1"] = _n1_entry(plans[0], _n1_side({TIMES[0]: 60.0}), _n1_side({TIMES[1]: 70.0}))
    payload = _report(results, plans, ("n-0", "n-1", "(n-1)'"))
    [prime] = _rows(payload, case_name="Case C1", level="(n-1)'")
    assert (prime["thermal_reserve_text"], prime["contingency_name"]) == ("30.0 pp", "K1")
    [reference] = _rows(payload, case_name="Reference", level="n-1")
    assert reference["thermal_reserve_text"] == "40.0 pp"


def test_the_voltage_warning_margin_is_a_setting_and_is_no_violation():
    payload = _report(*_run(_series(False), {"C1": (_series(True), (0, 2))}))
    [row] = _rows(payload, case_name="Case C1", element_name="Bus", level="n-0")
    assert row["warning_text"] == "0.01 p.u. from the band" and row["violation"] == 2
    settings.activate_settings({"voltage_warning_margin": 0.001})
    payload = _report(*_run(_series(False), {"C1": (_series(True), (0, 2))}))
    [row] = _rows(payload, case_name="Case C1", element_name="Bus", level="n-0")
    assert row["warning_text"] == "0.001 p.u. from the band" and row["violation"] == 0
