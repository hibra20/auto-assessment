"""Check that the planned outages show in the results of a case."""

from __future__ import annotations

import bisect

from .. import state as run_state
from ..config import REFERENCE_ID
from ..state import timed
from ..pf.objects import class_name, object_name
from ..core.series import MISSING, _magnitude, _without_load, axis_gap_rows, row_steps, window_rows
from ..core.statistics import qds_level_statistics
from ..core.cases import _same_time_axis
from ..core.judgement import critical_steps

OUTAGE_APPLIED, OUTAGE_EFFECT, OUTAGE_NO_EFFECT, OUTAGE_UNCHECKED = 'APPLIED', 'EFFECT SEEN', 'NO EFFECT', 'NOT CHECKABLE'


def outage_effects(result, reference, plan):
    """For every outage of a case: did it take effect in the results? [(outage name, status, reason)].

    Only time steps at which the case and REF both have a value are evidence; a missing value is no proof of a
    switched-off branch. APPLIED: a recorded component carries no load in the case at every such step inside its
    window while it does in REF. EFFECT SEEN: the network differs from REF inside the window at such steps, but no
    component is shown to be off (or none is recorded). NO EFFECT: the case equals REF inside the window - the outage
    was most likely not applied. NOT CHECKABLE: no REF, no absolute time axis, no result row in the window, or no step
    with a value in both. Without switching states the check is indirect.
    """
    checks = []
    hours = result.get('hours') or []
    case_items, ref_items = result.get('item_by_key') or {}, (reference or {}).get('item_by_key') or {}
    comparable = reference is not None and _same_time_axis(reference, result)
    for record in plan['members']:
        window = plan['windows'][record['key']]
        rows = window_rows(hours, [window]) if result.get('absolute') and window != (None, None) else []
        if not comparable or not rows:
            checks.append((record['name'], OUTAGE_UNCHECKED, 'no reference on the same time axis'
                           if not comparable else 'no result row inside its window'))
            continue
        components = set(record.get('component_keys') or ())
        recorded = [(case_items[key], ref_items[key]) for key in case_items
                    if key[0] != 'voltage' and key[1] in components and key in ref_items
                    and 'values' in case_items[key] and 'values' in ref_items[key]]
        off, without_value, evidenced = [], 0, False
        for case_item, ref_item in recorded:
            both = [row for row in rows if _magnitude(case_item['values'][row]) is not None
                    and _magnitude(ref_item['values'][row]) is not None]
            without_value += len(rows) - len(both)
            evidenced = evidenced or bool(both)
            if both and all(_without_load(case_item['values'][row]) and not _without_load(ref_item['values'][row])
                            for row in both):
                off.append(case_item['element_name'])
        gap_note = '; {} component step(s) in the window without a value in the case or REF are no evidence'.format(
            without_value) if without_value else ''
        if off:
            checks.append((record['name'], OUTAGE_APPLIED, 'without load in its window: ' + ', '.join(off) + gap_note))
            continue
        compared = [(case_item['values'], ref_items[key]['values']) for key, case_item in case_items.items()
                    if key in ref_items and 'values' in case_item and 'values' in ref_items[key]]
        valued = [(case, ref, row) for case, ref in compared for row in rows
                  if case[row] != MISSING and ref[row] != MISSING]
        changed = any(case[row] != ref[row] for case, ref, row in valued)
        if not valued:
            checks.append((record['name'], OUTAGE_UNCHECKED, 'no step inside its window with a value in the case and REF'))
        elif recorded and not evidenced and not changed:
            checks.append((record['name'], OUTAGE_UNCHECKED, 'its components have no step inside its window with a value '
                           'in the case and REF; the rest of the recorded network equals REF there'))
        elif changed:
            checks.append((record['name'], OUTAGE_EFFECT, ('components not recorded; ' if not recorded else '')
                           + 'the network differs from REF inside its window' + gap_note))
        elif recorded:
            checks.append((record['name'], OUTAGE_NO_EFFECT, 'its components carry the same load as in REF inside its '
                           'window' + gap_note))
        else:
            checks.append((record['name'], OUTAGE_NO_EFFECT, 'nothing differs from REF inside its window' + gap_note))
    return checks


def outage_persistence(result, reference, plan):
    """Per outage: does it stay in effect after its window? [(name, hours, total hours, until, back)].

    Counted are the time steps from the window end on in which a recorded
    component of the outage carries no load in the case while it does in REF,
    both with a value: a step without a value, or a time step missing from the
    axis, ends the stretch (nothing is known there).
    `hours` is the unbroken stretch right after the window end, `total` every
    such step after it; `until` labels the last step of the stretch and `back`
    the first step in service again ('' when it never is). Outages without a
    recorded component or without REF on the same time axis are left out.
    """
    hours = result.get('hours') or []
    if reference is None or not hours or not result.get('absolute') or not _same_time_axis(reference, result):
        return []
    labels, steps = result.get('labels') or [], row_steps(hours)
    case_items, ref_items = result.get('item_by_key') or {}, reference.get('item_by_key') or {}
    found = []
    for record in plan['members']:
        end = plan['windows'][record['key']][1]
        components = set(record.get('component_keys') or ())
        pairs = [(case_items[key]['values'], ref_items[key]['values']) for key in case_items
                 if key[0] != 'voltage' and key[1] in components and key in ref_items
                 and 'values' in case_items[key] and 'values' in ref_items[key]]
        if end is None or not pairs:
            continue
        first = bisect.bisect_left(hours, end / 3600.0)
        off = [any(_without_load(case[row]) is True and _without_load(ref[row]) is False for case, ref in pairs)
               for row in range(first, len(hours))]
        gaps = axis_gap_rows(hours)
        stretch = 0
        for index, value in enumerate(off):
            if not value or (index and first + index - 1 in gaps):
                break
            stretch += 1
        found.append((record['name'], sum(steps[first + index] for index in range(stretch)),
                      sum(steps[first + index] for index, value in enumerate(off) if value),
                      labels[first + stretch - 1] if stretch else '', labels[first + stretch] if stretch < len(off) else ''))
    return found


@timed("free results")
def release_values(result):
    """Drop the full-resolution arrays of a compared case; statistics, plot points and critical steps stay."""
    if result.get('id') == REFERENCE_ID and '_qds_statistics' not in result:
        with run_state.RUN_STATS.measure("n-0 statistics of REF for the report"):
            result['_qds_statistics'] = qds_level_statistics('', result)
    if 'critical_steps' not in result and result.get('item_by_key'):
        with run_state.RUN_STATS.measure("critical time steps of each run for the report"):
            result['critical_steps'] = critical_steps(result)
    for item in result['item_by_key'].values():
        item.pop('values', None)


def counts_text(counted, limit=8):
    ordered = sorted(counted.items(), key=lambda entry: (-entry[1], entry[0]))
    return ", ".join("{} {}".format(name, number) for name, number in ordered[:limit]) + (
        " and {} more".format(len(ordered) - limit) if len(ordered) > limit else "") or "none"


def result_object_text(elmres, counters, labels, plot_times):
    """What a QDS result object holds: time steps, period, step, columns by class and by variable."""
    step = (plot_times[1] - plot_times[0]) if len(plot_times) > 1 else 0.0
    return ("Result object '{}': {} time step(s) from {} to {} (step {:g} h, span {:g} h); {} column(s) by class: {}; "
            "by variable: {}.".format(object_name(elmres), len(labels), labels[0], labels[-1], step,
                                      plot_times[-1] - plot_times[0], counters.get('columns', 0),
                                      counts_text(counters.get('columns_by_class') or {}),
                                      counts_text(counters.get('columns_by_variable') or {})))


def outage_component_lines(result, reference, plan):
    """Per outage and recorded component: time steps without load inside and outside its window, case and REF."""
    lines = []
    hours = result.get('hours') or []
    case_items, ref_items = result.get('item_by_key') or {}, (reference or {}).get('item_by_key') or {}
    for record in plan['members']:
        window = plan['windows'][record['key']]
        inside = set(window_rows(hours, [window])) if result.get('absolute') and window != (None, None) else set()
        recorded = False
        for key, item in sorted(case_items.items()):
            if key[0] == 'voltage' or key[1] not in set(record.get('component_keys') or ()) or 'values' not in item:
                continue
            recorded = True
            values = item['values']
            off = [row for row in range(len(values)) if _without_load(values[row])]
            ref_values = (ref_items.get(key) or {}).get('values')
            ref_off = sum(1 for value in ref_values if _without_load(value)) if ref_values else None
            lines.append("Outage '{}', component '{}' ({}, {}): without load in {} of {} step(s) inside its window and "
                         "in {} of {} outside it; REF: {}.".format(
                             record['name'], item['element_name'], class_name(item['object']), item['variable_id'],
                             sum(1 for row in off if row in inside), len(inside),
                             sum(1 for row in off if row not in inside), len(values) - len(inside),
                             "without load in {} of {} step(s)".format(ref_off, len(ref_values))
                             if ref_values else "not recorded"))
        if not recorded:
            lines.append("Outage '{}': none of its {} component(s) is recorded as loading in the result object.".format(
                record['name'], len(record.get('component_keys') or ())))
    return lines
