"""Time grids, gaps and statistics of a time series."""

from __future__ import annotations

import bisect
import functools
from array import array

from ..config import NONCONVERGED_VARIABLE


def nonconverged_rows(result):
    """Rows PowerFactory flags as not converged (b:noconv not 0); left out of every assessment."""
    return set((result or {}).get('counters', {}).get('nonconverged_rows') or ())


def convergence_unknown_rows(result):
    """Rows without a convergence flag value; left out of every assessment, the result is incomplete there."""
    return set((result or {}).get('counters', {}).get('convergence_unknown_rows') or ())


def unvalued_rows(result):
    """Converged rows where no line or transformer has a loading value: no measurement, the result is incomplete."""
    return set((result or {}).get('counters', {}).get('unvalued_rows') or ())


def unusable_rows(result):
    """Rows not assessed: not converged by the flag, or convergence unknown."""
    return nonconverged_rows(result) | convergence_unknown_rows(result)


# Assessment counters of the time steps without a usable result, as they are named.
UNUSABLE_COUNTS = (('nonconverged_rows', 'not converged (b:noconv flag)'),
                   ('convergence_unknown_rows', 'convergence not recorded'),
                   ('unvalued_rows', 'converged without any branch value'))


def unusable_text(assessment):
    """'Time steps without a usable result: 1 not converged (b:noconv flag)'; '' when every assessed step is usable."""
    parts = ['{} {}'.format(assessment[key], text) for key, text in UNUSABLE_COUNTS if assessment.get(key)]
    return 'Time steps without a usable result: ' + ', '.join(parts) if parts else ''


# A missing value (de-energised node) inside a value array. -inf compares equal
# to itself, so two identical arrays compare equal at C speed; no measured
# value can be -inf because finite_number rejects it.
MISSING = float('-inf')


def value_array(values):
    return array('d', (MISSING if value is None else value for value in values))


def array_value(values, row):
    value = values[row]
    return None if value == MISSING else value


def _magnitude(value):
    """The absolute value of a result; None for a missing one. A missing value is no measurement: it never stands for
    zero load (the branch may be out of operation, de-energised or simply not written)."""
    return None if value is None or value == MISSING else abs(value)


def _without_load(value):
    """True for a value at or below OFF_LOADING, False for a larger one, None without a value."""
    size = _magnitude(value)
    return None if size is None else size <= OFF_LOADING


def merge_intervals(intervals):
    """Sorted, non-overlapping union of half-open (start, end) intervals."""
    merged = []
    for start, end in sorted(interval for interval in intervals if interval[1] > interval[0]):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def window_rows(hours, windows):
    """Rows whose time lies in at least one half-open window [start, end).

    `hours` is the absolute axis in hours, windows are epoch seconds. A side
    PowerFactory does not expose (None) is open towards that end of the axis.
    """
    rows = set()
    for start, end in windows:
        lo = 0 if start is None else bisect.bisect_left(hours, start / 3600.0)
        hi = len(hours) if end is None else bisect.bisect_left(hours, end / 3600.0)
        rows.update(range(lo, hi))
    return sorted(rows)


def nominal_step(hours):
    """_nominal_step() of an axis, remembered: it is asked again for every element and table."""
    return _nominal_step(tuple(hours))


@functools.lru_cache(maxsize=16)
def _nominal_step(hours):
    """The time step of a result axis in hours, or 0.0 when the axis has no regular grid: the most frequent spacing of
    consecutive rows (of equally frequent ones the smallest) when at least half of the spacings have it. A QDS writes
    one row per step of its fixed grid, so a spacing of 1.5 steps or more means time steps without a result."""
    counts = {}
    for earlier, later in zip(hours, hours[1:]):
        if later > earlier:
            gap = round(later - earlier, 9)
            counts[gap] = counts.get(gap, 0) + 1
    if not counts:
        return 0.0
    most = max(counts.values())
    if 2 * most < sum(counts.values()):
        return 0.0
    return min(gap for gap, count in counts.items() if count == most)


# A spacing of at least this many nominal steps leaves at least one time step of the grid without a result.
GAP_FACTOR = 1.5


def row_steps(hours):
    """Duration in hours each row stands for: up to the next row, but a row before time steps missing from a regular
    axis (axis_gap_rows) stands only for its own nominal step - a value is never carried over a gap. The last row
    stands for one nominal step. Without a regular grid every row reaches to the next and the last repeats the step
    before it."""
    spacings = [later - earlier for earlier, later in zip(hours, hours[1:])]
    step = nominal_step(hours)
    if not step:
        return spacings + spacings[-1:] if spacings else [0.0]
    return [spacing if spacing < GAP_FACTOR * step else step for spacing in spacings] + [step]


def axis_gap_rows(hours):
    """Rows after which a regular axis misses at least one time step of its grid."""
    step = nominal_step(hours)
    return {row for row, (earlier, later) in enumerate(zip(hours, hours[1:]))
            if step and later - earlier >= GAP_FACTOR * step}


def time_step_counts(result):
    """(expected, present, not converged, convergence unknown, without values) time steps of a QDS result: the nominal
    grid from its first to its last row, the rows present, the rows PowerFactory flags as not converged (b:noconv),
    the rows without a flag value and the converged rows where no branch has a value."""
    hours = list(result.get('hours') or ())
    if not hours:
        return 0, 0, 0, 0, 0
    step = nominal_step(hours)
    expected = int(round((hours[-1] - hours[0]) / step)) + 1 if step else len(hours)
    rows = set(range(len(hours)))
    return (max(expected, len(hours)), len(hours), len(nonconverged_rows(result) & rows),
            len(convergence_unknown_rows(result) & rows), len(unvalued_rows(result) & rows))


def convergence_status(result):
    """How far a QDS result converged, in one word: a run that finished may still hold time steps without a result."""
    expected, present, flagged, unknown, unvalued = time_step_counts(result)
    if flagged:
        return 'NOT CONVERGED' if flagged == present else 'PARTLY CONVERGED'
    if unknown:
        return 'CONVERGENCE NOT RECORDED' if unknown == present else 'CONVERGENCE PARTLY NOT RECORDED'
    return 'CONVERGED, RESULTS INCOMPLETE' if unvalued or present < expected else 'CONVERGED'


def usable_steps(counts):
    """Time steps with a converged result and values: present minus flagged, unknown and unvalued."""
    _expected, present, flagged, unknown, unvalued = counts
    return present - flagged - unknown - unvalued


def time_step_quality(result, reference=None, windows=()):
    """The time steps of a QDS result, temporal coverage and quality apart: rows 'present' on the grid, 'converged' by
    the flag, 'usable' (converged, with values), 'comparable' (usable here and in `reference`); and of the steps inside
    `windows` (epoch seconds) 'in_window' and 'usable_in_window', None without a window."""
    counts = time_step_counts(result)
    _expected, present, flagged, unknown, _unvalued = counts
    hours = list(result.get('hours') or ())
    unusable = unusable_rows(result) | unvalued_rows(result)
    found = {'present': present, 'converged': present - flagged - unknown, 'usable': usable_steps(counts),
             'comparable': None, 'in_window': None, 'usable_in_window': None}
    if reference is not None:
        found['comparable'] = len(set(range(present)) - unusable - unusable_rows(reference) - unvalued_rows(reference))
    if windows and hours:
        step = nominal_step(hours)
        # The steps of the grid, so that one missing from the results still counts as a step of the outage period.
        grid = [hours[0] + number * step for number in range(counts[0])] if step else hours
        found['in_window'] = len(window_rows(grid, windows))
        found['usable_in_window'] = len(set(window_rows(hours, windows)) - unusable)
    return found


def time_steps_gap_text(counts):
    """'3 of 6 time steps without a usable result (2 missing, 1 not converged)'; '' when every step is usable."""
    expected, present, flagged, unknown, unvalued = counts
    if usable_steps(counts) >= expected:
        return ''
    parts = [(expected - present, 'missing'), (flagged, 'not converged ({} flag)'.format(NONCONVERGED_VARIABLE)),
             (unknown, 'convergence not recorded'), (unvalued, 'converged without any branch value')]
    return '{} of {} time steps without a usable result ({})'.format(
        expected - usable_steps(counts), expected, ', '.join('{} {}'.format(count, text) for count, text in parts if count))


def window_coverage(hours, steps, windows):
    """Share of the window time that result rows stand for; None for an empty or unknown window."""
    known = [(start, end) for start, end in windows if start is not None and end is not None]
    if len(known) != len(windows):
        return None
    union = merge_intervals([(start / 3600.0, end / 3600.0) for start, end in known])
    total = sum(end - start for start, end in union)
    if total <= 0:
        return None
    covered = 0.0
    for start, end in union:
        lo = bisect.bisect_left(hours, start)
        hi = bisect.bisect_left(hours, end)
        for row in range(lo, hi):
            covered += max(0.0, min(steps[row], end - hours[row]))
    return min(1.0, covered / total)


def row_statistics(values, labels, rows):
    """min, max, mean and their times over the given rows; None without a value."""
    chunk = [(labels[row], values[row]) for row in rows if values[row] != MISSING]
    if not chunk:
        return None
    minimum = min(value for _, value in chunk)
    maximum = max(value for _, value in chunk)
    return {'min': minimum, 'max': maximum, 'mean': sum(value for _, value in chunk) / len(chunk),
            'time_min': next(label for label, value in chunk if value == minimum),
            'time_max': next(label for label, value in chunk if value == maximum)}


def statistics(series):
    points = [(label, value) for label, _, value in series['points'] if value is not None]
    if not points:
        return None
    values = [value for _, value in points]
    minimum = min(values)
    maximum = max(values)
    return {
        'min': minimum,
        'max': maximum,
        'mean': sum(values) / len(values),
        'time_min': next((label for label, value in points if value == minimum)),
        'time_max': next((label for label, value in points if value == maximum)),
    }


def array_statistics(values, labels):
    """statistics() of a value array: the same numbers and first times of the extremes, at C speed."""
    items = values.tolist()
    present = [value for value in items if value != MISSING] if MISSING in items else items
    if not present:
        return None
    minimum = min(present)
    maximum = max(present)
    return {'min': minimum, 'max': maximum, 'mean': sum(present) / len(present),
            'time_min': labels[items.index(minimum)], 'time_max': labels[items.index(maximum)]}


def has_time_variation(item):
    stats = item.get('statistics')
    if stats is not None:
        spread = stats['max'] - stats['min']
    else:
        values = [value for _, _, value in item['points'] if value is not None]
        if len(values) < 2:
            return False
        spread = max(values) - min(values)
    tolerance = {'line': 0.1, 'transformer': 0.1, 'voltage': 0.001}.get(item['category'], 1e-06)
    return spread > tolerance


# Loading in % below which an outaged branch counts as switched off; above it in REF it carried load.
OFF_LOADING = 0.5
