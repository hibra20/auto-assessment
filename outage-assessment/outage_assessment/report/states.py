"""Outage states and violation durations: what is switched off at the same time, and what is beyond a limit then.

What happens during a state is listed with it; that the outages of the state cause it is not claimed.
"""

from __future__ import annotations

from ..values import hours_text, percent_text
from ..core.cases import CONVERGED, find_reference
from ..core.compare import STATUS_NEW, STATUS_WORSENED
from ..core.outage_states import outage_states
from ..core.series import row_steps, unusable_rows, window_rows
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
                row.update(violation_text=NOT_CALCULATED, caused_text=NOT_CALCULATED)
                gaps = ["(n-0)' " + NOT_CALCULATED]
            more, caused_after, beyond_after = _nminus_state(row, entry, begin, end)
            gaps += more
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
    unusable = unusable_rows(case) | (unusable_rows(reference) if reference is not None else set())
    lost = len(unusable.intersection(rows))
    gaps = ['{} of {} time steps without a usable result'.format(lost, len(rows))] if lost else []
    return gaps, bool(elements['new'] or elements['worsened']), bool(elements['violated'])


def _caused_text(new, worsened):
    return ', '.join('{} {}'.format(len(found), word) for found, word in ((new, 'new'), (worsened, 'worsened'))
                     if found) or NONE


def _requested(entry):
    return entry.get('requested_times') or [row['time'] for row in entry['statistics']['time_criticality']]


def _nminus_state(row, entry, begin, end):
    """Fill the n-1 cells of a state; (gaps, something new or worsened, something beyond a limit)."""
    row.update(nminus_time_count_text=NOT_CALCULATED, nminus_violation_text=NOT_CALCULATED,
               nminus_caused_text=NOT_CALCULATED, contingency_name='-')
    if entry is None:
        return [], False, False
    stats = entry['statistics']
    times = [moment for moment in _requested(entry) if begin <= moment < end]
    missing = set(stats['coverage'].get('times_missing') or ()).intersection(times)
    events = [event for event in stats['events_top'] if begin <= event['time'] < end]
    elements = {event['element'] for event in events}
    new = {event['element'] for event in events if event['status'] == STATUS_NEW}
    worsened = {event['element'] for event in events if event['status'] == STATUS_WORSENED}
    row['nminus_time_count_text'] = str(len(times))
    row['nminus_violation_text'] = ('{}, {}'.format(
        _count_text(len({event['time'] for event in events}), 'critical study time'),
        _count_text(len(elements), 'element')) if events else NONE if times else 'no study time')
    row['nminus_caused_text'] = _caused_text(new, worsened) if times else 'no study time'
    if events:
        # What the outages add or enlarge first, then loadings before voltages, then the size beyond the limit.
        worst = min(events, key=lambda event: (event['status'] not in (STATUS_NEW, STATUS_WORSENED),
                                               event['criterion'] != 'loading', -(event.get('violation') or 0.0),
                                               event['time']))
        row['contingency_name'] = _names(entry)['contingencies'].get(worst['contingency'], worst['contingency'])
    gaps = ['{} not calculated'.format(_count_text(len(missing), 'study time'))] if missing else []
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
                                  'window_share_text'), NOT_CALCULATED))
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
            window_share_text=percent_text(within / window) if window else '-')
        caused = bool(found['new'] or found['worsened'])
        beyond = bool(found['violated'])
    if entry is None:
        row.update(dict.fromkeys(('nminus_time_count_text', 'nminus_critical_count_text', 'nminus_new_count_text'),
                                 NOT_CALCULATED))
    else:
        events = entry['statistics']['events_top']
        new = {event['time'] for event in events if event['status'] == STATUS_NEW}
        row.update(nminus_time_count_text=str(len(_requested(entry))),
                   nminus_critical_count_text=str(len({event['time'] for event in events})),
                   nminus_new_count_text=str(len(new)))
        caused = caused or bool(new)
        beyond = beyond or bool(events)
    row['violation'] = 1 if caused else 2 if beyond else 0
    return row
