"""Planned outages of a case during a calculation, including dates of its own."""

from __future__ import annotations

import contextlib
import hashlib

from .. import state as run_state
from ..pf import outages as pf_outages
from ..config import OUTAGE_END_ATTRIBUTES, OUTAGE_START_ATTRIBUTES, OWN_DATES_PREFIX, PLANNED_OUTAGE_OPTION
from ..values import _format_pf_time, finite_number
from ..runtime.errors import OutageAssessmentError, _friendly_exception
from ..runtime.logger import LOG_COMPACT
from ..pf.objects import (
    _as_objects, _format_setting_value, _read_setting, _set_scalar_attribute, delete_object, object_name,
    safe_attr)
from ..pf.restore import StateGuard


def _isolate_outages(guard, active_keys, records, label):
    """Let PowerFactory apply exactly `active_keys`: every other outage gets its 'Ignored' flag (outserv) set."""
    for record in records:
        wanted = 0 if record["key"] in active_keys else 1
        if not guard.set(record["_object"], "outserv", wanted, "'Ignored' flag of outage '{}'".format(record["name"])):
            raise OutageAssessmentError(
                "The 'Ignored' flag (outserv) of outage '{}' could not be set, so {} cannot be calculated "
                "with exactly its own planned outages.".format(record["name"], label))


OWN_DATES_NAME_LENGTH = 40  # PowerFactory shortens longer object names


def own_dates_name(case_id, outage_name):
    name = '{}{}_{}'.format(OWN_DATES_PREFIX, case_id, outage_name)
    if len(name) <= OWN_DATES_NAME_LENGTH:
        return name
    return name[:OWN_DATES_NAME_LENGTH - 7] + '_' + hashlib.sha256(name.encode('utf-8')).hexdigest()[:6]


def _own_dates_outage(record, start, end, case_id):
    """The planned outage of `record` with `start` and `end` for case `case_id`; the original is not changed.

    The one an earlier run left in the project is used again while it holds the same equipment.
    """
    original = record['_object']
    failure = "The planned outage with the own dates of '{}' could not be created".format(record['name'])
    wanted = own_dates_name(case_id, record['name'])
    equipment = sorted(record.get('component_keys') or ())
    with StateGuard() as guard:
        try:
            folder = original.GetParent()
            copy = next((item for item in _as_objects(folder.GetContents('*')) if object_name(item) == wanted), None)
            if copy is not None and sorted(pf_outages._outage_parts(copy)[1]) != equipment:
                if not delete_object(copy):
                    raise OutageAssessmentError("{}: '{}' of an earlier run holds other equipment and could not be "
                                                "deleted.".format(failure, wanted))
                copy = None
            found = copy is not None
            if not found:
                copy = guard.copy(folder, original, "copy of the planned outage '{}'".format(record['name']))
                if copy is None:
                    raise OutageAssessmentError(failure + ": PowerFactory made no copy.")
                # First of all, so that the copy acts in no calculation, whatever fails next.
                _set_scalar_attribute(copy, 'outserv', 1)
                copy.loc_name = wanted
        except OutageAssessmentError:
            raise
        except Exception as exc:
            raise OutageAssessmentError("{}: {}.".format(failure, _friendly_exception(exc))) from None
        problem = None if object_name(copy) == wanted else 'the copy could not be named ' + wanted
        start_name, end_name = OUTAGE_START_ATTRIBUTES[0], OUTAGE_END_ATTRIBUTES[0]
        writes = [(start_name, int(round(start))), (end_name, int(round(end)))]
        # PowerFactory checks every single write, so a window after the old end gets its end first.
        if start > (finite_number(safe_attr(copy, end_name)) or 0):
            writes.reverse()
        for attribute, value in [('outserv', 1)] + writes:
            if problem is None and not _set_scalar_attribute(copy, attribute, value):
                problem = "[{}] did not take the value".format(attribute)
        if problem is None and sorted(pf_outages._outage_parts(copy)[1]) != equipment:
            problem = 'the copy does not hold the same equipment'
        if problem:
            if found and not delete_object(copy):
                problem += "; delete '{}' by hand".format(object_name(copy))
            raise OutageAssessmentError("{}: {}.".format(failure, problem))
        guard.keep()
    return copy


def _window_on(outage):
    """'start - end' as the planned outage object holds it now."""
    return '{} - {}'.format(*(_format_pf_time(safe_attr(outage, name)) or '?'
                              for name in (OUTAGE_START_ATTRIBUTES[0], OUTAGE_END_ATTRIBUTES[0])))


@contextlib.contextmanager
def case_outages(plan, records, logger):
    """The planned outages to calculate `plan` with.

    Without own dates these are `records`. For every outage with own dates the
    case's own planned outage with these dates stands in its place and the
    original is 'Ignored'. When the block ends the original is as before; the
    own one stays in the project, 'Ignored'.
    """
    if not plan.get('overridden'):
        yield records
        return
    replaced = {}
    writing = run_state.RUN_STATS.measure("write own outage dates")
    writing.__enter__()
    try:
        with StateGuard() as guard:
            for record in plan['overridden']:
                start, end = plan['windows'][record['key']]
                copy = _own_dates_outage(record, start, end, plan.get('id', ''))
                if not guard.set(record['_object'], 'outserv', 1, "'Ignored' flag of outage '{}'".format(record['name'])):
                    raise OutageAssessmentError("Outage '{}' could not be set to 'Ignored', so its own dates cannot be "
                                                "calculated.".format(record['name']))
                replaced[record['key']] = dict(record, _object=copy, window=(start, end),
                                               start_time=_format_pf_time(start), end_time=_format_pf_time(end))
                logger.write("CALCULATION", "TEST outage dates: case {}: '{}' is planned {}; own dates from the GUI {} - "
                             "{}. Planned outage '{}' reads back {}, equipment {}; the original is set to "
                             "'Ignored'.".format(plan.get('id', '?'), record['name'],
                                                 _window_on(record['_object']), _format_pf_time(start),
                                                 _format_pf_time(end), object_name(copy), _window_on(copy),
                                                 ', '.join(sorted(object_name(item) for item in
                                                                  pf_outages._outage_parts(copy)[1].values()
                                                                  if item is not None)) or 'none'), 4,
                             verbosity=LOG_COMPACT)
            writing.__exit__(None, None, None)
            writing = None
            yield [replaced.get(record['key'], record) for record in records]
    finally:
        if writing is not None:
            writing.__exit__(None, None, None)
        for record in plan['overridden']:
            if record['key'] in replaced:
                logger.write("RESTORE", "TEST outage dates: '{}' stays in the project ('Ignored'); the original "
                             "'{}' reads {}, 'Ignored' = {}.".format(
                                 object_name(replaced[record['key']]['_object']), record['name'],
                                 _window_on(record['_object']), safe_attr(record['_object'], 'outserv', '?')), 4,
                             verbosity=LOG_COMPACT)


def applied_text(command, records, option=PLANNED_OUTAGE_OPTION):
    """What PowerFactory will apply, read back from the objects: the option and every outage not Ignored."""
    found, value = _read_setting(command, option)
    if found and finite_number(value) == 0.0:
        applied = 'none, the option is off'
    else:
        applied = ', '.join(record['name'] for record in records
                            if finite_number(safe_attr(record['_object'], 'outserv', 1)) == 0.0) or 'none'
    return "Read back before the calculation: 'Planned outages' [{}] = {}; planned outages applied: {}.".format(
        option, _format_setting_value(value) if found else 'unreadable', applied)


def _active_text(plan, background):
    names = [record["name"] for record in plan["members"]] if plan else []
    text = "active: " + (", ".join(names) or "none")
    if background:
        text += "; fixed: " + ", ".join(record["name"] for record in background)
    return text + "; every other planned outage Ignored"
