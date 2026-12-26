"""Classification of a result against its reference, and the limits that apply to it."""

from __future__ import annotations

import math

from ..config import CLASSIFICATION_VERSION
from ..settings import N1_LIMITS_GLOBAL, current_setting, voltage_band


# ---------------------------------------------------------------------------
# Classification of n-1 against (n-1)', version CLASSIFICATION_VERSION
#
# One pure function for every scenario. It compares the n-1 reference with
# the planned-outage scenario (n-1)' for the same time step, contingency,
# monitored element, quantity, post-fault phase and limit definition. The
# n-0 QDS keeps its own statuses (PRE-EXISTING, DE-ENERGISED);
# nothing here changes them. Codes are Outage Assessment codes, not PowerFactory values.
# ---------------------------------------------------------------------------

CLASSIFICATION_STATUSES = (
    (0, 'OK'),
    (1, 'NEW'),
    (2, 'WORSENED'),
    (3, 'PRE_EXISTING'),
    (4, 'IMPROVED'),
    (5, 'RESOLVED'),
    (90, 'FAILED'),
    (91, 'NOT_EVALUATED'),
    (92, 'NOT_APPLICABLE'),
    (93, 'NOT_COMPARABLE'),
)
CLASSIFICATION_CODES = {status: code for code, status in CLASSIFICATION_STATUSES}
INDICATOR_MARGIN_REDUCED = 'MARGIN_REDUCED'
# What must be identical for a comparison; 'limit' is compared separately.
COMPARISON_IDENTITY = ('time', 'contingency', 'element', 'quantity', 'phase')
STATE_OK, STATE_FAILED, STATE_NOT_APPLICABLE = 'ok', 'failed', 'not_applicable'
QUANTITIES = ('loading', 'voltage')


def classification_parameters(values=None):
    """The tolerances of the classification, from the given or the active settings."""
    read = (lambda key: values[key]) if values is not None else current_setting
    parameters = {quantity: {'limit': read('limit_tolerance_' + quantity), 'worsened': read('worsened_tolerance_' + quantity),
                             'improved': read('improved_tolerance_' + quantity)} for quantity in QUANTITIES}
    parameters.update(numeric=read('numeric_tolerance'), margin_warning_loading=read('margin_warning_loading'))
    return parameters


def comparison_limit(quantity, category='line', minimum=None, maximum=None, values=None):
    """The limit definition both sides of a comparison must share.

    Loading uses the n-1 limit setting: 'use PowerFactory limits' means 100 %
    of the rating PowerFactory relates the loading to (whether that is the
    post-fault rating is still to be verified); a global assessment limit is
    a value of its own. Voltage takes the band of the element.
    """
    read = (lambda key: values[key]) if values is not None else current_setting
    if quantity == 'loading':
        if read('n1_limit_mode') == N1_LIMITS_GLOBAL:
            return {'quantity': 'loading', 'max': float(read('n1_limit_global')), 'source': 'Outage Assessment global assessment limit'}
        return {'quantity': 'loading', 'max': 100.0, 'source': 'PowerFactory rating (100 % loading)'}
    return {'quantity': 'voltage', 'min': minimum, 'max': maximum, 'source': 'voltage band of the element'}


def _measured(value):
    """A finite number, or None: NaN, infinity, None, booleans and texts are no measured value."""
    if type(value) is float:    # nearly every call, several times per n-1 value
        return value if math.isfinite(value) else None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def violation_size(quantity, value, limit):
    """V_L = max(0, L - L_lim) for loading, V_U = max(0, U_min - U, U - U_max) for voltage; None if not computable."""
    value = _measured(value)
    if value is None or not isinstance(limit, dict):
        return None
    upper = _measured(limit.get('max'))
    if quantity == 'loading':
        return None if upper is None else max(0.0, value - upper)
    lower = _measured(limit.get('min'))
    if lower is None or upper is None or lower >= upper:
        return None
    return max(0.0, lower - value, value - upper)


def opposite_edges(reference, scenario, lower, upper):
    """True when one value lies below the voltage band and the other above it."""
    return (reference < lower and scenario > upper) or (reference > upper and scenario < lower)


def _reserve(quantity, value, limit):
    if quantity == 'loading':
        return limit['max'] - value
    return min(value - limit['min'], limit['max'] - value)


def classify_comparison(reference, scenario, parameters=None):
    """Classify one n-1 result against the (n-1)' result of a planned-outage scenario.

    `reference` and `scenario` are dicts with 'state' ('ok', 'failed' or
    'not_applicable'; default 'ok'), 'value', 'limit' (comparison_limit()),
    the identity fields COMPARISON_IDENTITY and an optional 'reason'.
    Returns one main status with its code, the indicators, every reason
    found, the coincident delta (scenario - reference, same time step) and
    both violation sizes.

    Decision order (CLASSIFICATION_VERSION 1.1):
    1. a failed calculation on either side       -> FAILED
    2. the contingency is not applicable          -> NOT_APPLICABLE
    3. identity or limit definition differs       -> NOT_COMPARABLE
    4. a value or the limit is missing or invalid -> NOT_EVALUATED
    5. the violation sizes V of both sides decide:
       violated when V > limit tolerance + numeric tolerance;
       NEW, RESOLVED or OK when only one or neither side is violated;
       NEW when a voltage changes from below the band to above it or back;
       both violated: WORSENED when V_s - V_r > worsened tolerance + numeric,
       IMPROVED when V_r - V_s > improved tolerance + numeric, else PRE_EXISTING.
    Every non-numeric finding is kept in 'reasons', so the precedence never
    hides a second cause. MARGIN_REDUCED marks an OK result whose reserve
    to the limit shrank by more than the worsened tolerance; for loading only
    from the reduced-margin warning on. It is an indicator, never a status.
    Missing values are never replaced by zero.
    """
    parameters = parameters or classification_parameters()
    reference, scenario = dict(reference or {}), dict(scenario or {})
    reasons = []
    found = set()
    for side, label in ((reference, 'n-1 reference'), (scenario, "(n-1)' scenario")):
        state = side.get('state', STATE_OK)
        if state == STATE_FAILED:
            found.add('FAILED')
            reasons.append('{}: calculation failed{}'.format(label, ': ' + side['reason'] if side.get('reason') else ''))
        elif state == STATE_NOT_APPLICABLE:
            found.add('NOT_APPLICABLE')
            reasons.append('{}: contingency not applicable{}'.format(label, ': ' + side['reason'] if side.get('reason') else ''))
        elif state == STATE_MISSING:
            found.add('NOT_EVALUATED')
            reasons.append('{}: no value{}'.format(label, ': ' + side['reason'] if side.get('reason') else ''))
        elif state != STATE_OK:
            found.add('NOT_EVALUATED')
            reasons.append('{}: unknown calculation state {!r}'.format(label, state))
    different = [field for field in COMPARISON_IDENTITY if reference.get(field) != scenario.get(field)]
    if different:
        found.add('NOT_COMPARABLE')
        reasons.append('different {}'.format(', '.join(different)))
    quantity = scenario.get('quantity')
    if quantity not in QUANTITIES:
        found.add('NOT_COMPARABLE')
        reasons.append('unknown quantity {!r}'.format(quantity))
    elif reference.get('limit') != scenario.get('limit'):
        found.add('NOT_COMPARABLE')
        reasons.append('different limit definitions')
    sizes = {}
    for side, label, name in ((reference, 'n-1 reference', 'reference'), (scenario, "(n-1)' scenario", 'scenario')):
        if side.get('state', STATE_OK) != STATE_OK:
            continue
        if _measured(side.get('value')) is None:
            found.add('NOT_EVALUATED')
            reasons.append('{}: no valid value ({!r})'.format(label, side.get('value')))
        elif quantity in QUANTITIES:
            sizes[name] = violation_size(quantity, side['value'], side.get('limit'))
            if sizes[name] is None:
                found.add('NOT_EVALUATED')
                reasons.append('{}: limit definition missing or invalid'.format(label))
    result = {'classification_version': CLASSIFICATION_VERSION, 'indicators': [], 'reasons': reasons,
              'delta': None, 'reference_violation': sizes.get('reference'), 'scenario_violation': sizes.get('scenario'),
              'identity': {field: scenario.get(field) for field in COMPARISON_IDENTITY}, 'limit': scenario.get('limit')}
    for status in ('FAILED', 'NOT_APPLICABLE', 'NOT_COMPARABLE', 'NOT_EVALUATED'):
        if status in found:
            return dict(result, status=status, code=CLASSIFICATION_CODES[status])
    tolerance = parameters[quantity]
    numeric = parameters['numeric']
    in_reference = sizes['reference'] > tolerance['limit'] + numeric
    in_scenario = sizes['scenario'] > tolerance['limit'] + numeric
    result['delta'] = float(scenario['value']) - float(reference['value'])
    change = sizes['scenario'] - sizes['reference']
    changed_edge = quantity == 'voltage' and in_reference and in_scenario and opposite_edges(
        float(reference['value']), float(scenario['value']), scenario['limit']['min'], scenario['limit']['max'])
    if in_scenario and (not in_reference or changed_edge):
        status = 'NEW'
    elif in_scenario:
        status = ('WORSENED' if change > tolerance['worsened'] + numeric else
                  'IMPROVED' if -change > tolerance['improved'] + numeric else 'PRE_EXISTING')
    elif in_reference:
        status = 'RESOLVED'
    else:
        status = 'OK'
        limit = scenario['limit']
        shrink = _reserve(quantity, float(reference['value']), limit) - _reserve(quantity, float(scenario['value']), limit)
        high = quantity != 'loading' or float(scenario['value']) >= parameters['margin_warning_loading']
        if shrink > tolerance['worsened'] + numeric and high:
            result['indicators'].append(INDICATOR_MARGIN_REDUCED)
    return dict(result, status=status, code=CLASSIFICATION_CODES[status])


STATE_NOT_RECORDED = 'not_recorded'

# Severity of the n-1 statuses for the worst status of an element; the codes stay those of the classification.
N1_SEVERITY = ('NEW', 'WORSENED', 'FAILED', 'NOT_EVALUATED', 'NOT_COMPARABLE', 'PRE_EXISTING', 'IMPROVED',
               'RESOLVED', 'NOT_APPLICABLE', 'OK')


def n1_limit(quantity, category, nominal_kv=None):
    """The limit definition of an element for the n-1 comparison."""
    if quantity == 'loading':
        return comparison_limit('loading', category)
    lower, upper = voltage_band(nominal_kv)
    return comparison_limit('voltage', minimum=lower, maximum=upper)


def _proves_within(quantity, bound, limit, parameters):
    """Whether a value inside the recording limits is certainly no violation of `limit`."""
    if bound is None or not isinstance(limit, dict):
        return False
    margin = parameters[quantity]['limit'] + parameters['numeric']
    if quantity == 'loading':
        return bound[0] <= limit['max'] + margin
    return bound[0] >= limit['min'] - margin and bound[1] <= limit['max'] + margin


def _recording_sides(recording):
    """Recording limits of REF and scenario; accept the shared-limit form as well."""
    recording = recording or {}
    if 'reference' in recording or 'scenario' in recording:
        return recording.get('reference') or {}, recording.get('scenario') or {}
    return recording, recording


STATE_MISSING = 'missing'
