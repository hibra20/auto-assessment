"""Operating state of the elements, derived from the plan and the results."""

from __future__ import annotations

from ..state import timed
from ..pf.objects import object_key, safe_attr
from .sweep_values import recorded_values


def row_runs(rows):
    """[(first, last)] of the runs of consecutive row numbers in `rows` (ascending)."""
    runs = []
    for row in rows:
        if runs and row == runs[-1][1] + 1:
            runs[-1] = (runs[-1][0], row)
        else:
            runs.append((row, row))
    return runs


def operation_changes(series, labels):
    """[(time label, put into operation, taken out of operation)] where a series gets or loses its values.

    A series without a value at some steps belongs to equipment that is not in operation then (a time-dependent
    expansion or switching stage; in a case also equipment the case switches off or cuts off).
    """
    found = {}
    last = len(labels) - 1
    for item in series:
        for first, end in item.get('gaps') or ():
            if first > 0:
                found.setdefault(first, ([], []))[1].append(item['element_name'])
            if end < last:
                found.setdefault(end + 1, ([], []))[0].append(item['element_name'])
    return [(labels[row], sorted(on, key=str.casefold), sorted(off, key=str.casefold))
            for row, (on, off) in sorted(found.items())]


def _names_text(names):
    if not names:
        return '-'
    return ', '.join(names) if len(names) == 1 else '{} elements: {}'.format(len(names), ', '.join(names))


def operation_change_rows(series, labels):
    """(time, into operation, out of operation) rows of operation_changes() for the log."""
    return [(label, _names_text(on), _names_text(off)) for label, on, off in operation_changes(series, labels)]


# Element key -> [(first, last)] epoch seconds of the REF steps without a value: the equipment is not in operation
# then (time-dependent expansion or switching stages); without a REF the n-1 study times the same is seen at
# (set_offline_from_n1). The n-1 comparison leaves those cells out; set per run.
OFFLINE = {}


def set_offline(reference):
    """OFFLINE from the reference result; empty without a reference on an absolute time axis."""
    OFFLINE.clear()
    if not reference or not reference.get('absolute'):
        return
    hours = reference.get('hours') or []
    for (_, key), item in (reference.get('item_by_key') or {}).items():
        if item.get('gaps'):
            OFFLINE.setdefault(key, []).extend((hours[first] * 3600.0, hours[last] * 3600.0) for first, last in item['gaps'])


def set_offline_from_n1(data, elements_of, times):
    """Add to OFFLINE what an n-1 result `data` shows without a REF to take it from.

    An element without a readable value after every converged contingency that is not its own outage is not in operation
    at that study time, if it has a value at another one; an element that never has a value stays open. `data` holds every
    contingency at each of its times. `times` are the study times of the run: only neighbours form one period.
    """
    own, lacking, in_operation = {}, {}, set()
    for contingency, elements in elements_of.items():
        for element in elements or ():
            own.setdefault(element, set()).add(contingency)
    for row, moment in enumerate(times):
        if moment not in data['times'] or moment in (data.get('uncalculated') or {}):
            continue
        converged = set((data.get('present') or {}).get(moment) or ()) - set((data.get('nonconverged') or {}).get(moment) or ())
        without = {}
        for contingency, element, _quantity in (data.get('absent') or {}).get(moment) or ():
            if contingency in converged:
                without.setdefault(element, set()).add(contingency)
        for element in data['elements']:
            others = converged - own.get(element, set())
            if others and others <= without.get(element, set()):
                lacking.setdefault(element, []).append(row)
            elif others:
                in_operation.add(element)
    for element, rows in lacking.items():
        if element in in_operation:
            OFFLINE.setdefault(element, []).extend(
                (times[first], times[last]) for first, last in row_runs([row for row in rows if not offline_at(element, times[row])]))


def offline_at(element, moment):
    """True when REF has no value of `element` at `moment` (epoch seconds): it is not in operation then."""
    return any(first - 1.0 <= moment <= last + 1.0 for first, last in OFFLINE.get(element, ()))


@timed("n-1: filter contingencies")
def analysed_contingencies(equipment, filtered):
    """Keys of the contingencies a run analyses: with equipment, not filtered out and not 'Not analysed'."""
    return {object_key(outage) for outage, elements in equipment
            if elements and object_key(outage) not in filtered and safe_attr(outage, 'outserv', 0) in (0, False)
            and any(safe_attr(element, 'outserv', 0) != 1 for element in elements)}


def outage_windows(records, keys, windows):
    """[(component keys, (begin, end))] of the planned outages `keys`; `windows` are the dates of the case."""
    return [(set(record.get('component_keys') or ()),
             windows.get(record.get('key')) or record.get('window') or (None, None))
            for record in records if record.get('key') in keys]


def switched_off_at(off, moment):
    """The equipment the planned outages `off` (outage_windows) switch off at `moment`; an open window always counts."""
    found = set()
    for components, (begin, end) in off:
        if (begin is None or begin <= moment) and (end is None or moment < end):
            found.update(components)
    return frozenset(found)


def _just_ended(off, moment):
    """The equipment whose planned outage of `off` (outage_windows) ends at `moment`."""
    return set().union(*(components for components, (_begin, end) in off if end is not None and abs(moment - end) <= 1.0))


def switched_off_by_case(off, times, values):
    """(elements switched off at every one of `times`, {study time: elements switched off only then}) by the planned
    outages `off` (outage_windows) of a case.

    `values` = {study time: (n-1)' values}. PowerFactory can switch equipment on one step after the end of its outage:
    at the end itself it counts as switched off when no value above 0 is recorded for it.
    """
    states = {}
    for moment in times:
        found = switched_off_at(off, moment)
        ended = _just_ended(off, moment) - found
        if ended:
            ended -= {key[1] for key, value in recorded_values(values.get(moment) or {}).items() if value > 0}
        states[moment] = found | ended
    always = frozenset.intersection(*states.values()) if states else frozenset()
    return always, {moment: found - always for moment, found in states.items() if found - always}


def n1_not_in_operation(elements_of, off, times, cut_off=None, present=None):
    """{study time: contingencies without anything to calculate then} on one side of the n-1 comparison.

    `elements_of` = {contingency: its equipment}; `off` = the planned outages applied on this side
    (outage_windows). A contingency is out while a planned outage switches its equipment off, while the
    outages of that time together cut it off (`cut_off` = {equipment switched off: contingencies}), and while all
    of it belongs to an expansion or switching stage that is not in operation (offline_at). Times with the same
    outages share one set.

    `present` = {study time: contingencies with a result row}, where every other one was to be calculated.
    PowerFactory can switch equipment on one step after the end of its outage: at the end itself a contingency without a
    row is still out.
    """
    staged = [(key, elements) for key, elements in elements_of.items()
              if elements and all(element in OFFLINE for element in elements)]
    found, by_state = {}, {}

    def out_in(state):
        gone = by_state.get(state)
        if gone is None:
            gone = by_state[state] = frozenset(
                key for key, elements in elements_of.items() if not state.isdisjoint(elements or ())).union(
                    (cut_off or {}).get(state) or ())
        return gone

    for moment in times:
        state = switched_off_at(off, moment)
        gone = out_in(state)
        if present is not None and moment in present:
            ended = _just_ended(off, moment) - state
            if ended:
                gone = gone | (out_in(state | ended) - present[moment])
        resting = [key for key, elements in staged if all(offline_at(element, moment) for element in elements)]
        found[moment] = gone.union(resting) if resting else gone
    return found


@timed("n-1: state of every hour")
def n1_hour_states(level, data, defined, screened, gone=None):
    """[(level, study time, contingencies calculated in AC, state)] of one side.

    `gone` = {study time: contingencies with nothing to calculate then} (n1_not_in_operation): without a result they
    are not applicable, not missing. With `defined` None (a re-evaluated screened run whose contingency analysis is
    gone) the number of all contingencies is unknown, so no hour counts as complete.
    """
    found = []
    for moment in sorted(data['times']):
        present = (data.get('present') or {}).get(moment)
        if present is None:
            present = {key[0] for key in data['times'][moment]}
        present = set(present)
        failed = set((data.get('nonconverged') or {}).get(moment) or ())
        missing = None
        if defined is not None:
            missing = set(defined) - present - set((gone or {}).get(moment) or ())
        if failed or (missing and not screened) or moment in (data.get('uncalculated') or {}):
            state = 'open'
        elif screened and (missing is None or missing):
            state = 'part'
        else:
            state = 'all'
        found.append((level, moment, len(present - failed), state))
    return found
