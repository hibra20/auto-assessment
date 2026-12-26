"""Labels and cell texts shared by the report tables."""

from __future__ import annotations

from ..config import N1_EXCEEDED, N1_PRIME_ALONE, REFERENCE_ID
from ..values import _format_pf_time, format_limit
from ..pf.objects import object_name
from ..core.cases import CONVERGED
from ..core.criteria import QUALITY_STATUSES, REPORT_CATEGORY


def n1_status_text(status, level):
    """A status as the report names it: without n-1, a violation is neither new nor pre-existing."""
    return N1_EXCEEDED if level == N1_PRIME_ALONE and status == 'PRE_EXISTING' else status_text(status)


CRITERION_LABELS = {'loading': 'Loading', 'voltage_low': 'Voltage low', 'voltage_high': 'Voltage high'}
CATEGORY_TYPES = {'line': 'Line', 'transformer': 'Transformer', 'node': 'Node', 'voltage': 'Node'}
STATUS_LETTERS = (('NEW', 'N'), ('WORSENED', 'W'), ('PRE_EXISTING', 'P'), ('IMPROVED', 'I'), ('RESOLVED', 'R'))


def status_text(status):
    return status.replace('_', '-')


def status_violation(status):
    """Row colour of a status: 1 red (NEW, WORSENED), 2 yellow (other violations, quality), 0 neutral."""
    if status in ('NEW', 'WORSENED'):
        return 1
    return 2 if status in ('PRE_EXISTING', 'IMPROVED') + QUALITY_STATUSES else 0


def criterion_value_text(criterion, value):
    if value is None:
        return '-'
    return '{:.1f} %'.format(value) if criterion == 'loading' else '{:.3f} p.u.'.format(value)


def criterion_limit_text(criterion, threshold):
    if threshold is None:
        return '-'
    if criterion == 'loading':
        return 'max {} %'.format(format_limit(threshold))
    return '{} {} p.u.'.format('min' if criterion == 'voltage_low' else 'max', format_limit(threshold))


def violation_amount_text(criterion, size):
    """How far a value lies beyond its limit (pp for loading, p.u. for voltage); '-' within the limit. A violation
    that rounds to zero is shown as smaller than the last digit, never as zero."""
    if size is None or size <= 0:
        return '-'
    digits, unit = (1, 'pp') if criterion == 'loading' else (3, 'p.u.')
    if not round(size, digits):
        return '< {:.{}f} {}'.format(10.0 ** -digits, digits, unit)
    return '{:.{}f} {}'.format(size, digits, unit)


def change_amount_text(criterion, change):
    if change is None:
        return '-'
    return '{:+.1f} pp'.format(change) if criterion == 'loading' else '{:+.3f} p.u.'.format(change)


def _time_text(moment):
    return _format_pf_time(moment) or '-'


def _count_text(count, singular, plural=None):
    return '{} {}'.format(count, singular if count == 1 else plural or singular + 's')


def number_cases(results, request):
    """Give every result the place of its case in the list of cases. A case that could not be calculated has no result
    but keeps its number, so no table may count the results instead."""
    places = {plan['id']: place for place, plan in enumerate(request.get('cases') or (), 1)}
    for result in results:
        result['case_order'] = places.get(result['id'])


def planning_results(results):
    """(order, result) of every planning case with a result, calculated or not: one numbering for every table."""
    return [(result.get('case_order') or position, result)
            for position, result in enumerate((result for result in results if result['id'] != REFERENCE_ID), 1)]


def calculated_cases(results):
    """(order, result) of the planning cases with a usable n-0 result, numbered like planning_results()."""
    return [(order, result) for order, result in planning_results(results) if result['status'] == CONVERGED]


def _n1_cases(results):
    """(order, case, n-1 entry) of every case whose n-1 was evaluated by the reporting core."""
    return [(order, case, case['n1']) for order, case in planning_results(results)
            if (case.get('n1') or {}).get('status') == 'EVALUATED' and case['n1'].get('statistics')]


def _n1_failed(results):
    """(order, case, n-1 entry) of every case whose n-1 was requested but not evaluated."""
    return [(order, case, case['n1']) for order, case in planning_results(results)
            if case.get('n1') and case['n1'].get('status') != 'EVALUATED']


def _names(entry):
    return entry['statistics'].get('meta') or {name: {} for name in ('elements', 'contingencies', 'categories', 'grids',
                                                                     'nominal_kv')}


def _element_type(meta, element):
    return CATEGORY_TYPES.get(meta['categories'].get(element), 'Element')


def _element_group(meta, element):
    category = meta['categories'].get(element)
    return REPORT_CATEGORY.get(category, 'line')


def _voltage_level_text(meta, element):
    kv = meta['nominal_kv'].get(element)
    return '{} kV'.format(format_limit(kv)) if kv else '-'


def _source_text(entry, level):
    for kind, obj in entry.get('result_objects') or ():
        if kind == level and obj is not None:
            return object_name(obj)
    return 'read at once (not kept)'
