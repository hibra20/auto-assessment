"""n-1 and (n-1)' calculation of one planning case."""

from __future__ import annotations

import pickle

from ..config import (
    N1_METHOD_E, N1_METHOD_FULL, N1_METHOD_NAMES, N1_METHOD_P, N1_PRIME, N1_PRIME_ALONE, N1_REFERENCE, n1_prime_alone)
from ..version import PUBLISHER_VERSION
from ..settings import current_setting
from ..pf.restore import StateRestoreError
from ..core.operation import outage_windows
from .contingencies import contingency_equipment, cut_off_by_state, n1_filter_text
from .describe import (
    N1_ONLY_MARK, N1_ONLY_TEXT, n1_steps_label, n1_study_times, screening_limits_text, sweep_parts)
from .sweep import (
    N1_ADDED_SUFFIX, N1_RETRY_SUFFIX, N1_SCREEN_SHARE_P, N1_SCREEN_STEP, _limits_text, _screening_limit, keep_copy,
    retry_nonconverged, run_n1_blocks, screening_start)
from .load import _rows_of, load_n1
from .screening import _case_targets, calculate_screened_out


def calculate_n1_case(command, plan, request, records, grid, excluded, prime, references, keep=None, label=None,
                      notify=None, screen=None):
    """Phase 1 for one planning case: n-1 (fixed outages only) and, when `prime`, (n-1)' (with the case's outages).
    With (n-1)' ticked and n-1 not, only (n-1)' is calculated.

    Both use the QDS steps inside the case's outage windows. `references`
    caches the n-1 sweep per set of study times, so cases with the same times
    share one reference calculation. `keep` = (study case, name prefix, text on
    the study) keeps every result as a copy named <prefix>_N1 and <prefix>_N1P
    (further window blocks with _2, _3, ...).
    """
    label = label or 'case ' + plan['id']
    times = n1_study_times([plan['windows'][record['key']] for record in plan['members']], grid)
    if not times:
        return {'status': 'NOT EVALUATED', 'reason': 'no {} lies inside the outage windows'.format(
            n1_steps_label()[:-1]), 'times': 0}
    mark = 'Outage Assessment {}; case {} {{}}; fingerprint {}{}'.format(
        PUBLISHER_VERSION, plan['id'], plan['fingerprint'], keep[2] if keep and len(keep) > 2 else '')
    background = {record['key'] for record in request['background']}
    alone = prime and n1_prime_alone(request.get('assessments'))
    method, selection = current_setting('n1_method'), None
    if method == N1_METHOD_E and screen is not None:
        sides = [] if alone else [background]
        sides += [background | {record['key'] for record in plan['members']}] if prime else []
        try:
            selection = screen(method, times, sides, plan)
        except StateRestoreError:
            raise
        except Exception as exc:  # whatever stops a screening, the full AC calculation still answers
            if notify:
                notify('WARNING: {} of {} failed, full AC is calculated instead: {}'.format(
                    N1_METHOD_NAMES[method], label, exc))
    if method == N1_METHOD_E and selection is None:
        method = N1_METHOD_FULL
    if method != N1_METHOD_FULL:
        mark += '; method ' + method
    if selection is not None:
        limit = _screening_limit()
        mark += screening_limits_text({'limit': limit, 'absolute': limit})
    if method == N1_METHOD_P and notify:
        notify('DC screening by PowerFactory: a contingency is calculated in AC when a loading reaches the absolute '
               'limit, or {:g} % of the limit and changes by {:g} against the base case.'.format(
                   100 * N1_SCREEN_SHARE_P, N1_SCREEN_STEP))
    only = prime and not alone and bool(current_setting('n1_only_critical'))
    active = background | {record['key'] for record in plan['members']}
    windows = plan.get('windows') or {}
    off = {level: outage_windows(records, keys, windows)
           for level, keys in ((N1_REFERENCE, background), (N1_PRIME, active))}
    equipment = contingency_equipment(command)
    cut_off = cut_off_by_state(equipment, off.values(), times)

    def reference_sweep(chosen, chosen_by, mark_of_it):
        key = (tuple(times), method, None if chosen is None else tuple(
            (moment, tuple(sorted(chosen.get(moment) or ()))) for moment in times))
        found = references.get(key)
        if found is None:
            named = (keep[0], keep[1] + '_N1', mark_of_it.format('n-1')) if keep else None
            first = run_n1_blocks(command, times, grid[2], background, records, excluded,
                                  'the n-1 reference of ' + label, named, notify, method, chosen, chosen_by)
            found = references[key] = retry_nonconverged(
                command, first, grid[2], background, records, excluded, 'the n-1 reference of ' + label, named,
                notify, method)
        elif keep:
            found = _copy_reference(found, keep[0], keep[1] + '_N1', mark_of_it.format('n-1'))
        return found

    def scenario_sweep(absolute=None):
        named = (keep[0], keep[1] + '_N1P', mark.format("(n-1)'")) if keep else None
        first = run_n1_blocks(command, times, grid[2], active, records, excluded, "the (n-1)' scenario of " + label,
                              named, notify, method, selection, absolute=absolute)
        return retry_nonconverged(command, first, grid[2], active, records, excluded,
                                  "the (n-1)' scenario of " + label, named, notify, method)

    if alone:
        return {'status': 'CALCULATED', 'times': len(times), 'reference': None, 'scenario': scenario_sweep(),
                'kind': N1_PRIME_ALONE, 'only_critical': False, 'method': method, 'off': off, 'cut_off': cut_off,
                'qds_steps': int(round((grid[1] - grid[0]) / grid[2])) if grid[1] is not None else None}

    scenario, targets = None, None
    if only:
        scenario = scenario_sweep()
        data = load_n1(scenario)
        targets = _case_targets(equipment, data, excluded, off[N1_PRIME], cut_off, method != N1_METHOD_FULL)
        scenario['held'] = pickle.dumps(data, pickle.HIGHEST_PROTOCOL)      # phase 2 does not read it again
        if notify and targets is None:
            notify('WARNING: {} is not applied to {}: the recording limits of the contingency analysis do not prove '
                   'the values they hold back, so n-1 is calculated for every contingency.'.format(N1_ONLY_TEXT, label))
        elif notify:
            notify('{}: {} of the {} contingency x study time cases of {} are critical or did not converge; n-1 is '
                   'calculated for them.'.format(N1_ONLY_TEXT, sum(map(len, targets.values())),
                                                 sum(len(_rows_of(data, moment)) for moment in data['times']), label))
    if targets is None:
        reference = reference_sweep(selection, 'the screening selected', mark)
    else:
        reference = reference_sweep(targets, "(n-1)' is critical for", mark + N1_ONLY_MARK)
    entry = {'status': 'CALCULATED', 'times': len(times), 'reference': reference, 'scenario': None,
             'kind': N1_PRIME if prime else N1_REFERENCE, 'only_critical': targets is not None,
             'method': method, 'off': off, 'cut_off': cut_off,
             'qds_steps': int(round((grid[1] - grid[0]) / grid[2])) if grid[1] is not None else None}
    if prime:
        entry['scenario'] = scenario if only else scenario_sweep(screening_start(reference))
        if method == N1_METHOD_P and targets is None:
            keeps = [(keep[0], keep[1] + suffix + N1_ADDED_SUFFIX, mark.format(kind)) if keep else None
                     for suffix, kind in (('_N1', 'n-1'), ('_N1P', "(n-1)'"))]
            entry['reference'], entry['scenario'] = calculate_screened_out(
                command, equipment, (entry['reference'], entry['scenario']), grid[2], (background, active), records, windows,
                excluded, ('the n-1 reference of ' + label, "the (n-1)' scenario of " + label), keeps, notify)
    return entry


def _copy_reference(reference, study_case, name, mark):
    """The shared n-1 reference under this case's name too, so that the case can be evaluated again later."""
    parts = []
    for number, part in enumerate(sweep_parts(reference), 1):
        if part.get('kept') is not None:
            copied = keep_copy(study_case, part['kept'], name if number == 1 else '{}_{}'.format(name, number),
                               mark + _limits_text(part.get('recording_limits') or {}, part.get('screening')) + '; '
                               + n1_filter_text())
            part = dict(part, kept=copied) if copied is not None else part
        parts.append(part)
    copy = dict(reference, parts=parts) if 'parts' in reference else parts[0]
    if reference.get('retry'):
        copy = dict(copy, retry=_copy_reference(reference['retry'], study_case, name + N1_RETRY_SUFFIX, mark))
    return copy
