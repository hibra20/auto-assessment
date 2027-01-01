"""Building all report tables of a run."""

from __future__ import annotations

import sys
from datetime import datetime

from ..config import (
    ASSESSMENT_NOT_EVALUATED, DATA_CONTRACT_VERSION, LEVEL_N0, N1_ESTIMATE_ONLY_TEXT, N1_METHOD_E, N1_METHOD_FULL,
    N1_METHOD_P, N1_PRIME, N1_PRIME_ALONE, TEMPLATE_NAME, PLAN_READY, TEMPLATE_VERSION)
from ..contract import TABLES
from ..values import format_time_step, period_text
from ..settings import VOLTAGES_OFF_TEXT, voltage_limits_text, voltages_assessed
from ..pf.objects import grid_scope_text, object_description, object_name
from ..core.cases import (
    converged, enforce_common_time_axis, find_reference, outage_cases, voltages_not_recorded)
from ..n1.contingencies import n1_filter_text
from ..n1.describe import N1_ONLY_DETAIL, n1_steps_label
from ..n1.sweep import N1_SCREEN_SHARE_P, N1_SCREEN_STEP
from ..version import PUBLISHER_VERSION
from .texts import _n1_cases, number_cases, planning_results
from .overview import (
    _case_counts, _case_metrics, _line_bars, _loading_appendix, _pies, _time_share, _top_lines_by_case,
    _voltage_appendix)
from .quality import _model_quality, _quality, qds_mode_text
from .cases import _calculation_runs, _case_comparison, _case_rows, _reference_text
from .statistics import _case_statistics, _coverage
from .elements import _classification, _critical_elements, _detail_matrices, _element_view, _outage_windows, _scope
from .findings import (
    _case_status_counts, _contingency_events, _contingency_register, _episodes, _quality_register,
    _reference_findings)
from .registers import _assessment_settings, _result_provenance, _time_criticality
from .changes import _change_tables, _n0_episodes
from .summary import _case_summary, _n1_tables
from .case_overview import _case_overview
from .states import _outage_tables
from .reserves import _reserves


def _powerfactory_version():
    """The version the PowerFactory Python module states; nothing is assumed when it states none."""
    return str(getattr(sys.modules.get('powerfactory'), '__version__', None) or 'not determined')


def _screening_basis(results):
    """What decided which contingencies and study times were calculated in AC, with the thresholds used."""
    found = [entry for _order, _case, entry in _n1_cases(results)]
    if not found:
        return 'not used: n-1 not calculated'
    methods = {entry.get('method') or N1_METHOD_FULL for entry in found}
    texts = {
        N1_METHOD_FULL: 'Full AC, no threshold: every contingency of every study time',
        N1_METHOD_P: ('DC screening: calculated in AC from {:g} % of the loading limit and a change of at least {:g} '
                      '%-points against the base case').format(100 * N1_SCREEN_SHARE_P, N1_SCREEN_STEP),
        N1_METHOD_E: 'Flow estimate, no threshold: per topology the study time with the highest estimated loading',
    }
    return '; '.join(texts[method] for method in sorted(methods))


def empty_payload():
    return {name: [] for name, _ in TABLES}


def _reporting_tables(payload, results, request):
    """Every contract 7.0 table built from the reporting core; returns the notes for ScriptedReportMeta."""
    notes = {}
    _case_statistics(payload, results, request)
    _coverage(payload, results)
    _scope(payload, results)
    _outage_windows(payload, request)
    view = _element_view(results)
    _critical_elements(payload, results, view, notes)
    _detail_matrices(payload, results, view)
    _classification(payload, results, view)
    _reference_findings(payload, results)
    _case_status_counts(payload, results)
    _contingency_register(payload, results)
    _contingency_events(payload, results, notes)
    _episodes(payload, results)
    _quality_register(payload, results)
    _time_criticality(payload, results, notes)
    _assessment_settings(payload, request)
    _result_provenance(payload, results)
    return notes


def critical_note(notes):
    parts = []
    for group, singular, plural in (('line', 'line', 'lines'), ('transformer', 'transformer', 'transformers'), ('node', 'node', 'nodes')):
        shown, total = notes.get(group, (0, 0))
        parts.append('{} of {} {}'.format(shown, total, singular if total == 1 else plural))
    return ('Shown: ' + ', '.join(parts) + ' (every conspicuous element, most critical first).')


def events_note(notes):
    listed, total = notes.get('events', (0, 0))
    return ('Top findings per criterion across every scenario. The detail report lists all {} critical single '
            'findings.'.format(total))


def overall_text(payload):
    """H02: what the statistics say, without a security release."""
    rows = [row for row in payload['ScriptedCaseStatistics'] if row['level'] == N1_PRIME and row['assessment'] != ASSESSMENT_NOT_EVALUATED]
    alone = [row for row in payload['ScriptedCaseStatistics']
             if row['level'] == N1_PRIME_ALONE and row['assessment'] != ASSESSMENT_NOT_EVALUATED]
    failed = [row['case_name'] for row in payload['ScriptedCaseStatistics']
              if row['assessment'] == ASSESSMENT_NOT_EVALUATED and row['level'] != LEVEL_N0]
    failed_n0 = [row['case_name'] for row in payload['ScriptedCaseStatistics']
                 if row['assessment'] == ASSESSMENT_NOT_EVALUATED and row['level'] == LEVEL_N0]
    screened = [row['case_name'] for row in payload['ScriptedCoverage'] if row.get('screened_out_cells')]
    missing = ''
    if screened:
        missing += ('Only what the screening selected (contingencies or study times) was calculated in AC in: {}; what '
                    'it left out is not proven within limits. '.format(', '.join(dict.fromkeys(screened))))
    if failed_n0:
        missing += 'The QDS of {} case(s) could not be evaluated: {}. '.format(len(failed_n0), ', '.join(failed_n0))
    if failed:
        missing += 'The contingency analysis of {} case(s) was requested but could not be evaluated: {}. '.format(
            len(failed), ', '.join(failed))
    if alone and not rows:
        violated = [row['case_name'] for row in alone
                    if row['critical_lines'] or row['critical_transformers'] or row['critical_nodes']]
        incomplete = [row['case_name'] for row in alone if row['assessment'] == 'INCOMPLETE COVERAGE']
        text = ("{} scenario(s) calculated as (n-1)' without n-1: violations are not split into new and pre-existing. "
                .format(len(alone)))
        text += ('Violations in: {}. '.format(', '.join(violated)) if violated
                 else 'No limit is exceeded in the assessed study times. ')
        if incomplete:
            text += 'Incomplete evaluation in: {}; their results are no clearance. '.format(', '.join(incomplete))
        return text + missing + 'This pre-assessment is no release and no proof of n-1 security.'
    if not rows:
        return (missing + ('No (n-1)\' scenario could be assessed; there is no n-1 result to rely on. ' if failed else
                           'No (n-1)\' scenario was assessed in this run; the n-0 chapters compare the planning cases with Reference. ')
                + 'This pre-assessment is no release and no proof of n-1 security.')
    caused = [row['case_name'] for row in rows if row['new_events'] or row['worsened_events']]
    incomplete = [row['case_name'] for row in rows if row['assessment'] == 'INCOMPLETE COVERAGE']
    text = '{} scenario(s) assessed against the n-1 reference. '.format(len(rows))
    text += ('NEW or WORSENED findings in: {}. '.format(', '.join(caused)) if caused
             else 'No scenario adds or worsens a violation in the assessed study times. ')
    if incomplete:
        text += 'Incomplete evaluation in: {}; their results are no clearance. '.format(', '.join(incomplete))
    return text + missing + 'This pre-assessment is no release and no proof of n-1 security.'


def empty_tables(payload):
    """',Table,Table,' of every table without rows: the templates show their empty-state notes by it."""
    return ',' + ','.join(name for name, _ in TABLES if not payload.get(name)) + ','


def n1_meta_text(results):
    """What the n-1 chapter shows, for the report; ('1' or '0', text)."""
    cases = [case for _order, case in planning_results(results)]     # also those without an n-0 result
    kinds = {case['n1'].get('kind') for case in cases if case.get('n1', {}).get('status') == 'EVALUATED'}
    if not kinds:
        assessed = any(case.get('n1') for case in cases)
        if any(case.get('n1', {}).get('dc_series') for case in cases):
            return '0', 'n-1 was {}.'.format(N1_ESTIMATE_ONLY_TEXT)
        return '0', ('n-1 was requested but could not be evaluated; see the quality register and the model quality page.'
                     if assessed else 'n-1 was not assessed in this run (tick n-1 in the case manager).')
    partial = any(case.get('n1', {}).get('only_critical') for case in cases)
    return '1', ("Contingency analysis with one contingency per branch element, generator and load of the n-1 grids, at the {} inside "
                 "each case's outage windows. ".format(n1_steps_label())
                 + ("(n-1)' (with the case's planned outages) is classified against n-1 (without them) per study time, "
                    "contingency and element; an element counts with its worst result. " if N1_PRIME in kinds else
                    "(n-1)' was calculated without n-1: its violations are shown as EXCEEDED and are not split into "
                    "new and pre-existing. " if N1_PRIME_ALONE in kinds else
                    "Only the n-1 reference was calculated: its violations are shown as PRE-EXISTING. ")
                 + n1_filter_text() + '.' + (' ' + N1_ONLY_DETAIL if partial else ''))


def coverage_statement(results, request):
    start_end = ''
    reference = find_reference(results)
    if reference is not None and reference['labels']:
        start_end = ' ({})'.format(period_text(reference['labels'][0], reference['labels'][-1]))
    return ('Statement A, effect of the planned outages: each case is compared with Reference inside its outage windows and wherever it '
            'differs from it; a case with results for less than its outage time is never reported free of violations. '
            'Statement B, absolute network state over the simulated period{}: only Reference describes it. A case that adds no '
            'violation does not prove the network permissible over the whole period.'.format(start_end))


def _mark_voltages_off(payload):
    """Say on every page that shows voltages that none were assessed; an empty table would read as 'all within'."""
    for row in payload['ScriptedCaseSummary']:
        row['nodes_text'] = row['voltage_range_text'] = 'not assessed'
        row['assessment_reason'] = ' '.join(filter(None, (row['assessment_reason'], VOLTAGES_OFF_TEXT)))
    for row in payload['ScriptedCaseOverview']:
        for field in ('min_voltage_text', 'max_voltage_text'):
            row[field] = 'not assessed'
    for row in payload['ScriptedNminusSummary']:
        row['basis_text'] = '{}. {}'.format(row['basis_text'], VOLTAGES_OFF_TEXT)
    empty = {field: '-' for field, kind in dict(TABLES)['ScriptedChangeVoltage'] if kind == 'string'}
    empty.update(case_order=0, row_order=1, element_name=VOLTAGES_OFF_TEXT, status=ASSESSMENT_NOT_EVALUATED,
                 violation=2)
    payload['ScriptedChangeVoltage'] = [empty]


def _mark_voltages_missing(payload, results):
    """Cases whose result holds no node voltage say so instead of an empty range."""
    missing = {result['id'] for result in results if voltages_not_recorded(result)}
    for row in payload['ScriptedCaseSummary']:
        if row['case_id'] in missing:
            row['nodes_text'] = row['voltage_range_text'] = 'not recorded'


def _planned_outage_quality(payload, request):
    """How many planned outages the run calculated. One that a case names counts as found, also when the list of the
    project's outages lacks it."""
    plans = request.get('cases') or ()
    assigned = {record['key'] for plan in plans for record in plan['members']}
    calculated = {record['key'] for plan in plans if plan['status'] == PLAN_READY for record in plan['members']}
    found = assigned | {record['key'] for record in request.get('records') or ()}
    _quality(payload, 'planned_outages', 'Planned outages', 'PASS' if calculated and calculated == assigned else 'WARNING',
             '{} found; {} in a calculated planning case; {} not calculated.'.format(
                 len(found), len(calculated), len(found) - len(calculated)))


def build_cases_payload(study_case, results, project_name, result_name, request, generated_by, run_mode):
    payload = empty_payload()
    request = request or {}
    enforce_common_time_axis(results)
    number_cases(results, request)
    ok = converged(results)
    labels = ok[0]['labels'] if ok else results[0]['labels'] if results else []
    plot_times = ok[0]['plot_times'] if ok else []
    start = labels[0] if labels else ''
    end = labels[-1] if labels else ''
    time_step = ''
    if len(plot_times) >= 2:
        time_step = format_time_step(plot_times[1] - plot_times[0])
    reference = find_reference(results)
    cases = outage_cases(results)
    payload['ScriptedReportMeta'].append({
        'run_id': request.get('run_id') or '-',
        'study_name': object_name(study_case),
        'study_description': object_description(study_case),
        'model_name': project_name,
        'model_version': 'PowerFactory 2026',
        'simulation_start': start,
        'simulation_end': end,
        'simulation_time_step': time_step or 'ElmRes row interval',
        'generation_date': datetime.now().astimezone().strftime('%Y-%m-%d %H:%M'),
        'generated_by': generated_by,
        'run_mode': run_mode,
        'template_name': TEMPLATE_NAME,
        'template_version': TEMPLATE_VERSION,
        'data_contract_version': DATA_CONTRACT_VERSION,
        'result_name': result_name,
        'assessment_scope': '{} planning case(s); reference: {}; {}'.format(len(request.get('cases') or ()), reference['name'] if reference else 'none', grid_scope_text()),
        'assessment_status': 'PRE-ASSESSMENT - NOT AN OPERATIONAL RELEASE',
        'voltage_limits': voltage_limits_text(),
        'has_cases': '1' if cases else '0',
        'case_source_text': request.get('source_text') or 'not stated',
        'reference_text': _reference_text(request),
        'qds_mode_text': qds_mode_text(request),
        'coverage_statement': coverage_statement(results, request),
        'has_contingency': n1_meta_text(results)[0],
        'contingency_text': n1_meta_text(results)[1],
        'powerfactory_version': _powerfactory_version(),
        'tool_version': PUBLISHER_VERSION,
        'screening_basis_text': _screening_basis(results),
    })
    payload['ScriptedReportHeader'].append({
        name: payload['ScriptedReportMeta'][0][name] for name in ('run_id', 'study_name', 'model_name')})
    _case_rows(payload, results, request)
    _planned_outage_quality(payload, request)
    _model_quality(payload, results, request)
    _case_metrics(payload, results)
    _pies(payload, results)
    _case_counts(payload, results)
    _time_share(payload, results)
    _line_bars(payload, results)
    _case_comparison(payload, results)
    _calculation_runs(payload, results, request)
    _top_lines_by_case(payload, results)
    _loading_appendix(payload, results, 'line', 'ScriptedAppendixLine')
    _loading_appendix(payload, results, 'transformer', 'ScriptedAppendixTransformer')
    _voltage_appendix(payload, results)
    _change_tables(payload, results)
    notes = _reporting_tables(payload, results, request)
    _case_summary(payload, results, request)
    _n0_episodes(payload, results)
    _n1_tables(payload, results)
    _case_overview(payload, results, request)
    _outage_tables(payload, results, request)
    _reserves(payload, results)
    if voltages_assessed():
        _mark_voltages_missing(payload, results)
    else:
        _mark_voltages_off(payload)
    meta = payload['ScriptedReportMeta'][0]
    meta.update(overall_text=overall_text(payload), critical_note=critical_note(notes), events_note=events_note(notes))
    meta['empty_tables'] = empty_tables(payload)
    return payload
