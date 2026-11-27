"""The MASTER_GRIDLENS tables: state matrix, intensities, margins, outage effects, performance and chapter data.

Synthetic cases with values that can be checked by hand; full runs use the PowerFactory stand-ins of
test_outage_assessment_report.py.
"""

from __future__ import annotations

import sys
import types
from copy import deepcopy

import pytest

import test_outage_assessment_report as base

gl = base.gl
App, PlannedOutage, PFObject = base.App, base.PlannedOutage, base.PFObject
MISSING = gl.MISSING
ACTIVATE_SETTINGS = gl.activate_settings


@pytest.fixture(autouse=True)
def _per_outage_cases(monkeypatch, tmp_path):
    monkeypatch.setattr(gl, "LOG_LEVEL", "standard")
    monkeypatch.setattr(gl, "CASE_SOURCE", "per_outage")
    monkeypatch.setattr(gl, "CASE_CONFIG_DIR", str(tmp_path / "cases"))
    monkeypatch.setattr(gl, "COLUMN_BUFFER", PFObject("OutageAssessment_column_buffer", "IntVec"))
    yield
    gl.reset_settings()
    gl.RUN_JOURNAL = None


def _line(values, category="line"):
    return {"category": category, "values": gl.value_array(values), "key": "L1", "element_name": "L1"}


def _stats(item):
    present = [value for value in item["values"] if value != MISSING]
    return {"max": max(present), "min": min(present)}


@pytest.mark.parametrize("values, steps, expected", [
    ([105.0], [1.0], 5.0),                       # 105 % for one hour against 100 %: 5 PP·h
    ([120.0] * 20, [1.0] * 20, 400.0),           # 120 % for 20 hours: 400 PP·h
    ([90.0, 110.0, 85.0], [1.0, 0.5, 1.0], 5.0),  # only the step over the limit, for the half hour it stands for
    ([100.0, 101.0], [1.0, 1.0], 1.0),           # at the limit is no violation
])
def test_overload_intensity_is_the_amount_over_the_limit_times_the_hours(values, steps, expected):
    item = _line(values)
    assert gl.violation_intensity(item, _stats(item), steps)["over"] == pytest.approx(expected)


def test_a_step_without_a_value_adds_nothing_and_an_element_within_its_limit_has_no_intensity():
    item = _line([110.0, None, 110.0])
    assert gl.violation_intensity(item, _stats(item), [1.0, 1.0, 1.0])["over"] == pytest.approx(20.0)
    calm = _line([80.0, 99.9])
    assert gl.violation_intensity(calm, _stats(calm), [1.0, 1.0]) == {}


def test_voltage_intensity_keeps_low_and_high_apart_in_pu_hours():
    node = {"category": "voltage", "values": gl.value_array([0.85, 1.0, 1.15, 1.2]), "key": "N1", "element_name": "N1",
            "limits": (0.9, 1.1)}
    found = gl.violation_intensity(node, _stats(node), [2.0, 1.0, 1.0, 0.5])
    assert found["low"] == pytest.approx(0.1)            # 0.05 p.u. below for 2 h
    assert found["high"] == pytest.approx(0.05 + 0.05)   # 0.05 p.u. for 1 h, 0.1 p.u. for 0.5 h


def test_texts_name_the_unit_and_never_invent_a_difference():
    assert gl.intensity_text(12.34, "PP") == "12.3 PP·h" and gl.intensity_text(0.0314, "pu") == "0.031 p.u.·h"
    assert gl.intensity_text(None, "PP") == "-" and gl.intensity_text(0.0, "PP") == "0"
    assert gl.intensity_delta_text(7.0, 5.0, "PP") == "+2.0 PP·h"
    assert gl.intensity_delta_text(3.0, None, "PP").startswith("not comparable")


def test_margins_are_limit_minus_extreme_for_loading_and_band_distance_for_voltage():
    gl.activate_settings({})
    line = _line([70.0, 92.0])
    assert gl._margin_of(line, {"max": 92.0, "min": 70.0, "time_max": "t2", "time_min": "t1"}) == [
        ("thermal", 8.0, "t2")]
    node = {"category": "voltage", "limits": (0.9, 1.1)}
    margins = gl._margin_of(node, {"min": 0.91, "max": 1.12, "time_min": "a", "time_max": "b"})
    assert margins[0][0] == "voltage low" and margins[0][1] == pytest.approx(0.01)
    assert margins[1][0] == "voltage high" and margins[1][1] == pytest.approx(-0.02)


def _published(app, name):
    """Rows of one published table as dicts (the stand-in stores (row, field) -> value)."""
    table = app.report.tables.get(name[len(gl.HOST_TABLE_PREFIX):], {"values": {}})
    rows = {}
    for (row, field), value in table["values"].items():
        rows.setdefault(row, {})[field] = value
    return [rows[row] for row in sorted(rows)]


def _run(monkeypatch, outages=("FS1",), settings=None):
    app = App(tuple(PlannedOutage(name) for name in outages))
    monkeypatch.setitem(sys.modules, "powerfactory", types.SimpleNamespace(GetApplication=lambda: app))
    if settings:
        def with_settings(overrides=None):
            return ACTIVATE_SETTINGS(dict(overrides or {}, **settings))
        monkeypatch.setattr(gl, "activate_settings", with_settings)
    assert gl.main() is True
    return app


def test_a_run_publishes_the_four_states_of_every_case(monkeypatch):
    app = _run(monkeypatch)

    matrix = _published(app, "ScriptedStateMatrix")
    assert len(matrix) == 1 and matrix[0]["case_name"]
    row = matrix[0]
    assert row["ref_status"] in (gl.STATE_VIOLATION, gl.STATE_WITHIN)
    assert row["scenario_status"] in (gl.STATE_VIOLATION, gl.STATE_WITHIN)
    assert row["nminus_status"] == gl.STATE_NOT_REQUESTED, "n-1 is not ticked in this run"
    assert row["prime_status"] == gl.STATE_NOT_REQUESTED
    assert row["verdict_text"].endswith("(n-1)': NOT REQUESTED")


def test_outage_effects_name_their_evidence_as_indirect(monkeypatch):
    app = _run(monkeypatch)

    effects = _published(app, "ScriptedOutageEffects")
    assert effects and effects[0]["outage_name"] == "FS1"
    assert effects[0]["status"] in (gl.OUTAGE_APPLIED, gl.OUTAGE_EFFECT, gl.OUTAGE_NO_EFFECT, gl.OUTAGE_UNCHECKED)
    assert effects[0]["evidence"].startswith("indirect")
    assert effects[0]["window_text"] != "window not readable"


def test_performance_and_page_header_name_the_run_and_never_estimate(monkeypatch):
    app = _run(monkeypatch)

    header = _published(app, "ScriptedPageHeader")[0]
    assert header["log_run_id"] == gl.RUN_JOURNAL.run_id and header["publisher_version"] == gl.PUBLISHER_VERSION
    assert header["data_contract_version"] == gl.DATA_CONTRACT_VERSION
    assert header["template_version"] == "MASTER_GRIDLENS {}".format(gl.MASTER_TEMPLATE_VERSION)
    rows = {row["item"]: row for row in _published(app, "ScriptedPerformance")}
    assert rows["PDF rendering"]["value_text"] == "not measured"
    assert rows["Publication of the report tables"]["value_text"] == "not measured yet"
    assert rows["Run ID of the log files"]["value_text"] == gl.RUN_JOURNAL.run_id
    assert "run(s)" in rows["Quasi-dynamic simulations (QDS)"]["value_text"]


def test_the_profile_changes_the_chapters_and_nothing_else(monkeypatch):
    compact = _run(monkeypatch, settings={"report_profile": "compact"})
    tables_compact = deepcopy(compact.report.tables)
    detailed = _run(monkeypatch, settings={"report_profile": "detailed"})

    assert tables_compact.keys() == detailed.report.tables.keys()
    differing = {name for name in tables_compact if tables_compact[name] != detailed.report.tables[name]}
    # The run ID, the time and the measured durations differ between any two runs; the profile adds the chapters,
    # and the evidence names the chosen profile (settings page and the settings check of the quality register).
    assert differing <= {"ReportMeta", "PageHeader", "Chapters", "Performance", "Cases", "CalculationRuns",
                         "ResultProvenance", "AssessmentSettings", "ModelQuality", "FindingClasses", "ListCounts"}, sorted(differing)
    settings = [row for row in _published(detailed, "ScriptedModelQuality") if row["check_name"] == "Settings"]
    assert "Report profile (MASTER_GRIDLENS) = detailed" in settings[0]["message"]
    chapters = {row["chapter_id"]: row for row in _published(compact, "ScriptedChapters")}
    assert chapters["registers"]["included"] == "0" and chapters["matrix"]["included"] == "1"
    assert chapters["registers"]["number_text"] == "-" and chapters["summary"]["number_text"] == "2"
    assert ",registers," in _published(detailed, "ScriptedPageHeader")[0]["included_chapters"]
    for name in ("StateMatrix", "ScopeTotals", "Intensity", "CriterionTotals", "Margins", "OutageEffects", "ElementRanking"):
        assert tables_compact[name] == detailed.report.tables[name], name

