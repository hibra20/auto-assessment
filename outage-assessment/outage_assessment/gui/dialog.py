"""Window of the case manager."""

from __future__ import annotations

import json

from .. import state as run_state
from ..config import N1_PRIME, N1_REFERENCE, PLAN_READY
from ..values import _counted, clip_text
from ..runtime.errors import OutageAssessmentError
from ..planning.case_config import (
    guide_seen, load_case_config, mark_guide_seen, save_case_config, validate_case_config)
from .page_advanced import AdvancedPage
from .page_calculation import CalculationPage
from .page_cases import CasesPage
from .page_report import ReportPage
from .page_start import StartPage
from .parts import DialogParts
from .settings_form import SettingsForm
from .tables import minimum_window_size, window_geometry
from .texts import GUIDE_STEPS, HELP_TEXTS
from .theme import Theme, indicator_images, stylesheet


# ---------------------------------------------------------------------------
# Case manager dialog (PyQt6 or PyQt5, Qt Widgets)
#
# Configuration only: the dialog reads the planned outages Outage Assessment already
# collected and edits a configuration dictionary. It writes nothing into
# PowerFactory. Every QDS starts after the dialog is closed.
# ---------------------------------------------------------------------------


class CaseManagerDialog(DialogParts, SettingsForm, CasesPage, CalculationPage, ReportPage, StartPage, AdvancedPage):
    """The PyQt window of the case manager; all state lives in a CaseEditor.

    Four steps on the left lead through the configuration: cases, calculation,
    evaluation and report, check and start. "Advanced" below them holds what is
    rarely needed. Every step can be opened at any time and says in one line how
    it stands; the calculation can be started from every step. Each page is a
    class of its own (page_*.py); this one owns the frame around them, the state
    line, saving, loading and starting. The window only configures the
    calculation; results are the PowerFactory result objects and the report.
    """

    PAGE_CASES, PAGE_CALCULATION, PAGE_REPORT, PAGE_START, PAGE_ADVANCED = range(5)
    PAGE_TITLES = ('Cases', 'Calculation', 'Evaluation and report', 'Check and start', 'Advanced')
    PAGE_KEYS = {'cases': PAGE_CASES, 'calculation': PAGE_CALCULATION, 'report': PAGE_REPORT, 'advanced': PAGE_ADVANCED}
    ZOOM_LEVELS = (75, 90, 100, 110, 125, 150, 175, 200)

    def __init__(self, qt, editor, config_path, user, damage=''):
        self.qt = qt
        self.editor = editor
        self.config_path = config_path
        self.user = user
        self.damage = damage  # why the saved configuration could not be read; '' when it could
        self.selected = None
        self.outcome = None
        self.zoom = 1.0
        self.family = ''
        self.images = None
        self.guide_parts, self.guide = {}, None
        self._init_settings()
        self.remember_saved()

    # --- window -----------------------------------------------------------------
    def build(self):
        with run_state.RUN_STATS.measure("case manager: build window"):
            self._build()

    def _build(self):
        qt = self.qt
        widgets = qt.QtWidgets
        self.window = window = qt.Window()
        window.setObjectName('OutageAssessmentCaseManager')
        window.on_reject = self.safe(self.on_escape)
        window.setWindowTitle('Outage Assessment - Case Manager')
        window.setAttribute(qt.enum('WidgetAttribute.WA_QuitOnClose'), False)
        window.setWindowFlags(window.windowFlags() | qt.enum('WindowType.WindowMaximizeButtonHint')
                              | qt.enum('WindowType.WindowMinimizeButtonHint'))
        try:
            families = set(qt.QtGui.QFontDatabase.families())  # PyQt6: static
        except TypeError:
            families = set(qt.QtGui.QFontDatabase().families())  # PyQt5: needs an instance
        self.family = next((name for name in Theme.FONT_FAMILIES if name in families), '')
        self.apply_style()
        screen = qt.QtWidgets.QApplication.primaryScreen()
        area = screen.availableGeometry() if screen is not None else qt.QtCore.QRect(0, 0, 1366, 768)
        size, _, _ = window_geometry(area.width(), area.height(), share=0.9, largest=(1560, 940)).partition('+')
        width, height = (int(value) for value in size.split('x'))
        window.resize(width, height)
        window.setMinimumSize(*minimum_window_size(area.width(), area.height()))
        outer = widgets.QVBoxLayout(window)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_masthead())
        middle = widgets.QHBoxLayout()
        middle.setSpacing(0)
        middle.addWidget(self._build_steps())
        self.pages = widgets.QStackedWidget()
        for build in (self._build_cases_page, self._build_calculation_page, self._build_report_page,
                      self._build_start_page, self._build_advanced_page):
            page = widgets.QWidget()
            page.setObjectName('page')
            self.pages.addWidget(page)
            build(page)
        middle.addWidget(self.pages, 1)
        outer.addLayout(middle, 1)
        outer.addWidget(self._build_footer())
        self._bind_window_keys()
        self.fill_settings()
        self.refresh_scope()
        self.show_page(self.PAGE_CASES)
        ids = self.editor.case_ids()
        self.refresh_all(ids[0] if ids else None)
        qt.QtCore.QTimer.singleShot(0, self.safe(self.place_dividers))
        qt.QtCore.QTimer.singleShot(0, self.safe(self.welcome))
        if self.editor.dashboard_export():
            qt.QtCore.QTimer.singleShot(0, self.safe(self.read_dashboard))

    def welcome(self):
        """Once the window is open: a saved configuration that could not be read, then the tour for a new user."""
        if self.damage:
            self.error('Saved configuration', '{}\n\nThe case manager opens without cases. The file stays as it is until you '
                       'save; before it is replaced, a copy of it is kept beside it.'.format(self.damage))
        if not guide_seen():
            # After the window is shown and the dividers are placed, so that the frames are where they are drawn.
            self.qt.QtCore.QTimer.singleShot(250, self.safe(self.open_guide))

    def apply_style(self):
        if self.images is None:
            try:
                self.images = indicator_images(self.qt)
            except Exception:
                self.images = {}  # Qt then draws its own indicators
        self.window.setStyleSheet(stylesheet(self.zoom, self.family, self.images))

    # --- steps --------------------------------------------------------------------
    def _build_masthead(self):
        widgets = self.qt.QtWidgets
        masthead = widgets.QFrame()
        masthead.setObjectName('masthead')
        layout = widgets.QHBoxLayout(masthead)
        layout.setContentsMargins(24, 12, 20, 12)
        layout.setSpacing(8)
        layout.addWidget(self.label('Outage Assessment', 'brand'))
        layout.addSpacing(10)
        self.saved_label = self.label('', 'pageHint')
        self.tip(self.saved_label, 'Configuration file of this project:\n{}'.format(self.config_path))
        layout.addWidget(self.saved_label, 1)
        for text, command, tip in (('Save', self.save, HELP_TEXTS['save']), ('Load', self.load_saved, HELP_TEXTS['load']),
                                   ('?', self.open_guide, 'Guided tour: what this window does and how to use it')):
            layout.addWidget(self.button(text, command, 'masthead', tip))
        return masthead

    def _build_steps(self):
        """The steps on the left: number, title and a line that says how the step stands. Any step at any time."""
        widgets, qt = self.qt.QtWidgets, self.qt
        rail = widgets.QFrame()
        rail.setObjectName('rail')
        layout = widgets.QVBoxLayout(rail)
        layout.setContentsMargins(10, 14, 10, 12)
        layout.setSpacing(4)
        group = widgets.QButtonGroup(rail)
        group.setExclusive(True)
        self.rail, self.steps = rail, []
        for index, title in enumerate(self.PAGE_TITLES):
            step = self.button('', lambda index=index: self.show_page(index), 'step')
            step.setCheckable(True)
            step.setAccessibleName(title)
            row = widgets.QHBoxLayout(step)
            row.setContentsMargins(10, 6, 8, 6)
            row.setSpacing(10)
            badge = self.label(str(index + 1) if index < self.PAGE_ADVANCED else '+', 'stepNumber')
            badge.setAlignment(qt.enum('AlignmentFlag.AlignCenter'))
            texts = widgets.QVBoxLayout()
            texts.setSpacing(1)
            name, status = self.label(title, 'stepTitle'), self.label('', 'stepStatus')
            texts.addStretch(1)
            texts.addWidget(name)
            texts.addWidget(status)
            texts.addStretch(1)
            row.addWidget(badge, 0, qt.enum('AlignmentFlag.AlignVCenter'))
            row.addLayout(texts, 1)
            for part in (badge, name, status):
                part.setAttribute(qt.enum('WidgetAttribute.WA_TransparentForMouseEvents'))
            if index == self.PAGE_ADVANCED:
                layout.addStretch(1)
            layout.addWidget(step)
            group.addButton(step)
            self.steps.append((step, badge, name, status))
        self.guide_parts['advanced'] = self.steps[self.PAGE_ADVANCED][0]
        self.size_steps()
        return rail

    def size_steps(self):
        self.rail.setFixedWidth(round(216 * self.zoom))
        for step, badge, _name, _status in self.steps:
            step.setFixedHeight(round(56 * self.zoom))
            badge.setFixedSize(round(24 * self.zoom), round(24 * self.zoom))

    def show_page(self, index):
        self.pages.setCurrentIndex(index)
        for position, (step, badge, _name, _status) in enumerate(self.steps):
            step.setChecked(position == index)
            self.set_property(badge, 'active', position == index)
        self.back_button.setEnabled(index > 0)
        self.next_button.setEnabled(index < self.PAGE_START)

    def go(self, direction):
        """Back and Next; from Advanced, Back returns to the last step."""
        index = self.pages.currentIndex()
        self.show_page(max(0, min(self.PAGE_START, index + direction)))

    def _build_footer(self):
        widgets = self.qt.QtWidgets
        footer = widgets.QFrame()
        footer.setObjectName('footer')
        layout = widgets.QHBoxLayout(footer)
        layout.setContentsMargins(20, 10, 20, 12)
        layout.setSpacing(8)
        layout.addWidget(self.button('Cancel', self.cancel, tip=HELP_TEXTS['cancel']))
        self.status_line = self.button('', lambda: self.show_page(self.PAGE_START), 'statusLine', HELP_TEXTS['status_line'])
        self.status_line.setSizePolicy(self.qt.enum('Policy.Ignored', widgets.QSizePolicy),
                                       self.qt.enum('Policy.Preferred', widgets.QSizePolicy))
        layout.addWidget(self.status_line, 1)
        self.back_button = self.button('Back', lambda: self.go(-1))
        self.next_button = self.button('Next', lambda: self.go(1))
        start = self.button('Start calculation', self.start, 'primary', HELP_TEXTS['start'])
        for button in (self.back_button, self.next_button, start):
            layout.addWidget(button)
        self.guide_parts['start'] = start
        return footer

    # --- guided tour and keys ------------------------------------------------------
    def open_guide(self):
        if self.guide is None:
            self.guide_return = self.pages.currentIndex()
            self.guide = self.qt.GuideOverlay(self.window, GUIDE_STEPS, self.guide_target, self.guide_closed)
            self.guide.next_button.setFocus()

    def guide_target(self, step):
        part, page = step[0], step[1]
        self.show_page(page)
        layout = self.pages.currentWidget().layout()
        if layout is not None:
            layout.activate()
        return self.guide_parts.get(part)

    def guide_closed(self):
        """Finished or skipped: remembered, so that the tour only comes back through "?"."""
        self.guide = None
        mark_guide_seen()
        self.show_page(self.guide_return)

    def _bind_window_keys(self):
        """Bind window shortcuts. Qt maps Ctrl to Command on macOS."""
        qt = self.qt
        sequence = qt.QtGui.QKeySequence
        for keys, command in ((('Ctrl+N',), self.new_case), (('Ctrl+S',), self.save), (('Ctrl+O',), self.load_saved),
                              (('Ctrl+Return', 'Ctrl+Enter'), self.start), (('Ctrl+F',), self.focus_search),
                              (('Ctrl++', 'Ctrl+='), lambda: self.step_zoom(1)), (('Ctrl+-',), lambda: self.step_zoom(-1)),
                              (('Ctrl+0',), lambda: self.set_zoom(100))):
            for key in keys:
                shortcut = qt.QShortcut(sequence(key), self.window)
                # Not while the guided tour covers the window: Ctrl+Enter would start the calculation behind it.
                shortcut.activated.connect(self.safe(lambda command=command: None if self.guide else command()))

    def step_zoom(self, direction):
        current = round(self.zoom * 100)
        choices = [value for value in self.ZOOM_LEVELS if (value > current if direction > 0 else value < current)]
        self.set_zoom((min(choices) if direction > 0 else max(choices)) if choices else current)

    def set_zoom(self, percent):
        """Session-only display scaling, independent of OS DPI and saved settings."""
        percent = max(75, min(200, int(str(percent).rstrip('%'))))
        self.zoom = percent / 100.0
        self.apply_style()

        def resize():
            # After the style sheet has re-polished the fonts, so the metrics are current.
            for table in self.tables():
                table.apply_zoom()
            self.timeline.set_items(self.timeline.items, self.timeline.overlaps)
            self.size_variations()
            self.size_steps()
        self.qt.QtCore.QTimer.singleShot(0, self.safe(resize))

    def tables(self):
        return self.case_table, self.outage_table, self.problem_table, self.rule_table

    # --- showing the editor state ---------------------------------------------------
    def refresh_all(self, select=None):
        self.refresh_cases(select)
        self.refresh_selected()

    def refresh_overview(self):
        """Everything that follows from the whole configuration: the pages, the steps and the status line."""
        with run_state.RUN_STATS.measure("case manager: refresh after an edit"):
            problems = self.editor.problem_rows()
            self.refresh_calculation()
            self.refresh_advanced()
            self.refresh_start(problems)
            self.refresh_topology()
            self.refresh_state()

    def refresh_state(self):
        """The line below each step, the status line and whether the configuration is saved."""
        problems, invalid = self.editor.problem_rows(), self.invalid_settings()
        errors = sum(1 for _, message in problems if not message.startswith('Warning:'))
        warnings = len(problems) - errors
        found = ', '.join(text for number, text in (
            (errors, _counted(errors, 'problem', 'problems')), (warnings, _counted(warnings, 'warning', 'warnings')))
            if number) or 'no problems'
        statuses = self.editor.case_statuses()
        cases = '{} of {} ready'.format(sum(1 for status in statuses.values() if status == 'ready'), len(statuses)) \
            if statuses else 'no case yet'
        chosen = [name for name, item in (("n-0/(n-0)'", 'n-0'), (N1_REFERENCE, N1_REFERENCE), (N1_PRIME, N1_PRIME))
                  if item in self.editor.config['assessments']]
        texts = [cases, ' + '.join(chosen)] + [self._changed_text(page) for page in (self.PAGE_REPORT,)] + [
            found, self._changed_text(self.PAGE_ADVANCED)]
        tones = ['warning' if any(status == 'not calculated' for status in statuses.values()) else '', '', '',
                 'danger' if errors else 'warning' if warnings else '', '']
        for index, (_step, _badge, _name, status) in enumerate(self.steps):
            wrong = [key for key in invalid if self.setting_pages[key] == index]
            status.setText(_counted(len(wrong), 'invalid entry', 'invalid entries') if wrong else texts[index])
            self.set_property(status, 'tone', 'danger' if wrong else tones[index])
        self.status_line.setText('  \u00b7  '.join(['Cases: ' + cases, ' + '.join(chosen), found] + (
            [_counted(len(invalid), 'invalid entry', 'invalid entries')] if invalid else [])))
        self.set_property(self.status_line, 'problem', bool(errors or invalid))
        revision = int(self.editor.config.get('revision') or 0)
        saved = 'Saved configuration, revision {}'.format(revision) if revision else 'Not saved yet'
        self.saved_label.setText(saved + (' \u00b7 unsaved changes' if revision and self._saved != self._snapshot() else ''))

    def _changed_text(self, page):
        count = sum(1 for key in self.editor.settings_overrides()
                    if self.setting_pages.get(key, self.PAGE_REPORT if key == 'monitoring_grids' else None) == page)
        return _counted(count, 'changed setting', 'changed settings') if count else 'all defaults'

    def _snapshot(self):
        return json.dumps(self.editor.config, sort_keys=True)

    def remember_saved(self):
        self._saved = self._snapshot()

    # --- save, load, start -----------------------------------------------------------
    def finish_editing(self):
        """Apply an open edit, e.g. before saving or starting."""
        focus = self.qt.QtWidgets.QApplication.focusWidget()
        if focus is self.case_description:
            self.apply_description()
        self.apply_study_name()
        self.apply_html_folder()
        self.apply_dashboard_places()
        view = self.case_table.view
        if view.state() == self.qt.enum('State.EditingState', self.qt.QtWidgets.QAbstractItemView):
            view.setFocus()  # commits the open name editor

    def save(self):
        self.finish_editing()
        if not self.settings_ready('Save configuration'):
            return
        problems = validate_case_config(self.editor.config)
        if problems:
            self.error('Save configuration', '\n'.join(problems))
            return
        try:
            stored = save_case_config(self.config_path, self.editor.config, self.user)
        except (OSError, OutageAssessmentError) as exc:
            self.error('Save configuration', str(exc))
            return
        self.remember_saved()
        self.refresh_state()
        kept = stored.get('damaged_copy')
        self.info('Save configuration', 'Saved revision {} to\n{}'.format(stored['revision'], self.config_path) + (
            '\n\nThe damaged file was kept as\n{}'.format(kept) if kept else ''))

    def load_saved(self):
        try:
            saved = load_case_config(self.config_path)
        except OutageAssessmentError as exc:
            self.error('Load saved configuration', str(exc))
            return
        if saved is None:
            self.info('Load saved configuration', 'No saved configuration exists yet at\n{}'.format(self.config_path))
            return
        if not self.ask('Load saved configuration', 'Replace the cases on screen by the saved revision {}?'.format(
                saved.get('revision'))):
            return
        self.editor.load(saved)
        self.fill_assessments()
        self.fill_variations()
        self.fill_log_level()
        self.fill_html_report()
        self.fill_dashboard()
        self.fill_study_name()
        self._open_lists.clear()
        self.fill_settings()
        self.refresh_scope()
        for table in self.tables():
            table.clear_filters()
        ids = self.editor.case_ids()
        self.refresh_all(ids[0] if ids else None)
        self.remember_saved()
        self.refresh_state()

    def start(self):
        """Check the configuration and hand it to Outage Assessment; the calculation starts after the window closes."""
        self.finish_editing()
        if not self.settings_ready('Start calculation'):
            return
        problem = self.editor.set_assessments(self.n0_check.isChecked(), self.n1_check.isChecked(),
                                              self.n1_prime_check.isChecked())
        problems = ([problem] if problem else []) + validate_case_config(self.editor.config)
        if problems:
            self.error('Start calculation', '\n'.join(problems))
            return
        request = self.editor.request()
        ready = [plan for plan in request['cases'] if plan['status'] == PLAN_READY]
        blocked = [plan for plan in request['cases'] if plan['status'] != PLAN_READY]
        if not ready and not self.ask('Start calculation', self.editor.nothing_ready_text(request)):
            return
        if blocked and ready and not self.ask(
                'Start calculation', '{} case(s) cannot be calculated and will be reported with their reason:\n{}\n\n'
                'Continue?'.format(len(blocked), '\n'.join('{}: {}'.format(self.editor.case_label(plan['id']),
                                                                         clip_text(plan['reason'], 140))
                                                         for plan in blocked[:5]))):
            return
        self.outcome = dict(self.editor.config)
        if self.editor.evaluate_stamp:
            # Only for this run, never saved: re-evaluate a kept run instead of calculating.
            self.outcome['evaluate_stamp'] = self.editor.evaluate_stamp
        self.window.done_now(1)

    def on_escape(self):
        # Escape and the window's close button cancel; an open name editor handles its own Escape first.
        if self.guide is not None:
            self.guide.finish()
            return
        self.cancel()

    def cancel(self):
        self.outcome = None
        self.window.done_now(0)

    def run(self):
        """Show the window modally; PowerFactory waits until it is closed."""
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()
        execute = getattr(self.window, 'exec', None) or self.window.exec_
        execute()
