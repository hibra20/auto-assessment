"""Overall assessment of each planning case."""

from __future__ import annotations

from ..config import (
    ASSESSMENT_ATTENTION, ASSESSMENT_BOTH, ASSESSMENT_CAUSED, ASSESSMENT_CUT_OFF, ASSESSMENT_DEENERGIZED,
    ASSESSMENT_INCOMPLETE, ASSESSMENT_LOADING, ASSESSMENT_OK, ASSESSMENT_PREEXISTING, ASSESSMENT_VOLTAGE, COVERAGE_COMPLETE,
    LOADING_CATEGORIES)
from ..settings import NUMERIC_TOLERANCE, change_tolerance, loading_limit, voltage_limits
from .series import MISSING, unusable_text
from .cases import find_reference, is_critical, outage_cases, violates_new_edge
from .compare import (
    CAUSED_STATUSES, STATUS_DEENERGIZED, STATUS_EXCEEDED, STATUS_IMPROVED, STATUS_NEW, STATUS_NOT_COMPARABLE,
    STATUS_OK, STATUS_PREEXISTING, STATUS_RESOLVED, STATUS_WORSENED, paired)


def critical_steps(result):
    """{row: element keys beyond their limit at that QDS time step} (n-0), for the time criticality of H09.

    Kept on the result before its value arrays are released; only rows with a
    critical element are stored. Loading above its limit, voltage outside its
    band, each beyond the numeric tolerance; missing values are no violation.
    """
    found = {}
    for category in ('line', 'transformer', 'voltage'):
        for item, _stats in result.get('by_category', {}).get(category, ()):
            values = item.get('values')
            if values is None or not len(values):
                continue
            if category == 'voltage':
                lower, upper = voltage_limits(item)
                low, high = lower - NUMERIC_TOLERANCE, upper + NUMERIC_TOLERANCE
                if min(values) >= low and max(values) <= high:
                    continue
                rows = [row for row, value in enumerate(values) if value != MISSING and (value < low or value > high)]
            else:
                bound = loading_limit(category) + NUMERIC_TOLERANCE
                if max(values) <= bound:
                    continue
                rows = [row for row, value in enumerate(values) if value > bound]
            for row in rows:
                found.setdefault(row, set()).add(item['key'])
    return found


def _worse(item, ref, outage):
    tolerance = change_tolerance(item['category'])
    if item['category'] in LOADING_CATEGORIES:
        return outage['max'] - ref['max'] > tolerance
    lower, upper = voltage_limits(item)
    return ((outage['min'] < lower and outage['min'] < ref['min'] - tolerance)
            or (outage['max'] > upper and outage['max'] > ref['max'] + tolerance))


def _better(item, ref, outage):
    tolerance = change_tolerance(item['category'])
    if item['category'] in LOADING_CATEGORIES:
        return ref['max'] - outage['max'] > tolerance
    lower, upper = voltage_limits(item)
    return max(lower - outage['min'], outage['max'] - upper) < max(lower - ref['min'], ref['max'] - upper) - tolerance


def limit_status(record):
    """What the planning case did to this element's limit.

    A time-aligned record carries its status; whole-period records (appendix
    tables) are judged from their extremes.
    """
    if record.get('status') is not None:
        return record['status']
    item, ref, outage = record['item'], record['ref'], record['outage']
    in_ref = is_critical(item, ref)
    in_outage = is_critical(item, outage)
    if ref is None or outage is None:
        return STATUS_EXCEEDED if in_ref or in_outage else STATUS_OK
    if in_outage and (not in_ref or violates_new_edge(item, ref, outage)):
        return STATUS_NEW
    if in_outage:
        if _worse(item, ref, outage):
            return STATUS_WORSENED
        return STATUS_IMPROVED if _better(item, ref, outage) else STATUS_PREEXISTING
    return STATUS_RESOLVED if in_ref else STATUS_OK


def highlight(status):
    """1 marks a violation caused or worsened by the case, 2 one already in REF."""
    return 1 if status in CAUSED_STATUSES else 2 if status in (
        STATUS_PREEXISTING, STATUS_IMPROVED, STATUS_NOT_COMPARABLE) else 0


def _by_name(record):
    return record['item']['element_name'].casefold()


def _loading_delta(record):
    """Coincident delta of a time-aligned record, else the difference of the maxima."""
    if 'coincident_delta' in record:
        return record['coincident_delta']
    if record['ref'] is None or record['outage'] is None:
        return None
    return record['outage']['max'] - record['ref']['max']


def _maxima_difference(record):
    if record.get('maxima_difference') is not None:
        return record['maxima_difference']
    if record['ref'] is None or record['outage'] is None:
        return None
    return record['outage']['max'] - record['ref']['max']


def verdict_violation(verdict):
    """Row colour of the verdict of a case in every table: 1 red, 2 yellow, 0 neutral.

    A case that was to be assessed and was not is never neutral.
    """
    return 1 if verdict in ASSESSMENT_CAUSED else 2 if verdict in ASSESSMENT_ATTENTION else 0


def assess_case(results, case):
    """Judge one planning case by what it changes against Reference at the same time steps."""
    loading = [record for category in LOADING_CATEGORIES for record in paired(results, category, case, True)]
    voltage = paired(results, 'voltage', case, True)
    in_outage = [record for record in loading if record['outage'] is not None]
    nodes = [record for record in voltage if record['outage'] is not None]
    assessment = case.get('assessment') or {}
    if not in_outage and not nodes and not any(
            record['status'] == STATUS_DEENERGIZED for record in loading + voltage):
        return None
    if case.get('comparison') is not None and not assessment.get('rows'):
        return None
    loading_statuses = [limit_status(record) for record in loading]
    voltage_statuses = [limit_status(record) for record in voltage]
    # beyond a limit, and nothing says whether the outages did that
    open_loading, open_voltage = (
        sum(1 for record, status in zip(records, statuses)
            if status == STATUS_NOT_COMPARABLE and is_critical(record['item'], record['outage']))
        for records, statuses in ((loading, loading_statuses), (voltage, voltage_statuses)))
    over = any(status in CAUSED_STATUSES for status in loading_statuses)
    band = any(status in CAUSED_STATUSES for status in voltage_statuses)
    dark, cut_off = voltage_statuses.count(STATUS_DEENERGIZED), loading_statuses.count(STATUS_DEENERGIZED)
    coverage = assessment.get('coverage')
    if over and band:
        verdict = ASSESSMENT_BOTH
    elif over:
        verdict = ASSESSMENT_LOADING
    elif band:
        verdict = ASSESSMENT_VOLTAGE
    elif dark:
        verdict = ASSESSMENT_DEENERGIZED
    elif cut_off:
        verdict = ASSESSMENT_CUT_OFF
    elif (coverage is not None and coverage < COVERAGE_COMPLETE) or unusable_text(assessment) or open_loading or open_voltage:
        # Nothing found, but part of the outage time has no result rows or no usable
        # load flow, or a violation cannot be compared: that is no evidence of a secure state.
        verdict = ASSESSMENT_INCOMPLETE
    elif STATUS_PREEXISTING in loading_statuses + voltage_statuses or STATUS_IMPROVED in loading_statuses + voltage_statuses:
        verdict = ASSESSMENT_PREEXISTING
    else:
        verdict = ASSESSMENT_OK
    # Name the element the case pushes over the limit, not one that was
    # already overloaded in REF; fall back to the most loaded element.
    caused = [record for record, status in zip(loading, loading_statuses)
              if status in CAUSED_STATUSES and record['outage'] is not None]
    worst = max(caused or in_outage, key=lambda record: record['outage']['max'], default=None)
    low = min(nodes, key=lambda record: record['outage']['min'], default=None)
    high = max(nodes, key=lambda record: record['outage']['max'], default=None)
    rising = max((record for record in in_outage if _loading_delta(record) is not None), key=_loading_delta, default=None)
    return {
        'assessment': verdict,
        'violation': verdict_violation(verdict),
        'max_loading': worst['outage']['max'] if worst else None,
        'max_loading_element': worst['item']['element_name'] if worst else '',
        'max_loading_location': worst['item'].get('location') or '-' if worst else '',
        'max_loading_time': worst['outage']['time_max'] if worst else '',
        # The reference at the time of the case maximum, and its own maximum, which may lie at another time.
        'reference_coincident_loading': worst['case_peak'][2] if worst and worst.get('case_peak') else None,
        'reference_max_loading': worst['ref']['max'] if worst and worst['ref'] else None,
        'reference_max_time': worst['ref']['time_max'] if worst and worst['ref'] else '',
        'delta': _loading_delta(rising) if rising else None,
        'delta_time': rising.get('coincident_time', '') if rising else '',
        'maxima_difference': _maxima_difference(rising) if rising else None,
        'delta_element': rising['item']['element_name'] if rising else '',
        'min_voltage': low['outage']['min'] if low else None,
        'max_voltage': high['outage']['max'] if high else None,
        'loading_statuses': loading_statuses,
        'voltage_statuses': voltage_statuses,
        'loading_not_comparable': open_loading,
        'voltage_not_comparable': open_voltage,
        'deenergized': dark,
        'cut_off': cut_off,
        'caused_hours': assessment.get('caused_hours'),
        'coverage': coverage,
        'unusable': unusable_text(assessment),
        'spill_hours': assessment.get('spill_hours') or 0.0,
        'spill_after_end': bool(assessment.get('spill_after_end')),
        'mapped': assessment.get('mapped', True),
        'both_cases': find_reference(results) is not None,
    }


def judge_cases(results):
    """Store the verdict of every calculated case once, so log, case table and summary agree."""
    for case in outage_cases(results):
        case['judged'] = assess_case(results, case)
    return results


def judged(results, case):
    """The stored verdict of a case, or a fresh one where none is stored."""
    return case['judged'] if 'judged' in case else assess_case(results, case)
