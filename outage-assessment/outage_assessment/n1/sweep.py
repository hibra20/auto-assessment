"""Running the contingency analysis over the study times."""

from __future__ import annotations

import math
import time

from .. import state as run_state
from ..config import N1_METHOD_FULL, N1_METHOD_P
from ..values import _format_pf_time, clip_text, finite_number, times_text
from ..state import timed
from ..runtime.errors import OutageAssessmentError, REFUSED_HINT, _friendly_exception
from ..settings import current_setting
from ..pf.objects import (
    _contents, _format_setting_value, _read_setting, class_name, element_in_scope, object_key,
    object_name, safe_attr)
from ..pf import messages as pf_messages
from ..pf.columns import _status_pair
from ..pf.restore import StateGuard, StateRestoreError
from ..core.classification import n1_limit
from ..qds.period import step_setting
from ..qds.outages import _isolate_outages, applied_text
from .results import (
    N1_IGNORE_ATTRIBUTE, N1_NO_VALUE, N1_PERIOD_ATTRIBUTE, N1_PERIOD_MODE, N1_PLANNED_OPTION, N1_RESULT_ATTRIBUTE,
    N1_TIMES_ATTRIBUTE, _read_n1_sub, _recording_limits, read_n1_results)
from .contingencies import N1_PARALLEL_SWEEP_OPTION, n1_filter_text
from .describe import n1_steps_label, recording_text, reported_mark, screening_limits_text, sweep_parts

N1_SWEEP_ATTRIBUTES = ('iEnableTS', 'calcPeriod', 'startTime', 'endTime', 'stepSize', 'stepUnit', 'stepNumber',
                       N1_TIMES_ATTRIBUTE, N1_IGNORE_ATTRIBUTE, N1_PLANNED_OPTION)


def sweep_settings_text(command):
    """The time-sweep settings of the contingency analysis as PowerFactory holds them now."""
    parts = []
    for attribute in N1_SWEEP_ATTRIBUTES:
        found, value = _read_setting(command, attribute)
        if not found:
            parts.append(attribute + " unreadable")
        elif attribute in ('startTime', 'endTime'):
            parts.append("{} = {}".format(attribute, _format_pf_time(value)))
        elif attribute == N1_TIMES_ATTRIBUTE and isinstance(value, (list, tuple)):
            parts.append("{} = {}".format(attribute, times_text(value)))
        else:
            parts.append("{} = {}".format(attribute, clip_text(_format_setting_value(value), 80)))
    return "; ".join(parts)


# Outage windows closer together than this are swept in one run: calculating a few steps between them is
# cheaper than starting the contingency analysis again.
N1_BRIDGED_STEPS = 4

# A contingency that does not converge is calculated once more with these settings of the contingency analysis: the
# standard method, and every contingency started like a load flow of its own instead of from the base case. Measured:
# outages the load flow solves fail with the default settings and converge with these.
N1_RETRY_SETTINGS = (('forceStd', 1), ('iopt_init', 0))
N1_RETRY_SUFFIX = 'R'  # kept result of a repetition: <name>R, further blocks <name>R_2, ...


def sweep_blocks(times, step):
    """The study times split where more than N1_BRIDGED_STEPS steps lie between two of them; one sweep per block."""
    ordered = sorted(times)
    blocks = [ordered[:1]]
    for moment in ordered[1:]:
        if round((moment - blocks[-1][-1]) / step) - 1 > N1_BRIDGED_STEPS:
            blocks.append([])
        blocks[-1].append(moment)
    return blocks


@timed("n-1: plan the runs")
def run_n1_blocks(command, times, step, active_keys, records, excluded, label, keep=None, notify=None,
                  method=N1_METHOD_FULL, selection=None, chosen_by='the screening selected', retry=False, absolute=None,
                  single=False, first=1):
    """run_n1_sweep for every block of `times`, so that nothing is calculated between windows far apart.

    One block gives the result of its sweep. Several give {'parts': [...]}, kept
    as <name>, <name>_2, <name>_3, ... `notify` is told before and after every
    run, because PowerFactory reports nothing while a sweep is calculating. `absolute` is the raised absolute limit
    PowerFactory's screening starts with (screening_start); a block starts with the one the block before needed, and
    lowers it when its own base case does not need it.
    With `single` every study time is a block of its own. `first` is the number of the first block in the kept names,
    for blocks added to a result that has some already.
    """
    blocks = [[moment] for moment in sorted(times)] if single else sweep_blocks(times, step)
    if selection is not None:
        blocks = [block[start:start + N1_SCREEN_CHUNK] for block in blocks
                  for start in range(0, len(block), N1_SCREEN_CHUNK)]
    contingencies = sum(1 for outage in _contents(command, '*.ComOutage') if safe_attr(outage, 'outserv', 0) in (0, False)
                        and outage not in excluded)
    parts = []
    for number, block in enumerate(blocks, 1):
        name = label if len(blocks) == 1 else '{} (block {} of {})'.format(label, number, len(blocks))
        held = first + number - 1
        named = keep if held == 1 else keep and (keep[0], '{}_{}'.format(keep[1], held), keep[2])
        steps = len(sweep_period(block, step))
        total = contingencies
        if selection is not None:
            wanted = set().union(*(selection.get(moment, ()) for moment in block))
            total = max(1, len(wanted))
        native = method == N1_METHOD_P and selection is None
        if notify:
            notify('Calculating {}: {} study time(s) x {} contingencies = {}{} load flows. PowerFactory reports nothing '
                   'until this run ends.'.format(name, steps, total, 'up to ' if native else '', steps * total))
        unselected = []
        if selection is not None:
            wanted = set().union(*(selection.get(moment, ()) for moment in block))
            defined = [outage for outage in _contents(command, '*.ComOutage') if outage not in excluded
                       and safe_attr(outage, 'outserv', 0) in (0, False)]
            # A sweep needs one contingency; without a selected one the first stands for the block.
            chosen = [outage for outage in defined if object_key(outage) in wanted] or defined[:1]
            unselected = [outage for outage in defined if outage not in chosen]
            if notify:
                if any(object_key(outage) in wanted for outage in chosen):
                    notify('{}: {} {} of {} contingencies.'.format(name, chosen_by, len(chosen), len(defined)))
                else:
                    notify('{}: {} no contingency; one stands for the block.'.format(name, chosen_by))
            contingencies = len(chosen)
        started = time.monotonic()
        parts.append(run_n1_sweep(command, block, step, active_keys, records, list(excluded) + unselected, name, named,
                                  retry, native, absolute))
        absolute = screening_start(parts[-1]) or absolute
        if notify:
            for note in parts[-1]['notes']:
                notify(note)
            notify('Finished {} in {:.0f} s.'.format(name, time.monotonic() - started))
    if len(parts) == 1:
        return parts[0]
    return {'parts': parts, 'window_times': list(times), 'applied': parts[0]['applied'],
            'settings': parts[0]['settings'],
            'calculated_times': [moment for part in parts for moment in part['calculated_times']]}


def screening_start(found):
    """The absolute limit the screening of `found` had to be raised to, None when it was not.

    The (n-1)' screening of a case starts with the one of its n-1: its base case is loaded much the same, and a screening
    that fails takes almost as long as one that succeeds. What the base case there does not need is taken back
    (run_n1_sweep). It never comes from another case, whose
    planned outages may load the base case far more.
    """
    raised = [part['screening']['absolute'] for part in sweep_parts(found)
              if part.get('screening') and part['screening']['absolute'] > part['screening']['limit']]
    return max(raised, default=None)


def _sweep_rows(found):
    """({study time: contingencies with a row}, {study time: not converged ones}) of a sweep; rows and flags only."""
    present, failed = {}, {}

    def add(target, more):
        for moment, keys in more.items():   # a study time can lie in two parts, each with other contingencies
            target[moment] = set(target[moment]) | set(keys) if moment in target else keys
    for part in sweep_parts(found):
        if 'times' in part:
            add(present, part.get('present') or {})
            add(failed, part.get('nonconverged') or {})
            continue
        if 'rows' not in part:
            part['rows'] = _result_rows(part.get('kept'))
        add(present, part['rows'][0])
        add(failed, part['rows'][1])
    return present, failed


@timed("n-1: look for non-convergence")
def _result_rows(result):
    """({study time: contingencies with a row}, {study time: not converged ones}, study times without a result)."""
    meta = {name: {} for name in ('elements', 'contingencies', 'categories', 'nominal_kv', 'grids')}
    rows, layouts = {}, {}
    for sub in _contents(result, '*.ElmRes') if result is not None else []:
        if class_name(sub) == 'ElmRes':
            rows[finite_number(safe_attr(sub, 'cnttime'))] = _read_n1_sub(sub, {}, element_in_scope, meta, layouts)[0]
    return rows, meta.get('nonconverged') or {}, sorted(meta.get('uncalculated') or ())



def _at_time(by_time, moment):
    if moment in by_time:
        return by_time[moment]
    return next((keys for other, keys in by_time.items() if abs(moment - other) <= 1.0), set())


@timed("n-1: look for non-convergence")
def nonconverged_cases(found):
    """{study time inside the windows: keys of the contingencies without convergence} of a sweep; flags only."""
    failed = _sweep_rows(found)[1]
    wanted = {}
    for moment in found['window_times']:
        keys = _at_time(failed, moment)
        if keys:
            wanted[moment] = set(keys)
    return wanted


def still_failed(found):
    """nonconverged_cases() without the contingencies the repetition solved."""
    failed = nonconverged_cases(found)
    if found.get('retry'):
        present, again = _sweep_rows(found['retry'])
        failed = {moment: keys - (_at_time(present, moment) - _at_time(again, moment))
                  for moment, keys in failed.items()}
    return {moment: keys for moment, keys in failed.items() if keys}


def joined_sweeps(found, more):
    """`found` with the further study times or contingencies of `more`; study times of its window stay the same."""
    joined = {name: found[name] for name in ('window_times', 'applied', 'settings') if name in found}
    joined['parts'] = sweep_parts(found) + sweep_parts(more)
    joined['calculated_times'] = sorted(set(found.get('calculated_times') or ()) | set(more.get('calculated_times') or ()))
    retries = [item['retry'] for item in (found, more) if item.get('retry')]
    if retries:
        joined['retry'] = retries[0] if len(retries) == 1 else joined_sweeps(*retries)
        if len(retries) == 2:       # the repetition is checked against the study times of both
            joined['retry']['window_times'] = sorted(set(retries[0]['window_times']) | set(retries[1]['window_times']))
    for name in ('chosen_times',):
        if name in found:
            joined[name] = found[name]
    return joined


def retry_nonconverged(command, found, step, active_keys, records, excluded, label, keep=None, notify=None,
                       method=N1_METHOD_FULL, first=1):
    """`found` with 'retry': its contingencies without convergence calculated once more with N1_RETRY_SETTINGS.

    A repetition that cannot be calculated is reported and leaves `found` as it is; the contingencies then stay
    not converged.
    """
    try:
        failed = nonconverged_cases(found)
        if not failed:
            return found
        named = keep and (keep[0], keep[1] + N1_RETRY_SUFFIX, keep[2])
        if notify:
            notify('{}: {} load flow(s) did not converge; they are repeated with other start values.'.format(
                label, sum(len(keys) for keys in failed.values())))
        again = run_n1_blocks(command, sorted(failed), step, active_keys, records, excluded, 'the repetition of ' + label,
                              named, notify, method, failed, 'repeating', True, first=first)
    except StateRestoreError:
        raise
    except OutageAssessmentError as exc:
        if notify:
            notify('WARNING: the repetition of {} failed, the contingencies stay not converged: {}'.format(label, exc))
        return found
    return dict(found, retry=again)


def _all_parts(found):
    """The sweeps of a result together with those added for a screening."""
    return sweep_parts(found) + (sweep_parts(found['added']) if found.get('added') else [])


def retry_text(kind, data):
    """Which values of a result come from the repetition; '' when none does."""
    retried = [(moment, key) for moment, keys in (data.get('retried') or {}).items() for key in keys]
    if not retried:
        return ''
    names = sorted({data['contingencies'].get(key, key) for _moment, key in retried}, key=str.casefold)
    return ('{}: {} contingency load flow(s) did not converge with the default settings and were calculated with other '
            'start values ({}): {}.'.format(kind, len(retried), ', '.join(
                '{} = {}'.format(*setting) for setting in N1_RETRY_SETTINGS), clip_text(', '.join(names), 600)))


def sweep_period(times, step):
    """Every QDS step from the first to the last study time: what one sweep over a period calculates.

    A block bridges short gaps between windows; those steps are calculated but not assessed.
    """
    first, last = min(times), max(times)
    return [first + index * step for index in range(int(round((last - first) / step)) + 1)]


@timed("n-1: check study times")
def calculated_times(command):
    """The study times of the sub-results the last sweep wrote (cnttime), without loading them."""
    result = safe_attr(command, N1_RESULT_ATTRIBUTE)
    return sorted(moment for moment in (finite_number(safe_attr(sub, 'cnttime'))
                                        for sub in _contents(result, '*.ElmRes') if class_name(sub) == 'ElmRes')
                  if moment is not None) if result is not None else []


def _missing_times(wanted, found, tolerance=1.0):
    known = set(found)
    return [moment for moment in wanted if moment not in known and not any(
        abs(moment - other) <= tolerance for other in found)]


def _write_sweep_period(guard, command, times, step, label):
    """The time sweep from the first to the last of `times`, written through `guard`; returns its study times."""
    period = sweep_period(times, step)
    size, unit = step_setting(step)
    bounds = [('startTime', int(round(period[0]))), ('endTime', int(round(period[-1] + step)))]
    if bounds[0][1] > (finite_number(safe_attr(command, 'endTime')) or 0):
        bounds.reverse()
    for attribute, value in [(N1_PERIOD_ATTRIBUTE, N1_PERIOD_MODE), ('stepUnit', unit), ('stepSize', size)] + bounds:
        if not guard.set(command, attribute, value, "time sweep [{}] of the contingency analysis".format(attribute)):
            found, current = _read_setting(command, attribute)
            raise OutageAssessmentError(
                "The time sweep of the contingency analysis could not be set for {}: [{}] did not take the "
                "value.".format(label, attribute),
                details=["Wanted: {} = {}".format(attribute, _format_pf_time(value) if attribute.endswith('Time')
                                                  else value),
                         "Read back: {}".format(_format_setting_value(current) if found else 'unreadable'),
                         "Time-sweep settings now: " + sweep_settings_text(command)])
    if _read_setting(command, 'stepNumber')[0]:
        # Derived by PowerFactory in some versions; written where it is not, so both agree on the period.
        guard.set(command, 'stepNumber', len(period), "time sweep [stepNumber] of the contingency analysis")
    return period


@timed("n-1: settings of each run")
def run_n1_sweep(command, times, step, active_keys, records, excluded, label, keep=None, retry=False, native=False,
                 absolute=None):
    """Phase 1: one contingency analysis over the period of `times` with exactly `active_keys` applied.

    `times` are the QDS steps inside the outage windows, `step` the QDS step in
    seconds. Written temporarily and restored verified (StateGuard): the time
    sweep as a period (calcPeriod, step, startTime, endTime, stepNumber),
    isPlannedOutages (0 without any active outage, else 1),
    the 'Ignored' flag of every planned outage, and 'Not analysed' of the
    contingencies outside the contingency grids, and with `retry` the
    N1_RETRY_SETTINGS. With `keep` = (study case,
    name, mark) the result object is kept as a copy for phase 2; without it,
    or when the copy fails, the results are read at once, before restoring.
    With `native` PowerFactory screens (_set_screening) and only its critical
    contingencies have a row; its absolute limit is `absolute` where that is above the loading limit, and 'screening'
    holds the limits used. A screening it refuses is calculated in full AC.
    A failed calculation raises OutageAssessmentError. 'notes' are lines for
    the log.

    PowerFactory can fail at single study times and return no error code. Errors in its output window and study times
    without a result count as a failure too: a screening is then repeated like after an error code, and what remains
    is named under 'reported' (messages) and in the notes.
    """
    with StateGuard() as guard:
        if not guard.set(command, N1_PLANNED_OPTION, 1 if active_keys else 0,
                         "'Planned outages' option of the contingency analysis"):
            raise OutageAssessmentError("The 'Planned outages' option [{}] of the contingency analysis could not be set for "
                                "{}.".format(N1_PLANNED_OPTION, label))
        if active_keys:
            _isolate_outages(guard, active_keys, records, label)
        for outage in excluded:
            if not guard.set(outage, 'outserv', 1, "'Not analysed' flag of contingency '{}'".format(object_name(outage))):
                raise OutageAssessmentError("Contingency '{}' could not be set to 'Not analysed' for the contingency grid "
                                    "selection.".format(object_name(outage)))
        notes = []

        def full_ac():
            if not guard.set(command, N1_METHOD_ATTRIBUTE, N1_AC, 'load flow method of the contingency analysis'):
                raise OutageAssessmentError("The contingency analysis for {} could not be set to AC.".format(label))

        screening = {'limit': _screening_limit(), 'absolute': max(_screening_limit(), absolute or 0.0)} if native else None
        if native:
            refused = _set_screening(guard, command, screening)
            if refused:
                native, screening = False, NOTHING_SCREENED
                notes.append('WARNING: the screening of {} failed ([{}] could not be set), this run is calculated in '
                             'full AC.'.format(label, refused))
                full_ac()
        elif _read_setting(command, N1_METHOD_ATTRIBUTE)[0]:
            full_ac()       # a kept analysis may have been switched to DC by hand
        else:
            notes.append('WARNING: the load flow method [{}] of the contingency analysis is not readable; {} is calculated '
                         'with the one set there.'.format(N1_METHOD_ATTRIBUTE, label))
        for attribute, value in (N1_RETRY_SETTINGS if retry else ()):
            if not guard.set(command, attribute, value, "[{}] of the contingency analysis".format(attribute)):
                raise OutageAssessmentError("The contingency analysis did not take [{}] = {} for {}.".format(
                    attribute, value, label))
        parallel = bool(current_setting('n1_parallel_sweep'))
        taken = _read_setting(command, N1_PARALLEL_SWEEP_OPTION)[0] and guard.set(
            command, N1_PARALLEL_SWEEP_OPTION, int(parallel), 'parallel time sweep of the contingency analysis')
        if parallel and not taken:
            notes.append('WARNING: parallel computation of the time sweep [{}] could not be switched on; {} is '
                         'calculated without it.'.format(N1_PARALLEL_SWEEP_OPTION, label))
        period = _write_sweep_period(guard, command, times, step, label)
        applied = applied_text(command, records, N1_PLANNED_OPTION)
        settings = sweep_settings_text(command)
        reported, rows = [], None

        def execute():
            nonlocal reported, rows
            before = pf_messages.errors()
            started = time.monotonic()
            try:
                returned = command.Execute()
            except Exception as exc:
                raise OutageAssessmentError("The contingency analysis for {} stopped: {}. {}".format(
                    label, _friendly_exception(exc), REFUSED_HINT.split(' The result object')[0])) from None
            finally:
                run_state.RUN_STATS.add("n-1 contingency analysis (PowerFactory)", time.monotonic() - started)
            reported = pf_messages.errors_since(before)
            # The rows of a repetition are not needed: what it did not solve stays not converged.
            rows = _result_rows(safe_attr(command, N1_RESULT_ATTRIBUTE)) if finite_number(returned) == 0 and not retry \
                else None
            return returned

        def lost_times():
            return [moment for moment in times if rows and any(abs(moment - other) <= 1.0 for other in rows[2])]

        def screening_problem():
            """Why the screening does not count as calculated; '' when it does."""
            if finite_number(code) != 0:
                return 'error code {}'.format(code)
            if reported:
                return 'PowerFactory reported: {}'.format(_joined_messages(reported))
            if lost_times():
                return 'no result at {} of {} study time(s)'.format(len(lost_times()), len(times))
            if not any(rows[0].values()) and pf_messages.errors() is None:
                # Nothing critical, or nothing calculated? Without the output window only the DC base case tells.
                base, absolute = _screen_base_loading(command), finite_number(safe_attr(command, N1_SCREEN_ABSOLUTE))
                if base is None or absolute is None or base >= absolute:
                    return 'no contingency has a result'
            return ''

        code = execute()
        if native and screening['absolute'] > screening['limit'] and not screening_problem():
            # The raised limit comes from another block or from n-1. Where this base case needs less, it would hide
            # violations for nothing: one more run with what it does need.
            needed = _absolute_needed(_screen_base_loading(command), screening['limit'])
            if needed < screening['absolute'] and guard.set(
                    command, N1_SCREEN_ABSOLUTE, needed, 'absolute limit of the screening'):
                screening['absolute'] = needed
                code = execute()
        # The screening fails while the DC base case already reaches its absolute limit.
        for _attempt in range(N1_SCREEN_RAISES):
            if not native or not screening_problem():
                break
            base = _screen_base_loading(command)
            current = finite_number(safe_attr(command, N1_SCREEN_ABSOLUTE))
            if base is None or current is None or base < current:
                break
            raised = _absolute_needed(base, current)
            if not guard.set(command, N1_SCREEN_ABSOLUTE, raised, 'absolute limit of the screening'):
                break
            screening['absolute'] = raised
            notes.append('DC screening: the DC base case already reaches {:.1f} %, so every loading from {:.0f} % on is '
                         'calculated in AC (the PowerFactory error above is expected); below that only one that also '
                         'changes by {:g} against the base case.'.format(base, raised, N1_SCREEN_STEP))
            code = execute()
        if native and screening_problem():
            notes.append('WARNING: the screening of {} failed ({}), this run is calculated in full AC.'.format(
                label, screening_problem()))
            full_ac()
            screening = NOTHING_SCREENED
            code = execute()
        run_state.RUN_STATS.count("n1_sweeps")
        if finite_number(code) != 0:
            raise OutageAssessmentError("The contingency analysis for {} ended with error code {}.".format(label, code),
                                details=["PowerFactory reported: " + message for message in reported]
                                + ["Settings before the run: " + settings, applied],
                                hint="Read the PowerFactory messages of the contingency analysis just above.")
        calculated = calculated_times(command)
        missing = _missing_times(times, calculated)
        if missing:
            raise OutageAssessmentError(
                "The contingency analysis for {} did not calculate {} of the {} study times inside the outage windows, "
                "so its results cannot be placed in the windows.".format(label, len(missing), len(times)),
                details=["Wanted ({} inside the outage windows): ".format(n1_steps_label()) + times_text(times),
                         "Missing: " + times_text(missing),
                         "Written period: {} to {} (exclusive), {} step(s)".format(
                             _format_pf_time(period[0]), _format_pf_time(period[-1] + step), len(period)),
                         "Calculated by PowerFactory (cnttime of the sub-results): " + times_text(calculated),
                         "Time-sweep settings read back before the run: " + settings,
                         "Time-sweep settings now: " + sweep_settings_text(command)],
                hint="Compare the lists: the time sweep of '{}' follows another time definition than calcPeriod {} "
                     "(startTime to endTime). Send this report.".format(object_name(command), N1_PERIOD_MODE))
        if reported:
            notes.append('WARNING: PowerFactory returned no error code for {}, but reported: {}. Results of single study '
                         'times can be missing.'.format(label, _joined_messages(reported)))
        if lost_times():
            notes.append('WARNING: PowerFactory calculated nothing for {} at {} of {} study time(s): {}.'.format(
                label, len(lost_times()), len(times), times_text(lost_times())))
        limits = _recording_limits(command)
        kept = None
        if keep is not None:
            study_case, name, mark = keep
            kept = keep_copy(study_case, safe_attr(command, N1_RESULT_ATTRIBUTE), name,
                             mark + reported_mark(_joined_messages(reported)) + _limits_text(limits, screening) + '; ' + n1_filter_text())
        if kept is not None:
            found = {'kept': kept, 'recording_limits': limits}
            if rows is not None:
                found['rows'] = rows
        else:
            with run_state.RUN_STATS.measure("read n-1 results"):
                found = read_n1_results(command)
    if screening:
        found['screening'] = screening
    if reported:
        found['reported'] = _joined_messages(reported)
    return dict(found, written_times=period, window_times=list(times), applied=applied, settings=settings,
                calculated_times=calculated, notes=notes)


def _joined_messages(messages):
    """Each different message once, as one text."""
    return clip_text(' / '.join(dict.fromkeys(messages)), 300)


def _limits_text(recording, screening):
    """The limits a kept result was calculated with, for its description."""
    return recording_text(recording) + (screening_limits_text(screening) if screening else '')


@timed("n-1: keep results")
def keep_copy(study_case, obj, name, mark):
    """A copy of `obj` named `name` in the study case, kept after the run; None when PowerFactory refuses it."""
    if obj is None:
        return None
    with StateGuard() as guard:
        try:
            copy = guard.copy(study_case, obj, "copy of the n-1/(n-1)' result object")
        except Exception:
            copy = None
        if copy is None:
            return None
        try:
            copy.loc_name = name
        except Exception:
            pass
        if object_name(copy) != name:
            return None
        guard.keep()
    try:
        copy.desc = [mark]
    except Exception:
        pass
    return copy


N1_METHOD_ATTRIBUTE, N1_AC, N1_SCREENING = 'iopt_Linear', 0, 3
N1_SCREEN_SHARE_P = 0.8      # P: maxLoad as a share of the loading limit
N1_SCREEN_STEP = 5.0         # P: stepLoad, the change against the base case
N1_SCREEN_ABSOLUTE = 'maxLoadAbs'
N1_SCREEN_RAISES = 3         # the absolute limit of one run is raised at most this often, then full AC
N1_ADDED_SUFFIX = 'A'        # kept runs of what only the other side picked: <name>A, <name>A_2, ...
# A sweep calculates the union of its hours, so long windows are cut into pieces of this many study times.
N1_SCREEN_CHUNK = 24


def _loading_limit_of(category):
    """The loading limit in % of the n-1 comparison for 'line' or 'transformer'."""
    return n1_limit('loading', category)['max']


# The limits of a sweep whose screening could not be used: every contingency was calculated.
NOTHING_SCREENED = {'limit': 0.0, 'absolute': 0.0}


def _screening_limit():
    """The loading in % a screening works for: the lowest limit of the n-1 comparison."""
    return min(_loading_limit_of(category) for category in ('line', 'transformer'))


def _set_screening(guard, command, screening):
    """PowerFactory's screening on `command` with the limits `screening`; the attribute that could not be set, else None."""
    limit = screening['limit']
    wanted = ((N1_METHOD_ATTRIBUTE, N1_SCREENING), ('screeningMeth', 0), ('maxLoad', N1_SCREEN_SHARE_P * limit),
              ('stepLoad', N1_SCREEN_STEP), (N1_SCREEN_ABSOLUTE, screening['absolute']))
    for attribute, value in wanted:
        if not guard.set(command, attribute, value, "screening [{}] of the contingency analysis".format(attribute)):
            return attribute
    return None


def _absolute_needed(base, limit):
    """The absolute limit a screening needs for a DC base case loaded up to `base` %: `limit` where the base case stays
    below it, infinity when the base case is not known."""
    return math.inf if base is None else limit if base < limit else float(math.ceil(base) + 1)


def _screen_base_loading(command):
    """The highest loading of the DC base case of a screening in % (row 0 of p_rescntDC), None without one."""
    result = safe_attr(command, 'p_rescntDC')
    highest = None
    for sub in _contents(result, '*.ElmRes') if result is not None else []:
        try:
            sub.Load()
            if not int(sub.GetNumberOfRows()):
                continue
            for column in range(int(sub.GetNumberOfColumns())):
                if str(sub.GetVariable(column)) != 'c:loading':
                    continue
                code, value = _status_pair(sub.GetValue(0, column))
                value = finite_number(value) if code == 0 else None
                if value is not None and value < N1_NO_VALUE and (highest is None or value > highest):
                    highest = value
        finally:
            sub.Release()
    return highest
