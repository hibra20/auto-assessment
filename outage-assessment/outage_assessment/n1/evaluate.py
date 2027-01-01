"""Evaluation of the kept n-1 results of one planning case."""

from __future__ import annotations

import time

from .. import state as run_state
from ..config import N1_METHOD_FULL, N1_METHOD_P, N1_METHOD_NAMES, N1_PRIME, N1_PRIME_ALONE, N1_REFERENCE
from ..values import clip_text, times_text
from ..pf.objects import grid_scope_text, object_description, object_key, object_name
from ..core.operation import (
    analysed_contingencies, n1_hour_states, n1_not_in_operation, outage_windows, set_offline_from_n1, switched_off_by_case)
from ..core.comparison_n1 import n1_summary
from ..core.sweep_values import values_of_contingencies
from .contingencies import cut_off_by_state, drop_contingencies, n1_filter_text
from .describe import (
    N1_ONLY_DETAIL, N1_ONLY_MARK, N1_ONLY_TEXT, _n1_reference_text, n1_data_text, n1_method_of, raised_screening_text,
    reported_error, screening_gap_text, screening_limits_of, screening_text, sweep_parts)
from .sweep import N1_SCREEN_STEP, _all_parts, _screening_limit, retry_text
from .load import _rows_of, load_n1, load_sides
from .screening import n1_targets
from .worker import N1Calculation


def _matched_rows(data, other):
    """`data` without the contingencies that have no row in `other` at the same study time."""
    rows = {moment: _rows_of(other, moment) for moment in data['times']}
    return dict(
        data,
        times={moment: values_of_contingencies(values, rows[moment])
               for moment, values in data['times'].items()},
        present={moment: _rows_of(data, moment) & rows[moment] for moment in data['times']},
        absent={moment: {key for key in found if key[0] in rows.get(moment, ())}
                for moment, found in (data.get('absent') or {}).items()},
        nonconverged={moment: set(found) & rows.get(moment, set())
                      for moment, found in (data.get('nonconverged') or {}).items()})


def _method(entry, sweep):
    """The method of the case; a kept result names it in its description."""
    return entry.get('method') or next(
        (n1_method_of(part['kept']) for part in sweep_parts(sweep) if part.get('kept') is not None), N1_METHOD_FULL)


def _screening_notes(result, entry, first, second):
    """Say what the screening of the sweeps [(level, sweep)] left open under the present limits: 'details' and 'incomplete'."""
    found = [(level, [screening_limits_of(part) for part in sweep_parts(sweep)]) for level, sweep in first + second]
    raised = list(filter(None, (raised_screening_text(level, limits, N1_SCREEN_STEP) for level, limits in found)))
    limits = [each for _level, each_level in found for each in each_level]
    if entry.get('method'):     # just calculated: screened with the present limit
        limits = [each for each in limits if each]
    gap = screening_gap_text(limits, _screening_limit())
    gaps = raised + ([gap] if gap else [])
    if gaps:
        result['incomplete'] = '; '.join(gaps)
        result['details'] += ['WARNING: ' + text for text in gaps]


def _lost_times(data):
    return sorted(moment for moment in data.get('uncalculated') or () if moment in data['times'])


def _calculation_gaps(result, sides):
    """Mark the case as incomplete where PowerFactory failed at study times; `sides` = [(level, sweep, data)]."""
    gaps = []
    for level, sweep, data in sides:
        lost = _lost_times(data)
        if lost:
            gaps.append('PowerFactory calculated nothing for {} at {} of {} study times ({})'.format(
                level, len(lost), len(data['times']), clip_text(times_text(lost), 300)))
        for message in dict.fromkeys(filter(None, map(reported_error, _all_parts(sweep)))):
            gaps.append('PowerFactory reported an error for {}: {}'.format(level, message))
    if gaps:
        result['uncalculated'] = True
        result['details'] += ['WARNING: ' + gap for gap in gaps]
        result['incomplete'] = '; '.join(filter(None, [result.get('incomplete')] + gaps))


def _kept_definition(entry, contingencies, times):
    """{'defined', 'names', 'cut_off'} of a kept result, from the contingency analysis its contingencies belong to.

    {} when that analysis is no longer in the study case: then the contingencies with a row are all that is known.
    """
    for equipment in entry['analyses']:
        names = {object_key(outage): object_name(outage) for outage, _elements in equipment}
        if contingencies & names.keys():
            return {'defined': analysed_contingencies(equipment, entry.get('filtered_out') or {}), 'names': names,
                    'cut_off': cut_off_by_state(equipment, entry['off'].values(), times)}
    return {}


def _expected(defined, names, gone):
    """{contingency: name} of `defined` without those that are not in operation at any study time."""
    sets = set(gone.values())
    never = frozenset.intersection(*sets) if sets else frozenset()
    return {key: names.get(key, key) for key in sorted(defined) if key not in never}


def evaluate_n1_case(entry, plan, elements_of, run_id='', notify=None, wait=True, without_ref=False):
    """Phase 2 for one planning case: read the kept n-1 results and classify (n-1)' against n-1.

    Besides the comparison used by logs and model quality, the entry carries the
    statistics of the reporting core: 'statistics' (compare_scenario of the
    case, or of n-1 with itself when only n-1 was calculated) and
    'reference_statistics' (level_statistics of the n-1 reference), both over
    the study times inside the case's outage windows.

    With EXTERNAL_PROCESSES and wait=False a case whose results are read comes back as a PendingCase: its comparison runs
    in a second process while the next case is read. `without_ref`: the run has no n-0 reference that shows when equipment is
    not in operation, so the n-1 reference is asked.
    """
    if entry.get('status') != 'CALCULATED':
        return entry
    mark = [time.monotonic()]

    def step(text):
        """Say what starts now and how long the step before took; a large sweep takes minutes."""
        if notify:
            now = time.monotonic()
            notify('n-1 evaluation, {} ({:.0f} s since the step before).'.format(text, now - mark[0]))
            mark[0] = now

    # Without n-1 the (n-1)' sweep is the only one: it is read and summarised on its own.
    alone = entry['kind'] == N1_PRIME_ALONE
    side, sweep = (N1_PRIME, entry['scenario']) if alone else (N1_REFERENCE, entry['reference'])
    compared = entry['kind'] == N1_PRIME and entry.get('scenario') is not None
    step('reading the {}'.format(side + ' results' if alone or not compared else "n-1 reference and the (n-1)' scenario"))
    if compared:
        reference, scenario = load_sides(sweep, entry['scenario'])
        scenario, _ = drop_contingencies(scenario, entry.get('filtered_out') or {})
    else:
        reference, scenario = load_n1(sweep), None
    if not reference['elements'] and not (scenario or {}).get('elements') and (
            reference.get('outside_scope') or _method(entry, sweep) == N1_METHOD_FULL):
        return {'status': 'NOT EVALUATED', 'times': 0, 'kind': entry['kind'],
                'reason': 'the n-1 result holds no value of an assessed element; assessed equipment: ' + grid_scope_text()}
    for level, data in ((side, reference), (N1_PRIME, scenario)):
        if data is not None and len(_lost_times(data)) == len(data['times']):
            return {'status': 'NOT EVALUATED', 'times': 0, 'kind': entry['kind'], 'uncalculated': True,
                    'reason': 'PowerFactory calculated no study time of {}; its messages are in the output window'.format(
                        level)}
    reference, dropped = drop_contingencies(reference, entry.get('filtered_out') or {})
    notes = []
    if entry.get('calculated_with'):
        notes.append("Kept n-1 result calculated with the {}; now: the {}.".format(
            entry['calculated_with'][len('n-1 filter: '):] if entry['calculated_with'].startswith('n-1 filter: ')
            else entry['calculated_with'], n1_filter_text()))
    if dropped:
        notes.append("Left out of the evaluation by the current n-1 filters: {} contingenc{} ({}). Contingencies that "
                     "were 'Not analysed' at the calculation can only be added by calculating again.".format(
                         len(dropped), 'y' if len(dropped) == 1 else 'ies', clip_text(', '.join(dropped), 300)))
    result = {'status': 'EVALUATED', 'times': len(reference['times']), 'contingencies': len(reference['contingencies']),
              'kind': entry['kind'],
              'details': notes + [n1_data_text(side, sweep, reference, entry.get('qds_steps'))]}
    if retry_text(side, reference):
        result['details'].append(retry_text(side, reference))
    method = _method(entry, sweep)
    chosen_times = bool(sweep.get('chosen_times'))
    if method != N1_METHOD_FULL:
        result['details'].insert(0, screening_text(method, chosen_times))
    result['method'] = method
    for name in ('estimate_trace', 'names'):  # for the study times of the HTML report
        if entry.get(name) is not None:
            result[name] = entry[name]
    screened = method != N1_METHOD_FULL
    partial = entry.get('only_critical') or any(
        N1_ONLY_MARK in object_description(part['kept'])
        for part in sweep_parts(sweep) if part.get('kept') is not None)
    result['only_critical'] = bool(partial)
    if partial:
        result['details'].insert(0, N1_ONLY_DETAIL)
    if screened and not chosen_times:     # calculated study times hold every contingency: no limit to answer for
        _screening_notes(result, entry, [] if partial else [(side, sweep)], [(N1_PRIME, entry['scenario'])] if compared else [])
    _calculation_gaps(result, [(side, sweep, reference)] + (
        [(N1_PRIME, entry['scenario'], scenario)] if scenario is not None else []))
    if entry.get('analyses'):
        entry = dict(entry, **_kept_definition(entry, set(reference['contingencies']) | set(
            (scenario or {}).get('contingencies') or ()), sorted(set(reference['times']) | set((scenario or {}).get('times') or ()))))
    defined = entry.get('defined')
    if defined is None and not screened:
        defined = set(reference['contingencies'])
        if partial and scenario is not None:
            defined |= set(scenario['contingencies'])
    if defined is not None:
        defined = set(defined) - set(entry.get('filtered_out') or ())
    result['defined_count'] = None if defined is None else len(defined)
    # Without a list of the outages of each side the case's own ones count in (n-1)', each inside its own window.
    own = outage_windows(plan['members'], {record.get('key') for record in plan['members']}, plan.get('windows') or {})
    off = entry.get('off') or {N1_REFERENCE: [], N1_PRIME: own}
    requested = sorted(sweep.get('window_times') or reference['times'])
    # What the case switches off is not assessed while it is off; with several outages that is not all the time.
    always_off, off_at = switched_off_by_case(own, requested, (scenario or reference)['times']) if (
        alone or scenario is not None) else (frozenset(), {})
    if without_ref and not (alone or partial or screened):      # n-1 holds every contingency at each study time
        set_offline_from_n1(reference, elements_of, requested)

    def rows_asked_for(level, data):
        """{study time: contingencies with a row or none asked for}; None where it is not known which were asked for."""
        rows = {moment: _rows_of(data, moment) for moment in data['times'] if moment not in (data.get('uncalculated') or {})}
        if not screened:
            return None if partial and level == N1_REFERENCE else rows
        if data is not scenario:
            return None
        # What was selected has a row in n-1, too.
        return {moment: found | (elements_of.keys() - _rows_of(reference, moment)) for moment, found in rows.items()}
    # Also at the study times the flow estimate left out: what is not in operation there was not screened out.
    gone = {level: n1_not_in_operation(elements_of, off[level],
                                       sorted(set(data['times']) | set(requested if chosen_times else ())),
                                       entry.get('cut_off'), rows_asked_for(level, data))
            for level, data in ((side, reference), (N1_PRIME, scenario)) if data is not None}

    def hours_of(level, data, screened_side):
        found = n1_hour_states(level, data, defined, screened_side, gone[level])
        if chosen_times:
            found += [(level, moment, 0, 'part') for moment in requested if moment not in data['times']]
        return sorted(found, key=lambda row: row[1])

    targets = None
    if partial and scenario is not None:
        needed = () if screened else defined
        targets = n1_targets(scenario, needed, gone[N1_PRIME])
        if targets is None:
            # The recording limits do not prove what they hold back under the present limits: every n-1 is needed.
            targets = {moment: _rows_of(scenario, moment) | (set(needed) - gone[N1_PRIME][moment])
                       for moment in scenario['times']}
        missing = sum(len((targets or {}).get(moment, set()) & _rows_of(scenario, moment) - _rows_of(reference, moment))
                      for moment in scenario['times'])
        if missing:
            result['details'].append("{} critical (n-1)' case(s) have no n-1 result (other limits than at the "
                                     'calculation, or n-1 gave none): they are not compared. Calculate '
                                     'again.'.format(missing))
    result['hours'] = hours_of(side, reference, screened or partial)
    if chosen_times:    # for the study times of the HTML report: which outages were calculated at each one
        result['calculated'] = {
            level: {moment: (sorted(_rows_of(data, moment)), sorted((data.get('nonconverged') or {}).get(moment) or ()))
                    for moment in data['times']}
            for level, data in ((side, reference), (N1_PRIME, scenario)) if data is not None}
    if method == N1_METHOD_P and scenario is not None:
        # PowerFactory's screening selects on each side for itself: per contingency the study times calculated on
        # the reference only, in the case only and on both sides.
        origin = result['selection_origin'] = {}
        for moment in scenario['times']:
            before, after = _rows_of(reference, moment), _rows_of(scenario, moment)
            for key in before | after:
                origin.setdefault(key, [0, 0, 0])[2 if key in before and key in after else 1 if key in after else 0] += 1
    if partial and screened and scenario is not None:
        # The screening of (n-1)' left these out; a pair on one side only says nothing.
        reference = _matched_rows(reference, scenario)
    result['requested_times'] = requested
    result['result_objects'] = [(side, part.get('kept')) for part in _all_parts(sweep)]
    if scenario is not None:
        if partial:
            result['contingencies'] = len(set(reference['contingencies']) | set(scenario['contingencies']))
        result['details'].append(n1_data_text(N1_PRIME, entry['scenario'], scenario, entry.get('qds_steps'), reference))
        if retry_text(N1_PRIME, scenario):
            result['details'].append(retry_text(N1_PRIME, scenario))
        result['hours'] += hours_of(N1_PRIME, scenario, screened)
        result['result_objects'] += [(N1_PRIME, part.get('kept')) for part in _all_parts(entry['scenario'])]
    elif not alone:
        result['kind'] = N1_REFERENCE
    expected = None
    if defined is not None and not screened:
        if partial:     # the others need no n-1
            defined = defined & set(reference['contingencies']).union(
                (scenario or {}).get('contingencies') or (), *(targets or {}).values())
        expected = _expected(defined, entry.get('names') or {}, gone[side])
    step('comparing and summarising the results')
    calculation = N1Calculation({'reference': reference, 'scenario': scenario, 'run_id': run_id,
                                          'case_id': plan['id'], 'requested': requested,
                                          'screened': screened or bool(partial and scenario is None),
                                          'chosen_times': chosen_times,
                                          'targets': targets, 'level': result['kind'],
                                          'switched_off': always_off, 'off_at': off_at,
                                          'elements_of': elements_of,
                                          'contingencies': expected,
                                          'gone': {'reference': gone[side], 'scenario': gone[side if scenario is None
                                                                                             else N1_PRIME]}}, notify)
    texts = {'alone': alone, 'compared': scenario is not None, 'screened': screened, 'partial': partial, 'method': method}
    pending = PendingCase(calculation, result, texts, step)
    return pending.result() if wait or not calculation.running() else pending


# While one case is compared and the next is read: the values of the next here, and both in their second processes.
CASES_IN_MEMORY = 3
# Bytes in memory per byte handed over, at most: 6.3 were measured for values and unreadable cells kept one by one.
# Whole columns take about as much memory as they are handed over with.
VALUES_PER_PICKLED_BYTE = 8


class PendingCase:
    """A planning case whose n-1 results are read; result() waits for the comparison and completes the entry."""

    def __init__(self, calculation, entry, texts, step):
        self.calculation, self.entry, self.texts, self.step = calculation, entry, texts, step

    def stop(self):
        self.calculation.stop()

    def memory(self):
        """About how many bytes it takes to read a further case of this size beside the comparison."""
        return CASES_IN_MEMORY * VALUES_PER_PICKLED_BYTE * self.calculation.size

    def result(self):
        found, seconds = self.calculation.result()
        return _completed(self.entry, found, seconds, self.step, **self.texts)


def _completed(result, found, seconds, step, alone, compared, screened, partial, method):
    """The entry with what the comparison found and its summary."""
    for name, spent in seconds.items():
        run_state.RUN_STATS.add(name, spent)
    result.update(found)
    if not compared:
        result['summary'] = ("(n-1)' without n-1: " if alone else 'n-1 reference: ') + _n1_reference_text(
            result['comparison'])
    else:
        run_state.RUN_STATS.count("n1_classified", sum(result['comparison']['counts'].values()))
        result['summary'] = "(n-1)' against n-1: " + n1_summary(result['comparison'])
    if screened:
        result['summary'] += ' ({}, screened)'.format(N1_METHOD_NAMES.get(method, method))
    if partial:
        result['summary'] += ' ({})'.format(N1_ONLY_TEXT)
    if result.get('incomplete'):
        result['summary'] += '. Incomplete: ' + result['incomplete']
    step('finished')
    return result
