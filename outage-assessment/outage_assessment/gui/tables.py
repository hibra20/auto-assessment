"""Filtering, sorting and time axis of the case manager, without Qt."""

from __future__ import annotations

import time
from datetime import datetime, timedelta

from ..values import finite_number
from ..core.series import merge_intervals


def _parse_time(text):
    """'YYYY-MM-DD HH:MM' in local time -> epoch seconds."""
    return time.mktime(datetime.strptime(text.strip(), '%Y-%m-%d %H:%M').timetuple())


def timeline_scale(windows, width, gap_share=0.12):
    """Axis of the case timeline: x(t) for the given windows, long empty gaps shortened.

    Busy periods keep their true proportions; a gap gets at most `gap_share`
    of the busy time, so FS1 in KW10 and FS2 in KW40 both stay readable. Returns
    (x, breaks): the mapping and the x ranges where the axis was shortened.
    """
    spans = merge_intervals([(start, end) for start, end in windows if start is not None and end is not None and end > start])
    if not spans or width <= 0:
        return None, []
    busy = sum(end - start for start, end in spans)
    cap = busy * gap_share
    pieces = []
    for index, (start, end) in enumerate(spans):
        pieces.append((start, end, float(end - start), False))
        if index + 1 < len(spans):
            gap = spans[index + 1][0] - end
            pieces.append((end, spans[index + 1][0], float(min(gap, cap)), gap > cap))
    scale = width / sum(weight for _, _, weight, _ in pieces)
    edges, breaks, position = [], [], 0.0
    for start, end, weight, shortened in pieces:
        edges.append((start, end, position, position + weight * scale))
        if shortened:
            breaks.append((position, position + weight * scale))
        position += weight * scale

    def x(moment):
        if moment <= edges[0][0]:
            return 0.0
        for start, end, left, right in edges:
            if moment <= end:
                return left + (moment - start) / float(end - start) * (right - left) if end > start else left
        return float(width)
    return x, breaks


# An expansion stage dated before 1980 has no real date: PowerFactory starts at 1970.
DATED_FROM = 315532800


def variation_axis(windows, stages):
    """(first, last) of the time axis for the network variations, a margin around everything dated in `windows` and
    `stages`; the year around now when nothing is."""
    moments = [moment for window in windows for moment in window if moment is not None]
    moments += [moment for moment in stages if moment >= DATED_FROM]
    if not moments:
        return time.time() - 183 * 86400.0, time.time() + 183 * 86400.0
    margin = max((max(moments) - min(moments)) * 0.04, 3600.0)
    return min(moments) - margin, max(moments) + margin


def axis_ticks(first, last, most):
    """[(moment, label)] of at most `most` round dates between `first` and `last`: years, months, days or hours."""
    def ticks(unit, step):
        begin = datetime.fromtimestamp(first)
        year, month, day = begin.year, begin.month, begin.replace(hour=0, minute=0, second=0, microsecond=0)
        if unit == 'hour':
            date = day + timedelta(hours=begin.hour // step * step)
        elif unit == 'day':
            date = day
        elif unit == 'month':
            date = datetime(year, (month - 1) // step * step + 1, 1)
        else:
            date = datetime(max(1970, year // step * step), 1, 1)
        found = []
        while len(found) <= most:
            moment = time.mktime(date.timetuple())
            if moment > last:
                break
            if moment >= first:
                found.append((moment, date.strftime({'hour': '%m-%d %H:%M', 'day': '%Y-%m-%d', 'month': '%Y-%m', 'year': '%Y'}[unit])))
            if unit in ('hour', 'day'):
                date += timedelta(**{unit + 's': step})
            else:
                months = date.year * 12 + date.month - 1 + step * (12 if unit == 'year' else 1)
                date = datetime(months // 12, months % 12 + 1, 1)
        return found
    for unit, step in (('hour', 1), ('hour', 3), ('hour', 6), ('hour', 12), ('day', 1), ('day', 2), ('day', 7), ('day', 14), ('month', 1), ('month', 2), ('month', 3), ('month', 6),
                       ('year', 1), ('year', 2), ('year', 5), ('year', 10), ('year', 20), ('year', 50)):
        found = ticks(unit, step)
        if len(found) <= most:
            return found
    return []


def _sort_key(value):
    """Numbers by value, everything else alphabetically, numbers first."""
    number = finite_number(value) if not isinstance(value, str) or value.strip() else None
    if number is not None:
        return (0, number, '')
    return (1, 0, str(value).casefold())


def filter_rows(rows, filters):
    """The (key, cells) rows that match every filter.

    `filters` maps a column index to ('contains', text) - the cell contains
    the text, ignoring case - or ('equals', value) - the cell is exactly the
    value. Filtering never changes the rows themselves.
    """
    def matches(cells):
        for column, (mode, wanted) in filters.items():
            cell = str(cells[column])
            if mode == 'equals' and cell != str(wanted):
                return False
            if mode == 'contains' and str(wanted).casefold() not in cell.casefold():
                return False
        return True
    return [row for row in rows if matches(row[1])]


def sort_rows(rows, column, descending=False):
    """Rows sorted by one column; equal cells keep their order."""
    return sorted(rows, key=lambda row: _sort_key(row[1][column]), reverse=descending)


def outage_days(start, end):
    """Calendar days on which an outage is in force, from the window texts shown in the tables; '-' when unknown.

    An end at 00:00 does not count its day.
    """
    try:
        first, last = (datetime.strptime(str(text)[:16], '%Y-%m-%d %H:%M') for text in (start, end))
    except ValueError:
        return '-'
    if last <= first:
        return '-'
    return (last.date() - first.date()).days + (0 if (last.hour, last.minute) == (0, 0) else 1)


def window_geometry(screen_width, screen_height, share=0.86, largest=(1480, 860)):
    """'WxH+X+Y' of the case manager: a share of the screen, at most `largest`, centred."""
    width = max(min(int(screen_width * share), largest[0]), min(900, screen_width))
    height = max(min(int(screen_height * share), largest[1]), min(600, screen_height))
    width, height = min(width, screen_width), min(height, screen_height)
    return '{}x{}+{}+{}'.format(width, height, max((screen_width - width) // 2, 0), max((screen_height - height) // 2 - 20, 0))


def minimum_window_size(screen_width, screen_height):
    """The smallest useful window, never larger than the screen."""
    return min(1000, screen_width), min(620, screen_height)


def column_widths(columns, width, flexible_share=0.6):
    """Pixel width per column for a table `width` wide; columns are (base width, stretches).

    Fixed columns keep their base width and stretching columns share the rest,
    but a stretching column never gets less than `flexible_share` of its base:
    when the table is too narrow for that, every column shrinks in proportion.
    The widths add up to `width`.
    """
    fixed = sum(base for base, stretch in columns if not stretch)
    flexible = sum(base for base, stretch in columns if stretch)
    least = flexible * flexible_share
    if not flexible or width >= fixed + least:
        spare = width - fixed
        widths = [int(spare * base / flexible) if stretch else base for base, stretch in columns] if flexible else \
            [int(width * base / max(fixed, 1)) for base, _ in columns]
    else:
        scale = width / float(fixed + least)
        widths = [int(base * (flexible_share if stretch else 1.0) * scale) for base, stretch in columns]
    widths[-1] += width - sum(widths)
    return widths
