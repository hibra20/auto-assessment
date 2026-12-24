"""The case manager window is really built: a missing text or widget would otherwise only show in PowerFactory."""
import importlib.util
import os

import pytest

from _paths import delivered

SPEC = importlib.util.spec_from_file_location("outage_assessment_gui", delivered("main_qt.py"))
gl = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gl)


def test_the_window_is_built_and_the_voltage_check_box_follows_the_setting(tmp_path, monkeypatch):
    pytest.importorskip("PyQt6")
    monkeypatch.setitem(os.environ, "QT_QPA_PLATFORM", "offscreen")
    qt = gl.qt_toolkit()
    gl.qt_application(qt)
    editor = gl.CaseEditor([], gl.empty_case_config("Test project"), (0.0, 3600.0), "", None, [],
                           gl.CONTINGENCIES_NOT_READ, (), (), ())
    dialog = gl.CaseManagerDialog(qt, editor, str(tmp_path / "cases.json"), "")
    try:
        dialog.build()
        assert dialog.voltage_check.isChecked()
        dialog.voltage_check.setChecked(False)
        assert editor.settings_overrides()["assess_voltage"] is False
        assert dialog.setting_value("assess_voltage") is False
        dialog.restore_default_settings()
        assert dialog.voltage_check.isChecked() and "assess_voltage" not in editor.settings_overrides()
        full = dict(gl.N1_METHOD_CHOICES)[gl.N1_METHOD_FULL]
        dialog.setting_inputs["n1_method"].setCurrentText(full)
        assert dialog.apply_settings(quiet=True) and dialog.method_box.currentText() == full
        dialog.restore_default_settings()
        assert dialog.method_box.currentText() == dict(gl.N1_METHOD_CHOICES)[gl.N1_METHOD_P]
    finally:
        dialog.window.deleteLater()
