"""Step 4 of the case manager: what will be calculated, and every problem and warning."""

from __future__ import annotations

from .texts import HELP_TEXTS


class StartPage:
    """The last look before the calculation; "Change" leads to the step a line comes from."""

    def _build_start_page(self, page):
        widgets, qt = self.qt.QtWidgets, self.qt
        layout = widgets.QVBoxLayout(page)
        layout.setContentsMargins(16, 14, 16, 10)
        split = widgets.QSplitter(qt.enum('Orientation.Vertical'))
        split.setChildrenCollapsible(False)
        split.setHandleWidth(10)
        summary, card = self.card()
        self.preview_button = self.button('Show details', self.toggle_preview, 'ghost', HELP_TEXTS['preview'])
        self.card_title(card, 'This will be calculated', trailing=self.preview_button)
        self.summary_grid = widgets.QGridLayout()
        self.summary_grid.setHorizontalSpacing(16)
        self.summary_grid.setVerticalSpacing(4)
        self.summary_grid.setColumnStretch(1, 1)
        self.summary_rows = []
        self.summary_box = widgets.QWidget()
        self.summary_box.setLayout(self.summary_grid)
        self.summary_grid.setContentsMargins(0, 0, 0, 0)
        self.summary_area = self.scrolled(self.summary_box)
        card.addWidget(self.summary_area, 1)
        self.case_preview = widgets.QTextBrowser()
        self.case_preview.setMinimumHeight(120)
        self.case_preview.hide()
        card.addWidget(self.case_preview, 1)
        problems, card = self.card(spacing=6)
        self.problem_count = self.pill('', 'neutral')
        self.card_title(card, 'Problems and warnings', trailing=self.problem_count)
        self.problem_table = qt.FilterTable(self, (
            ('level', 'Level', 92, False, ('error', 'warning')), ('where', 'Where', 160, False, None),
            ('problem', 'Problem', 600, True, None)), empty_text='No problems or warnings', pill_columns=('level',))
        self.problem_table.view.doubleClicked.connect(lambda index: self.safe(lambda: self.show_problem(index))())
        card.addWidget(self.problem_table, 1)
        split.addWidget(summary)
        split.addWidget(problems)
        split.setSizes([580, 420])
        layout.addWidget(split, 1)
        self.guide_parts.update(summary=summary, problems=problems)

    def toggle_preview(self):
        """The short lines or the complete plan of every case."""
        details = self.case_preview.isHidden()
        self.case_preview.setVisible(details)
        self.summary_area.setVisible(not details)
        self.preview_button.setText('Show summary' if details else 'Show details')

    def show_problem(self, index):
        """The whole text of a problem that does not fit into its row."""
        key = self.problem_table.key_at(index)
        for item, (_level, where, message) in self.problem_table.rows:
            if item == key:
                self.info(where, message)

    def refresh_start(self, problems):
        lines = self.editor.overview()
        while len(self.summary_rows) < len(lines):
            row = len(self.summary_rows)
            caption, value = self.label('', 'caption'), self.label('', wrap=True, selectable=True)
            change = self.button('Change', lambda row=row: self.show_page(self.summary_targets[row]), 'ghost')
            for column, widget in enumerate((caption, value, change)):
                self.summary_grid.addWidget(widget, row, column)
            self.summary_grid.setRowStretch(row, 0)
            self.summary_grid.setRowStretch(row + 1, 1)
            self.summary_rows.append((caption, value, change))
        changed = [self.setting_pages[key] for key in self.editor.settings_overrides() if key in self.setting_pages]
        self.summary_targets = [min(changed, default=self.PAGE_ADVANCED) if page == 'advanced' else self.PAGE_KEYS[page]
                                for page, _, _ in lines]
        for row, widgets in enumerate(self.summary_rows):
            for widget in widgets:
                widget.setVisible(row < len(lines))
            if row < len(lines):
                widgets[0].setText(lines[row][1])
                widgets[1].setText(lines[row][2])
        text = self.editor.calculation_preview()
        if text != self.case_preview.toPlainText():
            scroll = self.case_preview.verticalScrollBar().value()
            self.case_preview.setPlainText(text)
            self.case_preview.verticalScrollBar().setValue(scroll)
        self.problem_table.set_rows([(str(index), ('warning' if message.startswith('Warning:') else 'error', where, message))
                                     for index, (where, message) in enumerate(problems)])
        errors = sum(1 for _, message in problems if not message.startswith('Warning:'))
        self.problem_count.setText(str(len(problems)) if problems else 'none')
        self.set_property(self.problem_count, 'tone', 'danger' if errors else 'warning' if problems else 'success')
