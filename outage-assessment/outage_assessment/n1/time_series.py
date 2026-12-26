"""DC time series: the loading after every contingency at every study time, estimated with the distribution factors.

No n-1 load flow runs. The n-0/(n-0)' flows come from one quasi-dynamic simulation per topology
(screening.lodf_topologies); after the failure of j a line or transformer k carries P_k + LODF_kj * P_j with Q_k kept.
Only compact figures are held: per line and transformer and side the highest value, when and after which outage it
was, and at how many study times it was beyond its limit. The result is an estimate: it enters no AC finding.
"""

from __future__ import annotations

from contextlib import closing

from ..values import clip_text, unique_time_labels
from ..core.classification import classification_parameters
from ..pf.objects import class_name, element_grid_name, element_in_scope, object_key, object_name, safe_attr
from .screening import lodf_estimate, lodf_topologies

SPLITS = 'splits the network'
NO_MODEL = 'not a single line or two-winding transformer of the DC model'
# Worst first, as the elements are listed.
STATUSES = ('NEW', 'WORSENED', 'EXCEEDED', 'PRE_EXISTING', 'RESOLVED', 'OK')


def estimate_time_series(app, study_case, qds, command, times, step, levels, records, windows, excluded, notify=None,
                         stages=()):
    """The DC time series of one planning case; `levels` = [(level, active outage keys)] with n-1, (n-1)' or both.

    With both, only what both sides hold is compared: the same study time, outage and element. Returns
    {'levels', 'study_times', 'evaluated_times', 'unusable_times' (without an n-0 result), 'topologies' (per level),
    'outages' (estimated at any time), 'not_estimated' = [{'outage', 'why', 'levels'}], 'times_over' (per level: study
    times with any element beyond its limit), 'elements' = [{'element', 'grid', 'kind', 'limit', 'times' (compared),
    'sides' = per level {'value', 'time', 'outage', 'times_over'}, 'new_times', 'status'}]}.
    """
    import numpy as np

    names = [level for level, _keys in levels]
    at, topologies = [{} for _level in levels], [0 for _level in levels]
    elements, outage_names, estimated, not_estimated = {}, {}, set(), {}
    with closing(lodf_topologies(app, study_case, qds, command, times, step, [keys for _level, keys in levels], records,
                                 windows, excluded, 'DC time series', notify, stages)) as walk:
        for found in walk:
            side, modelled = found['side'], found['modelled']
            topologies[side] += 1
            scope = [number for number, branch in enumerate(modelled) if element_in_scope(branch)]
            for number in scope:
                branch = modelled[number]
                elements.setdefault(object_key(branch), {
                    'index': len(elements), 'element': object_name(branch), 'grid': element_grid_name(branch) or '-',
                    'kind': 'line' if class_name(branch) == 'ElmLne' else 'transformer',
                    'limit': found['limits'][number]})
            position = {object_key(branch): number for number, branch in enumerate(modelled)}
            for outage, items in found['every']:
                key = object_key(outage)
                outage_names[key] = object_name(outage)
                if key not in found['always'] or all(object_key(item) in found['switched_off']
                                                     or safe_attr(item, 'outserv', 0) == 1 for item in items):
                    continue        # estimated, or switched off there: nothing to fail
                number = position.get(object_key(items[0])) if len(items) == 1 else None
                why = SPLITS if number in found['bridges'] else NO_MODEL
                not_estimated.setdefault((key, why), set()).add(names[side])
            keys = sorted(found['outages'])
            estimated.update(keys)
            rows = [int(round((moment - found['first']) / step)) for moment in found['moments']]
            topology = {'keys': keys, 'numbers': np.array([found['outages'][key] for key in keys], dtype=int),
                        'columns': {object_key(modelled[number]): number for number in scope},
                        'lodf': found['lodf'], 'rating': found['rating'],
                        **{name: found[name][rows] for name in ('p', 'q', 'loading', 'unusable')}}
            for row, moment in enumerate(found['moments']):
                at[side][moment] = topology, row

    parameters = classification_parameters()
    margin = parameters['loading']['limit'] + parameters['numeric']
    over_at = np.array([entry['limit'] + margin for entry in elements.values()], dtype=float)
    keys = sorted(outage_names)
    outage_id = {key: number for number, key in enumerate(keys)}
    count, sides = len(elements), range(len(levels))
    best = [np.full(count, -np.inf) for _side in sides]
    best_time, best_outage, over = ([np.zeros(count, dtype=int) for _side in sides] for _item in range(3))
    new_times, compared = np.zeros(count, dtype=int), np.zeros(count, dtype=int)
    times_over, evaluated, unusable, aligned = [0 for _side in sides], 0, 0, {}

    def align(found):
        """Which rows (outages) and columns (elements) of each side's estimate stand for the same thing."""
        shared_outages = [key for key in found[0]['keys'] if all(key in other['keys'] for other in found[1:])]
        shared_elements = [key for key in found[0]['columns'] if all(key in other['columns'] for other in found[1:])]
        rows = []
        for topology in found:
            row_of = {key: row for row, key in enumerate(topology['keys'])}
            rows.append(np.ix_([row_of[key] for key in shared_outages],
                               [topology['columns'][key] for key in shared_elements]))
        return (rows, np.array([outage_id[key] for key in shared_outages], dtype=int),
                np.array([elements[key]['index'] for key in shared_elements], dtype=int))

    for number, moment in enumerate(times):
        here = [side_at[moment] for side_at in at]
        if any(topology['unusable'][row] for topology, row in here):
            unusable += 1
            continue
        pair = tuple(id(topology) for topology, _row in here)
        if pair not in aligned:
            aligned[pair] = align([topology for topology, _row in here])
        picks, outages, ids = aligned[pair]
        if not len(outages) or not len(ids):
            continue
        evaluated += 1
        compared[ids] += 1
        matrices = [lodf_estimate(topology['p'][row], topology['q'][row], topology['loading'][row], topology['lodf'],
                                  topology['rating'], topology['numbers'])[pick]
                    for (topology, row), pick in zip(here, picks)]
        for side, matrix in enumerate(matrices):
            top, who = matrix.max(axis=0), matrix.argmax(axis=0)
            higher = top > best[side][ids]
            best[side][ids[higher]] = top[higher]
            best_time[side][ids[higher]] = number
            best_outage[side][ids[higher]] = outages[who[higher]]
            beyond = top > over_at[ids]
            over[side][ids] += beyond
            times_over[side] += bool(beyond.any())
        if len(matrices) == 2:
            new_times[ids] += ((matrices[1] > over_at[ids]) & (matrices[0] <= over_at[ids])).any(axis=0)

    labels = unique_time_labels([moment / 3600.0 for moment in times])
    worsened = parameters['loading']['worsened']
    rows = []
    for entry in elements.values():
        index = entry['index']
        if not compared[index]:
            continue
        found = [{'value': float(best[side][index]), 'time': labels[best_time[side][index]],
                  'outage': outage_names[keys[best_outage[side][index]]], 'times_over': int(over[side][index])}
                 for side in sides]
        if len(found) == 1:
            status = 'EXCEEDED' if found[0]['times_over'] else 'OK'
        else:
            before, after = found
            if after['times_over'] and not before['times_over']:
                status = 'NEW'
            elif after['times_over']:
                status = ('WORSENED' if new_times[index] or after['value'] > before['value'] + worsened
                          else 'PRE_EXISTING')
            else:
                status = 'RESOLVED' if before['times_over'] else 'OK'
        rows.append({name: entry[name] for name in ('element', 'grid', 'kind', 'limit')}
                    | {'times': int(compared[index]), 'sides': found, 'new_times': int(new_times[index]),
                       'status': status})
    rows.sort(key=lambda row: (STATUSES.index(row['status']), -row['sides'][-1]['value'], row['element'].casefold()))
    return {'levels': names, 'study_times': len(times), 'evaluated_times': evaluated, 'unusable_times': unusable,
            'topologies': topologies, 'outages': len(estimated), 'times_over': times_over, 'elements': rows,
            'not_estimated': sorted(({'outage': outage_names[key], 'why': why,
                                      'levels': [name for name in names if name in found]}
                                     for (key, why), found in not_estimated.items()),
                                    key=lambda item: (item['why'], item['outage'].casefold()))}


def series_lines(found):
    """What the log says about one DC time series: [(text, warning)]."""
    levels = found['levels']
    lines = [('DC time series (estimated, no n-1 load flow): {} of {} study time(s); topologies: {}; {} outage(s) '
              'estimated.'.format(found['evaluated_times'], found['study_times'], ', '.join(
                  '{} {}'.format(level, count) for level, count in zip(levels, found['topologies'])),
                                   found['outages']), False)]
    for status, what in (('NEW', 'newly beyond the limit'), ('WORSENED', 'worsened'), ('RESOLVED', 'resolved'),
                         ('EXCEEDED', 'beyond the limit')):
        names = [row['element'] for row in found['elements'] if row['status'] == status]
        if names:
            lines.append(('Estimated (DC): {} element(s) {}: {}.'.format(
                len(names), what, clip_text(', '.join(names), 600)), False))
    lines.append(('Estimated (DC): study times with an element beyond its limit: {}.'.format(', '.join(
        '{} {}'.format(level, count) for level, count in zip(levels, found['times_over']))), False))
    if found['elements']:
        row = max(found['elements'], key=lambda row: row['sides'][-1]['value'])
        top = row['sides'][-1]
        lines.append(('Estimated (DC): highest loading of {} is {:.1f} % on {} after {} at {}.'.format(
            levels[-1], top['value'], row['element'], top['outage'], top['time']), False))
    if found['not_estimated']:
        names = sorted({item['outage'] for item in found['not_estimated']}, key=str.casefold)
        lines.append(('{} outage(s) have no estimate and are not evaluated: {}.'.format(
            len(names), clip_text(', '.join(names), 600)), True))
    if found['unusable_times']:
        lines.append(("{} study time(s) have no n-0/(n-0)' result and are not evaluated.".format(
            found['unusable_times']), True))
    return lines
