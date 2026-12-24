"""Reading the results of a contingency analysis."""

from __future__ import annotations

from .. import state as run_state
from ..pf import columns as pf_columns
from ..config import CLASS_CATEGORIES, N1_NONCONVERGED_VARIABLE
from ..values import finite_number
from ..runtime.errors import OutageAssessmentError
from ..settings import voltages_assessed
from ..pf.objects import (
    _contents, class_name, element_grid_name, element_in_scope, object_key, object_name, safe_attr)
from ..pf.columns import _is_sequence, _status_pair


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
    """{study time: {(contingency key, element key, quantity): value or None}} plus the element and contingency names.

    None marks code 3, a value inside the recording limits. Only the
    variables of N1_VARIABLES of elements in scope are read; `outside_scope` says that there are others. Cells that are
    neither written nor marked code 3 go into `absent` by study time; they
    remain distinguishable from unrecorded values (no artificial zero).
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
    }
    from_command = class_name(source) == N1_COMMAND_CLASS
    result = safe_attr(source, N1_RESULT_ATTRIBUTE) if from_command else source
    subs = [item for item in (_contents(result, '*.ElmRes') if result is not None else []) if class_name(item) == 'ElmRes']
    wanted = n1_wanted_variables()
    for sub in subs:
        moment = finite_number(safe_attr(sub, 'cnttime'))
        if moment is None or moment in found['times']:
            raise OutageAssessmentError('The n-1 result contains an invalid or duplicate study time.')
        present, values, absent = _read_n1_sub(sub, wanted, in_scope, found, keep_unrecorded=True)
        found['times'][moment] = values
        found['present'][moment] = present
        found['absent'][moment] = absent
    found['recording_limits'] = _recording_limits(source) if from_command else (recording_limits or {})
    return found


_ABSENT = object()


def n1_wanted_variables():
    """{result variable: quantity} of the n-1 quantities that are assessed."""
    return {variable: quantity for quantity, variables in N1_VARIABLES.items()
            if quantity != 'voltage' or voltages_assessed() for variable in variables}


def _read_n1_sub(sub, wanted, in_scope, meta, keep_unrecorded=False):
    """One sub-result (one study time): (contingencies with a row, values, unreadable cells).

    `values` maps (contingency, element, quantity) to the value; with
    `keep_unrecorded` a value inside the recording limits (code 3) is kept as
    None, otherwise it is left out and stands for itself (the streaming path
    counts such cells without storing them). Cells that could not be read at
    all are returned as unreadable keys, never as values. Element and
    contingency names, categories, nominal voltages and grids go into `meta`
    the first time an object is seen.
    """
    values, present, absent = {}, set(), set()
    try:
        sub.Load()
        columns = []
        for column in range(int(sub.GetNumberOfColumns())):
            obj = sub.GetObject(column)
            quantity = wanted.get(str(sub.GetVariable(column)))
            if obj is None or quantity is None:
                continue
            if not in_scope(obj):
                meta['outside_scope'] = True
                continue
            key = object_key(obj)
            if key not in meta['elements']:
                meta['elements'][key] = object_name(obj)
                meta['categories'][key] = 'voltage' if quantity == 'voltage' else (
                    CLASS_CATEGORIES.get(class_name(obj)) or ('line',))[0]
                meta.setdefault('grids', {})[key] = element_grid_name(obj)
                if quantity == 'voltage':
                    meta['nominal_kv'][key] = finite_number(safe_attr(obj, 'uknom'))
            columns.append((column, key, quantity))
        rows = int(sub.GetNumberOfRows())
        contingencies = []
        def outage_of(row):
            code, outage = _status_pair(sub.GetObjectValue(row))
            return code, outage, object_key(outage) if code == 0 and outage is not None else None

        def adds_nothing(row):
            """True when no cell of `row` holds a value that the row before it does not hold."""
            for column, _key, _quantity in columns:
                code, value = _status_pair(sub.GetValue(row, column))
                if code == 0 and _status_pair(sub.GetValue(row - 1, column)) != (0, value):
                    return False
            return True

        # PowerFactory 2026 puts the base case (no outage) into row 0 and repeats the last contingency in a
        # trailing row. Both can be empty like any row whose values lie inside the recording limits.
        code, outage, _key = outage_of(0) if rows > 1 else (None, None, None)
        has_base = code == 0 and outage is None
        for row in range(rows):
            if has_base and row == 0:
                contingencies.append(None)
                continue
            code, outage, contingency = outage_of(row)
            # Without any contingency (a screening that found nothing) the trailing row repeats none.
            if has_base and row == rows - 1 and contingency is None and adds_nothing(row):
                contingencies.append(None)
                continue
            if has_base and row == rows - 1 and row > 1 and contingency in present and (
                    contingency == contingencies[-1]) and adds_nothing(row):
                contingencies.append(None)
                continue
            if contingency is None or contingency in present:
                raise OutageAssessmentError(
                    'The n-1 result contains an unreadable or duplicate contingency row (row {} of {}, code {}, '
                    'object {}).'.format(row, rows, code, object_name(outage) if outage is not None else 'none'))
            meta['contingencies'].setdefault(contingency, object_name(outage))
            present.add(contingency)
            contingencies.append(contingency)
        # PowerFactory leaves every cell of a contingency that did not converge unrecorded, which alone reads like
        # "inside the recording limits". Only its flag tells them apart; an unreadable flag counts as not converged.
        flag = next((column for column in range(int(sub.GetNumberOfColumns()))
                     if str(sub.GetVariable(column)) == N1_NONCONVERGED_VARIABLE), None)
        failed = set()
        if flag is not None:
            for row, contingency in enumerate(contingencies):
                if contingency is not None and _status_pair(sub.GetValue(row, flag)) != (0, 0):
                    failed.add(contingency)
        if failed:
            meta.setdefault('nonconverged', {})[finite_number(safe_attr(sub, 'cnttime'))] = failed
        for column, key, quantity in columns:
            for row, value in enumerate(_n1_column(sub, column, rows, quantity)):
                contingency = contingencies[row]
                if contingency is None:
                    continue
                if value is _ABSENT or contingency in failed:
                    absent.add((contingency, key, quantity))
                elif value is not None or keep_unrecorded:
                    values[(contingency, key, quantity)] = value
    finally:
        try:
            sub.Release()
        except Exception:
            pass
    return present, values, absent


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

    def read(self, moment):
        values = self._data['times'].get(moment) or {}
        present = self._data.get('present', {}).get(moment)
        if present is None:
            present = {key[0] for key in values}
        absent = set(self._data.get('absent', {}).get(moment) or ())
        return set(present), {key: value for key, value in values.items() if value is not None}, absent


def _n1_column(sub, column, rows, quantity='loading'):
    """One column of an n-1 sub-result: a value, None for code 3 (inside the recording limits) or _ABSENT.

    The whole column comes in one GetColumnValues call. A positive entry below
    N1_NO_VALUE is a value. Every other entry can be a measured zero, an
    unrecorded sparse cell or a cell without a value (PowerFactory holds 1e35
    there), so only those cells are read one by one for their native codes.
    Without a usable bulk read every cell is read.
    """
    found, doubtful = [None] * rows, range(rows)
    vector = pf_columns.COLUMN_BUFFER
    if vector is not None:
        try:
            code = finite_number(sub.GetColumnValues(vector, column))
            bulk = safe_attr(vector, 'V')
        except Exception:
            code, bulk = None, None
        if code == 0.0 and _is_sequence(bulk) and len(bulk) == rows:
            found = [finite_number(value) for value in bulk]
            doubtful = [row for row, number in enumerate(found)
                        if number is None or not 0.0 < number < N1_NO_VALUE]
            run_state.RUN_STATS.count('columns_bulk')
    if doubtful:
        run_state.RUN_STATS.count('values_cellwise', len(doubtful))
    for row in doubtful:
        code, value = _status_pair(sub.GetValue(row, column))
        found[row] = (finite_number(value) if code == 0 and finite_number(value) is not None
                      else None if code == CODE_NOT_RECORDED else _ABSENT)
    return found
