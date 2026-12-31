"""The case manager window is really built: a missing text or widget would otherwise only show in PowerFactory."""
import os
from datetime import datetime

import pytest

from outage_assessment import config as oa_config
from outage_assessment.gui import dialog as gui_dialog
from outage_assessment.gui import editor as gui_editor
from outage_assessment.gui import qt as gui_qt
from outage_assessment.gui import tables as gui_tables
from outage_assessment.gui import texts as gui_texts
from outage_assessment.planning import case_config as planning_case_config
from outage_assessment.runtime import folders
from test_dashboard_export import write_exporter


@pytest.mark.parametrize("qt_available", [True, False])
def test_case_manager_waits_for_setup_only_when_qt_is_missing(monkeypatch, qt_available):
    binding = ("PyQt6", object(), object(), object())
    available = qt_available
    waits = []

    def wait_for_qt():
        nonlocal available
        available = True
        waits.append(True)

    monkeypatch.setattr(gui_qt, "find_qt", lambda: binding if available else None)
    monkeypatch.setattr(gui_qt.environment, "wait_for_qt", wait_for_qt)

    assert gui_qt.load_qt() == binding
    assert len(waits) == int(not qt_available)


def test_the_method_window_draws_every_method_and_opens_on_the_chosen_one(tmp_path, monkeypatch):
    pytest.importorskip("PyQt6")
    monkeypatch.setitem(os.environ, "QT_QPA_PLATFORM", "offscreen")
    qt = gui_qt.qt_toolkit()
    gui_qt.qt_application(qt)
    editor = gui_editor.CaseEditor([], planning_case_config.empty_case_config("Test project"), (0.0, 3600.0), "", None, [],
                           gui_texts.CONTINGENCIES_NOT_READ, (), (), ())
    dialog = gui_dialog.CaseManagerDialog(qt, editor, str(tmp_path / "cases.json"), "")
    try:
        dialog.build()
        dialog.setting_inputs["n1_method"].setCurrentText(dict(oa_config.N1_METHOD_CHOICES)[oa_config.N1_METHOD_E])
        dialog.explain_methods()
        tabs = dialog.method_window.findChild(qt.QtWidgets.QTabWidget)
        assert [method[0] for method in gui_texts.N1_METHODS] == ["full", "P", "T", "E"] and tabs.count() == 4
        assert tabs.currentIndex() == 3
        for number in range(tabs.count()):
            tabs.setCurrentIndex(number)
            drawing = tabs.widget(number).findChild(qt.QtWidgets.QScrollArea).widget()
            assert not drawing.grab().isNull() and drawing.height() > 500
        dialog.method_window.close()
    finally:
        dialog.window.close()


def test_the_network_variations_are_shown_in_their_folders(tmp_path, monkeypatch):
    pytest.importorskip("PyQt6")
    monkeypatch.setitem(os.environ, "QT_QPA_PLATFORM", "offscreen")
    qt = gui_qt.qt_toolkit()
    gui_qt.qt_application(qt)
    variations = [{"key": name, "name": name, "folders": path, "folder": "/".join(path), "active": name != "Old"}
                  for path, name in (([], "Direct"), (["Extension"], "Old"), (["Extension", "2027/28"], "New line"))]
    editor = gui_editor.CaseEditor([], planning_case_config.empty_case_config("Test project"), (0.0, 3600.0), "", None, [],
                           gui_texts.CONTINGENCIES_NOT_READ, (), (), (), variations)
    dialog = gui_dialog.CaseManagerDialog(qt, editor, str(tmp_path / "cases.json"), "")

    def shown(parent):
        return {parent.child(number).text(0): shown(parent.child(number)) for number in range(parent.childCount())}
    try:
        dialog.build()
        assert shown(dialog.variation_tree.invisibleRootItem()) == {
            "Direct": {}, "Extension": {"Old (not active in the study case)": {}, "2027/28": {"New line": {}}}}
    finally:
        dialog.window.close()


def test_the_variations_have_a_time_axis_and_folder_ticks_beside_the_tree(tmp_path, monkeypatch):
    pytest.importorskip("PyQt6")
    monkeypatch.setitem(os.environ, "QT_QPA_PLATFORM", "offscreen")
    qt = gui_qt.qt_toolkit()
    gui_qt.qt_application(qt)
    day = 86400.0
    start = 20454 * day
    variations = [{"key": name, "name": name, "folders": ["North/West"], "folder": "North/West", "active": name != "Old"}
                  for name in ("Early", "Late", "Old")]
    stages = [{"name": "S", "time": moment, "variation": name, "variation_key": name, "active": name != "Old"}
              for name, moment in (("Early", start + day), ("Late", start + 900 * day), ("Old", 0.0))]
    editor = gui_editor.CaseEditor([], planning_case_config.empty_case_config("Test project"), (0.0, 3600.0), "", None, [],
                           gui_texts.CONTINGENCIES_NOT_READ, (), (), stages, variations)
    monkeypatch.setattr(editor, "outage_windows", lambda: [(start, start + 10 * day)])
    dialog = gui_dialog.CaseManagerDialog(qt, editor, str(tmp_path / "cases.json"), "")
    on, off, part = (qt.enum("CheckState." + name) for name in ("Checked", "Unchecked", "PartiallyChecked"))
    try:
        dialog.build()
        tree = dialog.variation_tree
        assert start - day < tree.first < start and start + 10 * day < tree.last < start + 11 * day
        dialog.variation_ranges[1].click()
        assert tree.last > start + 900 * day and tree.first > start - 100 * day, "a stage of 1970 does not stretch the axis"
        assert not tree.grab().isNull()
        folder = tree.topLevelItem(0)
        assert folder.checkState(0) == on, "a variation that is not active takes the box from no folder"
        folder.child(0).setCheckState(0, off)
        assert folder.checkState(0) == part and editor.ignored_variations() == {"Early"}
        folder.setCheckState(0, off)
        assert editor.ignored_variations() == {"Early", "Late"}
        folder.setCheckState(0, on)
        assert editor.ignored_variations() == set() and folder.child(1).checkState(0) == on
    finally:
        dialog.window.close()


@pytest.mark.parametrize("days, first_label", [(10, "2026-01-0"), (400, "2026-01"), (9000, "20")])
def test_the_axis_names_few_round_dates_inside_its_range(days, first_label):
    first = datetime(2026, 1, 1, 0, 0).timestamp()
    ticks = gui_tables.axis_ticks(first, first + days * 86400.0, 7)
    assert 2 <= len(ticks) <= 7 and ticks[0][1].startswith(first_label)
    assert all(first <= moment <= first + days * 86400.0 for moment, _ in ticks)
    assert [moment for moment, _ in ticks] == sorted({moment for moment, _ in ticks})


def test_the_variations_open_in_a_window_whose_time_axis_can_be_scaled_and_moved(tmp_path, monkeypatch):
    pytest.importorskip("PyQt6")
    monkeypatch.setitem(os.environ, "QT_QPA_PLATFORM", "offscreen")
    qt = gui_qt.qt_toolkit()
    gui_qt.qt_application(qt)
    day, start = 86400.0, 20454 * 86400.0
    variations = [{"key": name, "name": name, "folders": ["F"], "folder": "F", "active": True} for name in ("A", "B")]
    stages = [{"name": "Stage " + name, "time": start + day, "variation": name, "variation_key": name, "active": True}
              for name in ("A", "B")]
    editor = gui_editor.CaseEditor([], planning_case_config.empty_case_config("Test project"), (0.0, 3600.0), "", None, [],
                           gui_texts.CONTINGENCIES_NOT_READ, (), (), stages, variations)
    monkeypatch.setattr(editor, "outage_windows", lambda: [(start, start + 100 * day)])
    dialog = gui_dialog.CaseManagerDialog(qt, editor, str(tmp_path / "cases.json"), "")
    on, off = qt.enum("CheckState.Checked"), qt.enum("CheckState.Unchecked")
    try:
        dialog.build()
        dialog.open_variations()
        page, tree = dialog.variation_trees
        assert not tree.grab().isNull() and tree.stage_names
        first, last = tree.whole
        kept = start + 20 * day
        share = (kept - tree.first) / (tree.last - tree.first)
        tree.zoom_time(0.5, kept)
        assert tree.last - tree.first == pytest.approx((last - first) / 2)
        assert (kept - tree.first) / (tree.last - tree.first) == pytest.approx(share), "what is under the mouse stays there"
        assert page.last - page.first == pytest.approx(last - first), "the page keeps its own axis"
        bar = dialog.variation_window.findChild(qt.QtWidgets.QScrollBar, "", qt.enum("FindChildOption.FindDirectChildrenOnly"))
        bar.setValue(bar.maximum())
        assert tree.last == pytest.approx(last, abs=day)
        for _ in range(60):
            tree.zoom_time(0.5)
        assert tree.last - tree.first == pytest.approx(tree.SHORTEST)
        tree.zoom_time(1e9)
        assert (tree.first, tree.last) == (first, last)
        tree.topLevelItem(0).child(1).setCheckState(0, off)
        assert editor.ignored_variations() == {"B"} and page.topLevelItem(0).child(1).checkState(0) == off
        page.topLevelItem(0).setCheckState(0, on)
        assert editor.ignored_variations() == set() and tree.topLevelItem(0).child(1).checkState(0) == on
        dialog.open_variations()
        assert len(dialog.variation_trees) == 2, "a second click shows the same window"
        dialog.variation_window.close()
        assert dialog.variation_trees == [page] and dialog.variation_window is None
    finally:
        dialog.window.close()


def test_the_contingencies_are_counted_only_on_request(tmp_path, monkeypatch):
    pytest.importorskip("PyQt6")
    monkeypatch.setitem(os.environ, "QT_QPA_PLATFORM", "offscreen")
    qt = gui_qt.qt_toolkit()
    gui_qt.qt_application(qt)
    read = []

    def contingencies():
        read.append(1)
        return {"command": "x", "defined": True, "contingencies": [
            {"name": "L1", "number": None, "analysed": True, "elements": ["L1"], "element_items": [], "grids": ["G"]}]}
    config = dict(planning_case_config.empty_case_config("Test project"), assessments=["n-0", "n-1"])
    editor = gui_editor.CaseEditor([], config, (0.0, 3600.0), "", None, [("G", True)], contingencies, (), (), ())
    dialog = gui_dialog.CaseManagerDialog(qt, editor, str(tmp_path / "cases.json"), "")
    try:
        dialog.build()
        assert not read and "counted when the run starts" in dialog.contingency_note.text()
        dialog.count_button.click()
        assert read == [1] and dialog.contingency_note.text().startswith("1 contingencies in scope")
        assert dialog.count_button.isHidden()
    finally:
        dialog.window.close()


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
        # The DC time series runs no contingency analysis: its options are switched off.
        dialog.n1_prime_check.setChecked(True)
        dialog.setting_inputs["n1_method"].setCurrentText(dict(oa_config.N1_METHOD_CHOICES)[oa_config.N1_METHOD_SERIES])
        assert dialog.apply_settings(quiet=True)
        assert not dialog.parallel_sweep_check.isEnabled() and not dialog.only_critical_check.isEnabled()
        dialog.restore_default_settings()
        dialog.n1_prime_check.setChecked(False)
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


@pytest.fixture
def window(tmp_path, monkeypatch):
    """The real window with three made-up planned outages and two cases; messages are collected, not shown."""
    pytest.importorskip("PyQt6")
    monkeypatch.setitem(os.environ, "QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setattr(gui_dialog, "guide_seen", lambda: True)
    qt = gui_qt.qt_toolkit()
    gui_qt.qt_application(qt)
    records = [{"key": "P\\{}.IntPlannedout".format(name), "id": name, "name": name, "window": (start, start + 7200.0),
                "component_keys": [name], "equipment_name": name, "start_time": "2026-11-09 0{}:00".format(number),
                "end_time": "2026-11-09 0{}:00".format(number + 2), "priority": 1, "originally_ignored": False,
                "status": oa_config.OUTAGE_CONSIDERED}
               for number, (name, start) in enumerate((("T1", 1e9), ("T2", 1e9 + 3600), ("T3", 1e9 + 90000)))]
    config = planning_case_config.empty_case_config("Test project")
    config["cases"] = [{"id": "C1", "name": "First", "outages": [records[0]["key"]]},
                       {"id": "C2", "name": "Second", "outages": [records[1]["key"], records[0]["key"]]}]
    editor = gui_editor.CaseEditor(records, config, (1e9, 1e9 + 1e5), "", None, [("North", True), ("South", True)],
                                   gui_texts.CONTINGENCIES_NOT_READ, ("261220-101400",), (), ())
    dialog = gui_dialog.CaseManagerDialog(qt, editor, str(tmp_path / "cases.json"), "")
    dialog.messages, dialog.errors = [], []
    dialog.info = lambda title, text, parent=None: dialog.messages.append((title, text))
    dialog.error = lambda title, text, parent=None: dialog.messages.append((title, text))
    dialog.report_error = lambda kind, value, _trace: dialog.errors.append(value)
    dialog.ask = lambda title, text: True
    dialog.build()
    yield dialog
    dialog.window.deleteLater()
    assert not dialog.errors


def step_text(dialog, page):
    return dialog.steps[page][3].text()


def keys(dialog):
    return [key for key, _ in dialog.outage_table.rows]


def test_every_setting_has_exactly_one_input_or_grid_filter(window):
    from outage_assessment.settings import SETTINGS
    assert sorted(list(window.setting_inputs) + list(window.grid_lists)) == sorted(item["key"] for item in SETTINGS)


def test_the_steps_open_in_any_order_and_say_how_they_stand(window):
    assert window.pages.currentIndex() == 0 and not window.back_button.isEnabled()
    window.next_button.click()
    assert window.pages.currentIndex() == 1 and window.steps[1][0].isChecked()
    window.steps[3][0].click()
    assert window.pages.currentIndex() == 3 and not window.next_button.isEnabled()
    window.back_button.click()
    assert window.pages.currentIndex() == 2
    assert step_text(window, 0) == "2 of 2 ready" and step_text(window, 1) == "n-0/(n-0)'"
    window.n1_prime_check.setChecked(True)
    assert step_text(window, 1) == "n-0/(n-0)' + (n-1)'"
    window.toggle_case_enabled("C2")
    window.new_case()
    assert step_text(window, 0) == "1 of 3 ready" and step_text(window, 3) == "1 problem"


def test_one_list_shows_all_outages_those_of_the_case_and_the_fixed_ones(window):
    names = [record["key"] for record in window.editor.records]
    assert keys(window) == names and window.filter_buttons[1].text() == "In this case  1"
    window.filter_buttons[1].click()
    assert keys(window) == names[:1]
    window.filter_buttons[0].click()
    window.outage_table.select(names)
    window.add_selected()
    assert window.editor.case("C1")["outages"] == names and not window.messages, "one already in the case is no problem"
    window.outage_table.select(names[2:])
    window.remove_selected()
    window.toggle_fixed()
    assert window.editor.config["background"] == names[2:]
    window.filter_buttons[2].click()
    assert keys(window) == names[2:]
    window.outage_table.select(names[2:])
    assert window.fix_button.text() == "No longer fixed" and not window.add_button.isEnabled()
    window.fix_button.click()
    assert window.editor.config["background"] == [] and keys(window) == []


def test_a_valid_entry_takes_effect_and_an_invalid_one_stops_the_start(window):
    field = window.setting_inputs["line_limit"]
    field.setText("90")
    field.editingFinished.emit()
    assert window.editor.settings_overrides()["line_limit"] == 90.0
    assert not window.setting_marks["line_limit"].isHidden() and step_text(window, 2) == "1 changed setting"
    window.setting_inputs["loading_change_tolerance"].setText("many")
    window.start()
    assert window.outcome is None and window.pages.currentIndex() == window.PAGE_ADVANCED
    assert window.messages and step_text(window, 4) == "1 invalid entry"
    window.setting_inputs["loading_change_tolerance"].setText("0.2")
    window.start()
    assert window.outcome["settings"] == {"line_limit": 90.0, "loading_change_tolerance": 0.2}


def test_minimum_and_maximum_that_only_fit_together_are_taken_together(window):
    low, high = window.setting_inputs["voltage_min_pu"], window.setting_inputs["voltage_max_pu"]
    low.setText("1.15")
    low.editingFinished.emit()
    assert window.invalid_settings() and not window.editor.settings_overrides()
    high.setText("1.2")
    high.editingFinished.emit()
    assert not window.invalid_settings()
    assert window.editor.settings_overrides() == {"voltage_min_pu": 1.15, "voltage_max_pu": 1.2}


def test_the_grid_filters_open_for_a_selection_and_return_to_every_grid(window):
    everything, chosen = window.grid_modes["monitoring_grids"]
    chosen.click()
    assert not window.grid_bodies["monitoring_grids"].isHidden() and chosen.isChecked()
    window.select_grids("monitoring_grids", True)
    assert window.editor.selected_grids("monitoring_grids") == ("North", "South")
    window.select_grids("monitoring_grids", False)
    assert chosen.isChecked() and window.editor.selected_grids("monitoring_grids") == ()
    everything.click()
    assert window.grid_bodies["monitoring_grids"].isHidden()
    window.grid_modes["contingency_grids"][1].click()
    assert window.grid_bodies["contingency_grids"].isHidden(), "no contingency analysis is ticked"
    window.n1_check.setChecked(True)
    window.grid_modes["contingency_grids"][1].click()
    assert not window.grid_bodies["contingency_grids"].isHidden()
    assert window.editor.settings_overrides() == {}, "an empty selection is every grid, not a changed setting"
    window.select_grids("contingency_grids", True)
    assert window.editor.selected_grids("contingency_grids") == ("North", "South")
    window.grid_modes["contingency_grids"][0].click()
    assert window.editor.selected_grids("contingency_grids") is None


def test_the_check_names_what_runs_and_change_leads_to_the_step(window):
    captions = [row[0].text() for row in window.summary_rows]
    assert "QDS runs" in captions and "Method" not in captions
    window.n1_check.setChecked(True)
    window.results_box.setCurrentIndex(1)
    shown = {row[0].text(): row[1].text() for row in window.summary_rows if not row[0].isHidden()}
    assert "QDS runs" not in shown and shown["Method"] == "DC screening" and "Nothing is calculated" in shown["Results"]
    window.show_page(window.PAGE_START)
    next(row for row in window.summary_rows if row[0].text() == "Assessed equipment")[2].click()
    assert window.pages.currentIndex() == window.PAGE_REPORT


def test_saving_and_loading_bring_every_step_back(window):
    assert window.saved_label.text() == "Not saved yet"
    window.n1_check.setChecked(True)
    window.log_box.setCurrentIndex(1)
    window.save()
    assert window.saved_label.text() == "Saved configuration, revision 1"
    level = window.editor.log_level()
    window.n1_check.setChecked(False)
    window.log_box.setCurrentIndex(0)
    assert window.saved_label.text().endswith("unsaved changes")
    window.load_saved()
    assert window.n1_check.isChecked() and window.editor.log_level() == level and window.log_box.currentIndex() == 1
    assert window.saved_label.text() == "Saved configuration, revision 1"


def test_the_html_report_is_on_by_default_and_a_saved_opt_out_is_respected(window):
    assert window.html_check.isChecked() and window.html_open_check.isEnabled()
    assert not window.html_open_check.isChecked()
    assert not window.dashboard_check.isChecked() and window.editor.request()["dashboard_export"] is False
    assert window.editor.request()["html_report"] is True
    window.editor.config.pop("html_report")  # Old configurations may have no preference.
    window.fill_html_report()
    assert window.html_check.isChecked() and window.editor.request()["html_report"] is True
    window.html_open_check.setChecked(True)
    request = window.editor.request()
    assert (request["html_report"], request["html_open"]) == (True, True)
    shown = {row[0].text(): row[1].text() for row in window.summary_rows if not row[0].isHidden()}
    assert shown["Report"] == "PowerFactory report (PDF) and interactive HTML report in {}, opened when finished".format(
        folders.desktop_folder())
    window.html_check.setChecked(False)
    assert not window.html_open_check.isEnabled() and window.editor.request()["html_report"] is False
    window.save()
    window.html_check.setChecked(True)
    assert window.saved_label.text().endswith("unsaved changes")
    window.load_saved()
    assert not window.html_check.isChecked() and not window.html_open_check.isEnabled()


def test_the_database_of_the_dashboard_is_chosen_and_explained(window, tmp_path, monkeypatch):
    write_exporter(tmp_path, "pass", runs=["261225-101500"])
    field, note = window.dashboard_database_input, window.dashboard_note
    assert not field.isEnabled() and not note.text()
    window.dashboard_folder_input.setText(str(tmp_path / "gone"))
    window.apply_dashboard_places()
    window.dashboard_check.setChecked(True)
    assert field.isEnabled() and field.property("invalid") and "was not found" in note.text()
    assert ("dashboard", "Warning: " + note.text()) in window.editor.problem_rows()

    window.dashboard_folder_input.setText(str(tmp_path))
    window.apply_dashboard_places()
    assert not field.property("invalid") and note.text().startswith("New database")
    assert field.placeholderText() == str(tmp_path / "results.sqlite3")
    assert "export to the dashboard ({})".format(tmp_path / "results.sqlite3") in window.editor.report_text()

    chosen = tmp_path / "winter.sqlite3"
    chosen.write_text("")
    dialog = window.qt.QtWidgets.QFileDialog
    monkeypatch.setattr(dialog, "getSaveFileName", lambda *_values, **_options: (str(chosen), ""))
    window.browse_dashboard_database()
    assert note.text() == "Existing database, 1 study. This run is added as a new one."
    window.editor.kept_stamps = ["261225-101500"]
    window.editor.set_evaluate_stamp("261225-101500")
    window.show_dashboard()
    assert "already in it" in note.text()
    window.editor.set_evaluate_stamp(None)

    request = window.editor.request()
    assert (request["dashboard_export"], request["dashboard_folder"], request["dashboard_database"]) == (
        True, str(tmp_path), str(chosen))
    window.save()
    field.setText("")
    window.apply_dashboard_places()
    assert window.saved_label.text().endswith("unsaved changes")
    window.load_saved()
    assert field.text() == str(chosen) and note.text().startswith("Existing database")
    window.dashboard_check.setChecked(False)
    assert not note.text() and not field.isEnabled()


def test_the_study_name_and_the_folder_of_the_html_report_come_back_with_the_configuration(window, tmp_path, monkeypatch):
    root = tmp_path / "Outage-Assessments"
    root.mkdir()
    monkeypatch.setattr(folders, "REPORTS_FOLDER", str(root))
    assert window.html_folder_input.isEnabled() and window.html_folder_button.isEnabled()
    window.study_input.setText("  Winter   2027 ")
    window.study_input.editingFinished.emit()
    default_folder = str(root / "Winter_2027")
    assert window.html_folder_input.placeholderText() == default_folder
    browsed = []
    monkeypatch.setattr(window.qt.QtWidgets.QFileDialog, "getExistingDirectory", lambda _parent, _title, path: browsed.append(path) or "")
    window.browse_html_folder()
    assert browsed == [str(root)], "the default study folder is created on the first write"
    window.html_folder_input.setText(str(tmp_path / "missing"))
    window.html_folder_input.editingFinished.emit()
    assert window.html_folder_input.property("invalid") and default_folder in window.html_folder_note.text()
    window.html_folder_input.setText(str(tmp_path))
    window.html_folder_input.editingFinished.emit()
    assert not window.html_folder_input.property("invalid")
    assert window.html_folder_note.text() == "Saved as Winter 2027_<date-time>.html"
    request = window.editor.request()
    assert (request["study_name"], request["html_folder"]) == ("Winter 2027", str(tmp_path))
    shown = {row[0].text(): row[1].text() for row in window.summary_rows if not row[0].isHidden()}
    assert "Winter 2027" in shown["Study"] and str(tmp_path) in shown["Report"]
    window.save()
    window.study_input.setText("Other")
    window.study_input.editingFinished.emit()
    window.load_saved()
    assert window.study_input.text() == "Winter 2027" and window.html_folder_input.text() == str(tmp_path)


def test_every_step_of_the_tour_finds_what_it_explains(window):
    for step in gui_texts.GUIDE_STEPS:
        assert step[0] is None or window.guide_target(step) is not None
        assert window.pages.currentIndex() == step[1]


def test_the_window_can_be_zoomed(window):
    for percent in (200, 75, 100):
        window.set_zoom(percent)
        window.qt.QtWidgets.QApplication.processEvents()
    assert window.zoom == 1.0


def test_a_value_keeps_every_digit_when_another_setting_is_changed(window):
    window.setting_inputs["voltage_min_pu"].setText("0.9512345")
    assert window.apply_settings(quiet=True)
    window.setting_inputs["line_limit"].setText("110")
    assert window.apply_settings(quiet=True)
    assert window.editor.settings_overrides() == {"voltage_min_pu": 0.9512345, "line_limit": 110.0}


def test_the_check_names_no_simulation_without_n0(window):
    window.n1_check.setChecked(True)
    window.n0_check.setChecked(False)
    assert "separate QDS run" not in window.case_preview.toPlainText()
    assert "QDS runs" not in [row[0].text() for row in window.summary_rows if not row[0].isHidden()]


def test_the_window_says_why_the_saved_cases_are_missing_and_keeps_the_damaged_file(window, tmp_path):
    path = tmp_path / "cases.json"
    path.write_text("{ not json", encoding="utf-8")
    window.damage = "The saved case configuration {} cannot be read: no JSON".format(path)
    window.welcome()
    (_title, text), = window.messages
    assert str(path) in text and "no JSON" in text
    window.load_saved()
    assert path.read_text(encoding="utf-8") == "{ not json", "neither opening nor loading changes the file"
    window.save()
    copy, = tmp_path.glob("cases.json.damaged-*")
    assert copy.read_text(encoding="utf-8") == "{ not json" and str(copy) in window.messages[-1][1]
    assert planning_case_config.load_case_config(str(path))["revision"] == 1


def test_the_check_box_of_a_selected_row_ticks_every_selected_outage(window):
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    window.window.resize(1500, 950)
    window.window.show()
    window.qt.QtWidgets.QApplication.processEvents()
    table, names = window.outage_table, [record["key"] for record in window.editor.records]

    def click(row, column, modifier=Qt.KeyboardModifier.NoModifier):
        point = table.view.visualRect(table.model.index(row, column)).center()
        QTest.mouseClick(table.view.viewport(), Qt.MouseButton.LeftButton, modifier, point, 500)

    click(0, 1)
    click(2, 1, Qt.KeyboardModifier.ShiftModifier)
    assert list(table.selection()) == names and window.add_button.text() == "Add 2 to case"
    click(2, 0)
    assert window.editor.case("C1")["outages"] == names and list(table.selection()) == names and not window.messages
    assert window.remove_button.text() == "Remove 3 from case"
    click(1, 0)
    assert window.editor.case("C1")["outages"] == [] and list(table.selection()) == names
    click(1, 0, Qt.KeyboardModifier.ControlModifier)
    assert list(table.selection()) == [names[0], names[2]] and window.editor.case("C1")["outages"] == []
    click(1, 0)
    assert window.editor.case("C1")["outages"] == [names[1]], "a box outside the selection stands for its row alone"
