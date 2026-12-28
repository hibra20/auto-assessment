"""Loading an n-1 result with its repeated and added contingencies."""

from __future__ import annotations

import pickle

from .. import state as run_state
from ..values import times_text
from ..state import timed
from ..runtime.errors import OutageAssessmentError
from ..core.sweep_values import contingencies_with_values, plain_values, values_of_contingencies
from .results import read_n1_results
from .sweep import _at_time, _missing_times


def merge_retry(data, again):
    """`data` with the rows of its not converged contingencies taken from `again` where they converged there.

    data['retried'] names them: {study time: keys}.
    """
    merged = {name: dict(data.get(name) or {}) for name in ('times', 'absent', 'nonconverged', 'elements',
                                                           'categories', 'nominal_kv', 'grids')}
    retried = {}
    for moment, failed in (data.get('nonconverged') or {}).items():
        other = next((item for item in again['times'] if abs(moment - item) <= 1.0), None)
        if other is None or moment not in merged['times']:
            continue
        solved = (set(failed) & set((again.get('present') or {}).get(other) or ())) - set(
            (again.get('nonconverged') or {}).get(other) or ())
        if not solved:
            continue
        retried[moment] = solved
        values = {key: value for key, value in merged['times'][moment].items() if key[0] not in solved}
        values.update(values_of_contingencies(again['times'][other], solved).items())
        merged['times'][moment] = values
        absent = {key for key in merged['absent'].get(moment) or () if key[0] not in solved}
        absent.update(key for key in (again.get('absent') or {}).get(other) or () if key[0] in solved)
        merged['absent'][moment] = absent
        merged['nonconverged'][moment] = set(failed) - solved
    for name in ('elements', 'categories', 'nominal_kv', 'grids'):
        merged[name] = dict(again.get(name) or {}, **merged[name])
    return dict(data, retried=retried, **merged)


def _read_kept_n1(found):
    with run_state.RUN_STATS.measure("read n-1 results"):
        return read_n1_results(found['kept'], recording_limits=found.get('recording_limits'))


def _joined_n1(parts):
    """The data of several sweeps as one; a study time can lie in two parts, each with other contingencies."""
    joined = {name: {} for name in ('times', 'elements', 'contingencies', 'categories', 'nominal_kv', 'grids',
                                    'present', 'absent', 'nonconverged')}
    for part in parts:
        for name, values in joined.items():
            for key, found in (part.get(name) or {}).items():
                if key in values and name in ('times', 'present', 'absent', 'nonconverged'):
                    # One study time in two parts: each holds other contingencies.
                    found = {**plain_values(values[key]), **plain_values(found)} if name == 'times' else set(values[key]) | set(found)
                values[key] = found
    joined['outside_scope'] = any(part.get('outside_scope') for part in parts)
    joined['recording_limits'] = parts[0].get('recording_limits') or {}
    return joined


@timed("n-1: take over results")
def load_n1(found):
    """Phase 2: the n-1 results of a sweep, read from its kept copy (or as read at once); checks the study times.

    A result phase 1 has read already (found['held']) is not read a second time. The runs added for a screening
    are not part of it: load_sides() adds them, because they depend on the other side.
    """
    held = found.pop('held', None)
    if held is not None:
        return pickle.loads(held)
    if 'parts' in found:
        data = _joined_n1([part if 'times' in part else _read_kept_n1(part) for part in found['parts']])
    elif 'times' in found:
        data = found
    else:
        with run_state.RUN_STATS.measure("read n-1 results"):
            data = read_n1_results(found['kept'], recording_limits=found.get('recording_limits'))
    data = dict(data, calculated_count=len(data['times']))
    wanted = found.get('window_times')
    if wanted is not None and found.get('chosen_times'):
        # The flow estimate selected the study times; what was calculated was checked after its run.
        data = _at_study_times(data, wanted)
    elif wanted is not None:
        missing = _missing_times(wanted, list(data['times']))
        if missing:
            raise OutageAssessmentError("the n-1 result lacks {} of the {} study times inside the outage windows".format(
                len(missing), len(wanted)), details=["Missing: " + times_text(missing),
                                                     "Held: " + times_text(data['times'])])
        # The steps between windows that lie apart were calculated with the period; only the windows are assessed.
        data = _at_study_times(data, wanted)
    if not data['times']:
        raise OutageAssessmentError("the kept n-1 result holds no study time")
    if found.get('retry'):
        data = merge_retry(data, load_n1(found['retry']))
    run_state.RUN_STATS.count("n1_times", len(data['times']))
    run_state.RUN_STATS.count("n1_loadflows", sum(map(len, map(contingencies_with_values, data['times'].values()))))
    return data


def _at_study_times(data, wanted):
    """`data` at the study times `wanted` only. A result may name a time a fraction of a second beside the study time;
    both sides of the comparison then carry the study time itself."""
    exact = set(wanted)
    if exact <= data['times'].keys():
        return dict(data, times={moment: values for moment, values in data['times'].items() if moment in exact})
    named = {}
    for moment in data['times']:
        near = [other for other in wanted if abs(moment - other) <= 1.0]
        if near:
            named[moment] = min(near, key=lambda other: abs(moment - other))
    return dict(data, **{name: {named[moment]: found for moment, found in data[name].items() if moment in named}
                         for name in ('times', 'present', 'absent', 'nonconverged') if data.get(name)})


def load_sides(reference, scenario):
    """load_n1() of n-1 and (n-1)' (either may be None), with what a screening left out of one side added to it.

    An added run calculates the union of its study times, so it holds more than was asked for. Only the
    contingencies the screening selected on the other side at the same time are taken from it.
    """
    sides = [None if found is None else load_n1(found) for found in (reference, scenario)]
    if None in sides:
        return tuple(sides)
    selected = [{moment: _rows_of(data, moment) for moment in data['times']} for data in sides]
    for side, found in enumerate((reference, scenario)):
        if found.get('added'):
            sides[side] = merge_added(sides[side], load_n1(found['added']), selected[1 - side])
    return complete_columns(*sides), complete_columns(*reversed(sides))


def complete_columns(data, other):
    """`data` in which a contingency that did not converge is unreadable for the elements only `other` has, too."""
    missing = [(element, 'voltage' if other['categories'].get(element) == 'voltage' else 'loading')
               for element in other['elements'] if element not in data['elements']]
    failed = {moment: keys for moment, keys in (data.get('nonconverged') or {}).items() if keys}
    if not missing or not failed:
        return data
    absent = dict(data.get('absent') or {})
    for moment, keys in failed.items():
        absent[moment] = set(absent.get(moment) or ()) | {
            (contingency, element, quantity) for contingency in keys for element, quantity in missing}
    return dict(data, absent=absent)


def merge_added(data, more, selected):
    """`data` with the contingencies the screening left out of it, as calculated in the added runs `more`.

    `selected` = {study time: contingencies the other side has a row for}.
    """
    merged = {name: dict(data.get(name) or {}) for name in (
        'times', 'present', 'absent', 'nonconverged', 'retried', 'elements', 'contingencies', 'categories', 'nominal_kv',
        'grids')}
    for moment in list(merged['times']):
        other = next((item for item in more['times'] if abs(moment - item) <= 1.0), None)
        if other is None:
            continue
        mine = set(merged['present'].get(moment) or ())
        new = (set((more.get('present') or {}).get(other) or ()) & _at_time(selected, moment)) - mine
        if not new:
            continue
        merged['present'][moment] = mine | new
        values = dict(plain_values(merged['times'][moment]))
        values.update(values_of_contingencies(more['times'][other], new).items())
        merged['times'][moment] = values
        merged['absent'][moment] = set(merged['absent'].get(moment) or ()) | {
            key for key in (more.get('absent') or {}).get(other) or () if key[0] in new}
        for name in ('nonconverged', 'retried'):
            added = set((more.get(name) or {}).get(other) or ()) & new
            if added:
                merged[name][moment] = set(merged[name].get(moment) or ()) | added
    for name in ('elements', 'contingencies', 'categories', 'nominal_kv', 'grids'):
        merged[name] = dict(more.get(name) or {}, **merged[name])
    return dict(data, **merged)


def _rows_of(data, moment):
    found = (data.get('present') or {}).get(moment)
    return {key[0] for key in data['times'].get(moment) or ()} if found is None else set(found)
