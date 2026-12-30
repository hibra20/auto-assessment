"""Building blocks every page of the case manager uses: labels, buttons, cards, messages."""

from __future__ import annotations

from .theme import tooltip_html


class DialogParts:
    """Small widgets in the look of the case manager; `qt` and `window` come from CaseManagerDialog."""

    def safe(self, callback):
        """A slot that shows an exception instead of letting PyQt end the host process."""
        def slot(*_args):
            try:
                return callback()
            except Exception as exc:
                self.report_error(type(exc), exc, None)
        return slot

    def safe_index(self, callback):
        """Like `safe`, for a slot that needs the index it is called with."""
        return lambda index: self.safe(lambda: callback(index))()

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

    def legend(self, entries):
        """A line of (colour, text) with a small square for each colour."""
        line = self.qt.QtWidgets.QHBoxLayout()
        line.setSpacing(5)
        for color, text in entries:
            swatch = self.qt.QtWidgets.QFrame()
            swatch.setObjectName('legendSwatch')
            swatch.setFixedSize(10, 10)
            swatch.setStyleSheet('QFrame#legendSwatch {{ background: {}; }}'.format(color))
            line.addWidget(swatch)
            line.addWidget(self.label(text, 'hint'))
            line.addSpacing(8)
        line.addStretch(1)
        return line

    def scrolled(self, widget):
        area = self.qt.QtWidgets.QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(self.qt.enum('Shape.NoFrame', self.qt.QtWidgets.QFrame))
        widget.setObjectName('scrollBody')
        area.setWidget(widget)
        return area

    def page_body(self, page, spacing=12):
        """The layout of a page that scrolls when the window is too small for it."""
        widgets = self.qt.QtWidgets
        outer = widgets.QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        body = widgets.QWidget()
        layout = widgets.QVBoxLayout(body)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(spacing)
        outer.addWidget(self.scrolled(body))
        return layout

    def form(self, card):
        """A grid of rows in a card: caption, input, unit, mark, message."""
        grid = self.qt.QtWidgets.QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(4, 1)
        card.addLayout(grid)
        return grid

    def segments(self, labels, on_choose, tips=()):
        """Joined buttons of which exactly one is chosen; `on_choose(index)` runs on a click. (widget, buttons)."""
        widgets = self.qt.QtWidgets
        holder = widgets.QFrame()
        holder.setObjectName('segments')
        layout = widgets.QHBoxLayout(holder)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)
        group = widgets.QButtonGroup(holder)
        group.setExclusive(True)
        buttons = []
        for index, text in enumerate(labels):
            button = self.button(text, lambda index=index: on_choose(index), 'segment', tips[index] if tips else None)
            button.setCheckable(True)
            button.setChecked(index == 0)
            group.addButton(button)
            layout.addWidget(button)
            buttons.append(button)
        return holder, buttons
