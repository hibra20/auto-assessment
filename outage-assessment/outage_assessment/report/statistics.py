"""Statistics per planning case and coverage of the calculation."""

from __future__ import annotations

from ..config import (
    VERDICT_IN_SELECTED, ASSESSMENT_NOT_EVALUATED, ASSESSMENT_NO_DATA, ASSESSMENT_OK, ASSESSMENT_PREEXISTING,
    ASSESSMENT_SKIPPED, LEVEL_N0, N1_PRIME, N1_PRIME_ALONE, N1_REFERENCE,
    REFERENCE_NAME, COVERAGE_COMPLETE)
from ..values import percent_text
from ..core.series import time_step_counts, time_step_quality, time_steps_gap_text, usable_steps
from ..core.criteria import QUALITY_STATUSES
from ..core.statistics import qds_level_statistics
from ..core.cases import CASE_N0_SKIPPED, CONVERGED, find_reference
from ..core.compare import STATUS_NEW, STATUS_WORSENED
from ..core.judgement import judged, verdict_violation
from ..n1.describe import N1_ONLY_TEXT
from .texts import _element_group, _n1_cases, _n1_failed, _names, planning_results
from .overview import _violation_counts


def _n0_case_statistics(result):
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
        figures = _n0_case_statistics(case)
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
        verdict = ('NEW OR WORSENED FINDINGS' if caused else 'INCOMPLETE COVERAGE' if incomplete else _without_findings(
            ASSESSMENT_PREEXISTING if events['PRE_EXISTING'] + events['IMPROVED'] else ASSESSMENT_OK, coverage))
        row = _statistics_row(order, case['name'], N1_PRIME, stats['critical'], sum(stats['new_elements'].values()),
                              sum(stats['worsened_elements'].values()), events, stats['critical_contingencies'],
                              stats['critical_times'], _pair_coverage_text(coverage), verdict)
        row['episodes'] = stats['episodes']
        table.append(row)
    for order, case, entry in _n1_failed(results):
        table.append(_statistics_row(order, case['name'], entry.get('kind') or N1_REFERENCE, {'line': 0, 'transformer': 0, 'node': 0},
                                     0, 0, None, None, None, entry.get('reason') or 'not evaluated', ASSESSMENT_NOT_EVALUATED))


def _without_findings(verdict, coverage):
    """The verdict of a level that adds no violation; restricted to the selected ones when the screening left any out."""
    return verdict + (VERDICT_IN_SELECTED if coverage['balance']['cells']['screened_out'] else '')


def _alone_statistics_row(order, name, stats, incomplete=False):
    """The row of a case with (n-1)' and no n-1: what is critical, not what the planned outages add."""
    events = dict(stats['events'], PRE_EXISTING=0)
    quality = sum(events[status] for status in QUALITY_STATUSES) - events['NOT_APPLICABLE']
    verdict = ('INCOMPLETE COVERAGE' if quality > 0 or incomplete else
               'VIOLATIONS, NOT COMPARED' if any(stats['critical'].values()) else
               _without_findings(ASSESSMENT_OK, stats['coverage']))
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
    return coverage['cells_required'] - coverage['balance']['cells']['not_applicable']


def evaluated_share(coverage):
    """Evaluated of the applicable values; a value that does not apply is no gap. None without an applicable one."""
    applicable = applicable_cells(coverage)
    return coverage['cells_evaluated'] / applicable if applicable > 0 else None


def selected_share(coverage):
    """Evaluated of the values the screening selected: how well the AC calculation did what it was asked to do."""
    selected = applicable_cells(coverage) - coverage['balance']['cells']['screened_out']
    return coverage['cells_evaluated'] / selected if selected > 0 else None


def _pair_coverage_text(coverage):
    share = evaluated_share(coverage)
    screened = coverage['balance']['cells']['screened_out']
    left_out = coverage.get('times_screened_out')
    return '{} of {} study times{}; {} of {} contingencies applicable{}; {} of the applicable values evaluated{}'.format(
        coverage['times_calculated'], coverage['times_requested'],
        ', {} left out by the flow estimate'.format(left_out) if left_out else '', coverage['contingencies_applicable'],
        coverage['contingencies_defined'],
        ', {} selected for AC'.format(coverage['contingencies_selected']) if screened else '',
        percent_text(share) if share is not None else 'none',
        ' ({} of the selected ones)'.format(percent_text(selected_share(coverage)))
        if screened and selected_share(coverage) is not None else '')


def _coverage(payload, results):
    """H03/D01: requested against calculated study times, contingencies and cells per case and level (three axes)."""
    reference = find_reference(results)
    table = payload['ScriptedCoverage']
    expected_ref = time_step_counts(reference)[0] if reference is not None else 0
    if reference is not None:
        counts = time_step_counts(reference)
        steps = time_step_quality(reference)
        table.append(_coverage_row(0, REFERENCE_NAME, LEVEL_N0, counts[0], usable_steps(counts), {},
                                   _time_steps_text('whole simulated period', counts, steps), steps))
    for order, case in planning_results(results):
        if case['status'] == CONVERGED:
            counts = time_step_counts(case)
            steps = time_step_quality(case, reference, (case.get('assessment') or {}).get('windows') or ())
            table.append(_coverage_row(order, case['name'], LEVEL_N0, counts[0], usable_steps(counts), {},
                                       _time_steps_text(coverage_text_of(case), counts, steps), steps))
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


def _time_steps_text(text, counts, steps):
    """`text`, the temporal coverage (time_step_quality) and, when time steps lack a usable result, why."""
    def share(part, whole):
        return percent_text(part / whole) if whole else 'none'
    parts = [text, '{} of {} time steps present ({}), {} usable ({})'.format(
        steps['present'], counts[0], share(steps['present'], counts[0]), steps['usable'], share(steps['usable'], counts[0]))]
    if steps['in_window'] is not None:
        parts.append('in the outage period {} of {} usable ({})'.format(
            steps['usable_in_window'], steps['in_window'], share(steps['usable_in_window'], steps['in_window'])))
    gaps = time_steps_gap_text(counts)
    return '; '.join(parts + ([gaps] if gaps else []))


def _coverage_row(order, name, level, requested, calculated, coverage, text, steps=None):
    """A row of ScriptedCoverage. Values are counted after a contingency only; a level without them has none, not 0."""
    balance = coverage['balance']['cells'] if coverage else {}
    pairs = coverage['balance']['pairs'] if coverage else {}
    applicable_pairs = coverage.get('pairs_applicable') or {}
    own = coverage.get('reference_balance')
    steps = steps or {}
    requested = coverage.get('times_requested', requested or 0)
    calculated = coverage.get('times_calculated', calculated or 0)
    missing = requested - calculated - coverage.get('times_screened_out', 0)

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
        'times_present': steps.get('present'),
        'times_converged': steps.get('converged'),
        'times_comparable': steps.get('comparable'),
        'times_in_window': steps.get('in_window'),
        'times_usable_in_window': steps.get('usable_in_window'),
        'contingencies_defined': counted(coverage.get('contingencies_defined', 0)),
        'contingencies_applicable': counted(coverage.get('contingencies_applicable', 0)),
        'contingencies_selected': counted(coverage.get('contingencies_selected', 0)),
        'pairs_theoretical': counted(sum(pairs.values())),
        'pairs_examined': counted(pairs.get('evaluated', 0)),
        'pairs_not_applicable': counted(pairs.get('not_applicable', 0)),
        'pairs_applicable_case': counted(sum(pairs.values()) - pairs.get('not_applicable', 0)),
        'pairs_applicable_reference': counted(applicable_pairs.get('reference', 0)),
        'pairs_screened_out': counted(pairs.get('screened_out', 0)),
        # the n-1 reference counted on its own; None where it is not a side of this row
        **{'reference_pairs_' + name: None if own is None else own[category] for name, category in (
            ('calculated', 'evaluated'), ('not_applicable', 'not_applicable'), ('screened_out', 'screened_out'),
            ('not_needed', 'not_compared'), ('failed', 'failed'), ('missing', 'missing'))},
        'pairs_not_compared': counted(pairs.get('not_compared', 0)),
        'pairs_failed': counted(pairs.get('failed', 0)),
        'pairs_missing': counted(pairs.get('missing', 0) + pairs.get('other', 0)),
        'cells_required': counted(coverage.get('cells_required', 0)),
        'applicable_cells': applicable_cells(coverage) if coverage else None,
        'cells_evaluated': counted(coverage.get('cells_evaluated', 0)),
        'failed_cells': counted(balance.get('failed', 0)),
        'not_evaluated_cells': counted(balance.get('missing', 0) + balance.get('other', 0)),
        'not_applicable_cells': counted(balance.get('not_applicable', 0)),
        'not_comparable_cells': counted(balance.get('not_compared', 0)),
        'screened_out_cells': counted(balance.get('screened_out', 0)),
        'evaluated_share_text': '-' if share is None else percent_text(share) + tail,
        'open_share_text': '-' if open_share is None else percent_text(open_share) + tail,
        'coverage_text': text,
        'violation': 2 if missing > 0 or text.startswith('not evaluated') or any(
            balance.get(category) for category in ('failed', 'missing', 'other', 'screened_out')) else 0,
    }
