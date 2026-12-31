"""Step 3 of the case manager: the limits of the evaluation and what the report contains."""

from __future__ import annotations

import os
from pathlib import Path

from ..runtime.dashboard import nearest_folder
from ..runtime.folders import desktop_folder
from .texts import HELP_TEXTS, SETTING_HELP, setting_help


class ReportPage:
    """Everything here acts on the evaluation only; the load flows stay the same."""

    LIMIT_ROWS = (('Loading', ('line_limit', 'transformer_limit', 'line_warning', 'transformer_warning')),
                  ("Loading after a contingency", ('n1_limit_mode', 'n1_limit_global')),
                  ('Voltage', ('assess_voltage', 'voltage_min_pu', 'voltage_max_pu', 'voltage_warning_margin')))

    def _build_report_page(self, page):
        widgets = self.qt.QtWidgets
        layout = self.page_body(page)
        columns = widgets.QHBoxLayout()
        columns.setSpacing(12)
        limits, card = self.card()
        self.card_title(card, 'Limits', SETTING_HELP['limits'])
        card.addWidget(self.label('Decide when a result counts as a violation. Ratings and the network model stay unchanged.',
                                  'hint', wrap=True))
        for title, keys in self.LIMIT_ROWS:
            card.addSpacing(4)
            card.addWidget(self.label(title, 'sectionTitle'))
            grid = self.form(card)
            for row, key in enumerate(keys):
                self.setting_row(grid, row, key, self.PAGE_REPORT)
        self.voltage_check = self.setting_inputs['assess_voltage']
        card.addStretch(1)
        columns.addWidget(limits, 3)
        side = widgets.QVBoxLayout()
        side.setSpacing(12)
        grids, card = self.card()
        self.card_title(card, 'Equipment in the report', setting_help('monitoring_grids'))
        self.grid_filter(card, 'monitoring_grids', 'Selected grids')
        self.monitoring_note = self.label('', 'muted', wrap=True)
        card.addWidget(self.monitoring_note)
        side.addWidget(grids)
        output, card = self.card()
        self.card_title(card, 'Output', HELP_TEXTS['output'])
        card.addWidget(self.label('PowerFactory report (PDF)', 'sectionTitle'))
        card.addWidget(self.label(HELP_TEXTS['output'], 'hint', wrap=True))
        card.addSpacing(8)
        self.html_check = widgets.QCheckBox('Interactive HTML report')
        self.html_open_check = widgets.QCheckBox('Open when finished')
        self.tip(self.html_check, HELP_TEXTS['html_report'])
        card.addWidget(self.html_check)
        card.addWidget(self.label('One file for the browser, written by a program beside PowerFactory.', 'hint', wrap=True))
        card.addWidget(self.label('Save in folder', 'sectionTitle'))
        self.html_folder_input = widgets.QLineEdit()
        self.html_folder_input.editingFinished.connect(self.safe(self.apply_html_folder))
        self.html_folder_button = self.button('Browse...', self.browse_html_folder)
        for widget in (self.html_folder_input, self.html_folder_button):
            self.tip(widget, HELP_TEXTS['html_folder'])
        card.addLayout(self.row(self.html_folder_input, self.html_folder_button, stretch=False))
        self.html_folder_note = self.label('', 'hint', wrap=True)
        card.addWidget(self.html_folder_note)
        card.addWidget(self.html_open_check)
        card.addSpacing(8)
        card.addWidget(self.label('Database and dashboard', 'sectionTitle'))
        self._build_dashboard(card)
        self.fill_html_report()
        for check in (self.html_check, self.html_open_check):
            check.toggled.connect(lambda *_args: self.safe(self.apply_html_report)())
        side.addWidget(output)
        side.addStretch(1)
        columns.addLayout(side, 2)
        layout.addLayout(columns, 1)
        self.guide_parts.update(limits=limits, grids=grids)

    def _build_dashboard(self, card):
        widgets = self.qt.QtWidgets
        self.dashboard_check = widgets.QCheckBox('Export to dashboard')
        self.dashboard_folder_input, self.dashboard_database_input = widgets.QLineEdit(), widgets.QLineEdit()
        self.dashboard_note = self.label('', 'hint', wrap=True)
        self.dashboard_places = []
        if self.editor.for_dashboard():
            card.addWidget(self.label('This run was started from the dashboard: its results always go into the database of the '
                                      'dashboard, without a PowerFactory or HTML report.', 'hint', wrap=True))
            return
        self.tip(self.dashboard_check, HELP_TEXTS['dashboard'])
        card.addWidget(self.dashboard_check)
        card.addWidget(self.label('Stores the results in the database of the Grid Analysis dashboard.', 'hint', wrap=True))
        for title, field, browse, tip in (
                ('Database', self.dashboard_database_input, self.browse_dashboard_database, 'dashboard_database'),
                ('Folder of the dashboard', self.dashboard_folder_input, self.browse_dashboard_folder, 'dashboard_folder')):
            card.addWidget(self.label(title, 'sectionTitle'))
            button = self.button('Browse...', browse)
            for widget in (field, button):
                self.tip(widget, HELP_TEXTS[tip])
            field.editingFinished.connect(self.safe(self.apply_dashboard_places))
            card.addLayout(self.row(field, button, stretch=False))
            self.dashboard_places += [field, button]
            if field is self.dashboard_database_input:
                card.addWidget(self.dashboard_note)
        self.fill_dashboard(read=False)
        self.dashboard_check.toggled.connect(lambda *_args: self.safe(self.apply_dashboard_export)())

    def fill_html_report(self):
        write, open_it = self.editor.html_report()
        for check, value in ((self.html_check, write), (self.html_open_check, open_it)):
            check.blockSignals(True)
            check.setChecked(value)
            check.blockSignals(False)
        self.html_folder_input.setText(self.editor.html_folder())
        self.show_html_folder()

    def show_html_folder(self):
        """What belongs to the HTML report can be used only with its tick; a folder that cannot be used is red."""
        write, _open_it = self.editor.html_report()
        text, wrong = self.editor.html_folder_note()
        self.html_folder_input.setPlaceholderText(self.editor.default_html_folder())
        for widget in (self.html_folder_input, self.html_folder_button, self.html_folder_note, self.html_open_check):
            widget.setEnabled(write)
        self.html_folder_note.setText(text)
        self.set_property(self.html_folder_input, 'invalid', write and wrong)

    def apply_html_folder(self):
        if self.html_folder_input.text().strip() != self.editor.html_folder():
            self.editor.set_html_folder(self.html_folder_input.text())
            self.html_folder_input.setText(self.editor.html_folder())
            self.show_html_folder()
            self.refresh_overview()

    def browse_html_folder(self):
        requested = self.editor.html_folder()
        target = Path(requested if os.path.isabs(requested) else self.editor.default_html_folder())
        start = next((str(folder) for folder in (target, *target.parents) if folder.is_absolute() and os.path.isdir(folder)), None)
        chosen = self.qt.QtWidgets.QFileDialog.getExistingDirectory(
            self.window, 'Folder of the HTML report', start or desktop_folder())
        if chosen:
            self.html_folder_input.setText(os.path.normpath(chosen))
            self.apply_html_folder()

    def fill_dashboard(self, read=True):
        """Show the choices of the configuration. The database is read later while the window is still opening."""
        self.dashboard_check.blockSignals(True)
        self.dashboard_check.setChecked(self.editor.dashboard_export())
        self.dashboard_check.blockSignals(False)
        self.dashboard_folder_input.setText(self.editor.dashboard_folder())
        self.dashboard_folder_input.setPlaceholderText(self.editor.default_dashboard_folder())
        self.dashboard_database_input.setText(self.editor.dashboard_database())
        self.show_dashboard(read)

    def show_dashboard(self, read=True):
        """Where the results go and whether the file is new; the database is looked at only with the tick."""
        export = self.editor.dashboard_export()
        for widget in self.dashboard_places:
            widget.setEnabled(export)
        database, text, wrong = self.editor.check_dashboard() if read else ('', '', False)
        self.dashboard_database_input.setPlaceholderText(
            database if database and not self.editor.dashboard_database() else 'the database of the dashboard')
        self.dashboard_note.setText(text)
        self.dashboard_note.setVisible(bool(text))
        self.set_property(self.dashboard_database_input, 'invalid', wrong)

    def read_dashboard(self):
        self.show_dashboard()
        self.refresh_overview()

    def apply_dashboard_export(self):
        self.editor.set_dashboard_export(self.dashboard_check.isChecked())
        self.read_dashboard()

    def apply_dashboard_places(self):
        editor = self.editor
        if (self.dashboard_folder_input.text().strip(), self.dashboard_database_input.text().strip()) != (
                editor.dashboard_folder(), editor.dashboard_database()):
            editor.set_dashboard_folder(self.dashboard_folder_input.text())
            editor.set_dashboard_database(self.dashboard_database_input.text())
            self.dashboard_folder_input.setText(editor.dashboard_folder())
            self.dashboard_database_input.setText(editor.dashboard_database())
            self.read_dashboard()

    def browse_dashboard_folder(self):
        start = self.editor.dashboard_folder() or self.editor.default_dashboard_folder()
        chosen = self.qt.QtWidgets.QFileDialog.getExistingDirectory(
            self.window, 'Folder of the dashboard', start if os.path.isdir(start) else os.path.expanduser('~'))
        if chosen:
            self.dashboard_folder_input.setText(os.path.normpath(chosen))
            self.apply_dashboard_places()

    def browse_dashboard_database(self):
        """An existing database or the name of a new one. Nothing is overwritten, so the dialog does not ask about it."""
        dialog = self.qt.QtWidgets.QFileDialog
        start = self.editor.dashboard_database() or self.editor.dashboard_target[0]
        chosen, _filter = dialog.getSaveFileName(
            self.window, 'Database: choose an existing file or enter a new name',
            start if start and nearest_folder(start) else os.path.expanduser('~'),
            'Databases (*.sqlite3 *.sqlite *.db *.db3);;All files (*)',
            options=self.qt.enum('Option.DontConfirmOverwrite', dialog))
        if chosen:
            self.dashboard_database_input.setText(os.path.normpath(chosen))
            self.apply_dashboard_places()

    def apply_html_report(self):
        self.editor.set_html_report(self.html_check.isChecked(), self.html_open_check.isChecked())
        self.show_html_folder()
        self.refresh_overview()
