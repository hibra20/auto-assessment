"""Step 2 of the case manager: what is calculated, how the contingencies are, and which results are used."""

from __future__ import annotations

from ..config import N1_PRIME, N1_REFERENCE
from .texts import (
    ASSESSMENT_CHOICES, FLOW_KINDS, FLOW_LEGEND, HELP_TEXTS, N1_METHODS, N1_METHODS_NOTE, N1_NOTE, SETTING_HELP,
    setting_help)
from .theme import Theme


class CalculationPage:
    """Three assessments to tick; the contingency options are only active when a contingency analysis is ticked."""

    def _build_calculation_page(self, page):
        widgets = self.qt.QtWidgets
        layout = self.page_body(page)
        choices, card = self.card()
        self.card_title(card, 'What should be calculated?')
        row = widgets.QHBoxLayout()
        row.setSpacing(12)
        checks = []
        for name, text, help_key in ASSESSMENT_CHOICES:
            frame = widgets.QFrame()
            frame.setObjectName('choice')
            column = widgets.QVBoxLayout(frame)
            column.setContentsMargins(14, 10, 14, 12)
            column.setSpacing(4)
            check = widgets.QCheckBox(name)
            check.setObjectName('choiceTitle')
            check.toggled.connect(lambda *_args: self.safe(self.apply_assessments)())
            self.tip(frame, HELP_TEXTS[help_key])
            column.addWidget(check)
            column.addWidget(self.label(text, 'hint', wrap=True))
            column.addStretch(1)
            # The whole card is the target, not only its box.
            frame.mouseReleaseEvent = lambda _event, check=check: check.toggle()
            row.addWidget(frame, 1)
            checks.append((check, frame))
        self.choice_frames = checks
        self.n0_check, self.n1_check, self.n1_prime_check = (check for check, _ in checks)
        self.fill_assessments()
        card.addLayout(row)
        layout.addWidget(choices)
        columns = widgets.QHBoxLayout()
        columns.setSpacing(12)
        contingency, results = self._build_contingency(), self._build_results()
        columns.addWidget(contingency, 3)
        columns.addWidget(results, 2)
        layout.addLayout(columns, 1)
        self.guide_parts.update(assessments=choices, contingency=contingency, results=results)

    def _build_contingency(self):
        widgets = self.qt.QtWidgets
        frame, card = self.card()
        self.card_title(card, 'Contingency analysis', N1_NOTE,
                        self.button('How the methods work', self.explain_methods, 'ghost'))
        self.contingency_hint = self.label('Available once n-1 or (n-1)\' is ticked.', 'hint', wrap=True)
        card.addWidget(self.contingency_hint)
        self.contingency_body = widgets.QWidget()
        body = widgets.QVBoxLayout(self.contingency_body)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(8)
        grid = self.form(body)
        for row, (key, caption) in enumerate((('n1_method', 'Method'), ('n1_only_critical', None),
                                              ('n1_parallel_sweep', None),
                                              ('n1_step_hours', "Time step without n-0/(n-0)'"))):
            self.setting_row(grid, row, key, self.PAGE_CALCULATION, caption)
        self.method_box = self.setting_inputs['n1_method']
        self.only_critical_check = self.setting_inputs['n1_only_critical']
        self.parallel_sweep_check = self.setting_inputs['n1_parallel_sweep']
        title = self.label('Contingencies from', 'sectionTitle')
        self.tip(title, setting_help('contingency_grids'))
        body.addSpacing(4)
        body.addWidget(title)
        self.grid_filter(body, 'contingency_grids', 'Selected grids')
        self.contingency_note = self.label('', 'muted', wrap=True)
        self.tip(self.contingency_note, SETTING_HELP['contingency_preview'])
        body.addWidget(self.contingency_note)
        card.addWidget(self.contingency_body)
        card.addStretch(1)
        return frame

    def _build_results(self):
        widgets = self.qt.QtWidgets
        frame, card = self.card()
        self.card_title(card, 'Time and results')
        grid = self.form(card)
        choices = self.editor.result_choices()
        caption = self.label('Results')
        self.results_box = widgets.QComboBox()
        self.results_box.addItems([label for label, _ in choices])
        self.results_box.setEnabled(len(choices) > 1)
        self.results_box.setMinimumContentsLength(16)
        self.results_box.currentIndexChanged.connect(lambda *_args: self.safe(self.apply_results_choice)())
        for widget in (caption, self.results_box):
            self.tip(widget, HELP_TEXTS['results'])
        grid.addWidget(caption, 0, 0)
        grid.addWidget(self.results_box, 0, 1, 1, 4)
        self.setting_row(grid, 1, 'qds_step_hours', self.PAGE_CALCULATION)
        self.setting_row(grid, 2, 'run_reference', self.PAGE_CALCULATION, 'Calculate the reference (REF)')
        card.addWidget(self.label('0 h keeps the time step set in ComStatsim.', 'hint', wrap=True))
        self.results_note = self.label('', 'muted', wrap=True)
        card.addWidget(self.results_note)
        self.period_label = self.label('', 'muted', wrap=True)
        self.tip(self.period_label, HELP_TEXTS['qds'])
        card.addWidget(self.period_label)
        card.addStretch(1)
        return frame

    def refresh_calculation(self):
        for check, frame in self.choice_frames:
            self.set_property(frame, 'on', check.isChecked())
        contingency = self.n1_check.isChecked() or self.n1_prime_check.isChecked()
        self.contingency_body.setEnabled(contingency)
        self.contingency_hint.setVisible(not contingency)
        self.period_label.setText('Period: ' + self.editor.qds_text)
        self.results_note.setText(self.editor.filter_note() if self.editor.evaluate_stamp else '')
        self.results_note.setVisible(bool(self.editor.evaluate_stamp))

    def fill_assessments(self):
        for check, assessment in zip((self.n0_check, self.n1_check, self.n1_prime_check), ('n-0', N1_REFERENCE, N1_PRIME)):
            check.blockSignals(True)
            check.setChecked(assessment in self.editor.config['assessments'])
            check.blockSignals(False)

    def apply_assessments(self):
        """Every assessment is ticked on its own; something must be calculated."""
        if not self.n0_check.isChecked() and not self.n1_check.isChecked() and not self.n1_prime_check.isChecked():
            # Without any contingency analysis, n-0 stays ticked.
            self.n0_check.blockSignals(True)
            self.n0_check.setChecked(True)
            self.n0_check.blockSignals(False)
        self.editor.set_assessments(self.n0_check.isChecked(), self.n1_check.isChecked(), self.n1_prime_check.isChecked())
        self.enable_settings()
        self.refresh_overview()

    def apply_results_choice(self):
        choices = self.editor.result_choices()
        index = self.results_box.currentIndex()
        self.editor.set_evaluate_stamp(choices[index][1] if 0 <= index < len(choices) else None)
        self.refresh_overview()

    def explain_methods(self):
        """Both screening approaches side by side in their own window over the case manager."""
        widgets = self.qt.QtWidgets
        window = widgets.QDialog(self.window)
        window.setWindowTitle('How n-1/(n-1)\' screening works')
        window.setStyleSheet('QDialog {{ background: {}; }}'.format(Theme.BACKGROUND))
        window.resize(1180, 880)
        layout = widgets.QVBoxLayout(window)
        columns = widgets.QHBoxLayout()
        columns.setSpacing(12)
        for _key, title, steps, loop, paragraphs in N1_METHODS:
            frame, card = self.card(spacing=8)
            self.card_title(card, title)
            card.addWidget(self.scrolled(self.qt.FlowDiagram(steps, loop)), 3)
            text = widgets.QTextBrowser()
            text.setPlainText('\n\n'.join(paragraphs))
            card.addWidget(text, 1)
            columns.addWidget(frame, 1)
        layout.addLayout(columns, 1)
        legend = widgets.QHBoxLayout()
        for kind, name in FLOW_LEGEND:
            swatch = widgets.QLabel()
            swatch.setFixedSize(12, 12)
            swatch.setStyleSheet('background: {}; border: 1px solid {};'.format(*FLOW_KINDS[kind][:2]))
            legend.addWidget(swatch)
            legend.addWidget(self.label(name, 'hint'))
            legend.addSpacing(10)
        legend.addStretch(1)
        legend.addWidget(self.button('Close', window.close))
        layout.addLayout(legend)
        layout.addWidget(self.label(N1_METHODS_NOTE, 'hint', wrap=True))
        self.method_window = window
        window.show()
