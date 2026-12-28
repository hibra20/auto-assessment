"""n-1 and (n-1)' calculation of one planning case."""

from __future__ import annotations

import pickle

from ..config import (
    N1_ESTIMATE_ONLY_TEXT, N1_METHOD_E, N1_METHOD_FULL, N1_METHOD_NAMES, N1_METHOD_P, N1_METHOD_SERIES, N1_PRIME,
    N1_PRIME_ALONE, N1_REFERENCE, n1_prime_alone)
from ..version import PUBLISHER_VERSION
from ..settings import current_setting
from ..pf.restore import StateRestoreError
from ..core.operation import outage_windows
from .contingencies import contingency_equipment, cut_off_by_state, n1_filter_text
from .describe import (
    N1_ONLY_MARK, N1_ONLY_TEXT, N1_WORST_TIME_MARK, n1_steps_label, n1_study_times, reported_mark, sweep_parts)
from .sweep import (
    N1_ADDED_SUFFIX, N1_RETRY_SUFFIX, N1_SCREEN_SHARE_P, N1_SCREEN_STEP, _limits_text, joined_sweeps, keep_copy,
    retry_nonconverged, run_n1_blocks, screening_start, still_failed)
from .load import _rows_of, load_n1
from .screening import _case_targets, calculate_screened_out
from .worst_time import calculate_further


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
    if method == N1_METHOD_SERIES:
        # Nothing is calculated in AC and nothing falls back to AC: what was asked for is an estimate.
        levels = [] if alone else [(N1_REFERENCE, background)]
        if prime:
            levels.append((N1_PRIME, background | {record['key'] for record in plan['members']}))
        kind = N1_PRIME_ALONE if alone else N1_PRIME if prime else N1_REFERENCE
        try:
            found = screen(method, times, levels, plan)
        except StateRestoreError:
            raise
        except Exception as exc:
            return {'status': 'NOT EVALUATED', 'times': 0, 'kind': kind,
                    'reason': 'the DC time series failed: {}'.format(exc)}
        return {'status': 'NOT EVALUATED', 'times': 0, 'kind': kind, 'method': method, 'reason': N1_ESTIMATE_ONLY_TEXT,
                'dc_series': found}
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
    if selection is not None:       # the flow estimate: only the study times it selected are calculated
        mark += N1_WORST_TIME_MARK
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

    def chosen_only(found):
        """A sweep of the selected study times still stands for every study time of the windows."""
        return dict(found, window_times=list(times), chosen_times=True) if selection is not None else found

    def reference_sweep(chosen, chosen_by, mark_of_it):
        key = (tuple(times), method, None if chosen is None else tuple(
            (moment, tuple(sorted(chosen.get(moment) or ()))) for moment in times))
        found = references.get(key)
        if found is None:
            named = (keep[0], keep[1] + '_N1', mark_of_it.format('n-1')) if keep else None
            first = run_n1_blocks(command, times if selection is None else sorted(chosen), grid[2], background, records,
                                  excluded, 'the n-1 reference of ' + label, named, notify, method, chosen, chosen_by,
                                  single=selection is not None)
            found = references[key] = chosen_only(retry_nonconverged(
                command, first, grid[2], background, records, excluded, 'the n-1 reference of ' + label, named,
                notify, method))
        elif keep:
            found = _copy_reference(found, keep[0], keep[1] + '_N1', mark_of_it.format('n-1'))
        return found

    def scenario_sweep(absolute=None):
        named = (keep[0], keep[1] + '_N1P', mark.format("(n-1)'")) if keep else None
        first = run_n1_blocks(command, times if selection is None else sorted(selection), grid[2], active, records,
                              excluded, "the (n-1)' scenario of " + label, named, notify, method, selection,
                              absolute=absolute, single=selection is not None)
        return chosen_only(retry_nonconverged(command, first, grid[2], active, records, excluded,
                                              "the (n-1)' scenario of " + label, named, notify, method))

    def further_times(entry):
        """What did not converge at the worst study time of its topology is calculated at the next-worst one."""
        sides = [(name, keys, suffix, kind, what) for name, keys, suffix, kind, what in (
            ('reference', background, '_N1', 'n-1', 'the n-1 reference of '),
            ('scenario', active, '_N1P', "(n-1)'", "the (n-1)' scenario of ")) if entry[name] is not None]

        def run(wanted):
            failed = {}
            for name, keys, suffix, kind, what in sides:
                found = entry[name]
                named = (keep[0], keep[1] + suffix, mark.format(kind)) if keep else None
                first = run_n1_blocks(command, sorted(wanted), grid[2], keys, records, excluded, what + label, named,
                                      notify, method, wanted, 'not converged so far, calculating', single=True,
                                      first=len(sweep_parts(found)) + 1)
                more = retry_nonconverged(command, first, grid[2], keys, records, excluded, what + label, named, notify,
                                          method, len(sweep_parts(found['retry'])) + 1 if found.get('retry') else 1)
                entry[name] = joined_sweeps(found, more)
                for moment, names in still_failed(more).items():
                    failed.setdefault(moment, set()).update(names)
            return failed

        failed = {}
        for name, *_ in sides:
            for moment, names in still_failed(entry[name]).items():
                failed.setdefault(moment, set()).update(names)
        calculate_further(selection, failed, run)
        levels = ([] if alone else [N1_REFERENCE]) + ([N1_PRIME] if prime else [])     # the order of the sides
        entry['estimate_trace'] = [dict(group, level=levels[group['side']]) for group in selection.groups]

    qds_steps = int(round((grid[1] - grid[0]) / grid[2])) if grid[1] is not None else None
    if alone:
        entry = {'status': 'CALCULATED', 'times': len(times), 'reference': None, 'scenario': scenario_sweep(),
                 'kind': N1_PRIME_ALONE, 'only_critical': False, 'method': method, 'off': off, 'cut_off': cut_off,
                 'qds_steps': qds_steps}
        if selection is not None:
            further_times(entry)
        return entry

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
        # With the flow estimate, at its study times only: (n-1)' has no result at the others.
        wanted = targets if selection is None else {moment: targets.get(moment, set()) for moment in data['times']}
        reference = reference_sweep(wanted, "(n-1)' is critical for", mark + N1_ONLY_MARK)
    entry = {'status': 'CALCULATED', 'times': len(times), 'reference': reference, 'scenario': None,
             'kind': N1_PRIME if prime else N1_REFERENCE, 'only_critical': targets is not None,
             'method': method, 'off': off, 'cut_off': cut_off, 'qds_steps': qds_steps}
    if prime:
        entry['scenario'] = scenario if only else scenario_sweep(screening_start(reference))
        if method == N1_METHOD_P and targets is None:
            keeps = [(keep[0], keep[1] + suffix + N1_ADDED_SUFFIX, mark.format(kind)) if keep else None
                     for suffix, kind in (('_N1', 'n-1'), ('_N1P', "(n-1)'"))]
            entry['reference'], entry['scenario'] = calculate_screened_out(
                command, equipment, (entry['reference'], entry['scenario']), grid[2], (background, active), records, windows,
                excluded, ('the n-1 reference of ' + label, "the (n-1)' scenario of " + label), keeps, notify)
    if selection is not None:
        further_times(entry)
    return entry


def _copy_reference(reference, study_case, name, mark):
    """The shared n-1 reference under this case's name too, so that the case can be evaluated again later."""
    parts = []
    for number, part in enumerate(sweep_parts(reference), 1):
        if part.get('kept') is not None:
            copied = keep_copy(study_case, part['kept'], name if number == 1 else '{}_{}'.format(name, number),
                               mark + reported_mark(part.get('reported')) + _limits_text(part.get('recording_limits') or {}, part.get('screening')) + '; '
                               + n1_filter_text())
            part = dict(part, kept=copied) if copied is not None else part
        parts.append(part)
    copy = dict(reference, parts=parts) if 'parts' in reference else parts[0]
    if reference.get('retry'):
        copy = dict(copy, retry=_copy_reference(reference['retry'], study_case, name + N1_RETRY_SUFFIX, mark))
    return copy
