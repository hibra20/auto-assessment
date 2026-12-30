"""Colours, style sheet and indicator images of the case manager."""

from __future__ import annotations

import hashlib
import os
import tempfile


class Theme:
    """Presentation tokens of the case manager only; no calculation or configuration default lives here.

    Calm slate surfaces, one deep blue for action and selection, amber only for
    warnings and red only for problems, so colour always carries the same meaning.
    """

    BACKGROUND, SURFACE, SUBTLE, ROW_ALT = '#F3F5F9', '#FFFFFF', '#F8FAFC', '#FAFBFD'
    BORDER, BORDER_STRONG, DIVIDER = '#E2E8F0', '#CBD5E1', '#EEF2F6'
    TEXT, MUTED, FAINT = '#0F172A', '#64748B', '#94A3B8'
    PRIMARY, PRIMARY_HOVER, PRIMARY_SOFT, SELECTED = '#1E40AF', '#1E3A8A', '#EEF3FF', '#DCE6FD'
    MASTHEAD, MASTHEAD_TEXT, MASTHEAD_MUTED = '#0B1F3A', '#F8FAFC', '#9FB3CC'
    SUCCESS, SUCCESS_SOFT = '#047857', '#D1FAE5'
    WARNING, WARNING_SOFT = '#B45309', '#FEF3C7'
    DANGER, DANGER_SOFT, DANGER_FIELD = '#B91C1C', '#FEE2E2', '#FFF5F5'
    NEUTRAL, NEUTRAL_SOFT = '#475569', '#F1F5F9'
    FIXED, OVERLAP, GAP = '#64748B', '#FEF0C3', '#EEF2F6'
    VARIATION = '#7C3AED'
    # Tone -> (text, background) of a status pill.
    TONES = {'success': (SUCCESS, SUCCESS_SOFT), 'warning': (WARNING, WARNING_SOFT), 'danger': (DANGER, DANGER_SOFT),
             'neutral': (NEUTRAL, NEUTRAL_SOFT), 'primary': (PRIMARY, PRIMARY_SOFT)}
    FONT_FAMILIES = ('Segoe UI', 'SF Pro Text', 'Helvetica Neue', 'Inter', 'DejaVu Sans')


# The tone of every status text a table shows as a pill.
STATUS_TONES = {
    'ready': 'success', 'not calculated': 'warning', 'excluded': 'neutral',
    'in simulated period': 'success', 'Ignored in PowerFactory': 'warning',
    'error': 'danger', 'warning': 'warning',
}


def stylesheet(zoom=1.0, family='', images=None):
    """The Qt style sheet of the case manager at a display zoom; only presentation, never behaviour.

    `images` maps indicator names to image files (indicator_images); without them Qt draws its own.
    """
    t = Theme
    size = lambda points: '{:.1f}pt'.format(points * zoom)
    pixels = lambda value: '{}px'.format(max(1, round(value * zoom)))
    font = 'font-family: "{}";'.format(family) if family else ''
    return '''
    QDialog#OutageAssessmentCaseManager, QWidget#page, QWidget#scrollBody {{ background: {bg}; }}
    QFrame#card QWidget#scrollBody {{ background: {surface}; }}
    QWidget {{ color: {text}; font-size: {body}; {font} }}
    QFrame#masthead {{ background: {mast}; border: none; }}
    QLabel#brand {{ color: {mast_text}; font-size: {brand}; font-weight: 700; }}
    QLabel#pageHint {{ color: {mast_muted}; }}
    QPushButton#masthead {{ background: transparent; color: {mast_text}; border: 1px solid #3B5476; }}
    QPushButton#masthead:hover {{ background: #17304F; border-color: {mast_muted}; }}
    QPushButton#masthead:focus {{ border-color: {mast_text}; }}
    QFrame#rail {{ background: {surface}; border: none; border-right: 1px solid {border}; }}
    QPushButton#step {{ background: transparent; border: 1px solid transparent; border-radius: {r8}; padding: 0; }}
    QPushButton#step:hover {{ background: {subtle}; }}
    QPushButton#step:focus {{ border-color: {border_strong}; }}
    QPushButton#step:checked {{ background: {selected}; }}
    QLabel#stepNumber {{ background: {neutral_soft}; color: {neutral}; border-radius: {r12}; font-weight: 700; }}
    QLabel#stepNumber[active="true"] {{ background: {primary}; color: #FFFFFF; }}
    QLabel#stepTitle {{ background: transparent; font-weight: 600; }}
    QLabel#stepStatus {{ background: transparent; color: {muted}; font-size: {small}; }}
    QLabel#stepStatus[tone="warning"] {{ color: {warning}; }}
    QLabel#stepStatus[tone="danger"] {{ color: {danger}; }}
    QFrame#segments {{ background: {surface}; border: 1px solid {border_strong}; border-radius: {r6}; }}
    QPushButton#segment {{ background: transparent; border: none; border-radius: {r5}; padding: {p4} {p10}; }}
    QPushButton#segment:hover {{ background: {subtle}; }}
    QPushButton#segment:focus {{ color: {primary}; }}
    QPushButton#segment:checked {{ background: {primary}; color: #FFFFFF; font-weight: 600; }}
    QFrame#choice {{ background: {surface}; border: 1px solid {border_strong}; border-radius: {r10}; }}
    QFrame#choice:hover {{ border-color: {primary}; }}
    QFrame#choice[on="true"] {{ background: {primary_soft}; border-color: {primary}; }}
    QCheckBox#choiceTitle {{ font-size: {h}; font-weight: 600; }}
    QMenu {{ background: {surface}; border: 1px solid {border_strong}; padding: {p4}; }}
    QMenu::item {{ padding: {p6} {p20}; border-radius: {r4}; }}
    QMenu::item:selected {{ background: {selected}; color: {text}; }}
    QMenu::item:disabled {{ color: {faint}; }}
    QFrame#card {{ background: {surface}; border: 1px solid {border}; border-radius: {r10}; }}
    QFrame#card QLabel, QFrame#card QCheckBox, QFrame#card QRadioButton {{ background: transparent; }}
    QLabel#cardTitle {{ font-size: {h}; font-weight: 600; }}
    QLabel#sectionTitle {{ font-weight: 600; }}
    QLabel:disabled, QCheckBox:disabled, QRadioButton:disabled {{ color: {faint}; }}
    QLabel#muted, QLabel#hint, QLabel#caption {{ color: {muted}; }}
    QLabel#caption {{ font-size: {small}; font-weight: 600; }}
    QLabel#hint {{ font-size: {small}; }}
    QLabel#problem {{ color: {danger}; font-size: {small}; }}
    QLabel#counter {{ color: {muted}; font-size: {small}; }}
    QLabel#counter[full="true"] {{ color: {danger}; font-weight: 600; }}
    QLabel#pill {{ border-radius: {r9}; padding: 1px 8px; font-size: {small}; font-weight: 600; }}
    QLabel#pill[tone="neutral"] {{ color: {neutral}; background: {neutral_soft}; }}
    QLabel#pill[tone="primary"] {{ color: {primary}; background: {primary_soft}; }}
    QLabel#pill[tone="warning"] {{ color: {warning}; background: {warning_soft}; }}
    QLabel#pill[tone="danger"] {{ color: {danger}; background: {danger_soft}; }}
    QLabel#pill[tone="success"] {{ color: {success}; background: {success_soft}; }}
    QFrame#legendSwatch {{ border: none; border-radius: {r3}; }}
    QFrame#footer {{ background: {surface}; border: none; border-top: 1px solid {border}; }}
    QPushButton {{ background: {surface}; border: 1px solid {border_strong}; border-radius: {r6};
                   padding: {p5} {p12}; }}
    QPushButton:hover {{ background: {subtle}; border-color: {primary}; color: {primary}; }}
    QPushButton:pressed {{ background: {selected}; }}
    QPushButton:focus {{ border-color: {primary}; }}
    QPushButton:disabled {{ color: {faint}; background: {subtle}; border-color: {border}; }}
    QPushButton#primary {{ background: {primary}; color: #FFFFFF; border: 1px solid {primary}; font-weight: 600;
                           padding: {p6} {p20}; }}
    QPushButton#primary:hover {{ background: {primary_hover}; border-color: {primary_hover}; color: #FFFFFF; }}
    QPushButton#primary:focus {{ border: 2px solid {mast}; }}
    QPushButton#ghost, QPushButton#statusLine {{ background: transparent; border: none; color: {primary};
                                                 padding: {p2} {p4}; }}
    QPushButton#ghost:hover {{ text-decoration: underline; }}
    QPushButton#statusLine {{ color: {muted}; text-align: left; font-size: {small}; }}
    QPushButton#statusLine[problem="true"] {{ color: {danger}; }}
    QPushButton#statusLine:hover {{ color: {primary}; }}
    QLineEdit, QComboBox {{ background: {surface}; border: 1px solid {border_strong}; border-radius: {r6};
                            padding: {p4} {p8}; selection-background-color: {selected}; selection-color: {text}; }}
    QLineEdit:focus, QComboBox:focus {{ border-color: {primary}; }}
    QLineEdit:disabled, QComboBox:disabled {{ background: {neutral_soft}; color: {muted}; border-color: {border}; }}
    QLineEdit[invalid="true"] {{ border-color: {danger}; background: {danger_field}; color: {danger}; }}
    QLineEdit#filter, QComboBox#filter {{ background: {surface}; border-color: {border}; border-radius: {r5};
                                          padding: {p2} {p6}; font-size: {small}; }}
    QLineEdit#description {{ background: transparent; border: 1px dashed transparent; color: {muted};
                             padding: {p2} {p4}; }}
    QLineEdit#description:hover {{ border-color: {border_strong}; }}
    QLineEdit#description:focus {{ background: {surface}; border: 1px solid {primary}; color: {text}; }}
    QComboBox QAbstractItemView {{ background: {surface}; border: 1px solid {border}; selection-background-color: {selected};
                                   selection-color: {text}; outline: none; }}
    QTableView {{ background: {surface}; border: none; gridline-color: transparent; outline: none;
                  selection-background-color: {selected}; selection-color: {text}; alternate-background-color: {row_alt}; }}
    QTableView::item {{ border-bottom: 1px solid {divider}; padding: 0 {p6}; }}
    QTableView::item:selected {{ background: {selected}; color: {text}; }}
    QTreeView {{ background: {surface}; border: 1px solid {border}; border-radius: {r8}; outline: none; }}
    QTreeView::item {{ padding: {p2} 0; }}
    QTreeView::item:disabled {{ color: {faint}; }}
    QHeaderView {{ background: {subtle}; border: none; }}
    QHeaderView::section {{ background: {subtle}; color: {muted}; border: none; border-bottom: 1px solid {border};
                            padding: {p4} {p8}; font-size: {small}; font-weight: 600; }}
    QHeaderView::section:hover {{ color: {text}; }}
    QScrollBar:vertical {{ background: transparent; width: {p10}; margin: 2px; }}
    QScrollBar:horizontal {{ background: transparent; height: {p10}; margin: 2px; }}
    QScrollBar::handle {{ background: {border_strong}; border-radius: {r4}; min-height: 24px; min-width: 24px; }}
    QScrollBar::handle:hover {{ background: {faint}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
    QSplitter::handle {{ background: transparent; }}
    QSplitter::handle:hover {{ background: {selected}; border-radius: 2px; }}
    QCheckBox, QRadioButton {{ spacing: {p8}; padding: {p2} 0; }}
    QListWidget {{ background: {surface}; border: 1px solid {border}; border-radius: {r8}; padding: {p4}; outline: none; }}
    QListWidget::item {{ padding: {p4} {p6}; border-radius: {r4}; }}
    QListWidget::item:hover {{ background: {subtle}; }}
    QListWidget::item:selected {{ background: {selected}; color: {text}; }}
    QListWidget:disabled {{ background: {neutral_soft}; color: {muted}; }}
    QTextBrowser {{ background: {surface}; border: none; }}
    QScrollArea {{ background: transparent; border: none; }}
    QToolTip {{ background: {surface}; color: {text}; border: 1px solid {border}; padding: {p6}; }}
    '''.format(
        bg=t.BACKGROUND, surface=t.SURFACE, subtle=t.SUBTLE, row_alt=t.ROW_ALT, border=t.BORDER,
        border_strong=t.BORDER_STRONG, divider=t.DIVIDER, text=t.TEXT, muted=t.MUTED, faint=t.FAINT,
        primary=t.PRIMARY, primary_hover=t.PRIMARY_HOVER, primary_soft=t.PRIMARY_SOFT, selected=t.SELECTED,
        mast=t.MASTHEAD, mast_text=t.MASTHEAD_TEXT, mast_muted=t.MASTHEAD_MUTED, success=t.SUCCESS,
        success_soft=t.SUCCESS_SOFT, warning=t.WARNING, warning_soft=t.WARNING_SOFT, danger=t.DANGER,
        danger_soft=t.DANGER_SOFT, danger_field=t.DANGER_FIELD, neutral=t.NEUTRAL, neutral_soft=t.NEUTRAL_SOFT,
        body=size(10), small=size(9), h=size(11.5), brand=size(17), font=font,
        r3=pixels(3), r4=pixels(4), r5=pixels(5), r6=pixels(6), r8=pixels(8), r9=pixels(9), r10=pixels(10), r12=pixels(12),
        p2=pixels(2), p4=pixels(4), p5=pixels(5), p6=pixels(6), p8=pixels(8), p10=pixels(10), p12=pixels(12),
        p16=pixels(16), p20=pixels(20)) + (_indicator_rules(images, pixels) if images else '')


def _indicator_rules(images, pixels):
    """Check boxes, radio buttons and combo-box arrows drawn from the theme's own images."""
    url = lambda name: 'url("{}")'.format(images[name].replace('\\', '/'))
    return '''
    QComboBox {{ padding-right: {p24}; }}
    QComboBox#filter {{ padding-right: {p14}; }}
    QComboBox#filter::drop-down {{ width: {p14}; }}
    QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right; width: {p20}; border: none;
                            background: transparent; }}
    QComboBox::down-arrow {{ image: {chevron}; width: {p10}; height: {p10}; }}
    QComboBox::down-arrow:disabled {{ image: {chevron_disabled}; }}
    QCheckBox::indicator, QListWidget::indicator, QTreeView::indicator, QRadioButton::indicator {{ width: {p16}; height: {p16}; }}
    QCheckBox::indicator:unchecked, QListWidget::indicator:unchecked, QTreeView::indicator:unchecked {{ image: {check_off}; }}
    QCheckBox::indicator:checked, QListWidget::indicator:checked, QTreeView::indicator:checked {{ image: {check_on}; }}
    QTreeView::indicator:indeterminate {{ image: {check_part}; }}
    QCheckBox::indicator:unchecked:disabled, QListWidget::indicator:unchecked:disabled {{ image: {check_off_disabled}; }}
    QCheckBox::indicator:checked:disabled, QListWidget::indicator:checked:disabled {{ image: {check_on_disabled}; }}
    QRadioButton::indicator:unchecked {{ image: {radio_off}; }}
    QRadioButton::indicator:checked {{ image: {radio_on}; }}
    '''.format(p10=pixels(10), p14=pixels(14), p16=pixels(16), p20=pixels(20), p24=pixels(24),
               **{name: url(name) for name in images})


def indicator_images(qt):
    """PNG files of the themed check boxes, radio buttons and arrows, drawn once at twice their size.

    A Qt style sheet takes images only from files, so they are written to the
    temporary folder; nothing is written into the project or the PowerFactory database.
    """
    QtCore, QtGui = qt.QtCore, qt.QtGui
    folder = os.path.join(tempfile.gettempdir(), 'outage_assessment_qt_' + hashlib.sha1(
        repr(sorted((key, value) for key, value in vars(Theme).items() if not key.startswith('_'))).encode('utf-8')
    ).hexdigest()[:10])
    os.makedirs(folder, exist_ok=True)
    side = 32
    colour = QtGui.QColor
    antialias = qt.enum('RenderHint.Antialiasing', QtGui.QPainter)
    no_pen = qt.enum('PenStyle.NoPen')
    round_cap = qt.enum('PenCapStyle.RoundCap')

    def check(fill, border, tick):
        def draw(painter):
            rect = QtCore.QRectF(2, 2, side - 4, side - 4)
            painter.setPen(QtGui.QPen(colour(border), 2.4) if border else no_pen)
            painter.setBrush(colour(fill))
            painter.drawRoundedRect(rect, 7, 7)
            if tick:
                pen = QtGui.QPen(colour(tick), 3.6)
                pen.setCapStyle(round_cap)
                pen.setJoinStyle(qt.enum('PenJoinStyle.RoundJoin'))
                painter.setPen(pen)
                path = QtGui.QPainterPath()
                path.moveTo(9, 16.5)
                path.lineTo(14, 21.5)
                path.lineTo(23.5, 11)
                painter.drawPath(path)
        return draw

    def partly(painter):
        check(Theme.PRIMARY, None, None)(painter)
        painter.setPen(QtGui.QPen(colour('#FFFFFF'), 3.6))
        painter.drawLine(QtCore.QPointF(9, 16), QtCore.QPointF(23, 16))

    def radio(on):
        def draw(painter):
            painter.setPen(QtGui.QPen(colour(Theme.PRIMARY if on else Theme.BORDER_STRONG), 2.4))
            painter.setBrush(colour(Theme.SURFACE))
            painter.drawEllipse(QtCore.QRectF(2.5, 2.5, side - 5, side - 5))
            if on:
                painter.setPen(no_pen)
                painter.setBrush(colour(Theme.PRIMARY))
                painter.drawEllipse(QtCore.QRectF(9.5, 9.5, side - 19, side - 19))
        return draw

    def chevron(shade):
        def draw(painter):
            pen = QtGui.QPen(colour(shade), 3.2)
            pen.setCapStyle(round_cap)
            painter.setPen(pen)
            painter.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(7, 12), QtCore.QPointF(16, 21), QtCore.QPointF(25, 12)]))
        return draw

    drawings = {
        'check_off': check(Theme.SURFACE, Theme.BORDER_STRONG, None),
        'check_on': check(Theme.PRIMARY, None, '#FFFFFF'), 'check_part': partly,
        'check_off_disabled': check(Theme.NEUTRAL_SOFT, Theme.BORDER, None),
        'check_on_disabled': check(Theme.FAINT, None, '#FFFFFF'),
        'radio_off': radio(False), 'radio_on': radio(True),
        'chevron': chevron(Theme.MUTED), 'chevron_disabled': chevron(Theme.FAINT),
    }
    paths = {}
    for name, draw in drawings.items():
        path = os.path.join(folder, name + '.png')
        if not os.path.exists(path):
            image = QtGui.QImage(side, side, qt.enum('Format.Format_ARGB32_Premultiplied', QtGui.QImage))
            image.fill(qt.enum('GlobalColor.transparent'))
            painter = QtGui.QPainter(image)
            painter.setRenderHint(antialias)
            draw(painter)
            painter.end()
            image.save(path, 'PNG')
        paths[name] = path
    return paths


def tooltip_html(text):
    """Rich text so Qt wraps a long hover text instead of drawing one endless line."""
    import html
    return '<qt>' + html.escape(text).replace('\n', '<br>') + '</qt>' if text else ''
