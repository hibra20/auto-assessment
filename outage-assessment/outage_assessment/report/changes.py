"""n-0 episodes and changes per element against the reference."""

from __future__ import annotations

from ..config import LOADING_CATEGORIES
from ..contract import CHANGE_TABLES
from ..values import (
    _result_name, delta_text, format_absolute_time, format_clock, hours_text, loading_text, voltage_text)
from ..settings import change_tolerance
from ..core.series import row_steps
from ..core.cases import find_reference, is_critical, outage_cases
from ..core.compare import (
    CAUSED_STATUSES, EPISODE_TYPES, STATUS_DEENERGIZED, STATUS_EXCEEDED, STATUS_IMPROVED, STATUS_NEW,
    STATUS_NOT_COMPARABLE, STATUS_OUT_OF_SERVICE, STATUS_PRECEDENCE, STATUS_PREEXISTING, STATUS_RESOLVED,
    STATUS_WORSENED)
from .overview import worst_voltage


def _time_after(result, row, steps):
    """The time a row's step ends: the next row's label; after the last row, and before time steps missing from the
    axis, its own time plus its step."""
    labels = result['labels']
    if row + 1 < len(labels) and result['hours'][row + 1] - result['hours'][row] <= steps[row] + 1e-9:
        return labels[row + 1]
    moment = result['hours'][row] + steps[row]
    return format_absolute_time(moment) if result.get('absolute') else format_clock(moment)


def _episode_value_text(item, value):
    if value is None:
        return ''
    return loading_text(value) if item['category'] in LOADING_CATEGORIES else '{:.3f} p.u.'.format(value)


def _episode_delta_text(item, value, ref):
    if value is None or ref is None:
        return ''
    return delta_text(value - ref) if item['category'] in LOADING_CATEGORIES else '{:+.3f} p.u.'.format(value - ref)


def _episode_severity(item_episode):
    """(status rank, peak) of one episode: the smaller, the more severe."""
    _item, episode = item_episode
    peak = episode['peak']
    rank = STATUS_PRECEDENCE.index(episode['status']) if episode['status'] in STATUS_PRECEDENCE else len(STATUS_PRECEDENCE)
    return rank, 0.0 if peak is None else peak if episode['criterion'] == 'voltage low' else -peak


def _ordered_episodes(found):
    """Elements by their most severe episode, then name; the episodes of one element in time order."""
    by_element = {}
    for item_episode in found:
        by_element.setdefault((item_episode[0]['category'], item_episode[0]['key']), []).append(item_episode)
    elements = sorted(by_element.values(), key=lambda episodes: (min(_episode_severity(entry) for entry in episodes),
                                                                  episodes[0][0]['element_name'].casefold()))
    return [entry for episodes in elements for entry in sorted(episodes, key=lambda entry: entry[1]['start_row'])]


def _episode_row(case_order, result, item, episode, steps, is_reference):
    status = episode['status']
    return {
        'case_order': case_order, 'row_kind': 'episode', 'case_name': '',
        'element_name': item['element_name'], 'location_text': item.get('location') or '-',
        'element_type': EPISODE_TYPES.get(item['category'], item['category']), 'criterion': episode['criterion'],
        'start_text': result['labels'][episode['start_row']], 'end_text': _time_after(result, episode['end_row'], steps),
        'duration_text': hours_text(episode['hours']),
        'peak_text': _episode_value_text(item, episode['peak']) or 'no voltage',
        'peak_time': result['labels'][episode['peak_row']],
        'reference_text': '' if is_reference else _episode_value_text(item, episode['ref']),
        'delta_text': '' if is_reference else _episode_delta_text(item, episode['peak'], episode['ref']),
        'status': status,
        'violation': 2 if is_reference or status not in CAUSED_STATUSES else 1,
    }


def _n0_episodes(payload, results):
    """ScriptedEpisodes: REF, then every calculated case; a case row ('ID · name') before the episodes of each.

    Only sections with an episode are written; every episode is published.
    """
    sections = []
    reference = find_reference(results)
    if reference is not None and reference.get('episodes'):
        sections.append((reference, _ordered_episodes(reference['episodes']), True))
    for case in outage_cases(results):
        found = [(record['item'], episode) for records in (case.get('comparison') or {}).values()
                 for record in records for episode in record.get('episodes') or ()]
        if found:
            sections.append((case, _ordered_episodes(found), False))
    rows = []
    for case_order, (result, found, is_reference) in enumerate(sections, 0 if reference is not None else 1):
        steps = row_steps(result['hours']) if result.get('hours') else []
        order = 0 if is_reference else case_order
        rows.extend(dict(_episode_row(order, result, item, episode, steps, is_reference), rank=rank)
                    for rank, (item, episode) in enumerate(found))
    names = {(0 if is_reference else case_order): '{} \u00b7 {}'.format(result['id'], _result_name(result))
             for case_order, (result, _found, is_reference) in enumerate(sections, 0 if reference is not None else 1)}
    table, seen = [], set()
    for row in rows:
        if row['case_order'] not in seen:
            seen.add(row['case_order'])
            table.append(dict({field: '' for field in row}, case_order=row['case_order'], row_kind='case',
                              case_name=names[row['case_order']], violation=0))
        table.append(row)
    for position, row in enumerate(table, 1):
        row.pop('rank', None)
        row['row_order'] = position
    payload['ScriptedEpisodes'][:] = table


# Status word as the tables print it and the row colour: 1 red, 2 yellow, 3 green, 0 none.
CHANGE_STATUS = {
    STATUS_NEW: ('new', 1), STATUS_WORSENED: ('worsened', 1), STATUS_EXCEEDED: ('exceeded', 1),
    STATUS_DEENERGIZED: ('de-energised', 1), STATUS_PREEXISTING: ('pre-existing', 2),
    STATUS_IMPROVED: ('improved', 3), STATUS_RESOLVED: ('resolved', 3), STATUS_OUT_OF_SERVICE: ('switched off', 0),
    STATUS_NOT_COMPARABLE: ('not comparable', 2),
    None: ('no result', 0),
}


def _change_value(item, stats, missing):
    if stats is None or stats.get('max') is None:
        return missing
    if item['category'] in LOADING_CATEGORIES:
        return loading_text(stats['max'])
    return '{} p.u.'.format(voltage_text(worst_voltage(item, stats)))


def _change_hours(stats):
    return '-' if stats is None else hours_text(stats.get('hours_over') or 0.0)


def _change_amount(item, status, record):
    """(text, time) of the largest change at the same time step: the decrease for a resolved or improved element,
    otherwise the increase of a loading or the largest voltage change; '-' without one beyond the tolerance."""
    if record is None or status in (STATUS_OUT_OF_SERVICE, STATUS_NOT_COMPARABLE):
        return '-', ''
    lower = status in (STATUS_RESOLVED, STATUS_IMPROVED) and item['category'] in LOADING_CATEGORIES
    value = record['coincident_drop'] if lower else record['coincident_delta']
    if value is None or abs(value) <= change_tolerance(item['category']):
        return '-', ''
    text = delta_text(value) if item['category'] in LOADING_CATEGORIES else '{:+.3f} p.u.'.format(value)
    return text, record['drop_time'] if lower else record['coincident_time']


def _change_rows(reference, case, category):
    """[(sort key, status, row)] of one case: every element violating in REF or in the case, or de-energised."""
    ref_entries = {item['key']: (item, stats) for item, stats in reference['by_category'].get(category, ())}
    case_entries = {item['key']: (item, stats) for item, stats in case['by_category'].get(category, ())}
    records = {record['item']['key']: record for record in case['comparison'].get(category, ())}
    rows = []
    for key in set(ref_entries) | set(records):
        record = records.get(key)
        item = record['item'] if record else ref_entries[key][0]
        ref_stats = ref_entries[key][1] if key in ref_entries else None
        case_stats = case_entries[key][1] if key in case_entries else None
        status = record['status'] if record else None
        in_ref = ref_stats is not None and is_critical(item, ref_stats)
        in_case = case_stats is not None and is_critical(item, case_stats)
        if status == STATUS_OUT_OF_SERVICE:
            in_case, case_stats = False, None
        if not (in_ref or in_case or status == STATUS_DEENERGIZED):
            continue
        word, colour = CHANGE_STATUS[status]
        change, moment = _change_amount(item, status, record)
        missing = 'switched off' if status == STATUS_OUT_OF_SERVICE else (
            'no voltage' if status == STATUS_DEENERGIZED else 'n/a')
        order = STATUS_PRECEDENCE.index(status) if status in STATUS_PRECEDENCE else len(STATUS_PRECEDENCE)
        size = abs((record or {}).get('coincident_delta') or 0.0)
        rows.append(((order, -size, item['element_name'].casefold()), status, {
            'element_name': item['element_name'], 'location_text': item.get('location') or '-', 'status': word,
            'reference_text': _change_value(item, ref_stats, 'n/a'),
            'case_text': _change_value(item, case_stats, missing),
            'reference_hours_text': _change_hours(ref_stats), 'case_hours_text': _change_hours(case_stats),
            'change_text': change, 'change_time': moment, 'violation': colour}))
    return sorted(rows, key=lambda row: row[0])


def _change_tables(payload, results):
    """ScriptedChangeLine, -Transformer and -Voltage, case by case; the statuses of the listed elements are kept
    as case['change_statuses'] so that the case summary counts exactly these rows."""
    reference = find_reference(results)
    if reference is None:
        return
    for category, table in CHANGE_TABLES:
        for case_order, case in enumerate(outage_cases(results), 1):
            # Without a single compared step (nothing converged in the windows) there is no status to list.
            if case.get('comparison') is None or not (case.get('assessment') or {}).get('rows'):
                continue
            listed = _change_rows(reference, case, category)
            case.setdefault('change_statuses', {})[category] = [status for _, status, _ in listed]
            for _, _, row in listed:
                payload[table].append(dict(row, case_order=case_order, case_name=case['name'],
                                           row_order=len(payload[table]) + 1))
