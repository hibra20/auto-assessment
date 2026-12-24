"""Settings: defaults, user overrides, validation and the provisional storage in the case configuration."""

from __future__ import annotations

import json
import math

import pytest

from outage_assessment import config as oa_config
from outage_assessment import settings
from outage_assessment.core import compare as core_compare
from outage_assessment.gui import editor as gui_editor
from outage_assessment.gui import texts as gui_texts
from outage_assessment.planning import case_config as planning_case_config
from outage_assessment.planning import requests as planning_requests
from outage_assessment.qds import period as qds_period
from outage_assessment.runtime import errors as runtime_errors


PERIOD = (0.0, 30 * 24 * 3600.0)


@pytest.fixture(autouse=True)
def defaults():
    settings.reset_settings()
    yield
    settings.reset_settings()


@pytest.fixture
def editor():
    records = [{"key": "P\\FS1", "id": "FS1", "name": "FS1", "window": (0.0, 3600.0), "component_keys": ["P\\L1"],
                "equipment_name": "Line L1", "start_time": "", "end_time": "", "priority": 1, "originally_ignored": False}]
    config = planning_case_config.empty_case_config()
    config["cases"] = [{"id": "C1", "name": "Summer", "outages": ["P\\FS1"]}]
    return gui_editor.CaseEditor(records, config, PERIOD)


def test_defaults_are_the_values_of_the_existing_code():
    values = settings.default_settings()

    assert values["line_warning"] == values["transformer_warning"] == oa_config.LOADING_WARNING == 80.0
    assert values["line_limit"] == values["transformer_limit"] == oa_config.LOADING_MAX == 100.0
    assert not any(key.startswith("band") for key in values), "one voltage band in p.u. for every level"
    assert (values["voltage_min_pu"], values["voltage_max_pu"]) == (0.9, 1.1)
    assert values["energized_min_pu"] == oa_config.ENERGIZED_MIN_PU
    assert values["run_reference"] is oa_config.RUN_REFERENCE_CASE
    assert "loading_appendix_delta" not in values and "voltage_appendix_delta" not in values, "retired on 16 Nov 2026"
    assert values["loading_change_tolerance"] == oa_config.LOADING_DELTA_TOLERANCE == 0.1
    assert values["voltage_change_tolerance"] == oa_config.VOLTAGE_DELTA_TOLERANCE == 0.001
    assert values["n1_limit_mode"] == settings.N1_LIMITS_POWERFACTORY


def test_voltage_proposal_and_sources_are_labelled():
    assert "proposal" in settings.SETTINGS_BY_KEY["voltage_min_pu"]["note"]
    assert "proposal" in settings.SETTINGS_BY_KEY["voltage_max_pu"]["note"]
    assert settings.setting_source("line_limit") == settings.SOURCE_OUTAGE_ASSESSMENT
    assert settings.setting_source("line_limit", {"line_limit": 110.0}) == settings.SOURCE_USER
    assert settings.setting_source("contingency_set") == settings.SOURCE_POWERFACTORY


def test_calculation_parameters_are_category_b_and_read_only():
    calculation = [setting for setting in settings.SETTINGS if setting["category"] == settings.CATEGORY_CALCULATION]

    assert {setting["key"] for setting in calculation} >= {"contingency_set", "post_fault_phases", "remedial_actions",
                                                            "islanding", "unsupplied_load", "calculation_method"}
    # Only the n-1 grid filter, the n-1 method and its scope, and the two time steps can be edited.
    assert [setting["key"] for setting in calculation if setting["editable"]] == ["contingency_grids", "qds_step_hours",
                                                                               "n1_method", "n1_only_critical",
                                                                               "n1_parallel_sweep",
                                                                               "n1_step_hours"]
    # The n-1 element filter of earlier versions is gone; a saved value is ignored, not an error.
    assert settings.validate_settings({"contingency_elements": ["\\P\\L1.ElmLne"]}) == []
    assert "contingency_elements" not in settings.effective_settings({"contingency_elements": ["x"]})
    value, problem = settings.parse_setting("contingency_set", "all lines")
    assert value is None and "read only" in problem
    assert all(gui_texts.setting_help(setting["key"]).count("Category B") == 1 for setting in calculation)


@pytest.mark.parametrize("key, text, expected", [
    ("line_limit", "110", 110.0), ("line_limit", " 105,5 ", 105.5), ("voltage_min_pu", "0.9", 0.9),
    ("numeric_tolerance", "1e-6", 1e-6), ("limit_tolerance_loading", "0", 0.0), ("line_limit", 120, 120.0),
    ("n1_limit_mode", "global", "global"),
])
def test_valid_entries(key, text, expected):
    assert settings.parse_setting(key, text) == (expected, None)


@pytest.mark.parametrize("key, text, fragment", [
    ("line_limit", "abc", "finite number"), ("line_limit", "nan", "finite number"), ("line_limit", "inf", "finite number"),
    ("line_limit", "", "finite number"), ("line_limit", True, "finite number"), ("line_limit", math.nan, "finite number"),
    ("line_limit", "0", "greater than 0"), ("voltage_max_pu", "-1", "greater than 0"), ("n1_step_hours", "2.5", "whole number"),
    ("run_reference", "yes", "choose one of on, off"),
    ("worsened_tolerance_loading", "-0.1", "must not be negative"), ("n1_limit_mode", "maybe", "choose one of"),
    ("unknown", "1", "unknown setting"),
])
def test_invalid_entries_explain_themselves(key, text, fragment):
    value, problem = settings.parse_setting(key, text)

    assert value is None and fragment in problem


def test_cross_checks():
    problems = dict(settings.validate_settings({"voltage_min_pu": 1.1, "line_warning": 120.0}))

    assert "must be below" in problems["voltage_min_pu"]
    assert "must be below" in dict(settings.validate_settings({"energized_min_pu": 0.99}))["energized_min_pu"]
    assert "must not exceed" in problems["line_warning"]
    assert settings.validate_settings({}) == []
    assert settings.validate_settings("110") == [("settings", "settings must be an object of overrides")]
    with pytest.raises(runtime_errors.OutageAssessmentError, match="cannot be used"):
        settings.effective_settings({"line_limit": -5})


def test_overrides_keep_only_real_changes():
    assert settings.clean_overrides(dict(settings.default_settings(), line_limit=110.0)) == {"line_limit": 110.0}
    assert settings.clean_overrides(settings.default_settings()) == {}
    assert settings.overrides_text({}) == "Outage Assessment defaults, no user override"
    assert "Outage Assessment default 100 %" in settings.overrides_text({"line_limit": 110.0})


def test_snapshot_is_fixed_once_and_names_versions_and_sources():
    overrides = {"line_limit": 110.0}
    snapshot = settings.settings_snapshot(overrides)
    overrides["line_limit"] = 130.0

    assert snapshot["values"]["line_limit"] == 110.0, "a later change does not reach the snapshot"
    assert snapshot["sources"]["line_limit"] == settings.SOURCE_USER and snapshot["sources"]["line_warning"] == settings.SOURCE_OUTAGE_ASSESSMENT
    assert snapshot["settings_version"] == settings.SETTINGS_VERSION and snapshot["classification_version"] == "1.0"
    parameters = snapshot["calculation_parameters"]
    assert parameters.pop("contingency_grids") == settings.SAME_AS_ASSESSMENT
    assert parameters.pop("n1_step_hours") == "1 h"
    assert parameters.pop("qds_step_hours") == "as set in ComStatsim"
    assert parameters.pop("n1_method") == "DC screening"
    assert parameters.pop("n1_only_critical") == "off"
    assert parameters.pop("n1_parallel_sweep") == "off"
    assert set(parameters.values()) == {settings.NOT_VERIFIED}
    assert snapshot["storage"].startswith("provisional")


def test_activated_settings_drive_the_n0_limits_and_reset_restores_them():
    settings.activate_settings({"line_limit": 120.0, "transformer_limit": 90.0, "voltage_min_pu": 0.95, "voltage_max_pu": 1.05,
                          "run_reference": False})

    assert settings.loading_limit("line") == 120.0 and settings.loading_limit("transformer") == 90.0
    assert core_compare.excess_function({"category": "line"})(125.0) == pytest.approx(5.0)
    assert settings.voltage_band(220.0) == settings.voltage_band(20.0) == (0.95, 1.05), "the same band for every level"
    assert settings.setting_value("run_reference") is False
    settings.reset_settings()
    assert settings.loading_limit("line") == 100.0 and settings.voltage_band(20.0) == (0.9, 1.1)
    assert settings.setting_value("run_reference") is True


def test_settings_are_stored_with_the_cases_and_do_not_touch_them(tmp_path, editor):
    path = str(tmp_path / "cases.json")
    cases_before = json.loads(json.dumps(editor.config["cases"]))
    assert editor.set_settings({"line_limit": "110", "line_warning": "80"}) == []
    planning_case_config.save_case_config(path, editor.config, "operator")

    with open(path, encoding="utf-8") as handle:
        stored = json.load(handle)
    loaded = planning_case_config.load_case_config(path)
    assert stored["settings"] == {"line_limit": 110.0} and "mode" not in stored
    assert loaded["settings"] == {"line_limit": 110.0}
    assert loaded["cases"] == cases_before, "existing case assignments stay unchanged"
    assert planning_requests.resolve_request(loaded, editor.records, PERIOD)["settings"] == {"line_limit": 110.0}


def test_invalid_saved_settings_are_refused_with_the_reason(tmp_path):
    config = planning_case_config.empty_case_config()
    config["settings"] = {"line_limit": -1}

    assert any(problem.startswith("settings: ") for problem in planning_case_config.validate_case_config(config))
    with pytest.raises(runtime_errors.OutageAssessmentError, match="not saved"):
        planning_case_config.save_case_config(str(tmp_path / "cases.json"), config)


def test_a_file_of_an_earlier_version_with_mode_still_loads(tmp_path):
    config = planning_case_config.empty_case_config()
    config["mode"] = "optimized"
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(config), encoding="utf-8")

    loaded = planning_case_config.load_case_config(str(path))
    assert "mode" not in gui_editor.CaseEditor([], loaded, PERIOD).config


def test_editor_refuses_invalid_settings_and_restores_defaults(editor):
    problems = editor.set_settings({"line_limit": "abc", "voltage_min_pu": "0.95"})

    assert problems and problems[0][0] == "line_limit"
    assert editor.settings_overrides() == {}, "nothing changes while one entry is invalid"
    assert editor.set_settings({"voltage_min_pu": "1.2"})[0][0] == "voltage_min_pu"
    assert editor.set_settings({"voltage_min_pu": "0.95"}) == []
    assert editor.settings_overrides() == {"voltage_min_pu": 0.95}
    overrides = editor.settings_overrides()
    assert settings.setting_source("voltage_min_pu", overrides) == settings.SOURCE_USER
    assert settings.setting_source("line_limit", overrides) == settings.SOURCE_OUTAGE_ASSESSMENT
    assert settings.SETTINGS_BY_KEY["contingency_set"]["editable"] is False
    assert "Settings" in dict(editor.summary()[0])
    assert "Settings: Minimum voltage, every voltage level = 0.95 p.u." in editor.calculation_preview()
    editor.restore_default_settings()
    assert editor.settings_overrides() == {}


def test_every_setting_has_a_hover_text():
    for setting in settings.SETTINGS:
        text = gui_texts.setting_help(setting["key"])
        assert len(text) > 40 and "Applies to" in text, setting["key"]
    for key in ("restore_defaults", "apply_settings", "save_settings", "classification", "limits"):
        assert gui_texts.SETTING_HELP[key]
    assert "not yet into the PowerFactory project" in gui_texts.SETTING_HELP["save_settings"]


def test_qds_time_base_is_read_only_information():
    lines = dict(qds_period.qds_time_info(None, (1467331200.0, 1467417600.0)))

    assert set(lines) == {"QDS start", "QDS end", "QDS time step", "Time definition", "Calculated period"}
    assert "nothing is shortened" in lines["Calculated period"]

    class Qds:
        calcPeriod, stepSize, stepUnit = 0, 2, 1

    stepped = dict(qds_period.qds_time_info(Qds(), (1467331200.0, 1467417600.0)))
    assert "stepSize] = 2" in stepped["QDS time step"]


def test_five_planning_cases_are_the_only_limit(editor):
    saved = {"max_cases": 2, "max_n1_times": 10, "top_n": 10, "max_plot_points": 200, "qds_step": 4, "n1_step": 60}
    assert settings.validate_settings(saved) == [], "a configuration saved with the former limits still opens"
    assert "max_cases" not in settings.effective_settings(saved)
    editor.config["settings"] = dict(saved)
    assert editor.set_settings({"n1_step_hours": "5"}) == [] and editor.config["settings"] == {"n1_step_hours": 5}
    for number in range(oa_config.MAX_CASES - len(editor.config["cases"])):
        editor.add_case("case {}".format(number))
    assert len(editor.config["cases"]) == oa_config.MAX_CASES == 5
    assert "At most 5 planning cases" in editor.limit_problem()
    too_many = dict(editor.config, cases=editor.config["cases"] + [{"id": "C9", "name": "x", "outages": []}])
    assert any("at most 5 planning cases" in problem for problem in planning_case_config.validate_case_config(too_many))


def test_the_results_choice_offers_the_kept_runs_and_reaches_the_request(editor):
    editor.kept_stamps = ["261023-120000", "261022-080000"]
    choices = editor.result_choices()
    assert choices[0] == (oa_config.RESULTS_CALCULATE, None)
    assert choices[1] == ("Re-evaluate the kept run of 2026-10-23 12:00:00", "261023-120000")
    assert editor.set_evaluate_stamp("999999-000000") is not None and editor.evaluate_stamp is None
    assert editor.set_evaluate_stamp("261023-120000") is None
    assert editor.request()["evaluate_stamp"] == "261023-120000"
    assert "Results: Re-evaluate the kept run of 2026-10-23 12:00:00 (no calculation)" in editor.calculation_preview()
    assert "evaluate_stamp" not in editor.config, "the choice is never saved with the cases"


@pytest.mark.parametrize("entry, value", [("1", 1), ("0", 0), ("4", 4)])
def test_the_time_step_is_a_whole_number_of_hours(entry, value):
    assert settings.parse_setting("qds_step_hours", entry) == (value, None)


@pytest.mark.parametrize("entry", ["7.5", "-15", "abc"])
def test_a_time_step_that_is_no_whole_number_is_refused(entry):
    value, problem = settings.parse_setting("qds_step_hours", entry)
    assert value is None and "Simulation time step" in problem


def test_a_run_starts_with_a_configuration_that_holds_retired_settings(editor):
    editor.config["settings"] = {key: 4 for key in settings.RETIRED_SETTINGS}
    assert editor.settings_overrides() == {}
    assert any(label == "Settings" for label, _ in editor.summary()[0])
    saved = {key: 4 for key in settings.RETIRED_SETTINGS}
    try:
        snapshot = settings.activate_settings(dict(saved, line_limit=110.0))
        assert snapshot["overrides"] == {"line_limit": 110.0}
        assert not set(saved) & set(snapshot["values"])
    finally:
        settings.reset_settings()
