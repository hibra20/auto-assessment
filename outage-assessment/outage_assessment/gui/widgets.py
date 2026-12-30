"""Qt widgets of the case manager, built for the binding that was found."""

from __future__ import annotations

from ..values import _format_pf_time
from .texts import FLOW_COLUMNS, FLOW_KINDS, MARK_FIXED, MARK_IN_CASE
from .tables import axis_ticks, column_widths, filter_rows, sort_rows, timeline_scale
from .theme import STATUS_TONES, Theme, tooltip_html


def _qt_enum(owner, path):
    """A Qt enum member by its scoped name ('AlignmentFlag.AlignLeft'); PyQt5 also knows the short name."""
    value = owner
    try:
        for part in path.split('.'):
            value = getattr(value, part)
        return value
    except AttributeError:
        return getattr(owner, path.split('.')[-1])


def _enum_int(value):
    """An enum member as int: PyQt6 enums carry .value, PyQt5 enums are ints."""
    return int(getattr(value, 'value', value))


def _build_qt_toolkit(binding, QtCore, QtGui, QtWidgets):
    """Qt needs its base classes at class definition, so the small widget classes are defined after loading Qt."""
    import types
    Qt = QtCore.Qt
    enum = lambda path, owner=Qt: _qt_enum(owner, path)
    view = QtWidgets.QAbstractItemView
    roles = {name: _enum_int(enum('ItemDataRole.' + name)) for name in
             ('DisplayRole', 'EditRole', 'ToolTipRole', 'TextAlignmentRole', 'BackgroundRole', 'ForegroundRole',
              'UserRole', 'CheckStateRole')}
    align_left = enum('AlignmentFlag.AlignLeft') | enum('AlignmentFlag.AlignVCenter')
    align_centre = enum('AlignmentFlag.AlignCenter')
    keys = {name: _enum_int(enum('Key.Key_' + name)) for name in
            ('Delete', 'Backspace', 'Space', 'Return', 'Enter', 'Escape', 'F2')}
    events = {name: _enum_int(enum('Type.' + name, QtCore.QEvent)) for name in
              ('KeyPress', 'ToolTip', 'MouseButtonPress', 'MouseButtonRelease', 'MouseButtonDblClick', 'Resize')}
    left_button = _enum_int(enum('MouseButton.LeftButton'))
    flags = types.SimpleNamespace(enabled=enum('ItemFlag.ItemIsEnabled'), selectable=enum('ItemFlag.ItemIsSelectable'),
                                  editable=enum('ItemFlag.ItemIsEditable'))
    antialias = enum('RenderHint.Antialiasing', QtGui.QPainter)
    no_pen = enum('PenStyle.NoPen')
    QShortcut = getattr(QtGui, 'QShortcut', None) or QtWidgets.QShortcut

    def colour(value):
        return QtGui.QColor(value)

    def is_key(event, *names):
        return _enum_int(event.key()) in {keys[name] for name in names}

    class KeyFilter(QtCore.QObject):
        """Keys of one widget: {key name: callback}; a callback returning False lets the key through."""

        def __init__(self, widget, mapping, guard=None):
            super().__init__(widget)
            self.mapping, self.guard = mapping, guard
            widget.installEventFilter(self)

        def eventFilter(self, obj, event):
            if _enum_int(event.type()) != events['KeyPress'] or (self.guard is not None and not self.guard()):
                return False
            if event.modifiers() & (enum('KeyboardModifier.ControlModifier') | enum('KeyboardModifier.AltModifier')):
                return False
            for name, callback in self.mapping.items():
                if is_key(event, *name.split('|')):
                    return callback() is not False
            return False

    class RowModel(QtCore.QAbstractTableModel):
        """The shown (key, cells) rows of a FilterTable; filtering and sorting happen before they arrive."""

        def __init__(self, table):
            super().__init__(table)
            self.table = table
            self.rows = []

        def rowCount(self, parent=QtCore.QModelIndex()):
            return 0 if parent.isValid() else len(self.rows)

        def columnCount(self, parent=QtCore.QModelIndex()):
            return 0 if parent.isValid() else len(self.table.columns)

        def headerData(self, section, orientation, role=roles['DisplayRole']):
            if _enum_int(role) == roles['DisplayRole'] and orientation == enum('Orientation.Horizontal'):
                return self.table.columns[section][1]
            return None

        def flags(self, index):
            result = flags.enabled | flags.selectable
            if index.isValid() and self.table.columns[index.column()][0] in self.table.editable:
                result |= flags.editable
            return result

        def data(self, index, role=roles['DisplayRole']):
            if not index.isValid():
                return None
            role = _enum_int(role)
            key, cells = self.rows[index.row()]
            value = cells[index.column()]
            if role in (roles['DisplayRole'], roles['EditRole']):
                if role == roles['EditRole'] and self.table.edit_text is not None:
                    return self.table.edit_text(key, index.column())
                return '' if value is None else str(value)
            if role == roles['ToolTipRole']:
                text = '' if value is None else str(value)
                return tooltip_html(text) if len(text) > 24 else None
            if role == roles['TextAlignmentRole']:
                return align_left
            if role == roles['UserRole']:
                return key
            if role == roles['BackgroundRole'] and self.table.tint is not None:
                tinted = self.table.tint(cells)
                return QtGui.QBrush(colour(tinted)) if tinted else None
            if role == roles['ForegroundRole'] and self.table.muted is not None and self.table.muted(cells):
                return QtGui.QBrush(colour(Theme.MUTED))
            return None

        def setData(self, index, value, role=roles['EditRole']):
            if _enum_int(role) != roles['EditRole'] or self.table.on_edit is None:
                return False
            key, _ = self.rows[index.row()]
            self.table.on_edit(key, index.column(), str(value))
            return True

        def replace(self, rows):
            self.beginResetModel()
            self.rows = rows
            self.endResetModel()

    class PillDelegate(QtWidgets.QStyledItemDelegate):
        """A status cell as a small rounded pill whose colour says what the status means."""

        def paint(self, painter, option, index):
            text = index.data()
            if not text:
                QtWidgets.QStyledItemDelegate.paint(self, painter, option, index)
                return
            self.initStyleOption(option, index)
            option.text = ''
            style = option.widget.style() if option.widget is not None else QtWidgets.QApplication.style()
            style.drawControl(enum('ControlElement.CE_ItemViewItem', QtWidgets.QStyle), option, painter, option.widget)
            foreground, background = Theme.TONES[STATUS_TONES.get(text, 'neutral')]
            painter.save()
            painter.setRenderHint(antialias)
            metrics = QtGui.QFontMetrics(option.font)
            label = metrics.elidedText(text, enum('TextElideMode.ElideRight'), max(20, option.rect.width() - 28))
            width = metrics.horizontalAdvance(label) + 16
            height = metrics.height() + 4
            rect = QtCore.QRectF(option.rect.x() + 8, option.rect.center().y() - height / 2.0 + 0.5, width, height)
            painter.setPen(no_pen)
            painter.setBrush(colour(background))
            painter.drawRoundedRect(rect, height / 2.0, height / 2.0)
            font = QtGui.QFont(option.font)
            font.setWeight(enum('Weight.DemiBold', QtGui.QFont))
            painter.setFont(font)
            painter.setPen(colour(foreground))
            painter.drawText(rect, align_centre, label)
            painter.restore()

    class CheckDelegate(QtWidgets.QStyledItemDelegate):
        """A check box drawn in the theme: ticked (part of it), empty (free) or a 'fixed' pill (cannot be ticked)."""

        CHECKED = (MARK_IN_CASE, '\u2611')
        FIXED = (MARK_FIXED,)

        def paint(self, painter, option, index):
            value = index.data()
            self.initStyleOption(option, index)
            option.text = ''
            style = option.widget.style() if option.widget is not None else QtWidgets.QApplication.style()
            style.drawControl(enum('ControlElement.CE_ItemViewItem', QtWidgets.QStyle), option, painter, option.widget)
            painter.save()
            painter.setRenderHint(antialias)
            if value in self.FIXED:
                metrics = QtGui.QFontMetrics(option.font)
                width, height = metrics.horizontalAdvance('fixed') + 14, metrics.height() + 2
                rect = QtCore.QRectF(option.rect.x() + 8, option.rect.center().y() - height / 2.0 + 0.5, width, height)
                painter.setPen(no_pen)
                painter.setBrush(colour(Theme.NEUTRAL_SOFT))
                painter.drawRoundedRect(rect, height / 2.0, height / 2.0)
                painter.setPen(colour(Theme.NEUTRAL))
                painter.drawText(rect, align_centre, 'fixed')
            else:
                side = max(12, min(16, option.rect.height() - 12))
                rect = QtCore.QRectF(option.rect.x() + 10, option.rect.center().y() - side / 2.0 + 0.5, side, side)
                if value in self.CHECKED:
                    painter.setPen(no_pen)
                    painter.setBrush(colour(Theme.PRIMARY))
                    painter.drawRoundedRect(rect, 3.5, 3.5)
                    pen = QtGui.QPen(colour('#FFFFFF'), 2.0)
                    pen.setCapStyle(enum('PenCapStyle.RoundCap'))
                    pen.setJoinStyle(enum('PenJoinStyle.RoundJoin'))
                    painter.setPen(pen)
                    path = QtGui.QPainterPath()
                    path.moveTo(rect.left() + side * 0.24, rect.top() + side * 0.52)
                    path.lineTo(rect.left() + side * 0.43, rect.top() + side * 0.70)
                    path.lineTo(rect.left() + side * 0.77, rect.top() + side * 0.32)
                    painter.drawPath(path)
                else:
                    painter.setPen(QtGui.QPen(colour(Theme.BORDER_STRONG), 1.4))
                    painter.setBrush(colour(Theme.SURFACE))
                    painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 3.5, 3.5)
            painter.restore()

    class FilterHeader(QtWidgets.QHeaderView):
        """The column headings with a filter input under each one, inside the header itself.

        The heading keeps its click-to-sort behaviour; the inputs follow column
        widths, resizing and horizontal scrolling, so a filter always stands under its column.
        """

        def __init__(self, table):
            super().__init__(enum('Orientation.Horizontal'), table.view)
            self.table = table
            self.inputs = []
            self.setSectionsClickable(True)
            self.setHighlightSections(False)
            self.setDefaultAlignment(align_left)
            self.sectionResized.connect(lambda *_args: self.place_inputs())
            self.sectionMoved.connect(lambda *_args: self.place_inputs())

        def label_height(self):
            return QtGui.QFontMetrics(self.font()).height() + round(12 * self.table.dialog.zoom)

        def input_height(self):
            return QtGui.QFontMetrics(self.font()).height() + round(14 * self.table.dialog.zoom)

        def sizeHint(self):
            hint = super().sizeHint()
            hint.setHeight(self.label_height() + (self.input_height() + round(6 * self.table.dialog.zoom)
                                                  if self.table.filters else 0))
            return hint

        def paintSection(self, painter, rect, logical):
            painter.save()
            super().paintSection(painter, QtCore.QRect(rect.x(), rect.y(), rect.width(), self.label_height()), logical)
            painter.restore()

        def updateGeometries(self):
            super().updateGeometries()
            self.place_inputs()

        def viewportEvent(self, event):
            if _enum_int(event.type()) == events['ToolTip']:
                logical = self.logicalIndexAt(event.pos())
                if logical >= 0 and event.pos().y() <= self.label_height():
                    QtWidgets.QToolTip.showText(event.globalPos(), tooltip_html(self.table.heading_tip(logical)), self)
                    return True
            return super().viewportEvent(event)

        def place_inputs(self):
            top, height = self.label_height() + 1, self.input_height()
            for logical, widget in enumerate(self.inputs):
                x = self.sectionViewportPosition(logical)
                widget.setGeometry(x + 3, top, max(24, self.sectionSize(logical) - 6), height)
                widget.setVisible(not self.isSectionHidden(logical))

    class FilterTable(QtWidgets.QWidget):
        """A table whose header sorts on click and filters per column directly under it.

        `columns`: (id, heading, width, stretch, choices); choices None for text,
        else labels or (label, value) pairs. A text column filters by "contains"
        (any case), a column with choices by an exact value. Filtering and
        sorting change only what is shown, never the rows. `filters=False` leaves
        the filter line out, for a table that is always short.
        """

        ALL = 'All'

        def __init__(self, dialog, columns, selection='extended', tips=None, empty_text='No entries',
                     check_column=None, pill_columns=(), editable=(), tint=None, muted=None, filters=True):
            super().__init__()
            self.dialog = dialog
            self.columns = columns
            self.filters = filters
            self.rows = []
            self.shown = None
            self.sort_column, self.descending = None, False
            self.empty_text = empty_text
            self.editable = set(editable)
            self.tint, self.muted = tint, muted
            self.on_edit = self.edit_text = None
            self.check_column, self.on_tick, self.ticking = check_column, None, False
            layout = QtWidgets.QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(round(6 * dialog.zoom))
            self.frame = QtWidgets.QFrame()
            self.frame.setObjectName('tableFrame')
            self.frame.setStyleSheet('QFrame#tableFrame {{ border: 1px solid {}; border-radius: 8px; background: {}; }}'
                                     .format(Theme.BORDER, Theme.SURFACE))
            inner = QtWidgets.QVBoxLayout(self.frame)
            inner.setContentsMargins(1, 1, 1, 1)
            self.view = QtWidgets.QTableView()
            self.view.setFrameShape(enum('Shape.NoFrame', QtWidgets.QFrame))
            self.model = RowModel(self)
            self.header = FilterHeader(self)
            self.view.setHorizontalHeader(self.header)
            self.view.setModel(self.model)
            self.view.verticalHeader().hide()
            self.view.setShowGrid(False)
            self.view.setWordWrap(False)
            self.view.setAlternatingRowColors(True)
            self.view.setTextElideMode(enum('TextElideMode.ElideRight'))
            self.view.setSelectionBehavior(enum('SelectionBehavior.SelectRows', view))
            self.view.setSelectionMode(enum('SelectionMode.ExtendedSelection' if selection == 'extended'
                                            else 'SelectionMode.SingleSelection', view))
            self.view.setEditTriggers(enum('EditTrigger.DoubleClicked', view) | enum('EditTrigger.EditKeyPressed', view)
                                      if self.editable else enum('EditTrigger.NoEditTriggers', view))
            self.view.setHorizontalScrollMode(enum('ScrollMode.ScrollPerPixel', view))
            self.view.setVerticalScrollMode(enum('ScrollMode.ScrollPerPixel', view))
            self.view.horizontalScrollBar().valueChanged.connect(lambda *_args: self.header.place_inputs())
            inner.addWidget(self.view)
            layout.addWidget(self.frame, 1)
            self.header.sectionClicked.connect(self.toggle_sort)
            self.delegates = []
            for index, column in enumerate(columns):
                delegate = None
                if index == check_column:
                    delegate = CheckDelegate(self.view)
                elif column[0] in pill_columns:
                    delegate = PillDelegate(self.view)
                if delegate is not None:
                    self.view.setItemDelegateForColumn(index, delegate)
                    self.delegates.append(delegate)
            self.choice_values = []
            for index, (name, heading, _, _, choices) in enumerate(columns if filters else ()):
                if choices:
                    pairs = [item if isinstance(item, tuple) else (item, item) for item in choices]
                    widget = QtWidgets.QComboBox(self.header)
                    widget.addItems([self.ALL] + [label for label, _ in pairs])
                    widget.currentIndexChanged.connect(dialog.safe(self.render))
                    self.choice_values.append(dict(pairs))
                    hint = 'Shows only rows with this {}.'.format(heading)
                else:
                    widget = QtWidgets.QLineEdit(self.header)
                    widget.setPlaceholderText('Filter')
                    widget.setClearButtonEnabled(True)
                    widget.textChanged.connect(lambda *_args: self.timer.start())
                    KeyFilter(widget, {'Escape': lambda edit=widget: edit.clear() if edit.text() else False})
                    self.choice_values.append(None)
                    hint = 'Shows only rows whose {} contains this text (any case).'.format(heading)
                widget.setObjectName('filter')
                widget.setToolTip(tooltip_html(hint))
                self.header.inputs.append(widget)
            self.tips = tips or {}
            # Filter after a short pause so that typing stays responsive with many rows.
            self.timer = QtCore.QTimer(self)
            self.timer.setSingleShot(True)
            self.timer.setInterval(120)
            self.timer.timeout.connect(dialog.safe(self.render))
            footer = QtWidgets.QHBoxLayout()
            footer.setContentsMargins(2, 0, 0, 0)
            self.count = QtWidgets.QLabel('')
            self.count.setObjectName('counter')
            footer.addWidget(self.count)
            self.clear = QtWidgets.QPushButton('Clear filters')
            self.clear.setObjectName('ghost')
            self.clear.setCursor(enum('CursorShape.PointingHandCursor'))
            self.clear.clicked.connect(dialog.safe(self.clear_filters))
            self.clear.hide()
            footer.addWidget(self.clear)
            footer.addStretch(1)
            layout.addLayout(footer)
            self.count.setVisible(filters)
            self.empty = QtWidgets.QLabel(self.view.viewport())
            self.empty.setObjectName('muted')
            self.empty.setAlignment(align_centre)
            self.empty.setWordWrap(True)
            self.view.viewport().installEventFilter(self)
            self._widths = None
            self.apply_zoom()

        def apply_zoom(self):
            zoom = self.dialog.zoom
            self.view.verticalHeader().setDefaultSectionSize(round(32 * zoom))
            self.header.setMinimumHeight(self.header.sizeHint().height())
            self.header.setMaximumHeight(self.header.sizeHint().height())
            self.header.setMinimumSectionSize(round(40 * zoom))
            self._widths = None
            self.layout_columns()

        def layout_columns(self):
            """Stretching columns share the spare width; narrow panes scroll instead of squeezing every field."""
            width = self.view.viewport().width()
            if width <= 1:
                return
            zoom = self.dialog.zoom
            minimum = [round(max(50, min(base, 120 if stretch else 140)) * zoom) for _, _, base, stretch, _ in self.columns]
            widths = column_widths([(round(base * zoom), stretch) for _, _, base, stretch, _ in self.columns],
                                   max(width, sum(minimum)))
            widths = [max(value, least) for value, least in zip(widths, minimum)]
            if widths != self._widths:
                self._widths = widths
                for index, value in enumerate(widths):
                    self.header.resizeSection(index, value)
            self.header.place_inputs()

        def eventFilter(self, obj, event):
            kind = _enum_int(event.type())
            if kind == events['Resize']:
                self.empty.setGeometry(obj.rect().adjusted(12, 0, -12, 0))
                self.layout_columns()
            elif kind in (events['MouseButtonPress'], events['MouseButtonRelease'], events['MouseButtonDblClick']):
                return self.tick_selected(kind, event)
            return False

        def tick_selected(self, kind, event):
            """The check box of one of several selected rows stands for all of them: on_tick(key) is called and the
            view does not get the click, which would leave only the clicked row selected."""
            if kind == events['MouseButtonRelease']:
                taken, self.ticking = self.ticking, False
                return taken
            self.ticking = False
            if self.on_tick is None or _enum_int(event.button()) != left_button or _enum_int(event.modifiers()):
                return False
            index = self.view.indexAt(event.position().toPoint() if hasattr(event, 'position') else event.pos())
            key, chosen = self.key_at(index), self.selection()
            if index.column() != self.check_column or key not in chosen or len(chosen) < 2:
                return False
            self.ticking = True
            self.on_tick(key)
            return True

        def heading_tip(self, logical):
            tip = self.tips.get(self.columns[logical][0])
            return (tip + '\n\n' if tip else '') + 'Click the heading to sort, click again to reverse.'

        def active_filters(self):
            filters = {}
            for index, widget in enumerate(self.header.inputs):
                choices = self.choice_values[index]
                if choices is None and widget.text().strip():
                    filters[index] = ('contains', widget.text().strip())
                elif choices is not None and widget.currentIndex() > 0:
                    text = widget.currentText()
                    filters[index] = ('equals', choices.get(text, text))
            return filters

        def set_rows(self, rows):
            rows = list(rows)
            if rows == self.rows and self.shown is not None:
                return  # nothing changed: keep the selection and the scroll position
            self.rows = rows
            self.render()

        def render(self):
            self.timer.stop()
            filters = self.active_filters()
            rows = filter_rows(self.rows, filters)
            if self.sort_column is not None:
                rows = sort_rows(rows, self.sort_column, self.descending)
            if rows != self.shown:
                keep, current = self.selection(), self.current()
                scroll = self.view.verticalScrollBar().value()
                self.model.replace(rows)
                self.shown = rows
                self.select(keep, current)
                self.view.verticalScrollBar().setValue(scroll)
            self.count.setText('{} of {} shown'.format(len(rows), len(self.rows)) if filters else
                               '{} {}'.format(len(rows), 'entry' if len(rows) == 1 else 'entries'))
            self.clear.setVisible(bool(filters))
            self.empty.setText('No matching entries' if filters else self.empty_text)
            self.empty.setVisible(not rows)
            self.empty.setGeometry(self.view.viewport().rect().adjusted(12, 0, -12, 0))
            if self.sort_column is None:
                self.header.setSortIndicatorShown(False)
            else:
                self.header.setSortIndicatorShown(True)
                self.header.setSortIndicator(self.sort_column, enum('SortOrder.DescendingOrder' if self.descending
                                                                    else 'SortOrder.AscendingOrder'))

        def row_of(self, key):
            for row, (item, _) in enumerate(self.model.rows):
                if str(item) == str(key):
                    return row
            return None

        def select(self, keys, current=None):
            model = self.view.selectionModel()
            model.clearSelection()
            command = enum('SelectionFlag.Select', QtCore.QItemSelectionModel) | \
                enum('SelectionFlag.Rows', QtCore.QItemSelectionModel)
            for key in keys:
                row = self.row_of(key)
                if row is not None:
                    model.select(self.model.index(row, 0), command)
            row = self.row_of(current) if current is not None else None
            if row is not None:
                model.setCurrentIndex(self.model.index(row, 0), enum('SelectionFlag.NoUpdate', QtCore.QItemSelectionModel))
                self.view.scrollTo(self.model.index(row, 0))

        def selection(self):
            rows = sorted({index.row() for index in self.view.selectionModel().selectedRows()})
            return tuple(str(self.model.rows[row][0]) for row in rows if row < len(self.model.rows))

        def current(self):
            index = self.view.currentIndex()
            return str(self.model.rows[index.row()][0]) if index.isValid() and index.row() < len(self.model.rows) else None

        def key_at(self, index):
            return str(self.model.rows[index.row()][0]) if index.isValid() and index.row() < len(self.model.rows) else None

        def toggle_sort(self, column):
            if self.sort_column == column:
                self.descending = not self.descending
            else:
                self.sort_column, self.descending = column, False
            self.render()

        def clear_filters(self):
            for index, widget in enumerate(self.header.inputs):
                widget.blockSignals(True)
                if self.choice_values[index] is None:
                    widget.clear()
                else:
                    widget.setCurrentIndex(0)
                widget.blockSignals(False)
            self.render()

        def focus_filter(self, column):
            widget = self.header.inputs[column]
            widget.setFocus()
            if hasattr(widget, 'selectAll'):
                widget.selectAll()

    class Timeline(QtWidgets.QWidget):
        """The case's planned outages as bars on one axis; long empty gaps are drawn short and hatched."""

        def __init__(self, dialog):
            super().__init__()
            self.dialog = dialog
            self.items, self.overlaps, self.bars = [], [], []
            self.setMouseTracking(True)

        def set_items(self, items, overlaps):
            self.items, self.overlaps = items, overlaps
            self.setMinimumHeight(self.wanted_height())
            self.update()

        def wanted_height(self):
            zoom = self.dialog.zoom
            if not self.items:
                return round(44 * zoom)
            return round((14 + 28 * len(self.items) + 30) * zoom)

        def sizeHint(self):
            return QtCore.QSize(480, self.wanted_height())

        def paintEvent(self, _event):
            zoom = self.dialog.zoom
            painter = QtGui.QPainter(self)
            painter.setRenderHint(antialias)
            painter.fillRect(self.rect(), colour(Theme.SURFACE))
            metrics = QtGui.QFontMetrics(self.font())
            self.bars = []
            if not self.items:
                painter.setPen(colour(Theme.MUTED))
                painter.drawText(self.rect().adjusted(4, 0, 0, 0), align_left,
                                 'No planned outage with a readable window in this case.')
                return
            width = max(self.width(), 320)
            label_width = round(min(190 * zoom, max(96 * zoom, width * 0.3)))
            row_height, top, right_pad = round(28 * zoom), round(8 * zoom), round(14 * zoom)
            position, breaks = timeline_scale([(start, end) for _, start, end, _ in self.items],
                                              width - label_width - right_pad)
            x = lambda moment: label_width + position(moment)
            bottom = top + row_height * len(self.items)
            for left, right in breaks:
                band = QtCore.QRectF(label_width + left, top - 4, right - left, bottom - top + 4)
                painter.fillRect(band, colour(Theme.GAP))
                painter.fillRect(band, QtGui.QBrush(colour(Theme.BORDER_STRONG), enum('BrushStyle.BDiagPattern')))
            for start, end in self.overlaps:
                painter.fillRect(QtCore.QRectF(x(start), top - 4, max(x(end) - x(start), 2), bottom - top + 4),
                                 colour(Theme.OVERLAP))
            for index, (name, start, end, kind) in enumerate(self.items):
                y = top + index * row_height
                if index:
                    painter.setPen(QtGui.QPen(colour(Theme.DIVIDER), 1))
                    painter.drawLine(0, y, width, y)
                painter.setPen(colour(Theme.TEXT))
                text = metrics.elidedText(name, enum('TextElideMode.ElideRight'), label_width - 16)
                painter.drawText(QtCore.QRectF(4, y, label_width - 12, row_height), align_left, text)
                left = x(start)
                bar = QtCore.QRectF(left, y + 6 * zoom, max(x(end) - left, 4), row_height - 12 * zoom)
                painter.setPen(no_pen)
                painter.setBrush(colour({'case': Theme.PRIMARY, 'variation': Theme.VARIATION}.get(kind, Theme.FIXED)))
                painter.drawRoundedRect(bar, 4, 4)
                self.bars.append((bar.adjusted(-2, -4, 2, 4), name, start, end, kind))
            painter.setPen(QtGui.QPen(colour(Theme.BORDER_STRONG), 1))
            painter.drawLine(label_width, bottom + 3, width - right_pad, bottom + 3)
            painter.setPen(colour(Theme.MUTED))
            first = min(item[1] for item in self.items)
            last = max(item[2] for item in self.items)
            caption = QtCore.QRectF(label_width, bottom + 6, width - label_width - right_pad, metrics.height() + 4)
            painter.drawText(caption, enum('AlignmentFlag.AlignLeft') | enum('AlignmentFlag.AlignTop'),
                             _format_pf_time(first))
            painter.drawText(caption, enum('AlignmentFlag.AlignRight') | enum('AlignmentFlag.AlignTop'),
                             _format_pf_time(last))

        def event(self, event):
            if _enum_int(event.type()) == events['ToolTip']:
                point = event.pos()
                for rect, name, start, end, kind in self.bars:
                    if rect.contains(QtCore.QPointF(point)):
                        QtWidgets.QToolTip.showText(event.globalPos(), tooltip_html('{}\n{} to {}\n{}'.format(
                            name, _format_pf_time(start), _format_pf_time(end),
                            {'case': 'Case outage', 'variation': 'Network variation, in force from its start on'}.get(
                                kind, 'Fixed background outage'))), self)
                        return True
                QtWidgets.QToolTip.showText(event.globalPos(), tooltip_html(
                    'Planning windows only. Hatched bands compress long gaps; bar lengths across those gaps are not '
                    'to scale.'), self)
                return True
            return super().event(event)

    class VariationTree(QtWidgets.QTreeWidget):
        """The network variations in their folders, and beside each one on a common time axis when it is in force.

        Column 0 is the tree, column 1 the axis. The drawing follows the ticks: violet counts for the topology.
        """

        NAME, TIME = 0, 1
        PAD = 10

        def __init__(self, dialog):
            super().__init__()
            self.dialog = dialog
            self.first, self.last, self.windows, self.rows = 0.0, 1.0, [], []
            self.whole, self.on_view, self.drag, self.row_extra, self.stage_names = (0.0, 1.0), None, None, 0, False
            self.setColumnCount(2)
            self.axis = VariationAxis(self)
            self.setHeader(self.axis)
            self.setHeaderLabels(['Network variation', ''])
            self.delegate = VariationDelegate(self)
            self.setItemDelegateForColumn(self.TIME, self.delegate)
            self.setSelectionMode(enum('SelectionMode.NoSelection', view))
            self.setFocusPolicy(enum('FocusPolicy.StrongFocus'))
            self.setUniformRowHeights(True)

        def add_row(self, parent, name, stages, active=True):
            """A folder or variation below `parent` with its [(time, name)] stages; a folder has active=None."""
            item = QtWidgets.QTreeWidgetItem(parent, [name, ''])
            item.setData(self.TIME, roles['UserRole'], len(self.rows))
            self.rows.append((stages, active))
            return item

        def below(self, item):
            """Every row under `item`."""
            for number in range(item.childCount()):
                yield item.child(number)
                yield from self.below(item.child(number))

        def is_folder(self, item):
            return self.rows[item.data(self.TIME, roles['UserRole'])][1] is None

        def tickable(self, item=None):
            """The variations with a tick box under `item`, else in the whole tree."""
            return [row for row in self.below(item or self.invisibleRootItem()) if row.data(self.NAME, roles['UserRole'])]

        def follow(self, changed=None):
            """Hand the tick of a `changed` folder down to its variations, then let every folder show the ticks in it.

            Qt's own automatic ticks give a folder no box once it holds a variation without one.
            """
            on, off, part = (enum('CheckState.' + name) for name in ('Checked', 'Unchecked', 'PartiallyChecked'))
            self.blockSignals(True)
            try:
                if changed is not None and self.is_folder(changed):
                    for row in self.tickable(changed):
                        row.setCheckState(self.NAME, changed.checkState(self.NAME))
                for folder in filter(self.is_folder, self.below(self.invisibleRootItem())):
                    states = [row.checkState(self.NAME) for row in self.tickable(folder)]
                    if states:
                        folder.setCheckState(self.NAME, part if on in states and off in states else states[0])
            finally:
                self.blockSignals(False)
            self.redraw()

        def set_axis(self, first, last, windows):
            """Show `first` to `last`, with the planned outages of `windows` shaded."""
            self.whole, self.windows = (first, last), windows
            self.view_time(first, last)

        # --- the part of the axis in view ---
        SHORTEST = 6 * 3600.0

        def view_time(self, first, last):
            """Show `first` to `last`, held inside the whole axis."""
            begin, end = self.whole
            span = min(max(last - first, self.SHORTEST), end - begin)
            self.first = min(max(first, begin), end - span)
            self.last = self.first + span
            self.redraw()
            if self.on_view is not None:
                self.on_view()

        def zoom_time(self, factor, moment=None):
            """Show a stretch `factor` times as long; `moment` (else the middle) keeps its place."""
            moment = (self.first + self.last) / 2.0 if moment is None else moment
            span = min(max((self.last - self.first) * factor, self.SHORTEST), self.whole[1] - self.whole[0])
            first = moment - (moment - self.first) / (self.last - self.first) * span
            self.view_time(first, first + span)

        def moment_at(self, x):
            """The time at the x of the viewport, None left of the axis."""
            left = self.columnViewportPosition(self.TIME) + self.PAD
            width = max(self.columnWidth(self.TIME) - 2 * self.PAD, 1)
            return None if x < left - self.PAD else self.first + (x - left) / width * (self.last - self.first)

        def wheelEvent(self, event):
            point = event.position() if hasattr(event, 'position') else event.posF()
            moment, turn = self.moment_at(point.x()), event.angleDelta().y()
            if moment is None or not turn or not event.modifiers() & enum('KeyboardModifier.ControlModifier'):
                super().wheelEvent(event)
                return
            self.zoom_time(0.8 if turn > 0 else 1.25, moment)
            event.accept()

        def mousePressEvent(self, event):
            moment = self.moment_at(event.pos().x())
            if moment is not None and _enum_int(event.button()) == left_button:
                self.drag = (event.pos().x(), self.first, self.last)
                return
            super().mousePressEvent(event)

        def mouseMoveEvent(self, event):
            if self.drag is None:
                super().mouseMoveEvent(event)
                return
            start, first, last = self.drag
            moved = (event.pos().x() - start) / max(self.columnWidth(self.TIME) - 2 * self.PAD, 1) * (last - first)
            self.view_time(first - moved, last - moved)

        def mouseReleaseEvent(self, event):
            self.drag = None
            super().mouseReleaseEvent(event)

        def mouseDoubleClickEvent(self, event):
            if self.moment_at(event.pos().x()) is None:
                super().mouseDoubleClickEvent(event)
            else:
                self.view_time(*self.whole)

        def set_row_extra(self, pixels):
            """Rows higher by `pixels`."""
            self.row_extra = pixels
            self.scheduleDelayedItemsLayout()
            self.redraw()

        def redraw(self):
            self.axis.viewport().update()
            self.viewport().update()

        def fit(self):
            """The names as wide as they need, but at most two fifths of the tree; the axis takes the rest."""
            self.resizeColumnToContents(self.NAME)
            self.setColumnWidth(self.NAME, min(self.columnWidth(self.NAME) + 12, round(self.dialog.zoom * 380)))

        def position(self, moment, rect):
            """x of `moment` in the cell `rect`, held inside it."""
            share = (moment - self.first) / (self.last - self.first)
            return rect.left() + self.PAD + min(1.0, max(0.0, share)) * max(rect.width() - 2 * self.PAD, 1)

        def ticks(self, width, metrics):
            return axis_ticks(self.first, self.last, max(2, int(width / (metrics.horizontalAdvance('2026-12-30') + 28))))

    class VariationAxis(QtWidgets.QHeaderView):
        """The heading of the tree with the dates of the time axis over column 1."""

        def __init__(self, tree):
            super().__init__(enum('Orientation.Horizontal'), tree)
            self.tree = tree
            self.setStretchLastSection(True)
            self.setDefaultAlignment(align_left)

        def paintSection(self, painter, rect, logical):
            painter.save()
            super().paintSection(painter, rect, logical)
            painter.restore()
            if logical != self.tree.TIME:
                return
            painter.save()
            painter.setClipRect(rect)
            metrics = QtGui.QFontMetrics(self.font())
            for moment, text in self.tree.ticks(rect.width(), metrics):
                x = self.tree.position(moment, rect)
                painter.setPen(QtGui.QPen(colour(Theme.BORDER_STRONG), 1))
                painter.drawLine(QtCore.QPointF(x, rect.bottom() - 5), QtCore.QPointF(x, rect.bottom()))
                wide = metrics.horizontalAdvance(text) + 4
                left = min(max(rect.left() + 2.0, x - wide / 2.0), rect.right() - wide - 2.0)
                painter.setPen(colour(Theme.MUTED))
                painter.drawText(QtCore.QRectF(left, rect.top(), wide, rect.height() - 4), align_centre, text)
            painter.restore()

    class VariationDelegate(QtWidgets.QStyledItemDelegate):
        """The time axis of one row: a bar from the first stage on, a line for every stage."""

        def __init__(self, tree):
            super().__init__(tree)
            self.tree = tree

        def sizeHint(self, option, index):
            hint = super().sizeHint(option, index)
            return QtCore.QSize(hint.width(), hint.height() + self.tree.row_extra)

        def paint(self, painter, option, index):
            tree, rect = self.tree, option.rect
            number = index.data(roles['UserRole'])
            if number is None:
                return
            stages, active = tree.rows[number]
            x = lambda moment: tree.position(moment, rect)
            metrics = QtGui.QFontMetrics(option.font)
            painter.save()
            painter.setRenderHint(antialias)
            painter.setClipRect(rect)
            for start, end in tree.windows:
                if end >= tree.first and start <= tree.last:
                    painter.fillRect(QtCore.QRectF(x(start), rect.top(), max(x(end) - x(start), 2), rect.height()),
                                     colour(Theme.OVERLAP))
            painter.setPen(QtGui.QPen(colour(Theme.DIVIDER), 1))
            for moment, _text in tree.ticks(rect.width(), metrics):
                painter.drawLine(QtCore.QPointF(x(moment), rect.top()), QtCore.QPointF(x(moment), rect.bottom() + 1))
            shown = [moment for moment, _name in stages if tree.first <= moment <= tree.last]
            if active is None:
                painter.setPen(QtGui.QPen(colour(Theme.FAINT), 2))
                for moment in shown:
                    painter.drawLine(QtCore.QPointF(x(moment), rect.center().y() - 4),
                                     QtCore.QPointF(x(moment), rect.center().y() + 4))
            elif not stages or stages[0][0] > tree.last:
                painter.setPen(colour(Theme.MUTED))
                text = 'from {} \u203a'.format(_format_pf_time(stages[0][0])) if stages else 'no expansion stage'
                painter.drawText(QtCore.QRectF(rect).adjusted(tree.PAD, 0, -tree.PAD, 0),
                                 enum('AlignmentFlag.AlignVCenter') | enum(
                                     'AlignmentFlag.AlignRight' if stages else 'AlignmentFlag.AlignLeft'), text)
            else:
                checked = index.sibling(index.row(), tree.NAME).data(roles['CheckStateRole'])
                counts = active and _enum_int(checked or 0) != 0
                shade = colour(Theme.VARIATION if counts else Theme.FAINT)
                left, height = x(max(stages[0][0], tree.first)), max(8.0, rect.height() * 0.42)
                bar = QtCore.QRectF(left, rect.center().y() - height / 2.0 + 0.5, max(x(tree.last) - left, 3), height)
                soft = QtGui.QColor(shade)
                soft.setAlpha(90 if active else 0)
                painter.setPen(QtGui.QPen(shade, 1, enum('PenStyle.SolidLine' if active else 'PenStyle.DashLine')))
                painter.setBrush(soft)
                painter.drawRoundedRect(bar, 3, 3)
                painter.setPen(QtGui.QPen(shade, 3))
                for moment in shown:
                    painter.drawLine(QtCore.QPointF(x(moment), bar.top() - 2), QtCore.QPointF(x(moment), bar.bottom() + 2))
                if tree.stage_names:
                    painter.setPen(colour(Theme.TEXT if active else Theme.MUTED))
                    ends = [moment for moment, _name in stages[1:]] + [tree.last]
                    for (moment, name), end in zip(stages, ends):
                        left, right = x(max(moment, tree.first)) + 6, x(min(end, tree.last)) - 4
                        if right - left > 24 and moment <= tree.last and end >= tree.first:
                            painter.drawText(QtCore.QRectF(left, rect.top(), right - left, rect.height()), align_left,
                                             metrics.elidedText(name, enum('TextElideMode.ElideRight'), int(right - left)))
            painter.restore()

    class TopologyStrip(QtWidgets.QWidget):
        """The planned states over the period as blocks; equal states share a colour and a letter."""

        COLOURS = (Theme.GAP, Theme.PRIMARY_SOFT, Theme.OVERLAP, Theme.SUCCESS_SOFT, Theme.DANGER_SOFT,
                   Theme.SELECTED, Theme.WARNING_SOFT, Theme.BORDER_STRONG)

        def __init__(self, on_select):
            super().__init__()
            self.on_select, self.segments, self.blocks, self.selected = on_select, [], [], None
            self.setMinimumHeight(48)

        def set_segments(self, segments):
            self.segments, self.selected = list(segments), None
            self.update()

        def paintEvent(self, _event):
            painter = QtGui.QPainter(self)
            painter.setRenderHint(antialias)
            painter.fillRect(self.rect(), colour(Theme.SURFACE))
            self.blocks = []
            if not self.segments:
                painter.setPen(colour(Theme.MUTED))
                painter.drawText(self.rect(), align_left, 'No planned outage with a readable window.')
                return
            first, last = self.segments[0]['start'], self.segments[-1]['end']
            scale = (self.width() - 2) / (last - first)
            height = self.height() - 22
            names = []
            for segment in self.segments:
                if segment['state'] not in names:
                    names.append(segment['state'])
            for index, segment in enumerate(self.segments):
                left = 1 + (segment['start'] - first) * scale
                block = QtCore.QRectF(left, 4, max((segment['end'] - segment['start']) * scale, 2), height)
                self.blocks.append(block)
                painter.fillRect(block, colour(self.COLOURS[names.index(segment['state']) % len(self.COLOURS)]))
                painter.setPen(QtGui.QPen(colour(Theme.PRIMARY if index == self.selected else Theme.BORDER_STRONG),
                                          2 if index == self.selected else 1))
                painter.drawRect(block)
                if index and set(segment['stages']) - set(self.segments[index - 1]['stages']):
                    painter.setPen(QtGui.QPen(colour(Theme.VARIATION), 4))
                    painter.drawLine(QtCore.QPointF(left + 1, 2), QtCore.QPointF(left + 1, 6 + height))
                if block.width() > 16:
                    painter.setPen(colour(Theme.TEXT))
                    painter.drawText(block, enum('AlignmentFlag.AlignCenter'), segment['state'])
            painter.setPen(colour(Theme.MUTED))
            caption = QtCore.QRectF(1, height + 5, self.width() - 2, 18)
            painter.drawText(caption, enum('AlignmentFlag.AlignLeft'), _format_pf_time(first))
            painter.drawText(caption, enum('AlignmentFlag.AlignRight'), _format_pf_time(last))

        def mousePressEvent(self, event):
            point = QtCore.QPointF(event.position() if hasattr(event, 'position') else event.pos())
            for index, block in enumerate(self.blocks):
                if block.contains(point):
                    self.selected = index
                    self.update()
                    self.on_select(index)
                    return

    class MethodDiagram(QtWidgets.QWidget):
        """One n-1 method as a flowchart: the reference and two planning cases, per topology the steps of the method."""

        WIDTH, COLUMN, GAP = 1110, 356, 21
        HEIGHTS = {'matrix': 104, 'bars': 88, 'taken': 40, 'some': 100, 'all': 100, 'ask': 40}
        TOP = 134       # where the columns start
        ORIGIN = 122    # where the topologies of a column come from, above its first topology

        def __init__(self, steps, ac_line):
            super().__init__()
            self.steps, self.ac_line = tuple(steps), ac_line
            block = 58 + sum(self.HEIGHTS[step[0]] + 12 for step in self.steps)
            self.end = self.TOP + 46 + self.ORIGIN + max(len(column[2]) for column in FLOW_COLUMNS) * (block + 10)
            self.setFixedSize(self.WIDTH, self.end + 112)

        def box(self, painter, rect, kind, title, detail='', top=False):
            fill, border, text = FLOW_KINDS[kind]
            painter.setPen(QtGui.QPen(colour(border), 1.3))
            painter.setBrush(colour(fill))
            painter.drawRoundedRect(rect, 7, 7)
            painter.setPen(colour(text))
            bold = QtGui.QFont(self.font())
            bold.setBold(True)
            painter.setFont(bold)
            centre = _enum_int(enum('AlignmentFlag.AlignCenter'))
            if top or detail:
                painter.drawText(QtCore.QRectF(rect.left(), rect.top() + 4, rect.width(), 16), centre, title)
                painter.setFont(self.font())
                if detail:
                    painter.drawText(QtCore.QRectF(rect.left(), rect.top() + 20, rect.width(), 15), centre, detail)
            else:
                painter.drawText(rect, centre, title)
                painter.setFont(self.font())

        def arrow(self, painter, x, top, bottom):
            painter.setPen(QtGui.QPen(colour(Theme.MUTED), 1.4))
            painter.drawLine(QtCore.QPointF(x, top), QtCore.QPointF(x, bottom))
            for offset in (-4, 4):
                painter.drawLine(QtCore.QPointF(x + offset, bottom - 5), QtCore.QPointF(x, bottom))

        def square(self, painter, x, y, width, height, fill):
            painter.setPen(no_pen)
            painter.setBrush(colour(fill))
            painter.drawRect(QtCore.QRectF(x, y, width, height))

        def origin(self, painter, x, y, topologies, outages):
            """The outage windows and expansion stages of a column over the study times, and the topologies they make."""
            align = _enum_int(enum('AlignmentFlag.AlignCenter'))
            left = _enum_int(enum('AlignmentFlag.AlignLeft')) | _enum_int(enum('AlignmentFlag.AlignVCenter'))
            bold = QtGui.QFont(self.font())
            bold.setBold(True)

            def text(rect, value, shade, how=align, font=None):
                painter.setFont(font or self.font())
                painter.setPen(colour(shade))
                painter.drawText(rect, how, value)

            text(QtCore.QRectF(x - 170, y, 340, 16), 'Where the topologies come from', Theme.TEXT, font=bold)
            rows = [('Outage ' + name, hours) for name, hours in outages] or [('Outages', ())]
            top = y + 20
            for name, hours in rows + [('Stages', ())]:
                text(QtCore.QRectF(x - 170, top, 76, 14), name, Theme.TEXT, left)
                self.square(painter, x - 90, top, 240, 14, '#F1F5F9')
                if hours:
                    self.square(painter, x - 90 + 10 * (hours[0] - 1), top, 10 * len(hours), 14, '#64748B')
                    text(QtCore.QRectF(x - 90 + 10 * (hours[0] - 1), top, 10 * len(hours), 14),
                         'off, h {} to {}'.format(hours[0], hours[-1]), '#FFFFFF')
                else:
                    text(QtCore.QRectF(x - 90, top, 240, 14), 'none in this example', '#94A3B8')
                top += 18
            of = [next(number for number, entry in enumerate(topologies) if hour in entry[2]) for hour in range(1, 25)]
            text(QtCore.QRectF(x - 170, top + 4, 76, 18), 'Topology', Theme.TEXT, left, bold)
            first = 0
            for hour in range(1, 25):
                if hour == 24 or of[hour] != of[first]:
                    band = QtCore.QRectF(x - 90 + 10 * first, top + 4, 10 * (hour - first) - 1, 18)
                    self.square(painter, band.x(), band.y(), band.width(), band.height(), topologies[of[first]][1])
                    text(band, 'T{}'.format(of[first] + 1), '#FFFFFF', font=bold)
                    first = hour
            text(QtCore.QRectF(x - 170, top + 26, 340, 15),
                 'each change of the band is another topology' if len(topologies) > 1
                 else 'a stage taking effect would add a topology', Theme.MUTED)

        def picture(self, painter, step, x, y, colour_name, hours, taken):
            """The schematic drawing inside one step box, below its two lines; x = middle of the column."""
            if step == 'matrix':
                for row in range(5):
                    for column in range(5):
                        shade = '#CBD5E1' if row == column else ('#FCA5A5', '#E9EEF4', '#93C5FD', '#FECACA')[
                            (3 * row + 5 * column) % 4]
                        self.square(painter, x - 55 + 22 * column, y + 40 + 12 * row, 20, 10, shade)
            elif step == 'bars':
                for number in range(24):
                    height = 3 if number + 1 not in hours else 18 + 9 * ((number * 7) % 5) / 2.0 + (12 if number + 1 == taken else 0)
                    shade = '#E9EEF4' if number + 1 not in hours else '#D97706' if number + 1 == taken else colour_name
                    self.square(painter, x - 144 + 12 * number, y + 82 - height, 10, height, shade)
            elif step in ('some', 'all'):
                for row in range(5):
                    for number in range(24):
                        on = number + 1 in hours and (step == 'all' or (row * 5 + number * 3) % 7 == 0)
                        shade = colour_name if on else '#C9DCEB' if number + 1 in hours else '#E9EEF4'
                        self.square(painter, x - 144 + 12 * number, y + 40 + 11 * row, 11, 10, shade)

        def paintEvent(self, _event):
            painter = QtGui.QPainter(self)
            painter.setRenderHint(antialias)
            painter.fillRect(self.rect(), colour(Theme.SURFACE))
            centre = self.WIDTH / 2.0
            middles = [self.COLUMN / 2.0 + number * (self.COLUMN + self.GAP) for number in range(len(FLOW_COLUMNS))]
            self.box(painter, QtCore.QRectF(centre - 340, 6, 680, 40), 'data',
                     "Time series (QDS): n-0 for the reference, (n-0)' for every planning case",
                     'the time steps inside the outage windows of a case are its study times')
            self.arrow(painter, centre, 46, 60)
            self.box(painter, QtCore.QRectF(centre - 340, 60, 680, 40), 'data', 'Group the study times by topology',
                     'topology = equipment switched off + expansion stages in force; one case can have several')
            painter.setPen(QtGui.QPen(colour(Theme.MUTED), 1.4))
            painter.drawLine(QtCore.QPointF(centre, 100), QtCore.QPointF(centre, 116))
            painter.drawLine(QtCore.QPointF(middles[0], 116), QtCore.QPointF(middles[-1], 116))
            align = _enum_int(enum('AlignmentFlag.AlignCenter'))
            bold = QtGui.QFont(self.font())
            bold.setBold(True)
            for number, ((title, under, topologies, outages), x) in enumerate(zip(FLOW_COLUMNS, middles)):
                self.arrow(painter, x, 116, self.TOP)
                frame = QtCore.QRectF(x - self.COLUMN / 2.0 + 1, self.TOP, self.COLUMN - 2, self.end + 100 - self.TOP)
                painter.setPen(QtGui.QPen(colour(topologies[0][1]), 1.2))
                painter.setBrush(enum('BrushStyle.NoBrush'))
                painter.drawRoundedRect(frame, 9, 9)
                painter.setFont(bold)
                painter.drawText(QtCore.QRectF(frame.left(), self.TOP + 6, frame.width(), 17), align, title)
                painter.setFont(self.font())
                painter.setPen(colour(Theme.MUTED))
                painter.drawText(QtCore.QRectF(frame.left(), self.TOP + 24, frame.width(), 15), align, under)
                self.origin(painter, x, self.TOP + 46, topologies, outages)
                y = self.TOP + 46 + self.ORIGIN
                for name, shade, hours in topologies:
                    painter.setPen(colour(shade))
                    painter.setFont(bold)
                    painter.drawText(QtCore.QRectF(frame.left(), y, frame.width(), 16), align, name)
                    painter.setFont(self.font())
                    taken = hours[-4] if any(step[0] == 'taken' for step in self.steps) else None
                    for hour in range(24):
                        fill = '#D97706' if hour + 1 == taken else shade if hour + 1 in hours else '#E9EEF4'
                        self.square(painter, x - 144 + 24 * (hour % 12), y + 20 + 17 * (hour // 12), 22, 15, fill)
                        painter.setPen(colour('#FFFFFF' if hour + 1 in hours else '#94A3B8'))
                        painter.drawText(QtCore.QRectF(x - 144 + 24 * (hour % 12), y + 20 + 17 * (hour // 12), 22, 15),
                                         align, str(hour + 1))
                    y += 58
                    for step, head, detail in self.steps:
                        self.arrow(painter, x, y - 2, y + 9)
                        kind = {'matrix': 'matrix', 'taken': 'taken', 'all': 'data'}.get(step, 'screen')
                        if step == 'taken':
                            head = 'Study time taken: h {}'.format(taken)
                            detail = 'highest estimate ' + detail
                        self.box(painter, QtCore.QRectF(x - 166, y + 10, 332, self.HEIGHTS[step]), kind, head, detail,
                                 top=True)
                        self.picture(painter, step, x, y + 10, shade, hours, taken)
                        y += self.HEIGHTS[step] + 12
                    y += 10
                self.arrow(painter, x, self.end - 8, self.end + 4)
                if self.ac_line is None:
                    self.box(painter, QtCore.QRectF(x - 166, self.end + 4, 332, 40), 'screen', 'No n-1 load flow',
                             'per element: highest value, when, study times over')
                else:
                    self.box(painter, QtCore.QRectF(x - 166, self.end + 4, 332, 40), 'ac', 'AC load flow', self.ac_line)
                self.arrow(painter, x, self.end + 44, self.end + 54)
                title = 'n-1: the baseline' if number == 0 else "(n-1)' against n-1"
                self.box(painter, QtCore.QRectF(x - 166, self.end + 54, 332, 40), 'data',
                         title if self.ac_line is not None else title + ', estimated (DC)',
                         'at the study times of each case' if number == 0 else 'same contingency, same study time')

    class Window(QtWidgets.QDialog):
        """The dialog window; closing and Escape go through the case manager's own cancel."""

        def __init__(self):
            super().__init__()
            self.on_reject = None

        def reject(self):
            if self.on_reject is not None:
                self.on_reject()
            else:
                super().reject()

        def done_now(self, code):
            QtWidgets.QDialog.done(self, code)

    class GuideOverlay(QtWidgets.QWidget):
        """The guided tour over the case manager: dims the window, frames one part and explains it.

        `locate(step)` shows the step's page and returns the widget to frame, or None. It covers the window, so the
        controls below cannot be clicked while it is open.
        """

        def __init__(self, window, steps, locate, closed):
            super().__init__(window)
            self.steps, self.locate, self.closed, self.index, self.hole = steps, locate, closed, 0, None
            self.box = QtWidgets.QFrame(self)
            self.box.setObjectName('card')
            layout = QtWidgets.QVBoxLayout(self.box)
            layout.setContentsMargins(18, 16, 18, 14)
            layout.setSpacing(10)
            self.title = QtWidgets.QLabel()
            self.title.setObjectName('cardTitle')
            self.text = QtWidgets.QLabel()
            for label in (self.title, self.text):
                label.setWordWrap(True)
                layout.addWidget(label)
            row = QtWidgets.QHBoxLayout()
            self.counter = QtWidgets.QLabel()
            self.counter.setObjectName('hint')
            row.addWidget(self.counter)
            row.addStretch(1)
            self.skip_button, self.back_button, self.next_button = (QtWidgets.QPushButton(text)
                                                                    for text in ('Skip', 'Back', 'Next'))
            self.next_button.setObjectName('primary')
            for button, command in ((self.skip_button, self.finish), (self.back_button, lambda: self.go(-1)),
                                    (self.next_button, lambda: self.go(1))):
                button.setAutoDefault(False)
                button.clicked.connect(lambda *_args, command=command: command())
                row.addWidget(button)
            layout.addLayout(row)
            window.installEventFilter(self)
            self.show_step()
            self.show()
            self.raise_()

        def go(self, direction):
            if self.index + direction >= len(self.steps):
                self.finish()
                return
            self.index = max(0, self.index + direction)
            self.show_step()

        def finish(self):
            self.parentWidget().removeEventFilter(self)
            self.hide()
            self.deleteLater()
            self.closed()

        def show_step(self):
            _part, _page, title, text = self.steps[self.index]
            self.title.setText(title)
            self.text.setText(text)
            self.counter.setText('{} of {}'.format(self.index + 1, len(self.steps)))
            self.back_button.setEnabled(self.index > 0)
            self.next_button.setText('Finish' if self.index == len(self.steps) - 1 else 'Next')
            self.place()

        def place(self):
            """Cover the window, frame the part and put the box beside it, else in the middle."""
            window = self.parentWidget()
            self.setGeometry(window.rect())
            target = self.locate(self.steps[self.index])
            self.hole = None
            if target is not None:
                # Only what is on screen: a splitter can hide the lower part of a card in a small window.
                seen = target.visibleRegion().boundingRect()
                seen = target.rect() if seen.isEmpty() else seen
                self.hole = QtCore.QRect(target.mapTo(window, seen.topLeft()), seen.size()).adjusted(-6, -6, 6, 6)
            width = min(460, max(320, self.width() - 40))
            self.box.setFixedWidth(width)
            height = self.box.layout().totalHeightForWidth(width)
            height = height if height > 0 else self.box.sizeHint().height()
            self.box.resize(width, height)
            left, top = (self.width() - width) // 2, (self.height() - height) // 2
            hole = self.hole
            if hole is not None:
                middle = max(12, min(hole.center().x() - width // 2, self.width() - width - 12))
                beside = max(12, min(hole.top(), self.height() - height - 12))
                if hole.right() + 16 + width <= self.width():
                    left, top = hole.right() + 16, beside
                elif hole.left() - 16 - width >= 0:
                    left, top = hole.left() - 16 - width, beside
                elif hole.bottom() + 16 + height <= self.height():
                    left, top = middle, hole.bottom() + 16
                elif hole.top() - 16 - height >= 0:
                    left, top = middle, hole.top() - 16 - height
                else:
                    left, top = middle, max(12, self.height() - height - 12)
            self.box.move(left, top)
            self.update()

        def paintEvent(self, _event):
            painter = QtGui.QPainter(self)
            painter.setRenderHint(antialias)
            shade = QtGui.QPainterPath()
            shade.addRect(QtCore.QRectF(self.rect()))
            if self.hole is not None:
                opening = QtGui.QPainterPath()
                opening.addRoundedRect(QtCore.QRectF(self.hole), 10, 10)
                shade = shade.subtracted(opening)
            painter.fillPath(shade, QtGui.QColor(11, 24, 44, 150))
            if self.hole is not None:
                painter.setPen(QtGui.QPen(colour(Theme.PRIMARY), 3))
                painter.drawRoundedRect(QtCore.QRectF(self.hole), 10, 10)

        def eventFilter(self, watched, event):
            if _enum_int(event.type()) == events['Resize']:
                self.place()
            return False

    return types.SimpleNamespace(
        GuideOverlay=GuideOverlay, binding=binding, QtCore=QtCore, QtGui=QtGui, QtWidgets=QtWidgets, Qt=Qt, enum=enum, roles=roles, keys=keys,
        QShortcut=QShortcut, KeyFilter=KeyFilter, FilterTable=FilterTable, Timeline=Timeline, Window=Window,
        TopologyStrip=TopologyStrip, VariationTree=VariationTree, MethodDiagram=MethodDiagram,
        colour=colour, align_left=align_left)
