"""Period and time step of the quasi-dynamic simulation."""

from __future__ import annotations

import math
from datetime import datetime

from ..config import (
    OUTAGE_CONSIDERED, PLANNED_OUTAGE_OPTION, QDS_CORE_SETTINGS, QDS_PERIOD_ATTRIBUTES, QDS_PERIOD_FROM_DATE,
    QDS_PERIOD_USER_DEFINED, STEP_UNIT_SECONDS)
from ..values import _format_pf_time, finite_number
from ..state import timed
from ..runtime.errors import OutageAssessmentError
from ..settings import current_setting
from ..runtime.logger import LOG_COMPACT, LOG_DETAILED
from ..pf.objects import _format_setting_value, _read_setting, _set_scalar_attribute, safe_attr


def qds_step(qds):
    """The ComStatsim time step in seconds, or None when it is not readable."""
    size = finite_number(safe_attr(qds, 'stepSize'))
    unit = finite_number(safe_attr(qds, 'stepUnit'))
    if size is None or unit is None or int(unit) not in STEP_UNIT_SECONDS:
        return None
    step = size * STEP_UNIT_SECONDS[int(unit)]
    return step if step > 0 else None


def qds_grid(qds):
    """(start, end, step) of the ComStatsim time grid in epoch seconds, or None when it is not readable."""
    start, end = qds_period(qds)
    step = qds_step(qds)
    return (start, end, step) if start is not None and step is not None else None


def outage_span(windows, step):
    """[the first start, one step after the last end) of `windows` on a grid of `step` seconds.

    The grid starts at local midnight of the first start. No step before the first start: no outage acts there,
    and it may fall into another network state (an expansion stage that starts with the first outage left a
    loading without a value). The step after the last end catches an effect that lasts beyond a window. None
    when there is no window, a window is not readable or the step is not known: the period then stays as set.
    """
    windows = list(windows)
    if not windows or not step or step <= 0 or any(None in window for window in windows):
        return None
    first, last = min(window[0] for window in windows), max(window[1] for window in windows)
    origin = datetime.fromtimestamp(first).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    start = origin + math.floor((first - origin) / step + 1e-9) * step
    end = origin + (math.ceil((last - origin) / step - 1e-9) + 1) * step
    return start, end


def qds_period(qds):
    """The simulated period in epoch seconds, as ComStatsim declares it; (None, None) when it is not known."""
    kind = finite_number(safe_attr(qds, "calcPeriod"))
    if kind == QDS_PERIOD_FROM_DATE:
        return _qds_date_period(qds)
    if kind is not None and kind != QDS_PERIOD_USER_DEFINED:
        return None, None
    for start_name, end_name in QDS_PERIOD_ATTRIBUTES:
        start = finite_number(safe_attr(qds, start_name))
        end = finite_number(safe_attr(qds, end_name))
        if start is not None and end is not None and end >= start:
            return start, end
    return None, None


def _qds_date_period(qds):
    """[00:00 of `date`, + stepNumber steps) for calcPeriod 0; (None, None) when a part is not readable."""
    day = finite_number(safe_attr(qds, "date"))
    count = finite_number(safe_attr(qds, "stepNumber"))
    size = finite_number(safe_attr(qds, "stepSize"))
    unit = finite_number(safe_attr(qds, "stepUnit"))
    if day is None or not count or count < 0 or not size or size < 0 or unit is None \
            or int(unit) not in STEP_UNIT_SECONDS:
        return None, None
    digits = int(round(day))
    try:
        start = datetime(digits // 10000, digits // 100 % 100, digits % 100).timestamp()
    except (OverflowError, OSError, ValueError):
        return None, None
    return start, start + count * size * STEP_UNIT_SECONDS[int(unit)]


def qds_period_source(qds):
    """Which ComStatsim attributes define the simulated period, for the log and the case manager."""
    kind = finite_number(safe_attr(qds, "calcPeriod"))
    if kind == QDS_PERIOD_FROM_DATE:
        return "date + stepNumber x stepSize/stepUnit (calcPeriod 0)"
    if kind is None:
        return "startTime .. endTime"
    if kind == QDS_PERIOD_USER_DEFINED:
        return "startTime .. endTime (calcPeriod 4)"
    return ("calcPeriod {:g}, a kind of time period Outage Assessment does not read; set the QDS time period to "
            "user-defined to compare the planned outages with it".format(kind))


@timed("follow outage statuses")
def follow_outage_statuses(records):
    """With the QDS period set from the outages, an outage outside the period of the ComStatsim is calculated too."""
    moved = [record for record in records if record.pop("outside_period", False)]
    for record in moved:
        record["status"] = OUTAGE_CONSIDERED
        record["skip_reason"] = ""


def span_grid(qds, plans):
    """The QDS time grid of a run: the outage span of `plans` with the period set from the outages, else qds_grid."""
    step = qds_step(qds)
    span = outage_span([window for plan in plans for window in plan["windows"].values()], step) \
        if plans else None
    return (span[0], span[1], step) if span is not None else qds_grid(qds)


@timed("set up the QDS")
def set_qds_step(guard, qds, logger):
    """The time step of the setting 'qds_step_hours' in ComStatsim for this run; nothing when it stays as set.

    Written through `guard` and restored verified. A period given as date and
    number of steps (calcPeriod 0) keeps its length: it is written as startTime
    and endTime, because ComStatsim does not take a new [stepNumber].
    """
    hours = current_setting('qds_step_hours')
    before = qds_step(qds)
    found = '{:g} h'.format(before / 3600) if before else 'unreadable'

    def report(text):
        logger.write("CALCULATION", "TEST step size: GUI setting = {}; ComStatsim before = {}; {}".format(
            '{} h'.format(hours) if hours else 'As set in ComStatsim', found, text), 4, verbosity=LOG_COMPACT)

    def refused(attribute):
        return OutageAssessmentError(
            "The simulation time step could not be set: [{}] of the ComStatsim did not take the value, so no run "
            "was started.".format(attribute), hint="Set 'Simulation time step' in Settings to 'As set in ComStatsim'.")

    if not hours or before == hours * 3600:
        report('nothing to write.')
        return
    from_date = finite_number(safe_attr(qds, 'calcPeriod')) == QDS_PERIOD_FROM_DATE
    start, end = qds_period(qds)
    size, unit = step_setting(hours * 3600)
    for attribute, value in (('stepUnit', unit), ('stepSize', size)):
        if not guard.set(qds, attribute, value, "simulation time step [{}]".format(attribute)):
            raise refused(attribute)
    if qds_step(qds) != hours * 3600:
        raise OutageAssessmentError("The simulation time step was written but does not read back, so no run was started.")
    if from_date and start is not None:
        attribute = _write_qds_period(guard, qds, int(round(start)), int(round(end)))
        if attribute:
            raise refused(attribute)
        if qds_period(qds) != (start, end):
            raise OutageAssessmentError("The simulation time step was written, but the QDS period did not keep its "
                                        "length, so no run was started.")
    report('written and read back = {:g} h; restored after the run.'.format(qds_step(qds) / 3600))


def _write_qds_period(guard, qds, start, end):
    """Write [start, end) as a user-defined period (calcPeriod 4); the attribute that was not taken, else None."""
    # PowerFactory checks every single write ("End date must not be before beginning"): a new period after the old
    # end gets its end first. Restoring in reverse order then passes only valid periods too.
    old_end = finite_number(safe_attr(qds, "endTime"))
    times = (("startTime", start), ("endTime", end))
    if old_end is not None and start > old_end:
        times = times[::-1]
    for attribute, value in (("calcPeriod", QDS_PERIOD_USER_DEFINED),) + times:
        if not guard.set(qds, attribute, value, "QDS period [{}]".format(attribute)):
            return attribute
    return None


@timed("set up the QDS")
def set_qds_span(guard, qds, plans, logger, before=None):
    """Phase 1: the QDS period of every run from the planned outages of `plans`; None when it stays as set.

    Written temporarily through `guard` and restored verified: calcPeriod (4, user-defined), startTime,
    endTime and, where readable, stepNumber.
    """
    if not plans:
        return None
    step = qds_step(qds)
    span = outage_span([window for plan in plans for window in plan["windows"].values()], step)
    if span is None:
        logger.write("CALCULATION", "The QDS period stays as set in ComStatsim: {}.".format(
            "the QDS time step is not readable" if step is None else "a planned outage window is not readable"),
            4, "WARNING")
        return None
    before = before or "{} [{}]".format(qds_period_text(qds_period(qds)), qds_period_source(qds))
    start, end = int(round(span[0])), int(round(span[1]))
    attribute = _write_qds_period(guard, qds, start, end)
    if attribute:
        value = {"calcPeriod": QDS_PERIOD_USER_DEFINED, "startTime": start, "endTime": end}[attribute]
        found, current = _read_setting(qds, attribute)
        raise OutageAssessmentError(
            "The QDS period could not be set from the planned outages: [{}] of the ComStatsim did not take "
            "the value, so no run was started.".format(attribute),
            details=["Wanted: {} = {}".format(attribute, _format_pf_time(value) if attribute.endswith("Time") else value),
                     "Read back: {}".format(_format_setting_value(current) if found else "unreadable"),
                     "Period as set before: " + before],
            hint="Check the time period of the ComStatsim in the active study case.")
    if _read_setting(qds, "stepNumber")[0]:
        # Derived by PowerFactory in some versions; written where it is not, so both agree on the period.
        guard.set(qds, "stepNumber", int(round((end - start) / step)), "QDS period [stepNumber]")
    if qds_period(qds) != (float(start), float(end)):
        raise OutageAssessmentError("The QDS period was written but reads back as {}, so no run was started.".format(
            qds_period_text(qds_period(qds))), details=["Wanted: " + qds_period_text((start, end))])
    logger.write("CALCULATION", "QDS period for every run: {} (calcPeriod 4), from the first planned outage of "
                 "the calculated cases to one QDS step after the last; restored afterwards. As set "
                 "before: {}.".format(qds_period_text((start, end)), before), 4, verbosity=LOG_COMPACT)
    return {"span": (start, end), "before": before}


def _restore_qds_span(guard, qds, span, logger):
    errors = guard.restore()
    if span is not None and not errors:
        logger.write("RESTORE", "Restored the QDS period [calcPeriod, startTime, endTime] to {}.".format(
            span["before"]), 5, verbosity=LOG_DETAILED)
    return errors


def _restore_planned_outage_option(qds, original, logger):
    if not _set_scalar_attribute(qds, PLANNED_OUTAGE_OPTION, original):
        return ["the 'Planned Outages' option ({}) could not be restored to {}"
                .format(PLANNED_OUTAGE_OPTION, _format_setting_value(original))]
    logger.write(
        "RESTORE", "Restored the 'Planned Outages' option [{}] to {}.".format(
            PLANNED_OUTAGE_OPTION, _format_setting_value(original)), 5, verbosity=LOG_DETAILED)
    return []


def _step_words(step):
    """(number, unit) of a QDS step for the log: (15, 'min'), (1, 'h')."""
    size, unit = step_setting(step)
    return size, {0: 's', 1: 'min', 2: 'h', 3: 'd'}[unit]


def step_setting(step):
    """(stepSize, stepUnit) of a step in seconds, in the largest unit that divides it."""
    for unit in sorted(STEP_UNIT_SECONDS, key=lambda key: -STEP_UNIT_SECONDS[key]):
        size = step / STEP_UNIT_SECONDS[unit]
        if size >= 1 and abs(size - round(size)) < 1e-9:
            return int(round(size)), unit
    return int(round(step)), 0


def qds_time_info(qds, period):
    """(label, value) lines of the ComStatsim time base for the Settings tab; read only, nothing is written."""
    start, end = period
    lines = [('QDS start', _format_pf_time(start) if start is not None else 'not readable'),
             ('QDS end', _format_pf_time(end) if end is not None else 'not readable')]
    if qds is not None:
        parts = []
        for label, attribute in QDS_CORE_SETTINGS:
            found, value = _read_setting(qds, attribute)
            parts.append('{} [{}] = {}'.format(label, attribute, _format_setting_value(value) if found else 'not exposed'))
        lines.append(('QDS time step', '; '.join(parts)))
    else:
        lines.append(('QDS time step', 'as set in the active ComStatsim (not passed to this window)'))
    source = qds_period_source(qds) if qds is not None else 'ComStatsim period'
    lines += [('Time definition', '{}, shown in the local time of this computer'.format(source)),
              ('Calculated period', 'the complete ComStatsim period with its time step, in every run; nothing is shortened')]
    return lines


def qds_period_text(period):
    """'2016-07-01 00:00 - 2016-08-01 00:00' for the ComStatsim period, as the case manager shows it."""
    start, end = period
    if start is None or end is None:
        return 'not readable from ComStatsim'
    return '{} - {}'.format(_format_pf_time(start), _format_pf_time(end))
