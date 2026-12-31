"""Step 2 of the case manager: what is calculated, how the contingencies are, and which results are used."""

from __future__ import annotations

from ..config import N1_PRIME, N1_REFERENCE
from ..values import _format_pf_time
from .tables import DATED_FROM, variation_axis
from .texts import (
    ASSESSMENT_CHOICES, FLOW_KINDS, FLOW_LEGEND, HELP_TEXTS, N1_METHODS, N1_METHODS_NOTE, N1_NOTE, SETTING_HELP,
    setting_help)
from .theme import Theme, tooltip_html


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
        if self.editor.variations:
            layout.addWidget(self._build_variations())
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
        self.count_button = self.button('Count now', self.count_contingencies, 'ghost', HELP_TEXTS['count_contingencies'])
        self.count_button.setVisible(callable(self.editor.contingencies))
        body.addWidget(self.contingency_note)
        body.addLayout(self.row(self.count_button))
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

    def _build_variations(self):
        """The network variations of the project as a tree of their folders, each with a tick box and its time axis."""
        frame, card = self.card()
        self.variation_note = self.label('', 'muted')
        self.variation_trees, self.variation_window = [], None
        self.variation_tree = tree = self.new_variation_tree()
        holder, self.variation_ranges = self.segments(
            ('Outage period', 'All stages'), lambda index: self.show_variation_range(index, tree),
            (HELP_TEXTS['variation_period'], HELP_TEXTS['variation_all']))
        trailing = self.qt.QtWidgets.QWidget()
        trailing.setLayout(self.row(self.variation_note, holder,
                                    self.button('Open in a window', self.open_variations, tip=HELP_TEXTS['variation_window']),
                                    stretch=False, spacing=12))
        self.card_title(card, 'Network variations', HELP_TEXTS['variations'], trailing)
        self.size_variations()
        self.show_variation_range(0, tree)
        card.addWidget(tree, 1)
        card.addLayout(self.legend(self.VARIATION_COLOURS))
        self.variation_note.setText(self.editor.variation_summary())
        return frame

    VARIATION_COLOURS = ((Theme.VARIATION, 'In force from its first stage on'),
                         (Theme.FAINT, 'Ignored in the topology, or not active (dashed)'), (Theme.OVERLAP, 'Planned outages'))

    def new_variation_tree(self):
        """A tree with every folder and variation; all of them show the ticks of the configuration."""
        tree = self.qt.VariationTree(self)
        self.tip(tree, HELP_TEXTS['variations'])
        flag = lambda name: self.qt.enum('ItemFlag.' + name)
        enabled, checkable = flag('ItemIsEnabled'), flag('ItemIsUserCheckable')
        role = self.qt.enum('ItemDataRole.UserRole')
        folders, below = {(): tree.invisibleRootItem()}, {}
        for row in self.editor.variations:
            for depth in range(1, len(row['folders']) + 1):
                below.setdefault(tuple(row['folders'][:depth]), []).extend(self.editor.stages_of(row['key']))
        for row in self.editor.variations:
            path = ()
            for name in row['folders']:
                parent, path = folders[path], path + (name,)
                if path not in folders:
                    folders[path] = tree.add_row(parent, name, sorted(below[path]), active=None)
                    folders[path].setFlags(enabled | checkable)
            stages = self.editor.stages_of(row['key'])
            item = tree.add_row(folders[path], row['name'] if row['active'] else row['name'] + ' (not active in the study case)',
                                stages, row['active'])
            self.tip_variation(item, row, stages)
            if row['active']:
                item.setFlags(enabled | checkable)
                item.setData(0, role, row['key'])
            else:
                item.setDisabled(True)
        tree.expandAll()
        self.tick_variations(tree)
        tree.itemChanged.connect(lambda item, _column: self.safe(lambda: self.apply_variations(tree, item))())
        self.variation_trees.append(tree)
        return tree

    def open_variations(self):
        """The same tree in a window of its own, with room for the time axis and controls to scale it."""
        if self.variation_window is not None:
            self.variation_window.raise_()
            self.variation_window.activateWindow()
            return
        widgets, qt = self.qt.QtWidgets, self.qt
        window = widgets.QDialog(self.window)
        window.setWindowTitle('Network variations')
        window.setWindowFlag(qt.enum('WindowType.WindowMaximizeButtonHint'), True)
        window.setStyleSheet('QDialog {{ background: {}; }}'.format(Theme.BACKGROUND))
        room = self.window.screen().availableGeometry() if hasattr(self.window, 'screen') else self.window.geometry()
        window.resize(round(room.width() * 0.9), round(room.height() * 0.85))
        layout = widgets.QVBoxLayout(window)
        tree = self.new_variation_tree()
        tree.stage_names = True
        tree.set_row_extra(6)
        holder, _buttons = self.segments(('Outage period', 'All stages'), lambda index: self.show_variation_range(index, tree),
                                         (HELP_TEXTS['variation_period'], HELP_TEXTS['variation_all']))
        height = widgets.QSlider(qt.enum('Orientation.Horizontal'))
        height.setRange(0, 40)
        height.setValue(tree.row_extra)
        height.setFixedWidth(120)
        height.valueChanged.connect(lambda value: tree.set_row_extra(value))
        layout.addLayout(self.row(
            holder, self.button('Zoom in', lambda: tree.zoom_time(0.6)), self.button('Zoom out', lambda: tree.zoom_time(1 / 0.6)),
            self.button('Whole axis', lambda: tree.view_time(*tree.whole)), self.label('Row height', 'muted'), height,
            self.button('Expand all', tree.expandAll), self.button('Collapse all', tree.collapseAll), spacing=10))
        layout.addWidget(tree, 1)
        bar = widgets.QScrollBar(qt.enum('Orientation.Horizontal'))
        layout.addWidget(bar)

        def show_place():
            # The bar in steps of 1/1000 of the whole axis; it only follows here and moves nothing.
            begin, end = tree.whole
            scale = 1000.0 / (end - begin)
            page = max(1, round((tree.last - tree.first) * scale))
            bar.blockSignals(True)
            bar.setRange(0, max(0, 1000 - page))
            bar.setPageStep(page)
            bar.setSingleStep(max(1, page // 10))
            bar.setValue(round((tree.first - begin) * scale))
            bar.blockSignals(False)

        def move(value):
            begin, end = tree.whole
            first = begin + value / 1000.0 * (end - begin)
            tree.view_time(first, first + tree.last - tree.first)
        tree.on_view = show_place
        bar.valueChanged.connect(move)
        legend = self.legend(self.VARIATION_COLOURS)
        legend.addWidget(self.button('Close', window.close))
        layout.addLayout(legend)
        layout.addWidget(self.label(HELP_TEXTS['variation_scale'], 'hint', wrap=True))
        tree.fit()
        self.show_variation_range(0, tree)

        def closed(*_args):
            self.variation_trees.remove(tree)
            self.variation_window = None
            window.deleteLater()
        window.finished.connect(closed)
        self.variation_window = window
        window.show()

    def tip_variation(self, item, row, stages):
        lines = [row['name'], '' if row['active'] else 'Not active in the study case: PowerFactory does not apply it.']
        lines += ['{}  {}'.format(_format_pf_time(moment) if moment >= DATED_FROM else 'from the beginning', name)
                  for moment, name in stages] or ['No expansion stage']
        for column in (0, 1):
            item.setToolTip(column, tooltip_html('\n'.join(filter(None, lines))))

    def show_variation_range(self, index, tree):
        """0: the time axis covers the planned outages, 1: also every expansion stage."""
        windows = self.editor.outage_windows()
        stages = [stage['time'] for stage in self.editor.stages]
        tree.set_axis(*variation_axis(windows, stages if index or not windows else ()), windows)

    def size_variations(self):
        """High enough for the first rows at this zoom; the rest scrolls."""
        if self.editor.variations:
            self.variation_tree.fit()
            rows = min(10, max(4, len(self.variation_tree.rows)))
            line = self.variation_tree.fontMetrics().height() + 10
            self.variation_tree.setMinimumHeight(line * (rows + 1) + 8)

    def tick_variations(self, tree):
        """Show the ticks of the configuration in `tree`."""
        ignored = self.editor.ignored_variations()
        tree.blockSignals(True)
        for item in tree.tickable():
            used = item.data(0, self.qt.enum('ItemDataRole.UserRole')) not in ignored
            item.setCheckState(0, self.qt.enum('CheckState.Checked' if used else 'CheckState.Unchecked'))
        tree.blockSignals(False)
        tree.follow()

    def apply_variations(self, tree, changed):
        """Take over the ticks of `tree` after `changed` was clicked, also into the other tree."""
        tree.follow(changed)
        unchecked = self.qt.enum('CheckState.Unchecked')
        ticks = [(item.data(0, self.qt.enum('ItemDataRole.UserRole')), item.checkState(0) != unchecked) for item in tree.tickable()]
        for used in (True, False):
            self.editor.set_variation_used([key for key, ticked in ticks if ticked == used], used)
        for other in self.variation_trees:
            if other is not tree:
                self.tick_variations(other)
        self.variation_note.setText(self.editor.variation_summary())
        self.timeline.set_items(*self.editor.timeline(self.selected))
        self.refresh_overview()

    def fill_variations(self):
        """Show the ticks of the configuration, e.g. after the saved one was loaded."""
        if self.editor.variations:
            for tree in self.variation_trees:
                self.tick_variations(tree)
            self.variation_note.setText(self.editor.variation_summary())

    def count_contingencies(self):
        self.editor.count_contingencies()
        self.count_button.setVisible(False)
        self.refresh_scope()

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
        self.show_dashboard()
        self.refresh_overview()

    def explain_methods(self):
        """The flowchart of every method, one tab each, in its own window over the case manager."""
        widgets = self.qt.QtWidgets
        window = widgets.QDialog(self.window)
        window.setWindowTitle('How n-1/(n-1)\' is calculated')
        window.setStyleSheet('QDialog {{ background: {}; }}'.format(Theme.BACKGROUND))
        window.resize(1220, 900)
        layout = widgets.QVBoxLayout(window)
        tabs = widgets.QTabWidget()
        for key, title, steps, ac_line, paragraphs in N1_METHODS:
            page = widgets.QWidget()
            column = widgets.QVBoxLayout(page)
            column.addWidget(self.scrolled(self.qt.MethodDiagram(steps, ac_line)), 1)
            column.addWidget(self.label('\n'.join(paragraphs), 'hint', wrap=True))
            tabs.addTab(page, title)
            if key == self.setting_value('n1_method'):
                tabs.setCurrentWidget(page)
        layout.addWidget(tabs, 1)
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
