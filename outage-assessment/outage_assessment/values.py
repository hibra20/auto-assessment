"""Conversion and text form of numbers, times and names."""

from __future__ import annotations

import hashlib
import math
import time
from datetime import datetime

from .config import ABSOLUTE_TIME_THRESHOLD_HOURS, COVERAGE_COMPLETE, REFERENCE_ID, REFERENCE_NAME


def clip_text(value, limit):
    """Shorten to `limit` characters with a visible ellipsis, nothing else."""
    text = str(value)
    if len(text) <= limit:
        return text
    return text[:max(0, limit - 1)] + '\u2026'


def finite_number(value):
    """Return a finite float, accepting decimal commas; invalid values return None."""
    if isinstance(value, (tuple, list)):
        return None
    if value is None or type(value) is bool:
        return None
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return None
        if ',' in value and '.' not in value and (value.count(',') == 1):
            value = value.replace(',', '.')
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if math.isfinite(result) else None


def normalize_time_unit(unit):
    text = str(unit or '').strip().lower().replace(' ', '')
    aliases = {
        's': 's',
        'sec': 's',
        'second': 's',
        'seconds': 's',
        'min': 'min',
        'minute': 'min',
        'minutes': 'min',
        'h': 'h',
        'hr': 'h',
        'hour': 'h',
        'hours': 'h',
        'd': 'd',
        'day': 'd',
        'days': 'd',
    }
    return aliases.get(text, text)


def time_in_hours(value, unit, row):
    numeric = finite_number(value)
    if numeric is None:
        return float(row)
    factor = {'s': 1.0 / 3600.0, 'min': 1.0 / 60.0, 'h': 1.0, 'd': 24.0}.get(normalize_time_unit(unit), 1.0)
    return numeric * factor


def format_clock(hours):
    sign = '-' if hours < 0 else ''
    total_seconds = int(round(abs(hours) * 3600.0))
    days, remainder = divmod(total_seconds, 86400)
    hour, remainder = divmod(remainder, 3600)
    minute, second = divmod(remainder, 60)
    clock = '{:02d}:{:02d}'.format(hour, minute)
    if second:
        clock += ':{:02d}'.format(second)
    if days:
        return '{}{} d {}'.format(sign, days, clock)
    return sign + clock


def is_absolute_time_axis(hours):
    """True when the axis holds absolute epoch time instead of elapsed time.

    PowerFactory 2026 reports the implicit quasi-dynamic time scale in 's'
    but fills it with absolute epoch seconds. No quasi-dynamic study spans
    the decade that separates the two interpretations.
    """
    return bool(hours) and hours[0] >= ABSOLUTE_TIME_THRESHOLD_HOURS


def format_absolute_time(hours):
    try:
        return time.strftime('%Y-%m-%d %H:%M', time.localtime(hours * 3600.0))
    except (ValueError, OverflowError, OSError):
        return format_clock(hours)


def format_time(value, row, unit):
    if isinstance(value, (tuple, list)):
        value = value[1] if len(value) >= 2 else value[0] if value else None
    if finite_number(value) is not None:
        return format_clock(time_in_hours(value, unit, row))
    if value is not None and str(value).strip():
        return str(value)
    return 'Time step {}'.format(row)


def format_time_step(hours):
    if hours < 1.0 / 60.0:
        return '{:g} s'.format(hours * 3600.0)
    if hours < 1.0:
        return '{:g} min'.format(hours * 60.0)
    if hours < 24.0:
        return '{:g} h'.format(hours)
    return '{:g} d'.format(hours / 24.0)


def memory_text(size):
    """'1.4 GB', '350 MB'."""
    return '{:.1f} GB'.format(size / 1e9) if size >= 1e9 else '{:.0f} MB'.format(max(size, 0) / 1e6)


def unique_time_labels(hours):
    """Calendar labels; where a clock change repeats a local time, with the UTC offset."""
    labels = [format_absolute_time(value) for value in hours]
    if len(set(labels)) == len(labels):
        return labels
    try:
        return [time.strftime('%Y-%m-%d %H:%M %z', time.localtime(value * 3600.0)) for value in hours]
    except (ValueError, OverflowError, OSError):
        return ['{} #{}'.format(label, row) for row, label in enumerate(labels)]


def format_limit(value):
    return '{:g}'.format(value)


def hours_text(value):
    return '-' if value is None else '{:.2f} h'.format(value) if value < 10 else '{:.1f} h'.format(value)


def percent_text(fraction):
    """Coverage as text; '100 %' only where the verdict treats it as complete."""
    if fraction is None:
        return 'n/a'
    if fraction >= COVERAGE_COMPLETE:
        return '100 %'
    if fraction <= 0:
        return '0 %'
    return '{:.1f} %'.format(min(99.9, max(0.1, 100.0 * fraction)))


def loading_text(value):
    return 'n/a' if value is None else '{:.1f} %'.format(value)


def voltage_text(value):
    return 'n/a' if value is None else '{:.3f}'.format(value)


def delta_text(value):
    return '-' if value is None else '{:+.1f} pp'.format(value)


def _counted(count, singular, plural):
    return '{} {}'.format(count, singular if count == 1 else plural)


def _result_name(result):
    return REFERENCE_NAME if result['id'] == REFERENCE_ID else result['name']


def _key_discriminator(key):
    digest = hashlib.sha256(str(key).encode('utf-8')).hexdigest()
    return digest[:6]


def period_text(start, end):
    """'2026-10-15 00:00 - 05:00' when both ends lie on the same day."""
    if not start and not end:
        return ''
    if start[:10] and start[:10] == end[:10] and len(end) > 11:
        return '{} - {}'.format(start, end[11:])
    return '{} - {}'.format(start, end)


def states_text(plan):
    """'2026-03-02 08:00 FS1 | 10:00 FS1 + FS2 | ...' for the network states of a case."""
    names = {record['key']: record['name'] for record in plan['members']}
    parts = []
    previous_day = None
    for start, _end, active in plan.get('states') or ():
        stamp = _format_pf_time(start)
        day = stamp[:10]
        label = stamp if day != previous_day else stamp[11:]
        previous_day = day
        parts.append('{} {}'.format(label, ' + '.join(sorted(names.get(key, key) for key in active)) if active
                                    else 'no case outage active'))
    return ' | '.join(parts)


def _format_pf_time(value):
    if value is None or value == "":
        return ""
    if isinstance(value, str):
        return value.strip()
    numeric = finite_number(value)
    if numeric is None:
        return str(value)
    if numeric > 315532800:
        # Compact local time: the report cells are narrow and the time-axis
        # labels already read this way.
        try:
            return datetime.fromtimestamp(numeric).strftime("%Y-%m-%d %H:%M")
        except (OSError, OverflowError, ValueError):
            pass
    return "{:g}".format(numeric)


def times_text(moments, limit=12):
    labels = [_format_pf_time(moment) for moment in sorted(moments)]
    return "{} ({}){}".format(", ".join(labels[:limit]) or "none", len(labels),
                              " and {} more".format(len(labels) - limit) if len(labels) > limit else "")


def element_label(key):
    """The short name of an element key: the last part of its full name, without the class."""
    return key.split('\\')[-1].rsplit('.', 1)[0] if key else key


def stamp_text(stamp):
    """'261023-120000' as '2026-10-23 12:00:00'."""
    try:
        return datetime.strptime(stamp, "%y%m%d-%H%M%S").strftime("%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return str(stamp)
