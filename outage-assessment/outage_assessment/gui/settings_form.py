"""Input fields of the settings and the grid filters, on whichever page they stand."""

from __future__ import annotations

from ..config import N1_METHOD_SERIES
from ..settings import NOT_VERIFIED, SETTINGS_BY_KEY, SOURCE_USER, parse_setting, setting_source
from ..values import format_limit
from .texts import SETTING_HELP, setting_help
from .widgets import _enum_int


class SettingsForm:
    """Every setting has exactly one input. A valid entry takes effect when the field is left; an invalid one turns red.

    `setting_pages` knows the page of each input, so that an invalid entry can be shown when saving or starting.
    """

    def _init_settings(self):
        self.setting_inputs, self.setting_marks, self.setting_messages, self.setting_pages = {}, {}, {}, {}
        self.grid_lists, self.grid_search, self.grid_modes, self.grid_bodies = {}, {}, {}, {}
        self._open_lists = set()  # grid lists shown although nothing is ticked in them yet

    # --- inputs -------------------------------------------------------------------
    def setting_row(self, grid, row, key, page, caption=None):
        """One setting as a row of `form`; the value itself is filled in once every page exists."""
        widgets = self.qt.QtWidgets
        setting = SETTINGS_BY_KEY[key]
        text, help_text = caption or setting['label'], setting_help(key)
        edited = lambda *_args: self.safe(lambda: self.on_setting_edit(key))()
        apply_now = lambda *_args: self.safe(self.apply_edits)()
        if self._is_switch(key):
            widget = widgets.QCheckBox(text)
            widget.toggled.connect(apply_now)
            grid.addWidget(widget, row, 0, 1, 3)
        else:
            label = self.label(text)
            self.tip(label, help_text)
            grid.addWidget(label, row, 0)
            if setting['kind'] == 'choice':
                widget = widgets.QComboBox()
                widget.addItems([name for _, name in setting['choices']])
                widget.currentIndexChanged.connect(apply_now)
                grid.addWidget(widget, row, 1, 1, 2)
            else:
                widget = widgets.QLineEdit()
                widget.setFixedWidth(96 if setting['editable'] else 170)
                widget.textEdited.connect(edited)
                widget.editingFinished.connect(apply_now)
                grid.addWidget(widget, row, 1)
                grid.addWidget(self.label(setting['unit'], 'muted'), row, 2)
        self.tip(widget, help_text)
        widget.setEnabled(bool(setting['editable']))
        mark = self.pill('changed', 'primary')
        self.tip(mark, SETTING_HELP['source'])
        grid.addWidget(mark, row, 3, self.qt.enum('AlignmentFlag.AlignLeft') | self.qt.enum('AlignmentFlag.AlignVCenter'))
        message = self.label('', 'problem', wrap=True)
        grid.addWidget(message, row, 4)
        self.setting_inputs[key], self.setting_marks[key], self.setting_messages[key] = widget, mark, message
        self.setting_pages[key] = page
        return widget

    @staticmethod
    def _is_switch(key):
        """A setting that is on or off: a check box."""
        return {value for value, _ in SETTINGS_BY_KEY[key].get('choices') or ()} == {True, False}

    def setting_entry_text(self, key):
        """The applied value of a setting as the input shows it."""
        setting = SETTINGS_BY_KEY[key]
        if not setting['editable']:
            return NOT_VERIFIED
        value = self.editor.settings_overrides().get(key, setting['default'])
        if setting['kind'] == 'choice':
            return dict(setting['choices']).get(value, str(value))
        return format_limit(value)

    def setting_input_text(self, key):
        widget = self.setting_inputs[key]
        if self._is_switch(key):
            return dict(SETTINGS_BY_KEY[key]['choices'])[widget.isChecked()]
        return widget.currentText() if SETTINGS_BY_KEY[key]['kind'] == 'choice' else widget.text()

    def fill_setting(self, key):
        """Show the applied value."""
        widget, text = self.setting_inputs[key], self.setting_entry_text(key)
        widget.blockSignals(True)
        if self._is_switch(key):
            widget.setChecked(text == dict(SETTINGS_BY_KEY[key]['choices'])[True])
        elif SETTINGS_BY_KEY[key]['kind'] == 'choice':
            if widget.findText(text) < 0:
                widget.addItem(text)
            widget.setCurrentIndex(widget.findText(text))
        else:
            widget.setText(text)
        widget.blockSignals(False)
        self.on_setting_edit(key)

    def fill_settings(self):
        for key in self.setting_inputs:
            self.fill_setting(key)
        self.enable_settings()

    def setting_value(self, key):
        """What the input holds, as parse_setting expects it."""
        text = self.setting_input_text(key)
        if SETTINGS_BY_KEY[key]['kind'] == 'choice':
            return {label: value for value, label in SETTINGS_BY_KEY[key]['choices']}.get(text, text)
        return text

    def show_setting_problem(self, key, problem):
        self.setting_messages[key].setText(problem or '')
        if SETTINGS_BY_KEY[key]['kind'] != 'choice':
            self.set_property(self.setting_inputs[key], 'invalid', bool(problem))

    def on_setting_edit(self, key):
        """Check one field while it is typed: red when invalid, marked when it is not the default."""
        editable, problem = SETTINGS_BY_KEY[key]['editable'], None
        if editable:
            _, problem = parse_setting(key, self.setting_value(key))
        self.show_setting_problem(key, problem)
        self.setting_marks[key].setVisible(bool(
            editable and setting_source(key, self.editor.settings_overrides()) == SOURCE_USER))

    def pending_settings(self):
        """Keys whose input differs from the applied value."""
        return [key for key in self.setting_inputs if SETTINGS_BY_KEY[key]['editable']
                and self.setting_input_text(key) != self.setting_entry_text(key)]

    def invalid_settings(self):
        return [key for key in self.setting_messages if self.setting_messages[key].text()]

    def apply_edits(self):
        """Take every valid entry at once; entries that only fit together (minimum and maximum) wait for each other."""
        for key in self.setting_inputs:
            self.on_setting_edit(key)
        invalid = set(self.invalid_settings())
        values = {key: self.setting_value(key) for key in self.pending_settings() if key not in invalid}
        if values:
            problems = self.editor.set_settings(values)
            for key, problem in problems:
                if key in self.setting_messages:
                    self.show_setting_problem(key, problem)
            if not problems:
                for key in values:
                    self.fill_setting(key)
        self.enable_settings()
        if values:
            self.refresh_cases(self.selected)
        self.refresh_overview()

    def apply_settings(self, quiet=False):
        """Take the entries for the next calculation; False when one is invalid."""
        self.apply_edits()
        invalid = self.invalid_settings()
        if invalid and not quiet:
            self.error('Settings', self.invalid_text())
        return not invalid

    def invalid_text(self):
        return 'Invalid settings:\n' + '\n'.join('{}: {}'.format(
            SETTINGS_BY_KEY[key]['label'], self.setting_messages[key].text()) for key in self.invalid_settings())

    def settings_ready(self, title):
        """Apply edited settings first; False when one is invalid: its page and the reason are shown."""
        if self.apply_settings(quiet=True):
            return True
        self.show_page(self.setting_pages[self.invalid_settings()[0]])
        self.error(title, self.invalid_text())
        return False

    def enable_settings(self):
        """Each input only where it does something; an invalid entry of a switched-off input is put back."""
        n0, n1, prime = (check.isChecked() for check in (self.n0_check, self.n1_check, self.n1_prime_check))
        ac = self.setting_value('n1_method') != N1_METHOD_SERIES      # the DC time series runs no contingency analysis
        states = {'n1_method': n1 or prime, 'n1_only_critical': n1 and prime and ac,
                  'n1_parallel_sweep': (n1 or prime) and ac,
                  'n1_step_hours': (n1 or prime) and not n0, 'qds_step_hours': n0,
                  'n1_limit_global': self.setting_value('n1_limit_mode') == 'global',
                  'voltage_min_pu': self.setting_value('assess_voltage'),
                  'voltage_max_pu': self.setting_value('assess_voltage'),
                  'voltage_warning_margin': self.setting_value('assess_voltage')}
        for key, enabled in states.items():
            self.setting_inputs[key].setEnabled(bool(enabled))
            if not enabled and self.setting_messages[key].text():
                self.fill_setting(key)

    def restore_default_settings(self):
        self.editor.restore_default_settings()
        self._open_lists.clear()
        self.fill_settings()
        self.refresh_scope()
        self.refresh_cases(self.selected)
        self.refresh_overview()

    # --- grid filters -------------------------------------------------------------
    def grid_filter(self, card, key, selected_text):
        """"Every grid" or a selection; the searchable list only shows for a selection."""
        widgets = self.qt.QtWidgets
        everything, chosen = widgets.QRadioButton('Every grid'), widgets.QRadioButton(selected_text)
        group = widgets.QButtonGroup(card.parentWidget())
        for radio in (everything, chosen):
            group.addButton(radio)
            self.tip(radio, setting_help(key))
            radio.clicked.connect(self.safe(lambda: self.on_grid_mode(key)))
        card.addLayout(self.row(everything, chosen, spacing=16))
        body = widgets.QWidget()
        layout = widgets.QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        search = widgets.QLineEdit()
        search.setPlaceholderText('Search grids')
        search.setClearButtonEnabled(True)
        self.tip(search, 'Filter the visible grid names. Selected grids remain selected when hidden by the search.')
        search.textChanged.connect(lambda *_args: self.safe(self.refresh_scope)())
        self.qt.KeyFilter(search, {'Escape': lambda: search.clear() if search.text() else False})
        layout.addLayout(self.row(search, *(self.button(text, command, tip=SETTING_HELP['grid_buttons'])
                                            for text, command in (('Select all', lambda: self.select_grids(key, True)),
                                                                  ('Clear', lambda: self.select_grids(key, False)))),
                                  stretch=False))
        box = widgets.QListWidget()
        box.setMinimumHeight(130)
        self.tip(box, setting_help(key))
        box.itemChanged.connect(lambda _item: self.safe(lambda: self.on_grid_check(key))())
        layout.addWidget(box, 1)
        card.addWidget(body, 1)
        self.grid_modes[key], self.grid_bodies[key] = (everything, chosen), body
        self.grid_search[key], self.grid_lists[key] = search, box

    def _fill_checklist(self, box, entries):
        """(key, text, checked, enabled) entries into a check-box list without firing its change signal."""
        qt = self.qt
        checked, unchecked = qt.enum('CheckState.Checked'), qt.enum('CheckState.Unchecked')
        user_checkable = qt.enum('ItemFlag.ItemIsUserCheckable')
        enabled_flag = qt.enum('ItemFlag.ItemIsEnabled')
        scroll = box.verticalScrollBar().value()
        box.blockSignals(True)
        box.clear()
        for key, text, ticked, enabled in entries:
            item = qt.QtWidgets.QListWidgetItem(text)
            item.setData(qt.roles['UserRole'], key)
            item.setFlags((user_checkable | enabled_flag) if enabled else qt.enum('ItemFlag.NoItemFlags'))
            if enabled:
                item.setCheckState(checked if ticked else unchecked)
            box.addItem(item)
        box.blockSignals(False)
        box.verticalScrollBar().setValue(scroll)

    def _ticked(self, box):
        checked = _enum_int(self.qt.enum('CheckState.Checked'))
        return [box.item(row).data(self.qt.roles['UserRole']) for row in range(box.count())
                if _enum_int(box.item(row).checkState()) == checked]

    def _shown(self, box):
        return [box.item(row).data(self.qt.roles['UserRole']) for row in range(box.count())]

    def _own_grids(self, key):
        """Whether the filter stands on a selection; an empty one still means every grid, so the choice is remembered."""
        return bool(self.editor.selected_grids(key)) or key in self._open_lists

    def refresh_scope(self):
        """Render the view without changing the editor's complete grid selection."""
        choices = self.editor.grid_choices()
        for key, box in self.grid_lists.items():
            own = self._own_grids(key)
            self.grid_modes[key][1 if own else 0].setChecked(True)
            self.grid_bodies[key].setVisible(own)
            query = self.grid_search[key].text().strip().casefold()
            visible = [name for name in choices if query in name.casefold()]
            selected = set(self.editor.selected_grids(key) or ())
            entries = []
            for name in visible:
                missing = self.editor.grids is not None and name not in self.editor.grids
                text = name + ('  (not in the project)' if missing else '  (inactive)' if name in self.editor.inactive_grids else '')
                entries.append((name, text, name in selected, True))
            self._fill_checklist(box, entries or [
                (None, 'No matching grids' if choices else 'No grids available in this model', False, False)])
        if not choices:
            self.monitoring_note.setText('No grid could be read from the model; every element is assessed.')
        else:
            self.monitoring_note.setText('Assessed: ' + self.editor.monitoring_text() + '.' + self._empty_note('monitoring_grids'))
        self.contingency_note.setText(self.editor.contingency_preview() + self._empty_note('contingency_grids'))

    def _empty_note(self, key):
        return ' Nothing is ticked yet, so every grid counts.' if key in self._open_lists else ''

    def on_grid_check(self, key):
        shown = set(self._shown(self.grid_lists[key]))
        selected = [name for name in self.editor.selected_grids(key) or () if name not in shown] + \
            [name for name in self._ticked(self.grid_lists[key]) if name is not None]
        self._take_grids(key, selected)

    def select_grids(self, key, everything):
        self._take_grids(key, self.editor.grid_choices() if everything else [])

    def on_grid_mode(self, key):
        own = self.grid_modes[key][1].isChecked()
        if own == self._own_grids(key):
            return
        self._take_grids(key, [])

    def _take_grids(self, key, names):
        if not names and self.grid_modes[key][1].isChecked():
            self._open_lists.add(key)
        else:
            self._open_lists.discard(key)
        problem = self.editor.set_grids(key, names or (None if key == 'contingency_grids' else []))
        if problem:
            self.error('Network scope', problem)
        self.refresh_scope()
        self.refresh_cases(self.selected)
        self.refresh_overview()
