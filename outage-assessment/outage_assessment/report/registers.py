"""Time criticality, settings of the assessment and origin of the results."""

from __future__ import annotations

from ..config import LEVEL_N0, N1_NOT_CALCULATED, N1_PRIME, N1_PRIME_ALONE, REFERENCE_ID, n1_wanted
from ..contract import CASE_SLOTS, series_name_field, series_value_field
from ..values import _result_name
from ..settings import (
    CATEGORY_CALCULATION, NOT_VERIFIED, SETTINGS, SOURCE_POWERFACTORY, active_overrides, setting_text,
    default_voltage_limits, settings_snapshot, voltages_assessed)
from ..pf.objects import object_key, object_name
from ..core.cases import find_reference, outage_cases
from ..core.judgement import critical_steps
from ..core.series import unusable_rows, unvalued_rows
from .texts import _n1_cases, _time_text
from .elements import _block_rows, _prime_columns


def _time_criticality(payload, results, notes):
    """H09: distinct critical elements per actual study time; n-1 when the contingency analysis ran, otherwise n-0.

    n-1: the n-1 reference and (n-1)' over every scenario, per scenario E =
    critical elements, C = critical contingencies, at every assessed study
    time. n-0 (no n-1 in the run): Reference and every case over the QDS time
    steps; the table lists the steps where a case changes the critical
    elements against Reference, the chart the whole period. A step without a
    usable result has no number of critical elements: it is not assessed.
    """
    if _n1_cases(results):
        _n1_time_criticality(payload, results, notes)
    else:
        _n0_time_criticality(payload, results, notes)


def _n1_time_criticality(payload, results, notes):
    columns = _prime_columns(results)
    compared = any(entry['statistics']['level'] != N1_PRIME_ALONE for _order, _case, entry in _n1_cases(results))
    per_time = {}
    for order, case, entry in _n1_cases(results):
        stats = entry['statistics']
        prime = stats['level'] == N1_PRIME
        alone = stats['level'] == N1_PRIME_ALONE
        for row in stats['time_criticality']:
            found = per_time.setdefault(row['time'], {'reference': set(), 'scenario': set(), 'caused': set(), 'cases': {}})
            if not alone:
                found['reference'] |= row['reference_set'] if prime else row['critical_set']
            if prime or alone:
                found['scenario'] |= row['critical_set']
                found['caused'] |= row['caused_set']
                found['cases'][case['id']] = row
    entries = []
    for moment in sorted(per_time):
        found = per_time[moment]
        payload['ScriptedTimeCriticality'].append({
            'time_label': _time_text(moment), 'timestamp': float(moment), 'chart_title': 'Distinct critical elements per study time',
            'unit': 'elements', series_name_field(0): 'n-1 reference',
            series_value_field(0): float(len(found['reference'])) if compared else None,
            series_name_field(1): "(n-1)' all scenarios", series_value_field(1): float(len(found['scenario']))})
        texts = {}
        for case_id, _name in columns:
            row = found['cases'].get(case_id)
            texts[case_id] = ('E {} · C {}'.format(row['critical_elements'], row['critical_contingencies'])
                              if row is not None else 'not assessed')
        entries.append((_time_text(moment), str(len(found['reference'])) if compared else N1_NOT_CALCULATED, texts,
                        1 if found['caused'] else 2 if found['scenario'] or found['reference'] else 0))
    _block_rows(payload, 'ScriptedTimeMatrix', columns, entries, CASE_SLOTS)
    notes['times'] = len(per_time)


def _n0_time_criticality(payload, results, notes):
    reference = find_reference(results)
    cases = outage_cases(results)
    if reference is None or not reference.get('labels'):
        notes['times'] = 0
        return
    # Kept before the value arrays were released; computed here when they are still in memory.
    steps = {case['id']: case['critical_steps'] if 'critical_steps' in case else critical_steps(case)
             for case in [reference] + cases}
    unusable = {case['id']: unusable_rows(case) for case in [reference] + cases}
    unvalued = {case['id']: unvalued_rows(case) for case in [reference] + cases}
    labels, hours = reference['labels'], reference.get('hours') or []
    count = len(labels)

    def critical(result_id, row):
        """The critical elements of a time step; None where they are not known."""
        found = steps[result_id].get(row, set())
        return None if row in unusable[result_id] or (not found and row in unvalued[result_id]) else found

    def number(found):
        return None if found is None else float(len(found))
    # The chart: one point for every time step of the period.
    for row in range(count):
        found = [critical(case['id'], row) for case in cases]
        payload['ScriptedTimeCriticality'].append({
            'time_label': labels[row], 'timestamp': float(hours[row] * 3600.0 if row < len(hours) else row),
            'chart_title': 'Distinct critical elements per QDS time step (n-0)', 'unit': 'elements',
            series_name_field(0): 'Reference (n-0)', series_value_field(0): number(critical(REFERENCE_ID, row)),
            series_name_field(1): 'all cases (n-0)', series_value_field(1): None if None in found else number(set().union(*found))})
    # The table: every time step where a case has other critical elements than Reference, or only one of them is known.
    columns = [(case['id'], case['name']) for case in cases]
    entries = []
    for row in range(count):
        ref = critical(REFERENCE_ID, row)
        found = {case['id']: critical(case['id'], row) for case in cases}
        if all(elements == ref for elements in found.values()):
            continue
        caused = ref is not None and any(elements and elements - ref for elements in found.values())
        texts = {case_id: 'not assessed' if elements is None else 'E {}'.format(len(elements))
                 for case_id, elements in found.items()}
        entries.append((labels[row], 'not assessed' if ref is None else str(len(ref)), texts, 1 if caused else 2))
    _block_rows(payload, 'ScriptedTimeMatrix', columns, entries, CASE_SLOTS)
    notes['times'] = count


def _assessment_settings(payload, request=None):
    """H10/D12: every setting of the run with its value, unit, origin and whether it is applied.

    Without n-1 in the run the n-1 filters are not used, and the read-only settings of the contingency analysis
    are one row instead of one row each.
    """
    snapshot = settings_snapshot(active_overrides())
    n1 = n1_wanted((request or {}).get('assessments'))
    order = 0
    skipped = False
    for setting in SETTINGS:
        key = setting['key']
        if key not in snapshot['values']:
            if not n1:
                skipped = True
                continue
            value, origin, status = NOT_VERIFIED, setting['source'], 'not applied (' + NOT_VERIFIED + ')'
            if key == 'post_fault_voltage' and voltages_assessed():
                value = 'not read from PowerFactory'
                status = "not applied: n-1/(n-1)' use the voltage band {:g} to {:g} p.u.".format(*default_voltage_limits())
        else:
            value, origin = setting_text(key, snapshot['values'][key]), snapshot['sources'][key]
            if not n1 and 'n-0' not in setting['applies']:
                status = 'not used: n-1 not calculated'
            else:
                status = ('applied' if setting['category'] != CATEGORY_CALCULATION or 'n-0' in setting['applies']
                          else 'applied to the n-1 run')
        order += 1
        payload['ScriptedAssessmentSettings'].append({
            'row_order': order, 'section': setting['section'], 'setting_key': key, 'label': setting['label'],
            'value_text': value, 'unit': setting.get('unit') or '-', 'origin': origin, 'status': status})
    if skipped:
        payload['ScriptedAssessmentSettings'].append({
            'row_order': order + 1, 'section': 'Contingency analysis', 'setting_key': 'contingency_analysis',
            'label': 'Settings of the contingency analysis', 'value_text': 'n-1 not calculated in this run', 'unit': '-',
            'origin': SOURCE_POWERFACTORY, 'status': 'not used'})


def _result_provenance(payload, results):
    """H10/D12: every result object the report rests on, with its PowerFactory path where it is known."""
    order = 0
    for result in results:
        order += 1
        payload['ScriptedResultProvenance'].append({
            'row_order': order,
            'level': LEVEL_N0,
            'case_name': _result_name(result),
            'object_name': result.get('result_object') or '-',
            'object_path': result.get('result_path') or '-',
            'content_text': '{} QDS time steps'.format(len(result.get('labels') or ())),
            'status': result['status'],
        })
    for _order, case, entry in _n1_cases(results):
        for kind, obj in entry.get('result_objects') or ():
            order += 1
            payload['ScriptedResultProvenance'].append({
                'row_order': order,
                'level': kind,
                'case_name': case['name'],
                'object_name': object_name(obj) if obj is not None else 'read at once (not kept)',
                'object_path': object_key(obj) if obj is not None else '-',
                'content_text': '{} study times requested'.format(len(entry.get('requested_times') or ())),
                'status': 'EVALUATED',
            })
