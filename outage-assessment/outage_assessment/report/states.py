"""Outage states and violation durations: what is switched off at the same time, and what is beyond a limit then.

What happens during a state is listed with it; that the outages of the state cause it is not claimed.
"""

from __future__ import annotations

from ..config import N1_METHOD_FULL, N1_METHOD_NAMES, N1_PRIME_ALONE
from ..values import hours_text, loading_text, percent_text, voltage_text
from ..core.cases import CONVERGED, find_reference
from ..core.compare import STATUS_NEW, STATUS_WORSENED
from ..core.outage_states import outage_states
from ..core.series import MISSING, row_steps, unusable_rows, window_rows
from .texts import _count_text, _n1_cases, _names, _time_text, planning_results

NOT_CALCULATED, NONE = 'not calculated', 'none'


def _outage_tables(payload, results, request):
    """ScriptedOutageStates and ScriptedDurations: per case one row per state and one row of hours."""
    reference = find_reference(results)
    plans = {plan['id']: plan for plan in request.get('cases') or ()}
    contingency = {case['id']: entry for _order, case, entry in _n1_cases(results)}
    order = 0
    for case_order, case in planning_results(results):
        plan = plans.get(case['id'])
        if not plan or not plan.get('members'):
            continue
        hours = list(case.get('hours') or (reference or {}).get('hours') or ())
        if hours and not (case if case.get('hours') else reference).get('absolute', True):
            hours = []
        steps = row_steps(hours) if hours else []
        members = [(record, *plan['windows'].get(record['key'], (None, None))) for record in plan['members']]
        known = [moment for _record, begin, end in members for moment in (begin, end) if moment is not None]
        if not hours and not known:
            continue
        first = hours[0] * 3600.0 if hours else min(known)
        last = (hours[-1] + steps[-1]) * 3600.0 if hours else max(known)
        states = outage_states(members, first, last)
        n0 = case.get('assessment') or {}
        calculated = bool(hours) and case['status'] == CONVERGED and 'rows_beyond' in n0
        entry = contingency.get(case['id'])
        inside = set()
        for number, (begin, end, active) in enumerate(states, 1):
            rows = window_rows(hours, [(begin, end)]) if hours else []
            inside.update(rows)
            order += 1
            row = {'case_order': case_order, 'row_order': order, 'case_name': case['name'],
                   'state_text': 'State {}'.format(number), 'start_text': _time_text(begin),
                   'end_text': _time_text(end), 'duration_text': hours_text((end - begin) / 3600.0),
                   'outage_count_text': str(len(active)),
                   'outage_text': ', '.join(members[position][0]['name'] for position in active),
                   'equipment_text': ', '.join(members[position][0].get('equipment_name') or '-' for position in active),
                   'step_count_text': (str(len(rows)) if rows else '0, shorter than a time step') if hours else '-'}
            gaps, caused_n0, beyond = _n0_state(row, case, reference, rows, steps) if calculated else (
                [], False, False)
            if not calculated:
                row.update(violation_text=NOT_CALCULATED, caused_text=NOT_CALCULATED, elements_text=NOT_CALCULATED,
                           element_keys='')
                gaps = ["(n-0)' " + NOT_CALCULATED]
            _n0_figures(row, case, reference, rows if calculated else None)
            more, caused_after, beyond_after = _nminus_state(row, entry, begin, end)
            gaps += more
            row['element_keys'] = '\n'.join(dict.fromkeys(
                key for key in row['element_keys'].split('\n') + row.pop('nminus_keys', []) if key))
            caused = caused_n0 or caused_after
            row['quality_text'] = '; '.join(gaps) or 'complete'
            row['violation'] = 1 if caused else 2 if beyond or beyond_after or gaps else 0
            payload['ScriptedOutageStates'].append(row)
        payload['ScriptedDurations'].append(
            _durations(case_order, case, hours, steps, sorted(inside), n0 if calculated else None, entry))


def _n0_state(row, case, reference, rows, steps):
    """Fill the n-0 cells of a state; (gaps, something new or worsened, something beyond a limit)."""
    found = case['assessment']['rows_beyond']
    elements = {name: set().union(*[found[name].get(index, set()) for index in rows])
                for name in ('violated', 'new', 'worsened')}
    violated = sum(steps[index] for index in rows if index in found['violated'])
    row['violation_text'] = ('{}, {}'.format(_count_text(len(elements['violated']), 'element'), hours_text(violated))
                             if elements['violated'] else NONE)
    row['caused_text'] = _caused_text(elements['new'], elements['worsened'])
    names = {item['key']: item['element_name'] for items in case['by_category'].values() for item, _stats in items}
    row['elements_text'] = _elements_text(elements['violated'], elements['new'], elements['worsened'], names)
    row['element_keys'] = '\n'.join(sorted(elements['violated'] | elements['new'] | elements['worsened']))
    unusable = unusable_rows(case) | (unusable_rows(reference) if reference is not None else set())
    lost = len(unusable.intersection(rows))
    gaps = ['{} of {} time steps without a usable result'.format(lost, len(rows))] if lost else []
    return gaps, bool(elements['new'] or elements['worsened']), bool(elements['violated'])


# The extreme values of a state: (field, category of element, 'max' or 'min').
PEAKS = (('max_line_text', 'line', 'max'), ('max_transformer_text', 'transformer', 'max'),
         ('min_voltage_text', 'voltage', 'min'), ('max_voltage_text', 'voltage', 'max'))
NO_VALUE = 'no value recorded'


def _peak_texts(row, prefix, found):
    """`found` = [(category, value, element name)]; the extreme of each PEAKS field with its element."""
    for field, category, sense in PEAKS:
        values = [(value, name) for kind, value, name in found if kind == category]
        if not values:
            row[prefix + field] = NO_VALUE
            continue
        value, name = min(values, key=lambda item: (item[0] if sense == 'min' else -item[0], item[1].casefold()))
        row[prefix + field] = ('{} p.u. {}'.format(voltage_text(value), name) if category == 'voltage'
                               else '{} {}'.format(loading_text(value), name))


def _n0_figures(row, case, reference, rows):
    """The (n-0)' extremes, usable time steps and comparability of a state; `rows` None: (n-0)' not calculated."""
    if rows is None:
        row.update({field: NOT_CALCULATED for field, _category, _sense in PEAKS}, valid_steps_text=NOT_CALCULATED,
                   n0_quality_text=NOT_CALCULATED, comparability_text="(n-0)': " + NOT_CALCULATED)
        return
    own = unusable_rows(case)
    usable = [index for index in rows if index not in own]
    found = []
    for category, items in case['by_category'].items():
        for item, _stats in items:
            values = item.get('values')
            if values is None:
                continue
            found.extend((category, values[index], item['element_name']) for index in usable if values[index] != MISSING)
    _peak_texts(row, '', found)
    row['valid_steps_text'] = '{} of {}'.format(len(usable), len(rows))
    row['n0_quality_text'] = ('no time step' if not rows else 'complete' if len(usable) == len(rows) else
                              'incomplete: {} of {} time steps usable'.format(len(usable), len(rows)))
    if reference is None:
        row['comparability_text'] = "(n-0)': no reference"
        return
    lost = own | unusable_rows(reference)
    row['comparability_text'] = "(n-0)': {} of {} time steps comparable".format(
        sum(1 for index in rows if index not in lost), len(rows))


def _nminus_figures(row, entry, begin, end, times, gaps):
    """The extremes after a contingency in the state, and apart from each other its completeness, comparability and
    screening. `times` = the study times in the state, `gaps` = those without a result, as text."""
    stats = entry['statistics']
    meta = _names(entry)
    found = [(category, value, meta['elements'].get(element, element))
             for moment in stats['time_criticality'] if begin <= moment['time'] < end
             for (category, _sense), (value, element) in moment.get('extremes', {}).items()]
    _peak_texts(row, 'nminus_', found)
    cells = {}
    for item in stats.get('quality') or ():
        if item['time'] is not None and begin <= item['time'] < end:
            cells[item['status']] = cells.get(item['status'], 0) + item['cells']
    method = entry.get('method') or N1_METHOD_FULL
    chosen_times = entry.get('calculated') is not None or bool(stats['coverage'].get('times_screened_out'))
    parts = list(gaps)
    failed = cells.get('FAILED', 0) + cells.get('NOT_EVALUATED', 0)
    if failed:
        parts.append('{} values failed or not evaluated'.format(failed))
    if method != N1_METHOD_FULL and not chosen_times:
        parts.append('only the screened selection')
    row['nminus_quality_text'] = ('no study time' if not times else
                                  'incomplete: ' + '; '.join(parts) if parts else 'complete')
    text = ('full AC' if method == N1_METHOD_FULL else
            'Flow estimate: worst study time per topology' if chosen_times else N1_METHOD_NAMES.get(method, method))
    row['screening_text'] = text + (', n-1 only where critical' if entry.get('only_critical') else '')
    if stats.get('level') == N1_PRIME_ALONE:
        after = 'no n-1 reference'
    elif not found and not cells:
        after = 'nothing to compare'
    elif cells.get('NOT_COMPARABLE'):
        after = '{} values not comparable'.format(cells['NOT_COMPARABLE'])
    else:
        after = 'every value compared'
    row['comparability_text'] += "; (n-1)': " + after


def _caused_text(new, worsened):
    return ', '.join('{} {}'.format(len(found), word) for found, word in ((new, 'new'), (worsened, 'worsened'))
                     if found) or NONE


def _elements_text(violated, new, worsened, names):
    """The elements by name: those the outages add or enlarge first, then what else is beyond a limit."""
    groups = (('new', new), ('worsened', worsened - new), ('also beyond the limit', violated - new - worsened))
    return '; '.join('{}: {}'.format(word, ', '.join(sorted((names.get(key, key) for key in keys), key=str.casefold)))
                     for word, keys in groups if keys) or NONE


def _requested(entry):
    return entry.get('requested_times') or [row['time'] for row in entry['statistics']['time_criticality']]


def _nminus_state(row, entry, begin, end):
    """Fill the n-1 cells of a state; (gaps, something new or worsened, something beyond a limit)."""
    row.update(nminus_time_count_text=NOT_CALCULATED, nminus_violation_text=NOT_CALCULATED,
               nminus_caused_text=NOT_CALCULATED, contingency_name='-', nminus_elements_text=NOT_CALCULATED)
    if entry is None:
        row.update({'nminus_' + field: NOT_CALCULATED for field, _category, _sense in PEAKS},
                   nminus_quality_text=NOT_CALCULATED, screening_text=NOT_CALCULATED)
        return [], False, False
    stats = entry['statistics']
    times = [moment for moment in _requested(entry) if begin <= moment < end]
    missing = set(stats['coverage'].get('times_missing') or ()).intersection(times)
    left_out = set(stats['coverage'].get('times_left_out') or ()).intersection(times)
    calculated = len(times) - len(missing) - len(left_out)
    events = [event for event in stats['events_top'] if begin <= event['time'] < end]
    elements = {event['element'] for event in events}
    new = {event['element'] for event in events if event['status'] == STATUS_NEW}
    worsened = {event['element'] for event in events if event['status'] == STATUS_WORSENED}
    row['nminus_time_count_text'] = '{} of {} calculated'.format(calculated, len(times)) if left_out else str(len(times))
    row['nminus_violation_text'] = ('{}, {}'.format(
        _count_text(len({event['time'] for event in events}), 'critical study time'),
        _count_text(len(elements), 'element')) if events else
        'no study time' if not times else NONE if calculated else NOT_CALCULATED)
    row['nminus_caused_text'] = 'no study time' if not times else _caused_text(new, worsened) if calculated else NOT_CALCULATED
    if events:
        # What the outages add or enlarge first, then loadings before voltages, then the size beyond the limit.
        worst = min(events, key=lambda event: (event['status'] not in (STATUS_NEW, STATUS_WORSENED),
                                               event['criterion'] != 'loading', -(event.get('violation') or 0.0),
                                               event['time']))
        row['contingency_name'] = _names(entry)['contingencies'].get(worst['contingency'], worst['contingency'])
    if calculated:
        row['nminus_elements_text'] = _elements_text(elements, new, worsened, _names(entry)['elements'])
        row['nminus_keys'] = sorted(elements)
    gaps = ['{} not calculated'.format(_count_text(len(missing), 'study time'))] if missing else []
    if left_out:
        gaps.append('{} not calculated in n-1 (flow estimate)'.format(_count_text(len(left_out), 'study time')))
    row.setdefault('comparability_text', '')
    _nminus_figures(row, entry, begin, end, times, gaps)
    return gaps, bool(new or worsened), bool(events)


def _durations(case_order, case, hours, steps, inside, assessment, entry):
    """Hours of one case. Two outages at once count once; an element hour counts every element for itself."""
    period = sum(steps) if hours else None
    window = sum(steps[index] for index in inside) if hours else None
    row = {'case_order': case_order, 'case_name': case['name'], 'period_text': hours_text(period),
           'outage_window_text': hours_text(window)}
    caused = False
    beyond = False
    if assessment is None:
        row.update(dict.fromkeys(('violation_hours_text', 'window_violation_hours_text', 'new_hours_text',
                                  'worsened_hours_text', 'element_hours_text', 'period_share_text',
                                  'window_share_text', 'affected_elements_text', 'events_text', 'episodes_text',
                                  'critical_steps_text'), NOT_CALCULATED))
    else:
        found = assessment['rows_beyond']
        violated = sum(steps[index] for index in found['violated'])
        within = sum(steps[index] for index in found['violated'] if index in set(inside))
        row.update(
            violation_hours_text=hours_text(violated), window_violation_hours_text=hours_text(within),
            new_hours_text=hours_text(sum(steps[index] for index in found['new'])),
            worsened_hours_text=hours_text(sum(steps[index] for index in found['worsened'])),
            element_hours_text=hours_text(sum(steps[index] * len(keys) for index, keys in found['violated'].items())),
            period_share_text=percent_text(violated / period) if period else '-',
            window_share_text=percent_text(within / window) if window else '-',
            affected_elements_text=str(len(set().union(*found['violated'].values()))),
            events_text=str(sum(len(keys) for keys in found['violated'].values())),
            # an episode starts where an element was not beyond its limit one time step before
            episodes_text=str(sum(len(keys - found['violated'].get(index - 1, set()))
                                  for index, keys in found['violated'].items())),
            critical_steps_text=str(len(found['violated'])))
        caused = bool(found['new'] or found['worsened'])
        beyond = bool(found['violated'])
    if entry is None:
        row.update(dict.fromkeys(('nminus_time_count_text', 'nminus_critical_count_text', 'nminus_new_count_text',
                                  'nminus_contingency_count_text'), NOT_CALCULATED))
    else:
        events = entry['statistics']['events_top']
        new = {event['time'] for event in events if event['status'] == STATUS_NEW}
        row.update(nminus_time_count_text=str(len(_requested(entry))),
                   nminus_critical_count_text=str(len({event['time'] for event in events})),
                   nminus_new_count_text=str(len(new)),
                   nminus_contingency_count_text=str(len({event['contingency'] for event in events})))
        caused = caused or bool(new)
        beyond = beyond or bool(events)
    row['violation'] = 1 if caused else 2 if beyond else 0
    return row
