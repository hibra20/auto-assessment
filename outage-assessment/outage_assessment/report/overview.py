"""Overview tables: case matrix, key figures and loading classes."""

from __future__ import annotations

from ..config import LOADING_CATEGORIES, REFERENCE_ID, REFERENCE_NAME
from ..contract import case_name_field, case_text_field
from ..values import _result_name, delta_text, format_limit, hours_text, loading_text, percent_text, voltage_text
from ..settings import change_tolerance, loading_limit, loading_warning, voltage_limits
from ..core.cases import case_blocks, converged, find_reference, is_critical, outage_cases, period_hours
from ..core.compare import paired, primary
from ..core.judgement import _by_name, _loading_delta, _maxima_difference, highlight, limit_status


def _voltage_excess(record):
    lower, upper = voltage_limits(record['item'])
    stats = primary(record)
    return max(lower - stats['min'], stats['max'] - upper)


def loading_classes(category):
    """The loading classes of the pie charts: up to the warning, up to the limit, above the limit."""
    warning, limit = loading_warning(category), loading_limit(category)
    return (('up to {} %'.format(format_limit(warning)), lambda value: value <= warning),
            ('{} to {} %'.format(format_limit(warning), format_limit(limit)), lambda value: value <= limit),
            ('above {} %'.format(format_limit(limit)), lambda value: True))


def _matrix_tables(payload, results, table, entries):
    """Write entries (name, REF text, {case id: text}, violation[, location]) as blocks of CASE_SLOTS cases."""
    cases = outage_cases(results)
    for block_number, block in enumerate(case_blocks(cases), 1):
        for order, entry in enumerate(entries, 1):
            name, ref_text, texts, violation = entry[:4]
            row = {
                'block': block_number,
                'row_order': order,
                'element_name': name,
                'ref_text': ref_text,
                'col_count': len(block),
                'violation': violation,
            }
            if len(entry) > 4:
                row['location_text'] = entry[4]
                row['rank'] = order
            for slot, case in enumerate(block, 1):
                row[case_name_field(slot)] = case['name']
                row[case_text_field(slot)] = texts.get(case['id'], 'n/a')
            payload[table].append(row)


def _stats_by_result(results, category):
    """{result id: {element key: (item, stats)}} for REF and every calculated case."""
    ok = converged(results)
    return {result['id']: {item['key']: (item, stats) for item, stats in result['by_category'][category]} for result in ok}


def _compared_statuses(results, category):
    """{element key: statuses of its time-aligned comparisons in the cases}."""
    found = {}
    for case in outage_cases(results):
        for record in (case.get('comparison') or {}).get(category, ()):
            found.setdefault(record['item']['key'], []).append(record['status'])
    return found


def _violation_flag(item, ref_stats, case_stats_list, compared=()):
    """Row colour from the time-aligned statuses of the element; without a comparison from the period extremes."""
    flags = [highlight(status) for status in compared] or [
        highlight(limit_status({'item': item, 'ref': ref_stats, 'outage': stats})) for stats in case_stats_list]
    if not flags:
        flags = [highlight(limit_status({'item': item, 'ref': ref_stats, 'outage': None}))]
    return 1 if 1 in flags else 2 if 2 in flags else 0


# A case cell of an element the case switches off itself (one of its planned outages): no value, no finding.
SWITCHED_OFF_TEXT = 'switched off'


def switched_off_keys(result, category):
    """Keys of the elements a case switches off itself; empty for REF."""
    return {record['item']['key'] for record in (result.get('comparison') or {}).get(category, ())
            if record.get('out_of_service')}


def share_text(stats, result):
    """' · 18 %': the share of the calculated period beyond the limit; '' when the element never violates it."""
    period = period_hours(result)
    hours = (stats or {}).get('hours_over') or 0.0
    if not period or hours <= 0:
        return ''
    share = min(1.0, hours / period)
    return ' \u00b7 {} %'.format('<1' if share < 0.005 else '{:.0f}'.format(100 * share))


def _element_rows(results, category):
    """[(key, item, {result id: stats})] of every element over its limit in REF or in a case, without the cases'
    own switched-off equipment, and {case id: switched-off keys}."""
    by_result = _stats_by_result(results, category)
    off = {result['id']: switched_off_keys(result, category) for result in converged(results)}
    rows = []
    for key in {key for entries in by_result.values() for key in entries}:
        found = {result_id: entries[key][1] for result_id, entries in by_result.items()
                 if key in entries and key not in off.get(result_id, ())}
        if not found:
            continue
        item = next(entries[key][0] for entries in by_result.values() if key in entries)
        if any(is_critical(item, stats) for stats in found.values()):
            rows.append((key, item, found))
    return rows, off


def _matrix_cells(results, key, found, off, text):
    """REF text and {case id: text} of one element; 'switched off' in the case that switches it off."""
    reference = find_reference(results)
    ref_text = text(found[REFERENCE_ID], reference) if REFERENCE_ID in found else 'n/a'
    texts = {}
    for case in outage_cases(results):
        if key in off.get(case['id'], ()):
            texts[case['id']] = SWITCHED_OFF_TEXT
        else:
            texts[case['id']] = text(found[case['id']], case) if case['id'] in found else 'n/a'
    return ref_text, texts


def _loading_appendix(payload, results, category, table):
    """Every line or transformer over its limit in REF or a case, ranked by its highest loading: per case the
    maximum over the calculated period and the share of the period over the limit."""
    rows, off = _element_rows(results, category)
    compared = _compared_statuses(results, category)
    cell = lambda stats, result: loading_text(stats['max']) + share_text(stats, result)
    listed = []
    for key, item, found in rows:
        ref_text, texts = _matrix_cells(results, key, found, off, cell)
        case_stats = [stats for result_id, stats in found.items() if result_id != REFERENCE_ID]
        peak = max(stats['max'] for stats in found.values())
        listed.append((-peak, item['element_name'].casefold(), item['element_name'], ref_text, texts,
                       _violation_flag(item, found.get(REFERENCE_ID), case_stats, compared.get(key, ())),
                       item.get('location') or '-'))
    _matrix_tables(payload, results, table, [entry[2:] for entry in sorted(listed, key=lambda entry: entry[:2])])


def worst_voltage(item, stats):
    """The extreme of a node that lies furthest from its band (outside it, or nearest to a limit inside it)."""
    lower, upper = voltage_limits(item)
    return stats['min'] if lower - stats['min'] >= stats['max'] - upper else stats['max']


def _voltage_appendix(payload, results):
    """Every node outside its band in REF or a case, ranked by how far: per case its worst voltage over the
    calculated period and the share of the period outside the band."""
    rows, off = _element_rows(results, 'voltage')
    compared = _compared_statuses(results, 'voltage')
    listed = []
    for key, item, found in rows:
        cell = lambda stats, result, item=item: voltage_text(worst_voltage(item, stats)) + share_text(stats, result)
        ref_text, texts = _matrix_cells(results, key, found, off, cell)
        case_stats = [stats for result_id, stats in found.items() if result_id != REFERENCE_ID]
        excess = max(_voltage_excess({'item': item, 'ref': None, 'outage': stats}) for stats in found.values())
        listed.append((-excess, item['element_name'].casefold(), item['element_name'], ref_text, texts,
                       _violation_flag(item, found.get(REFERENCE_ID), case_stats, compared.get(key, ())),
                       item.get('location') or '-'))
    _matrix_tables(payload, results, 'ScriptedAppendixVoltage', [entry[2:] for entry in sorted(listed, key=lambda entry: entry[:2])])


def _top_lines_by_case(payload, results):
    by_result = _stats_by_result(results, 'line')
    ranked = {}
    for result_id, entries in by_result.items():
        ordered = sorted(entries.values(), key=lambda entry: (-entry[1]['max'], entry[0]['element_name'].casefold()))
        ranked[result_id] = ['{} - {}'.format(item['element_name'], loading_text(stats['max'])) for item, stats in ordered]
    cases = outage_cases(results)
    rows = []
    for rank in range(1, max((len(texts) for texts in ranked.values()), default=0) + 1):
        reference = ranked.get(REFERENCE_ID, [])
        texts = {case['id']: ranked[case['id']][rank - 1] if rank <= len(ranked.get(case['id'], [])) else 'n/a' for case in cases}
        rows.append((str(rank), reference[rank - 1] if rank <= len(reference) else 'n/a', texts, 0))
    _matrix_tables(payload, results, 'ScriptedTopLinesByCase', rows)


def _violation_counts(result):
    """Lines, transformers and nodes over their limit in the calculated period; a case's own switched-off
    equipment is no finding of it."""
    return tuple(sum(1 for item, stats in result['by_category'][category]
                     if is_critical(item, stats) and item['key'] not in switched_off_keys(result, category))
                 for category in ('line', 'transformer', 'voltage'))


# Bands of the share of the calculated period a line or transformer is over its limit (upper bound inclusive).
SHARE_BANDS = (('share_low', 0.10), ('share_mid', 0.25), ('share_high', 0.50), ('share_top', None))


def _time_share(payload, results):
    """Per result: lines and transformers over their limit, counted by the share of the period they are over it."""
    reference = find_reference(results)
    ordered = ([reference] if reference else []) + outage_cases(results)
    for order, result in enumerate(ordered):
        row = {'case_order': order, 'case_name': _result_name(result)}
        row.update({field: 0 for field, _ in SHARE_BANDS})
        period = period_hours(result)
        for category in LOADING_CATEGORIES:
            off = switched_off_keys(result, category)
            for item, stats in result['by_category'][category]:
                if item['key'] in off or not is_critical(item, stats):
                    continue
                share = (stats.get('hours_over') or 0.0) / period if period else 0.0
                field = next(field for field, upper in SHARE_BANDS if upper is None or share <= upper)
                row[field] += 1
        payload['ScriptedTimeShare'].append(row)


def _case_counts(payload, results):
    reference = find_reference(results)
    ordered = ([reference] if reference else []) + outage_cases(results)
    for order, result in enumerate(ordered):
        lines, transformers, nodes = _violation_counts(result)
        payload['ScriptedCaseCounts'].append({
            'case_order': order,
            'case_name': _result_name(result),
            'line_count': lines,
            'transformer_count': transformers,
            'node_count': nodes,
        })


def _pies(payload, results):
    reference = find_reference(results)
    for category, table in (('line', 'ScriptedPieLines'), ('transformer', 'ScriptedPieTransformers')):
        classes = loading_classes(category)
        counts = [0] * len(classes)
        if reference is not None:
            for _, stats in reference['by_category'][category]:
                counts[next(index for index, (_, fits) in enumerate(classes) if fits(stats['max']))] += 1
        for order, ((label, _), count) in enumerate(zip(classes, counts), 1):
            payload[table].append({'sort_order': order, 'class_label': label, 'element_count': count})


def _line_bars(payload, results):
    best = {}
    for result in converged(results):
        for item, stats in result['by_category']['line']:
            current = best.get(item['key'])
            if current is None or stats['max'] > current[1]:
                best[item['key']] = (item['element_name'], stats['max'], _result_name(result))
    for rank, (name, value, case_name) in enumerate(sorted(best.values(), key=lambda entry: (-entry[1], entry[0].casefold())), 1):
        # The bar is drawn as a stack of three series of which only the one of its loading class carries the
        # value, so its colour follows the warning threshold and the limit of the settings.
        warning, limit = loading_warning('line'), loading_limit('line')
        payload['ScriptedLineLoadingBars'].append({
            'rank': rank, 'element_name': name, 'max_value': value, 'case_name': case_name,
            'value_ok': value if value <= warning else 0.0,
            'value_warning': value if warning < value <= limit else 0.0,
            'value_over': value if value > limit else 0.0})


def _line_pairs(results, case):
    return [record for record in paired(results, 'line', case, True) if record['ref'] is not None and record['outage'] is not None]


def _case_metrics(payload, results):
    reference = find_reference(results)
    rows = []
    if reference is not None and reference['by_category']['line']:
        top = max(reference['by_category']['line'], key=lambda entry: (entry[1]['max'], -len(entry[0]['element_name'])))
        voltages = [stats for _, stats in reference['by_category']['voltage']]
        rows.append({
            'order': 0,
            'name': REFERENCE_NAME,
            'max': top[1]['max'],
            'element': top[0]['element_name'],
            'delta': None,
            'delta_element': '',
            'difference': None,
            'hours': None,
            'coverage': None,
            'voltage': voltages and (min(s['min'] for s in voltages), max(s['max'] for s in voltages)),
        })
    for order, case in enumerate(outage_cases(results), 1):
        pairs = _line_pairs(results, case)
        lines = [record for record in paired(results, 'line', case, True) if record['outage'] is not None]
        top = max(lines, key=lambda record: (record['outage']['max'], -len(_by_name(record))), default=None)
        rising = max((record for record in pairs if _loading_delta(record) is not None), key=_loading_delta, default=None)
        nodes = [record['outage'] for record in paired(results, 'voltage', case, True) if record['outage'] is not None]
        assessment = case.get('assessment') or {}
        rows.append({
            'order': order,
            'name': case['name'],
            'max': top['outage']['max'] if top else None,
            'element': top['item']['element_name'] if top else '-',
            'delta': _loading_delta(rising) if rising else None,
            'delta_element': rising['item']['element_name'] if rising else '',
            'difference': _maxima_difference(rising) if rising else None,
            'hours': assessment.get('caused_hours'),
            'coverage': assessment.get('coverage'),
            'voltage': nodes and (min(s['min'] for s in nodes), max(s['max'] for s in nodes)),
        })
    for row in rows:
        payload['ScriptedCaseMetrics'].append({
            'case_order': row['order'],
            'case_name': row['name'],
            'max_line_text': loading_text(row['max']),
            'max_line_element': row['element'],
            'coincident_delta_text': '-' if row['delta'] is None else '{} - {}'.format(delta_text(row['delta']), row['delta_element']),
            'maxima_difference_text': delta_text(row['difference']),
            'violation_hours_text': hours_text(row['hours']),
            'voltage_range_text': '{:.3f}-{:.3f} p.u.'.format(*row['voltage']) if row['voltage'] else 'n/a',
            'coverage_text': percent_text(row['coverage']) if row['order'] else 'full period',
        })
    named = [row for row in rows if row['max'] is not None]
    if named:
        top = max(named, key=lambda row: row['max'])
        pair = max((row for row in rows if row['delta'] is not None and row['delta'] > change_tolerance('line')), key=lambda row: row['delta'], default=None)
        payload['ScriptedKpis'].append({
            'highest_text': '{} · {}'.format(loading_text(top['max']), top['element']),
            'highest_caption': 'Highest observed line loading across all cases',
            'highest_violation': 1 if top['max'] > loading_limit('line') else 0,
            'delta_text': '{} · {}'.format(delta_text(pair['delta']), pair['name']) if pair else 'no increase',
            'delta_caption': 'Largest coincident loading increase compared with Reference at the same time step' if pair
            else 'No line loads more than in Reference at the same time step',
        })
