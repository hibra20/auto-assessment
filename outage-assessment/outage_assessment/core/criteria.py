"""Assessment criteria and the ranking of the statuses."""

from __future__ import annotations

from .classification import (
    CLASSIFICATION_CODES, INDICATOR_MARGIN_REDUCED, STATE_FAILED, STATE_NOT_APPLICABLE, STATE_OK, _measured,
    _recording_sides, classification_parameters, n1_limit)


# ---------------------------------------------------------------------------
# Reporting core: criteria, streaming n-1
# comparison and the statistics of the main and the detail report.
#
# n-0 is the QDS of the base network, n-1 the time-sweep contingency analysis
# of the base network, (n-1)' the same sweep per planning case with its active
# planned outages. A comparison needs the same study time, contingency,
# element, criterion and post-fault phase. Voltage is two criteria: below the
# band and above it. Every statistic is computed over the complete result
# before any report selection; quality statuses never count as OK, and a
# missing or unrecorded value never becomes 0 %.
# ---------------------------------------------------------------------------
CRITERIA = ('loading', 'voltage_low', 'voltage_high')
CRITERION_QUANTITY = {'loading': 'loading', 'voltage_low': 'voltage', 'voltage_high': 'voltage'}
CRITERION_UNIT = {'loading': '%', 'voltage_low': 'p.u.', 'voltage_high': 'p.u.'}
QUANTITY_CRITERIA = {'loading': ('loading',), 'voltage': ('voltage_low', 'voltage_high')}
VIOLATION_STATUSES = ('NEW', 'WORSENED', 'PRE_EXISTING', 'IMPROVED')
# Statuses whose n-1 reference value violates the limit.
REFERENCE_VIOLATED = ('WORSENED', 'PRE_EXISTING', 'IMPROVED', 'RESOLVED')
QUALITY_STATUSES = ('FAILED', 'NOT_EVALUATED', 'NOT_APPLICABLE', 'NOT_COMPARABLE')
# Report priority: caused findings first, then quality problems, then findings already in n-1.
STATUS_PRIORITY = ('NEW', 'WORSENED', 'FAILED', 'NOT_EVALUATED', 'NOT_COMPARABLE', 'NOT_APPLICABLE', 'PRE_EXISTING',
                   'IMPROVED', 'RESOLVED', 'OK')
STATUS_RANK = {status: rank for rank, status in enumerate(STATUS_PRIORITY)}
STATE_NOT_RECORDED_CELL = 'not_recorded'

POST_FAULT_PHASE = 'post-fault'
REPORT_CATEGORY = {'line': 'line', 'transformer': 'transformer', 'voltage': 'node'}


def criterion_thresholds(quantity, limit):
    """[(criterion, threshold)] of a limit definition: loading its maximum, voltage each band edge on its own."""
    if not isinstance(limit, dict):
        return []
    if quantity == 'loading':
        return [('loading', _measured(limit.get('max')))]
    return [('voltage_low', _measured(limit.get('min'))), ('voltage_high', _measured(limit.get('max')))]


def criterion_violation(criterion, value, threshold):
    """How far a value lies beyond the threshold, in the criterion's unit; negative inside, None if not computable."""
    value, threshold = _measured(value), _measured(threshold)
    if value is None or threshold is None:
        return None
    return threshold - value if criterion == 'voltage_low' else value - threshold


def _inside_recording(criterion, bounds, threshold, margin):
    """Whether a value PowerFactory did not record (inside its recording limits) is certainly no violation."""
    if not bounds or threshold is None:
        return False
    bound = bounds[-1] if criterion == 'voltage_high' else bounds[0]
    if bound is None:
        return False
    return bound >= threshold - margin if criterion == 'voltage_low' else bound <= threshold + margin


def classify_criterion(criterion, threshold, reference, scenario, parameters=None, recording=None):
    """Classify one criterion of one element at one study time and contingency: (n-1)' against n-1.

    `reference` and `scenario` are (state, value) with state 'ok', 'failed',
    'not_applicable', 'not_recorded' (inside the recording limits) or
    'missing'. `threshold` is one value, or (reference threshold, scenario
    threshold). Decision order as in classify_comparison(): FAILED,
    NOT_APPLICABLE, NOT_COMPARABLE (thresholds differ), NOT_EVALUATED
    (threshold or value missing, unrecorded value not proven inside the
    limit), then the violation sizes. `change` is the coincident change of
    the violation (positive: worse), `delta` the coincident difference of the
    values (scenario minus reference); both only when both values are known.
    """
    parameters = parameters or classification_parameters()
    quantity = CRITERION_QUANTITY[criterion]
    tolerance, numeric = parameters[quantity], parameters['numeric']
    result = {'criterion': criterion, 'indicators': [], 'change': None, 'delta': None,
              'reference_violation': None, 'scenario_violation': None}

    def done(status):
        return dict(result, status=status, code=CLASSIFICATION_CODES[status])
    states = (reference[0], scenario[0])
    if STATE_FAILED in states:
        return done('FAILED')
    if STATE_NOT_APPLICABLE in states:
        return done('NOT_APPLICABLE')
    pair = threshold if isinstance(threshold, (tuple, list)) else (threshold, threshold)
    if _measured(pair[0]) is not None and _measured(pair[1]) is not None and abs(pair[0] - pair[1]) > numeric:
        return done('NOT_COMPARABLE')
    limit = _measured(pair[1])
    if limit is None:
        return done('NOT_EVALUATED')
    margin = tolerance['limit'] + numeric
    sizes = []
    for (state, value), bounds in zip((reference, scenario), _recording_sides(recording)):
        if state == STATE_NOT_RECORDED_CELL:
            if not _inside_recording(criterion, bounds.get(quantity), limit, margin):
                return done('NOT_EVALUATED')
            sizes.append(None)
        elif state == STATE_OK and _measured(value) is not None:
            sizes.append(criterion_violation(criterion, value, limit))
        else:
            return done('NOT_EVALUATED')
    result['reference_violation'], result['scenario_violation'] = sizes
    in_reference = sizes[0] is not None and sizes[0] > margin
    in_scenario = sizes[1] is not None and sizes[1] > margin
    if None not in sizes:
        result['change'] = sizes[1] - sizes[0]
        result['delta'] = float(scenario[1]) - float(reference[1])
    if in_scenario and not in_reference:
        return done('NEW')
    if in_scenario:
        change = result['change']
        return done('WORSENED' if change > tolerance['worsened'] + numeric else
                    'IMPROVED' if -change > tolerance['improved'] + numeric else 'PRE_EXISTING')
    if in_reference:
        return done('RESOLVED')
    if result['change'] is not None and result['change'] > tolerance['worsened'] + numeric and (
            quantity != 'loading' or float(scenario[1]) >= parameters['margin_warning_loading']):
        result['indicators'].append(INDICATOR_MARGIN_REDUCED)
    return done('OK')


def element_thresholds(meta, element):
    """{criterion: threshold} of an element from its category and nominal voltage (n1_limit)."""
    category = meta['categories'].get(element, 'line')
    quantity = 'voltage' if category == 'voltage' else 'loading'
    return dict(criterion_thresholds(quantity, n1_limit(quantity, category, meta['nominal_kv'].get(element))))
