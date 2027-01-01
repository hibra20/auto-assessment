"""Comparison of (n-1)' with n-1 for one planning case."""

from __future__ import annotations

from ..config import CLASSIFICATION_VERSION
from ..state import with_progress
from .operation import offline_at
from .classification import (
    CLASSIFICATION_CODES, COMPARISON_IDENTITY, N1_SEVERITY, STATE_FAILED, STATE_MISSING, STATE_NOT_APPLICABLE,
    STATE_NOT_RECORDED, STATE_OK, _proves_within, _recording_sides, classification_parameters, classify_comparison,
    n1_limit, violation_size)
from .sweep_values import plain_values


def classify_n1(reference, scenario, parameters=None, recording=None):
    """classify_comparison() for n-1 results, where a side may hold no value because it lay inside the recording limits.

    A side with state STATE_NOT_RECORDED is no violation when the recording
    limit proves it (recording limit not above the assessment limit); then
    NEW, RESOLVED or OK follow without a delta. When the recording limit does
    not prove it, the result is NOT_EVALUATED: the value is unknown.
    """
    parameters = parameters or classification_parameters()
    reference, scenario = dict(reference or {}), dict(scenario or {})
    unrecorded = [side for side in (reference, scenario) if side.get('state') == STATE_NOT_RECORDED]
    if not unrecorded:
        return classify_comparison(reference, scenario, parameters)
    quantity, limit = scenario.get('quantity'), scenario.get('limit')
    base = {'classification_version': CLASSIFICATION_VERSION, 'indicators': [], 'delta': None,
            'identity': {field: scenario.get(field) for field in COMPARISON_IDENTITY}, 'limit': limit,
            'reference_violation': None, 'scenario_violation': None}
    probe = [dict(side, state=STATE_OK, value=0.0 if quantity == 'loading' else 1.0) if side.get('state') == STATE_NOT_RECORDED
             else side for side in (reference, scenario)]
    checked = classify_comparison(probe[0], probe[1], parameters)
    if checked['status'] in ('FAILED', 'NOT_APPLICABLE', 'NOT_COMPARABLE'):
        return checked
    limits = _recording_sides(recording)
    if any(side.get('state') == STATE_NOT_RECORDED and
           not _proves_within(quantity, bounds.get(quantity), limit, parameters)
           for side, bounds in zip((reference, scenario), limits)):
        return dict(base, status='NOT_EVALUATED', code=CLASSIFICATION_CODES['NOT_EVALUATED'],
                    reasons=['inside the recording limits of the contingency analysis, which do not prove the value '
                             'within the assessment limit'])
    sizes = []
    for side in (reference, scenario):
        if side.get('state') == STATE_NOT_RECORDED:
            sizes.append(0.0)
        else:
            size = violation_size(quantity, side.get('value'), side.get('limit'))
            if size is None:
                return dict(base, status='NOT_EVALUATED', code=CLASSIFICATION_CODES['NOT_EVALUATED'],
                            reasons=['no valid value ({!r})'.format(side.get('value'))])
            sizes.append(size)
    threshold = parameters[quantity]['limit'] + parameters['numeric']
    in_reference, in_scenario = sizes[0] > threshold, sizes[1] > threshold
    status = 'NEW' if in_scenario and not in_reference else 'RESOLVED' if in_reference and not in_scenario else (
        'PRE_EXISTING' if in_scenario else 'OK')
    return dict(base, status=status, code=CLASSIFICATION_CODES[status], reference_violation=sizes[0],
                scenario_violation=sizes[1], reasons=['a value inside the recording limits has no exact delta'])


NO_SCENARIO_ROW = 'contingency without a result row in the scenario'
NO_REFERENCE_ROW = 'contingency without a result row in the n-1 reference'
NO_ROW = "contingency without a result row in n-1 and (n-1)'"
NO_REFERENCE_CALCULATED = "no n-1 result for a critical (n-1)' case"
SWITCHED_OFF = "the contingency's equipment is switched off by the scenario's planned outages"
STUDY_TIME_MISSING = 'the study time was not calculated'


def unmatched_contingencies(in_reference, in_scenario, defined=(), gone=((), ()), wanted=None, screened=False):
    """{contingency: (status, cause)} of one study time for the contingencies without a result row on both sides.

    The one place that decides what a missing row means, for the comparison and for the statistics.
    `in_reference`/`in_scenario` have a row in n-1 and in (n-1)', `defined` were to be calculated, `gone` are the
    contingencies not in operation then in n-1 and in (n-1)' (n1_not_in_operation).

    NOT_APPLICABLE: the planned outages of the case switch the equipment off. A contingency not in operation on either
    side is not listed: there is nothing to compare. FAILED: the row is missing for no known reason. In a screened
    result (`screened`) a contingency without any row was not selected and is not listed. `wanted` are
    the contingencies n-1 was calculated for when it was calculated only where (n-1)' is critical (n1_targets): one of
    them without its n-1 is NOT_EVALUATED, and (None, '') stands for a contingency whose n-1 was not needed.
    """
    gone_reference, gone_scenario = gone
    found = {}
    for contingency in in_reference - in_scenario:
        found[contingency] = ('NOT_APPLICABLE', SWITCHED_OFF) if contingency in gone_scenario else ('FAILED', NO_SCENARIO_ROW)
    for contingency in in_scenario - in_reference:
        found[contingency] = (('FAILED', NO_REFERENCE_ROW) if wanted is None else
                              ('NOT_EVALUATED', NO_REFERENCE_CALCULATED) if contingency in wanted else (None, ''))
    for contingency in (() if screened and wanted is None else set(defined if wanted is None else wanted)):
        if contingency in in_reference or contingency in in_scenario:
            continue
        if contingency not in gone_scenario:
            found[contingency] = 'FAILED', NO_ROW
        elif contingency not in gone_reference:
            found[contingency] = 'NOT_APPLICABLE', SWITCHED_OFF
    return found


def not_in_operation_at(gone, moment, switched_off=(), contingency_elements=None):
    """The `gone` of unmatched_contingencies() at `moment`, from {'reference' and 'scenario': {study time: contingencies}}.

    Without that information the equipment in `switched_off` counts as switched off in (n-1)' at every time.
    """
    if gone is None:
        return (), {contingency for contingency, elements in (contingency_elements or {}).items()
                    if not switched_off.isdisjoint(elements)}
    return gone['reference'].get(moment) or (), gone['scenario'].get(moment) or ()


def _n1_side(values, moment, contingency, element, quantity, limit, applicable=True, unreadable=(), row=False):
    """One side of one cell. With `row` the contingency has a result row and converged, so an element without a
    value there was not recorded: PowerFactory only records values outside the recording limits."""
    identity = {
        'time': moment,
        'contingency': contingency,
        'element': element,
        'quantity': quantity,
        'phase': 'post-fault',
    }
    if not applicable:
        return dict(identity, state=STATE_NOT_APPLICABLE, limit=limit,
                    reason='the planned outages of the case already switch off its equipment')
    key = (contingency, element, quantity)
    if key in unreadable:
        return dict(identity, state=STATE_MISSING, limit=limit, reason=NOT_READABLE)
    if key not in values and not row:
        return dict(identity, state=STATE_FAILED, limit=limit, reason='no result row for this contingency')
    if values.get(key) is None:
        return dict(identity, state=STATE_NOT_RECORDED, limit=limit)
    return dict(identity, state=STATE_OK, value=values[key], limit=limit)


# Why an (n-1)' cell has no value while its n-1 cell has one.
NO_SCENARIO_VALUE = "no value in (n-1)': the element is switched off or cut off, or the cell is not readable"
NOT_READABLE = 'result cell not readable'
NOT_CONVERGED = 'the load flow of the contingency did not converge'
CUT_OFF_REASON = "a value in n-1 but none in (n-1)': switched off or cut off by the case's planned outages"


def missing_value_cause(in_reference, in_scenario, scenario_only):
    """Why a cell has no value: its contingency did not converge in n-1 or (n-1)' (`in_reference`, `in_scenario`), else
    `scenario_only` says whether only (n-1)' lacks the value."""
    if in_reference or in_scenario:
        return NOT_CONVERGED + ('' if in_reference and in_scenario else " in (n-1)'" if in_scenario else ' in n-1')
    return CUT_OFF_REASON if scenario_only else NOT_READABLE


def compare_n1(reference, scenario, switched_off=(), contingency_elements=None, parameters=None, defined=(), gone=None,
               targets=None, screened=False, off_at=None):
    """Classify (n-1)' against n-1 for every study time of the reference, contingency, element and quantity.

    Cells of both sides count, also those of an element or a contingency only one side has.
    unmatched_contingencies() decides about a contingency without a row on both sides, with
    `defined`, `gone` ({'reference'/'scenario': {study time: contingencies not in operation}}), `targets` ({study
    time: contingencies n-1 was calculated for}) and `screened`. Without `gone` a contingency whose equipment
    (`contingency_elements`) lies in `switched_off`, the components of the case's planned outages, is not in
    operation in (n-1)'. Elements the case switches off are left out: those in `switched_off` always, those in
    `off_at` = {study time: elements} at that time (switched_off_by_case). Returns the per-element worst result and counts.
    """
    parameters = parameters or classification_parameters()
    switched_off = set(switched_off)
    contingency_elements = contingency_elements or {}
    elements = {}
    counts = {}
    not_applicable = set()
    not_in_operation = 0
    recording = {'reference': reference.get('recording_limits'), 'scenario': scenario.get('recording_limits')}
    # Most cells lie inside the recording limits on both sides. Their outcome depends only on quantity and limit,
    # so it is classified once and reused.
    unrecorded = {}
    limits = {}    # one definition per kind (quantity, category, voltage level); it is only read
    names = dict(scenario.get('elements') or {}, **reference['elements'])
    contingency_names = dict(scenario.get('contingencies') or {}, **reference['contingencies'])
    categories = dict(scenario.get('categories') or {}, **reference['categories'])
    nominal_kv = dict(scenario.get('nominal_kv') or {}, **reference['nominal_kv'])
    monitored = [(element, 'voltage' if categories.get(element) == 'voltage' else 'loading')
                 for element in names if element not in switched_off]
    # The first contingency without a row to compare, by status: it concerns every monitored element.
    everywhere = {}
    for moment, ref_values in with_progress(sorted(reference['times'].items()), "comparing (n-1)' with n-1"):
        case_values = plain_values(scenario['times'].get(moment))
        ref_values = case_values if scenario is reference else plain_values(ref_values)
        ref_absent = reference.get('absent', {}).get(moment) or set()
        case_absent = scenario.get('absent', {}).get(moment) or set()
        present = scenario.get('present', {}).get(moment)
        if present is None:
            present = {key[0] for key in (case_values or {})}
        ref_present = reference.get('present', {}).get(moment)
        if ref_present is None:
            ref_present = {key[0] for key in ref_values} | {key[0] for key in ref_absent}
        unmatched = {} if case_values is None else unmatched_contingencies(
            set(ref_present), set(present), defined, not_in_operation_at(gone, moment, switched_off, contingency_elements),
            None if targets is None else targets.get(moment) or (), screened)
        off_now = (off_at or {}).get(moment) or ()
        ref_failed, case_failed = ((side.get('nonconverged') or {}).get(moment) or () for side in (reference, scenario))
        cells = set(ref_values) | set(ref_absent)
        # What only (n-1)' has: elements without a value in n-1, and the unreadable cells of what n-1 was not needed for.
        more = [key for found in (case_values or {}, case_absent) for key in found if key not in cells]
        cells.update(key for key in more
                     if key[0] not in unmatched or (key in case_absent and unmatched[key[0]][0] is None))
        for contingency, (status, cause) in sorted(unmatched.items()):
            if status is None or contingency in ref_present:
                continue
            counts[status] = counts.get(status, 0) + len(monitored)
            if status == 'NOT_APPLICABLE':
                not_applicable.add(contingency_names.get(contingency, contingency))
            everywhere.setdefault(status, (moment, contingency, cause))
        for (contingency, element, quantity) in sorted(cells):
            if element in switched_off:
                continue
            if element in off_now:
                not_in_operation += 1
                continue
            left_out = contingency in unmatched and unmatched[contingency][0] is None
            if ((contingency, element, quantity) in ref_absent or left_out) and offline_at(element, moment):
                # Not in operation at this time in the base network (expansion or switching stage): no finding.
                not_in_operation += 1
                continue
            category = categories.get(element, 'line')
            key = (contingency, element, quantity)
            alike = (quantity, category, nominal_kv.get(element))  # these fix the limit
            limit = limits.get(alike)
            if limit is None:
                limit = limits[alike] = n1_limit(quantity, category, nominal_kv.get(element))
            empty = (case_values is not None and key in ref_values and ref_values[key] is None
                     and key in case_values and case_values[key] is None and contingency in present
                     and key not in ref_absent and key not in case_absent)
            ref_side = case_side = None
            if empty and alike in unrecorded:
                outcome = unrecorded[alike]
                counts[outcome['status']] = counts.get(outcome['status'], 0) + 1
                entry = elements.setdefault((element, quantity), {'element': element, 'quantity': quantity,
                                                                  'name': names.get(element, element),
                                                                  'category': category, 'worst': None})
                if outcome['status'] in N1_OPEN_STATUSES:
                    entry['open'] = True
                worst = entry['worst']
                if worst is None or N1_SEVERITY.index(outcome['status']) < N1_SEVERITY.index(worst['status']):
                    entry['worst'] = dict(outcome, contingency_name=contingency_names.get(
                        contingency, contingency), reference_value=None, scenario_value=None,
                        identity=dict(outcome['identity'], time=moment, contingency=contingency, element=element))
                continue
            ref_side = _n1_side(ref_values, moment, contingency, element, quantity, limit, unreadable=ref_absent,
                                row=contingency in ref_present or left_out)
            if case_values is None:
                case_side = dict(ref_side, state=STATE_FAILED, reason=STUDY_TIME_MISSING)
            else:
                applicable = unmatched.get(contingency, ('', ''))[0] != 'NOT_APPLICABLE'
                case_side = _n1_side(case_values, moment, contingency, element, quantity, limit, applicable, case_absent,
                                     contingency in present)
                cause = missing_value_cause(contingency in ref_failed, contingency in case_failed,
                                            ref_side['state'] != STATE_MISSING)
                for one in (ref_side, case_side):
                    if one['state'] == STATE_MISSING:
                        one['reason'] = cause
            outcome = classify_n1(ref_side, case_side, parameters, recording)
            if empty:
                unrecorded[alike] = outcome
            counts[outcome['status']] = counts.get(outcome['status'], 0) + 1
            if outcome['status'] == 'NOT_APPLICABLE':
                not_applicable.add(contingency_names.get(contingency, contingency))
            entry = elements.setdefault((element, quantity), {'element': element, 'quantity': quantity,
                                                              'name': names.get(element, element),
                                                              'category': category, 'worst': None})
            worst = entry['worst']
            if worst is None or N1_SEVERITY.index(outcome['status']) < N1_SEVERITY.index(worst['status']) or (
                    outcome['status'] == worst['status'] and (outcome['delta'] or 0.0) > (worst['delta'] or 0.0)):
                entry['worst'] = dict(outcome, contingency_name=contingency_names.get(contingency, contingency),
                                      reference_value=ref_side.get('value'), scenario_value=case_side.get('value'))
            # A failed contingency ranks above an existing violation: kept apart, so that it hides none.
            if outcome['status'] in N1_OPEN_STATUSES:
                entry['open'] = True
            elif outcome['status'] in N1_FINDING_STATUSES:
                found = dict(outcome, contingency_name=contingency_names.get(contingency, contingency),
                             reference_value=ref_side.get('value'), scenario_value=case_side.get('value'))
                if 'finding' not in entry or _n1_finding_order(found) < _n1_finding_order(entry['finding']):
                    entry['finding'] = found
    for status, (moment, contingency, cause) in everywhere.items():
        for element, quantity in monitored:
            _mark_unmatched(elements, status, moment, contingency, cause, element, quantity,
                            names, contingency_names, categories, nominal_kv)
    return {'elements': elements, 'counts': counts, 'not_applicable': sorted(not_applicable, key=str.casefold),
            'not_in_operation': not_in_operation}


def _mark_unmatched(elements, status, moment, contingency, cause, element, quantity, names, contingency_names, categories,
                    nominal_kv):
    """Enter a contingency without a row to compare at one monitored element: its result is open, and its worst
    status is at least this one."""
    category = categories.get(element, 'line')
    entry = elements.setdefault((element, quantity), {'element': element, 'quantity': quantity, 'name': names[element],
                                                      'category': category, 'worst': None})
    if status in N1_OPEN_STATUSES:
        entry['open'] = True
    if entry['worst'] is None or N1_SEVERITY.index(status) < N1_SEVERITY.index(entry['worst']['status']):
        identity = {'time': moment, 'contingency': contingency, 'element': element, 'quantity': quantity,
                    'phase': 'post-fault'}
        entry['worst'] = {
            'classification_version': CLASSIFICATION_VERSION, 'status': status, 'code': CLASSIFICATION_CODES[status],
            'indicators': [], 'reasons': [cause], 'delta': None, 'reference_violation': None, 'scenario_violation': None,
            'identity': identity, 'limit': n1_limit(quantity, category, nominal_kv.get(element)),
            'contingency_name': contingency_names.get(contingency, contingency), 'reference_value': None,
            'scenario_value': None}


# Statuses of an element that is beyond its limit on one side, and statuses that say nothing about it.
N1_FINDING_STATUSES = ('NEW', 'WORSENED', 'PRE_EXISTING', 'IMPROVED', 'RESOLVED')
N1_OPEN_STATUSES = ('FAILED', 'NOT_EVALUATED', 'NOT_COMPARABLE')


def _n1_finding_order(finding):
    """Sort key of n-1 violations: status, then the size of the violation, then the change."""
    size = finding.get('scenario_violation') or finding.get('reference_violation') or 0.0
    return N1_SEVERITY.index(finding['status']), -size, -(finding.get('delta') or 0.0)


def n1_summary(comparison):
    """'NEW 2, WORSENED 1, OK 140' style text of the classification counts, most severe first."""
    counts = comparison['counts']
    return ', '.join('{} {}'.format(status, counts[status]) for status in N1_SEVERITY if counts.get(status)) or 'nothing compared'
