"""Network states over the period, from the plan data only."""

from __future__ import annotations

import math

from ..values import _format_pf_time, finite_number
from ..core.network_states import stage_label
from ..pf.objects import (
    PROJECT_FOLDERS, _contents, class_name, object_key, object_name, objects_in_folders, safe_attr)


# ---------------------------------------------------------------------------
# Topology over the period, from the plan data only (no calculation): planned
# outage windows and the activation times of expansion stages. Switching by
# characteristics, scripts or events is not in these data.
# ---------------------------------------------------------------------------
TOPOLOGY_ALL = 'All planned outages'


def _folder_names(variation):
    """The names of the subfolders of the project's variation folder that hold `variation`; () directly in it."""
    names = []
    try:
        parent = variation.GetParent()
        while parent is not None and class_name(parent) in PROJECT_FOLDERS:
            names.append(object_name(parent))
            parent = parent.GetParent()
    except Exception:
        return ()
    # The two outermost folders are the network model and its variation folder.
    return tuple(reversed(names[:-2]))


def _variations(app):
    """[(variation, (names of the folders it lies in, below the variation folder))] of the project.

    Every kind of folder counts. The variations themselves are not searched.
    """
    try:
        top = app.GetProjectFolder('scheme', 0)  # 0: not created when it is missing
    except Exception:
        top = None
    if top is None:
        return [(item, _folder_names(item)) for item in objects_in_folders(app.GetActiveProject(), 'IntScheme')]
    found, waiting = [], [(top, ())]
    while waiting:
        folder, path = waiting.pop()
        for item in folder.GetContents('*') or []:
            kind = class_name(item)
            if kind == 'IntScheme':
                found.append((item, path))
            elif kind.startswith('Int'):  # a folder of any kind; never equipment or a grid
                waiting.append((item, path + (object_name(item),)))
    return found


def read_network_variations(app):
    """(variations, stages) of the project, read only and in one pass.

    Variations: [{key, name, folders, folder, active}], sorted by folder and name; `folders` holds the names of the
    nested folders, `folder` is the same as one text. Stages: [{name, variation, variation_key, time, active}], the
    earliest first; `active` says whether the variation is active in the study case, None when that is not readable.
    """
    try:
        found = _variations(app)
    except Exception:
        return [], []
    try:
        active = {object_key(item) for item in app.GetActiveNetworkVariations() or []}
    except Exception:
        active = None
    variations, stages = [], []
    for item, path in found:
        key, name = object_key(item), object_name(item)
        in_use = None if active is None else key in active
        variations.append({'key': key, 'name': name, 'folders': list(path), 'folder': '/'.join(path), 'active': bool(in_use)})
        for stage in _contents(item, '*.IntSstage'):
            moment = finite_number(safe_attr(stage, 'tAcTime'))
            if moment is not None:
                stages.append({'name': object_name(stage), 'time': moment, 'variation': name, 'variation_key': key,
                               'active': in_use})
    variations.sort(key=lambda row: ([name.casefold() for name in row['folders']], row['name'].casefold()))
    return variations, sorted(stages, key=lambda item: (item['time'], item['name']))


def set_aside_stages(stages, ignored):
    """The stages, those of an ignored variation counted as not active."""
    ignored = set(ignored or ())
    return [dict(stage, active=False) if stage.get('variation_key') in ignored else stage for stage in stages or ()]


def topology_timeline(records, stages=()):
    """The planned states of the network one after the other, from the windows of `records` and the `stages`.

    {'segments': [{start, end, state, outages, stages}], 'changes': n, 'states': n}. A state is the set of
    equipment switched off plus the stages in force; equal states carry the same letter. Stages of a variation
    that is not active are left out. A margin before and after shows the state without the outages.
    """
    windows = []
    for record in records:
        start, end = record.get('window') or (None, None)
        if start is not None and end is not None and end > start:
            windows.append((start, end, record))
    if not windows:
        return {'segments': [], 'changes': 0, 'states': 0}
    first, last = min(item[0] for item in windows), max(item[1] for item in windows)
    margin = max((last - first) * 0.05, 3600.0)
    begin, finish = math.floor((first - margin) / 3600) * 3600, math.ceil((last + margin) / 3600) * 3600
    stages = [stage for stage in stages if stage.get('active') is not False]
    cuts = {begin, finish} | {moment for start, end, _ in windows for moment in (start, end)}
    cuts |= {stage['time'] for stage in stages if begin < stage['time'] < finish}
    cuts = sorted(cuts)
    letters, segments = {}, []
    for start, end in zip(cuts, cuts[1:]):
        outages = [record for low, high, record in windows if low <= start and high >= end]
        in_force = [stage_label(stage) for stage in stages if stage['time'] <= start]
        equipment = frozenset(part for record in outages for part in (record.get('component_keys') or [record['key']]))
        key = (equipment, tuple(in_force))
        if key not in letters:
            number = len(letters)
            letters[key] = chr(65 + number) if number < 26 else chr(64 + number // 26) + chr(65 + number % 26)
        if segments and segments[-1]['state'] == letters[key]:
            segments[-1]['end'] = end
            continue
        segments.append({'start': start, 'end': end, 'state': letters[key], 'stages': in_force,
                         'outages': ['{} ({})'.format(record.get('name') or record['key'],
                                                      record.get('equipment_name') or '-') for record in outages]})
    return {'segments': segments, 'changes': len(segments) - 1, 'states': len(letters)}


def topology_segment_text(segments, index):
    """What is switched off in a segment and what differs from the one before."""
    segment = segments[index]
    before = set(segments[index - 1]['outages']) if index else set()
    now = set(segment['outages'])
    lines = ['State {}'.format(segment['state']),
             '{} to {}'.format(_format_pf_time(segment['start']), _format_pf_time(segment['end'])),
             '', 'Switched off:'] + ([' - ' + item for item in segment['outages']] or [' - nothing'])
    if index:
        changes = ([' - out of service: ' + item for item in sorted(now - before)]
                   + [' - back in service: ' + item for item in sorted(before - now)]
                   + [' - network variation: ' + name + ' now in force' for name in segment['stages']
                      if name not in segments[index - 1]['stages']])
        lines += ['', 'Change from the state before:'] + (changes or [' - none'])
    return '\n'.join(lines)


def topology_changes(segments):
    """(time, cause, what changes) per change of the planned state; cause 'Outage', 'Variation' or both."""
    rows = []
    for before, now in zip(segments, segments[1:]):
        out, back = set(now['outages']) - set(before['outages']), set(before['outages']) - set(now['outages'])
        stages = [name for name in now['stages'] if name not in before['stages']]
        causes = (['Outage'] if out or back else []) + (['Variation'] if stages else [])
        what = (['off: ' + item for item in sorted(out)] + ['back: ' + item for item in sorted(back)]
                + ['variation: ' + name for name in stages])
        rows.append((now['start'], ' + '.join(causes) or '-', '; '.join(what)))
    return rows
