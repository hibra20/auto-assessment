"""Case summary and the n-1 tables."""

from __future__ import annotations

import string
from datetime import datetime

from ..config import (
    ASSESSMENT_NOT_EVALUATED, ASSESSMENT_NO_DATA, ASSESSMENT_SKIPPED, LOADING_CATEGORIES, N1_EXCEEDED, N1_METHOD_FULL,
    N1_METHOD_NAMES, N1_PRIME, N1_PRIME_ALONE, N1_REFERENCE, PLAN_READY, REFERENCE_ID)
from ..contract import TABLES
from ..values import _result_name, delta_text, hours_text, loading_text, percent_text
from ..settings import change_tolerance
from ..core.series import time_step_counts, time_steps_gap_text, unusable_text
from ..core.comparison_n1 import N1_FINDING_STATUSES, _n1_finding_order
from ..core.cases import CASE_N0_SKIPPED, CONVERGED, find_reference, is_critical
from ..core.compare import (
    STATUS_DEENERGIZED, STATUS_EXCEEDED, STATUS_IMPROVED, STATUS_NEW, STATUS_NOT_COMPARABLE, STATUS_OUT_OF_SERVICE,
    STATUS_PREEXISTING, STATUS_RESOLVED, STATUS_WORSENED, paired)
from ..core.judgement import judged, limit_status, verdict_violation
from ..n1.describe import N1_ONLY_TEXT
from .texts import (
    CATEGORY_TYPES, _names, _time_text, change_amount_text, criterion_limit_text, criterion_value_text,
    planning_results, status_text, status_violation)


def _status_counts_text(statuses):
    """'2 new · 1 pre-existing' from the element statuses of one category; 'none' without a finding."""
    groups = (('new', (STATUS_NEW,)), ('exceeded', (STATUS_EXCEEDED,)), ('worsened', (STATUS_WORSENED,)),
              ('pre-existing', (STATUS_PREEXISTING,)), ('improved', (STATUS_IMPROVED,)),
              ('resolved', (STATUS_RESOLVED,)), ('not comparable', (STATUS_NOT_COMPARABLE,)),
              ('switched off', (STATUS_OUT_OF_SERVICE,)),
              ('de-energised', (STATUS_DEENERGIZED,)))
    parts = ['{} {}'.format(sum(1 for status in statuses if status in members), label)
             for label, members in groups if any(status in members for status in statuses)]
    return ' \u00b7 '.join(parts) or 'none'


def _n1_counts(entry):
    """({status: elements}, elements with a result that could not be assessed) of one evaluated n-1 entry."""
    counts, open_elements = dict.fromkeys(N1_FINDING_STATUSES, 0), 0
    for item in entry['comparison']['elements'].values():
        if 'finding' in item:
            counts[item['finding']['status']] += 1
        open_elements += bool(item.get('open'))
    return counts, open_elements


def _n1_hint(entry, requested):
    """(one line for the case summary, row colour): what n-1 found, so that the n-0 verdict does not stand alone."""
    if not entry:
        return ('n-1: NOT EVALUATED', 2) if requested else ('n-1: not assessed', 0)
    if entry.get('dc_series'):
        return 'n-1: estimated (DC) only, see the HTML report', 2
    if entry.get('status') != 'EVALUATED':
        return 'n-1: NOT EVALUATED', 2
    counts, open_elements = _n1_counts(entry)
    if entry['kind'] == N1_PRIME:
        parts = ['{} {}'.format(counts[status], status_text(status).lower())
                 for status in N1_FINDING_STATUSES if counts[status]]
    else:
        parts = ['{} exceeded'.format(counts['PRE_EXISTING'])] if counts['PRE_EXISTING'] else []
    if open_elements:
        parts.append('{} not assessable'.format(open_elements))
    if entry.get('incomplete'):
        parts.append('incomplete, PowerFactory failed at study times' if entry.get('uncalculated') else
                     'incomplete, screened for a higher or unknown limit')
    colour = 1 if counts['NEW'] or counts['WORSENED'] else 2 if parts else 0
    label = {N1_PRIME: 'n-1', N1_PRIME_ALONE: "(n-1)' without n-1"}.get(entry['kind'], 'n-1 reference only')
    return '{}: {}'.format(label, ', '.join(parts) or 'no violation found'), colour


def _n1_value_texts(finding, quantity):
    """(criterion, limit text, value texts of n-1 and (n-1)') of one n-1 violation."""
    values = [finding.get('reference_value'), finding.get('scenario_value')]
    limit = finding.get('limit') or {}
    if quantity == 'loading':
        criterion, limit_text = 'loading', criterion_limit_text('loading', limit.get('max'))
        form = 'loading'
    else:
        lower, upper = limit.get('min'), limit.get('max')
        known = [value for value in (values[1], values[0]) if value is not None]
        criterion = 'voltage'
        if known and lower is not None and known[0] < lower:
            criterion = 'voltage low'
        elif known and upper is not None and known[0] > upper:
            criterion = 'voltage high'
        limit_text = '-' if lower is None or upper is None else '{:.3f} - {:.3f} p.u.'.format(lower, upper)
        form = 'voltage_low'
    texts = ['inside recording limits' if value is None else criterion_value_text(form, value) for value in values]
    return criterion, limit_text, texts


# Cell states of the study-time page, the worst one last: every contingency calculated in AC, only the screened
# selection, or at least one contingency without a usable result.
N1_HOUR_STATES = ('all', 'part', 'open')


def _n1_hour_rows(order, case_name, entry):
    """One row per level and day with a column per clock hour; several study times in one hour share its cell."""
    days = {}
    for level, moment, count, state in entry.get('hours') or ():
        when = datetime.fromtimestamp(moment)
        cells = days.setdefault((when.date(), level != N1_REFERENCE), {})
        if when.hour in cells:  # the lowest count and the worst state, so that the cell promises nothing
            other_count, other_state = cells[when.hour]
            count, state = min(count, other_count), max(state, other_state, key=N1_HOUR_STATES.index)
        cells[when.hour] = (count, state)
    defined = entry.get('defined_count')
    rows = []
    for row_order, (day, prime) in enumerate(sorted(days), 1):
        row = {'case_order': order, 'row_order': row_order, 'case_name': case_name,
               'day_text': day.strftime('%Y-%m-%d'), 'level_text': N1_PRIME if prime else N1_REFERENCE,
               'defined_text': '-' if defined is None else str(defined)}
        for hour, letter in enumerate(string.ascii_lowercase[:24]):
            count, state = days[(day, prime)].get(hour, ('', ''))
            row['hour_' + letter], row['state_' + letter] = str(count), state
        rows.append(row)
    return rows


# What was observed at an element after the contingencies; OK and NOT_APPLICABLE say nothing about it.
_OBSERVED = ('NEW', 'WORSENED', 'PRE_EXISTING', 'IMPROVED', 'RESOLVED', 'FAILED', 'NOT_EVALUATED', 'NOT_COMPARABLE')


def _element_findings(statistics):
    """{(element, quantity): every observed status and the worst single findings}, from the complete statistics.

    The status of an element is its most severe one (N1_SEVERITY: new before worsened); what this hides stays here.
    """
    found = {}

    def record(element, criterion):
        quantity = 'loading' if criterion == 'loading' else 'voltage'
        return found.setdefault((element, quantity), {'counts': {}, 'worst': None, 'new': None, 'worsened': None,
                                                      'increase': None, 'contingencies': set(), 'times': set()})
    for element, counts in statistics.get('element_status', {}).items():
        for (criterion, status), count in counts.items():
            totals = record(element, criterion)['counts']
            totals[status] = totals.get(status, 0) + count
    for event in statistics.get('events_top', ()):
        entry = record(event['element'], event['criterion'])
        entry['contingencies'].add(event['contingency'])
        entry['times'].add(event['time'])
        size = event['violation'] if event['violation'] is not None else float('-inf')
        for name in ('worst',) + (('new',) if event['status'] == 'NEW' else
                                  ('worsened',) if event['status'] == 'WORSENED' else ()):
            if entry[name] is None or size > entry[name][0]:
                entry[name] = size, event
        change = event['change']
        if change is not None and change > 0 and (entry['increase'] is None or change > entry['increase'][0]):
            entry['increase'] = change, event
    return found


def _finding_text(entry, name, meta, amount=None):
    """'125.0 % · time · contingency' of one of the worst findings, `amount(event)` in place of the value; '-' without."""
    if entry is None or entry[name] is None:
        return '-'
    event = entry[name][1]
    value = amount(event) if amount else criterion_value_text(event['criterion'], event['scenario_value'])
    contingency = meta['contingencies'].get(event['contingency'], event['contingency'])
    return ' \u00b7 '.join((value, _time_text(event['time']), str(contingency)))


def _increase_fields(entry, meta, prime):
    """The finding with the largest deterioration at one study time, for sorting and showing it with its own values."""
    names = ('increase_time', 'increase_contingency', 'increase_case_text', 'increase_reference_text',
             'increase_change_text')
    if not prime or entry is None or entry['increase'] is None:
        return dict(dict.fromkeys(names, '-'), increase=None)
    size, event = entry['increase']
    criterion, values = event['criterion'], (event['reference_value'], event['scenario_value'])
    change = '-' if None in values else ('{:+.1f} pp' if criterion == 'loading' else '{:+.3f} p.u.').format(
        values[1] - values[0])
    return dict(zip(names, (_time_text(event['time']),
                            str(meta['contingencies'].get(event['contingency'], event['contingency'])),
                            criterion_value_text(criterion, values[1]),
                            '-' if values[0] is None else criterion_value_text(criterion, values[0]), change)),
                increase=size)


def _observed(entry, meta, prime):
    """The five cells of an element row that say what else was observed; without (n-1)' against n-1 only what exceeds."""
    counts = entry['counts'] if entry else {}
    if not prime:
        exceeded = counts.get('PRE_EXISTING', 0)
        return {'observed_text': '{} {}'.format(N1_EXCEEDED, exceeded) if exceeded else '-',
                'worst_text': _finding_text(entry, 'worst', meta), 'worst_new_text': '-', 'worst_worsened_text': '-',
                'increase_text': '-'}
    return {
        'observed_text': ' \u00b7 '.join('{} {}'.format(status_text(status), counts[status])
                                         for status in _OBSERVED if counts.get(status)) or '-',
        'worst_text': _finding_text(entry, 'worst', meta),
        'worst_new_text': _finding_text(entry, 'new', meta),
        'worst_worsened_text': _finding_text(entry, 'worsened', meta),
        'increase_text': _finding_text(entry, 'increase', meta,
                                       lambda event: change_amount_text(event['criterion'], event['change'])),
    }


def _n1_tables(payload, results):
    """ScriptedNminusSummary (per case with n-1), ScriptedNminusElement (every violating element) and ScriptedNminusHours."""
    for order, case in planning_results(results):
        entry = case.get('n1')
        if not entry:
            continue
        row = {'case_order': order, 'case_name': case['name'], 'level_text': '-', 'violation': 2,
               'new_count': '-', 'worsened_count': '-', 'preexisting_count': '-', 'improved_count': '-',
               'resolved_count': '-', 'open_count': '-', 'any_new_count': '-', 'any_worsened_count': '-'}
        payload['ScriptedNminusSummary'].append(row)
        if entry.get('status') != 'EVALUATED':
            row['basis_text'] = 'NOT EVALUATED: {}'.format(entry.get('reason') or 'no result')
            continue
        counts, open_elements = _n1_counts(entry)
        prime = entry['kind'] == N1_PRIME
        alone = entry['kind'] == N1_PRIME_ALONE
        method = entry.get('method')
        row.update(
            level_text="(n-1)' against n-1" if prime else "(n-1)' without n-1" if alone else 'n-1 reference only',
            preexisting_count='-' if alone else str(counts['PRE_EXISTING']), open_count=str(open_elements),
            basis_text='{} contingencies, {} study time(s){}'.format(
                entry['contingencies'], entry['times'],
                '' if method in (None, N1_METHOD_FULL) else ', screened ({})'.format(N1_METHOD_NAMES.get(method, method)))
            + ('; ' + N1_ONLY_TEXT if entry.get('only_critical') else '')
            + ('; {} element(s) exceeded, not compared with n-1'.format(counts['PRE_EXISTING']) if alone else '')
            + ('; INCOMPLETE: ' + entry['incomplete'] if entry.get('incomplete') else ''),
            violation=1 if counts['NEW'] or counts['WORSENED'] else 2 if open_elements or counts['PRE_EXISTING']
            or entry.get('incomplete') else 0)
        if prime:       # without (n-1)' there is nothing a case could have changed
            row.update(new_count=str(counts['NEW']), worsened_count=str(counts['WORSENED']),
                       improved_count=str(counts['IMPROVED']), resolved_count=str(counts['RESOLVED']))
            statistics = entry.get('statistics')
            if statistics:
                row.update(any_new_count=str(sum(statistics['new_elements'].values())),
                           any_worsened_count=str(sum(statistics['worsened_elements'].values())))
        payload['ScriptedNminusHours'].extend(_n1_hour_rows(order, case['name'], entry))
        found = [item for item in entry['comparison']['elements'].values() if 'finding' in item]
        found.sort(key=lambda item: (_n1_finding_order(item['finding']), str(item['name']).casefold(), item['quantity']))
        observed = _element_findings(entry['statistics']) if entry.get('statistics') else {}
        meta = _names(entry) if entry.get('statistics') else {'contingencies': {}}
        for row_order, item in enumerate(found, 1):
            finding = item['finding']
            criterion, limit_text, texts = _n1_value_texts(finding, item['quantity'])
            values = finding.get('reference_value'), finding.get('scenario_value')
            change = '-'
            if prime and finding.get('delta') is not None and None not in values:
                difference = values[1] - values[0]
                change = ('{:+.1f} pp' if item['quantity'] == 'loading' else '{:+.3f} p.u.').format(difference)
            occurred = observed.get((item.get('element'), item['quantity']))
            payload['ScriptedNminusElement'].append({
                'critical_contingencies': len(occurred['contingencies']) if occurred else 0,
                'critical_times': len(occurred['times']) if occurred else 0,
                'case_order': order, 'row_order': row_order, 'case_name': case['name'], 'element_name': item['name'],
                'element_path': finding['identity']['element'],
                'element_type': CATEGORY_TYPES.get(item.get('category'), 'Element'), 'criterion': criterion,
                'status': status_text(finding['status']) if prime else N1_EXCEEDED,
                'contingency_name': finding['contingency_name'],
                'time_label': _time_text(finding['identity']['time']),
                'reference_text': '-' if alone else texts[0], 'case_text': texts[1] if prime or alone else '-',
                'limit_text': limit_text, 'change_text': change,
                'violation': status_violation(finding['status']),
                # unrounded: how far the value shown in the row lies beyond its limit
                'excess': finding.get('scenario_violation' if prime or alone else 'reference_violation') or 0.0,
                **_increase_fields(occurred, meta, prime), **_observed(occurred, meta, prime)})


def _summary_row(case_order, case_id, case_name, assessment, reason=''):
    row = {field: '' for field, _ in dict(TABLES)['ScriptedCaseSummary']}
    row.update(case_order=case_order, case_id=case_id, case_name=case_name, assessment=assessment,
               assessment_reason=reason, violation=verdict_violation(assessment))
    return row


def _voltage_range_text(low, high):
    return '-' if low is None or high is None else '{:.3f} - {:.3f} p.u.'.format(low, high)


def _case_summary(payload, results, request):
    """ScriptedCaseSummary: REF first, then every planning case in its order, also those not calculated."""
    table = payload['ScriptedCaseSummary']
    reference = find_reference(results)
    if reference is not None:
        loading = [(item, stats) for category in LOADING_CATEGORIES for item, stats in reference['by_category'][category]
                   if stats.get('max') is not None]
        top = max(loading, key=lambda entry: (entry[1]['max'], entry[0]['element_name']), default=None)
        voltages = [stats for _, stats in reference['by_category']['voltage']]
        row = _summary_row(0, REFERENCE_ID, _result_name(reference), 'BASELINE')
        row.update(
            max_loading_text=loading_text(top[1]['max']) if top else '-',
            max_loading_element=top[0]['element_name'] if top else '-',
            max_loading_location=(top[0].get('location') or '-') if top else '-',
            max_loading_time=top[1].get('time_max') or '-' if top else '-',
            lines_text=_status_counts_text([STATUS_EXCEEDED for item, stats in reference['by_category']['line']
                                            if is_critical(item, stats)]),
            transformers_text=_status_counts_text([STATUS_EXCEEDED for item, stats in reference['by_category']['transformer']
                                                   if is_critical(item, stats)]),
            nodes_text=_status_counts_text([STATUS_EXCEEDED for item, stats in reference['by_category']['voltage']
                                            if is_critical(item, stats)]),
            voltage_range_text=_voltage_range_text(
                min((stats['min'] for stats in voltages if stats.get('min') is not None), default=None),
                max((stats['max'] for stats in voltages if stats.get('max') is not None), default=None)),
            coverage_text=time_steps_gap_text(time_step_counts(reference)) or 'whole period')
        table.append(row)
    by_id = {result['id']: result for result in results}
    n1_requested = any(name in (N1_REFERENCE, N1_PRIME) for name in request.get('assessments') or ())

    def with_n1(row, result):
        row['nminus_text'], colour = _n1_hint(result.get('n1') if result else None, n1_requested)
        if colour and row['violation'] != 1:
            row['violation'] = colour
        table.append(row)

    for case_order, plan in enumerate(request.get('cases') or (), 1):
        result = by_id.get(plan['id'])
        if plan['status'] != PLAN_READY or result is None:
            with_n1(_summary_row(case_order, plan['id'], plan['name'],
                                 ASSESSMENT_NOT_EVALUATED, plan.get('reason') or ''), result)
            continue
        if result['status'] != CONVERGED:
            with_n1(_summary_row(case_order, plan['id'], plan['name'],
                                 ASSESSMENT_SKIPPED if result['status'] == CASE_N0_SKIPPED else ASSESSMENT_NOT_EVALUATED,
                                 result.get('message') or ''), result)
            continue
        verdict = judged(results, result)
        if verdict is None:
            with_n1(_summary_row(case_order, plan['id'], plan['name'], ASSESSMENT_NO_DATA,
                                 unusable_text(result.get('assessment') or {})
                                 or 'No result rows fall inside the outage windows of this case.'), result)
            continue
        row = _summary_row(case_order, plan['id'], plan['name'], verdict['assessment'],
                           verdict.get('unusable') or '')
        listed = result.get('change_statuses') or {}
        counts = {category: _status_counts_text(
                      listed[category] if category in listed else
                      [limit_status(record) for record in paired(results, category, result, True)])
                  for category in ('line', 'transformer', 'voltage')}
        row.update(
            max_loading_text=loading_text(verdict['max_loading']),
            max_loading_element=verdict['max_loading_element'] or '-',
            max_loading_location=verdict.get('max_loading_location') or '-',
            max_loading_time=verdict['max_loading_time'] or '-',
            # An increase within the change tolerance is no increase: '-' instead of '+0.0 pp' on some element.
            **(dict(coincident_delta_text=delta_text(verdict['delta']),
                    coincident_delta_element=verdict['delta_element'] or '-',
                    coincident_delta_time=verdict['delta_time'] or '-')
               if verdict['delta'] is not None and verdict['delta'] > change_tolerance('line') else
               dict(coincident_delta_text='-', coincident_delta_element='', coincident_delta_time='')),
            maxima_difference_text=delta_text(verdict['maxima_difference']),
            lines_text=counts['line'], transformers_text=counts['transformer'], nodes_text=counts['voltage'],
            violation_hours_text=hours_text(verdict['caused_hours'] or 0.0),
            voltage_range_text=_voltage_range_text(verdict['min_voltage'], verdict['max_voltage']),
            coverage_text=percent_text(verdict['coverage']) if verdict['coverage'] is not None else 'whole axis')
        with_n1(row, result)
