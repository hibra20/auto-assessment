"""What only the HTML report shows of a quasi-dynamic simulation: distributions and time courses of the equipment.

Built while the values of every time step are still in memory. The report assesses the whole network, it does not
carry a copy of it: per kind of element only the REPORT_ELEMENTS most critical ones are listed with their own values
and, as far as COURSE_VALUES reaches, their course. The distributions, the extreme value of every time step and the
stretches beyond a limit still cover every element.
"""

from __future__ import annotations

from array import array
from collections import Counter
from itertools import compress, count

from ..config import LOADING_CATEGORIES, REFERENCE_ID
from ..runtime.environment import site_packages
from ..settings import loading_limit, loading_warning, voltage_limits
from .cases import CONVERGED, is_critical
from .series import MISSING, convergence_unknown_rows, nonconverged_rows, row_steps, unvalued_rows, window_rows

# Width of one class of the distributions: 1 % loading, 0.005 p.u. voltage.
CLASSES_PER_PU = 200
# The courses are whole numbers: 0.1 % loading, 0.0001 p.u. voltage.
# About 5 MB per run in the file; every element of 100 has its course over a year in steps of one hour.
COURSE_VALUES = 1000000
MIN_COURSES = 20
# Listed elements per kind: lines, transformers, nodes.
REPORT_ELEMENTS = 200
COURSE_SCALE = {'line': 10, 'transformer': 10, 'voltage': 10000}


def _numpy():
    """numpy where this Python has it, else None."""
    try:
        with site_packages():
            import numpy
    except Exception:  # not installed, or its libraries do not load
        return None
    return numpy


def value_classes(category, values, numpy=None):
    """[first class, time steps in it, in the next one, ...] of the values present; [] without any.

    `numpy` counts the same classes about twenty times faster.
    """
    if numpy is not None:
        found = numpy.asarray(values, dtype=float)
        found = found[found != MISSING]
        if not found.size:
            return []
        if category not in LOADING_CATEGORIES:
            found = found * CLASSES_PER_PU + 1e-6
        numbers = found.astype(numpy.int64)  # towards zero, as int() does below
        first = int(numbers.min())
        return [first] + numpy.bincount(numbers - first).tolist()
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
    """Per time step the highest (pick=max) or lowest value of `items` and the place of its element in `items`; of
    equal elements the first."""
    readable = []
    for item in items:
        values = item['values']
        if missing != MISSING and MISSING in values:
            values = array('d', [missing if value == MISSING else value for value in values])
        readable.append(values)
    values, places = [], []
    # One pass over the time steps: max() and index() over the values of one step are far faster than comparing
    # the elements pair by pair (3000 elements over a year: 1 s instead of 5 s).
    for step in zip(*readable):
        outer = pick(step)
        gone = outer == missing
        values.append(None if gone else outer)
        places.append(None if gone else step.index(outer))
    return values, places


def _scaled(values, scale):
    return [None if value is None or value == MISSING else round(value * scale) for value in values]


def notable(item, stats):
    """Whether the element reaches the warning threshold or leaves the voltage band."""
    if stats is None:
        return False
    return is_critical(item, stats) or (item['category'] in LOADING_CATEGORIES
                                        and stats['max'] >= loading_warning(item['category']))


def _during_outages(item, reference, rows, numpy):
    """[classes, min, max] of the case and of the reference over `rows`; None without values on both sides."""
    other = ((reference or {}).get('item_by_key') or {}).get((item['category'], item['key'])) or {}
    if not rows or len(other.get('values') or ()) != len(item['values']):
        return None
    sides = []
    for values in (item['values'], other['values']):
        inside = [values[row] for row in rows if values[row] != MISSING]
        if not inside:
            return None
        sides.append([value_classes(item['category'], inside, numpy), min(inside), max(inside)])
    return sides


def _largest_change(item, reference, rows):
    """The largest change against the reference at one time step inside `rows`: an increase of a loading, the largest
    move of a voltage either way; None without a step with both values."""
    other = ((reference or {}).get('item_by_key') or {}).get((item['category'], item['key'])) or {}
    values, found = item['values'], other.get('values') or ()
    if len(found) != len(values):
        return None
    changes = [values[row] - found[row] for row in rows if values[row] != MISSING and found[row] != MISSING]
    if not changes:
        return None
    return max(changes) if item['category'] in LOADING_CATEGORIES else max(changes, key=abs)


def _beyond(item):
    """[first row, rows, ...] of the stretches in which the element is beyond its limit or outside its voltage band."""
    values = item['values']
    if item['category'] in LOADING_CATEGORIES:
        flags = map(float(loading_limit(item['category'])).__lt__, values)  # a missing value is never above
    else:
        lower, upper = voltage_limits(item)
        flags = [value != MISSING and not lower <= value <= upper for value in values]
    stretches = []
    for row in compress(count(), flags):
        if stretches and stretches[-2] + stretches[-1] == row:
            stretches[-1] += 1
        else:
            stretches += [row, 1]
    return stretches


def run_profile(result, others=(), reference=None):
    """The distributions and courses of one run; `others` are element keys whose course is wanted in any case.

    `reference` with its values still in memory adds the comparison during the planned outages of the case.
    """
    elements, courses, outer, beyond = {}, {}, {}, {}
    numpy = _numpy()  # asked once: a failed import is searched for again every time
    windows = list(((result.get('plan') or {}).get('windows') or {}).values())
    rows = window_rows(result['hours'], windows) if windows and result.get('absolute') and (
        reference is None or reference['hours'] == result['hours']) else ()
    every = sum(len(item.get('values') or ()) for item in result['item_by_key'].values()) <= COURSE_VALUES
    wanted = []  # (not asked for, -severity, key, item, scale) of the elements whose course is of interest
    for category, found in result['by_category'].items():
        found = [(item, stats) for item, stats in found if stats is not None and item.get('values')]
        scale = COURSE_SCALE.get(category)
        if not found or scale is None:
            continue
        for item, stats in found:
            key = (category, item['key'])
            elements[key] = {
                'meta': _meta(item), 'classes': value_classes(category, item['values'], numpy), 'min': stats['min'],
                'max': stats['max'], 'mean': stats['mean'], 'hours': stats.get('hours_over') or 0.0,
                'time_min': stats['time_min'], 'time_max': stats['time_max'],
                'outages': _during_outages(item, reference, rows, numpy),
                'change': _largest_change(item, reference, rows)}
            if every:
                courses[key] = _scaled(item['values'], scale)
            elif key in others or notable(item, stats):
                wanted.append((key not in others, -_severity(elements[key]), key, item, scale))
            if is_critical(item, stats):
                beyond[key] = _beyond(item)
        items = [item for item, _stats in found]
        sides = (('high', max, MISSING), ('low', min, float('inf'))) if category == 'voltage' else (('high', max, MISSING),)
        for side, pick, missing in sides:
            values, places = _outermost(items, pick, missing)
            outer[category, side] = _scaled(values, scale), [
                None if place is None else (category, items[place]['key']) for place in places]
    if wanted:
        # What another run asks for first, then the most critical ones, as many as the page can hold.
        budget = max(MIN_COURSES, COURSE_VALUES // max(1, len(result['hours'])))
        for _asked, _severity_, key, item, scale in sorted(wanted, key=lambda entry: entry[:3])[:budget]:
            courses[key] = _scaled(item['values'], scale)
    return {'elements': elements, 'courses': courses, 'outer': outer, 'beyond': beyond}


def _severity(element):
    """The highest loading; for a node how far it leaves its band, negative inside."""
    if element['meta']['category'] in LOADING_CATEGORIES:
        return element['max']
    lower, upper = element['meta']['limit']
    return max(lower - element['min'], element['max'] - upper)


def _listed(shown):
    """The keys of the elements the report lists: per kind those with a violation first, then by severity."""
    ranked = {}
    for result in shown:
        profile, after = result['profile'], ((result.get('n1') or {}).get('comparison') or {}).get('elements') or {}
        found = {element for (element, _quantity), item in after.items() if 'finding' in item}
        for key, element in profile['elements'].items():
            rank = (0 if key in profile['beyond'] or key[1] in found else 1, -_severity(element))
            ranked[key] = min(rank, ranked.get(key, rank))
    listed, taken = set(), Counter()
    for key in sorted(ranked, key=lambda key: (ranked[key], str(key))):
        if taken[key[0]] < REPORT_ELEMENTS:
            taken[key[0]] += 1
            listed.add(key)
    return listed, Counter(key[0] for key in ranked), taken


def _spread(profile, reference, is_reference):
    """{category: {grid: {'all'|'outages': {'own'|'ref': [classes of all time steps, classes of the extremes]}}}}
    over every element; the extreme of a line is its highest, of a node its lowest value."""
    sums = {}

    def add(meta, span, name, side):
        classes, lowest, highest = side
        if not classes:
            return
        time, extreme = sums.setdefault(meta['category'], {}).setdefault(meta['grid'], {}).setdefault(
            span, {}).setdefault(name, (Counter(), Counter()))
        for offset, number in enumerate(classes[1:]):
            time[classes[0] + offset] += number
        extreme[int(highest) if meta['category'] in LOADING_CATEGORIES else int(lowest * CLASSES_PER_PU + 1e-6)] += 1
    own = {} if is_reference else profile['elements']
    other = (profile if is_reference else reference or {}).get('elements') or {}
    for key in own.keys() | other.keys():
        meta = (own.get(key) or other[key])['meta']
        for name, element in (('own', own.get(key)), ('ref', other.get(key))):
            if element:
                add(meta, 'all', name, (element['classes'], element['min'], element['max']))
        for name, side in zip(('own', 'ref'), (own.get(key) or {}).get('outages') or ()):
            add(meta, 'outages', name, side)

    def dense(counted):
        first = min(counted)
        return [first] + [counted.get(number, 0) for number in range(first, max(counted) + 1)]
    return {category: {grid: {span: {name: [dense(time), dense(extreme)] for name, (time, extreme) in sides.items()}
                              for span, sides in spans.items()} for grid, spans in grids.items()}
            for category, grids in sums.items()}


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
    listed, totals, taken = _listed(shown)
    named = set(listed)
    for result in shown:
        named.update(result['profile']['beyond'])
        named.update(key for _values, keys in result['profile']['outer'].values() for key in keys if key is not None)
    for result in shown:
        for key, element in result['profile']['elements'].items():
            if key in named and key not in numbers:
                numbers[key] = len(elements)
                elements.append(dict(element['meta'], key=key[1]))  # the path, as the tables carry it
    reference = next((result['profile'] for result in shown if result['id'] == REFERENCE_ID), None)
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
            'flags': {name: sorted(rows_of(result)) for name, rows_of in (
                ('nonconverged', nonconverged_rows), ('unknown', convergence_unknown_rows), ('unvalued', unvalued_rows))},
            'elements': {numbers[key]: [element[name] for name in (
                'min', 'max', 'mean', 'hours', 'time_min', 'time_max', 'classes', 'outages', 'change')]
                for key, element in profile['elements'].items() if key in listed},
            'courses': {numbers[key]: values for key, values in profile['courses'].items() if key in listed},
            'spread': _spread(profile, reference, result['id'] == REFERENCE_ID),
            'beyond': {numbers[key]: stretches for key, stretches in profile['beyond'].items()},
            'outer': {'{} {}'.format(*side): [values, [number_of(key) for key in keys]]
                      for side, (values, keys) in profile['outer'].items()}})
    return {'runs': runs, 'elements': elements, 'axes': axes, 'classes_per_pu': CLASSES_PER_PU,
            'scale': COURSE_SCALE, 'totals': dict(totals), 'listed': dict(taken)} if runs else {}
