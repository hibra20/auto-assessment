"""n-0 comparison of a planning case with the reference, and its violation episodes."""

from __future__ import annotations

from ..config import LOADING_CATEGORIES, VARIABLES
from ..runtime.errors import OutageAssessmentError
from ..settings import change_tolerance, loading_limit, voltage_limits
from .series import (
    MISSING, UNUSABLE_COUNTS, _without_load, array_value, axis_gap_rows, convergence_unknown_rows, merge_intervals,
    nonconverged_rows, row_statistics, row_steps, unusable_rows, unvalued_rows, window_coverage, window_rows)
from .cases import AXIS_MISMATCH, CONVERGED, _same_time_axis, find_reference, is_critical, violates_new_edge
from .classification import opposite_edges

# Each element is only ever compared with itself (same full PowerFactory path).
STATUS_NEW = 'NEW'
STATUS_WORSENED = 'WORSENED'
STATUS_PREEXISTING = 'PRE-EXISTING'
STATUS_IMPROVED = 'IMPROVED'
STATUS_RESOLVED = 'RESOLVED'
STATUS_EXCEEDED = 'EXCEEDED'
STATUS_DEENERGIZED = 'DE-ENERGISED'
STATUS_OUT_OF_SERVICE = 'OUT OF SERVICE'
STATUS_OK = 'OK'
# A violation on one side at a time step at which the other side has no usable result.
STATUS_NOT_COMPARABLE = 'NOT COMPARABLE'
CAUSED_STATUSES = (STATUS_NEW, STATUS_WORSENED, STATUS_EXCEEDED)
EXCEEDED_STATUSES = CAUSED_STATUSES + (STATUS_PREEXISTING, STATUS_IMPROVED)
# The status of an element is the most severe status of any of its time steps.
STATUS_PRECEDENCE = (STATUS_NEW, STATUS_WORSENED, STATUS_EXCEEDED, STATUS_DEENERGIZED, STATUS_NOT_COMPARABLE,
                     STATUS_PREEXISTING, STATUS_IMPROVED, STATUS_RESOLVED, STATUS_OUT_OF_SERVICE, STATUS_OK)


def paired(results, category, case=None, windowed=False):
    """One record per element with its REF and case statistics.

    `windowed` returns the time-aligned comparison of the case inside its
    assessment rows (its outage windows and every step where it differs from
    the reference); otherwise whole-period statistics. Without a case only REF
    is read.
    """
    if windowed and case is not None and case.get('comparison') is not None:
        return list(case['comparison'].get(category, ()))
    reference = find_reference(results)
    records = {}
    for side, result in (('ref', reference), ('outage', case)):
        if result is None or result['status'] != CONVERGED:
            continue
        for item, stats in result['by_category'].get(category, ()):
            if stats is None:
                continue
            record = records.setdefault(item['key'], {'item': item, 'ref': None, 'outage': None})
            record[side] = stats
    return list(records.values())


def primary(record):
    """The case where it was calculated, otherwise REF."""
    return record['outage'] if record['outage'] is not None else record['ref']


def excess_function(item):
    """excess() of one element with its limits looked up once."""
    if item['category'] in LOADING_CATEGORIES:
        limit = loading_limit(item['category'])
        return lambda value: value - limit if value > limit else 0.0
    lower, upper = voltage_limits(item)
    return lambda value: lower - value if value < lower else value - upper if value > upper else 0.0


def excess(item, value):
    """How far a value lies beyond its limit; 0 on or inside the limit."""
    return excess_function(item)(value)


def _tolerance(item):
    return change_tolerance(item['category'])


def _band_distance(item):
    """How far a voltage lies beyond its band; negative inside it, the larger the nearer to a limit."""
    lower, upper = voltage_limits(item)
    return lambda value: max(lower - value, value - upper)


def _changes_edge(item, in_ref, in_case, ref_value, case_value):
    """True when both values violate the voltage band, one below and the other above it."""
    return bool(in_ref and in_case) and item['category'] == 'voltage' and opposite_edges(
        ref_value, case_value, *voltage_limits(item))


def _classify(in_ref, in_case, tolerance, changed_edge, unreferenced):
    """Status of one time step from the two excesses; None stands for a missing value.

    `changed_edge`: an undervoltage in REF is an overvoltage in the case or the other way round; the case causes
    that violation, so it is NEW whatever the two excesses are.
    `unreferenced`: the status of a violation where there is no value of REF. It is not comparable; only without any
    reference to compare with is it EXCEEDED.
    """
    if in_case is None:
        # A value only in REF: the case cuts the element off (or switches it off, which compare_element marks).
        return STATUS_DEENERGIZED if in_ref is not None else None
    if in_ref is None:
        return unreferenced if in_case > 0 else STATUS_OK
    if in_case > 0 and (in_ref == 0 or changed_edge):
        return STATUS_NEW
    if in_case > 0:
        if in_case > in_ref + tolerance:
            return STATUS_WORSENED
        if in_case < in_ref - tolerance:
            return STATUS_IMPROVED
        return STATUS_PREEXISTING
    return STATUS_RESOLVED if in_ref > 0 else STATUS_OK


def _worst_status(statuses):
    present = set(statuses)
    return next((status for status in STATUS_PRECEDENCE if status in present), STATUS_OK)


def _in_service(value, is_loading):
    """Whether equipment of the case's own outages is back at a step outside their windows: it has a value, a line or
    transformer carries load. PowerFactory can switch it on one step after the end of the window."""
    return value != MISSING and not (is_loading and _without_load(value))


def compare_element(item, case_values, ref_values, rows, steps, labels, out_of_service=False, gaps=(),
                    compared=True, off_rows=None):
    """Time-aligned comparison of one element over `rows`.

    `case_values` or `ref_values` may be None when the element has no series
    there (a node without voltage during the whole case). The coincident delta
    max_t(case(t) - ref(t)) is what the case adds; the difference of the maxima
    is kept separately and must not be confused with it.

    `out_of_service`: an outage of the case switches the element off, at the rows `off_rows` (None: at all). It is
    compared at the others, where it is back in service: only a finding there changes its status OUT OF SERVICE.
    """
    is_loading = item['category'] in LOADING_CATEGORIES
    in_service = [] if not out_of_service or off_rows is None or case_values is None else [
        row for row in rows if row not in off_rows and _in_service(case_values[row], is_loading)]
    if in_service:
        rows = in_service
    measure = excess_function(item)
    tolerance = _tolerance(item)
    unreferenced = STATUS_NOT_COMPARABLE if compared else STATUS_EXCEEDED
    statuses = []
    caused_rows = []
    violated_rows = []
    new_rows = []
    worsened_rows = []
    findings = []
    caused = violated = ref_violated = dark = 0.0
    best = lowest = None
    # The highest value of each side (of a node: the one furthest from its band) with the other side at that step.
    size_of = (lambda value: value) if is_loading else _band_distance(item)
    case_peak = ref_peak = None
    for row in rows:
        case_value = array_value(case_values, row) if case_values is not None else None
        ref_value = array_value(ref_values, row) if ref_values is not None else None
        if case_value is None and ref_value is None:
            continue
        if case_value is not None and (case_peak is None or size_of(case_value) > case_peak[0]):
            case_peak = size_of(case_value), case_value, labels[row], ref_value
        if ref_value is not None and (ref_peak is None or size_of(ref_value) > ref_peak[0]):
            ref_peak = size_of(ref_value), ref_value, labels[row], case_value
        in_case = None if case_value is None else measure(case_value)
        in_ref = None if ref_value is None else measure(ref_value)
        status = _classify(in_ref, in_case, tolerance, _changes_edge(item, in_ref, in_case, ref_value, case_value),
                           unreferenced)
        if status is None:
            continue
        statuses.append(status)
        if (in_case is not None and in_case > 0) or (status == STATUS_DEENERGIZED and not is_loading):
            findings.append((row, status, case_value, ref_value))
        weight = steps[row]
        if status in CAUSED_STATUSES:
            caused += weight
            caused_rows.append(row)
            if status == STATUS_NEW:
                new_rows.append(row)
            elif status == STATUS_WORSENED:
                worsened_rows.append(row)
        if status == STATUS_DEENERGIZED:
            dark += weight
        if in_case is not None and in_case > 0:
            violated += weight
            violated_rows.append(row)
        if in_ref is not None and in_ref > 0:
            ref_violated += weight
        if case_value is not None and ref_value is not None:
            change = case_value - ref_value
            size = change if is_loading else abs(change)
            if best is None or size > best[0]:
                best = (size, change, labels[row])
            if lowest is None or change < lowest[0]:
                lowest = (change, labels[row])
    # Equipment the case itself switches off is no finding of the case.
    if out_of_service:
        statuses = statuses + [STATUS_OUT_OF_SERVICE] if in_service else [STATUS_OUT_OF_SERVICE]
    status = _worst_status(statuses)
    case_stats = row_statistics(case_values, labels, rows) if case_values is not None else None
    ref_stats = row_statistics(ref_values, labels, rows) if ref_values is not None else None
    difference = case_stats['max'] - ref_stats['max'] if case_stats and ref_stats else None
    return {'item': item, 'ref': ref_stats, 'outage': case_stats, 'status': status,
            'coincident_delta': best[1] if best else None, 'coincident_time': best[2] if best else '',
            'coincident_drop': lowest[0] if lowest else None, 'drop_time': lowest[1] if lowest else '',
            'maxima_difference': difference, 'case_peak': case_peak and case_peak[1:],
            'ref_peak': ref_peak and ref_peak[1:], 'caused_hours': caused, 'violation_hours': violated,
            'ref_violation_hours': ref_violated, 'deenergized_hours': dark, 'out_of_service': status == STATUS_OUT_OF_SERVICE,
            'caused_rows': caused_rows if status != STATUS_OUT_OF_SERVICE else [],
            'violated_rows': violated_rows if status != STATUS_OUT_OF_SERVICE else [],
            'new_rows': new_rows if status != STATUS_OUT_OF_SERVICE else [],
            'worsened_rows': worsened_rows if status != STATUS_OUT_OF_SERVICE else [],
            'episodes': [] if status == STATUS_OUT_OF_SERVICE else build_episodes(item, findings, steps, gaps)}


def _ever_violates(item):
    """True when the series is beyond its limit at any time step."""
    stats = item.get('statistics') or row_statistics(item['values'], range(len(item['values'])), range(len(item['values'])))
    return is_critical(item, stats)


def _spill_rows(case_items, ref_items, inside, row_count):
    """Rows outside the outage windows where the case differs from the reference.

    In a case only its own outages differ from the reference, so a difference
    outside their windows means PowerFactory applied them elsewhere (a shifted
    window, a switching state that outlasts the outage) and is assessed too.
    So is every row where the case violates a limit REF never violates, however
    small the difference: the case is over the limit there and REF is not.
    """
    outside = []
    start = None
    inside_set = set(inside)
    for row in range(row_count + 1):
        free = row < row_count and row not in inside_set
        if free and start is None:
            start = row
        elif not free and start is not None:
            outside.append((start, row))
            start = None
    spill = set()
    for key, item in case_items.items():
        reference = ref_items.get(key)
        case_values = item['values']
        if _ever_violates(item) and not (reference and _ever_violates(reference)):
            measure = excess_function(item)
            spill.update(row for lo, hi in outside for row in range(lo, hi)
                         if case_values[row] != MISSING and measure(case_values[row]) > 0)
        if reference is None:
            continue
        ref_values = reference['values']
        tolerance = _tolerance(item)
        for lo, hi in outside:
            if case_values[lo:hi] == ref_values[lo:hi]:
                continue
            for row in range(lo, hi):
                left, right = case_values[row], ref_values[row]
                if (left == MISSING) != (right == MISSING) or (left != MISSING and abs(left - right) > tolerance):
                    spill.add(row)
    return sorted(spill)


def element_status(item, status, ref_stats, case_stats):
    """The status of an element over the whole calculated period, from the status of its compared rows.

    NEW is an element that Reference never violates. An element that Reference violates at another time and the
    case violates anew is WORSENED, so that the counts add up: the elements of Reference, without the resolved
    ones, plus the new ones are the elements of the case. The one exception is a node whose voltage the case moves
    beyond an end of the band Reference never violates: an overvoltage is NEW beside an undervoltage in Reference.
    """
    if status in (STATUS_OUT_OF_SERVICE, STATUS_DEENERGIZED):
        return status
    in_ref = ref_stats is not None and is_critical(item, ref_stats)
    in_case = case_stats is not None and is_critical(item, case_stats)
    if status == STATUS_NEW:
        return STATUS_WORSENED if in_ref and not violates_new_edge(item, ref_stats, case_stats) else STATUS_NEW
    if in_ref and not in_case:
        return STATUS_RESOLVED
    if in_ref and in_case and status == STATUS_RESOLVED:
        return STATUS_IMPROVED
    if in_ref and in_case and status in (STATUS_OK, None):
        return STATUS_PREEXISTING
    return status


def _violates_at(item, values, rows, labels):
    """True when `values` are beyond the limit at one of `rows`."""
    stats = row_statistics(values, labels, sorted(rows)) if values is not None and rows else None
    return stats is not None and is_critical(item, stats)


def reconcile_statuses(result, reference):
    """Give every compared record its status over the whole period; its episodes follow it.

    An element is not called resolved when REF violates it at a time step at which the case has no usable result,
    nor within limits when the case violates it where REF has none: it is not comparable there.
    """
    case_unusable, ref_unusable = unusable_rows(result), unusable_rows(reference)
    labels = result['labels']
    for category, records in result['comparison'].items():
        ref_stats = {item['key']: stats for item, stats in reference['by_category'].get(category, ())}
        case_stats = {item['key']: stats for item, stats in result['by_category'].get(category, ())}
        for record in records:
            item = record['item']
            key = category, item['key']
            status = element_status(item, record['status'], ref_stats.get(item['key']), case_stats.get(item['key']))
            ref_item, case_item = reference['item_by_key'].get(key), result['item_by_key'].get(key)
            if status == STATUS_RESOLVED and ref_item and _violates_at(item, ref_item['values'], case_unusable, labels):
                status = STATUS_NOT_COMPARABLE
            elif status in (STATUS_OK, None) and case_item and _violates_at(
                    item, case_item['values'], ref_unusable, labels):
                status = STATUS_NOT_COMPARABLE
            record['status'] = status
            if status == STATUS_WORSENED:
                for episode in record['episodes']:
                    if episode['status'] == STATUS_NEW:
                        episode['status'] = STATUS_WORSENED


def compare_case(result, reference, windows, out_of_service_keys=()):
    """Compare a case with its reference at identical instants and judge it.

    `windows` are the effective (start, end) epoch-second windows of the case's
    outages. `out_of_service_keys` are the elements these outages switch off, as {key: windows of its outages}; without
    windows an element counts as switched off all the time. Sets result['comparison'] and result['assessment']; a case whose
    rows cannot be put next to the reference is marked NOT EVALUATED.
    """
    hours, labels = result['hours'], result['labels']
    steps = row_steps(hours) if hours else []
    gaps = axis_gap_rows(hours or [])
    mappable = result.get('absolute') and all(start is not None or end is not None for start, end in windows)
    inside = window_rows(hours, windows) if mappable and windows else list(range(len(hours)))
    assessment = {'window_rows': len(inside), 'spill_rows': 0, 'spill_hours': 0.0, 'spill_after_end': False, 'coverage': None,
                  'mapped': bool(mappable), 'windows': merge_intervals([w for w in windows if None not in w]),
                  'reference_id': reference['id'] if reference else None}
    if mappable:
        assessment['coverage'] = window_coverage(hours, steps, windows)
    if reference is not None and not _same_time_axis(reference, result):
        result['status'] = AXIS_MISMATCH
        result['error_code'] = -4
        result['message'] = 'Time axis differs from {}; the case was not compared.'.format(reference['id'])
        result['comparison'] = {category: [] for category in VARIABLES}
        result['assessment'] = assessment
        return result
    case_items = {key: item for key, item in result['item_by_key'].items()}
    ref_items = {key: item for key, item in reference['item_by_key'].items()} if reference else {}
    missing = [item['element_name'] for item in list(case_items.values()) + list(ref_items.values()) if 'values' not in item]
    if missing:
        raise OutageAssessmentError('the time series of {} were already released; a case can only be compared right after '
                            'its extraction'.format(', '.join(missing[:3])))
    spill = _spill_rows(case_items, ref_items, inside, len(hours)) if reference is not None and mappable and windows else []
    # A step not converged by the flag, or without a flag value, in the case or in REF has no value to compare; a
    # converged step without any branch value is compared where values exist and makes the result incomplete.
    assessed = set(inside) | set(spill)
    rows = sorted(assessed - unusable_rows(result) - unusable_rows(reference))
    for (key, _), rows_of in zip(UNUSABLE_COUNTS, (nonconverged_rows, convergence_unknown_rows, unvalued_rows)):
        assessment[key] = len(assessed & (rows_of(result) | rows_of(reference)))
    assessment['spill_rows'] = len(spill)
    ends = [end / 3600.0 for _start, end in windows if end is not None]
    assessment['spill_after_end'] = bool(spill) and all(any(abs(hours[row] - end) < 1e-3 for end in ends) for row in spill)
    assessment['spill_hours'] = sum(steps[row] for row in spill)
    assessment['rows'] = len(rows)
    dark = set(result.get('counters', {}).get('dark_keys') or ())
    own_windows = out_of_service_keys if isinstance(out_of_service_keys, dict) else {}
    off_rows = {key: set(window_rows(hours, found)) for key, found in own_windows.items()} if mappable else {}
    comparison = {category: [] for category in VARIABLES}
    for (category, key) in sorted(set(case_items) | set(ref_items)):
        item = case_items.get((category, key)) or ref_items[category, key]
        case_item = case_items.get((category, key))
        if case_item is None and key not in dark:
            continue
        ref_item = ref_items.get((category, key))
        comparison[category].append(compare_element(
            item, case_item['values'] if case_item else None, ref_item['values'] if ref_item else None,
            rows, steps, labels, key in out_of_service_keys, gaps, reference is not None, off_rows.get(key)))
    caused_rows = set()
    # {row: element keys} at each time step, for what is beyond a limit during an outage state
    beyond = {'violated': {}, 'new': {}, 'worsened': {}}
    for records in comparison.values():
        for record in records:
            caused_rows.update(record.pop('caused_rows'))
            for name, found in beyond.items():
                for row in record.pop(name + '_rows'):
                    found.setdefault(row, set()).add(record['item']['key'])
    assessment['rows_beyond'] = beyond
    assessment['caused_hours'] = sum(steps[row] for row in caused_rows)
    assessment['violating_hours'] = sum(steps[row] for row in beyond['violated'])
    result['comparison'] = comparison
    result['assessment'] = assessment
    if reference is not None:
        reconcile_statuses(result, reference)
    return result


EPISODE_TYPES = {'line': 'Line', 'transformer': 'Transformer', 'voltage': 'Node'}
CRITERION_DEENERGIZED = 'de-energised'


def _episode_criterion(item, status, value):
    """'loading', 'voltage low', 'voltage high' or 'de-energised' of one finding step."""
    if item['category'] in LOADING_CATEGORIES:
        return 'loading'
    if status == STATUS_DEENERGIZED or value is None:
        return CRITERION_DEENERGIZED
    lower, _upper = voltage_limits(item)
    return 'voltage low' if value < lower else 'voltage high'


def build_episodes(item, findings, steps, gaps=()):
    """Episodes of one element from its finding steps [(row, status, value, ref value)] in row order.

    An episode is a run of directly consecutive rows with the same criterion; a row without a finding, without a
    value or outside the assessed rows ends it, and so do time steps missing from the axis after a row (`gaps`,
    axis_gap_rows): nothing is known about the network there. Peak: the highest value (loading, voltage high) or the
    lowest (voltage low) and the reference at that row; status: the most severe step status; hours: the steps' durations.
    """
    episodes, current = [], None
    for row, status, value, ref in findings:
        criterion = _episode_criterion(item, status, value)
        if current is None or current['criterion'] != criterion or row != current['end_row'] + 1 \
                or current['end_row'] in gaps:
            current = {'criterion': criterion, 'start_row': row, 'end_row': row, 'peak_row': row, 'peak': value,
                       'ref': ref, 'statuses': [], 'hours': 0.0}
            episodes.append(current)
        current['end_row'] = row
        current['hours'] += steps[row]
        current['statuses'].append(status)
        if value is not None and (current['peak'] is None or (
                value < current['peak'] if criterion == 'voltage low' else value > current['peak'])):
            current.update(peak=value, peak_row=row, ref=ref)
    for episode in episodes:
        episode['status'] = _worst_status(episode.pop('statuses'))
    return episodes


def reference_episodes(reference):
    """Episodes of REF over its whole period, status EXCEEDED; kept as reference['episodes'] = [(item, episode)].

    Called right after REF is evaluated, while its values are still there.
    """
    steps = row_steps(reference['hours']) if reference.get('hours') else []
    gaps = axis_gap_rows(reference.get('hours') or [])
    found = []
    for item in reference['item_by_key'].values():
        values = item.get('values')
        if values is None:
            continue
        measure = excess_function(item)
        findings = []
        # Without a violation at either extreme there is none at any step.
        stats = item.get('statistics')
        if stats and not measure(stats['max']) and not measure(stats['min']):
            continue
        for row, value in enumerate(values[:len(steps)]):
            if value != MISSING and measure(value) > 0:
                findings.append((row, STATUS_EXCEEDED, value, None))
        found.extend((item, episode) for episode in build_episodes(item, findings, steps, gaps))
    reference['episodes'] = found
