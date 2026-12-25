"""Statistics per planning case and coverage of the calculation."""

from __future__ import annotations

from ..config import (
    ASSESSMENT_NOT_EVALUATED, ASSESSMENT_NO_DATA, ASSESSMENT_SKIPPED, LEVEL_N0, N1_PRIME, N1_PRIME_ALONE, N1_REFERENCE,
    REFERENCE_NAME, COVERAGE_COMPLETE)
from ..values import percent_text
from ..core.series import time_step_counts, time_steps_gap_text, usable_steps
from ..core.criteria import QUALITY_STATUSES
from ..core.statistics import qds_level_statistics
from ..core.cases import CASE_N0_SKIPPED, CONVERGED, find_reference
from ..core.compare import STATUS_NEW, STATUS_WORSENED
from ..core.judgement import judged, verdict_violation
from ..n1.describe import N1_ONLY_TEXT
from .texts import _element_group, _n1_cases, _n1_failed, _names, planning_results
from .overview import _violation_counts


def _n0_case_statistics(result, reference):
    """n-0 figures of a QDS case against REF: critical elements per class and distinct NEW/WORSENED elements."""
    lines, transformers, nodes = _violation_counts(result)
    statuses = [record['status'] for records in (result.get('comparison') or {}).values() for record in records]
    return {'critical': {'line': lines, 'transformer': transformers, 'node': nodes},
            'new': statuses.count(STATUS_NEW), 'worsened': statuses.count(STATUS_WORSENED)}


def _case_statistics(payload, results, request):
    """H02/H06: one row per case and level with distinct elements, events, contingencies, time points and completeness."""
    table = payload['ScriptedCaseStatistics']
    reference = find_reference(results)
    if reference is not None:
        n0 = qds_level_statistics(request.get('run_id') or '', reference)
        table.append(_statistics_row(0, REFERENCE_NAME, LEVEL_N0, n0['critical'], 0, 0, None, None, None,
                                     '{} of {} QDS steps'.format(n0['times_calculated'], n0['times_calculated']), 'BASELINE'))
    for order, case in planning_results(results):
        if case['status'] != CONVERGED:
            table.append(_statistics_row(order, case['name'], LEVEL_N0, {'line': 0, 'transformer': 0, 'node': 0}, 0, 0, None, None,
                                         None, case.get('message') or 'no result',
                                         ASSESSMENT_SKIPPED if case['status'] == CASE_N0_SKIPPED else ASSESSMENT_NOT_EVALUATED))
            continue
        figures = _n0_case_statistics(case, reference)
        assessment = (judged(results, case) or {}).get('assessment') or ASSESSMENT_NO_DATA if reference is not None else 'NO REFERENCE'
        table.append(_statistics_row(order, case['name'], LEVEL_N0, figures['critical'], figures['new'], figures['worsened'],
                                     None, None, None, coverage_text_of(case), assessment))
    union = {'critical': set(), 'contingencies': set(), 'times': set(), 'monitored': set(), 'requested': set(),
             'calculated': 0}
    partial = False
    for order, case, entry in _n1_cases(results):
        level = entry['reference_statistics']
        if level is None:        # (n-1)' without n-1: there is no n-1 row
            continue
        union['critical'] |= level['critical_set']
        union['contingencies'] |= level['contingency_set']
        union['times'] |= level['time_set']
        union['requested'] |= set(entry.get('requested_times') or ())
        partial = partial or bool(entry.get('only_critical'))
        union['meta'] = _names(entry)
    if union['requested']:
        meta = union['meta']
        critical = {'line': 0, 'transformer': 0, 'node': 0}
        for element in union['critical']:
            critical[_element_group(meta, element)] += 1
        table.append(_statistics_row(0, REFERENCE_NAME, N1_REFERENCE, critical, 0, 0, None, len(union['contingencies']),
                                     len(union['times']), '{} study times in the outage windows'.format(len(union['requested']))
                                     + ('; ' + N1_ONLY_TEXT if partial else ''),
                                     'BASELINE'))
    for order, case, entry in _n1_cases(results):
        stats = entry['statistics']
        if stats['level'] == N1_PRIME_ALONE:
            table.append(_alone_statistics_row(order, case['name'], stats, bool(entry.get('incomplete'))))
        if stats['level'] != N1_PRIME:
            continue
        coverage = stats['coverage']
        events = stats['events']
        quality = sum(events[status] for status in QUALITY_STATUSES)
        caused = events['NEW'] + events['WORSENED']
        incomplete = quality - events['NOT_APPLICABLE'] > 0 or entry.get('incomplete')
        verdict = ('NEW OR WORSENED FINDINGS' if caused else 'INCOMPLETE COVERAGE' if incomplete
                   else 'NO ADDITIONAL VIOLATION' if events['PRE_EXISTING'] + events['IMPROVED'] else 'NO LIMIT EXCEEDED')
        row = _statistics_row(order, case['name'], N1_PRIME, stats['critical'], sum(stats['new_elements'].values()),
                              sum(stats['worsened_elements'].values()), events, stats['critical_contingencies'],
                              stats['critical_times'], _pair_coverage_text(coverage), verdict)
        row['episodes'] = stats['episodes']
        table.append(row)
    for order, case, entry in _n1_failed(results):
        table.append(_statistics_row(order, case['name'], entry.get('kind') or N1_REFERENCE, {'line': 0, 'transformer': 0, 'node': 0},
                                     0, 0, None, None, None, entry.get('reason') or 'not evaluated', ASSESSMENT_NOT_EVALUATED))


def _alone_statistics_row(order, name, stats, incomplete=False):
    """The row of a case with (n-1)' and no n-1: what is critical, not what the planned outages add."""
    events = dict(stats['events'], PRE_EXISTING=0)
    quality = sum(events[status] for status in QUALITY_STATUSES) - events['NOT_APPLICABLE']
    verdict = ('INCOMPLETE COVERAGE' if quality > 0 or incomplete else
               'VIOLATIONS, NOT COMPARED' if any(stats['critical'].values()) else 'NO LIMIT EXCEEDED')
    row = _statistics_row(order, name, N1_PRIME_ALONE, stats['critical'], 0, 0, events, stats['critical_contingencies'],
                          stats['critical_times'], _pair_coverage_text(stats['coverage']), verdict)
    row.update(episodes=stats['episodes'], events_text='not compared with n-1')
    return row


def _statistics_row(order, name, level, critical, new, worsened, events, contingencies, times, completeness, verdict):
    events = events or {}
    quality = sum(events.get(status, 0) for status in QUALITY_STATUSES)
    colour = verdict_violation(verdict)
    violation = (1 if new or worsened or events.get('NEW') or events.get('WORSENED') or colour == 1 else
                 2 if any(critical.values()) or quality or colour else 0)
    return {
        'case_order': order,
        'case_name': name,
        'level': level,
        'assessment': verdict,
        'critical_lines': critical['line'],
        'critical_transformers': critical['transformer'],
        'critical_nodes': critical['node'],
        'new_elements': new,
        'worsened_elements': worsened,
        'new_events': events.get('NEW', 0),
        'worsened_events': events.get('WORSENED', 0),
        'preexisting_events': events.get('PRE_EXISTING', 0),
        'improved_events': events.get('IMPROVED', 0),
        'resolved_events': events.get('RESOLVED', 0),
        'quality_events': quality,
        'critical_contingencies': contingencies or 0,
        'critical_times': times or 0,
        'episodes': 0,
        'events_text': '{} NEW · {} WORSENED'.format(events.get('NEW', 0), events.get('WORSENED', 0)) if events else
                        'n-0: see n-0 Case Comparison' if level == LEVEL_N0 else '-',
        'contingencies_text': '-' if contingencies is None else str(contingencies),
        'times_text': '-' if times is None else str(times),
        'completeness_text': completeness or '-',
        'violation': violation,
    }


def coverage_text_of(case):
    coverage = (case.get('assessment') or {}).get('coverage')
    return 'outage time covered: ' + percent_text(coverage) if coverage is not None else 'whole simulated period'


def applicable_cells(coverage):
    """The values that should exist: everything expected without what does not apply."""
    return coverage['cells_required'] - (coverage.get('cells_quality') or {}).get('NOT_APPLICABLE', 0)


def evaluated_share(coverage):
    """Evaluated of the applicable values; a value that does not apply is no gap. None without an applicable one."""
    applicable = applicable_cells(coverage)
    return coverage['cells_evaluated'] / applicable if applicable > 0 else None


def _pair_coverage_text(coverage):
    share = evaluated_share(coverage)
    return '{} of {} study times; {} of {} contingencies applicable; {} of the applicable values evaluated'.format(
        coverage['times_calculated'], coverage['times_requested'], coverage['contingencies_applicable'],
        coverage['contingencies_defined'], percent_text(share) if share is not None else 'none')


def _coverage(payload, results):
    """H03/D01: requested against calculated study times, contingencies and cells per case and level (three axes)."""
    reference = find_reference(results)
    table = payload['ScriptedCoverage']
    expected_ref = time_step_counts(reference)[0] if reference is not None else 0
    if reference is not None:
        counts = time_step_counts(reference)
        table.append(_coverage_row(0, REFERENCE_NAME, LEVEL_N0, counts[0], usable_steps(counts), {},
                                   _time_steps_text('whole simulated period', counts)))
    for order, case in planning_results(results):
        if case['status'] == CONVERGED:
            counts = time_step_counts(case)
            table.append(_coverage_row(order, case['name'], LEVEL_N0, counts[0], usable_steps(counts), {},
                                       _time_steps_text(coverage_text_of(case), counts)))
        elif case['status'] == CASE_N0_SKIPPED:
            table.append(_coverage_row(order, case['name'], LEVEL_N0, 0, 0, {}, case['message']))
        else:
            table.append(_coverage_row(order, case['name'], LEVEL_N0, expected_ref, 0, {},
                                       'not evaluated: ' + (case.get('message') or 'no result')))
    for order, case, entry in _n1_cases(results):
        stats = entry['statistics']
        table.append(_coverage_row(order, case['name'], stats['level'], None, None, stats['coverage'],
                                   _pair_coverage_text(stats['coverage'])))
    for order, case, entry in _n1_failed(results):
        table.append(_coverage_row(order, case['name'], entry.get('kind') or N1_REFERENCE, entry.get('times') or 0, 0, {},
                                   'not evaluated: ' + (entry.get('reason') or 'no reason given')))


def _time_steps_text(text, counts):
    """`text` and, when time steps lack a usable result, why (time_steps_gap_text)."""
    gaps = time_steps_gap_text(counts)
    return '{}; {}'.format(text, gaps) if gaps else text


def _coverage_row(order, name, level, requested, calculated, coverage, text):
    """A row of ScriptedCoverage. Values are counted after a contingency only; a level without them has none, not 0."""
    quality = coverage.get('cells_quality') or {}
    requested = coverage.get('times_requested', requested or 0)
    calculated = coverage.get('times_calculated', calculated or 0)
    missing = requested - calculated

    def counted(value):
        return value if coverage else None

    if coverage:
        share, unit = evaluated_share(coverage), 'values'
    else:
        share, unit = (calculated / requested if requested else None), 'time steps' if level == LEVEL_N0 else 'study times'
    open_share = None if share is None else 0.0 if share >= COVERAGE_COMPLETE else 1.0 - share
    tail = '' if coverage else ' of the ' + unit
    return {
        'case_order': order,
        'case_name': name,
        'level': level,
        'times_requested': requested,
        'times_calculated': calculated,
        'contingencies_defined': counted(coverage.get('contingencies_defined', 0)),
        'contingencies_applicable': counted(coverage.get('contingencies_applicable', 0)),
        'pairs_examined': counted(coverage.get('pairs_examined', 0)),
        'pairs_not_applicable': counted(coverage.get('pairs_not_applicable', 0)),
        'pairs_failed': counted(coverage.get('pairs_failed', 0)),
        'pairs_missing': counted(coverage.get('pairs_missing_time', 0)),
        'cells_required': counted(coverage.get('cells_required', 0)),
        'applicable_cells': applicable_cells(coverage) if coverage else None,
        'cells_evaluated': counted(coverage.get('cells_evaluated', 0)),
        'failed_cells': counted(quality.get('FAILED', 0)),
        'not_evaluated_cells': counted(quality.get('NOT_EVALUATED', 0)),
        'not_applicable_cells': counted(quality.get('NOT_APPLICABLE', 0)),
        'not_comparable_cells': counted(quality.get('NOT_COMPARABLE', 0)),
        'evaluated_share_text': '-' if share is None else percent_text(share) + tail,
        'open_share_text': '-' if open_share is None else percent_text(open_share) + tail,
        'coverage_text': text,
        'violation': 2 if missing > 0 or text.startswith('not evaluated') or any(
            quality.get(status) for status in ('FAILED', 'NOT_EVALUATED', 'NOT_COMPARABLE')) else 0,
    }
