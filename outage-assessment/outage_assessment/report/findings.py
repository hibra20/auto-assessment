"""Findings: reference violations, contingency register, events and episodes."""

from __future__ import annotations

from ..config import (
    LEVEL_N0, N1_METHOD_FULL, N1_NOT_CALCULATED, N1_PRIME, N1_PRIME_ALONE, N1_REFERENCE, REFERENCE_ID)
from ..values import element_label
from ..settings import NUMERIC_TOLERANCE, loading_limit, loading_warning, voltage_limits
from ..pf.objects import element_grid_name
from ..core.criteria import CRITERIA, STATUS_RANK, criterion_violation
from ..core.cases import CASE_N0_SKIPPED, CONVERGED, find_reference
from ..core.statistics import UNPROVEN_CAUSE
from .texts import (
    CATEGORY_TYPES, CRITERION_LABELS, _count_text, _element_type, _n1_cases, _n1_failed, _names, _source_text,
    _time_text, change_amount_text, criterion_limit_text, criterion_value_text, n1_status_text, planning_results,
    status_text, status_violation, violation_amount_text)
from .elements import _element_view, _prime_columns

# Both templates read the same tables; each shows its chapters. Every count is taken from the complete
# statistics before any display limit, and both reports print the same numbers for the same run ID.
MAIN_EVENTS_PER_CRITERION = 10
MAIN_REFERENCE_ROWS = 10


def _reference_findings(payload, results):
    """H05/D03: n-0 base findings from the QDS REF and n-1 reference findings, thermal and voltage kept apart."""
    rows = []
    reference = find_reference(results)
    if reference is not None:
        for category in ('line', 'transformer', 'voltage'):
            for item, stats in reference['by_category'].get(category, ()):
                if stats is None:
                    continue
                if category == 'voltage':
                    lower, upper = voltage_limits(item)
                    checks = (('voltage_low', stats['min'], lower, stats['time_min']), ('voltage_high', stats['max'], upper, stats['time_max']))
                else:
                    checks = (('loading', stats['max'], loading_limit(category), stats['time_max']),)
                for criterion, value, threshold, moment in checks:
                    size = criterion_violation(criterion, value, threshold)
                    warning = criterion == 'loading' and value >= loading_warning(category)
                    if (size is None or size <= NUMERIC_TOLERANCE) and not warning:
                        continue
                    status = 'VIOLATED' if size is not None and size > NUMERIC_TOLERANCE else 'WARNING'
                    rows.append((LEVEL_N0, criterion, size or 0.0, {
                        'level': LEVEL_N0,
                        'element_name': item['element_name'],
                        'element_type': CATEGORY_TYPES[category],
                        'grid_name': element_grid_name(item.get('object')) or '-',
                        'criterion': CRITERION_LABELS[criterion],
                        'value_text': criterion_value_text(criterion, value),
                        'limit_text': criterion_limit_text(criterion, threshold),
                        'violation_text': violation_amount_text(criterion, size),
                        'time_label': moment or '-',
                        'contingency_name': '-',
                        'status': status,
                        'source_text': reference.get('result_object') or REFERENCE_ID,
                        'violation': 2 if status == 'VIOLATED' else 0,
                    }))
    view = _element_view(results)
    sources = {}
    for _order, _case, entry in _n1_cases(results):
        sources.setdefault('n-1', _source_text(entry, N1_REFERENCE))
    for record in view.values():
        found = record['reference']
        if found is None:
            continue
        criterion = record['criterion']
        warning = criterion == 'loading' and found[1] >= loading_warning(record['group'])
        if found[0] <= NUMERIC_TOLERANCE and not warning:
            continue
        status = 'VIOLATED' if found[0] > NUMERIC_TOLERANCE else 'WARNING'
        rows.append((N1_REFERENCE, criterion, found[0], {
            'level': N1_REFERENCE,
            'element_name': record['name'],
            'element_type': CATEGORY_TYPES[record['group']],
            'grid_name': record['grid'],
            'criterion': CRITERION_LABELS[criterion],
            'value_text': criterion_value_text(criterion, found[1]),
            'limit_text': criterion_limit_text(criterion, record['threshold']),
            'violation_text': violation_amount_text(criterion, found[0]),
            'time_label': _time_text(found[2]),
            'contingency_name': element_label(found[3]) if found[3] else '-',
            'status': status,
            'source_text': sources.get('n-1', '-'),
            'violation': 2 if status == 'VIOLATED' else 0,
        }))
    rows.sort(key=lambda row: (row[0] != LEVEL_N0, CRITERIA.index(row[1]), -row[2], row[3]['element_name'].casefold()))
    ranks, order = {}, 0
    for level, criterion, _size, row in rows:
        key = (level, criterion)
        ranks[key] = ranks.get(key, 0) + 1
        order += 1
        row.update(row_order=order, criterion_order=CRITERIA.index(criterion), main_rank=ranks[key] if ranks[key] <= MAIN_REFERENCE_ROWS else 0)
        payload['ScriptedReferenceFindings'].append(row)


def _case_status_counts(payload, results):
    """H06 chart: findings (study time x contingency x element x criterion) per scenario and status."""
    for order, case, entry in _n1_cases(results):
        stats = entry['statistics']
        if stats['level'] != N1_PRIME:
            continue
        events = stats['events']
        payload['ScriptedCaseStatusCounts'].append({
            'case_order': order,
            'case_name': case['name'],
            'new_count': events['NEW'],
            'worsened_count': events['WORSENED'],
            'improved_count': events['IMPROVED'],
            'resolved_count': events['RESOLVED'],
        })


# The states of a contingency in the register, the ones an engineer has to look at first.
REGISTER_STATES = ('critical, incomplete', 'critical', 'incomplete', 'not selected by screening',
                   'not critical where calculated', 'examined, not critical', "not critical in (n-1)'",
                   'not applicable')


def _register_state(register, events, study_times, screened, only_critical, unproven=False):
    """One of REGISTER_STATES. Never 'not critical' for a contingency with a study time that failed or is missing,
    or with an element that has no usable value after it."""
    if register['failed'] or register['missing'] or register.get('unread') or (unproven and register['examined']):
        return 'critical, incomplete' if events else 'incomplete'
    if events:
        return 'critical'
    open_times = study_times - register['examined'] - register['not_applicable']
    if open_times > 0 and screened:
        return 'not critical where calculated' if register['examined'] else 'not selected by screening'
    if open_times > 0 and only_critical:
        return "not critical in (n-1)'"
    # Without a screening, a study time left over has nothing to calculate on either side.
    return 'examined, not critical' if register['examined'] else 'not applicable'


def _worst_finding(found, meta):
    """The largest of the findings `found`: loadings before voltages, then the size beyond the limit."""
    if not found:
        return '-'
    event = min(found, key=lambda item: (item['criterion'] != 'loading', -(item.get('violation') or 0.0), item['time']))
    return '{} {} {} at {}'.format(
        meta['elements'].get(event['element'], event['element']), CRITERION_LABELS[event['criterion']].lower(),
        violation_amount_text(event['criterion'], event.get('violation')), _time_text(event['time']))


def _selection_text(origin, contingency, applicable):
    """On which side the DC screening calculated a contingency, in study times; '-' without such a screening."""
    if origin is None:
        return '-'
    reference, case, both = origin.get(contingency, (0, 0, 0))
    found = [('both', both), ('case only', case), ('reference only', reference),
             ('neither', max(0, applicable - both - case - reference))]
    return ', '.join('{} {}'.format(name, count) for name, count in found if count) + ' study times'


def _contingency_register(payload, results):
    """D08 and the H08 ranking: every defined contingency of each scenario with its study times and findings."""
    totals = {}
    for order, case, entry in _n1_cases(results):
        stats = entry['statistics']
        meta = _names(entry)
        outaged = stats.get('contingency_elements') or {}
        study_times = stats['coverage']['times_requested']
        screened = (entry.get('method') or N1_METHOD_FULL) != N1_METHOD_FULL
        findings = {}
        for event in stats['events_top']:
            findings.setdefault(event['contingency'], []).append(event)
        # values the recording limits do not prove are counted per study time, not per contingency: no one is clear
        unproven = any(item['cause'].startswith(UNPROVEN_CAUSE) for item in stats.get('quality') or ())
        rows = []
        for contingency in set(meta['contingencies']) | set(stats['register']):
            register = stats['register'].get(contingency) or {
                'examined': 0, 'not_applicable': 0, 'failed': 0, 'missing': 0, 'critical_times': (), 'elements': (),
                'events': {'NEW': 0, 'WORSENED': 0}}
            events = sum(register['events'].values())
            state = _register_state(register, events, study_times, screened, entry.get('only_critical'), unproven)
            name = meta['contingencies'].get(contingency, element_label(contingency))
            found = findings.get(contingency, [])
            rows.append(((REGISTER_STATES.index(state), -events, name.casefold()), {
                'case_order': order,
                'case_name': case['name'],
                'level': stats['level'],
                'contingency_name': name,
                'selection_text': _selection_text(entry.get('selection_origin'), contingency,
                                                  study_times - register['not_applicable']),
                'equipment_name': ', '.join(sorted(meta['elements'].get(key, element_label(key)) for key in outaged.get(contingency, ()))) or '-',
                'status_text': state,
                'study_times': study_times,
                'applicable_times': study_times - register['not_applicable'],
                'examined_times': register['examined'],
                'not_applicable_times': register['not_applicable'],
                'failed_times': register['failed'],
                'missing_times': register['missing'],
                'affected_elements': len(register['elements']),
                'critical_times': len(register['critical_times']),
                'new_events': register['events']['NEW'],
                'worsened_events': register['events']['WORSENED'],
                'equipment_keys': '\n'.join(sorted(outaged.get(contingency, ()))),
                'unread_element_keys': '\n'.join(sorted(register.get('unread', ()))),
                'unread_times': '\n'.join(str(count) for _element, (_last, count) in sorted(
                    register.get('unread', {}).items())),
                'violation_events': events,
                'worst_text': _worst_finding(found, meta),
                'worst_new_text': _worst_finding([item for item in found if item['status'] == 'NEW'], meta),
                'worst_worsened_text': _worst_finding([item for item in found if item['status'] == 'WORSENED'], meta),
                'violation': (1 if register['events']['NEW'] + register['events']['WORSENED'] else
                              2 if events or register['failed'] or register['missing'] or register.get('unread') else 0),
            }))
            if events and (stats['level'] != N1_REFERENCE or not _prime_columns(results)):
                totals[name] = totals.get(name, 0) + events
        for row_order, (_key, row) in enumerate(sorted(rows, key=lambda item: item[0]), 1):
            row['row_order'] = row_order
            payload['ScriptedContingencyRegister'].append(row)
    ranked = sorted(((count, name) for name, count in totals.items() if count), key=lambda item: (-item[0], item[1].casefold()))
    for rank, (count, name) in enumerate(ranked, 1):
        payload['ScriptedContingencyRanking'].append({'rank': rank, 'contingency_name': name, 'finding_count': count})


def _contingency_events(payload, results, notes):
    """H08 top findings per criterion and the D09 selection of single findings with their complete key."""
    main = []
    listed = total = 0
    for order, case, entry in _n1_cases(results):
        stats = entry['statistics']
        meta = _names(entry)
        source = _source_text(entry, N1_REFERENCE if stats['level'] == N1_REFERENCE else N1_PRIME)
        listed += len(stats['events_top'])
        total += stats['events_listed']
        for row_order, event in enumerate(stats['events_top'], 1):
            criterion = event['criterion']
            row = {
                'case_order': order,
                'case_name': case['name'],
                'row_order': row_order,
                'level': stats['level'],
                'time_label': _time_text(event['time']),
                'contingency_name': meta['contingencies'].get(event['contingency'], event['contingency']),
                'phase': event['phase'],
                'element_name': meta['elements'].get(event['element'], event['element']),
                'element_path': event['element'],
                'element_type': _element_type(meta, event['element']),
                'criterion': CRITERION_LABELS[criterion],
                'criterion_order': CRITERIA.index(criterion),
                'unit': event['unit'],
                'reference_text': N1_NOT_CALCULATED if stats['level'] == N1_PRIME_ALONE else
                criterion_value_text(criterion, event['reference_value']) if event['reference_value'] is not None else 'inside recording limits',
                'scenario_text': criterion_value_text(criterion, event['scenario_value']) if event['scenario_value'] is not None else 'inside recording limits',
                'limit_text': criterion_limit_text(criterion, event['threshold']),
                'violation_text': violation_amount_text(criterion, event['violation']),
                'change_text': change_amount_text(criterion, event['change']),
                'status': n1_status_text(event['status'], stats['level']),
                'source_text': source,
                'main_rank': 0,
                'violation': status_violation(event['status']),
                # unrounded, for every count and ranking
                'excess': event['violation'],
                'scenario_value': event['scenario_value'],
                'reference_value': None if stats['level'] == N1_PRIME_ALONE else event['reference_value'],
                'limit_value': event['threshold'],
                'change_value': event['change'],
            }
            payload['ScriptedContingencyEvents'].append(row)
            main.append(row)
    ranks = {}
    for row in sorted(main, key=lambda row: (row['criterion_order'], STATUS_RANK.get(row['status'].replace('-', '_'), STATUS_RANK['PRE_EXISTING']),
                                             -(row['excess'] or 0.0), row['case_order'], row['row_order'])):
        ranks[row['criterion_order']] = ranks.get(row['criterion_order'], 0) + 1
        if ranks[row['criterion_order']] <= MAIN_EVENTS_PER_CRITERION:
            row['main_rank'] = ranks[row['criterion_order']]
    notes['events'] = (listed, total)


def _episodes(payload, results):
    """D10: every critical episode (consecutive examined study times with the same finding)."""
    for order, case, entry in _n1_cases(results):
        stats = entry['statistics']
        meta = _names(entry)
        source = _source_text(entry, N1_REFERENCE if stats['level'] == N1_REFERENCE else N1_PRIME)
        for row_order, episode in enumerate(stats['episode_list'], 1):
            criterion = episode['criterion']
            payload['ScriptedContingencyEpisodes'].append({
                'case_order': order,
                'case_name': case['name'],
                'row_order': row_order,
                'level': stats['level'],
                'contingency_name': meta['contingencies'].get(episode['contingency'], episode['contingency']),
                'element_name': meta['elements'].get(episode['element'], episode['element']),
                'element_type': _element_type(meta, episode['element']),
                'criterion': CRITERION_LABELS[criterion],
                'phase': episode['phase'],
                'status': n1_status_text(episode['status'], stats['level']),
                'first_text': _time_text(episode['first']),
                'last_text': _time_text(episode['last']),
                'points': episode['points'],
                'peak_text': violation_amount_text(criterion, episode['peak']),
                'peak': episode['peak'],
                'peak_time': _time_text(episode['peak_time']),
                'source_text': source,
                'violation': status_violation(episode['status']),
            })


def _quality_register(payload, results):
    """D11: every quality status with cause and scope, grouped per cause and contingency; cases not evaluated as a whole."""
    order = 0
    for case_order, case, entry in _n1_cases(results):
        stats = entry['statistics']
        meta = _names(entry)
        grouped = {}
        for item in stats['quality']:
            key = (item['status'], item['cause'], item['contingency'])
            found = grouped.setdefault(key, {'times': set(), 'cells': 0})
            found['times'].add(item['time'])
            found['cells'] += item['cells']
        for (status, cause, contingency), found in sorted(grouped.items(), key=lambda entry: (STATUS_RANK[entry[0][0]], entry[0][1], entry[0][2])):
            order += 1
            times = sorted(found['times'], key=lambda value: (value is None, value))
            payload['ScriptedQualityRegister'].append({
                'row_order': order,
                'case_order': case_order,
                'case_name': case['name'],
                'level': stats['level'],
                'status': status_text(status),
                'cause': cause,
                'contingency_name': 'every contingency' if contingency == '*' else meta['contingencies'].get(contingency, contingency),
                'time_text': '{} to {} ({})'.format(_time_text(times[0]), _time_text(times[-1]), _count_text(len(times), 'study time'))
                if times else '-',
                'cells': found['cells'],
                'violation': 0 if status == 'NOT_APPLICABLE' else 2,
            })
    for case_order, case, entry in _n1_failed(results):
        order += 1
        payload['ScriptedQualityRegister'].append({
            'row_order': order,
            'case_order': case_order,
            'case_name': case['name'],
            'level': entry.get('kind') or N1_REFERENCE,
            'status': 'NOT-EVALUATED',
            'cause': entry.get('reason') or 'not evaluated',
            'contingency_name': 'every contingency',
            'time_text': 'every study time of the case',
            'cells': 0,
            'violation': 2,
        })
    for case_order, case in planning_results(results):
        if case['status'] not in (CONVERGED, CASE_N0_SKIPPED):
            order += 1
            payload['ScriptedQualityRegister'].append({
                'row_order': order, 'case_order': case_order, 'case_name': case['name'], 'level': LEVEL_N0,
                'status': 'FAILED', 'cause': case.get('message') or 'no QDS result', 'contingency_name': '-',
                'time_text': 'every time step of the case', 'cells': 0, 'violation': 2})
