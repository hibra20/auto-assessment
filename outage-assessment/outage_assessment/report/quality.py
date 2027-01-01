"""Quality of the model, the outages and the results."""

from __future__ import annotations

from ..config import (
    CATEGORY_LABELS, COVERAGE_COMPLETE, LOADING_CATEGORIES, N1_METHOD_FULL, N1_METHOD_NAMES, N1_PRIME, N1_PRIME_ALONE,
    NONCONVERGED_VARIABLE, PLAN_READY)
from ..values import _counted, _result_name, clip_text, format_limit, times_text
from ..settings import (
    N1_LIMITS_GLOBAL, VOLTAGES_OFF_TEXT, active_overrides, current_setting, default_voltage_limits,
    loading_limits_text, overrides_text, setting_value, settings_snapshot, voltage_limits_text, voltages_assessed)
from ..pf.objects import grid_scope_text
from ..core.series import convergence_unknown_rows, has_time_variation, nonconverged_rows, unvalued_rows
from ..core.classification import N1_SEVERITY
from ..core.network_states import changing_stages, stage_label
from ..core.cases import (
    CASE_N0_SKIPPED, CONVERGED, N0_SKIPPED_TEXT, converged, critical_keys, evaluated_keys, find_reference, outage_cases)
from ..core.compare import STATUS_DEENERGIZED
from ..qds.effects import OUTAGE_APPLIED, OUTAGE_EFFECT, OUTAGE_NO_EFFECT, OUTAGE_UNCHECKED
from ..n1.describe import n1_steps_label


def _primary_counters(results):
    reference = find_reference(results)
    return reference.get('counters', {}) if reference else {}


def _quality(payload, check_id, check_name, status, message, affected_element='-'):
    """One row of the model quality page."""
    payload['ScriptedModelQuality'].append({'check_id': check_id, 'check_name': check_name, 'status': status,
                                            'message': message, 'affected_element': affected_element})


def _network_variation_quality(payload, results, stages):
    """Which expansion stages change the network inside the period the run looks at."""
    moments = [hour * 3600.0 for result in results for hour in result.get('hours') or ()]
    moments += [hour[1] for result in results for hour in (result.get('n1') or {}).get('hours') or ()]
    in_use = [stage for stage in stages or () if stage.get('active') is not False]
    if not in_use or not moments:
        return
    changing = changing_stages(in_use, moments)
    if not changing:
        _quality(payload, 'network_variations', 'Network variations', 'INFO',
                 '{} of active variations; none takes effect during the period.'.format(
                     _counted(len(in_use), 'expansion stage', 'expansion stages')))
        return
    named = ['{} from {}'.format(stage_label(stage), times_text([stage['time']])) for stage in changing]
    _quality(payload, 'network_variations', 'Network variations', 'WARNING',
             'The network changes during the period: {}. The n-1 contingencies cover the equipment of every state, and '
             'the flow estimate reads the network of each state. That PowerFactory applies the stages time step by time '
             "step inside its simulations is not verified.".format(clip_text('; '.join(named), 600)),
             clip_text(', '.join(stage_label(stage) for stage in changing), 200))


def _unconverged(results):
    """'' or how many of the finished calculations hold time steps PowerFactory did not report as converged."""
    found = sum(1 for result in results if nonconverged_rows(result))
    return ', {} with time steps not converged'.format(found) if found else ''


def _model_quality(payload, results, request=None):
    request = request or {}
    ok = converged(results)
    total_series = sum((len(r['by_category'][c]) for r in ok for c, _, _, _ in CATEGORY_LABELS))
    simulated = [result for result in results if result['status'] != CASE_N0_SKIPPED]
    cases_ok = bool(simulated) and len(ok) == len(simulated) and all((any((result['by_category'][category] for category, _, _, _ in CATEGORY_LABELS)) for result in ok))
    if results and not simulated:
        _quality(payload, 'cases', 'Evaluated cases', 'INFO', N0_SKIPPED_TEXT)
    else:
        _quality(payload, 'cases', 'Evaluated cases', 'PASS' if cases_ok else 'FAIL',
                 '{} of {} calculation(s) finished{}; {} result series.'.format(
                     len(ok), len(simulated), _unconverged(ok), total_series))
    for result in simulated:
        if result['status'] != CONVERGED:
            _quality(payload, 'case_' + result['id'], 'Calculation ' + result['id'], 'FAIL',
                     result['message'] or 'Calculation did not converge.', result['name'])
    plans = request.get('cases') or []
    blocked = [plan for plan in plans if plan['status'] != PLAN_READY]
    if plans:
        _quality(payload, 'case_configuration', 'Planning cases', 'WARNING' if blocked else 'PASS',
                 '{} defined ({}); {} ready, {} not calculated{}.'.format(
                     _counted(len(plans), 'case', 'cases'), request.get('source_text', ''), len(plans) - len(blocked), len(blocked),
                     '; {} excluded from the calculation in the case manager'.format(len(request['disabled'])) if request.get('disabled') else ''),
                 ', '.join(plan['name'] for plan in blocked) or '-')
    for number, warning in enumerate(request.get('warnings') or (), 1):
        label = 'Planning cases' if warning == (request.get('config') or {}).get('migration_note') else 'Fixed outages'
        _quality(payload, 'request_warning_{}'.format(number), label, 'WARNING', warning)
    for plan in plans:
        for warning in plan.get('warnings', ()):
            _quality(payload, 'case_warning_' + plan['id'], 'Case ' + plan['name'], 'WARNING', warning, plan['name'])
    cases = outage_cases(results)
    partial = [case for case in cases if (case.get('assessment') or {}).get('coverage') is not None and case['assessment']['coverage'] < COVERAGE_COMPLETE]
    if cases:
        _quality(payload, 'coverage', 'Outage window coverage', 'WARNING' if partial else 'PASS',
                 '{} of {} case(s) have result rows for less than the complete outage time (window outside the simulated period or between time steps).'.format(len(partial), len(cases)) if partial
                 else 'Every outage window of every calculated case is covered by result rows.',
                 ', '.join(case['name'] for case in partial) or '-')
        spilled = [case for case in cases if (case.get('assessment') or {}).get('spill_rows')]
        late = [case for case in spilled if case['assessment'].get('spill_after_end')]
        if late:
            _quality(payload, 'outage_end', 'Time step at the end of an outage', 'INFO',
                     '{} case(s) still differ from Reference at the time step at which an outage ends, and at no other time step outside '
                     'the windows: PowerFactory switches the equipment on again one time step later. This step was assessed as '
                     'well.'.format(len(late)), ', '.join(case['name'] for case in late))
        spilled = [case for case in spilled if case not in late]
        _quality(payload, 'outside_window', 'Effect outside the outage windows', 'WARNING' if spilled else 'PASS',
                 '{} case(s) differ from Reference outside their outage windows; these time steps were assessed as well. Check whether PowerFactory applies the windows shifted or a switching state outlasts the outage.'.format(len(spilled)) if spilled
                 else 'No {}case differs from Reference outside its outage windows.'.format('other ' if late else ''),
                 ', '.join(case['name'] for case in spilled) or '-')
    for category, label, singular, plural in CATEGORY_LABELS:
        evaluated = len(evaluated_keys(results, category))
        exceeded = len(critical_keys(results, category))
        message = '{} evaluated; {} the limit in at least one case.'.format(_counted(evaluated, singular, plural), _counted(exceeded, 'exceeds', 'exceed')) if evaluated else 'No {} evaluated.'.format(singular)
        status = 'PASS' if evaluated else 'WARNING'
        if results and not simulated:
            status, message = 'INFO', N0_SKIPPED_TEXT
        if category == 'voltage' and not voltages_assessed():
            status, message = 'INFO', VOLTAGES_OFF_TEXT
        _quality(payload, 'series_' + category, label, status, message,
                 _counted(exceeded, singular, plural) if exceeded else '-')
    for check, title, rows_of, text in (
            ('nonconverged', 'Load flow not converged', nonconverged_rows,
             'Time steps PowerFactory flags as not converged ({}) are left out of the assessment and of the comparison '
             'with Reference'.format(NONCONVERGED_VARIABLE)),
            ('convergence_unknown', 'Convergence not recorded', convergence_unknown_rows,
             'Time steps without a value of the convergence flag {} are left out of the assessment; their convergence '
             'is unknown, the result is incomplete'.format(NONCONVERGED_VARIABLE)),
            ('unvalued_steps', 'Converged steps without values', unvalued_rows,
             'Time steps PowerFactory reports as converged, where no line or transformer has a loading value: no '
             'measurement, the result is incomplete there')):
        found = [(_result_name(result), len(rows_of(result)), len(result.get('labels') or ()))
                 for result in converged(results) if rows_of(result)]
        if found:
            _quality(payload, check, title, 'WARNING', '{}: {}.'.format(text, '; '.join(
                '{} {} of {}'.format(name, _counted(count, 'step', 'steps'), total) for name, count, total in found)),
                ', '.join(name for name, _count, _total in found))
    counters = _primary_counters(results)
    if (counters.get('dc_nodes') or counters.get('internal_nodes') or counters.get('deenergized_nodes')
            or counters.get('deenergized_steps')):
        _quality(payload, 'voltage_data', 'Voltage data', 'INFO',
                 'Reference: {}, {} and {} left out; {} below {} p.u. count as de-energised, not as a voltage '
                 'value.'.format(
                     _counted(counters.get('dc_nodes', 0), 'DC node', 'DC nodes'),
                     _counted(counters.get('internal_nodes', 0), 'internal station node', 'internal station nodes'),
                     _counted(counters.get('deenergized_nodes', 0), 'node without voltage', 'nodes without voltage'),
                     _counted(counters.get('deenergized_steps', 0), 'time step', 'time steps'), format_limit(setting_value('energized_min_pu'))))
    if counters.get('partial_series') or counters.get('unvalued_branches'):
        _quality(payload, 'operation_data', 'Time-dependent operation', 'INFO',
                 'Reference: {} with values only during part of the period ({} without a loading value) and {}: '
                 'equipment not in operation then (expansion or switching stages). Assessed only where it has a value, '
                 'never counted as 0; the n-1 comparison leaves those times out as well.'.format(
                     _counted(counters.get('partial_series', 0), 'series', 'series'),
                     _counted(counters.get('loading_gap_steps', 0), 'time step', 'time steps'),
                     _counted(counters.get('unvalued_branches', 0), 'line or transformer without any loading value',
                              'lines or transformers without any loading value')))
    cut_cases = [(case['name'], sum(1 for category in LOADING_CATEGORIES for record in case['comparison'].get(category, ())
                                    if record['status'] == STATUS_DEENERGIZED)) for case in cases if case.get('comparison')]
    cut_cases = [(name, count) for name, count in cut_cases if count]
    if cut_cases:
        _quality(payload, 'cut_off', 'Branches without a value only in a case', 'WARNING',
                 '; '.join('{}: {}'.format(name, _counted(count, 'line or transformer', 'lines or transformers'))
                           for name, count in cut_cases) + '. They have a value in Reference at the same time: the '
                 'case cuts them off (DE-ENERGISED); check the network state of the case.',
                 ', '.join(name for name, _ in cut_cases))
    dark_cases = [(case['name'], sum(1 for record in case['comparison']['voltage'] if record['status'] == STATUS_DEENERGIZED)) for case in cases if case.get('comparison')]
    dark_cases = [(name, count) for name, count in dark_cases if count]
    if dark_cases:
        _quality(payload, 'deenergized', 'Nodes de-energised by a case', 'WARNING',
                 '; '.join('{}: {}'.format(name, _counted(count, 'node', 'nodes')) for name, count in dark_cases)
                 + '. They are reported separately and are no voltage value.')
    varying = sum((1 for r in ok for c, _, _, _ in CATEGORY_LABELS for item, _ in r['by_category'][c] if has_time_variation(item)))
    without_n0 = bool(results) and not simulated
    _quality(payload, 'time_variation', 'Time variation', 'PASS' if varying else 'INFO' if without_n0 else 'WARNING',
             '{} of {} series change over the simulation period.'.format(varying, total_series) if varying
             else N0_SKIPPED_TEXT if without_n0 else 'All {} series are constant; check QDS profiles and result recording.'.format(total_series))
    reference = find_reference(results)
    _quality(payload, 'reference_comparison', 'Reference comparison',
             'PASS' if reference is not None else 'INFO' if without_n0 else 'WARNING',
             'Every case is compared with Reference at the same time step; deltas compare each element with itself.' if reference is not None
             else N0_SKIPPED_TEXT if without_n0 else 'No converged reference case; violations cannot be split into new and pre-existing.')
    _quality(payload, 'qds_mode', 'Calculation period', 'INFO', qds_mode_text(request))
    _network_variation_quality(payload, results, request.get('network_stages'))
    if request.get('ignored_variation_names'):
        _quality(payload, 'network_variations_ignored', 'Network variations ignored', 'INFO',
                 'No network state of their own, as chosen in the case manager (PowerFactory still applies them): '
                 '{}.'.format(clip_text(', '.join(request['ignored_variation_names']), 600)))
    n1_kinds = {result['n1'].get('kind') for result in results if result.get('n1', {}).get('status') == 'EVALUATED'}
    if n1_kinds:
        _quality(payload, 'security_scope', 'Assessment scope', 'WARNING',
                 'N-0 assessment of the planned network states and {} with the contingency analysis Outage Assessment '
                 'defines, at the {} inside the outage windows (rows n-1 below). This is no proof of n-1 security; '
                 'security of supply, protection coordination and safe isolation are not assessed.'.format(
                     "(n-1)' against n-1" if N1_PRIME in n1_kinds else
                     "(n-1)' without n-1" if N1_PRIME_ALONE in n1_kinds else 'the n-1 reference', n1_steps_label()))
    else:
        _quality(payload, 'security_scope', 'Assessment scope', 'WARNING',
                 'N-0 assessment of the planned network states. N-1 security, security of supply, protection coordination and safe isolation are not assessed.')
    _quality(payload, 'limit_loading', 'Loading limit', 'INFO', loading_limits_text())
    _quality(payload, 'limit_voltage', 'Voltage limits', 'INFO', voltage_limits_text())
    # The settings the assessment actually used, i.e. the active ones.
    snapshot = settings_snapshot(active_overrides())
    _quality(payload, 'network_scope', 'Network scope', 'INFO', 'Assessed equipment: {}. Contingencies: {}'.format(
        grid_scope_text(), (request or {}).get('contingency_scope') or 'not read in this run.'))
    _quality(payload, 'settings', 'Settings', 'INFO' if not snapshot['overrides'] else 'WARNING',
             'Settings {}, classification rules {}: {}. Stored provisionally in the case configuration file.'.format(
                 snapshot['settings_version'], snapshot['classification_version'], overrides_text(snapshot['overrides'])))
    outage_quality(payload, results)
    persistence_quality(payload, results)
    n1_quality(payload, results)
    method_quality(payload, results, request)


QDS_TIME_BASE_TEXT = ('Every run covers the same QDS period with the ComStatsim time step; Outage Assessment adds no '
                      'time step and changes no time step.')


def qds_mode_text(request=None):
    """How the QDS period of the run was set, for the quality page and the evidence chapter."""
    period = (request or {}).get('qds_run_period')
    return '{} {}'.format(period, QDS_TIME_BASE_TEXT) if period else QDS_TIME_BASE_TEXT


def outage_quality(payload, results):
    """One Model Quality row per case: did each of its planned outages take effect in the results?"""
    for result in results:
        checks = result.get('outage_checks')
        if not checks:
            continue
        doubtful = [(name, status) for name, status, _ in checks if status in (OUTAGE_NO_EFFECT, OUTAGE_UNCHECKED)]
        counts = ', '.join('{} {}'.format(sum(1 for _, found, _ in checks if found == status), status)
                           for status in (OUTAGE_APPLIED, OUTAGE_EFFECT, OUTAGE_NO_EFFECT, OUTAGE_UNCHECKED)
                           if any(found == status for _, found, _ in checks))
        detail = '; '.join('{}: {}'.format(clip_text(name, 40), status) for name, status in doubtful[:3])
        _quality(payload, 'outages_' + result['id'], 'Outages applied ' + result['id'],
                 'WARNING' if doubtful else 'PASS', counts + ('. ' + detail + '.' if detail else '.'), result['id'])


def persistence_quality(payload, results):
    """One Model Quality row per case whose outages stay in effect after their windows."""
    for result in results:
        lasting = [entry for entry in result.get('outage_persistence') or () if entry[1]]
        if lasting:
            _quality(payload, 'outages_after_' + result['id'], 'Outage in effect after its window ' + result['id'],
                     'WARNING', '; '.join('{}: {:g} h after its window end{}'.format(
                         clip_text(name, 40), stretch, ', until the end of the period' if not back else '')
                         for name, stretch, _total, _until, back in lasting[:3])
                     + '. The switching state persists in the QDS; time steps after the window are assessed as '
                       'effect outside the window.', result['id'])


def n1_quality(payload, results):
    """One Model Quality row per case with an n-1 entry."""
    for result in results:
        entry = result.get('n1')
        if not entry:
            continue
        if entry['status'] != 'EVALUATED':
            _quality(payload, 'n1_' + result['id'], 'n-1 ' + result['id'], 'WARNING',
                     'Not evaluated: {}'.format(entry['reason']), result['id'])
            continue
        counts = entry['comparison']['counts']
        worst = sorted((item['worst'] for item in entry['comparison']['elements'].values()),
                       key=lambda item: N1_SEVERITY.index(item['status']))
        caused = [item for item in worst if item['status'] in ('NEW', 'WORSENED')] if entry['kind'] == N1_PRIME else []
        status = 'FAIL' if caused else 'WARNING' if entry.get('incomplete') or any(counts.get(key) for key in ('FAILED', 'NOT_EVALUATED', 'NOT_COMPARABLE')) else 'PASS'
        detail = '; '.join('{} {} ({}, contingency {})'.format(item['status'], clip_text(_element_name(item, entry), 40),
                                                                 item['identity']['quantity'], clip_text(item['contingency_name'], 40))
                           for item in caused[:3])
        _quality(payload, 'n1_' + result['id'], 'n-1 ' + result['id'], status,
                 '{} at {} study time(s), {} contingencies.{}'.format(entry['summary'], entry['times'], entry['contingencies'],
                                                                     ' Caused: ' + detail + '.' if detail else ''), result['id'])


def method_quality(payload, results, request=None):
    """What the figures after a contingency rest on: the load flow, the limits, and what is not read at all."""
    entries = [(_result_name(result), result['n1']) for result in results
               if (result.get('n1') or {}).get('status') == 'EVALUATED']
    if not entries:
        return

    def row(check, name, status, message, affected_element='-'):
        _quality(payload, 'method_' + check, 'Method and limits: ' + name, status, message, affected_element)

    screened = {}
    for case_name, entry in entries:
        method = entry.get('method') or N1_METHOD_FULL
        if method != N1_METHOD_FULL:
            screened.setdefault(method, []).append(case_name)
    if not screened:
        row('calculation', 'load flow after a contingency', 'INFO',
            'AC load flow for every contingency at every study time; Outage Assessment sets the contingency analysis '
            'to AC.')
    for method, names in screened.items():
        row('calculation', 'load flow after a contingency', 'WARNING',
            'Calculation method not verified: {} picks the contingencies that are calculated in AC. The others have no '
            'AC result, their voltages are not assessed, and one that would not converge in AC is not '
            'seen.'.format(N1_METHOD_NAMES.get(method, method)), ', '.join(names))
    if voltages_assessed():
        row('voltage_limits', 'voltage limits after a contingency', 'WARNING',
            "PowerFactory's post-fault voltage limits are not read. After a contingency the band {:g} to {:g} p.u. is "
            'applied; confirm that it holds after a fault.'.format(*default_voltage_limits()))
    else:
        row('voltage_limits', 'voltage limits after a contingency', 'INFO', VOLTAGES_OFF_TEXT)
    if current_setting('n1_limit_mode') == N1_LIMITS_GLOBAL:
        row('rating', 'thermal rating after a contingency', 'WARNING',
            'Every loading is judged against {} % (your setting). Which rating the loading of PowerFactory relates to '
            'is not verified.'.format(format_limit(current_setting('n1_limit_global'))))
    else:
        row('rating', 'thermal rating after a contingency', 'WARNING',
            'Loadings are judged against 100 % of the rating PowerFactory relates them to; that this is the '
            'post-fault rating is not verified.')
    row('islanding', 'islands and unsupplied load', 'WARNING',
        'Not verified: how the contingency analysis treats islands and unsupplied load is not read, and neither is '
        'assessed. A node without voltage counts as de-energised, not as a voltage value.')
    row('remedial', 'remedial actions and time phases', 'WARNING',
        'Not verified: load shedding, remedial actions and post-fault time phases set in PowerFactory are not read. '
        'They can change the calculated result.')


def _element_name(item, entry):
    element = item['identity']['element']
    return entry['comparison']['elements'].get((element, item['identity']['quantity']), {}).get('name', element)
