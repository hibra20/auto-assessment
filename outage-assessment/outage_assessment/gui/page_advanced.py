"""Rarely needed settings of the case manager: tolerances, rules, log level and read-only information."""

from __future__ import annotations

from ..runtime.logger import LOG_LEVELS, LOG_LEVEL_LABELS
from ..settings import SETTINGS
from .texts import ADVANCED_INTRO, HELP_TEXTS, RULE_LABELS, SETTING_HELP


class AdvancedPage:
    """Beside the four steps: nothing here is needed for a normal run."""

    def _build_advanced_page(self, page):
        widgets = self.qt.QtWidgets
        layout = self.page_body(page)
        head = widgets.QHBoxLayout()
        head.addWidget(self.label(ADVANCED_INTRO, 'muted', wrap=True), 1)
        head.addWidget(self.button('Restore all defaults', self.confirm_restore_defaults, tip=SETTING_HELP['restore_defaults']))
        layout.addLayout(head)
        columns = widgets.QHBoxLayout()
        columns.setSpacing(12)
        left, right = widgets.QVBoxLayout(), widgets.QVBoxLayout()
        for column in (left, right):
            column.setSpacing(12)
            columns.addLayout(column, 1)
        left.addWidget(self._settings_card('Classification', SETTING_HELP['classification'], [
            setting['key'] for setting in SETTINGS if setting['section'] == 'Classification'] + ['energized_min_pu']))
        left.addWidget(self._build_log())
        left.addStretch(1)
        right.addWidget(self._build_rules())
        right.addWidget(self._build_time())
        right.addWidget(self._settings_card('Not adjustable yet', SETTING_HELP['calculation_parameters'], [
            setting['key'] for setting in SETTINGS if not setting['editable']], 'read only'))
        right.addStretch(1)
        layout.addLayout(columns, 1)

    def _settings_card(self, title, tip, keys, mark=None):
        frame, card = self.card()
        self.card_title(card, title, tip, self.pill(mark, 'neutral') if mark else None)
        grid = self.form(card)
        for row, key in enumerate(keys):
            self.setting_row(grid, row, key, self.PAGE_ADVANCED)
        return frame

    def _build_log(self):
        frame, card = self.card()
        self.card_title(card, 'Log', HELP_TEXTS['log'])
        self.log_box = self.qt.QtWidgets.QComboBox()
        self.log_box.addItems([LOG_LEVEL_LABELS[level] for level in LOG_LEVELS])
        self.log_box.setCurrentIndex(LOG_LEVELS.index(self.editor.log_level()))
        self.log_box.currentIndexChanged.connect(lambda *_args: self.safe(self.apply_log_level)())
        self.tip(self.log_box, HELP_TEXTS['log'])
        card.addLayout(self.row(self.label('Output window shows'), self.log_box, spacing=12))
        return frame

    def _build_time(self):
        widgets = self.qt.QtWidgets
        frame, card = self.card()
        self.card_title(card, 'QDS time base', HELP_TEXTS['qds'], self.pill('read only', 'neutral'))
        grid = widgets.QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(6)
        grid.setColumnStretch(1, 1)
        for row, (label, value) in enumerate(self.editor.qds_info):
            grid.addWidget(self.label(label, 'caption'), row, 0, self.qt.enum('AlignmentFlag.AlignTop'))
            grid.addWidget(self.label(value, wrap=True, selectable=True), row, 1)
        card.addLayout(grid)
        return frame

    def _build_rules(self):
        widgets = self.qt.QtWidgets
        frame, card = self.card()
        self.card_title(card, 'Rules between planned outages', HELP_TEXTS['rule_kind'], self.pill('optional', 'neutral'))
        card.addWidget(self.label('A case that breaks a rule is reported but not calculated. Rules never create cases or '
                                  'change dates.', 'hint', wrap=True))
        self.rule_table = self.qt.FilterTable(self, (
            ('first', 'First outage', 130, True, None), ('rule', 'Rule', 180, False, None),
            ('second', 'Second outage', 130, True, None)), tips={'rule': HELP_TEXTS['rule_kind']},
            empty_text='No rule defined', filters=False)
        self.rule_table.setMinimumHeight(150)
        card.addWidget(self.rule_table, 1)
        self.qt.KeyFilter(self.rule_table.view, {'Delete|Backspace': self.remove_rule})
        editor = widgets.QGridLayout()
        editor.setHorizontalSpacing(6)
        names = [label for label, _ in self.editor.outage_choices()]
        self.rule_first, self.rule_kind, self.rule_second = widgets.QComboBox(), widgets.QComboBox(), widgets.QComboBox()
        for column, (text, box, values) in enumerate((('First outage', self.rule_first, names),
                                                      ('Rule', self.rule_kind, [label for _, label in RULE_LABELS]),
                                                      ('Second outage', self.rule_second, names))):
            box.addItems(values)
            box.setCurrentIndex(-1)
            box.setMinimumContentsLength(8)
            box.setSizeAdjustPolicy(self.qt.enum('SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon', widgets.QComboBox))
            self.tip(box, HELP_TEXTS['rule_kind'])
            editor.addWidget(self.label(text, 'caption'), 0, column)
            editor.addWidget(box, 1, column)
            editor.setColumnStretch(column, 1)
        card.addLayout(editor)
        card.addLayout(self.row(self.button('Add rule', self.add_rule), self.button('Remove rule', self.remove_rule)))
        self.guide_parts['rules'] = frame
        return frame

    def refresh_advanced(self):
        self.rule_table.set_rows([(str(index), cells) for index, cells in self.editor.rule_rows()])

    def confirm_restore_defaults(self):
        if self.ask('Restore all defaults', 'Put every setting of all steps back to its default, including the grid '
                                            'filters?\nCases, rules and the ticked assessments stay as they are.'):
            self.restore_default_settings()

    def fill_log_level(self):
        self.log_box.blockSignals(True)
        self.log_box.setCurrentIndex(LOG_LEVELS.index(self.editor.log_level()))
        self.log_box.blockSignals(False)

    def apply_log_level(self):
        index = self.log_box.currentIndex()
        if 0 <= index < len(LOG_LEVELS):
            self.editor.set_log_level(LOG_LEVELS[index])
        self.refresh_overview()

    def add_rule(self):
        names = dict(self.editor.outage_choices())
        kinds = {label: kind for kind, label in RULE_LABELS}
        problem = self.editor.add_rule(kinds.get(self.rule_kind.currentText()), names.get(self.rule_first.currentText()),
                                       names.get(self.rule_second.currentText()))
        if problem:
            self.info('Rule', problem)
        self.refresh_cases(self.selected)
        self.refresh_overview()

    def remove_rule(self):
        for index in sorted((int(item) for item in self.rule_table.selection()), reverse=True):
            self.editor.remove_rule(index)
        self.refresh_cases(self.selected)
        self.refresh_overview()
