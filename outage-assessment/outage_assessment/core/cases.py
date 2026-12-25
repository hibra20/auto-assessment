"""Results of the planning cases and their common time axis with the reference."""

from __future__ import annotations

from ..config import LOADING_CATEGORIES, REFERENCE_ID, VARIABLES
from ..contract import CASE_SLOTS
from ..settings import loading_limit, voltage_limits, voltages_assessed
from .series import MISSING, row_steps, statistics


VOLTAGES_MISSING_TEXT = 'no node voltage recorded in the result; calculate the case again to assess voltages'


def voltages_not_recorded(result):
    """Voltages are to be assessed, but the result object of this run holds no node voltage column: a run with
    'Assess voltages' off records none."""
    recorded = (result.get('counters') or {}).get('columns_by_variable')
    return bool(voltages_assessed() and recorded and not any(variable in recorded for variable in VARIABLES['voltage']))


def is_critical(item, stats):
    if stats is None:
        return False
    if item['category'] in ('line', 'transformer'):
        return stats['max'] > loading_limit(item['category'])
    if item['category'] == 'voltage':
        lower, upper = voltage_limits(item)
        return stats['min'] < lower or stats['max'] > upper
    return False


def violates_new_edge(item, ref_stats, case_stats):
    """True when the case violates the voltage band at an end (below or above) at which the reference never does."""
    if item['category'] != 'voltage' or ref_stats is None or case_stats is None:
        return False
    lower, upper = voltage_limits(item)
    return (case_stats['min'] < lower <= ref_stats['min']) or (case_stats['max'] > upper >= ref_stats['max'])


CONVERGED = 'CONVERGED'
AXIS_MISMATCH = 'NOT EVALUATED'
CASE_FAILED = 'FAILED'
DELTA_KEYS = (('ref_min', 'delta_min', 'min'), ('ref_max', 'delta_max', 'max'), ('ref_mean', 'delta_mean', 'mean'))


def hours_beyond_limit(item, stats, steps):
    """Hours of the period in which an element lies strictly beyond its limit; a step without a value counts as none.

    Only an element whose extremes violate the limit is scanned, so the rest costs nothing.
    """
    values = item.get('values')
    if stats is None or values is None or not is_critical(item, stats):
        return 0.0
    if item['category'] in LOADING_CATEGORIES:
        limit = loading_limit(item['category'])
        return sum(step for value, step in zip(values, steps) if value != MISSING and value > limit)
    lower, upper = voltage_limits(item)
    return sum(step for value, step in zip(values, steps) if value != MISSING and (value < lower or value > upper))


def period_hours(result):
    """Length of the calculated period in hours: the sum of the steps every row stands for."""
    return sum(row_steps(result['hours'])) if result.get('hours') else 0.0


def case_result(case, series, labels, plot_times, time_unit):
    by_category = {category: [] for category in VARIABLES}
    stats_by_key = {}
    item_by_key = {}
    steps = row_steps(list(case.get('hours') or plot_times)) if (case.get('hours') or plot_times) else []
    for item in series:
        stats = dict(item.get('statistics') or statistics(item))
        if 'hours_over' not in stats:
            stats['hours_over'] = hours_beyond_limit(item, stats, steps)
        for reference_key, delta_key, _ in DELTA_KEYS:
            stats[reference_key] = None
            stats[delta_key] = None
        by_category[item['category']].append((item, stats))
        stats_by_key[item['category'], item['key']] = stats
        item_by_key[item['category'], item['key']] = item
    return {
        'id': case['id'],
        'name': case['name'],
        'kind': case.get('kind', 'case'),
        'description': case.get('description', ''),
        'status': case.get('status', CONVERGED),
        'error_code': case.get('error_code'),
        'message': case.get('message', ''),
        'counters': dict(case.get('counters') or {}),
        'is_reference': 1 if case['id'] == REFERENCE_ID else 0,
        'labels': list(labels),
        'plot_times': list(plot_times),
        'hours': list(case.get('hours') or plot_times),
        'absolute': bool(case.get('absolute')),
        'time_unit': time_unit,
        'by_category': by_category,
        'stats_by_key': stats_by_key,
        'item_by_key': item_by_key,
        'plan': case.get('plan'),
        'comparison': None,
        'assessment': None,
        'provenance': case.get('provenance', 'CALCULATED'),
        'elapsed': case.get('elapsed'),
        'result_object': case.get('result_object', ''),
    }


# The status of a planning case whose n-0 QDS was not calculated because the run is n-1 only.
CASE_N0_SKIPPED = 'NOT SIMULATED'
N0_SKIPPED_TEXT = 'n-0 not calculated: n-1 only, no quasi-dynamic simulation in this run.'


def n0_skipped_case(case):
    """A planning case of a run without n-0: no QDS result; its n-1 entry is added by evaluate_n1."""
    return case_result(dict(case, status=CASE_N0_SKIPPED, error_code=0, message=N0_SKIPPED_TEXT), [], [], [], '')


def failed_case(case, message):
    """A case that produced no usable result; it stays in the report with its reason."""
    result = case_result(dict(case, status=CASE_FAILED, error_code=-1, message=message), [], [], [], '')
    return result


def find_reference(results, reference_id=REFERENCE_ID):
    for result in results:
        if result['id'] == reference_id and result['status'] == CONVERGED:
            return result
    return None


def _same_time_axis(anchor, result):
    if anchor['time_unit'] != result['time_unit']:
        return False
    if anchor['labels'] != result['labels']:
        return False
    left = anchor['plot_times']
    right = result['plot_times']
    return len(left) == len(right) and all((abs(a - b) <= 1e-09 for a, b in zip(left, right)))


def enforce_common_time_axis(results, reference_id=REFERENCE_ID):
    """Whole-period tables put cases side by side, so every case needs the reference axis."""
    ok = converged(results)
    if len(ok) < 2:
        return results
    anchor = find_reference(results, reference_id) or ok[0]
    for result in ok:
        if result is anchor or _same_time_axis(anchor, result):
            continue
        result['status'] = AXIS_MISMATCH
        result['error_code'] = -4
        result['message'] = 'Time axis differs from case {}; metrics and deltas were not evaluated.'.format(anchor['id'])
    return results


def apply_reference(results, reference_id=REFERENCE_ID):
    """Whole-period statistics of every case next to the reference: a difference of maxima, not a coincident delta."""
    for result in results:
        result['is_reference'] = 1 if result['id'] == reference_id else 0
    enforce_common_time_axis(results, reference_id)
    reference = find_reference(results, reference_id)
    if reference is None:
        return results
    for result in converged(results):
        for key, stats in result['stats_by_key'].items():
            reference_stats = reference['stats_by_key'].get(key)
            if reference_stats is None:
                continue
            for reference_key, delta_key, source in DELTA_KEYS:
                stats[reference_key] = reference_stats[source]
                stats[delta_key] = stats[source] - reference_stats[source]
    return results


def converged(results):
    return [result for result in results if result['status'] == CONVERGED]


def outage_cases(results):
    """The calculated planning cases in run order."""
    return [result for result in converged(results) if result['id'] != REFERENCE_ID]


def case_blocks(cases):
    """Cases in groups of CASE_SLOTS; always at least one (possibly empty) block."""
    return [cases[start:start + CASE_SLOTS] for start in range(0, len(cases), CASE_SLOTS)] or [[]]


def critical_keys(results, category):
    keys = set()
    for result in converged(results):
        for item, stats in result['by_category'][category]:
            if is_critical(item, stats):
                keys.add((category, item['key']))
    return keys


def evaluated_keys(results, category):
    return {item['key'] for result in converged(results) for item, _ in result['by_category'][category]}
