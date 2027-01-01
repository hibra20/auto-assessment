"""Tables of the planning cases, their comparison and the calculation runs."""

from __future__ import annotations

from ..config import (
    ASSESSMENT_NOT_EVALUATED, ASSESSMENT_NO_DATA, ASSESSMENT_SKIPPED, COVERAGE_COMPLETE, PLAN_READY, REFERENCE_ID,
    REFERENCE_NAME)
from ..values import (
    _counted, _format_pf_time, _result_name, delta_text, hours_text, percent_text, period_text, states_text)
from ..settings import change_tolerance
from ..core.cases import AXIS_MISMATCH, CASE_N0_SKIPPED, CONVERGED, find_reference, outage_cases
from ..core.compare import (
    CAUSED_STATUSES, EXCEEDED_STATUSES, STATUS_DEENERGIZED, STATUS_IMPROVED, STATUS_NEW, STATUS_PREEXISTING,
    STATUS_WORSENED)
from ..core.judgement import judged, verdict_violation
from ..core.series import convergence_status
from .overview import _matrix_tables


def _status_of(result):
    """The status of a run; one that finished says how many of its time steps converged."""
    return convergence_status(result) if result['status'] == CONVERGED else result['status']


def _status_breakdown(statuses, both_cases):
    """'1 new, 2 already in REF' for the exceeded statuses."""
    if not both_cases:
        return ''
    parts = []
    for status, label in ((STATUS_NEW, 'new'), (STATUS_WORSENED, 'worsened'), (STATUS_PREEXISTING, 'already in REF'),
                          (STATUS_IMPROVED, 'improved')):
        count = statuses.count(status)
        if count:
            parts.append('{} {}'.format(count, label))
    return ': ' + ', '.join(parts) if parts else ''


def _violation_text(statuses, singular, plural, both, not_comparable=0):
    exceeded = [status for status in statuses if status in EXCEEDED_STATUSES]
    parts = [_counted(len(exceeded), singular, plural) + _status_breakdown(statuses, both)] if exceeded else []
    if not_comparable:
        parts.append('{} not comparable with REF'.format(_counted(not_comparable, singular, plural)))
    return ', '.join(parts) or 'no {}'.format(singular)


def assessment_detail(values):
    """Readable sentences with the numbers behind the verdict, loading first."""
    parts = []
    both = values.get('both_cases', False)
    if values.get('max_loading') is not None:
        text = "Loading max {:.1f} % on {} at {}".format(
            values['max_loading'], values['max_loading_element'],
            values['max_loading_time'])
        if values.get('reference_max_loading') is not None:
            coincident = values.get('reference_coincident_loading')
            text += " (REF at the same time {}; highest REF value of the element {:.1f} % at {})".format(
                'no value' if coincident is None else '{:.1f} %'.format(coincident), values['reference_max_loading'],
                values['reference_max_time'])
        if values.get('delta') is not None and values['delta'] > change_tolerance('line'):
            text += ", largest coincident increase {:+.1f} pp on {}".format(values['delta'], values['delta_element'])
            if values.get('delta_time'):
                text += " at {}".format(values['delta_time'])
            if values.get('maxima_difference') is not None:
                text += " (difference of maxima {:+.1f} pp)".format(values['maxima_difference'])
        text += "; " + _violation_text(values.get('loading_statuses', []), 'overload', 'overloads', both,
                                                values.get('loading_not_comparable', 0))
        parts.append(text)
    if values.get('min_voltage') is not None and values.get('max_voltage') is not None:
        parts.append("Voltage {:.3f} to {:.3f} p.u.; {}".format(
            values['min_voltage'], values['max_voltage'],
            _violation_text(values.get('voltage_statuses', []), 'node outside the band', 'nodes outside the band', both,
                            values.get('voltage_not_comparable', 0))))
    if values.get('deenergized'):
        parts.append("{} de-energised by the case".format(_counted(values['deenergized'], 'node', 'nodes')))
    if values.get('cut_off'):
        parts.append("{} cut off by the case".format(
            _counted(values['cut_off'], 'line or transformer', 'lines or transformers')))
    if values.get('caused_hours'):
        parts.append("Caused violations during {}".format(hours_text(values['caused_hours'])))
    if values.get('spill_hours'):
        parts.append(("Differs from REF at the time step at which an outage ends ({}), PowerFactory switches on one step later; "
                      "assessed as well" if values.get('spill_after_end') else
                      "Differs from REF outside the outage windows during {}; assessed as well").format(hours_text(values['spill_hours'])))
    if values.get('coverage') is not None and values['coverage'] < COVERAGE_COMPLETE:
        parts.append("Result rows cover {} of the outage time".format(percent_text(values['coverage'])))
    if values.get('unusable'):
        parts.append(values['unusable'])
    if values.get('mapped') is False:
        parts.append("Outage windows could not be placed on the time axis; the complete period was assessed")
    return ". ".join(parts) + "." if parts else ""


def _reference_detail(reference):
    lines = reference['by_category']['line']
    nodes = [stats for _, stats in reference['by_category']['voltage']]
    parts = []
    if lines:
        top = max(lines, key=lambda entry: entry[1]['max'])
        parts.append('max line {:.1f} % on {}'.format(top[1]['max'], top[0]['element_name']))
    if nodes:
        parts.append('node voltage {:.3f}-{:.3f} p.u'.format(min(s['min'] for s in nodes), max(s['max'] for s in nodes)))
    return '; '.join(parts) + '.' if parts else ''


def _plan_period(plan):
    texts = []
    for record in plan['members']:
        start, end = plan['windows'].get(record['key'], (None, None))
        texts.append(period_text(_format_pf_time(start), _format_pf_time(end)) or 'unknown window')
    return '; '.join(texts)


def _plan_equipment(plan):
    return '; '.join(record.get('equipment_name') or '-' for record in plan['members']) or '-'


def _reference_text(request):
    background = (request or {}).get('background') or []
    if not background:
        return 'R0: no planned outage'
    return 'Rfix: fixed outages ' + ', '.join(record['name'] for record in background)


def _case_rows(payload, results, request):
    reference = find_reference(results)
    reference_result = next((result for result in results if result['id'] == REFERENCE_ID), None)
    ref_text = _reference_text(request)
    if reference_result is not None:
        labels = reference_result['labels']
        background = request.get('background') or []
        payload['ScriptedCases'].append({
            'case_order': 0,
            'case_id': REFERENCE_ID,
            'case_name': REFERENCE_NAME,
            'is_reference': 1,
            'simulation_status': _status_of(reference_result),
            'period_text': period_text(labels[0], labels[-1]) if labels else '',
            'priority': 0,
            'equipment_name': 'No planned outage' if not background else 'Fixed outages: ' + ', '.join(record['name'] for record in background),
            'assessment': 'BASELINE' if reference is not None else ASSESSMENT_NO_DATA,
            'assessment_detail': _reference_detail(reference) if reference is not None else reference_result['message'],
            'violation': 0 if reference is not None else verdict_violation(ASSESSMENT_NO_DATA),
            'case_description': 'Comparison basis of every case.',
            'outage_names': ', '.join(record['name'] for record in background) or '-',
            'reference_text': ref_text,
            'states_text': '',
            'windows_text': 'QDS: complete ComStatsim period',
            'coverage_text': 'full period',
            'provenance_text': reference_result.get('provenance', 'CALCULATED'),
        })
    by_case = {result['id']: result for result in results}
    order = 0
    for plan in request.get('cases') or ():
        order += 1
        result = by_case.get(plan['id'])
        values = {'assessment': ASSESSMENT_NOT_EVALUATED}
        detail = plan.get('reason', '')
        status = plan['status']
        coverage = '-'
        provenance = 'NOT CALCULATED'
        if plan['status'] == PLAN_READY and result is not None:
            status = _status_of(result)
            provenance = result.get('provenance', 'CALCULATED')
            if result['status'] == CASE_N0_SKIPPED:
                values = {'assessment': ASSESSMENT_SKIPPED}
                detail = result['message']
                provenance = 'n-1 ONLY'
            elif result['status'] != CONVERGED:
                values = {'assessment': AXIS_MISMATCH if result['status'] == AXIS_MISMATCH else ASSESSMENT_NOT_EVALUATED}
                detail = result['message']
            else:
                verdict = judged(results, result)
                if verdict is None:
                    values = {'assessment': ASSESSMENT_NO_DATA}
                    detail = 'No result rows fall inside the outage windows of this case, so it was not assessed.'
                else:
                    values = verdict
                    detail = assessment_detail(verdict)
                    coverage = percent_text(verdict['coverage']) if verdict['coverage'] is not None else 'whole axis'
        payload['ScriptedCases'].append({
            'case_order': order,
            'case_id': plan['id'],
            'case_name': plan['name'],
            'is_reference': 0,
            'simulation_status': status,
            'period_text': _plan_period(plan),
            'priority': int(max([record.get('priority') or 0 for record in plan['members']] or [0])),
            'equipment_name': _plan_equipment(plan),
            'assessment': values['assessment'],
            'assessment_detail': detail,
            'violation': verdict_violation(values['assessment']),
            'case_description': plan.get('description') or '-',
            'outage_names': ', '.join(record['name'] for record in plan['members']) or '-',
            'reference_text': ref_text,
            'states_text': states_text(plan) or '-',
            'windows_text': 'QDS: complete ComStatsim period',
            'coverage_text': coverage,
            'provenance_text': provenance,
        })
    for record in request.get('skipped') or ():
        order += 1
        payload['ScriptedCases'].append({
            'case_order': order,
            'case_id': 'N/A',
            'case_name': record['name'],
            'is_reference': 0,
            'simulation_status': record['status'],
            'period_text': period_text(record.get('start_time', ''), record.get('end_time', '')),
            'priority': int(record.get('priority') or 0),
            'equipment_name': record.get('equipment_name') or '-',
            'assessment': ASSESSMENT_SKIPPED,
            'assessment_detail': record.get('skip_reason', ''),
            'violation': 0,
            'case_description': '-',
            'outage_names': record['name'],
            'reference_text': ref_text,
            'states_text': '-',
            'windows_text': '-',
            'coverage_text': '-',
            'provenance_text': 'NOT CALCULATED',
        })


COMPARISON_ROWS = (
    ('New overloads', 'loading', (STATUS_NEW,)), ('Worsened overloads', 'loading', (STATUS_WORSENED,)),
    ('Pre-existing or improved overloads', 'loading', (STATUS_PREEXISTING, STATUS_IMPROVED)),
    ('Max. coincident loading increase', 'delta', None), ('New or worsened voltage violations', 'voltage', (STATUS_NEW, STATUS_WORSENED)),
    ('Nodes de-energised by the case', 'voltage', (STATUS_DEENERGIZED,)), ('Duration of caused violations', 'hours', None),
    ('Outage time covered by results', 'coverage', None), ('Assessment', 'verdict', None))


def _case_comparison(payload, results):
    """Key figures of every case side by side, REF in the first column."""
    cases = outage_cases(results)
    if not cases:
        return
    verdicts = {case['id']: judged(results, case) for case in cases}
    entries = []
    for label, kind, statuses in COMPARISON_ROWS:
        texts = {}
        caused = False
        for case in cases:
            values = verdicts[case['id']]
            if values is None:
                texts[case['id']] = 'n/a'
                continue
            if kind in ('loading', 'voltage'):
                pool = values['loading_statuses'] if kind == 'loading' else values['voltage_statuses']
                count = sum(1 for status in pool if status in statuses)
                caused = caused or (count and statuses[0] in CAUSED_STATUSES + (STATUS_DEENERGIZED,))
                texts[case['id']] = str(count)
            elif kind == 'delta':
                texts[case['id']] = delta_text(values['delta'])
            elif kind == 'hours':
                texts[case['id']] = hours_text(values['caused_hours'] or 0.0)
                caused = caused or bool(values['caused_hours'])
            elif kind == 'coverage':
                texts[case['id']] = percent_text(values['coverage']) if values['coverage'] is not None else 'whole axis'
            else:
                texts[case['id']] = values['assessment']
                caused = caused or values['violation'] == 1
        ref_text = 'BASELINE' if kind == 'verdict' else 'full period' if kind == 'coverage' else '-'
        entries.append((label, ref_text, texts, 1 if caused else 0))
    _matrix_tables(payload, results, 'ScriptedCaseComparison', entries)


def _calculation_runs(payload, results, request):
    """Evidence of every calculation: what ran, against which reference, for how long, and what was reused."""
    order = 0
    by_id = {result['id']: result for result in results}
    for result in results:
        order += 1
        labels = result['labels']
        kind = 'REFERENCE' if result['id'] == REFERENCE_ID else 'CASE'
        provenance = result.get('provenance', 'CALCULATED')
        payload['ScriptedCalculationRuns'].append({
            'run_order': order,
            'run_id': result['id'],
            'run_kind': kind if provenance == 'CALCULATED' else kind + ' (reused)',
            'case_name': _result_name(result),
            'reference_text': _reference_text(request) if kind == 'REFERENCE' else REFERENCE_ID if find_reference(results) else 'none',
            'period_text': period_text(labels[0], labels[-1]) if labels else '-',
            'time_steps': len(labels),
            'elapsed_text': '{:.1f} s'.format(result['elapsed']) if result.get('elapsed') is not None and provenance == 'CALCULATED' else '-',
            'status': result['status'],
            'provenance_text': provenance,
            'result_object': result.get('result_object') or '-',
            'result_path': result.get('result_path') or '-',
            # The reason a case failed stands in its assessment; the run note only says how the run was made.
            'note': result.get('run_note') or '-',
        })
    for plan in request.get('cases') or ():
        if plan['id'] in by_id:
            continue
        order += 1
        payload['ScriptedCalculationRuns'].append({
            'run_order': order,
            'run_id': plan['id'],
            'run_kind': 'NOT RUN',
            'case_name': plan['name'],
            'reference_text': '-',
            'period_text': '-',
            'time_steps': 0,
            'elapsed_text': '-',
            'status': plan['status'],
            'provenance_text': 'NOT CALCULATED',
            'result_object': '-',
            'result_path': '-',
            'note': '-',
        })
