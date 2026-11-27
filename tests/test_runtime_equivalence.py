"""main.py (tkinter) and main_qt.py (PyQt) must differ only in the case manager window.

main_qt.py is derived from main.py (ui/build_runtime.py). These checks need only the two delivered scripts:
outside the module docstring, the notice of main_qt.py and the window between the markers, the two files must be
identical; and for the same input both must publish the same report tables.
"""

from __future__ import annotations

import importlib.util
import re

import pytest

from _paths import delivered

WINDOW = re.compile(r"(?ms)^# >>> window of the case manager .*?^# <<< end of the window of the case manager\n")
NOTICE = re.compile(r"(?m)^# main_qt\.py is main\.py with the PyQt case manager window: .*\n# the window block .*\n")


def _text(runtime):
    return delivered("main.py", runtime=runtime).read_text(encoding="utf-8")


def _shared(text):
    """The script without its module docstring, the notice of main_qt.py and its window."""
    body = text[text.index('\n"""\n', 3) + 5:]
    assert len(WINDOW.findall(body)) == 1, "exactly one window block between the markers"
    return NOTICE.sub("", WINDOW.sub("", body))


def _load(runtime):
    spec = importlib.util.spec_from_file_location("outage_assessment_equivalence_" + runtime,
                                                  delivered("main.py", runtime=runtime))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_both_scripts_are_identical_outside_the_case_manager_window():
    assert len(NOTICE.findall(_text("qt"))) == 1 and not NOTICE.findall(_text("tk")), "main_qt.py says it is derived"
    tk, qt = _shared(_text("tk")), _shared(_text("qt"))
    if tk != qt:
        first = next(index for index, (left, right) in enumerate(zip(tk.splitlines(), qt.splitlines())) if left != right)
        pytest.fail("main.py and main_qt.py differ outside the window at shared line {}: {!r} / {!r}".format(
            first + 1, tk.splitlines()[first], qt.splitlines()[first]))


def test_both_scripts_declare_the_same_versions_and_contract():
    tk, qt = _load("tk"), _load("qt")
    for name in ("PUBLISHER_VERSION", "TEMPLATE_VERSION", "MASTER_TEMPLATE_VERSION", "DATA_CONTRACT_VERSION",
                 "SETTINGS_VERSION", "CLASSIFICATION_VERSION", "LOG_SCHEMA_VERSION", "CASE_CONFIG_SCHEMA_VERSION",
                 "TABLES", "REQUIRED_FIELDS", "UNPUBLISHED_FIELDS", "REPORT_CHAPTERS", "REPORT_PROFILE_CHOICES"):
        assert getattr(tk, name) == getattr(qt, name), name
    assert [setting["key"] for setting in tk.SETTINGS] == [setting["key"] for setting in qt.SETTINGS]


@pytest.mark.parametrize("profile", ["compact", "standard", "full", "custom"])
def test_both_scripts_publish_the_same_tables_for_the_same_run(profile, tmp_path, monkeypatch):
    """A complete run through the PowerFactory stand-ins with each script: every published value agrees, apart
    from what differs between any two runs (time stamps, run IDs, measured durations, the script's file name)."""
    import test_outage_assessment_report as base
    published = {}
    for runtime in ("tk", "qt"):
        module = _load(runtime)
        monkeypatch.setattr(base, "gl", module)
        module.LOG_LEVEL, module.CASE_SOURCE = "standard", "per_outage"
        module.CASE_CONFIG_DIR = str(tmp_path / ("cases-" + runtime))
        module.COLUMN_BUFFER = base.PFObject("OutageAssessment_column_buffer", "IntVec")
        activate = module.activate_settings
        module.activate_settings = lambda overrides=None, activate=activate: activate(
            dict(overrides or {}, report_profile=profile))
        app = base.App((base.PlannedOutage("FS1"), base.PlannedOutage("FS2")))
        module.execute_outage_assessment(app)
        module.reset_settings()
        published[runtime] = app.report.tables
    volatile = {"ReportMeta": {"run_id", "generation_date", "result_name"}, "PageHeader": {"run_id", "log_run_id"},
                "Performance": {"value_text"}, "CalculationRuns": None, "ResultProvenance": None, "Cases": None}
    assert set(published["tk"]) == set(published["qt"])
    for table in published["tk"]:
        left, right = published["tk"][table], published["qt"][table]
        assert left["fields"] == right["fields"], table
        skip = volatile.get(table, set())
        if skip is None:
            # Names of kept result objects carry the time stamp of the run: compare the shape only.
            assert {key[0] for key in left["values"]} == {key[0] for key in right["values"]}, table
            continue
        strip = lambda values: {key: value for key, value in values.items() if key[1] not in skip}
        assert strip(left["values"]) == strip(right["values"]), table
