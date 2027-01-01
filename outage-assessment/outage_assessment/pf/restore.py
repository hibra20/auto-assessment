"""Putting PowerFactory back into its state before the run."""

from __future__ import annotations

import time
from contextlib import contextmanager

from .. import state as run_state
from ..values import finite_number
from ..state import RUN_CONTEXT
from ..config import SNAPSHOT_PREFIX
from ..runtime.errors import OutageAssessmentError, _friendly_exception
from ..runtime.logger import LOG_DETAILED
from .objects import (
    _as_objects, _format_setting_value, _read_setting, _same_object, _same_setting, _set_scalar_attribute, class_name,
    delete_object, object_key, object_name, safe_attr)

RESTORE_SERVICE = "restore PowerFactory state"
RESTORE_STUDY_TIME = "Put the study time back"
RESTORE_VARIABLES = "Remove the default variables added for the run"
RESTORE_OPTION = "Switch the 'Planned Outages' option back"
RESTORE_PERIOD = "Put the QDS period and parallel computation back"
RESTORE_LEFT = "Put back what a calculation left changed"


def _log_kept_results(results_store, logger):
    """The result objects stay in PowerFactory; name each one."""
    for obj in results_store:
        logger.write("RESULTS", "Kept result object '{}' in the study case.".format(object_name(obj)), 5,
                     verbosity=LOG_DETAILED)
        RUN_CONTEXT.setdefault('kept', []).append(object_name(obj))


def _log_results_binding(qds, original_result, logger):
    """Outage Assessment binds ComStatsim.results only when it was empty and PowerFactory bound nothing (_bind_empty_result).
    PowerFactory may bind its own result object during a QDS (in place of a temporary one without variable
    selection), as a run by hand does; either binding is left as it is."""
    now = safe_attr(qds, "results")
    if original_result is None and now is not None:
        logger.write("RESTORE", "ComStatsim.results was empty and is now bound to '{}'; left so for the next "
                     "runs.".format(object_name(now)), 5)
    elif not _same_object(now, original_result):
        logger.write("RESTORE", "PowerFactory bound its own result object '{}' to ComStatsim.results during the QDS "
                     "(before: '{}'), as a run by hand does; left as it is.".format(
                         object_name(now), object_name(original_result)), 5)


def _format_study_time(date_value, time_value):
    date_number = finite_number(date_value)
    time_number = finite_number(time_value)
    if date_number is None or time_number is None:
        return "date={}, time={}".format(date_value, time_value)
    date_text = "{:08d}".format(int(date_number))
    # PowerFactory stores SetTime.cTime as HHMMSS: 230000 is 23:00:00.
    time_text = "{:06d}".format(int(time_number))
    return "{}-{}-{} {}:{}:{}".format(
        date_text[0:4], date_text[4:6], date_text[6:8],
        time_text[0:2], time_text[2:4], time_text[4:6])


def _capture_study_time(app):
    try:
        study_time = app.GetFromStudyCase("SetTime")
    except Exception as exc:
        raise OutageAssessmentError(
            "The initial Study Case date/time could not be accessed: {}. No "
            "calculation was started.".format(_friendly_exception(exc))) from None
    if study_time is None:
        raise OutageAssessmentError(
            "No SetTime object was found in the active Study Case. Outage Assessment "
            "cannot guarantee restoration of the Study Case clock, so no "
            "calculation was started.")
    date_found, date_value = _read_setting(study_time, "cDate")
    time_found, time_value = _read_setting(study_time, "cTime")
    if not date_found or not time_found:
        raise OutageAssessmentError(
            "SetTime.cDate or SetTime.cTime is unavailable. Outage Assessment cannot "
            "guarantee restoration of the Study Case clock, so no calculation "
            "was started.")
    return {
        "object": study_time,
        "date": date_value,
        "time": time_value,
    }


def study_moment(app):
    """The study time of the study case as seconds, None when it cannot be read."""
    try:
        clock = app.GetFromStudyCase('SetTime')
        return time.mktime(time.strptime('{:08d}{:06d}'.format(int(clock.cDate), int(clock.cTime)), '%Y%m%d%H%M%S'))
    except Exception:
        return None


@contextmanager
def study_time_at(app, moment):
    """The study case at `moment` for the block, put back afterwards; None leaves the study time as it is.

    Which equipment is calculation relevant follows the study time, because of the expansion stages in force at it.
    """
    if moment is None:
        yield
        return
    state = _capture_study_time(app)
    local = time.localtime(moment)
    try:
        for attribute, form, before in (('cDate', '%Y%m%d', state['date']), ('cTime', '%H%M%S', state['time'])):
            value = time.strftime(form, local)
            # PowerFactory 2026 keeps both as text and refuses a number.
            if not _set_scalar_attribute(state['object'], attribute, value if isinstance(before, str) else int(value)):
                raise OutageAssessmentError(
                    'the study time could not be set to {}, so the network of that time cannot be read'.format(
                        time.strftime('%Y-%m-%d %H:%M', local)))
        yield
    finally:
        for attribute, value in (('cDate', state['date']), ('cTime', state['time'])):
            _set_scalar_attribute(state['object'], attribute, value)


def _restore_study_time_after_run(state, logger):
    """Put the study time back after one run (PowerFactory leaves it on the last QDS step), timed on its own: on a
    large model PowerFactory recalculates the time-dependent data for the new time."""
    errors = []
    with run_state.RUN_STATS.measure("put the study time back after a run"):
        for attribute, value in (("cDate", state["date"]), ("cTime", state["time"])):
            if not _set_scalar_attribute(state["object"], attribute, value):
                errors.append("SetTime.{} could not be restored and verified.".format(attribute))
    if not errors:
        logger.write("CALCULATION", "Restored Study Case time to {}.".format(
            _format_study_time(state["date"], state["time"])), 4, verbosity=LOG_DETAILED)
    return errors


class StateRestoreError(OutageAssessmentError):
    """A setting changed by Outage Assessment could not be put back."""


class _Setting:
    """A written attribute and its value before."""

    def __init__(self, obj, attribute, original, label, part):
        self.obj, self.attribute, self.original, self.label, self.part = obj, attribute, original, label, part

    def undo(self):
        """Put the value back and read it back; the problem when that fails, else None."""
        known, current = _read_setting(self.obj, self.attribute)
        if known and _same_setting(current, self.original):
            return None
        if _set_scalar_attribute(self.obj, self.attribute, self.original):
            return None
        known, current = _read_setting(self.obj, self.attribute)
        return "{}: expected {}, read back {}".format(
            self.label, _format_setting_value(self.original),
            _format_setting_value(current) if known else "unreadable")


class _Added:
    """An object made for the run. `obj` stays None when the run was stopped while PowerFactory made it; it is then
    the object of class `kind` in `owner` that is not among `known` and whose name starts with `name`."""

    def __init__(self, owner, kind, name, known, label, part):
        self.owner, self.kind, self.name, self.known, self.label, self.part = owner, kind, name, known, label, part
        self.obj, self.tried = None, False

    def undo(self):
        """Delete the object; the problem when it stays, else None."""
        found = [self.obj]
        if self.obj is None:
            now = _keyed_contents(self.owner, self.kind)
            if now is None or self.known is None:
                return "{}: whether it was made could not be read".format(self.label)
            found = [obj for key, obj in now.items() if key not in self.known and object_name(obj).startswith(self.name)]
        left = [obj for obj in found if not self._delete(obj)]
        return "{}: {} could not be deleted".format(
            self.label, ", ".join("'{}'".format(object_name(obj)) for obj in left)) if left else None

    def _delete(self, obj):
        if self.tried and finite_number(_call(obj, "IsDeleted")) == 1.0:
            return True  # a stop may arrive after PowerFactory has deleted the object
        self.tried = True
        return delete_object(obj)


def _call(obj, method):
    try:
        return getattr(obj, method)()
    except Exception:
        return None


def _keyed_contents(owner, kind):
    """{key: object} of the objects of class `kind` in `owner`; None when they cannot be read."""
    try:
        return {object_key(obj): obj for obj in owner.GetContents("*." + kind) or ()}
    except Exception:
        return None


class StateGuard:
    """Change PowerFactory temporarily and always put it back.

    Every value is recorded before it is written, every object before it is made. Leaving the block puts everything
    back in reverse order, each on its own: neither a problem nor a stop by the user leaves the others as they are.
    Something is forgotten only once it is back. What cannot be put back raises StateRestoreError and is left to
    restore_run(), which tries again at the end of the run; a stop is raised again after everything is back.
    """

    # A write or deletion the user stops is repeated; after this many stops it counts as not put back.
    ATTEMPTS = 3
    # Told of every change before it is made and once it is back: written(obj, attribute, original, values), added(owner,
    # kind, name) and undone(change), which also says that a change stays. The dashboard keeps them on disk, in case PowerFactory dies during a run.
    watcher = None

    def __init__(self, part=RESTORE_LEFT):
        self._changes = []
        self._part = part
        self.stopped = None

    def set(self, obj, attribute, value, label):
        """Write `value`; False when it cannot be written and read back."""
        known, original = _read_setting(obj, attribute)
        if not known:
            return False
        self.remember(obj, attribute, original, label, self._part, (value,))
        return _set_scalar_attribute(obj, attribute, value)

    def remember(self, obj, attribute, original, label, part, values=()):
        """Put `original` back at the end, whoever changes the attribute until then. `values`: what the run writes there."""
        self._changes.append(_Setting(obj, attribute, original, label, part))
        if self.watcher is not None and values:
            self.watcher.written(obj, attribute, original, values)

    def create(self, owner, kind, name, label, part=None):
        """A new object in `owner`, deleted at the end; None when PowerFactory makes none."""
        # Names with the prefix of this tool are never the user's own, so what else is there need not be read.
        known = () if name.startswith(SNAPSHOT_PREFIX) else _keyed_contents(owner, kind)
        return self._add(_Added(owner, kind, name, known, label, part or self._part), lambda: owner.CreateObject(kind, name))

    def copy(self, owner, source, label, make=None):
        """A copy of `source` in `owner`, deleted at the end unless keep() follows; None when PowerFactory makes none."""
        kind = class_name(source)
        return self._add(_Added(owner, kind, "", _keyed_contents(owner, kind), label, self._part),
                         make or (lambda: owner.AddCopy(source)))

    def _add(self, change, make):
        self._changes.append(change)
        if self.watcher is not None:
            self.watcher.added(change.owner, change.kind, change.name)
        try:
            made = _as_objects(make())
        except Exception:
            self._changes.remove(change)
            self._forget(change)
            raise
        if not made:
            self._changes.remove(change)
            self._forget(change)
            return None
        change.obj = made[0]
        return change.obj

    def delete(self, obj):
        """Delete an object of create() or copy() now; False when it stays, the end then tries again."""
        change = next(change for change in reversed(self._changes) if isinstance(change, _Added) and change.obj is obj)
        if change.undo() is not None:
            return False
        self._changes.remove(change)
        self._forget(change)
        return True

    def _forget(self, change):
        if self.watcher is not None:
            self.watcher.undone(change)

    def keep(self):
        """Everything done so far stays."""
        kept, self._changes = self._changes, []
        for change in kept:
            self._forget(change)

    def restore(self, service=None):
        """Put everything back; the problems. With `service` the time of each part counts in the run summary."""
        problems = []
        for index in range(len(self._changes) - 1, -1, -1):
            started = time.monotonic()
            problem = self._undo(self._changes[index])
            if service:
                run_state.RUN_STATS.part(service, self._changes[index].part, time.monotonic() - started)
            if problem is None:
                self._forget(self._changes.pop(index))
            else:
                problems.append(problem)
        return problems

    def _undo(self, change):
        for _attempt in range(self.ATTEMPTS):
            try:
                return change.undo()
            except Exception as exc:
                return "{}: {}".format(change.label, _friendly_exception(exc))
            except BaseException as exc:
                self.stopped = self.stopped or exc
        return "{}: stopped by the user while it was put back".format(change.label)

    def __enter__(self):
        return self

    def __exit__(self, kind, failure, _unused):
        try:
            problems = self.restore()
        finally:
            RUN_CONTEXT.setdefault('left_changed', []).extend(self._changes)
        if self.stopped is not None:
            raise self.stopped
        if problems:
            message = ("PowerFactory state restoration failed. Verify the Study Case manually: "
                       + "; ".join(problems))
            if failure is not None:
                message += ". The calculation had stopped before with: " + _friendly_exception(failure)
            raise StateRestoreError(message) from failure
        return False


def restore_run(guard, said, logger):
    """The end of the calculations: put back what `guard` holds and what a calculation left changed; the problems.

    `said` is (part, message, verbosity) of what the log tells once a part is back. Every problem is an ERROR in the
    log, however the run ends, and RUN_CONTEXT['restore'] says the outcome for the failure report.
    """
    started = time.monotonic()
    RUN_CONTEXT['restore'] = "NOT verified: the restoration was stopped"
    left = RUN_CONTEXT.pop('left_changed', [])
    guard._changes.extend(left)
    parts = {change.part for change in guard._changes}
    problems = guard.restore(RESTORE_SERVICE)
    if problems:
        RUN_CONTEXT['restore'] = "NOT fully restored: " + "; ".join(problems)
    else:
        RUN_CONTEXT['restore'] = ("restored and verified (Study Case time, 'Planned Outages' option, QDS period, every value "
                                  "Outage Assessment wrote)")
        if left:
            RUN_CONTEXT['restore'] += "; only the second attempt succeeded for: " + "; ".join(
                sorted({change.label for change in left}))
    parts -= {change.part for change in guard._changes}
    for part, message, verbosity in said:
        if part in parts:
            logger.write("RESTORE", message, 5, verbosity=verbosity)
    for problem in problems:
        logger.write("RESTORE", "PowerFactory state could not be restored: {}.".format(problem), 5, "ERROR")
    run_state.RUN_STATS.add(RESTORE_SERVICE, time.monotonic() - started)
    return problems
