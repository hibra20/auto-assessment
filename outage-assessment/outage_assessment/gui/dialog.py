"""Window of the case manager."""

from __future__ import annotations

from .. import state as run_state
from ..config import MAX_CASES, N1_METHOD_CHOICES, N1_METHOD_P, N1_PRIME, N1_REFERENCE, PLAN_READY
from ..values import _counted, clip_text, format_limit
from ..runtime.errors import OutageAssessmentError
from ..settings import (
    CATEGORY_EVALUATION, NOT_VERIFIED, SETTINGS, SETTINGS_BY_KEY, SOURCE_USER, parse_setting, setting_source)
from ..runtime.logger import LOG_LEVELS, LOG_LEVEL_LABELS
from ..planning.topology import TOPOLOGY_ALL, topology_segment_text, topology_timeline
from ..planning.case_config import (
    guide_seen, load_case_config, mark_guide_seen, save_case_config, validate_case_config)
from .texts import (
    COLUMN_HELP, FLOW_KINDS, FLOW_LEGEND, GUIDE_STEPS, HELP_TEXTS, MARK_FIXED, MARK_FREE, MARK_IN_CASE, N1_METHODS,
    N1_METHODS_NOTE, N1_NOTE, RULE_LABELS, SETTINGS_INTRO, SETTING_HELP, setting_help)
from .tables import minimum_window_size, window_geometry
from .theme import STATUS_TONES, Theme, indicator_images, stylesheet, tooltip_html
from .widgets import _enum_int


# ---------------------------------------------------------------------------
# Case manager dialog (PyQt6 or PyQt5, Qt Widgets)
#
# Configuration only: the dialog reads the planned outages Outage Assessment already
# collected and edits a configuration dictionary. It writes nothing into
# PowerFactory. Every QDS starts after the dialog is closed.
# ---------------------------------------------------------------------------


class CaseManagerDialog:
    """The PyQt window of the case manager; all state lives in a CaseEditor.

    Two pages, chosen in the masthead. "Case Manager": left to right every
    available planned outage, the planned outages of the selected case and the
    planning cases; below them the timeline, the calculation choice (n-0, n-1,
    (n-1)'), the problems and a collapsible calculation preview. "Settings":
    network scope, limits, classification, report and run, contingency
    analysis (read only), the QDS time base (read only) and the fixed background
    outages and rules. A status line and the action bar stay visible on both
    pages. Every table sorts and filters per column. The window only configures
    the calculation; results are the PowerFactory result objects and the report.
    """

    TAB_CASES, TAB_SETTINGS = 'Case Manager', 'Settings'
    SETTINGS_PAGES = (('Network scope', ('Network scope',)), ('Limits', ('Thermal limits', 'Voltage limits')),
                      ('Classification', ('Classification',)), ('Report and run', ('Report', 'Run')),
                      ('Contingency analysis', ('Contingency analysis',)))
    PAGE_TIME, PAGE_FIXED = 'QDS time base', 'Fixed background & rules'
    ZOOM_LEVELS = (75, 90, 100, 110, 125, 150, 175, 200)

    def __init__(self, qt, editor, config_path, user):
        self.qt = qt
        self.editor = editor
        self.config_path = config_path
        self.user = user
        self.selected = None
        self.outcome = None
        self.zoom = 1.0
        self.family = ''
        self.preview_visible = False
        self.images = None
        # Settings page: input, source pill and message label per setting.
        self.setting_inputs, self.setting_sources, self.setting_messages = {}, {}, {}
        self._preview_rows = []
        self._case_preview_text = None
        self._filling = False

    # --- small helpers ------------------------------------------------------------
    def safe(self, callback):
        """A slot that shows an exception instead of letting PyQt end the host process."""
        def slot(*_args):
            try:
                return callback()
            except Exception as exc:
                self.report_error(type(exc), exc, None)
        return slot

    def report_error(self, kind, value, _trace):
        try:
            self.qt.QtWidgets.QMessageBox.critical(self.window, 'Outage Assessment Case Manager',
                                                   '{}: {}'.format(kind.__name__, value))
        except Exception:
            pass

    def tip(self, widget, text):
        widget.setToolTip(tooltip_html(text))
        return widget

    def info(self, title, text, parent=None):
        self.qt.QtWidgets.QMessageBox.information(parent or self.window, title, text)

    def error(self, title, text, parent=None):
        self.qt.QtWidgets.QMessageBox.critical(parent or self.window, title, text)

    def ask(self, title, text):
        box = self.qt.QtWidgets.QMessageBox
        yes, no = self.qt.enum('StandardButton.Yes', box), self.qt.enum('StandardButton.No', box)
        return box.question(self.window, title, text, yes | no, no) == yes

    def label(self, text='', name=None, wrap=False, selectable=False):
        widget = self.qt.QtWidgets.QLabel(text)
        if name:
            widget.setObjectName(name)
        widget.setWordWrap(wrap)
        if selectable:
            widget.setTextInteractionFlags(self.qt.enum('TextInteractionFlag.TextSelectableByMouse'))
        return widget

    def button(self, text, callback, name=None, tip=None):
        widget = self.qt.QtWidgets.QPushButton(text)
        if name:
            widget.setObjectName(name)
        widget.setAutoDefault(False)
        widget.setCursor(self.qt.enum('CursorShape.PointingHandCursor'))
        widget.clicked.connect(self.safe(callback))
        if tip:
            self.tip(widget, tip)
        return widget

    def pill(self, text, tone='neutral'):
        widget = self.label(text, 'pill')
        widget.setProperty('tone', tone)
        return widget

    def set_property(self, widget, name, value):
        """Change a dynamic property and let the style sheet see it."""
        if widget.property(name) != value:
            widget.setProperty(name, value)
            widget.style().unpolish(widget)
            widget.style().polish(widget)

    def card(self, spacing=8, margins=16):
        frame = self.qt.QtWidgets.QFrame()
        frame.setObjectName('card')
        layout = self.qt.QtWidgets.QVBoxLayout(frame)
        layout.setContentsMargins(margins, margins - 2, margins, margins)
        layout.setSpacing(spacing)
        return frame, layout

    def card_title(self, layout, text, tip=None, trailing=None):
        row = self.qt.QtWidgets.QHBoxLayout()
        row.setSpacing(8)
        title = self.label(text, 'cardTitle')
        if tip:
            self.tip(title, tip)
        row.addWidget(title)
        row.addStretch(1)
        if trailing is not None:
            row.addWidget(trailing)
        layout.addLayout(row)
        return title

    def row(self, *widgets, stretch=True, spacing=6):
        layout = self.qt.QtWidgets.QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(spacing)
        for widget in widgets:
            layout.addWidget(widget)
        if stretch:
            layout.addStretch(1)
        return layout

    def scrolled(self, widget):
        area = self.qt.QtWidgets.QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(self.qt.enum('Shape.NoFrame', self.qt.QtWidgets.QFrame))
        widget.setObjectName('scrollBody')
        area.setWidget(widget)
        return area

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
        size, _, _ = window_geometry(area.width(), area.height(), share=0.86, largest=(1440, 900)).partition('+')
        width, height = (int(value) for value in size.split('x'))
        window.resize(width, height)
        window.setMinimumSize(*minimum_window_size(area.width(), area.height()))
        outer = widgets.QVBoxLayout(window)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.guide_parts, self.guide = {}, None
        outer.addWidget(self._build_masthead())
        self.pages = widgets.QStackedWidget()
        cases_page, settings_page = widgets.QWidget(), widgets.QWidget()
        for page in (cases_page, settings_page):
            page.setObjectName('page')
            self.pages.addWidget(page)
        outer.addWidget(self.pages, 1)
        self._build_case_manager(cases_page)
        self._build_settings(settings_page)
        outer.addWidget(self._build_footer())
        self._bind_window_keys()
        self.show_page(0)
        ids = self.editor.case_ids()
        self.refresh_all(ids[0] if ids else None)
        qt.QtCore.QTimer.singleShot(0, self.safe(self.place_dividers))
        if not guide_seen():
            # After the window is shown and the dividers are placed, so that the frames are where they are drawn.
            qt.QtCore.QTimer.singleShot(250, self.safe(self.open_guide))

    def apply_style(self):
        if self.images is None:
            try:
                self.images = indicator_images(self.qt)
            except Exception:
                self.images = {}  # Qt then draws its own indicators
        self.window.setStyleSheet(stylesheet(self.zoom, self.family, self.images))

    def _build_masthead(self):
        widgets, qt = self.qt.QtWidgets, self.qt
        masthead = widgets.QFrame()
        masthead.setObjectName('masthead')
        layout = widgets.QHBoxLayout(masthead)
        layout.setContentsMargins(24, 14, 20, 14)
        layout.setSpacing(16)
        brand = widgets.QVBoxLayout()
        brand.setSpacing(2)
        brand.addWidget(self.label('Outage Assessment', 'brand'))
        layout.addLayout(brand)
        divider = widgets.QFrame()
        divider.setFixedWidth(1)
        divider.setStyleSheet('background: #23395B;')
        layout.addWidget(divider)
        titles = widgets.QVBoxLayout()
        titles.setSpacing(2)
        self.page_title = self.label('Planning case manager', 'pageTitle')
        self.page_hint = self.label('Build independent cases. Check the settings. Start the calculation.', 'pageHint',
                                    wrap=True)
        titles.addWidget(self.page_title)
        titles.addWidget(self.page_hint)
        layout.addLayout(titles, 1)
        self.nav = []
        tabs = widgets.QHBoxLayout()
        tabs.setSpacing(4)
        group = widgets.QButtonGroup(masthead)
        group.setExclusive(True)
        for index, text in enumerate((self.TAB_CASES, self.TAB_SETTINGS)):
            button = widgets.QPushButton(text)
            button.setObjectName('navTab')
            button.setCheckable(True)
            button.setAutoDefault(False)
            button.setCursor(qt.enum('CursorShape.PointingHandCursor'))
            button.clicked.connect(self.safe(lambda index=index: self.show_page(index)))
            group.addButton(button)
            tabs.addWidget(button)
            self.nav.append(button)
        self.nav_group = group
        self.guide_parts['settings'] = self.nav[1]
        layout.addLayout(tabs)
        layout.addWidget(self.button('?', self.open_guide, tip='Guided tour: what this window does and how to use it'))
        return masthead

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

    def show_page(self, index):
        self.pages.setCurrentIndex(index)
        self.nav[index].setChecked(True)
        settings = index == 1
        self.page_title.setText('Settings' if settings else 'Planning case manager')
        self.page_hint.setText('Configure network scope, evaluation limits and calculation settings.' if settings else
                               'Build independent cases. Check the settings. Start the calculation.')

    def _build_topology(self):
        """A slim strip: when the planned topology changes, for all outages or for the selected case."""
        widgets = self.qt.QtWidgets
        frame, card = self.card(spacing=4)
        row = widgets.QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(self.label('Topology', 'cardTitle'))
        self.topology_scope = widgets.QComboBox()
        self.topology_scope.addItems([TOPOLOGY_ALL, 'Selected case'])
        self.topology_scope.currentIndexChanged.connect(lambda *_args: self.safe(self.refresh_topology)())
        self.tip(self.topology_scope, 'Planned topology from outage windows and expansion stages. Switching by '
                                      'characteristics, scripts or events is not included. Click a block for details.')
        row.addWidget(self.topology_scope)
        self.topology_strip = self.qt.TopologyStrip(self.safe(self.show_segment))
        row.addWidget(self.topology_strip, 1)
        self.topology_count = self.pill('', 'primary')
        row.addWidget(self.topology_count, 0, self.qt.enum('AlignmentFlag.AlignVCenter'))
        card.addLayout(row)
        card.setContentsMargins(14, 8, 14, 6)
        frame.setFixedHeight(64)
        return frame

    def refresh_topology(self):
        records = self.editor.records
        if self.topology_scope.currentIndex() == 1:
            case = self.editor.case(self.selected)
            keys = set(case['outages']) if case else set()
            records = [record for record in records if record['key'] in keys]
        self.topology = topology_timeline(records, self.editor.stages)
        self.topology_strip.set_segments(self.topology['segments'])
        self.topology_count.setText('{} changes, {} different states'.format(self.topology['changes'],
                                                                            self.topology['states']))

    def show_segment(self, index):
        self.info('Planned topology', topology_segment_text(self.topology['segments'], index))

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

    def _build_footer(self):
        widgets = self.qt.QtWidgets
        footer = widgets.QFrame()
        footer.setObjectName('footer')
        layout = widgets.QHBoxLayout(footer)
        layout.setContentsMargins(20, 10, 20, 12)
        layout.setSpacing(8)
        layout.addWidget(self.button('Save configuration', self.save, tip=HELP_TEXTS['save']))
        layout.addWidget(self.button('Load saved configuration', self.load_saved, tip=HELP_TEXTS['load']))
        self.status_line = self.button('', lambda: self.show_page(0), 'statusLine', HELP_TEXTS['status_line'])
        self.status_line.setSizePolicy(self.qt.enum('Policy.Ignored', widgets.QSizePolicy),
                                       self.qt.enum('Policy.Preferred', widgets.QSizePolicy))
        layout.addWidget(self.status_line, 1)
        layout.addWidget(self.button('Cancel', self.cancel, tip=HELP_TEXTS['cancel']))
        start = self.button('Start calculation', self.start, 'primary', HELP_TEXTS['start'])
        self.guide_parts['start'] = start
        layout.addWidget(start)
        return footer

    def place_dividers(self):
        """Start with available outages : case outages : cases = 40 : 33 : 27; the engineer can drag them."""
        width = max(self.panes.width(), 300)
        self.panes.setSizes([int(width * 0.40), int(width * 0.33), int(width * 0.27)])
        height = max(self.case_split.height(), 300)
        self.case_split.setSizes([int(height * 0.66), int(height * 0.34)])
        height = max(self.centre_split.height(), 200)
        self.centre_split.setSizes([int(height * 0.55), int(height * 0.45)])

    def _bind_window_keys(self):
        """Window shortcuts; Qt maps Ctrl to Command on macOS. See KEYBOARD_SHORTCUTS."""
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
        self.qt.QtCore.QTimer.singleShot(0, self.safe(resize))

    def tables(self):
        return (self.case_table, self.member_table, self.available_table, self.problem_table, self.fixed_table,
                self.rule_table)

    # --- page "Case Manager" -----------------------------------------------------
    def _build_case_manager(self, page):
        widgets, qt = self.qt.QtWidgets, self.qt
        layout = widgets.QVBoxLayout(page)
        layout.setContentsMargins(16, 14, 16, 10)
        self.case_split = widgets.QSplitter(qt.enum('Orientation.Vertical'))
        self.case_split.setChildrenCollapsible(False)
        self.case_split.setHandleWidth(10)
        self.panes = widgets.QSplitter(qt.enum('Orientation.Horizontal'))
        self.panes.setChildrenCollapsible(False)
        self.panes.setHandleWidth(10)
        # Left to right the way an outage travels: available, into the case, the cases.
        for part, build in (('available', self._build_available), ('members', self._build_case_outages),
                            ('cases', self._build_cases)):
            frame, card = self.card()
            build(card)
            self.panes.addWidget(frame)
            self.guide_parts[part] = frame
        self.case_split.addWidget(self.panes)
        self.case_split.addWidget(self._build_calculation())
        layout.addWidget(self.case_split, 1)
        topology = self._build_topology()
        self.guide_parts['topology'] = topology
        layout.addWidget(topology)

    def _build_available(self, card):
        self.card_title(card, 'Available planned outages', HELP_TEXTS['planned_outages'])
        self.available_table = self.qt.FilterTable(self, (
            ('mark', 'In case', 78, False, (('in case', MARK_IN_CASE), ('free', MARK_FREE), ('fixed', MARK_FIXED))),
            ('fs', 'Planned outage', 140, True, None), ('equipment', 'Equipment', 110, True, None),
            ('start', 'Start', 128, False, None), ('end', 'End', 128, False, None), ('days', 'Days', 62, False, None),
            ('status', 'Status', 150, False, ('in simulated period', 'Ignored in PowerFactory'))),
            tips={'mark': COLUMN_HELP['mark'], 'status': COLUMN_HELP['outage_status']},
            empty_text='No planned outages available', check_column=0, pill_columns=('status',),
            tint=lambda cells: Theme.PRIMARY_SOFT if cells[0] == MARK_IN_CASE else None,
            muted=lambda cells: cells[0] == MARK_FIXED)
        card.addWidget(self.available_table, 1)
        view = self.available_table.view
        view.clicked.connect(lambda index: self.safe(lambda: self.on_available_click(index))())
        view.doubleClicked.connect(lambda index: self.safe(lambda: self.on_available_double_click(index))())
        self.qt.KeyFilter(view, {'Space': lambda: self.toggle_outage(self.available_table.current()),
                                 'Return|Enter': self.add_selected})
        card.addLayout(self.row(self.button('Add to case', self.add_selected, 'primary', HELP_TEXTS['add']),
                                self.button('Set as fixed background', self.fix_selected, tip=HELP_TEXTS['fix']),
                                self.button('Details', lambda: self.show_details(self.available_table),
                                            tip=HELP_TEXTS['details'])))
        card.addWidget(self.label('Tick to add an outage to the selected case; untick to remove it. '
                                  '"Add to case" or Enter adds all selected rows.', 'hint', wrap=True))

    def _build_case_outages(self, card):
        widgets = self.qt.QtWidgets
        self.case_title = self.label('', 'cardTitle', wrap=True)
        card.addWidget(self.case_title)
        self.case_description = widgets.QLineEdit()
        self.case_description.setObjectName('description')
        self.case_description.setPlaceholderText('Add a description...')
        self.tip(self.case_description, 'Click to write or change the description of the case: Enter or a click '
                                        'elsewhere applies, Escape restores it.')
        self.case_description.editingFinished.connect(self.safe(self.apply_description))
        self.qt.KeyFilter(self.case_description, {'Escape': self.revert_description})
        card.addWidget(self.case_description)
        self.counts_label = self.label('', 'muted', wrap=True)
        card.addWidget(self.counts_label)
        self.centre_split = widgets.QSplitter(self.qt.enum('Orientation.Vertical'))
        self.centre_split.setChildrenCollapsible(False)
        self.centre_split.setHandleWidth(12)
        members = widgets.QWidget()
        member_layout = widgets.QVBoxLayout(members)
        member_layout.setContentsMargins(0, 0, 0, 0)
        member_layout.setSpacing(8)
        self.member_table = self.qt.FilterTable(self, (
            ('fs', 'Planned outage', 170, True, None), ('equipment', 'Equipment', 160, True, None),
            ('start', 'Start', 128, False, None), ('end', 'End', 128, False, None), ('days', 'Days', 62, False, None), ('prio', 'Priority', 74, False, None)),
            tips={'prio': COLUMN_HELP['prio']}, empty_text='No planned outages assigned to this case')
        member_layout.addWidget(self.member_table, 1)
        self.member_table.view.doubleClicked.connect(lambda _index: self.safe(lambda: self.show_details(self.member_table))())
        self.qt.KeyFilter(self.member_table.view, {'Delete|Backspace': self.remove_selected})
        member_layout.addLayout(self.row(self.button('Remove from case', self.remove_selected, tip=HELP_TEXTS['remove']),
                                         self.button('Details', lambda: self.show_details(self.member_table),
                                                     tip=HELP_TEXTS['details'])))
        self.centre_split.addWidget(members)
        self.centre_split.addWidget(self._build_timeline())
        card.addWidget(self.centre_split, 1)

    def _build_cases(self, card):
        self.case_limit_label = self.label('', 'counter')
        self.tip(self.case_limit_label, HELP_TEXTS['case_limit'])
        self.card_title(card, 'Planning cases', trailing=self.case_limit_label)
        self.case_table = self.qt.FilterTable(self, (
            ('enabled', 'Run', 60, False, (('included', '\u2611'), ('excluded', '\u2610'))),
            ('name', 'Planning case', 150, True, None), ('count', 'Outages', 70, False, None),
            ('status', 'Status', 118, False, ('ready', 'not calculated', 'excluded'))), selection='single',
            tips={'enabled': HELP_TEXTS['enabled'], 'name': COLUMN_HELP['case_name'], 'count': COLUMN_HELP['case_count'],
                  'status': COLUMN_HELP['case_status']},
            empty_text='Create your first planning case with "New"', check_column=0, pill_columns=('status',),
            editable=('name',), muted=lambda cells: cells[0] == '\u2610')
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
        self.case_buttons = {label: self.button(label, command, tip=HELP_TEXTS[label])
                             for label, command in (('New', self.new_case), ('Copy', self.copy_case),
                                                    ('Delete', self.delete_case))}
        self.case_buttons['New'].setObjectName('primary')
        card.addLayout(self.row(*self.case_buttons.values()))
        card.addWidget(self.button('One case per planned outage', self.one_case_per_outage,
                                   tip=HELP_TEXTS['one_per_outage']))
        card.addWidget(self.label('Run: ticked = included, empty = excluded. Click the box or press Space. Excluded '
                                  'cases stay saved but are omitted from calculation and report.', 'hint', wrap=True))

    def _build_timeline(self):
        widgets = self.qt.QtWidgets
        frame = widgets.QWidget()
        card = widgets.QVBoxLayout(frame)
        card.setContentsMargins(0, 4, 0, 0)
        card.setSpacing(6)
        title = self.label('Timeline of the case', 'sectionTitle')
        self.tip(title, HELP_TEXTS['timeline'])
        card.addWidget(title)
        legend = widgets.QHBoxLayout()
        legend.setSpacing(5)
        for color, text in ((Theme.PRIMARY, 'Case outage'), (Theme.FIXED, 'Shared'),
                            (Theme.OVERLAP, 'Overlap'), (Theme.BORDER_STRONG, 'Shortened gap')):
            swatch = widgets.QFrame()
            swatch.setObjectName('legendSwatch')
            swatch.setFixedSize(10, 10)
            swatch.setStyleSheet('QFrame#legendSwatch {{ background: {}; }}'.format(color))
            legend.addWidget(swatch)
            legend.addWidget(self.label(text, 'hint'))
            legend.addSpacing(8)
        legend.addStretch(1)
        card.addLayout(legend)
        self.timeline = self.qt.Timeline(self)
        area = self.scrolled(self.timeline)
        area.setMinimumHeight(56)
        area.setStyleSheet('QScrollArea {{ border: 1px solid {}; border-radius: 8px; }}'.format(Theme.BORDER))
        card.addWidget(area, 1)
        return frame

    def _build_calculation(self):
        """Calculation choice, problems and the collapsible preview, below the timeline."""
        widgets, qt = self.qt.QtWidgets, self.qt
        holder = widgets.QWidget()
        outer = widgets.QVBoxLayout(holder)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(10)
        strip = widgets.QHBoxLayout()
        strip.setSpacing(10)
        options, card = self.card(spacing=6)
        self.card_title(card, 'Calculation')
        # n-0 is the quasi-dynamic simulation; unticked, the run is n-1 only (no QDS, own n-1 time sweep).
        self.n0_check = widgets.QCheckBox("n-0/(n-0)' - quasi-dynamic simulation (reference and one run per case)")
        self.n1_check = widgets.QCheckBox('n-1 - reference contingency analysis')
        self.n1_prime_check = widgets.QCheckBox("(n-1)' - contingency analysis with planned-outage scenarios")
        for check, key, assessment in ((self.n0_check, 'n0', 'n-0'), (self.n1_check, 'n1', N1_REFERENCE),
                                       (self.n1_prime_check, 'n1_prime', N1_PRIME)):
            check.setChecked(assessment in self.editor.config['assessments'])
            check.toggled.connect(lambda *_args: self.safe(self.apply_assessments)())
            self.tip(check, HELP_TEXTS[key])
            card.addWidget(check)
        method_row = widgets.QHBoxLayout()
        method_row.addWidget(self.label('n-1/(n-1)\' method', 'caption'))
        self.voltage_check = widgets.QCheckBox('Assess voltages')
        self.voltage_check.setChecked(self.editor.settings_overrides().get('assess_voltage', True))
        self.voltage_check.stateChanged.connect(lambda *_args: self.safe(self.apply_voltages)())
        self.tip(self.voltage_check, setting_help('assess_voltage'))
        card.addWidget(self.voltage_check)
        self.method_box = widgets.QComboBox()
        self.method_box.addItems([label for _value, label in N1_METHOD_CHOICES])
        self.method_box.setCurrentIndex([value for value, _label in N1_METHOD_CHOICES].index(
            self.editor.settings_overrides().get('n1_method', N1_METHOD_P)))
        self.method_box.currentIndexChanged.connect(lambda *_args: self.safe(self.apply_method)())
        self.tip(self.method_box, SETTINGS_BY_KEY['n1_method']['note'])
        method_row.addWidget(self.method_box, 1)
        card.addLayout(method_row)
        self.only_critical_check = widgets.QCheckBox("n-1 only where (n-1)' is critical")
        self.only_critical_check.setChecked(self.editor.settings_overrides().get('n1_only_critical', False))
        self.only_critical_check.stateChanged.connect(lambda *_args: self.safe(self.apply_only_critical)())
        self.tip(self.only_critical_check, setting_help('n1_only_critical'))
        card.addWidget(self.only_critical_check)
        self.parallel_sweep_check = widgets.QCheckBox('Parallel computation of the n-1 time sweep')
        self.parallel_sweep_check.setChecked(self.editor.settings_overrides().get('n1_parallel_sweep', False))
        self.enable_n1_options()
        self.parallel_sweep_check.stateChanged.connect(lambda *_args: self.safe(self.apply_parallel_sweep)())
        self.tip(self.parallel_sweep_check, setting_help('n1_parallel_sweep'))
        card.addWidget(self.parallel_sweep_check)
        note = self.label("n-1 and (n-1)': results in the log and reports", 'hint')
        self.tip(note, N1_NOTE)
        note.setContentsMargins(26, 0, 0, 0)
        line = widgets.QHBoxLayout()
        line.addWidget(note)
        line.addWidget(self.button('i', self.explain_methods, tip='How n-1/(n-1)\' screening works'))
        line.addStretch(1)
        card.addLayout(line)
        qds = self.label('QDS  ' + self.editor.qds_text, 'sectionTitle', wrap=True)
        self.tip(qds, HELP_TEXTS['qds'])
        card.addWidget(qds)
        results = widgets.QHBoxLayout()
        results.addWidget(self.label('Results', 'caption'))
        choices = self.editor.result_choices()
        self.results_box = widgets.QComboBox()
        self.results_box.addItems([label for label, _ in choices])
        self.results_box.setEnabled(len(choices) > 1)
        self.results_box.currentIndexChanged.connect(lambda *_args: self.safe(self.apply_results_choice)())
        self.tip(self.results_box, HELP_TEXTS['results'])
        results.addWidget(self.results_box, 1)
        card.addLayout(results)
        log = widgets.QHBoxLayout()
        log.addWidget(self.label('Log', 'caption'))
        self.log_box = widgets.QComboBox()
        self.log_box.addItems([LOG_LEVEL_LABELS[level] for level in LOG_LEVELS])
        self.log_box.setCurrentIndex(LOG_LEVELS.index(self.editor.log_level()))
        self.log_box.currentIndexChanged.connect(lambda *_args: self.safe(self.apply_log_level)())
        self.tip(self.log_box, HELP_TEXTS['log'])
        log.addWidget(self.log_box, 1)
        card.addLayout(log)
        self.preview_button = self.button('Show calculation preview', self.toggle_preview, 'ghost', HELP_TEXTS['preview'])
        card.addWidget(self.preview_button, 0, qt.enum('AlignmentFlag.AlignLeft'))
        card.addStretch(1)
        strip.addWidget(options, 4)
        self.guide_parts['calculation'] = options
        problems, card = self.card(spacing=6)
        self.problem_count = self.pill('', 'neutral')
        self.card_title(card, 'Problems and warnings', trailing=self.problem_count)
        self.problem_table = self.qt.FilterTable(self, (
            ('level', 'Level', 92, False, ('error', 'warning')), ('where', 'Where', 140, False, None),
            ('problem', 'Problem', 600, True, None)), empty_text='No problems or warnings', pill_columns=('level',))
        card.addWidget(self.problem_table, 1)
        strip.addWidget(problems, 6)
        self.guide_parts['problems'] = problems
        outer.addLayout(strip, 1)
        self.preview_card, card = self.card(spacing=6)
        self.card_title(card, 'What will be calculated (no results)')
        grid = widgets.QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(2)
        self.preview_grid = grid
        card.addLayout(grid)
        self.case_preview = widgets.QTextBrowser()
        self.case_preview.setMinimumHeight(120)
        card.addWidget(self.case_preview, 1)
        self.preview_card.hide()
        outer.addWidget(self.preview_card, 1)
        return self.scrolled(holder)

    def toggle_preview(self, show=None):
        """Show or hide the calculation preview below the problems; it is refreshed either way."""
        self.preview_visible = (not self.preview_visible) if show is None else bool(show)
        self.preview_card.setVisible(self.preview_visible)
        self.preview_button.setText('Hide calculation preview' if self.preview_visible else 'Show calculation preview')
        if self.preview_visible:
            sizes = self.case_split.sizes()
            total = sum(sizes)
            if sizes[1] < total * 0.5:
                self.case_split.setSizes([int(total * 0.45), int(total * 0.55)])

    # --- page "Settings" -------------------------------------------------------------
    def _build_settings(self, page):
        widgets, qt = self.qt.QtWidgets, self.qt
        layout = widgets.QVBoxLayout(page)
        layout.setContentsMargins(16, 14, 16, 10)
        layout.setSpacing(10)
        bar = widgets.QHBoxLayout()
        bar.setSpacing(6)
        for text, command, key, name in (('Restore defaults', self.restore_default_settings, 'restore_defaults', None),
                                         ('Apply settings', self.apply_settings, 'apply_settings', None),
                                         ('Save settings', self.save_settings, 'save_settings', 'primary')):
            bar.addWidget(self.button(text, command, name, SETTING_HELP[key]))
        bar.addSpacing(10)
        self.settings_state = self.label('', 'muted')
        bar.addWidget(self.settings_state, 1)
        layout.addLayout(bar)
        body = widgets.QHBoxLayout()
        body.setSpacing(14)
        self.settings_nav = widgets.QListWidget()
        self.settings_nav.setObjectName('settingsNav')
        self.settings_nav.setFixedWidth(220)
        self.settings_nav.setCursor(qt.enum('CursorShape.PointingHandCursor'))
        self.settings_stack = widgets.QStackedWidget()
        for title, sections in self.SETTINGS_PAGES:
            self._add_settings_page(title, self._build_setting_page(sections))
        self._add_settings_page(self.PAGE_TIME, self._build_time_page())
        self._add_settings_page(self.PAGE_FIXED, self._build_fixed_and_rules())
        self.settings_nav.currentRowChanged.connect(self.settings_stack.setCurrentIndex)
        self.settings_nav.setCurrentRow(0)
        body.addWidget(self.settings_nav)
        body.addWidget(self.settings_stack, 1)
        layout.addLayout(body, 1)

    def _add_settings_page(self, title, widget):
        self.settings_nav.addItem(title)
        self.settings_stack.addWidget(widget)

    def _build_setting_page(self, sections):
        widgets = self.qt.QtWidgets
        body = widgets.QWidget()
        layout = widgets.QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 6, 0)
        layout.setSpacing(12)
        layout.addWidget(self.label(SETTINGS_INTRO, 'hint', wrap=True))
        for section in sections:
            if section == 'Network scope':
                layout.addLayout(self._build_scope_section(), 1)
                continue
            frame, card = self.card(spacing=4)
            title = self.card_title(card, section)
            self.tip(title, SETTING_HELP['classification'] if section == 'Classification' else
                     SETTING_HELP['calculation_parameters'] if section == 'Contingency analysis' else SETTING_HELP['limits'])
            grid = widgets.QGridLayout()
            grid.setHorizontalSpacing(14)
            grid.setVerticalSpacing(6)
            grid.setColumnStretch(0, 3)
            grid.setColumnStretch(5, 2)
            for column, text in enumerate(('Setting', 'Value', 'Unit', 'Source', 'Category', '')):
                caption = self.label(text, 'caption')
                if text == 'Source':
                    self.tip(caption, SETTING_HELP['source'])
                grid.addWidget(caption, 0, column)
            keys = [setting['key'] for setting in SETTINGS if setting['section'] == section]
            for line, key in enumerate(keys, 1):
                self._build_setting_row(grid, line, key)
            card.addLayout(grid)
            layout.addWidget(frame)
        if sections != ('Network scope',):
            layout.addStretch(1)
        return self.scrolled(body)

    def _build_setting_row(self, grid, row, key):
        widgets = self.qt.QtWidgets
        setting = SETTINGS_BY_KEY[key]
        help_text = setting_help(key)
        caption = self.label(setting['label'], wrap=True)
        self.tip(caption, help_text)
        grid.addWidget(caption, row, 0)
        if setting['kind'] == 'choice':
            widget = widgets.QComboBox()
            widget.addItems([text for _, text in setting['choices']])
            widget.currentIndexChanged.connect(lambda *_args, name=key: self.safe(lambda: self.on_setting_edit(name))())
        else:
            widget = widgets.QLineEdit()
            widget.setFixedWidth(130 if setting['editable'] else 170)
            widget.textEdited.connect(lambda *_args, name=key: self.safe(lambda: self.on_setting_edit(name))())
        self.tip(widget, help_text)
        widget.setEnabled(bool(setting['editable']))
        grid.addWidget(widget, row, 1)
        grid.addWidget(self.label(setting['unit'], 'muted'), row, 2)
        source = self.pill('', 'neutral')
        self.tip(source, SETTING_HELP['source'])
        grid.addWidget(source, row, 3, self.qt.enum('AlignmentFlag.AlignLeft'))
        evaluation = setting['category'] == CATEGORY_EVALUATION
        category = self.label('A · evaluation' if evaluation else 'B · calculation', 'muted')
        self.tip(category, SETTING_HELP['limits'] if evaluation else SETTING_HELP['calculation_parameters'])
        grid.addWidget(category, row, 4)
        message = self.label('', 'problem', wrap=True)
        grid.addWidget(message, row, 5)
        self.setting_inputs[key], self.setting_sources[key], self.setting_messages[key] = widget, source, message
        self.fill_setting(key)

    def _build_scope_section(self):
        """Searchable grid lists with check boxes; filtering never changes a saved selection."""
        widgets = self.qt.QtWidgets
        layout = widgets.QHBoxLayout()
        layout.setSpacing(12)
        self.grid_lists, self.grid_search = {}, {}
        left, card = self.card()
        title = self.card_title(card, 'Report filter: assessed equipment')
        self.tip(title, setting_help('monitoring_grids'))
        card.addWidget(self.label('Choose the grids whose equipment is assessed in the report. No effect on the '
                                  'calculation; also applies when a kept run is re-evaluated.', 'hint', wrap=True))
        self._grid_list(card, 'monitoring_grids')
        self.monitoring_note = self.label('', 'muted', wrap=True)
        card.addWidget(self.monitoring_note)
        card.addLayout(self.row(*(self.button(text, command, tip=SETTING_HELP['grid_buttons']) for text, command in (
            ('Select all grids', lambda: self.select_grids('monitoring_grids', True)),
            ('Clear selection', lambda: self.select_grids('monitoring_grids', False))))))
        layout.addWidget(left, 1)
        right, card = self.card()
        title = self.card_title(card, 'n-1/(n-1)\' filter: contingencies by grid')
        self.tip(title, setting_help('contingency_grids'))
        self.contingency_same = widgets.QRadioButton('Every grid (no filter)')
        self.contingency_own = widgets.QRadioButton('Own selection')
        group = widgets.QButtonGroup(right)
        for radio in (self.contingency_same, self.contingency_own):
            group.addButton(radio)
            self.tip(radio, setting_help('contingency_grids'))
            radio.clicked.connect(self.safe(self.on_contingency_mode))
        card.addLayout(self.row(self.contingency_same, self.contingency_own, spacing=16))
        self._grid_list(card, 'contingency_grids')
        self.contingency_note = self.label('', 'muted', wrap=True)
        self.tip(self.contingency_note, SETTING_HELP['contingency_preview'])
        card.addWidget(self.contingency_note)
        layout.addWidget(right, 1)
        self.refresh_scope()
        return layout

    def _search_field(self, card, placeholder, tip, refresh):
        field = self.qt.QtWidgets.QLineEdit()
        field.setPlaceholderText(placeholder)
        field.setClearButtonEnabled(True)
        self.tip(field, tip)
        field.textChanged.connect(lambda *_args: self.safe(refresh)())
        self.qt.KeyFilter(field, {'Escape': lambda: field.clear() if field.text() else False})
        card.addWidget(field)
        return field

    def _grid_list(self, card, key):
        self.grid_search[key] = self._search_field(card, 'Search grids', 'Filter the visible grid names. Selected grids '
                                                   'remain selected when hidden by the search.', self.refresh_scope)
        box = self.qt.QtWidgets.QListWidget()
        box.setMinimumHeight(120)
        self.tip(box, setting_help(key))
        box.itemChanged.connect(lambda _item, name=key: self.safe(lambda: self.on_grid_check(name))())
        card.addWidget(box, 1)
        self.grid_lists[key] = box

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
            item.setFlags((user_checkable | enabled_flag) if enabled else user_checkable)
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

    def refresh_scope(self):
        """Render the view without changing the editor's complete grid selection."""
        if not getattr(self, 'grid_lists', None) or len(self.grid_lists) < 2:
            return
        choices = self.editor.grid_choices()
        contingency = self.editor.selected_grids('contingency_grids')
        (self.contingency_same if contingency is None else self.contingency_own).setChecked(True)
        for key, box in self.grid_lists.items():
            query = self.grid_search[key].text().strip().casefold()
            visible = [name for name in choices if query in name.casefold()]
            selected = set(self.editor.selected_grids(key) or ())
            own = not (key == 'contingency_grids' and contingency is None)
            entries = []
            for name in visible:
                missing = self.editor.grids is not None and name not in self.editor.grids
                text = name + ('  (not in the project)' if missing else '  (inactive)' if name in self.editor.inactive_grids else '')
                entries.append((name, text, own and name in selected, own))
            self._fill_checklist(box, entries)
            box.setEnabled(own)
            if not visible:
                box.addItem('No matching grids' if choices else 'No grids available in this model')
        if not choices:
            self.monitoring_note.setText('No grid could be read from the model; every element is assessed.')
        else:
            self.monitoring_note.setText('Assessed: ' + self.editor.monitoring_text() + '. No grid selected: every grid '
                                         'is assessed.')
        self.contingency_note.setText(self.editor.contingency_preview())

    def on_grid_check(self, key):
        box = self.grid_lists[key]
        if not box.isEnabled():
            return
        shown = set(self._shown(box))
        selected = [name for name in self.editor.selected_grids(key) or () if name not in shown] + \
            [name for name in self._ticked(box) if name is not None]
        problem = self.editor.set_grids(key, selected)
        if problem:
            self.error('Network scope', problem)
        self.after_scope_change()

    def select_grids(self, key, everything):
        problem = self.editor.set_grids(key, self.editor.grid_choices() if everything else [])
        if problem:
            self.error('Network scope', problem)
        self.after_scope_change()

    def on_contingency_mode(self):
        self.editor.set_grids('contingency_grids', None if self.contingency_same.isChecked() else [])
        self.after_scope_change()

    def after_scope_change(self):
        self.refresh_scope()
        self.refresh_cases(self.selected)
        self.refresh_overview()

    def _build_time_page(self):
        widgets = self.qt.QtWidgets
        body = widgets.QWidget()
        layout = widgets.QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 6, 0)
        frame, card = self.card()
        title = self.card_title(card, 'QDS time base', trailing=self.pill('read only', 'neutral'))
        self.tip(title, HELP_TEXTS['qds'])
        grid = widgets.QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(1, 1)
        for row, (label, value) in enumerate(self.editor.qds_info):
            grid.addWidget(self.label(label, 'caption'), row, 0, self.qt.enum('AlignmentFlag.AlignTop'))
            shown = self.label(value, wrap=True, selectable=True)
            self.tip(shown, HELP_TEXTS['qds'])
            grid.addWidget(shown, row, 1)
        card.addLayout(grid)
        card.addWidget(self.label("Change the period and the time step in PowerFactory (ComStatsim). n-1 and (n-1)' will "
                                  "use the same points in time once they are available.", 'hint', wrap=True))
        layout.addWidget(frame)
        layout.addStretch(1)
        return self.scrolled(body)

    def _build_fixed_and_rules(self):
        widgets = self.qt.QtWidgets
        body = widgets.QWidget()
        layout = widgets.QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 6, 0)
        layout.setSpacing(10)
        layout.addWidget(self.label('Optional settings: leave both sections empty to compare only the outages you assign '
                                    'to each case.', 'hint', wrap=True))
        columns = widgets.QHBoxLayout()
        columns.setSpacing(12)
        fixed, card = self.card()
        self.card_title(card, 'Fixed background outages', trailing=self.pill('Optional', 'neutral'))
        card.addWidget(self.label('Use this for outages that are already planned and should be shared by the reference '
                                  'and every case. Each outage still follows its own time window.', 'muted', wrap=True))
        card.addWidget(self._inset('Example: transformer T1 is already under maintenance',
                                   'Reference: T1\nCase A: T1 + line North\nCase B: T1 + line South'))
        self.fixed_table = self.qt.FilterTable(self, (
            ('fs', 'Planned outage', 170, True, None), ('equipment', 'Equipment', 150, True, None),
            ('start', 'Start', 128, False, None), ('end', 'End', 128, False, None), ('days', 'Days', 62, False, None),
            ('status', 'Status', 150, False, ('in simulated period', 'Ignored in PowerFactory'))),
            tips={'status': COLUMN_HELP['outage_status']}, empty_text='No fixed background outage',
            pill_columns=('status',))
        self.fixed_table.setMinimumHeight(220)
        card.addWidget(self.fixed_table, 1)
        self.fixed_table.view.doubleClicked.connect(lambda _index: self.safe(lambda: self.show_details(self.fixed_table))())
        self.qt.KeyFilter(self.fixed_table.view, {'Delete|Backspace': self.unfix_selected})
        card.addWidget(self.label('Add a shared outage on the Case Manager page with "Set as fixed background".', 'hint',
                                  wrap=True))
        card.addLayout(self.row(self.button('Remove from fixed background', self.unfix_selected, tip=HELP_TEXTS['unfix'])))
        columns.addWidget(fixed, 1)
        rules, card = self.card()
        self.card_title(card, 'Rules between planned outages', trailing=self.pill('Optional', 'neutral'))
        card.addWidget(self.label('Use this to check which outage combinations are allowed. A case that breaks a rule is '
                                  'reported but not calculated. Rules never create cases or change outage dates.', 'muted',
                                  wrap=True))
        card.addWidget(self._inset('What the checks mean', 'must not overlap: their time windows must not overlap.\n'
                                   'second only after the first: the second starts after the first ends.\n'
                                   'only together: both belong to the case and their windows overlap.'))
        self.rule_table = self.qt.FilterTable(self, (
            ('first', 'First outage', 170, True, None), ('rule', 'Rule', 200, False, tuple(label for _, label in RULE_LABELS)),
            ('second', 'Second outage', 170, True, None)), tips={'rule': HELP_TEXTS['rule_kind']},
            empty_text='No rule defined')
        self.rule_table.setMinimumHeight(200)
        card.addWidget(self.rule_table, 1)
        self.qt.KeyFilter(self.rule_table.view, {'Delete|Backspace': self.remove_rule})
        editor = widgets.QGridLayout()
        editor.setHorizontalSpacing(6)
        names = [label for label, _ in self.editor.outage_choices()]
        self.rule_first, self.rule_kind, self.rule_second = widgets.QComboBox(), widgets.QComboBox(), widgets.QComboBox()
        for column, (text, box, values, tip) in enumerate((
                ('First outage', self.rule_first, names, 'The first planned outage to check. Choose a rule and the second '
                                                         'outage, then Add rule.'),
                ('Rule', self.rule_kind, [label for _, label in RULE_LABELS], HELP_TEXTS['rule_kind']),
                ('Second outage', self.rule_second, names, 'The second planned outage to check. For an order rule, this '
                                                           'outage must start after the first ends.'))):
            box.addItems(values)
            box.setCurrentIndex(-1)
            box.setMinimumContentsLength(8)
            box.setSizeAdjustPolicy(self.qt.enum('SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon', widgets.QComboBox))
            self.tip(box, tip)
            editor.addWidget(self.label(text, 'caption'), 0, column)
            editor.addWidget(box, 1, column)
            editor.setColumnStretch(column, 1)
        card.addLayout(editor)
        card.addLayout(self.row(self.button('Add rule', self.add_rule, 'primary'), self.button('Remove rule', self.remove_rule)))
        columns.addWidget(rules, 1)
        layout.addLayout(columns, 1)
        return self.scrolled(body)

    def _inset(self, title, text):
        widgets = self.qt.QtWidgets
        frame = widgets.QFrame()
        frame.setObjectName('inset')
        layout = widgets.QVBoxLayout(frame)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(4)
        layout.addWidget(self.label(title, 'insetTitle', wrap=True))
        layout.addWidget(self.label(text, wrap=True))
        return frame

    # --- settings -------------------------------------------------------------------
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
        return widget.currentText() if SETTINGS_BY_KEY[key]['kind'] == 'choice' else widget.text()

    def fill_setting(self, key):
        widget, text = self.setting_inputs[key], self.setting_entry_text(key)
        if key == 'n1_method':
            self.method_box.blockSignals(True)
            self.method_box.setCurrentIndex([value for value, _label in N1_METHOD_CHOICES].index(
                self.editor.settings_overrides().get(key, N1_METHOD_P)))
            self.method_box.blockSignals(False)
        if key == 'n1_only_critical':
            self.only_critical_check.blockSignals(True)
            self.only_critical_check.setChecked(self.editor.settings_overrides().get(key, False))
            self.only_critical_check.setEnabled(self.n1_prime_check.isChecked())
            self.only_critical_check.blockSignals(False)
        if key == 'n1_parallel_sweep':
            self.parallel_sweep_check.blockSignals(True)
            self.parallel_sweep_check.setChecked(self.editor.settings_overrides().get(key, False))
            self.parallel_sweep_check.setEnabled(self.n1_check.isChecked())
            self.parallel_sweep_check.blockSignals(False)
        if key == 'assess_voltage':
            self.voltage_check.blockSignals(True)
            self.voltage_check.setChecked(self.editor.settings_overrides().get(key, True))
            self.voltage_check.blockSignals(False)
        widget.blockSignals(True)
        if SETTINGS_BY_KEY[key]['kind'] == 'choice':
            index = widget.findText(text)
            if index < 0:
                widget.addItem(text)
                index = widget.findText(text)
            widget.setCurrentIndex(index)
        else:
            widget.setText(text)
        widget.blockSignals(False)
        self.on_setting_edit(key)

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
        """Check one field while it is typed: red when invalid, 'edited, not applied' when it differs."""
        setting = SETTINGS_BY_KEY[key]
        source = self.setting_sources[key]
        problem = None
        if setting['editable']:
            _, problem = parse_setting(key, self.setting_value(key))
        self.show_setting_problem(key, problem)
        if not setting['editable']:
            source.setText(setting['source'] + ' · ' + NOT_VERIFIED)
            self.set_property(source, 'tone', 'neutral')
        elif self.setting_input_text(key) != self.setting_entry_text(key):
            source.setText('edited, not applied')
            self.set_property(source, 'tone', 'warning')
        else:
            origin = setting_source(key, self.editor.settings_overrides())
            source.setText(origin)
            self.set_property(source, 'tone', 'primary' if origin == SOURCE_USER else 'neutral')
        self.refresh_settings_state()

    def pending_settings(self):
        """Keys whose input differs from the applied value."""
        return [key for key in self.setting_inputs if SETTINGS_BY_KEY[key]['editable']
                and self.setting_input_text(key) != self.setting_entry_text(key)]

    def invalid_settings(self):
        return [key for key in self.setting_messages if self.setting_messages[key].text()]

    def refresh_settings_state(self):
        if not hasattr(self, 'settings_state') or not hasattr(self, 'nav'):
            return
        invalid, pending = self.invalid_settings(), self.pending_settings()
        overrides = self.editor.settings_overrides()
        parts = ['{} user override(s)'.format(len(overrides)) if overrides else 'Outage Assessment defaults']
        if pending:
            parts.append('{} edited, not applied'.format(len(pending)))
        if invalid:
            parts.append('{} invalid'.format(len(invalid)))
        self.settings_state.setText('Settings: ' + ', '.join(parts))
        self.settings_state.setStyleSheet('color: {};'.format(Theme.DANGER if invalid else Theme.MUTED))
        self.nav[1].setText(self.TAB_SETTINGS + (' (!)' if invalid else ' *' if pending else ''))

    def apply_settings(self, quiet=False):
        """Validate every input and take them for the next calculation; False when one is invalid."""
        values = {key: self.setting_value(key) for key in self.setting_inputs if SETTINGS_BY_KEY[key]['editable']}
        problems = self.editor.set_settings(values)
        for key in self.setting_inputs:
            self.show_setting_problem(key, None)
        for key, problem in problems:
            if key in self.setting_messages:
                self.show_setting_problem(key, problem)
        if problems:
            self.refresh_settings_state()
            if not quiet:
                self.error('Settings', 'The settings were not applied:\n' + '\n'.join(problem for _, problem in problems))
            return False
        for key in self.setting_inputs:
            self.fill_setting(key)
        self.refresh_cases(self.selected)
        self.refresh_overview()
        return True

    def restore_default_settings(self):
        self.editor.restore_default_settings()
        for key in self.setting_inputs:
            self.fill_setting(key)
        self.refresh_scope()
        self.refresh_cases(self.selected)
        self.refresh_overview()

    def save_settings(self):
        if self.apply_settings():
            self.save()

    # --- showing the editor state ---------------------------------------------------
    def refresh_all(self, select=None):
        self.refresh_cases(select)
        self.refresh_selected()

    def refresh_cases(self, select=None):
        statuses = self.editor.case_statuses()
        self.case_table.set_rows([(case_id, ('\u2611' if enabled else '\u2610', self.editor.case_label(case_id), count,
                                             statuses.get(case_id, '')))
                                  for case_id, enabled, _, count in self.editor.case_rows()])
        full = self.editor.limit_problem() is not None
        self.case_limit_label.setText('{} of {} cases'.format(len(self.editor.case_ids()), MAX_CASES))
        self.set_property(self.case_limit_label, 'full', full)
        for label in ('New', 'Copy'):
            self.case_buttons[label].setEnabled(not full)
        self.selected = select if self.editor.case(select) is not None else None
        if self.selected is not None and self.case_table.row_of(self.selected) is not None:
            self._selecting = True
            try:
                self.case_table.select([self.selected], self.selected)
            finally:
                self._selecting = False

    def refresh_selected(self):
        """Everything that depends on the selected case, then the overview."""
        case = self.editor.case(self.selected)
        self.case_title.setText(self.editor.case_label(self.selected) if case else 'No case selected')
        counts = self.editor.counts_text(self.selected) if case else 'Create a case with "New" or select one on the right.'
        missing = self.editor.unknown_members(self.selected)
        if missing:
            counts += '   ({} assigned outage(s) no longer exist in the project)'.format(len(missing))
        self.counts_label.setText(counts)
        self.case_description.blockSignals(True)
        self.case_description.setText(case.get('description', '') if case else '')
        self.case_description.blockSignals(False)
        self.case_description.setEnabled(case is not None)
        self.member_table.set_rows(self.editor.member_rows(self.selected))
        self.refresh_available()
        items, overlaps = self.editor.timeline(self.selected)
        self.timeline.set_items(items, overlaps)
        self.refresh_overview()

    def refresh_available(self):
        self.available_table.set_rows(self.editor.available_rows(self.selected))

    def refresh_overview(self):
        """Fixed background and rules, the calculation preview, the problems, the status line and the page labels."""
        with run_state.RUN_STATS.measure("case manager: refresh after an edit"):
            self._refresh_overview()
            self.refresh_topology()

    def _refresh_overview(self):
        self.fixed_table.set_rows(self.editor.fixed_rows())
        self.rule_table.set_rows([(str(index), cells) for index, cells in self.editor.rule_rows()])
        lines, _ = self.editor.summary()
        lines = [(label, text) for label, text in lines
                 if label in ('Cases selected', 'Valid cases', 'Reference', 'Calculation runs', 'QDS period')]
        if len(lines) != len(self._preview_rows):
            # The number of lines changes only between a valid and an invalid configuration.
            for caption, value in self._preview_rows:
                caption.deleteLater()
                value.deleteLater()
            self._preview_rows = []
            for row in range(len(lines)):
                caption, value = self.label('', 'caption'), self.label('', wrap=True, selectable=True)
                self.preview_grid.addWidget(caption, row, 0, self.qt.enum('AlignmentFlag.AlignTop'))
                self.preview_grid.addWidget(value, row, 1)
                self._preview_rows.append((caption, value))
            self.preview_grid.setColumnStretch(1, 1)
        for (caption, value), (label, text) in zip(self._preview_rows, lines):
            caption.setText(label)
            value.setText(text)
        text = self.editor.calculation_preview()
        if text != self._case_preview_text:
            scroll = self.case_preview.verticalScrollBar().value()
            self.case_preview.setPlainText(text)
            self.case_preview.verticalScrollBar().setValue(scroll)
            self._case_preview_text = text
        problems = self.editor.problem_rows()
        self.problem_table.set_rows([(str(index), ('warning' if message.startswith('Warning:') else 'error', where, message))
                                     for index, (where, message) in enumerate(problems)])
        errors = sum(1 for _, message in problems if not message.startswith('Warning:'))
        self.problem_count.setText(str(len(problems)) if problems else 'none')
        self.set_property(self.problem_count, 'tone', 'danger' if errors else 'warning' if problems else 'success')
        self.nav[0].setText(self.TAB_CASES + (' ({})'.format(len(problems)) if problems else ''))
        statuses = self.editor.case_statuses()
        ready = sum(1 for status in statuses.values() if status == 'ready')
        overrides = self.editor.settings_overrides()
        self.status_line.setText("QDS {}  ·  n-0/(n-0)'  ·  {} of {} cases ready  ·  {}  ·  {}".format(
            self.editor.qds_text, ready, len(self.editor.config['cases']),
            _counted(len(problems), 'problem or warning', 'problems or warnings') if problems else 'no problems',
            _counted(len(overrides), 'settings override', 'settings overrides') if overrides else 'default settings'))
        self.set_property(self.status_line, 'problem', bool(problems))
        self.refresh_settings_state()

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

    def finish_editing(self):
        """Apply an open edit, e.g. before saving or starting."""
        focus = self.qt.QtWidgets.QApplication.focusWidget()
        if focus is self.case_description:
            self.apply_description()
        view = self.case_table.view
        if view.state() == self.qt.enum('State.EditingState', self.qt.QtWidgets.QAbstractItemView):
            view.setFocus()  # commits the open name editor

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
    def add_selected(self):
        if self.selected is None:
            self.info('Add to case', 'Select a planning case on the right first.')
            return
        problems = [problem for problem in (self.editor.add_outage(self.selected, key)
                                            for key in self.available_table.selection()) if problem]
        self.refresh_cases(self.selected)
        self.refresh_selected()
        if problems:
            self.info('Add to case', '\n'.join(problems))

    def on_available_click(self, index):
        """A click into the check-box column ticks or unticks that outage; elsewhere it selects as usual."""
        if index.column() == 0:
            self.toggle_outage(self.available_table.key_at(index))

    def on_available_double_click(self, index):
        # A quick second click in the box ticks again; elsewhere it opens the details.
        if index.column() == 0:
            self.toggle_outage(self.available_table.key_at(index))
        else:
            self.show_details(self.available_table)

    def toggle_outage(self, key):
        if not key:
            return
        if self.selected is None:
            self.info('Add to case', 'Select a planning case on the right first.')
            return
        problem = self.editor.toggle_outage(self.selected, key)
        self.refresh_cases(self.selected)
        self.refresh_selected()
        if problem:
            self.info('Add to case', problem)

    def remove_selected(self):
        for key in self.member_table.selection():
            self.editor.remove_outage(self.selected, key)
        self.refresh_cases(self.selected)
        self.refresh_selected()

    def fix_selected(self):
        problems = [problem for problem in (self.editor.set_fixed(key, True) for key in self.available_table.selection())
                    if problem]
        self.refresh_cases(self.selected)
        self.refresh_selected()
        if problems:
            self.info('Fixed background outage', '\n'.join(problems))

    def unfix_selected(self):
        for key in self.fixed_table.selection():
            self.editor.set_fixed(key, False)
        self.refresh_cases(self.selected)
        self.refresh_selected()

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

    def show_details(self, table):
        """A compact window with what PowerFactory holds for one planned outage, and its own dates in this case."""
        widgets, qt = self.qt.QtWidgets, self.qt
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

    # --- calculation -----------------------------------------------------------
    def apply_log_level(self):
        index = self.log_box.currentIndex()
        if 0 <= index < len(LOG_LEVELS):
            self.editor.set_log_level(LOG_LEVELS[index])
        self.refresh_overview()

    def apply_results_choice(self):
        choices = self.editor.result_choices()
        index = self.results_box.currentIndex()
        self.editor.set_evaluate_stamp(choices[index][1] if 0 <= index < len(choices) else None)
        self.refresh_overview()

    def apply_method(self):
        """The n-1 method chosen next to the assessments is the setting 'n1_method'."""
        value = N1_METHOD_CHOICES[self.method_box.currentIndex()][0]
        self.editor.set_settings({'n1_method': value})
        if 'n1_method' in self.setting_inputs:
            self.fill_setting('n1_method')
        self.refresh_overview()

    def apply_voltages(self):
        """The check box next to the assessments is the setting 'assess_voltage'."""
        self.editor.set_settings({'assess_voltage': self.voltage_check.isChecked()})
        if 'assess_voltage' in self.setting_inputs:
            self.fill_setting('assess_voltage')
        self.refresh_overview()

    def apply_only_critical(self):
        """The check box below the method is the setting 'n1_only_critical'."""
        self.editor.set_settings({'n1_only_critical': self.only_critical_check.isChecked()})
        if 'n1_only_critical' in self.setting_inputs:
            self.fill_setting('n1_only_critical')
        self.refresh_overview()

    def apply_parallel_sweep(self):
        """The check box below the method is the setting 'n1_parallel_sweep'."""
        self.editor.set_settings({'n1_parallel_sweep': self.parallel_sweep_check.isChecked()})
        if 'n1_parallel_sweep' in self.setting_inputs:
            self.fill_setting('n1_parallel_sweep')
        self.refresh_overview()

    def apply_assessments(self):
        """Every assessment is ticked on its own; something must be calculated."""
        if not self.n0_check.isChecked() and not self.n1_check.isChecked() and not self.n1_prime_check.isChecked():
            # Without any contingency analysis, n-0 stays ticked.
            self.n0_check.blockSignals(True)
            self.n0_check.setChecked(True)
            self.n0_check.blockSignals(False)
        self.editor.set_assessments(self.n0_check.isChecked(), self.n1_check.isChecked(), self.n1_prime_check.isChecked())
        self.enable_n1_options()
        self.refresh_overview()

    def enable_n1_options(self):
        """Each n-1 option only where it does something."""
        n1, prime = self.n1_check.isChecked(), self.n1_prime_check.isChecked()
        self.only_critical_check.setEnabled(n1 and prime)
        self.parallel_sweep_check.setEnabled(n1 or prime)

    def _settings_ready(self, title):
        """Apply edited settings first; False (with the reason shown) when one is invalid."""
        if not self.pending_settings() and not self.invalid_settings():
            return True
        if self.apply_settings(quiet=True):
            return True
        self.show_page(1)
        self.error(title, 'Invalid settings:\n' + '\n'.join('{}: {}'.format(
            SETTINGS_BY_KEY[key]['label'], self.setting_messages[key].text()) for key in self.invalid_settings()))
        return False

    def save(self):
        self.finish_editing()
        if not self._settings_ready('Save configuration'):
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
        self.info('Save configuration', 'Saved revision {} to\n{}'.format(stored['revision'], self.config_path))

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
        for check, assessment in ((self.n0_check, 'n-0'), (self.n1_check, N1_REFERENCE), (self.n1_prime_check, N1_PRIME)):
            check.blockSignals(True)
            check.setChecked(assessment in self.editor.config['assessments'])
            check.blockSignals(False)
        for key in self.setting_inputs:
            self.fill_setting(key)
        self.refresh_scope()
        for table in self.tables():
            table.clear_filters()
        ids = self.editor.case_ids()
        self.refresh_all(ids[0] if ids else None)

    def start(self):
        """Check the configuration and hand it to Outage Assessment; the calculation starts after the window closes."""
        self.finish_editing()
        if not self._settings_ready('Start calculation'):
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

    def focus_search(self):
        """Ctrl+F: the name filter of the available planned outages, on the Case Manager page."""
        self.show_page(0)
        self.available_table.focus_filter(1)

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
