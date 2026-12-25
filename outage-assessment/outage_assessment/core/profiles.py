"""What only the HTML report shows of a quasi-dynamic simulation: distributions and time courses of the equipment.

Built while the values of every time step are still in memory. Every element of the report has its distribution, over
the whole period and over the planned outages of the case beside the reference at the same time steps. A run up to
COURSE_VALUES keeps the complete course of every element, a larger one those of the elements that reach the warning
threshold or leave the voltage band in the reference or in this run; the report names what it leaves out.
"""

from __future__ import annotations

import operator
from array import array
from collections import Counter
from itertools import compress

from ..config import LOADING_CATEGORIES, REFERENCE_ID
from ..settings import loading_limit, loading_warning, voltage_limits
from .cases import CONVERGED, is_critical
from .series import MISSING, row_steps, window_rows

# Width of one class of the distributions: 1 % loading, 0.005 p.u. voltage.
CLASSES_PER_PU = 200
# The courses are whole numbers: 0.1 % loading, 0.0001 p.u. voltage.
# About 5 MB per run in the file; every element of 100 has its course over a year in steps of one hour.
COURSE_VALUES = 1000000
COURSE_SCALE = {'line': 10, 'transformer': 10, 'voltage': 10000}


def value_classes(category, values):
    """[first class, time steps in it, in the next one, ...] of the values present; [] without any."""
    present = [value for value in values if value != MISSING] if MISSING in values else values
    if category in LOADING_CATEGORIES:
        counted = Counter(map(int, present))
    else:
        # The small addition keeps 1.005 p.u., stored as 1.00499..., in its own class.
        counted = Counter([int(value * CLASSES_PER_PU + 1e-6) for value in present])
    if not counted:
        return []
    first = min(counted)
    return [first] + [counted.get(number, 0) for number in range(first, max(counted) + 1)]


def _outermost(items, pick, missing):
    """Per time step the highest (pick=max) or lowest value of `items` and the place of its element in `items`."""
    outer = None
    readable = []
    for item in items:
        values = item['values']
        if missing != MISSING and MISSING in values:
            values = array('d', [missing if value == MISSING else value for value in values])
        readable.append(values)
        outer = values if outer is None else array('d', map(pick, outer, values))
    if outer is None:
        return [], []
    rows, places = range(len(outer)), [None] * len(outer)
    for place in range(len(readable) - 1, -1, -1):  # the first of equal elements is named
        for row in compress(rows, map(operator.eq, readable[place], outer)):
            places[row] = place
    absent = [value == missing for value in outer]
    return ([None if gone else value for value, gone in zip(outer, absent)],
            [None if gone else place for place, gone in zip(places, absent)])


def _scaled(values, scale):
    return [None if value is None or value == MISSING else round(value * scale) for value in values]


def notable(item, stats):
    """Whether the element reaches the warning threshold or leaves the voltage band."""
    if stats is None:
        return False
    return is_critical(item, stats) or (item['category'] in LOADING_CATEGORIES
                                        and stats['max'] >= loading_warning(item['category']))


def _during_outages(item, reference, rows):
    """[classes, min, max] of the case and of the reference over `rows`; None without values on both sides."""
    other = ((reference or {}).get('item_by_key') or {}).get((item['category'], item['key'])) or {}
    if not rows or len(other.get('values') or ()) != len(item['values']):
        return None
    sides = []
    for values in (item['values'], other['values']):
        inside = [values[row] for row in rows if values[row] != MISSING]
        if not inside:
            return None
        sides.append([value_classes(item['category'], inside), min(inside), max(inside)])
    return sides


def run_profile(result, others=(), reference=None):
    """The distributions and courses of one run; `others` are element keys whose course is wanted in any case.

    `reference` with its values still in memory adds the comparison during the planned outages of the case.
    """
    elements, courses, outer = {}, {}, {}
    windows = list(((result.get('plan') or {}).get('windows') or {}).values())
    rows = window_rows(result['hours'], windows) if windows and result.get('absolute') and (
        reference is None or reference['hours'] == result['hours']) else ()
    every = sum(len(item.get('values') or ()) for item in result['item_by_key'].values()) <= COURSE_VALUES
    for category, found in result['by_category'].items():
        found = [(item, stats) for item, stats in found if stats is not None and item.get('values')]
        scale = COURSE_SCALE.get(category)
        if not found or scale is None:
            continue
        for item, stats in found:
            key = (category, item['key'])
            elements[key] = {
                'meta': _meta(item), 'classes': value_classes(category, item['values']), 'min': stats['min'],
                'max': stats['max'], 'mean': stats['mean'], 'hours': stats.get('hours_over') or 0.0,
                'time_min': stats['time_min'], 'time_max': stats['time_max'],
                'outages': _during_outages(item, reference, rows)}
            if every or key in others or notable(item, stats):
                courses[key] = _scaled(item['values'], scale)
        items = [item for item, _stats in found]
        sides = (('high', max, MISSING), ('low', min, float('inf'))) if category == 'voltage' else (('high', max, MISSING),)
        for side, pick, missing in sides:
            values, places = _outermost(items, pick, missing)
            outer[category, side] = _scaled(values, scale), [
                None if place is None else (category, items[place]['key']) for place in places]
    return {'elements': elements, 'courses': courses, 'outer': outer}


def _meta(item):
    category, limits = item['category'], voltage_limits(item)
    location = item.get('location') or '-'
    return {'name': item['element_name'], 'category': category, 'location': location, 'grid': location.split(' / ')[0],
            'kv': item.get('nominal_kv'),
            'limit': [loading_warning(category), loading_limit(category)] if category in LOADING_CATEGORIES else list(limits)}


def notable_keys(result):
    """The keys of the notable elements of a run; empty without one."""
    return {(category, item['key']) for category, found in ((result or {}).get('by_category') or {}).items()
            for item, stats in found if notable(item, stats)}


def report_profiles(results):
    """The profiles of all runs with every element, name and time axis written once; {} when none was built."""
    runs, elements, axes, numbers = [], [], [], {}

    def number_of(key):
        return None if key is None else numbers[key]
    shown = [result for result in results if result.get('profile') and result['status'] == CONVERGED]
    for result in shown:
        for key, element in result['profile']['elements'].items():
            if key not in numbers:
                numbers[key] = len(elements)
                elements.append(element['meta'])
    for result in shown:
        profile = result['profile']
        axis = {'labels': result['labels'], 'hours': [round(hour - result['hours'][0], 6) for hour in result['hours']],
                'steps': [round(step, 6) for step in row_steps(result['hours'])]}
        if axis not in axes:
            axes.append(axis)
        plan = result.get('plan') or {}
        windows = [[(value / 3600.0 - result['hours'][0]) if value is not None else None for value in window]
                   for window in (plan.get('windows') or {}).values()] if result.get('absolute') else []
        runs.append({
            'id': result['id'], 'name': result['name'], 'reference': result['id'] == REFERENCE_ID, 'axis': axes.index(axis),
            'windows': windows,
            'elements': {numbers[key]: [element[name] for name in (
                'min', 'max', 'mean', 'hours', 'time_min', 'time_max', 'classes', 'outages')]
                for key, element in profile['elements'].items()},
            'courses': {numbers[key]: values for key, values in profile['courses'].items()},
            'outer': {'{} {}'.format(*side): [values, [number_of(key) for key in keys]]
                      for side, (values, keys) in profile['outer'].items()}})
    return {'runs': runs, 'elements': elements, 'axes': axes, 'classes_per_pu': CLASSES_PER_PU,
            'scale': COURSE_SCALE} if runs else {}
