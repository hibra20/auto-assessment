"""Putting PowerFactory back into its state before the run."""

from __future__ import annotations

import time

from .. import state as run_state
from ..values import finite_number
from ..state import RUN_CONTEXT
from ..runtime.errors import OutageAssessmentError, _friendly_exception
from ..runtime.logger import LOG_DETAILED, LOG_STANDARD
from .objects import (
    _format_setting_value, _read_setting, _same_object, _same_setting, _set_scalar_attribute, object_name, safe_attr)

RESTORE_SERVICE = "restore PowerFactory state"
RESTORE_STUDY_TIME = "Put the study time back"
RESTORE_VARIABLES = "Remove the default variables added for the run"
RESTORE_OPTION = "Switch the 'Planned Outages' option back"
RESTORE_PERIOD = "Put the QDS period and parallel computation back"


def _restore_part(name, restore):
    """Run one restore and count its time as a part of RESTORE_SERVICE in the run summary."""
    started = time.monotonic()
    try:
        return restore()
    finally:
        run_state.RUN_STATS.part(RESTORE_SERVICE, name, time.monotonic() - started)


def _log_kept_results(results_store, logger):
    """The result objects stay in PowerFactory; name each one."""
    for obj in results_store:
        logger.write("RESULTS", "Kept result object '{}' in the study case.".format(object_name(obj)), 5)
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


def _restore_study_time_after_run(state, logger):
    """Put the study time back after one run (PowerFactory leaves it on the last QDS step), timed on its own: on a
    large model PowerFactory recalculates the time-dependent data for the new time."""
    with run_state.RUN_STATS.measure("put the study time back after a run"):
        return _restore_study_time(state, logger, "CALCULATION", 4)


def _restore_study_time(state, logger, stage="RESTORE", step=5):
    errors = []
    study_time = state["object"]
    if not _set_scalar_attribute(study_time, "cDate", state["date"]):
        errors.append("SetTime.cDate could not be restored and verified.")
    if not _set_scalar_attribute(study_time, "cTime", state["time"]):
        errors.append("SetTime.cTime could not be restored and verified.")
    if not errors:
        logger.write(
            stage,
            "Restored Study Case time to {}.".format(
                _format_study_time(state["date"], state["time"])), step,
            verbosity=LOG_STANDARD if stage == "RESTORE" else LOG_DETAILED)
    return errors


class StateRestoreError(OutageAssessmentError):
    """A setting changed by Outage Assessment could not be put back."""


class StateGuard:
    """Change PowerFactory settings temporarily and always put them back.

    Every value is recorded before it is written. Leaving the block restores
    all of them in reverse order and reads each one back; a setting that cannot
    be restored raises StateRestoreError naming the expected and the found value.
    """

    def __init__(self):
        self._changes = []

    def set(self, obj, attribute, value, label):
        """Write `value`; False when it cannot be written and read back."""
        known, original = _read_setting(obj, attribute)
        if not known:
            return False
        self._changes.append((obj, attribute, original, label))
        return _set_scalar_attribute(obj, attribute, value)

    def restore(self):
        errors = []
        for obj, attribute, original, label in reversed(self._changes):
            known, current = _read_setting(obj, attribute)
            if known and _same_setting(current, original):
                continue
            if not _set_scalar_attribute(obj, attribute, original):
                known, current = _read_setting(obj, attribute)
                errors.append("{}: expected {}, read back {}".format(
                    label, _format_setting_value(original),
                    _format_setting_value(current) if known else "unreadable"))
        self._changes = []
        return errors

    def __enter__(self):
        return self

    def __exit__(self, kind, failure, _unused):
        errors = self.restore()
        if errors:
            message = ("PowerFactory state restoration failed. Verify the Study Case manually: "
                       + "; ".join(errors))
            if failure is not None:
                message += ". The calculation had stopped before with: " + _friendly_exception(failure)
            raise StateRestoreError(message) from failure
        return False
