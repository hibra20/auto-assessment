"""Critical elements with their detail matrices."""

from __future__ import annotations

from ..config import LEVEL_N0, N1_NOT_CALCULATED, N1_PRIME, N1_PRIME_ALONE, N1_REFERENCE, REFERENCE_NAME
from ..contract import CASE_SLOTS, DETAIL_SLOTS, case_name_field, case_text_field
from ..values import element_label, format_limit, hours_text
from ..settings import loading_warning
from ..pf.objects import element_grid_name
from ..core.criteria import CRITERIA, CRITERION_UNIT, QUALITY_STATUSES, REPORT_CATEGORY, element_thresholds
from ..core.statistics import element_counters
from ..core.cases import find_reference, is_critical
from .texts import (
    CATEGORY_TYPES, CRITERION_LABELS, STATUS_LETTERS, _element_group, _n1_cases, _names, _time_text,
    _voltage_level_text, criterion_limit_text, criterion_value_text)


def _scope(payload, results):
    """D01: monitored, critical and not completely evaluable elements per level, grid, voltage level and class."""
    table = payload['ScriptedScope']
    reference = find_reference(results)
    if reference is not None:
        n0 = {}
        for category in ('line', 'transformer', 'voltage'):
            for item, stats in reference['by_category'].get(category, ()):
                kv = item.get('nominal_kv') if category == 'voltage' else None
                key = (element_grid_name(item.get('object')) or '-', '{} kV'.format(format_limit(kv)) if kv else '-',
                       REPORT_CATEGORY[category])
                entry = n0.setdefault(key, [0, 0, 0])
                entry[0] += 1
                entry[1] += bool(stats is not None and is_critical(item, stats))
                entry[2] += stats is None
        for (grid, level_text, category), (monitored, critical, incomplete) in sorted(n0.items()):
            table.append({
                'case_order': 0,
                'case_name': REFERENCE_NAME,
                'level': LEVEL_N0,
                'grid_name': grid,
                'voltage_level': level_text,
                'element_class': CATEGORY_TYPES[category],
                'monitored': monitored,
                'critical': critical,
                'incomplete': incomplete,
            })
    for order, case, entry in _n1_cases(results):
        stats = entry['statistics']
        for (grid, level_text, category), counts in sorted(stats['scope'].items()):
            table.append({
                'case_order': order,
                'case_name': case['name'],
                'level': stats['level'],
                'grid_name': grid or '-',
                'voltage_level': level_text,
                'element_class': CATEGORY_TYPES[category],
                'monitored': counts['monitored'],
                'critical': counts['critical'],
                'incomplete': counts['incomplete'],
            })


def _outage_windows(payload, request):
    """H04/D02: every planned outage of every case with its PowerFactory object, equipment and window (Gantt rows)."""
    order = 0
    origin = None
    rows = []
    for case_order, plan in enumerate(request.get('cases') or (), 1):
        for record in plan['members']:
            start, end = plan['windows'].get(record['key'], (None, None))
            rows.append((case_order, plan, record, start, end))
            if start is not None:
                origin = start if origin is None else min(origin, start)
    for case_order, plan, record, start, end in rows:
        order += 1
        payload['ScriptedOutageWindows'].append({
            'row_order': order, 'case_order': case_order, 'case_name': plan['name'], 'outage_name': record['name'],
            'outage_path': record['key'], 'equipment_name': record.get('equipment_name') or '-',
            'start_text': _time_text(start), 'end_text': _time_text(end),
            'start_hours': (start - origin) / 3600.0 if start is not None and origin is not None else 0.0,
            'end_hours': (end - origin) / 3600.0 if end is not None and origin is not None else 0.0,
            'gantt_label': '{} · {}'.format(plan['name'], record['name']),
            # The window chart stacks an invisible bar of start_hours and a visible bar of this duration: the
            # range (Gantt) chart of PowerFactory 2026 SP1 does not draw the end column.
            'duration_hours': (end - start) / 3600.0 if None not in (start, end) and origin is not None else 0.0,
            # The tabular report prints the duration as text: a number would follow the Windows culture of the export.
            'duration_text': hours_text((end - start) / 3600.0) if None not in (start, end) else '-'})


def _element_view(results):
    """Per element and criterion: the n-1 reference extreme over every case and the (n-1)' extreme and counters per case."""
    view = {}
    for order, case, entry in _n1_cases(results):
        stats = entry['statistics']
        meta = _names(entry)
        prime = stats['level'] == N1_PRIME
        alone = stats['level'] == N1_PRIME_ALONE
        switched = set(stats.get('switched_off_keys') or ())
        elements = set(stats['element_extremes']) | set(stats['element_status'])
        elements |= {element for element, _criterion in stats.get('implicit_unassessed', ())}
        if stats['element_pairs']['failed'] or stats['element_pairs']['missing_time']:
            elements |= set(meta['elements']) - switched
        for element in elements:
            group = _element_group(meta, element)
            for criterion in (('loading',) if group != 'node' else ('voltage_low', 'voltage_high')):
                record = view.setdefault((element, criterion), {
                    'element': element,
                    'criterion': criterion,
                    'group': group,
                    'name': meta['elements'].get(element, element),
                    'grid': meta['grids'].get(element) or '-',
                    'voltage_level': _voltage_level_text(meta, element),
                    'threshold': element_thresholds(meta, element).get(criterion),
                    'reference': None,
                    'cases': {},
                    'statuses': set(),
                    'quality': False,
                    'no_reference': alone,
                })
                extremes = stats['element_extremes'].get(element, {})
                found = extremes.get((criterion, 'reference'))
                if not alone and found is not None and (
                        record['reference'] is None or found[0] > record['reference'][0]):
                    record['reference'] = found
                counters = element_counters(stats, element, criterion)
                explicit = {status: count for status, count in counters.items()
                            if count and status not in ('OK', 'NOT_APPLICABLE')}
                evaluated = any(count for status, count in counters.items() if status not in QUALITY_STATUSES)
                if alone and explicit.get('PRE_EXISTING'):
                    record['statuses'].add('PRE_EXISTING')      # for colour and rank; never shown as a counter
                if not prime:
                    explicit = {status: count for status, count in explicit.items() if status in QUALITY_STATUSES}
                record['statuses'] |= {status for status, count in explicit.items() if count}
                record['quality'] |= any(explicit.get(status) for status in QUALITY_STATUSES)
                if prime or alone:
                    record['cases'][case['id']] = {'extreme': extremes.get((criterion, 'scenario')), 'counts': explicit,
                                                   'switched_off': element in switched, 'evaluated': evaluated}
        for element in switched:
            for criterion in CRITERIA:
                record = view.get((element, criterion))
                if record is not None and (prime or alone):
                    record['cases'][case['id']] = {'extreme': None, 'counts': {}, 'switched_off': True}
    # An element without a value beyond the recording limits in an examined scenario lies inside them there.
    examined = [case['id'] for _order, case, entry in _n1_cases(results)
                if entry['statistics']['level'] != N1_REFERENCE and entry['statistics']['coverage']['pairs_examined']]
    for record in view.values():
        for case_id in examined:
            record['cases'].setdefault(case_id, {'extreme': None, 'counts': {}, 'switched_off': False})
    return view


def _conspicuous(record):
    """An element and criterion the detail report lists: a finding, a quality problem, a reference violation or a warning."""
    if record['statuses'] - {'OK'} or record['quality']:
        return True
    sizes = [record['reference']] + [entry['extreme'] for entry in record['cases'].values()]
    if any(found is not None and found[0] > 0 for found in sizes):
        return True
    if record['criterion'] == 'loading':
        warning = loading_warning(record['group'])
        return any(found is not None and found[1] >= warning for found in sizes)
    return False


def _rank(record):
    """Main-report order: NEW/WORSENED first, then absolute violations and quality, then the rest; worst first."""
    group = 0 if record['statuses'] & {'NEW', 'WORSENED'} else 1 if (
        record['statuses'] & {'PRE_EXISTING', 'IMPROVED'} or record['quality'] or
        (record['reference'] is not None and record['reference'][0] > 0)) else 2
    sizes = [found[0] for found in [record['reference']] + [entry['extreme'] for entry in record['cases'].values()]
             if found is not None]
    return (group, -(max(sizes) if sizes else float('-inf')), record['name'].casefold())


def _counter_text(counts):
    parts = ['{} {}'.format(letter, counts[status]) for status, letter in STATUS_LETTERS if counts.get(status)]
    quality = sum(counts.get(status, 0) for status in QUALITY_STATUSES)
    if quality:
        parts.append('Q {}'.format(quality))
    return ' · '.join(parts)


def _extreme_text(criterion, found, with_key=False, missing='inside recording limits'):
    if found is None:
        return missing
    text = criterion_value_text(criterion, found[1])
    if with_key:
        text += '\n{} · {}'.format(_time_text(found[2]), element_label(found[3]) if found[3] else '-')
    return text


def _missing_text(entry):
    """What no recorded value of (n-1)' means: inside the recording limits, but only for the results that were evaluated."""
    if not any(entry['counts'].get(status) for status in QUALITY_STATUSES):
        return 'inside recording limits'
    return 'inside recording limits where evaluated' if entry['evaluated'] else 'not evaluated'


def _reference_extreme_text(criterion, record, with_key=False):
    """The n-1 side of an element; without n-1 in the run it says so instead of 'inside recording limits'.

    Beside results that could not be evaluated, no recorded value may also be a missing one.
    """
    if record is not None and record['no_reference']:
        return N1_NOT_CALCULATED
    return _extreme_text(criterion, record['reference'] if record else None, with_key,
                         'no value recorded' if record and record['quality'] else 'inside recording limits')


def _case_cell(record, case_id, with_key=False, counters=True):
    entry = record['cases'].get(case_id)
    if entry is None:
        return 'n/a'
    if entry['switched_off']:
        return 'switched off by the case'
    text = _extreme_text(record['criterion'], entry['extreme'], with_key, _missing_text(entry))
    counted = _counter_text(entry['counts']) if counters else ''
    return text + ('\n' + counted if counted else '')


def _record_violation(record):
    if record['statuses'] & {'NEW', 'WORSENED'}:
        return 1
    return 2 if record['statuses'] & {'PRE_EXISTING', 'IMPROVED'} or record['quality'] or (
        record['reference'] is not None and record['reference'][0] > 0) else 0


def _prime_columns(results):
    return [(case['id'], case['name']) for _order, case, entry in _n1_cases(results)
            if entry['statistics']['level'] != N1_REFERENCE]


def _block_rows(payload, table, columns, entries, slots, priority=None):
    """entries (name, ref text, {column id: text}, violation) as blocks of `slots` scenario columns; any number of
    blocks, every entry in every block (nothing is cut). `priority` is accepted for the callers' ranking only."""
    blocks = [columns[start:start + slots] for start in range(0, len(columns), slots)] or [[]]
    for number, block in enumerate(blocks, 1):
        for order, (name, ref_text, texts, violation) in enumerate(entries, 1):
            row = {
                'block': number,
                'row_order': order,
                'element_name': name,
                'ref_text': ref_text,
                'col_count': len(block),
                'violation': violation,
            }
            for slot, column in enumerate(block, 1):
                row[case_name_field(slot)] = column[1]
                row[case_text_field(slot)] = texts.get(column[0], 'n/a')
            payload[table].append(row)


def _critical_elements(payload, results, view, notes):
    """H07: every conspicuous line, transformer and node, most critical first."""
    columns = _prime_columns(results)
    tables = {'line': 'ScriptedCriticalLines', 'transformer': 'ScriptedCriticalTransformers', 'node': 'ScriptedCriticalNodes'}
    for group in ('line', 'transformer', 'node'):
        if group == 'node':
            records = _node_records(view)
        else:
            records = [record for record in view.values() if record['group'] == group and _conspicuous(record)]
        records.sort(key=_rank)
        notes[group] = (len(records), len(records))
        entries = []
        for record in records:
            if group == 'node':
                low, high = record['low'], record['high']
                ref_text = N1_NOT_CALCULATED if (low or high)['no_reference'] else '{} / {}'.format(
                    _reference_extreme_text('voltage_low', low).split(' p.u.')[0],
                    _reference_extreme_text('voltage_high', high))
                texts = {case_id: _node_cell(low, high, case_id) for case_id, _ in columns}
            else:
                ref_text = N1_NOT_CALCULATED if record['no_reference'] else '{} ({})'.format(
                    _reference_extreme_text(record['criterion'], record),
                    criterion_limit_text(record['criterion'], record['threshold']))
                texts = {case_id: _case_cell(record, case_id) for case_id, _ in columns}
            entries.append((record['name'], ref_text, texts, _record_violation(record)))
        _block_rows(payload, tables[group], columns, entries, CASE_SLOTS)


def _node_records(view):
    """Nodes with their low and high voltage records side by side (H07 shows both directions in one row)."""
    nodes = {}
    for (element, criterion), record in view.items():
        if record['group'] != 'node':
            continue
        nodes.setdefault(element, {'low': None, 'high': None})['low' if criterion == 'voltage_low' else 'high'] = record
    merged = []
    for element, pair in nodes.items():
        parts = [part for part in (pair['low'], pair['high']) if part is not None]
        if not any(_conspicuous(part) for part in parts):
            continue
        ranked = min(parts, key=_rank)
        merged.append(dict(ranked, low=pair['low'], high=pair['high'], statuses=set().union(*(p['statuses'] for p in parts)),
                           quality=any(p['quality'] for p in parts)))
    return merged


def _node_cell(low, high, case_id):
    entries = [(record, record['cases'].get(case_id)) for record in (low, high) if record is not None]
    if not any(entry for _, entry in entries):
        return 'n/a'
    if any(entry and entry['switched_off'] for _, entry in entries):
        return 'switched off by the case'
    values, counts, recorded = [], {}, True
    for record, entry in entries:
        if entry is None:
            continue
        values.append(_extreme_text(record['criterion'], entry['extreme'], missing=_missing_text(entry)).replace(' p.u.', ''))
        recorded = recorded and entry['extreme'] is not None
        for status, count in entry['counts'].items():
            counts[status] = counts.get(status, 0) + count
    counted = _counter_text(counts)
    return ' / '.join(values) + ' p.u.' * recorded + ('\n' + counted if counted else '')


def _detail_matrices(payload, results, view):
    """D04-D06b: every conspicuous element, blocks of three scenarios, each extreme with its study time and contingency."""
    columns = _prime_columns(results)
    for table, group, criterion in (('ScriptedDetailLines', 'line', 'loading'),
                                    ('ScriptedDetailTransformers', 'transformer', 'loading'),
                                    ('ScriptedDetailVoltageLow', 'node', 'voltage_low'),
                                    ('ScriptedDetailVoltageHigh', 'node', 'voltage_high')):
        records = [record for record in view.values()
                   if record['group'] == group and record['criterion'] == criterion and _conspicuous(record)]
        records.sort(key=lambda record: (record['grid'].casefold(), record['voltage_level'], record['name'].casefold()))
        entries = []
        for record in records:
            name = '{}\n{}'.format(record['name'], ' · '.join(part for part in (
                record['grid'], record['voltage_level'], criterion_limit_text(criterion, record['threshold'])) if part and part != '-'))
            texts = {case_id: _case_cell(record, case_id, with_key=True, counters=False) for case_id, _ in columns}
            entries.append((name, _reference_extreme_text(criterion, record, with_key=True), texts,
                            _record_violation(record)))
        _block_rows(payload, table, columns, entries, DETAIL_SLOTS, [_rank(record) for record in records])


def _classification(payload, results, view):
    """D07: element x scenario status counters, as text in blocks of three and as full integer counters."""
    columns = _prime_columns(results)
    by_case = {case['id']: (order, case, entry) for order, case, entry in _n1_cases(results)}
    records = sorted((record for record in view.values() if _conspicuous(record)),
                     key=lambda record: (record['group'] != 'line', record['group'] != 'transformer', record['grid'].casefold(),
                                         record['name'].casefold(), record['criterion']))
    entries = []
    for record in records:
        texts = {}
        for case_id, case_name in columns:
            order, case, entry = by_case[case_id]
            cell = record['cases'].get(case_id)
            if cell is None:
                texts[case_id] = 'n/a'
                continue
            if cell['switched_off']:
                texts[case_id] = 'switched off by the case'
                continue
            counters = element_counters(entry['statistics'], record['element'], record['criterion'])
            if entry['statistics']['level'] == N1_PRIME_ALONE:
                exceeded = counters.get('PRE_EXISTING') or 0
                rest = _counter_text(dict(counters, PRE_EXISTING=0))
                texts[case_id] = ' · '.join(part for part in (
                    'exceeded {}'.format(exceeded) if exceeded else '', rest) if part) or 'OK only'
                continue
            texts[case_id] = _counter_text(counters) or 'OK only'
        entries.append((record['name'], '{} ({})'.format(CRITERION_LABELS[record['criterion']], CRITERION_UNIT[record['criterion']]),
                        texts, _record_violation(record)))
    _block_rows(payload, 'ScriptedClassificationMatrix', columns, entries, DETAIL_SLOTS, [_rank(record) for record in records])
