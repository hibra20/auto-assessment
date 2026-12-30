"""Result variables of the quasi-dynamic simulation and its parallel option."""

from __future__ import annotations

import json
import re

from ..config import SNAPSHOT_PREFIX, VARIABLES
from ..values import clip_text, finite_number
from ..state import RUN_CONTEXT, timed
from ..runtime.errors import RecordingError
from ..runtime.logger import LOG_DETAILED
from ..pf.objects import (
    _contents, _format_setting_value, _read_setting, class_name, object_key, object_name, safe_attr)
from ..pf.restore import RESTORE_VARIABLES
from ..settings import voltages_assessed

ASSESSED_VARIABLES = frozenset(variable for variables in VARIABLES.values() for variable in variables)


def monitor_definitions(elmres):
    """The variable selection of a result object: one (monitored object or class, variables) per IntMon."""
    found = []
    for monitor in _contents(elmres, '*.IntMon') if elmres is not None else []:
        target = safe_attr(monitor, 'obj_id')
        variables = safe_attr(monitor, 'vars')
        where = "{} ({})".format(object_name(target), class_name(target)) if target is not None else (
            str(safe_attr(monitor, 'classnm') or '') or object_name(monitor))
        found.append((where, ", ".join(str(item) for item in variables) if isinstance(variables, (list, tuple))
                      else "variables unreadable"))
    return found


def monitor_text(elmres, limit=6):
    found = monitor_definitions(elmres)
    if not found:
        return "no variable selection (no IntMon inside)"
    text = "; ".join("{}: {}".format(where, clip_text(variables, 80) or "none") for where, variables in found[:limit])
    return "{} variable set(s) (IntMon): {}{}".format(
        len(found), text, " and {} more".format(len(found) - limit) if len(found) > limit else "")


# The default variables of the quasi-dynamic simulation, as PowerFactory's "Add default variables" sets them:
# one class-wide variable set (IntMon) per class. Outage Assessment adds those the result object does not select yet
# in every run and removes them again afterwards.
DEFAULT_VARIABLES = (('ElmLne', 'c:loading'), ('ElmTr2', 'c:loading'), ('ElmTr3', 'c:loading'), ('ElmTerm', 'm:u'))
DEFAULT_MONITOR_PREFIX = SNAPSHOT_PREFIX + 'default_'
# Active power (MW), reactive power (Mvar) and current (kA) of every branch, load, generator and external grid, recorded
# for the results database only and not assessed. Branches report their first side (lines bus1, transformers the
# high-voltage side).
POWER_CURRENT_SIDES = (('ElmLne', 'bus1'), ('ElmTr2', 'bushv'), ('ElmTr3', 'bushv'), ('ElmLod', 'bus1'),
                       ('ElmSym', 'bus1'), ('ElmGenstat', 'bus1'), ('ElmPvsys', 'bus1'), ('ElmXnet', 'bus1'))
POWER_CURRENT_VARIABLES = tuple((kind, 'm:{}:{}'.format(quantity, side))
                                for kind, side in POWER_CURRENT_SIDES for quantity in ('P', 'Q', 'I'))


# ComStatsim option 'Parallel computation' (attribute iEnableParal); off by default. Outage
# Assessment switches it on for the run and puts it back with the other QDS settings in step 5.
PARALLEL_OPTION = 'iEnableParal'


# Labels of the two settings below 'Parallel computation' in ComStatsim; their attribute names are not documented.
PACKAGE_SIZE_LABEL = re.compile(r'package|paket', re.IGNORECASE)
MINIMUM_POINTS_LABEL = re.compile(r'min.*(points? in time|time points?|zeitpunkt)', re.IGNORECASE)


def _whole_settings(app, qds):
    """[(attribute, label, value)] of the input settings of ComStatsim that hold a whole number above 0."""
    found = []
    try:
        listed = json.loads(app.GetAvailableAttributesAsJson('ComStatsim', '', 1, 'e', 'description')).get('attributes')
    except Exception:
        return found
    for entry in listed or ():
        name = str(entry.get('name') or '').rpartition(':')[2]
        label = next((str(item['description']) for item in entry.get('instances') or () if item.get('description')), '')
        if name and label:
            value = finite_number(_read_setting(qds, name)[1])
            if value is not None and value >= 1 and value == int(value):
                found.append((name, label, int(value)))
    return found


@timed("set up the QDS")
def divide_parallel_work(app, guard, qds, grid, logger):
    """Set how the parallel QDS divides its time steps, so that every process has work; the log names each value.

    PowerFactory chooses the number of processes itself. It hands them the time steps in packages: 159 steps in
    packages of 100 keep two processes busy, however many there are. A run that does not exceed the minimum number of
    points in time is calculated in one process. A value too large for the run is lowered through `guard`, no value is
    raised. `grid`: (start, end, step) or None.
    """
    try:
        processes = int(app.GetUserSettings().GetNumProcesses())
    except Exception:
        processes = 0
    known = grid is not None and None not in grid[:2] and grid[2]
    steps = int((grid[1] - grid[0]) // grid[2]) + 1 if known else 0
    logger.write("CALCULATION", "Parallel computation: PowerFactory reports {} process(es), {} time steps per run.".format(
        processes or "an unknown number of", steps or "an unknown number of"), 4)
    divisible = steps > 1 and processes > 1
    missing = ["package size", "minimum points in time"]
    for name, label, value in _whole_settings(app, qds):
        if PACKAGE_SIZE_LABEL.search(label):
            kind, fitting = "package size", -(-steps // processes) if divisible else value
        elif MINIMUM_POINTS_LABEL.search(label):
            kind, fitting = "minimum points in time", steps - 1 if divisible else value
        else:
            continue
        if kind in missing:
            missing.remove(kind)
        setting = "{} [{}]".format(label, name)
        if fitting >= value:
            logger.write("CALCULATION", "{} stays at {}.".format(setting, value), 4)
        elif guard.set(qds, name, fitting, setting):
            logger.write("CALCULATION", "{} set to {} for this run (it was {}); put back afterwards.".format(
                setting, fitting, value), 4)
        else:
            logger.write("CALCULATION", "{} could not be set to {} (it was {}).".format(setting, fitting, value), 4, "WARNING")
    if missing:
        logger.write("CALCULATION", "Not found in ComStatsim and left as set: {}.".format(", ".join(missing)), 4, "WARNING")


@timed("set up the QDS")
def enable_parallel_computation(guard, qds, logger):
    """Switch the parallel computation of the QDS on for the run (restored through `guard`); a warning when the
    ComStatsim has no such option or does not take the value."""
    found, value = _read_setting(qds, PARALLEL_OPTION)
    if not found:
        logger.write("CALCULATION", "The ComStatsim has no option 'Parallel computation' [{}]; the QDS runs as "
                     "set.".format(PARALLEL_OPTION), 4, "WARNING")
        return False
    if finite_number(value) == 1.0:
        logger.write("CALCULATION", "Parallel computation [{}] is already on.".format(PARALLEL_OPTION), 4,
                     verbosity=LOG_DETAILED)
        return True
    if not guard.set(qds, PARALLEL_OPTION, 1, "Parallel computation [{}]".format(PARALLEL_OPTION)):
        logger.write("CALCULATION", "Parallel computation [{}] could not be switched on; the QDS runs without "
                     "it.".format(PARALLEL_OPTION), 4, "WARNING")
        return False
    logger.write("CALCULATION", "Switched parallel computation [{}] on for this run (it was {}); put back "
                 "afterwards.".format(PARALLEL_OPTION, _format_setting_value(value)), 4, verbosity=LOG_DETAILED)
    return True


def default_variables():
    """The variables of this run: DEFAULT_VARIABLES without the node voltage when voltages are not assessed, then power
    and current when the results go to a database. The assessed ones come first: they are in when PowerFactory refuses
    a later one."""
    return tuple((kind, variable) for kind, variable in DEFAULT_VARIABLES if kind != 'ElmTerm' or voltages_assessed()) + (
        POWER_CURRENT_VARIABLES if RUN_CONTEXT.get('for_database') else ())


def selected_variables(result):
    """The variables the variable selection (IntMon) of a result object names; None when it cannot be read."""
    if result is None or not callable(safe_attr(result, 'GetContents')):
        return None
    selected = set()
    for monitor in _contents(result, '*.IntMon'):
        variables = safe_attr(monitor, 'vars')
        if not isinstance(variables, (list, tuple)):
            return None
        selected.update(str(variable).strip() for variable in variables)
    return selected


def class_wide_selection(result):
    """{(class, variable)} the class-wide variable sets (IntMon without an object) of a result object select; None
    when the selection cannot be read. A set for one object does not record the other objects of its class."""
    if result is None or not callable(safe_attr(result, 'GetContents')):
        return None
    pairs = set()
    for monitor in _contents(result, '*.IntMon'):
        variables = safe_attr(monitor, 'vars')
        if not isinstance(variables, (list, tuple)):
            return None
        kind = str(safe_attr(monitor, 'classnm') or '').strip()
        if kind and safe_attr(monitor, 'obj_id') is None:
            pairs.update((kind, str(variable).strip()) for variable in variables)
    return pairs


def _add_default_monitor(guard, result, kind, variable):
    """One class-wide IntMon in `result` that records `variable` of every object of class `kind`; None if refused."""
    try:
        monitor = guard.create(result, 'IntMon', DEFAULT_MONITOR_PREFIX + kind, "default variables added for the run",
                               RESTORE_VARIABLES)
    except Exception:
        return None
    if monitor is None:
        return None
    done = class_name(monitor) == 'IntMon'
    try:
        monitor.classnm = kind
        adder = safe_attr(monitor, 'AddVar')
        if callable(adder):
            adder(variable)
        else:
            monitor.vars = [variable]
    except Exception:
        done = False
    if not done:
        guard.delete(monitor)
        return None
    return monitor


@timed("set up the QDS")
def ensure_default_variables(guard, result, logger):
    """Before a QDS into `result`: it records every default variable. Returns the IntMon added; `guard` removes them.

    PowerFactory records into the bound result object exactly its variable selection (its IntMon objects); without
    one it records only its own status columns (b:noconv, b:number). In every run Outage Assessment adds the default
    variables (default_variables, one class-wide IntMon per class) the selection does not hold yet, reads the
    selection back, and removes them again after the run. Nothing is added when no result
    object is bound (PowerFactory then binds its own with its default selection) or when the selection cannot be
    read; the check after the first run (check_recording) stays in place for those. When the missing variables
    cannot be added, the run goes on with a warning if the selection already records loading or voltage, and stops
    before any calculation if it records neither.
    """
    wanted = default_variables()
    present = class_wide_selection(result)
    if present is None:
        return []
    missing = [(kind, variable) for kind, variable in wanted if (kind, variable) not in present]
    if not missing:
        logger.write("CALCULATION", "The result object '{}' of the quasi-dynamic simulation already records every "
                     "default variable ({}).".format(object_name(result), _pairs_text(wanted)), 4,
                     verbosity=LOG_DETAILED)
        return []
    added = []
    for kind, variable in missing:
        monitor = _add_default_monitor(guard, result, kind, variable)
        if monitor is None:
            break
        added.append(monitor)
    now = class_wide_selection(result) or set()
    if len(added) == len(missing) and all(pair in now for pair in wanted):
        logger.write("CALCULATION", "Added the default variables the result object '{}' did not select yet, for this "
                     "run: {}{}. They are removed again afterwards.".format(
                         object_name(result), _pairs_text(missing),
                         "" if len(missing) == len(wanted) else "; already selected: " + _pairs_text(
                             [pair for pair in wanted if pair not in missing])), 4, verbosity=LOG_DETAILED)
        return added
    if (selected_variables(result) or set()) & ASSESSED_VARIABLES:
        logger.write("CALCULATION", "Not every default variable could be added to the result object '{}' ({} missing: "
                     "{}); the run goes on with what it selects: {}.".format(
                         object_name(result), len(missing) - len(added), _pairs_text(missing[len(added):]),
                         monitor_text(result)), 4, "WARNING")
        return added
    left = [object_name(monitor) for monitor in added if not guard.delete(monitor)]
    raise RecordingError(
        "The result object '{}' of the quasi-dynamic simulation selects none of the variables Outage Assessment "
        "assesses ({}), and Outage Assessment could not add the default variables to it. No calculation into it "
        "was started.".format(object_name(result), ", ".join(sorted(ASSESSED_VARIABLES))),
        details=["Bound result object: " + object_key(result), "Its variable selection: " + monitor_text(result)]
        + (["Added variable sets that could not be removed: " + ", ".join(left)] if left else []),
        hint="The result object may lie where the script has no write access. Open ComStatsim > Result Variables, "
             "press 'Add default variables', then run Outage Assessment again.")


def _pairs_text(pairs):
    """'ElmLne c:loading, ElmTerm m:u'."""
    return ", ".join("{} {}".format(kind, variable) for kind, variable in pairs)


def recorded_variables(elmres):
    """{variable: columns} a result object holds, or None when it cannot be loaded."""
    try:
        elmres.Load()
        counted = {}
        for column in range(int(elmres.GetNumberOfColumns())):
            variable = str(elmres.GetVariable(column))
            counted[variable] = counted.get(variable, 0) + 1
        return counted
    except Exception:
        return None


def recorded_text(counted, limit=10):
    if counted is None:
        return "not readable (Load or GetVariable failed)"
    if not counted:
        return "no column"
    ordered = sorted(counted.items(), key=lambda entry: (entry[0] not in ASSESSED_VARIABLES, -entry[1], entry[0]))
    text = ", ".join("{} x{}".format(variable, number) for variable, number in ordered[:limit])
    return "{} column(s): {}{}".format(sum(counted.values()), text,
                                       " and {} more variable(s)".format(len(ordered) - limit) if len(ordered) > limit else "")


def check_recording(snapshot, produced, qds, case_id, logger):
    """Right after the first run: does its kept result object record what Outage Assessment assesses? Else stop at once.

    `produced` is the result object PowerFactory wrote the run into and
    `snapshot` Outage Assessment' copy of it. Without the assessed variables every
    further run would be wasted; the error names what both record and the
    variable selection of the QDS result object.
    """
    counted = recorded_variables(snapshot)
    assessed = {variable: number for variable, number in (counted or {}).items() if variable in ASSESSED_VARIABLES}
    logger.detail("Recorded in '{}': {}.".format(object_name(snapshot), recorded_text(counted)), verbosity=LOG_DETAILED)
    release = getattr(snapshot, 'Release', None)
    if callable(release):
        try:
            release()
        except Exception:
            pass
    if assessed:
        return
    produced_counted = recorded_variables(produced) if produced is not None else None
    if any(variable in ASSESSED_VARIABLES for variable in produced_counted or {}):
        cause = ("PowerFactory's result object records the assessed variables, its copy does not: the copy lost them.")
        hint = "Send this report; the copy of a calculated result object is then not complete."
    else:
        cause = ("The variable selection of the quasi-dynamic simulation's result object contains none of the assessed "
                 "variables.")
        hint = "Open ComStatsim > Result Variables and select {}, then run Outage Assessment again.".format(
            "c:loading for lines and transformers" + (" and m:u for terminals" if voltages_assessed() else ""))
    raise RecordingError(
        "{} was calculated, but its kept result object '{}' records none of the variables Outage Assessment assesses ({}). "
        "Every further run would record the same, so Outage Assessment stopped after the first run.".format(
            case_id, object_name(snapshot), ", ".join(sorted(ASSESSED_VARIABLES))),
        details=["Kept result object (copy made after the run): {} ({})".format(object_name(snapshot), object_key(snapshot)),
                 "Recorded in the kept result object: " + recorded_text(counted),
                 "Result object '{}' wrote the run into: {} ({})".format(object_name(qds), object_name(produced), object_key(produced)),
                 "Recorded there: " + recorded_text(produced_counted),
                 "Its variable selection: " + monitor_text(produced),
                 "Probable cause: " + cause],
        hint=hint)
