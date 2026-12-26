"""One row per case and level: the absolute state, the effect of the planned outages and the completeness.

The three are said apart, so that none covers another: a violation the outages reduce is still a violation, and a new
finding does not make an incomplete assessment complete. Both reports print these rows and judge nothing themselves.
"""

from __future__ import annotations

from ..config import (
    COVERAGE_COMPLETE, LEVEL_N0, N1_ESTIMATE_ONLY_TEXT, N1_METHOD_FULL, N1_METHOD_NAMES, N1_PRIME, N1_PRIME_ALONE, N1_REFERENCE, PLAN_READY,
    n1_wanted)
from ..values import _result_name, hours_text, loading_text, percent_text, period_text
from ..settings import (
    N1_LIMITS_GLOBAL, VOLTAGES_OFF_TEXT, current_setting, default_voltage_limits, voltages_assessed)
from ..core.cases import (
    CASE_N0_SKIPPED, CONVERGED, N0_SKIPPED_TEXT, VOLTAGES_MISSING_TEXT, find_reference, is_critical,
    voltages_not_recorded)
from ..core.compare import CAUSED_STATUSES, STATUS_DEENERGIZED, STATUS_NOT_COMPARABLE
from ..core.judgement import critical_steps
from ..core.series import row_steps, time_step_counts, time_steps_gap_text, unusable_text
from ..n1.describe import N1_ONLY_TEXT
from .statistics import evaluated_share
from .summary import _status_counts_text
from .texts import _element_group, _n1_cases, _names, planning_results, status_text

LIMIT_VIOLATED, NO_VIOLATION, NOT_CALCULATED = 'LIMIT VIOLATED', 'NO VIOLATION FOUND', 'NOT CALCULATED'
COMPLETE, INCOMPLETE = 'COMPLETE', 'INCOMPLETE'
NOT_EVALUATED = 'NOT EVALUATED'
# After a contingency the completeness also says what it refers to: everything, or what the screening selected.
FULL_AC, SCREENED = 'FULL AC \u2013 ', 'SCREENED \u2013 SELECTED AC '
CAUSED_HEAD = 'NEW OR WORSENED FINDINGS'
_N1_STATUSES = ('NEW', 'WORSENED', 'PRE_EXISTING', 'IMPROVED', 'RESOLVED')
_NOTHING_CHANGED = 'no new or changed violation'


def _summary(absolute, completeness, caused, compared):
    """The headline of a row; the completeness stays part of it, whatever was found."""
    if completeness in (NOT_EVALUATED, NOT_CALCULATED):
        return completeness
    head = (CAUSED_HEAD if caused else NO_VIOLATION if absolute != LIMIT_VIOLATED else
            'EXISTING VIOLATIONS' if compared else 'LIMIT VIOLATIONS')
    screened = completeness.startswith(SCREENED)
    if completeness.endswith(INCOMPLETE):
        tail = 'ASSESSMENT INCOMPLETE' + (' (SCREENED)' if screened else '')
    else:
        tail = 'SCREENED' if screened else None
    return head + (' \u2013 ' + tail if tail else '')


def _row(order, name, level):
    row = dict.fromkeys((
        'max_line_text', 'max_line_element', 'max_transformer_text', 'max_transformer_element', 'min_voltage_text',
        'min_voltage_element', 'max_voltage_text', 'max_voltage_element', 'critical_text', 'new_text', 'worsened_text',
        'contingency_name', 'contingency_count_text', 'time_count_text', 'violation_hours_text', 'coverage_text',
        'period_text', 'gap_text', 'limitation_text', 'impact_text'), '-')
    row.update(case_order=order, case_name=name, level=level, absolute_text=NOT_CALCULATED,
               completeness_text=NOT_CALCULATED, summary_text=NOT_CALCULATED, violation=0)
    return row


def _finish(row, absolute, completeness, gaps=(), caused=False, compared=False):
    row.update(absolute_text=absolute, completeness_text=completeness,
               summary_text=_summary(absolute, completeness, caused, compared), gap_text='; '.join(gaps) or '-',
               violation=1 if caused else 2 if absolute == LIMIT_VIOLATED or completeness not in (
                   COMPLETE, FULL_AC + COMPLETE, NOT_CALCULATED) else 0)
    return row


def _not_judged(row, completeness, reason):
    row['impact_text'] = 'not compared'
    return _finish(row, NOT_CALCULATED, completeness, [reason] if reason else ())


def _extreme(row, field, found, form):
    """`found` = [(value, element name)] of one kind: the text and the element of the most extreme one."""
    if found:
        value, name = found[0]
        row[field + '_text'], row[field + '_element'] = form(value), name


def _voltage_text(value):
    return '{:.3f} p.u.'.format(value)


def _extremes(row, loading, low, high):
    """`loading` = {'line'/'transformer': [(value, name)]}, `low`/`high` = [(voltage, name)] of the nodes."""
    for group, field in (('line', 'max_line'), ('transformer', 'max_transformer')):
        values = sorted(loading.get(group, ()), key=lambda entry: (-entry[0], entry[1].casefold()))
        _extreme(row, field, values[:1], loading_text)
    _extreme(row, 'min_voltage', sorted(low, key=lambda entry: (entry[0], entry[1].casefold()))[:1], _voltage_text)
    _extreme(row, 'max_voltage', sorted(high, key=lambda entry: (-entry[0], entry[1].casefold()))[:1], _voltage_text)


def _critical_text(counts):
    parts = ['{} {}{}'.format(counts[group], group, '' if counts[group] == 1 else 's')
             for group in ('line', 'transformer', 'node') if counts.get(group)]
    return ' \u00b7 '.join(parts) or 'none'


def _n0_figures(row, found):
    """`found` = [(category, item, stats)] of the assessed rows; returns the absolute state."""
    loading, low, high, critical = {}, [], [], {}
    for category, item, stats in found:
        if stats is None or stats.get('max') is None:
            continue
        name = item['element_name']
        if category == 'voltage':
            low.append((stats['min'], name))
            high.append((stats['max'], name))
        else:
            loading.setdefault(category, []).append((stats['max'], name))
        if is_critical(item, stats):
            group = 'node' if category == 'voltage' else category
            critical[group] = critical.get(group, 0) + 1
    _extremes(row, loading, low, high)
    row['critical_text'] = _critical_text(critical)
    return LIMIT_VIOLATED if critical else NO_VIOLATION


def _voltage_limitation():
    return () if voltages_assessed() else (VOLTAGES_OFF_TEXT,)


def _voltage_gap(row, result):
    if not voltages_not_recorded(result):
        return []
    row['min_voltage_text'] = row['max_voltage_text'] = 'not recorded'
    return [VOLTAGES_MISSING_TEXT]


def _n0_reference(reference):
    row = _row(0, _result_name(reference), LEVEL_N0)
    absolute = _n0_figures(row, [(category, item, stats) for category, found in reference['by_category'].items()
                                 for item, stats in found])
    steps = row_steps(reference['hours']) if reference.get('hours') else []
    rows = reference['critical_steps'] if 'critical_steps' in reference else critical_steps(reference)
    gap = time_steps_gap_text(time_step_counts(reference))
    labels = reference.get('labels') or ()
    row.update(impact_text='is the reference', violation_hours_text=hours_text(sum(steps[index] for index in rows)),
               coverage_text='whole period' if not gap else 'whole period without unusable time steps',
               period_text='whole simulation period' + (', ' + period_text(labels[0], labels[-1]) if labels else ''),
               limitation_text='; '.join(_voltage_limitation()) or '-')
    gaps = ([gap] if gap else []) + _voltage_gap(row, reference)
    return _finish(row, absolute, INCOMPLETE if gaps else COMPLETE, gaps)


def _n0_case(order, name, plan, result):
    row = _row(order, name, LEVEL_N0)
    if result is None or (plan and plan['status'] != PLAN_READY):
        return _not_judged(row, NOT_EVALUATED, (plan or {}).get('reason') or (result or {}).get('message'))
    if result['status'] == CASE_N0_SKIPPED:
        return _not_judged(row, NOT_CALCULATED, N0_SKIPPED_TEXT)
    if result['status'] != CONVERGED:
        return _not_judged(row, NOT_EVALUATED, result.get('message') or 'no result')
    assessment = result.get('assessment') or {}
    comparison = result.get('comparison')
    if comparison is not None and not assessment.get('rows'):
        return _not_judged(row, NOT_EVALUATED, unusable_text(assessment)
                           or 'no result row falls inside the outage windows of this case')
    if comparison is None:      # without a reference: what is beyond a limit, not what the outages change
        absolute = _n0_figures(row, [(category, item, stats) for category, found in result['by_category'].items()
                                     for item, stats in found])
        row['impact_text'] = 'not compared'
        return _finish(row, absolute, INCOMPLETE, ['no reference to compare with'] + _voltage_gap(row, result))
    records = [(category, record) for category, found in comparison.items() for record in found]
    absolute = _n0_figures(row, [(category, record['item'], record['outage']) for category, record in records
                                 if not record['out_of_service']])
    statuses = [record['status'] for _category, record in records if record['status'] != 'OUT OF SERVICE']
    changed = _status_counts_text(statuses)
    coverage = assessment.get('coverage')
    gaps = []
    if coverage is not None and coverage < COVERAGE_COMPLETE:
        gaps.append('results for {} of the outage time'.format(percent_text(coverage)))
    if unusable_text(assessment):
        gaps.append(unusable_text(assessment))
    not_comparable = statuses.count(STATUS_NOT_COMPARABLE)
    if not_comparable:
        beyond = sum(1 for _category, record in records
                     if record['status'] == STATUS_NOT_COMPARABLE and is_critical(record['item'], record['outage']))
        gaps.append('{} element(s) not comparable with the reference{}'.format(
            not_comparable, ', {} of them beyond a limit'.format(beyond) if beyond else ''))
    gaps.extend(_voltage_gap(row, result))
    row.update(
        impact_text=_NOTHING_CHANGED if changed == 'none' else changed,
        new_text=str(statuses.count('NEW')),
        worsened_text=str(statuses.count('WORSENED')),
        violation_hours_text=hours_text(assessment.get('violating_hours') or 0.0),
        coverage_text=percent_text(coverage) + ' of the outage time' if coverage is not None else 'whole axis',
        period_text='outage windows and time steps that differ from the reference',
        limitation_text='; '.join(_voltage_limitation()) or '-')
    caused = any(status in CAUSED_STATUSES + (STATUS_DEENERGIZED,) for status in statuses)
    return _finish(row, absolute, INCOMPLETE if gaps else COMPLETE, gaps, caused, True)


# --- n-1 ----------------------------------------------------------------------------------------
def _n1_extremes(row, statistics, side):
    """The highest loading and the voltage range of `side` over [statistics]; only values PowerFactory recorded."""
    loading, low, high = {}, [], []
    for found in statistics:
        meta = found['meta']
        for element, extremes in found['element_extremes'].items():
            name = meta['elements'].get(element, element)
            group = _element_group(meta, element)
            for criterion in ('loading', 'voltage_low', 'voltage_high'):
                entry = extremes.get((criterion, side))
                if entry is None:
                    continue
                if criterion == 'loading':
                    loading.setdefault(group, []).append((entry[1], name))
                else:
                    low.append((entry[1], name))
                    high.append((entry[1], name))
    _extremes(row, loading, low, high)
    for field, assessed in (('max_line', True), ('max_transformer', True), ('min_voltage', voltages_assessed()),
                            ('max_voltage', voltages_assessed())):
        if assessed and row[field + '_text'] == '-' and any(found['element_pairs']['examined'] for found in statistics):
            row[field + '_text'] = 'inside recording limits'


def _worst_contingency(row, max_violation, meta):
    """The contingency of the largest overload, else of the largest voltage violation."""
    for criterion in ('loading', 'voltage_low', 'voltage_high'):
        found = max_violation.get(criterion)
        if found is not None:
            row['contingency_name'] = meta['contingencies'].get(found['contingency'], found['contingency'])
            return


def _method_limitations(entry):
    found = []
    method = entry.get('method') or N1_METHOD_FULL
    if method != N1_METHOD_FULL:
        chosen_times = entry['statistics']['coverage'].get('times_screened_out')
        found.append(('{}: study times it did not select have no AC result, so nothing is known there about violations, '
                      'voltages or durations' if chosen_times else
                      '{}: contingencies the screening did not find critical have no AC result, their voltages are not '
                      'assessed').format(N1_METHOD_NAMES.get(method, method)))
    if entry.get('only_critical'):
        found.append(N1_ONLY_TEXT)
    if voltages_assessed():
        found.append('post-fault voltage limits are not read from PowerFactory, band {:g} to {:g} p.u. applied'.format(
            *default_voltage_limits()))
    if current_setting('n1_limit_mode') != N1_LIMITS_GLOBAL:
        found.append('loading relates to the rating PowerFactory uses; that it is the post-fault rating is not verified')
    return found + list(_voltage_limitation())


def _n1_gaps(entry):
    """Why the n-1 result of a case is incomplete; [] when every value needed was evaluated."""
    stats = entry['statistics']
    coverage = stats['coverage']
    quality = coverage.get('cells_quality') or {}
    gaps = []
    # A study time the flow estimate did not select is screened out, not missing.
    missed = coverage['times_requested'] - coverage['times_calculated'] - coverage.get('times_screened_out', 0)
    if missed > 0:
        gaps.append('{} of {} study times not calculated'.format(missed, coverage['times_requested']))
    if coverage.get('pairs_failed'):
        gaps.append('{} contingency and study time pairs failed'.format(coverage['pairs_failed']))
    cells = sum(quality.get(status, 0) for status in ('FAILED', 'NOT_EVALUATED', 'NOT_COMPARABLE'))
    if cells:
        gaps.append('{} values failed, not evaluated or not comparable'.format(cells))
    if entry.get('incomplete'):
        gaps.append(entry['incomplete'])
    return gaps


def _screened(entry):
    return (entry.get('method') or N1_METHOD_FULL) != N1_METHOD_FULL


def _reference_lacks(entry):
    """Whether the n-1 reference of a case is short of a result, whatever (n-1)' of the case is short of."""
    if not entry or entry.get('status') != 'EVALUATED' or not entry.get('statistics'):
        return True
    own = entry['statistics']['coverage'].get('reference_balance')
    if own is None:      # no comparison: what the case lacks is what the reference lacks
        return bool(_n1_gaps(entry))
    return bool(own['failed'] or own['missing'] or own['other'] or entry.get('incomplete'))


def _n1_completeness(screened, gaps):
    return (SCREENED if screened else FULL_AC) + (INCOMPLETE if gaps else COMPLETE)


def _screened_out(coverage):
    """What the screening left without an AC result, as a limitation; [] when it left nothing out."""
    cells = coverage['balance']['cells']
    applicable = coverage['cells_required'] - cells['not_applicable']
    if not cells['screened_out']:
        return []
    found = ['screened out: {} of {} applicable values ({}) have no AC result'.format(
        cells['screened_out'], applicable, percent_text(cells['screened_out'] / applicable))]
    if coverage.get('times_screened_out'):
        found.append('{} of {} study times left out by the flow estimate'.format(
            coverage['times_screened_out'], coverage['times_requested']))
    return found


def _n1_case(order, name, plan, result, wanted):
    row = _row(order, name, N1_PRIME)
    entry = (result or {}).get('n1')
    if not entry:
        if not wanted:
            return _not_judged(row, NOT_CALCULATED, 'n-1 is not part of this run')
        return _not_judged(row, NOT_EVALUATED, (plan or {}).get('reason') or 'no n-1 result')
    if entry.get('status') != 'EVALUATED' or not entry.get('statistics'):
        return _not_judged(row, NOT_EVALUATED, entry.get('reason') or 'no n-1 result')
    stats = entry['statistics']
    meta = _names(entry)
    level = stats['level']
    prime = level == N1_PRIME
    alone = level == N1_PRIME_ALONE
    if level == N1_REFERENCE:
        row['level'] = N1_REFERENCE
    caused = False
    if prime:
        elements = {status: {element for element, counts in stats['element_status'].items()
                             if any(found == status and count for (_criterion, found), count in counts.items())}
                    for status in _N1_STATUSES}
        row.update(new_text=str(len(elements['NEW'])), worsened_text=str(len(elements['WORSENED'])),
                   impact_text=' \u00b7 '.join('{} {}'.format(len(elements[status]), status_text(status).lower())
                                               for status in _N1_STATUSES if elements[status]) or _NOTHING_CHANGED)
        caused = bool(elements['NEW'] or elements['WORSENED'])
    else:
        row['impact_text'] = 'not compared with n-1' if alone else 'no planned outage compared'
    critical = stats['critical']
    _n1_extremes(row, [stats], 'scenario')
    _worst_contingency(row, stats['max_violation'], meta)
    share = evaluated_share(stats['coverage'])
    row.update(
        critical_text=_critical_text(critical), contingency_count_text=str(stats['critical_contingencies']),
        time_count_text=str(stats['critical_times']),
        coverage_text=percent_text(share) + ' of the applicable values' if share is not None else 'none',
        period_text='{} study times inside the outage windows'.format(stats['coverage']['times_requested']),
        limitation_text='; '.join(_screened_out(stats['coverage']) + _method_limitations(entry)) or '-')
    gaps = _n1_gaps(entry)
    return _finish(row, LIMIT_VIOLATED if any(critical.values()) else NO_VIOLATION,
                   _n1_completeness(_screened(entry), gaps), gaps, caused, prime)


def _n1_reference(name, results, wanted):
    """The n-1 reference of all cases together; it was calculated inside their outage windows only."""
    row = _row(0, name, N1_REFERENCE)
    cases = [(case, entry) for _order, case, entry in _n1_cases(results) if entry.get('reference_statistics') is not None]
    if not cases:
        if not wanted:
            return _not_judged(row, NOT_CALCULATED, 'n-1 is not part of this run')
        estimated = any((result.get('n1') or {}).get('dc_series') for result in results)
        return _not_judged(row, NOT_EVALUATED, 'n-1 is {}'.format(N1_ESTIMATE_ONLY_TEXT) if estimated
                           else 'no case holds an n-1 reference')
    union = {'critical_set': set(), 'contingency_set': set(), 'time_set': set()}
    requested, meta, max_violation, limitations = set(), {}, {}, []
    for _case, entry in cases:
        level = entry['reference_statistics']
        for key in union:
            union[key] |= level[key]
        requested |= set(entry.get('requested_times') or ())
        for table, values in _names(entry).items():
            meta.setdefault(table, {}).update(values)
        for criterion, found in level['max_violation'].items():
            if criterion not in max_violation or found['violation'] > max_violation[criterion]['violation']:
                max_violation[criterion] = found
        limitations += [text for text in _method_limitations(entry) if text not in limitations]
    _n1_extremes(row, [entry['statistics'] for _case, entry in cases], 'reference')
    _worst_contingency(row, max_violation, meta)
    critical = {}
    for element in union['critical_set']:
        group = _element_group(meta, element)
        critical[group] = critical.get(group, 0) + 1
    # only what the reference itself lacks; the gaps of a planning case stand in the row of that case
    open_cases = [case['name'] for _order, case in planning_results(results) if _reference_lacks(case.get('n1'))]
    gaps = ['the n-1 reference lacks results at the study times of: ' + ', '.join(open_cases)] if open_cases else []
    # Calculated only where (n-1)' is critical, the reference is no full calculation either.
    screened = any(_screened(entry) or entry.get('only_critical') for _case, entry in cases)
    row.update(
        impact_text='is the reference', critical_text=_critical_text(critical),
        contingency_count_text=str(len(union['contingency_set'])), time_count_text=str(len(union['time_set'])),
        period_text='{} study times, only inside the outage windows of the cases'.format(len(requested)),
        coverage_text='see the cases', limitation_text='; '.join(limitations) or '-')
    return _finish(row, LIMIT_VIOLATED if critical else NO_VIOLATION, _n1_completeness(screened, gaps), gaps)


def _case_overview(payload, results, request):
    """ScriptedCaseOverview: the reference first, then every planning case, each at n-0 and n-1."""
    wanted = n1_wanted(request.get('assessments')) or any(result.get('n1') for result in results)
    reference = find_reference(results)
    rows = []
    if reference is not None:
        name = _result_name(reference)
        rows += [_n0_reference(reference), _n1_reference(name, results, wanted)]
    by_id = {result['id']: result for result in results}
    plans = list(request.get('cases') or ())
    listed = [(order, plan['name'], plan, by_id.get(plan['id'])) for order, plan in enumerate(plans, 1)] or [
        (order, case['name'], None, case) for order, case in planning_results(results)]
    for order, name, plan, result in listed:
        rows += [_n0_case(order, name, plan, result), _n1_case(order, name, plan, result, wanted)]
    for position, row in enumerate(rows, 1):
        row['row_order'] = position
    payload['ScriptedCaseOverview'].extend(rows)
