"""Step 1 of the case manager: the planning cases and their planned outages."""

from __future__ import annotations

from ..config import MAX_CASES
from ..values import _format_pf_time
from ..planning.topology import TOPOLOGY_ALL, topology_changes, topology_segment_text, topology_timeline
from .texts import (
    CASE_BUTTONS, COLUMN_HELP, HELP_TEXTS, MARK_FIXED, MARK_FREE, MARK_IN_CASE, OUTAGE_FILTERS, OUTAGE_FILTER_HELP)
from .theme import STATUS_TONES, Theme, stylesheet


class CasesPage:
    """The cases on the left; on the right every planned outage, ticked when it belongs to the selected case."""

    def _build_cases_page(self, page):
        widgets, qt = self.qt.QtWidgets, self.qt
        layout = widgets.QVBoxLayout(page)
        layout.setContentsMargins(16, 14, 16, 10)
        self.panes = widgets.QSplitter(qt.enum('Orientation.Horizontal'))
        self.outage_split = widgets.QSplitter(qt.enum('Orientation.Vertical'))
        for splitter in (self.panes, self.outage_split):
            splitter.setChildrenCollapsible(False)
            splitter.setHandleWidth(10)
        cases, card = self.card()
        self._build_cases(card)
        outages, card = self.card()
        self._build_outages(card)
        timeline, card = self.card(spacing=6)
        self._build_timeline(card)
        self.outage_split.addWidget(outages)
        self.outage_split.addWidget(timeline)
        self.panes.addWidget(cases)
        self.panes.addWidget(self.outage_split)
        self.study_input = widgets.QLineEdit()
        self.study_input.setMaxLength(100)
        self.study_input.setPlaceholderText('e.g. Winter maintenance 2027')
        self.study_input.setMinimumWidth(320)
        self.study_input.editingFinished.connect(self.safe(self.apply_study_name))
        self.tip(self.study_input, HELP_TEXTS['study_name'])
        study = widgets.QWidget()
        study.setLayout(self.row(self.label('Study name', 'sectionTitle'), self.study_input, self.label(
            'names the HTML report and the results in PowerFactory, together with the date', 'hint'), spacing=10))
        layout.addWidget(study)
        self.fill_study_name()
        layout.addWidget(self.panes, 1)
        self.guide_parts.update(study=study, cases=cases, outages=outages, timeline=timeline)

    def fill_study_name(self):
        self.study_input.setText(self.editor.study_name())

    def apply_study_name(self):
        if self.study_input.text() != self.editor.study_name():
            self.editor.set_study_name(self.study_input.text())
            self.fill_study_name()
            self.show_html_folder()
            self.refresh_overview()

    def place_dividers(self):
        """The case list as wide as its columns, the outages twice as high as the timeline; the engineer can drag both."""
        width = max(self.panes.width(), 600)
        cases = min(round(400 * self.zoom), int(width * 0.4))
        self.panes.setSizes([cases, width - cases])
        height = max(self.outage_split.height(), 300)
        self.outage_split.setSizes([int(height * 0.68), int(height * 0.32)])

    def _build_cases(self, card):
        widgets = self.qt.QtWidgets
        self.case_limit_label = self.label('', 'counter')
        self.tip(self.case_limit_label, HELP_TEXTS['case_limit'])
        self.card_title(card, 'Planning cases', trailing=self.case_limit_label)
        card.addWidget(self.label('Ticked cases are part of the run.', 'hint', wrap=True))
        self.case_table = self.qt.FilterTable(self, (
            ('enabled', 'Run', 50, False, None), ('name', 'Case', 110, True, None), ('count', 'Outages', 66, False, None),
            ('status', 'Status', 118, False, None)), selection='single',
            tips={'enabled': HELP_TEXTS['enabled'], 'name': COLUMN_HELP['case_name'], 'count': COLUMN_HELP['case_count'],
                  'status': COLUMN_HELP['case_status']},
            empty_text='Create your first planning case with "New case"', check_column=0, pill_columns=('status',),
            editable=('name',), muted=lambda cells: cells[0] == '\u2610', filters=False)
        self.case_table.on_edit = lambda key, _column, value: self.rename_case(key, value)
        self.case_table.edit_text = lambda key, _column: (self.editor.case(key) or {}).get('name', '')
        card.addWidget(self.case_table, 1)
        view = self.case_table.view
        view.selectionModel().selectionChanged.connect(lambda *_args: self.safe(self.on_case_select)())
        view.clicked.connect(lambda index: self.safe(lambda: self.on_case_flag_click(index))())
        view.doubleClicked.connect(lambda index: self.safe(lambda: self.on_case_flag_click(index))())
        self.qt.KeyFilter(view, {'Space': lambda: self.toggle_case_enabled(self.case_table.current()),
                                 'Return|Enter|F2': self.rename_in_place, 'Delete|Backspace': self.delete_case},
                          guard=lambda: view.state() != self.qt.enum('State.EditingState', self.qt.QtWidgets.QAbstractItemView))
        more = self.button('More', lambda: None, tip=HELP_TEXTS['more'])
        menu = widgets.QMenu(more)
        menu.setToolTipsVisible(True)
        self.case_actions = {}
        for text, command in (('Rename', self.rename_in_place), ('Delete', self.delete_case),
                              ('One case per planned outage', self.one_case_per_outage)):
            action = menu.addAction(text)
            self.tip(action, HELP_TEXTS[text])
            action.triggered.connect(self.safe(command))
            self.case_actions[text] = action
        more.setMenu(menu)
        self.case_buttons = {text: self.button(text, command, name, HELP_TEXTS[text]) for text, command, name in (
            (CASE_BUTTONS[0], self.new_case, 'primary'), (CASE_BUTTONS[1], self.copy_case, None))}
        card.addLayout(self.row(*self.case_buttons.values(), more))

    def _build_outages(self, card):
        widgets = self.qt.QtWidgets
        self.outage_filter = OUTAGE_FILTERS[0]
        holder, self.filter_buttons = self.segments(OUTAGE_FILTERS, self.choose_filter, OUTAGE_FILTER_HELP)
        self.case_title = self.card_title(card, '', trailing=holder)
        self.case_description = widgets.QLineEdit()
        self.case_description.setObjectName('description')
        self.case_description.setPlaceholderText('Add a description...')
        self.tip(self.case_description, HELP_TEXTS['description'])
        self.case_description.editingFinished.connect(self.safe(self.apply_description))
        self.qt.KeyFilter(self.case_description, {'Escape': self.revert_description})
        card.addWidget(self.case_description)
        self.missing_label = self.label('', 'problem', wrap=True)
        card.addWidget(self.missing_label)
        self.outage_table = self.qt.FilterTable(self, (
            ('mark', 'In case', 74, False, (('in case', MARK_IN_CASE), ('free', MARK_FREE), ('fixed', MARK_FIXED))),
            ('fs', 'Planned outage', 110, True, None), ('equipment', 'Equipment', 115, True, None),
            ('start', 'Start', 130, False, None), ('end', 'End', 130, False, None), ('days', 'Days', 54, False, None),
            ('status', 'Status', 150, False, ('in simulated period', 'Ignored in PowerFactory')),
            ('prio', 'Priority', 66, False, None)),
            tips={'mark': COLUMN_HELP['mark'], 'status': COLUMN_HELP['outage_status'], 'prio': COLUMN_HELP['prio'],
                  'start': COLUMN_HELP['dates'], 'end': COLUMN_HELP['dates']},
            empty_text='No planned outages here', check_column=0, pill_columns=('status',),
            tint=lambda cells: Theme.PRIMARY_SOFT if cells[0] == MARK_IN_CASE else None)
        self.tip(self.case_title, HELP_TEXTS['planned_outages'])
        card.addWidget(self.outage_table, 1)
        self.outage_table.on_tick = lambda key: self.safe(lambda: self.toggle_outage(key))()
        view = self.outage_table.view
        view.clicked.connect(lambda index: self.safe(lambda: self.on_outage_click(index))())
        view.doubleClicked.connect(lambda index: self.safe(lambda: self.on_outage_double_click(index))())
        view.selectionModel().selectionChanged.connect(lambda *_args: self.safe(self.refresh_outage_buttons)())
        self.qt.KeyFilter(view, {'Space': lambda: self.toggle_outage(self.outage_table.current()),
                                 'Return|Enter': self.add_selected, 'Delete|Backspace': self.remove_selected})
        self.add_button = self.button('Add to case', self.add_selected, tip=HELP_TEXTS['add'])
        self.remove_button = self.button('Remove from case', self.remove_selected, tip=HELP_TEXTS['remove'])
        self.fix_button = self.button('Fix in every case', self.toggle_fixed, tip=HELP_TEXTS['fix'])
        self.details_button = self.button('Details and own dates', self.show_details, tip=HELP_TEXTS['details'])
        card.addLayout(self.row(self.add_button, self.remove_button, self.fix_button, self.details_button))

    def _build_timeline(self, card):
        widgets, qt = self.qt.QtWidgets, self.qt
        self.timeline_stack = widgets.QStackedWidget()
        holder, self.timeline_buttons = self.segments(('This case', 'Network states'), self.timeline_stack.setCurrentIndex,
                                                      (HELP_TEXTS['timeline'], HELP_TEXTS['network_states']))
        self.card_title(card, 'Timeline', HELP_TEXTS['timeline'], holder)
        case = widgets.QWidget()
        column = widgets.QVBoxLayout(case)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)
        self.timeline = qt.Timeline(self)
        area = self.scrolled(self.timeline)
        area.setMinimumHeight(56)
        column.addWidget(area, 1)
        legend = widgets.QHBoxLayout()
        legend.setSpacing(5)
        for color, text in ((Theme.PRIMARY, 'Case outage'), (Theme.FIXED, 'Fixed in every case'),
                            (Theme.OVERLAP, 'Overlap'), (Theme.BORDER_STRONG, 'Shortened gap'),
                            (Theme.VARIATION, 'Network variation')):
            swatch = widgets.QFrame()
            swatch.setObjectName('legendSwatch')
            swatch.setFixedSize(10, 10)
            swatch.setStyleSheet('QFrame#legendSwatch {{ background: {}; }}'.format(color))
            legend.addWidget(swatch)
            legend.addWidget(self.label(text, 'hint'))
            legend.addSpacing(8)
        legend.addStretch(1)
        column.addLayout(legend)
        states = widgets.QWidget()
        column = widgets.QVBoxLayout(states)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)
        self.topology_scope = widgets.QComboBox()
        self.topology_scope.addItems([TOPOLOGY_ALL, 'Selected case'])
        self.topology_scope.currentIndexChanged.connect(lambda *_args: self.safe(self.refresh_topology)())
        self.tip(self.topology_scope, HELP_TEXTS['network_states'])
        self.topology_count = self.pill('', 'primary')
        column.addLayout(self.row(self.topology_scope, self.topology_count, spacing=10))
        self.topology_strip = qt.TopologyStrip(self.safe_index(self.show_segment))
        self.topology_strip.setMaximumHeight(90)
        column.addWidget(self.topology_strip, 1)
        column.addWidget(self.label('Click a block to see what is switched off then. A violet edge: a network variation '
                                    'takes effect there.', 'hint', wrap=True))
        self.change_list = widgets.QTreeWidget()
        self.change_list.setHeaderLabels(['From', 'Cause', 'Change'])
        self.change_list.setRootIsDecorated(False)
        self.change_list.setMinimumHeight(90)
        self.tip(self.change_list, HELP_TEXTS['network_states'])
        column.addWidget(self.change_list, 2)
        self.timeline_stack.addWidget(case)
        self.timeline_stack.addWidget(states)
        card.addWidget(self.timeline_stack, 1)

    # --- showing the editor state ---------------------------------------------------
    def refresh_cases(self, select=None):
        statuses = self.editor.case_statuses()
        self.case_table.set_rows([(case_id, ('\u2611' if enabled else '\u2610', self.editor.case_label(case_id), count,
                                             statuses.get(case_id, '')))
                                  for case_id, enabled, _, count in self.editor.case_rows()])
        full = self.editor.limit_problem() is not None
        self.case_limit_label.setText('{} of {} cases'.format(len(self.editor.case_ids()), MAX_CASES))
        self.set_property(self.case_limit_label, 'full', full)
        self.selected = select if self.editor.case(select) is not None else None
        chosen = self.selected is not None
        self.case_buttons[CASE_BUTTONS[0]].setEnabled(not full)
        self.case_buttons[CASE_BUTTONS[1]].setEnabled(chosen and not full)
        for text in ('Rename', 'Delete'):
            self.case_actions[text].setEnabled(chosen)
        if self.selected is not None and self.case_table.row_of(self.selected) is not None:
            self._selecting = True
            try:
                self.case_table.select([self.selected], self.selected)
            finally:
                self._selecting = False

    def refresh_selected(self):
        """Everything that depends on the selected case, then the overview."""
        case = self.editor.case(self.selected)
        self.case_title.setText(self.editor.case_label(self.selected) if case else 'Planned outages')
        missing = len(self.editor.unknown_members(self.selected))
        self.missing_label.setText('{} assigned outage(s) no longer exist in the project.'.format(missing) if missing else
                                   '' if case else 'Create or select a case on the left to put outages into it.')
        self.missing_label.setVisible(bool(self.missing_label.text()))
        self.case_description.blockSignals(True)
        self.case_description.setText(case.get('description', '') if case else '')
        self.case_description.blockSignals(False)
        self.case_description.setVisible(case is not None)
        self.refresh_outages()
        self.timeline.set_items(*self.editor.timeline(self.selected))
        self.refresh_overview()

    def refresh_outages(self):
        for button, name, count in zip(self.filter_buttons, OUTAGE_FILTERS, self.editor.outage_counts(self.selected)):
            button.setText('{}  {}'.format(name, count))
        self.outage_table.set_rows(self.editor.outage_rows(self.selected, self.outage_filter))
        self.refresh_outage_buttons()

    def refresh_outage_buttons(self):
        """Only what works with the selected rows is offered."""
        keys = self.outage_table.selection()
        members = {record['key'] for record in self.editor.members(self.selected)}
        fixed = [key for key in keys if key in self.editor.config['background']]
        inside = [key for key in keys if key in members]
        case = self.editor.case(self.selected) is not None
        addable = len(keys) - len(inside) - len(fixed)
        self.add_button.setText('Add {} to case'.format(addable) if addable > 1 else 'Add to case')
        self.add_button.setEnabled(case and addable > 0)
        self.remove_button.setText('Remove {} from case'.format(len(inside)) if len(inside) > 1 else 'Remove from case')
        self.remove_button.setEnabled(bool(inside))
        self.fix_button.setText('No longer fixed' if keys and len(fixed) == len(keys) else 'Fix in every case')
        self.fix_button.setEnabled(bool(keys))
        self.details_button.setEnabled(bool(keys))

    def choose_filter(self, index):
        self.outage_filter = OUTAGE_FILTERS[index]
        self.filter_buttons[index].setChecked(True)
        self.refresh_outages()

    def refresh_topology(self):
        records = self.editor.records
        if self.topology_scope.currentIndex() == 1:
            case = self.editor.case(self.selected)
            keys = set(case['outages']) if case else set()
            records = [record for record in records if record['key'] in keys]
        self.topology = topology_timeline(records, self.editor.stages_used())
        self.topology_strip.set_segments(self.topology['segments'])
        self.topology_count.setText('{} changes, {} different states'.format(self.topology['changes'],
                                                                            self.topology['states']))
        self.change_list.clear()
        for moment, cause, what in topology_changes(self.topology['segments']):
            item = self.qt.QtWidgets.QTreeWidgetItem([_format_pf_time(moment), cause, what])
            item.setToolTip(2, what.replace('; ', '\n'))
            if 'Variation' in cause:
                item.setForeground(1, self.qt.QtGui.QBrush(self.qt.QtGui.QColor(Theme.VARIATION)))
            self.change_list.addTopLevelItem(item)
        for column in (0, 1):
            self.change_list.resizeColumnToContents(column)

    def show_segment(self, index):
        self.info('Planned topology', topology_segment_text(self.topology['segments'], index))

    # --- cases -------------------------------------------------------------------
    def on_case_select(self):
        if getattr(self, '_selecting', False):
            return
        chosen = self.case_table.selection()
        identifier = chosen[0] if chosen else None
        if identifier is not None and identifier != self.selected:
            self.selected = identifier
            self.refresh_selected()

    def on_case_flag_click(self, index):
        if index.column() == 0:
            self.toggle_case_enabled(self.case_table.key_at(index))

    def toggle_case_enabled(self, case_id):
        case = self.editor.case(case_id)
        if case is None:
            return
        self.editor.set_enabled(case_id, not case.get('enabled', True))
        self.refresh_all(case_id)

    def new_case(self):
        identifier, problem = self.editor.add_case()
        if problem:
            self.info('New case', problem)
            return
        self.case_table.clear_filters()
        self.refresh_all(identifier)

    def copy_case(self):
        if self.editor.case(self.selected) is None:
            return
        identifier, problem = self.editor.copy_case(self.selected)
        if problem:
            self.info('Copy case', problem)
            return
        self.case_table.clear_filters()
        self.refresh_all(identifier)

    def rename_in_place(self):
        """Edit the name cell of the selected case; Enter or a click elsewhere applies, Escape cancels."""
        row = self.case_table.row_of(self.selected) if self.selected else None
        if row is not None:
            index = self.case_table.model.index(row, 1)
            self.case_table.view.setCurrentIndex(index)
            self.case_table.view.edit(index)

    def rename_case(self, case_id, value):
        if value.strip():
            self.editor.rename_case(case_id, value)
        # After the editor has closed: the model is rebuilt with the new label.
        self.qt.QtCore.QTimer.singleShot(0, self.safe(lambda: (self.refresh_cases(self.selected), self.refresh_selected())))

    def apply_description(self):
        if self.editor.case(self.selected) is None:
            return
        text = self.case_description.text()
        if text.strip() != (self.editor.case(self.selected).get('description') or ''):
            self.editor.set_description(self.selected, text)
            self.refresh_overview()

    def revert_description(self):
        case = self.editor.case(self.selected)
        self.case_description.setText(case.get('description', '') if case else '')
        self.case_table.view.setFocus()

    def delete_case(self):
        case = self.editor.case(self.selected)
        if case is None:
            return
        if not self.ask('Delete case', 'Delete case {}?\nOther cases and the planned outages stay unchanged.'.format(
                self.editor.case_label(self.selected))):
            return
        ids = self.editor.case_ids()
        position = ids.index(self.selected)
        self.editor.delete_case(self.selected)
        rest = self.editor.case_ids()
        self.refresh_all(rest[min(position, len(rest) - 1)] if rest else None)

    def one_case_per_outage(self):
        if self.editor.config['cases'] and not self.ask('One case per planned outage',
                                                        'Replace all cases by one case per planned outage?'):
            return
        note = self.editor.one_case_per_outage()
        ids = self.editor.case_ids()
        self.case_table.clear_filters()
        self.refresh_all(ids[0] if ids else None)
        if note:
            self.info('One case per planned outage', note)

    # --- planned outages ---------------------------------------------------------
    def _after_outage_change(self, title, problems=()):
        self.refresh_cases(self.selected)
        self.refresh_selected()
        problems = [problem for problem in problems if problem]
        if problems:
            self.info(title, '\n'.join(problems))

    def add_selected(self):
        if self.selected is None:
            self.info('Add to case', 'Create or select a planning case first.')
            return
        members = {record['key'] for record in self.editor.members(self.selected)}
        self._after_outage_change('Add to case', [self.editor.add_outage(self.selected, key)
                                                  for key in self.outage_table.selection() if key not in members])

    def on_outage_click(self, index):
        """A click into the check-box column ticks or unticks that outage; elsewhere, or with Ctrl or Shift, it selects
        as usual."""
        if index.column() == 0 and not self.selecting():
            self.toggle_outage(self.outage_table.key_at(index))

    def on_outage_double_click(self, index):
        # A quick second click in the box ticks again; elsewhere it opens the details.
        if index.column() != 0:
            self.show_details()
        elif not self.selecting():
            self.toggle_outage(self.outage_table.key_at(index))

    def selecting(self):
        """Whether Ctrl or Shift is held: the click then extends the selection and ticks nothing."""
        modifiers = self.qt.QtWidgets.QApplication.keyboardModifiers()
        return bool(modifiers & (self.qt.enum('KeyboardModifier.ControlModifier')
                                 | self.qt.enum('KeyboardModifier.ShiftModifier')))

    def toggle_outage(self, key):
        """Tick or untick one outage; when it is one of several selected rows, all of them like it."""
        if not key:
            return
        if self.selected is None:
            self.info('Add to case', 'Create or select a planning case first.')
            return
        chosen = self.outage_table.selection()
        if key in chosen and len(chosen) > 1:
            if key in {record['key'] for record in self.editor.members(self.selected)}:
                self.remove_selected()
            else:
                self.add_selected()
            return
        self._after_outage_change('Add to case', [self.editor.toggle_outage(self.selected, key)])

    def remove_selected(self):
        for key in self.outage_table.selection():
            self.editor.remove_outage(self.selected, key)
        self._after_outage_change('Remove from case')

    def toggle_fixed(self):
        """Fix the selected outages in every case; when all of them are fixed already, release them."""
        keys = self.outage_table.selection()
        fix = not all(key in self.editor.config['background'] for key in keys)
        self._after_outage_change('Fix in every case', [self.editor.set_fixed(key, fix) for key in keys])

    def show_details(self):
        """A compact window with what PowerFactory holds for one planned outage, and its own dates in this case."""
        widgets, qt = self.qt.QtWidgets, self.qt
        table = self.outage_table
        chosen = table.selection()
        key = table.current() if table.current() in chosen else (chosen[0] if chosen else None)
        if key not in self.editor.by_key:
            return
        window = widgets.QDialog(self.window)
        window.setWindowTitle('Planned outage')
        window.setObjectName('OutageAssessmentCaseManager')
        window.setStyleSheet(stylesheet(self.zoom, self.family, self.images))
        window.setMinimumWidth(560)
        layout = widgets.QVBoxLayout(window)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)
        frame, card = self.card(spacing=6)
        details = self.editor.details(key)
        self.card_title(card, details[0][1], trailing=self.pill(self.editor.outage_status(self.editor.by_key[key]),
                                                                STATUS_TONES.get(self.editor.outage_status(
                                                                    self.editor.by_key[key]), 'neutral')))
        grid = widgets.QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(6)
        grid.setColumnStretch(1, 1)
        for row, (label, value) in enumerate(details[1:]):
            grid.addWidget(self.label(label, 'caption'), row, 0, qt.enum('AlignmentFlag.AlignTop'))
            grid.addWidget(self.label(value, wrap=True, selectable=True), row, 1)
        card.addLayout(grid)
        layout.addWidget(frame)
        case = self.editor.case(self.selected)
        buttons = widgets.QHBoxLayout()
        buttons.addStretch(1)
        if case is not None and key in (case.get('outages') or ()):
            dates, card = self.card(spacing=6)
            self.card_title(card, 'Own dates in {}'.format(self.editor.case_label(case['id'])))
            start, end = self.editor.window_text(case, self.editor.by_key[key])
            start_edit, end_edit = widgets.QLineEdit(start.rstrip(' *')), widgets.QLineEdit(end.rstrip(' *'))
            for edit in (start_edit, end_edit):
                edit.setPlaceholderText('YYYY-MM-DD HH:MM')
            fields = widgets.QGridLayout()
            fields.setHorizontalSpacing(10)
            fields.addWidget(self.label('Start', 'caption'), 0, 0)
            fields.addWidget(self.label('End', 'caption'), 0, 1)
            fields.addWidget(start_edit, 1, 0)
            fields.addWidget(end_edit, 1, 1)
            card.addLayout(fields)
            card.addWidget(self.label('For the calculation the case gets its own planned outage with these dates (OA_OWN_…), '
                                      'which stays in the project; the original is not changed. An empty start '
                                      'removes them.', 'hint',
                                      wrap=True))
            layout.addWidget(dates)

            def apply_dates():
                problem = self.editor.set_own_dates(self.selected, key, start_edit.text(), end_edit.text())
                if problem:
                    self.error('Own dates', problem, parent=window)
                    return
                self.refresh_cases(self.selected)
                self.refresh_selected()
                window.accept()
            buttons.addWidget(self.button('Apply own dates', apply_dates, 'primary'))
        close = self.button('Close', window.reject)
        buttons.addWidget(close)
        layout.addLayout(buttons)
        execute = getattr(window, 'exec', None) or window.exec_
        execute()
        window.deleteLater()

    def focus_search(self):
        """Ctrl+F: the name filter of the planned outages."""
        self.show_page(self.PAGE_CASES)
        self.outage_table.focus_filter(1)
