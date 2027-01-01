"""Texts for the log and the report about n-1 calculations."""

from __future__ import annotations

import math
import operator
import re

from ..config import N1_METHOD_FULL, N1_METHOD_NAMES
from ..values import _format_pf_time, clip_text
from ..state import RUN_CONTEXT, timed
from ..settings import setting_value
from ..pf.objects import object_description, object_name
from ..qds.period import outage_span
from ..core.sweep_values import contingencies_with_values, unrecorded_count


def n1_only_grid(plans, hours=None):
    """(start, end, step) of the n-1 study times of a run without the QDS (n-1 only); None without a known window.

    The step is the setting 'n1_step_hours'; the grid spans the windows of the planned outages of `plans`
    from local midnight of the first start to one step after the last end (outage_span). Nothing of the
    ComStatsim is read: the quasi-dynamic simulation and the n-1 time sweep are separate calculations.
    """
    step = (setting_value('n1_step_hours') if hours is None else hours) * 3600.0
    windows = [window for plan in plans for window in plan['windows'].values() if None not in window]
    span = outage_span(windows, step)
    return (span[0], span[1], step) if span is not None else None


def n1_steps_label():
    """What the n-1 study times are sampled on in this run: 'QDS steps', or 'n-1 time steps' without the QDS."""
    return RUN_CONTEXT.get('n1_steps') or 'QDS steps'


def n1_study_times(windows, grid):
    """The QDS steps that lie in at least one window [begin, end), inside the QDS period; sorted.

    A window that is not known (None) covers the whole QDS period, as for the
    n-0 assessment.
    """
    start, end, step = grid
    times = set()
    for begin, finish in windows:
        begin = start if begin is None else max(begin, start)
        finish = end + step if finish is None else finish
        index = max(0, math.ceil((begin - start) / step - 1e-9))
        moment = start + index * step
        while moment < finish and moment <= end + 1e-6:
            times.add(moment)
            index += 1
            moment = start + index * step
    return sorted(times)


def sweep_parts(found):
    """The sweeps a result consists of: one per block of study times."""
    return found.get('parts') or [found]


def recording_text(limits):
    values = [value for quantity in ('loading', 'voltage') for value in (limits.get(quantity) or ())]
    return '; recording ' + ','.join('{:g}'.format(value) for value in values) if len(values) == 3 else ''


def recording_limits_of(obj):
    """The recording limits a kept n-1 copy names in its description, {} when it names none."""
    match = re.search(r'recording ([0-9.eE+-]+),([0-9.eE+-]+),([0-9.eE+-]+)', object_description(obj))
    if not match:
        return {}
    loading, low, high = (float(value) for value in match.groups())
    return {'loading': (loading,), 'voltage': (low, high)}


def screening_limits_text(limits):
    """The limits of a screening for the description of its kept result, see screening_limits_of()."""
    return '; screening limit {:g}, absolute {:g}'.format(limits['limit'], limits['absolute'])


def reported_mark(message):
    """The error PowerFactory reported for a kept result, for its description; '' without one."""
    return '; PowerFactory error: ' + message.replace(';', ',') if message else ''


def reported_error(part):
    """The error PowerFactory reported while calculating the sweep `part`; '' without one."""
    if part.get('reported'):
        return part['reported']
    match = re.search(r'; PowerFactory error: ([^;]*)',
                      object_description(part['kept']) if part.get('kept') is not None else '')
    return match.group(1) if match else ''


# In the description of a result of the flow estimate that holds only the worst study times.
N1_WORST_TIME_MARK = '; worst study time'


def screening_limits_of(part):
    """{'limit', 'absolute'} in % the sweep `part` was screened with; None when it does not say.

    limit: the loading limit the screening worked for; absolute: the loading from which PowerFactory calculated in
    AC in any case, higher than the limit when the base case already reached that. Both 0: nothing was screened out.
    """
    if part.get('screening'):
        return part['screening']
    match = re.search(r'; screening limit ([0-9.eE+-]+), absolute ([0-9.eE+-]+)',
                      object_description(part['kept']) if part.get('kept') is not None else '')
    return {'limit': float(match.group(1)), 'absolute': float(match.group(2))} if match else None


def raised_screening_text(kind, limits, change):
    """What a screening with a raised absolute limit does not see; '' when it was not raised."""
    raised = max((found['absolute'] for found in limits if found and found['absolute'] > found['limit']), default=None)
    if raised is None:
        return ''
    return ("{}: the DC base case already reached the loading limit, so the absolute limit of the screening was raised to "
            '{:g} %. A loading below it that changes by less than {:g} against the base case was not calculated: such '
            'violations may be missing.'.format(
                kind, raised, change))


def screening_gap_text(limits, limit):
    """Why a screened result does not answer for the loading limit `limit`; '' when it does."""
    known = [found['limit'] for found in limits if found]
    if known and max(known) > limit:
        return ('the contingencies were screened for a loading limit of {:g} %, the limit is now {:g} %: violations in '
                'between may be missing. Calculate again.'.format(max(known), limit))
    if len(known) < len(limits):
        return ('the kept result of an earlier version does not say with which loading limit its contingencies were '
                'screened; if that limit was above {:g} %, violations are missing. Calculate again to be sure.'.format(limit))
    return ''


def n1_filter_of(obj):
    """The n-1 filter a kept n-1 result was calculated with, from its description; '' when it carries none."""
    match = re.search(r'(n-1 filter: .*)$', object_description(obj))
    return match.group(1) if match else ''


@timed("n-1: describe results")
def n1_data_text(kind, found, data, qds_steps=None, reference=None):
    """What a kept n-1 result holds: study times, contingencies x equipment per time, values and code 3."""
    parts = sweep_parts(found)
    kept = parts[0].get('kept')
    # Built-in set, map and count throughout: the Python inside PowerFactory runs own loops over millions of values slowly.
    first_of, second_of = operator.itemgetter(0), operator.itemgetter(1)
    per_time, length = [], 0
    for moment in sorted(data['times']):
        if length > 302:  # the joined text is clipped at 300 characters
            break
        values = data['times'][moment]
        values = list(values)
        per_time.append("{} {} x {}".format(_format_pf_time(moment), len(set(map(first_of, values))),
                                            len(set(map(second_of, values)))))
        length += len(per_time[-1]) + 2
    cells = sum(map(len, data['times'].values()))
    in_limits = sum(map(unrecorded_count, data['times'].values()))
    text = ("{} result '{}': {} study time(s) assessed ({} calculated{}); contingencies x equipment with a value per "
            "study time: {}; {} value(s), {} inside the recording limits (code 3).".format(
                kind, (object_name(kept) if kept is not None else 'read at once')
                + (' and {} more (one per window block)'.format(len(parts) - 1) if len(parts) > 1 else ''),
                len(data['times']),
                data.get('calculated_count', len(data['times'])),
                ", of {} {} in the period; the others are not calculated".format(qds_steps, n1_steps_label())
                if qds_steps else "",
                clip_text("; ".join(per_time), 300) or "none", cells, in_limits))
    failed = [(moment, key) for moment, keys in (data.get('nonconverged') or {}).items() if moment in data['times']
              for key in keys]
    if failed:
        names = sorted({data['contingencies'].get(key, key) for _moment, key in failed}, key=str.casefold)
        text += " NOT CONVERGED, not assessed: {} contingency load flow(s) of {}.".format(
            len(failed), clip_text(", ".join(names), 600))
    if reference is not None:
        # A contingency that did not converge has a row but no value; it is not a missing one.
        mine, theirs = (set().union(*map(contingencies_with_values, found['times'].values()),
                                    *(found.get('present') or {}).values()) for found in (data, reference))
        missing = sorted(reference['contingencies'].get(key, key) for key in theirs - mine)
        text += " Contingencies of n-1 missing here: {}.".format(
            clip_text(", ".join(missing), 200) + " (their equipment is switched off by the case)" if missing else "none")
    return text


def _n1_reference_text(comparison):
    """Elements with a violation in the n-1 reference (PRE_EXISTING when compared with itself)."""
    violated = sum(1 for entry in comparison['elements'].values() if 'finding' in entry)
    return '{} element(s) with a post-fault violation'.format(violated)


N1_ONLY_TEXT = "n-1 only where (n-1)' is critical"
N1_ONLY_MARK = '; n-1 only where critical'      # in the description of a kept n-1 result that is partial for that reason
N1_ONLY_DETAIL = (N1_ONLY_TEXT + ": n-1 was calculated for the contingencies and study times at which (n-1)' shows a "
                  'violation, does not converge or has no result. NEW, WORSENED, PRE_EXISTING and IMPROVED are complete; '
                  'OK, RESOLVED and the figures of n-1 on its own cover only what was calculated.')


def screening_text(method, chosen_times=False):
    """What a screened result does not contain, for the log and the report; '' for full AC. `chosen_times`: it holds
    only the worst study time of every topology."""
    if method == N1_METHOD_FULL:
        return ''
    if chosen_times:
        return ('Method {}: per topology only the study time with the highest estimated loading was calculated in AC, '
                'with every contingency; what did not converge there also at the next-highest one. The other study '
                'times have no result: nothing is known about their voltages or about how long a violation '
                'lasts.'.format(N1_METHOD_NAMES.get(method, method)))
    return ('Method {}: only contingencies the screening found near a loading limit were calculated in AC. The others '
            'have no result, their voltages are not assessed, and one that would not converge in AC is not '
            'seen.'.format(N1_METHOD_NAMES.get(method, method)))


def n1_method_of(obj):
    """The method a kept n-1 result was calculated with, from its description."""
    match = re.search(r'; method ([PE])\b', object_description(obj))
    return match.group(1) if match else N1_METHOD_FULL
