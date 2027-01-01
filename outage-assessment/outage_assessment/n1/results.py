"""Reading the results of a contingency analysis."""

from __future__ import annotations

import math
import sys
from array import array

from .. import state as run_state
from ..pf import columns as pf_columns
from ..config import CLASS_CATEGORIES, N1_NONCONVERGED_VARIABLE
from ..values import finite_number
from ..runtime.errors import OutageAssessmentError
from ..settings import voltages_assessed
from ..pf.objects import (
    _contents, class_name, element_grid_name, element_in_scope, object_key, object_name, safe_attr)
from ..pf.columns import _is_sequence, _status_pair
from ..core.sweep_values import UNREADABLE, UNRECORDED, SweepValues, recorded_values


# ---------------------------------------------------------------------------
# n-1 and (n-1)' with the native contingency analysis
#
# ComSimoutage.Execute() runs the time sweep. With calcPeriod=4, startTime,
# endTime and stepSize/stepUnit define its time grid; studyTime is ignored.
# p_rescnt holds one ElmRes per study time (cnttime) with one row per
# contingency (GetObjectValue -> ComOutage) and one column per element and
# variable; GetValue code 3 means "not written, inside the recording limits".
# isPlannedOutages applies every planned outage that is not Ignored and whose
# window contains the study time, per study time; a contingency whose
# equipment such an outage already switches off has no row (NOT_APPLICABLE).
# ComOutage.outserv ("Not analysed") removes a contingency.
# ---------------------------------------------------------------------------
N1_COMMAND_CLASS = 'ComSimoutage'
N1_PLANNED_OPTION = 'isPlannedOutages'
N1_TIMES_ATTRIBUTE, N1_IGNORE_ATTRIBUTE = 'studyTime', 'bIgnoreTime'
# The time sweep as a period: with calcPeriod 4 PowerFactory 2026 calculates from startTime to endTime (exclusive)
# in steps of stepSize/stepUnit and ignores studyTime. Outage Assessment writes that period.
N1_PERIOD_ATTRIBUTE, N1_PERIOD_MODE = 'calcPeriod', 4
N1_RESULT_ATTRIBUTE = 'p_rescnt'
N1_VARIABLES = {'loading': ('c:loading',), 'voltage': ('m:u',)}
# Recording limits of the ComSimoutage: below loadmax, and inside vlmin..vlmax, nothing is written (code 3).
N1_RECORDING_LIMITS = {'loading': ('loadmax',), 'voltage': ('vlmin', 'vlmax')}
CODE_NOT_RECORDED = 3
# GetColumnValues holds 1e35 in a cell without a value; from here on a bulk entry is checked with GetValue.
N1_NO_VALUE = 1e30


def _recording_limits(command):
    """The recording limits of the contingency analysis, None where not readable."""
    found = {}
    for quantity, attributes in N1_RECORDING_LIMITS.items():
        values = [finite_number(safe_attr(command, attribute)) for attribute in attributes]
        found[quantity] = None if any(value is None for value in values) else tuple(values)
    return found


def read_n1_results(source, in_scope=element_in_scope, recording_limits=None):
    """{study time: SweepValues} plus the element and contingency names.

    The values read like {(contingency key, element key, quantity): value or None}; None marks code 3, a value inside
    the recording limits. Only the
    variables of N1_VARIABLES of elements in scope are read; `outside_scope` says that there are others. Cells that are
    neither written nor marked code 3 go into `absent` by study time; they
    remain distinguishable from unrecorded values (no artificial zero). `uncalculated` holds the study times
    PowerFactory failed at.
    """
    found = {
        'times': {},
        'elements': {},
        'contingencies': {},
        'categories': {},
        'nominal_kv': {},
        'grids': {},
        'present': {},
        'absent': {},
        'uncalculated': {},
    }
    from_command = class_name(source) == N1_COMMAND_CLASS
    result = safe_attr(source, N1_RESULT_ATTRIBUTE) if from_command else source
    subs = [item for item in (_contents(result, '*.ElmRes') if result is not None else []) if class_name(item) == 'ElmRes']
    wanted, layouts = n1_wanted_variables(), {}
    for sub in run_state.with_progress(subs, 'reading the n-1 results'):
        moment = finite_number(safe_attr(sub, 'cnttime'))
        if moment is None or moment in found['times']:
            raise OutageAssessmentError('The n-1 result contains an invalid or duplicate study time.')
        present, values, absent = _read_n1_sub(sub, wanted, in_scope, found, layouts)
        found['times'][moment] = values
        found['present'][moment] = present
        found['absent'][moment] = absent
    found['recording_limits'] = _recording_limits(source) if from_command else (recording_limits or {})
    return found


def n1_wanted_variables():
    """{result variable: quantity} of the n-1 quantities that are assessed."""
    return {variable: quantity for quantity, variables in N1_VARIABLES.items()
            if quantity != 'voltage' or voltages_assessed() for variable in variables}


class _Layout:
    """Which columns of a sub-result hold the assessed values and the convergence flag.

    `columns` = [(column, key, quantity)] in scope, `variables` = {column: (variable, object key)} of every wanted column,
    also of those outside the scope.
    """

    def __init__(self, columns, variables, flag):
        self.columns, self.variables, self.flag = columns, variables, flag
        self.names = tuple((key, quantity) for _column, key, quantity in columns)

    def fits(self, sub):
        """Whether `sub` holds the same variables of the same objects in these columns."""
        if str(sub.GetVariable(self.flag)) != N1_NONCONVERGED_VARIABLE:
            return False
        for column, (variable, key) in self.variables.items():
            if str(sub.GetVariable(column)) != variable:
                return False
            obj = sub.GetObject(column)
            if obj is None or object_key(obj) != key:
                return False
        return True


def _layout_of(sub, wanted, in_scope, meta, layouts):
    """The layout of a sub-result: one of `layouts` ({number of columns: [_Layout]}) that fits, else searched for.

    The sub-results of one sweep are built alike, with hundreds of columns of which a few are read; asking for the object
    of every column at every study time takes longer than reading the values. A layout without the convergence flag is
    not reused: a flag that appears later must not be missed.
    """
    count = int(sub.GetNumberOfColumns())
    known = layouts.setdefault(count, [])
    for place, layout in enumerate(known):
        if layout.fits(sub):
            known.insert(0, known.pop(place))       # the next study time is most likely built the same
            return layout
    columns, variables, flag = [], {}, None
    for column in range(count):
        variable = str(sub.GetVariable(column))
        if flag is None and variable == N1_NONCONVERGED_VARIABLE:
            flag = column
        quantity = wanted.get(variable)
        obj = sub.GetObject(column) if quantity is not None else None
        if obj is None:
            continue
        key = object_key(obj)
        variables[column] = variable, key
        if not in_scope(obj):
            meta['outside_scope'] = True
            continue
        if key not in meta['elements']:
            meta['elements'][key] = object_name(obj)
            meta['categories'][key] = 'voltage' if quantity == 'voltage' else (
                CLASS_CATEGORIES.get(class_name(obj)) or ('line',))[0]
            meta.setdefault('grids', {})[key] = element_grid_name(obj)
            if quantity == 'voltage':
                meta['nominal_kv'][key] = finite_number(safe_attr(obj, 'uknom'))
        columns.append((column, key, quantity))
    layout = _Layout(columns, variables, flag)
    if flag is not None:
        known.insert(0, layout)
    return layout


def _read_n1_sub(sub, wanted, in_scope, meta, layouts):
    """One sub-result (one study time): (contingencies with a row, SweepValues, unreadable cells).

    Cells that could not be read at all are returned as unreadable keys, never as values. Element and
    contingency names, categories, nominal voltages and grids go into `meta`
    the first time an object is seen. `layouts` is shared by the sub-results of one sweep (_layout_of).
    """
    present, absent = set(), set()
    try:
        sub.Load()
        layout = _layout_of(sub, wanted, in_scope, meta, layouts)
        rows = int(sub.GetNumberOfRows())

        def outage_of(row):
            code, outage = _status_pair(sub.GetObjectValue(row))
            return code, outage, object_key(outage) if code == 0 and outage is not None else None

        # PowerFactory 2026 puts the base case (no outage) into row 0 and repeats the last contingency in a
        # trailing row. Both can be empty like any row whose values lie inside the recording limits.
        code, outage, _key = outage_of(0) if rows > 1 else (None, None, None)
        has_base = code == 0 and outage is None
        first = 1 if has_base else 0
        # The base case is not read; only a trailing row directly behind it is compared with it.
        begin = first if rows > 2 else 0
        cells = [_n1_column(sub, column, rows, begin) for column, _key, _quantity in layout.columns]

        def adds_nothing():
            """True when no cell of the last row holds a value that the row before it does not hold."""
            return all(column[-1] in (UNRECORDED, UNREADABLE) or (len(column) > 1 and column[-1] == column[-2])
                       for column in cells)

        contingencies = []
        for row in range(first, rows):
            code, outage, contingency = outage_of(row)
            # Without any contingency (a screening that found nothing) the trailing row repeats none.
            if has_base and row == rows - 1 and (
                    contingency is None or contingencies and contingency == contingencies[-1]) and adds_nothing():
                break
            if contingency is None or contingency in present:
                raise OutageAssessmentError(
                    'The n-1 result contains an unreadable or duplicate contingency row (row {} of {}, code {}, '
                    'object {}).'.format(row, rows, code, object_name(outage) if outage is not None else 'none'))
            contingency = sys.intern(contingency)       # one text for all study times, here and when handed over
            meta['contingencies'].setdefault(contingency, object_name(outage))
            present.add(contingency)
            contingencies.append(contingency)
        cells = [column[first - begin:first - begin + len(contingencies)] for column in cells]
        # PowerFactory leaves every cell of a contingency that did not converge unrecorded, which alone reads like
        # "inside the recording limits". Only its flag tells them apart; an unreadable flag counts as not converged.
        failed = [] if layout.flag is None else [
            place for place in range(len(contingencies))
            if _status_pair(sub.GetValue(first + place, layout.flag)) != (0, 0)]
        # A study time PowerFactory failed at has a sub-result all the same: an empty one, or one whose base case did
        # not converge. A screening that found nothing critical has a converged base case.
        if len(failed) == len(contingencies) and (not rows or has_base and layout.flag is not None and _status_pair(
                sub.GetValue(0, layout.flag)) != (0, 0)):
            meta.setdefault('uncalculated', {})[finite_number(safe_attr(sub, 'cnttime'))] = True
        if failed:
            meta.setdefault('nonconverged', {})[finite_number(safe_attr(sub, 'cnttime'))] = {
                contingencies[place] for place in failed}
        for (key, quantity), column in zip(layout.names, cells):
            for place in failed:
                column[place] = UNREADABLE
            if UNREADABLE in column:
                absent.update((contingencies[place], key, quantity)
                              for place, value in enumerate(column) if value == UNREADABLE)
    finally:
        try:
            sub.Release()
        except Exception:
            pass
    return present, SweepValues(tuple(contingencies), layout.names, cells), absent


class LoadedSweep:
    """n-1 data already read by read_n1_results/load_n1, offered one study time at a time (times, read, meta).

    Code 3 cells (None, inside the recording limits) are left out; only the
    study times of the data exist.
    """

    def __init__(self, data):
        self._data = data
        self.times = sorted(data['times'])
        self.meta = {name: data.get(name) or {} for name in ('elements', 'contingencies', 'categories', 'nominal_kv', 'grids')}
        self.recording_limits = data.get('recording_limits') or {}
        self.nonconverged = data.get('nonconverged') or {}

    def read(self, moment):
        values = self._data['times'].get(moment) or {}
        present = self._data.get('present', {}).get(moment)
        if present is None:
            present = {key[0] for key in values}
        absent = set(self._data.get('absent', {}).get(moment) or ())
        return set(present), recorded_values(values), absent


def _n1_column(sub, column, rows, first=0):
    """The cells of one column from row `first` on as array('d'): a value, UNRECORDED (code 3) or UNREADABLE.

    The whole column comes in one GetColumnValues call. A positive entry below
    N1_NO_VALUE is a value. Every other entry can be a measured zero, an
    unrecorded sparse cell or a cell without a value (PowerFactory holds 1e35
    there), so only those cells are read one by one for their native codes.
    Without a usable bulk read every cell is read.
    """
    found, doubtful = None, range(rows - first)
    vector = pf_columns.COLUMN_BUFFER
    if vector is not None:
        try:
            code = finite_number(sub.GetColumnValues(vector, column))
            bulk = safe_attr(vector, 'V')
        except Exception:
            code, bulk = None, None
        if code == 0.0 and _is_sequence(bulk) and len(bulk) == rows:
            bulk = bulk[first:]
            if set(map(type, bulk)) <= {float}:
                found = array('d', bulk)
            else:
                numbers = map(finite_number, bulk)
                found = array('d', (UNREADABLE if number is None else number for number in numbers))
            # Built-in functions over the whole column: own loops are slow inside PowerFactory. NaN shows in the sum.
            if found and 0.0 < min(found) and max(found) < N1_NO_VALUE and not math.isnan(sum(found)):
                doubtful = ()
            else:
                doubtful = [row for row, number in enumerate(found) if not 0.0 < number < N1_NO_VALUE]
            run_state.RUN_STATS.count('columns_bulk')
    if found is None:
        found = array('d', bytes(8 * (rows - first)))
    if doubtful:
        run_state.RUN_STATS.count('values_cellwise', len(doubtful))
    for row in doubtful:
        code, value = _status_pair(sub.GetValue(first + row, column))
        number = finite_number(value) if code == 0 else None
        found[row] = number if number is not None else UNRECORDED if code == CODE_NOT_RECORDED else UNREADABLE
    return found
