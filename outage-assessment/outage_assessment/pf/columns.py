"""Reading whole result columns through one shared IntVec."""

from __future__ import annotations

import math
import time

from .. import state as run_state
from ..values import finite_number
from .objects import class_name, delete_object, safe_attr


def result_value(elmres, row, column):
    """Read one finite result value; read errors and nonzero cell codes return None."""
    try:
        raw = elmres.GetValue(row, column)
    except Exception:
        return None
    if isinstance(raw, (tuple, list)):
        if len(raw) < 2:
            return None
        error_code = finite_number(raw[0])
        if error_code is None or error_code != 0.0:
            return None
        raw = raw[1]
    return finite_number(raw)


def time_column(elmres, column_count, row_count):
    candidates = ('b:tnow', 't', 'time')
    inspected = []
    for column in range(column_count):
        try:
            variable = str(elmres.GetVariable(column)).lower()
        except Exception:
            continue
        inspected.append(variable)
        if variable in candidates:
            return column
    for candidate in candidates:
        try:
            column = elmres.FindColumn(candidate)
            if isinstance(column, int) and column >= 0:
                return column
        except Exception:
            pass
    scale_rows = [0] if row_count == 1 else [0, row_count - 1]
    scale_values = [result_value(elmres, row, -1) for row in scale_rows]
    if all(value is not None for value in scale_values):
        if len(scale_values) == 1 or scale_values[1] > scale_values[0]:
            return -1
    variables = ', '.join(inspected) if inspected else 'unreadable'
    raise RuntimeError(
        'ElmRes exposes neither an explicit time column (b:tnow, t or time) '
        'nor a readable implicit time scale at column -1. Inspected result '
        'variables: {}.'.format(variables))


# An IntVec that ElmRes.GetColumnValues(vector, column) fills with a whole column in one call; without it
# every value is one GetValue call. Created in the running ComPython for the run and deleted afterwards.
COLUMN_BUFFER = None
COLUMN_BUFFER_NAME = 'OutageAssessment_column_buffer'


def open_column_buffer(app):
    """Create the IntVec for column reads; None (cell by cell) when that is not possible.

    In the active study case first: the run writes its result objects there anyway, while the script may lie in a
    folder without write access (a shared or read-only project). The running script is the fallback.
    """
    global COLUMN_BUFFER
    COLUMN_BUFFER = None
    for owner in (_active_study_case(app), _current_script(app)):
        try:
            vector = owner.CreateObject('IntVec', COLUMN_BUFFER_NAME) if owner is not None else None
        except Exception:
            vector = None
        if class_name(vector) == 'IntVec':
            COLUMN_BUFFER = vector
            break
    return COLUMN_BUFFER


def _active_study_case(app):
    try:
        return app.GetActiveStudyCase()
    except Exception:
        return None


def _current_script(app):
    try:
        return app.GetCurrentScript()
    except Exception:
        return None


def close_column_buffer():
    """Delete the IntVec of open_column_buffer; False when it stays in the project."""
    global COLUMN_BUFFER
    vector, COLUMN_BUFFER = COLUMN_BUFFER, None
    return vector is None or delete_object(vector)


# The parts of reading a result object, shown below READ_SERVICE in the run summary.
READ_SERVICE = 'read QDS results (ElmRes)'
READ_HEADERS = 'column headers and grids (PowerFactory calls)'
READ_COLUMNS = 'GetColumnValues (PowerFactory calls)'
READ_CELLS = 'GetValue cell by cell (PowerFactory calls, slow)'
READ_CONVERT = 'convert values (Python)'
READ_CHECK = 'check values, gaps and statistics (Python)'


def read_column(elmres, column, rows, buffer=None):
    """All `rows` values of one column: one GetColumnValues call into the IntVec, else one GetValue per cell."""
    vector = buffer if buffer is not None else COLUMN_BUFFER
    if vector is not None:
        started = time.monotonic()
        try:
            code = finite_number(elmres.GetColumnValues(vector, column))
            values = safe_attr(vector, 'V')
        except Exception:
            code, values = None, None
        run_state.RUN_STATS.part(READ_SERVICE, READ_COLUMNS, time.monotonic() - started)
        if code == 0.0 and _is_sequence(values):
            if len(values) != rows:
                raise RuntimeError('ElmRes column {} returned {} values instead of {}.'.format(column, len(values), rows))
            run_state.RUN_STATS.count('columns_bulk')
            started = time.monotonic()
            # The usual column holds finite floats only and is taken as it is, without a call per value.
            if set(map(type, values)) <= {float} and all(map(math.isfinite, values)):
                converted = list(values)
            else:
                converted = [finite_number(value) for value in values]
            run_state.RUN_STATS.part(READ_SERVICE, READ_CONVERT, time.monotonic() - started)
            return converted
    run_state.RUN_STATS.count('values_cellwise', rows)
    started = time.monotonic()
    found = [result_value(elmres, row, column) for row in range(rows)]
    run_state.RUN_STATS.part(READ_SERVICE, READ_CELLS, time.monotonic() - started, rows)
    return found


def _is_sequence(value):
    return isinstance(value, (list, tuple))


def _status_pair(returned):
    """(code, value) of a PowerFactory [error, value] return, else (None, None)."""
    if isinstance(returned, (list, tuple)) and len(returned) >= 2:
        code = finite_number(returned[0])
        return (None if code is None else int(code)), returned[1]
    return None, None
