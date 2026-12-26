"""Reserves: how far an element stays from its limit. A small reserve is no violation and no warning by itself.

Thermal reserve = permitted loading minus loading; lower reserve = U minus Umin; upper reserve = Umax minus U. A
negative reserve lies beyond the limit. Listed per case and type: every element at or above its warning threshold (a
node within the voltage warning reserve of its band), the LISTED smallest reserves and the LISTED largest increases against the
reference at the same time step.
"""

from __future__ import annotations

from ..config import (
    LEVEL_N0, LOADING_CATEGORIES, N1_PRIME, N1_PRIME_ALONE, N1_REFERENCE, REFERENCE_NAME)
from ..values import format_limit
from ..settings import (
    NUMERIC_TOLERANCE, loading_limit, loading_warning, voltage_limits, voltage_warning_margin, voltages_assessed)
from ..core.cases import CONVERGED, find_reference
from ..core.compare import STATUS_OUT_OF_SERVICE
from ..core.criteria import element_thresholds
from .texts import CATEGORY_TYPES, _n1_cases, _names, _time_text, planning_results

LISTED = 10


def _loading_entry(name, category, value, time, limit, change=None, contingency='-'):
    reserve = limit - value
    warning = loading_warning(category)
    return {'element_name': name, 'element_type': CATEGORY_TYPES[category], 'reserve': reserve, 'change': change,
            'thermal_reserve_text': '{:.1f} pp'.format(reserve), 'lower_reserve_text': '-', 'upper_reserve_text': '-',
            'value_text': '{:.1f} %'.format(value), 'limit_text': 'max {} %'.format(format_limit(limit)),
            'warning_text': '{} %'.format(format_limit(warning)), 'time_text': time,
            'change_text': '-' if change is None else '{:+.1f} pp'.format(change), 'contingency_name': contingency,
            'violation': 1 if reserve < -NUMERIC_TOLERANCE else 2 if value >= warning else 0}


def _voltage_entry(name, low, high, low_time, high_time, band, change=None, contingency='-'):
    """`low` or `high` None: no value was recorded on that side, so its reserve is not known."""
    lower, upper = band
    below = None if low is None else low - lower
    above = None if high is None else upper - high
    reserve = min(found for found in (below, above) if found is not None)
    values = ['{:.3f}'.format(found) for found in (low, high) if found is not None]
    margin = voltage_warning_margin()
    return {'element_name': name, 'element_type': CATEGORY_TYPES['voltage'], 'reserve': reserve, 'change': change,
            'thermal_reserve_text': '-',
            'lower_reserve_text': '-' if below is None else '{:.3f} p.u.'.format(below),
            'upper_reserve_text': '-' if above is None else '{:.3f} p.u.'.format(above),
            'value_text': ' to '.join(dict.fromkeys(values)) + ' p.u.',
            'limit_text': '{} to {} p.u.'.format(format_limit(lower), format_limit(upper)),
            'warning_text': '{} p.u. from the band'.format(format_limit(margin)),
            'time_text': low_time if above is None or (below is not None and below <= above) else high_time,
            'change_text': '-' if change is None else '{:+.3f} p.u.'.format(change), 'contingency_name': contingency,
            'violation': 1 if reserve < -NUMERIC_TOLERANCE else 2 if reserve <= margin + NUMERIC_TOLERANCE else 0}


def _n0_entries(result, reference):
    """A case: its values at the assessed time steps; the reference: its whole period."""
    if result is reference:
        rows = [(category, item, stats, None) for category, found in result['by_category'].items()
                for item, stats in found]
    else:
        rows = [(category, record['item'], record['outage'], record['coincident_delta'])
                for category, records in (result.get('comparison') or {}).items() for record in records
                if record['status'] != STATUS_OUT_OF_SERVICE]
    for category, item, stats, change in rows:
        if not stats:
            continue
        if category in LOADING_CATEGORIES:
            yield _loading_entry(item['element_name'], category, stats['max'], stats['time_max'],
                                 loading_limit(category), change)
        elif voltages_assessed():
            yield _voltage_entry(item['element_name'], stats['min'], stats['max'], stats['time_min'],
                                 stats['time_max'], voltage_limits(item), change)


def _n1_entries(sides):
    """The highest values after a contingency of every element of `sides` = [(n-1 entry, 'reference' | 'scenario')]."""
    worst = {}  # (element, criterion) -> (size beyond the threshold, negative inside; value; time; contingency name)
    described = {}
    for entry, side in sides:
        meta = _names(entry)
        for element, extremes in entry['statistics']['element_extremes'].items():
            for (criterion, found_side), (size, value, moment, contingency) in extremes.items():
                if found_side != side or (element, criterion) in worst and size <= worst[element, criterion][0]:
                    continue
                described[element] = meta
                worst[element, criterion] = (size, value, _time_text(moment),
                                             meta['contingencies'].get(contingency, contingency))
    for element in sorted({element for element, _criterion in worst}):
        meta = described[element]
        category = meta['categories'].get(element, 'line')
        name = meta['elements'].get(element, element)
        if category in LOADING_CATEGORIES:
            found = worst.get((element, 'loading'))
            if found:
                limit = element_thresholds(meta, element).get('loading')
                if limit is not None:
                    yield _loading_entry(name, category, found[1], found[2], limit, contingency=found[3])
            continue
        band = element_thresholds(meta, element)
        low, high = worst.get((element, 'voltage_low')), worst.get((element, 'voltage_high'))
        if not voltages_assessed() or None in (band.get('voltage_low'), band.get('voltage_high')) or not (low or high):
            continue
        nearest = max((found for found in (low, high) if found), key=lambda found: found[0])
        yield _voltage_entry(name, low and low[1], high and high[1], low and low[2], high and high[2],
                             (band['voltage_low'], band['voltage_high']), contingency=nearest[3])


def _listed(entries):
    """The entries of one case and level that matter, per type, the smallest reserve first."""
    groups = {}
    for entry in entries:
        groups.setdefault(entry['element_type'], []).append(entry)
    for element_type in ('Line', 'Transformer', 'Node'):
        found = sorted(groups.get(element_type, ()), key=lambda entry: (entry['reserve'], entry['element_name']))
        worse = sorted((entry for entry in found if (entry['change'] or 0.0) > 0.05 and element_type != 'Node'
                        or abs(entry['change'] or 0.0) > 0.0005 and element_type == 'Node'),
                       key=lambda entry: -abs(entry['change']))
        kept = {id(entry) for entry in found[:LISTED] + worse[:LISTED]}
        listed = [entry for entry in found if entry['violation'] or id(entry) in kept]
        yield from enumerate(listed, 1)


def _reserves(payload, results):
    """ScriptedReserves: per case and level n-0, then per case and level after a contingency."""
    table = payload['ScriptedReserves']

    def add(case_order, case_name, level, entries):
        for rank, entry in _listed(entries):
            row = {key: value for key, value in entry.items() if key not in ('reserve', 'change')}
            row.update(case_order=case_order, row_order=len(table) + 1, rank_in_group=rank, case_name=case_name,
                       level=level)
            table.append(row)

    reference = find_reference(results)
    if reference is not None:
        add(0, REFERENCE_NAME, LEVEL_N0, _n0_entries(reference, reference))
    for case_order, case in planning_results(results):
        if case['status'] == CONVERGED:
            add(case_order, case['name'], LEVEL_N0, _n0_entries(case, reference))
    cases = _n1_cases(results)
    before = [(entry, 'reference') for _order, _case, entry in cases if entry['statistics']['level'] != N1_PRIME_ALONE]
    add(0, REFERENCE_NAME, N1_REFERENCE, _n1_entries(before))
    for case_order, case, entry in cases:
        level = entry['statistics']['level']
        if level in (N1_PRIME, N1_PRIME_ALONE):
            add(case_order, case['name'], level, _n1_entries([(entry, 'scenario')]))
