"""The study times of n-1 and (n-1)', grouped by what is switched off at them; only the HTML report shows this."""

from __future__ import annotations

from ..config import N1_METHOD_FULL, N1_METHOD_NAMES, N1_PRIME, N1_REFERENCE
from ..values import unique_time_labels


def _letter(number):
    return chr(65 + number) if number < 26 else chr(64 + number // 26) + chr(65 + number % 26)


def _active(records, windows, moment):
    """The planned outages in force at `moment`; an open or unknown end of a window always counts."""
    found = []
    for record in records:
        begin, end = windows.get(record['key']) or record.get('window') or (None, None)
        if (begin is None or begin <= moment) and (end is None or moment < end):
            found.append(record)
    return found


def report_study_times(results, background):
    """One row per case, level and topology: {case, level, method, topology, off, times, counts, states, found}.

    A topology is the set of equipment switched off, with the same letter wherever it occurs. `counts` are the
    contingencies calculated in AC at each study time, `found` how many of them the flow estimate found critical there
    (None without one). `background` = the outages that are on both sides.
    """
    letters, rows = {}, []
    for result in results:
        entry = result.get('n1') or {}
        hours = entry.get('hours')
        if not hours:
            continue
        plan = result.get('plan') or {}
        members, windows = list(plan.get('members') or ()), plan.get('windows') or {}
        method = entry.get('method') or N1_METHOD_FULL
        estimated, blocks = entry.get('estimated'), {}
        for level, moment, count, state in sorted(hours, key=lambda row: (row[0] != N1_REFERENCE, row[1])):
            records = list(background) + (members if level == N1_PRIME else [])
            active = _active(records, windows, moment)
            off = frozenset(part for record in active for part in record.get('component_keys') or (record['key'],))
            block = blocks.get((level, off))
            if block is None:
                letter = letters.setdefault(off, _letter(len(letters)))
                block = blocks[level, off] = {
                    'case': result['name'], 'level': level,
                    'method': 'full AC' if method == N1_METHOD_FULL else N1_METHOD_NAMES.get(method, method),
                    'topology': letter, 'moments': [], 'counts': [], 'states': [],
                    'off': ['{} ({})'.format(record.get('name') or record['key'], record.get('equipment_name') or '-')
                            for record in active],
                    'found': None if estimated is None else []}
            block['moments'].append(moment)
            block['counts'].append(count)
            block['states'].append(state)
            if estimated is not None:
                block['found'].append(estimated.get(moment, 0))
        for block in blocks.values():
            block['times'] = unique_time_labels([moment / 3600.0 for moment in block.pop('moments')])
            rows.append(block)
    return rows
