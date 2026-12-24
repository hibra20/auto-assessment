"""The case manager window is really built: a missing text or widget would otherwise only show in PowerFactory."""
import os

import pytest

from outage_assessment import config as oa_config
from outage_assessment.gui import dialog as gui_dialog
from outage_assessment.gui import editor as gui_editor
from outage_assessment.gui import qt as gui_qt
from outage_assessment.gui import texts as gui_texts
from outage_assessment.planning import case_config as planning_case_config



def test_the_window_is_built_and_the_voltage_check_box_follows_the_setting(tmp_path, monkeypatch):
    pytest.importorskip("PyQt6")
    monkeypatch.setitem(os.environ, "QT_QPA_PLATFORM", "offscreen")
    qt = gui_qt.qt_toolkit()
    gui_qt.qt_application(qt)
    editor = gui_editor.CaseEditor([], planning_case_config.empty_case_config("Test project"), (0.0, 3600.0), "", None, [],
                           gui_texts.CONTINGENCIES_NOT_READ, (), (), ())
    dialog = gui_dialog.CaseManagerDialog(qt, editor, str(tmp_path / "cases.json"), "")
    try:
        dialog.build()
        assert dialog.voltage_check.isChecked()
        dialog.voltage_check.setChecked(False)
        assert editor.settings_overrides()["assess_voltage"] is False
        assert dialog.setting_value("assess_voltage") is False
        dialog.restore_default_settings()
        assert dialog.voltage_check.isChecked() and "assess_voltage" not in editor.settings_overrides()
        full = dict(oa_config.N1_METHOD_CHOICES)[oa_config.N1_METHOD_FULL]
        dialog.setting_inputs["n1_method"].setCurrentText(full)
        assert dialog.apply_settings(quiet=True) and dialog.method_box.currentText() == full
        dialog.restore_default_settings()
        assert dialog.method_box.currentText() == dict(oa_config.N1_METHOD_CHOICES)[oa_config.N1_METHOD_P]
        # n-1 only where (n-1)' is critical: off until the user ticks it, and only there with n-1 and (n-1)'.
        assert not dialog.only_critical_check.isChecked() and not dialog.only_critical_check.isEnabled()
        dialog.n1_prime_check.setChecked(True)
        assert not dialog.only_critical_check.isEnabled() and not dialog.n1_check.isChecked()
        dialog.n1_check.setChecked(True)
        assert dialog.only_critical_check.isEnabled() and "n1_only_critical" not in editor.settings_overrides()
        dialog.only_critical_check.setChecked(True)
        assert editor.settings_overrides()["n1_only_critical"] is True
        assert dialog.setting_value("n1_only_critical") is True
        dialog.restore_default_settings()
        assert not dialog.only_critical_check.isChecked()
        # The parallel time sweep is the user's choice too, available with n-1.
        assert not dialog.parallel_sweep_check.isChecked() and dialog.parallel_sweep_check.isEnabled()
        dialog.parallel_sweep_check.setChecked(True)
        assert editor.settings_overrides()["n1_parallel_sweep"] is True
        assert dialog.setting_value("n1_parallel_sweep") is True
        # (n-1)' and n-1 are ticked independently.
        dialog.n1_check.setChecked(False)
        assert dialog.n1_prime_check.isChecked() and editor.config["assessments"] == ["n-0", "(n-1)'"]
        assert not dialog.only_critical_check.isEnabled() and dialog.parallel_sweep_check.isEnabled()
        dialog.n0_check.setChecked(False)
        assert editor.config["assessments"] == ["(n-1)'"] and not dialog.n0_check.isChecked()
        dialog.n1_prime_check.setChecked(False)
        assert dialog.n0_check.isChecked() and editor.config["assessments"] == ["n-0"], "something is always ticked"
        assert not dialog.parallel_sweep_check.isEnabled()
        dialog.restore_default_settings()
        assert not dialog.parallel_sweep_check.isChecked()
    finally:
        dialog.window.deleteLater()
