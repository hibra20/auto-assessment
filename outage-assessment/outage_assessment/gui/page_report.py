"""Step 3 of the case manager: the limits of the evaluation and what the report contains."""

from __future__ import annotations

from .texts import HELP_TEXTS, SETTING_HELP, setting_help


class ReportPage:
    """Everything here acts on the evaluation only; the load flows stay the same."""

    LIMIT_ROWS = (('Loading', ('line_limit', 'transformer_limit', 'line_warning', 'transformer_warning')),
                  ("Loading after a contingency", ('n1_limit_mode', 'n1_limit_global')),
                  ('Voltage', ('assess_voltage', 'voltage_min_pu', 'voltage_max_pu')))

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
        card.addWidget(self.label('One file for the browser, written by a program beside PowerFactory and saved in '
                                  'OutageAssessment/reports of your user folder.', 'hint', wrap=True))
        card.addWidget(self.html_open_check)
        self.fill_html_report()
        for check in (self.html_check, self.html_open_check):
            check.toggled.connect(lambda *_args: self.safe(self.apply_html_report)())
        side.addWidget(output)
        side.addStretch(1)
        columns.addLayout(side, 2)
        layout.addLayout(columns, 1)
        self.guide_parts.update(limits=limits, grids=grids)

    def fill_html_report(self):
        write, open_it = self.editor.html_report()
        for check, value in ((self.html_check, write), (self.html_open_check, open_it)):
            check.blockSignals(True)
            check.setChecked(value)
            check.blockSignals(False)
        self.html_open_check.setEnabled(write)

    def apply_html_report(self):
        self.editor.set_html_report(self.html_check.isChecked(), self.html_open_check.isChecked())
        self.html_open_check.setEnabled(self.html_check.isChecked())
        self.refresh_overview()
