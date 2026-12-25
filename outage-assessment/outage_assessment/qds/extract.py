"""Reading the time series of a quasi-dynamic simulation."""

from __future__ import annotations

import time
from array import array

from .. import state as run_state
from ..config import CLASS_CATEGORIES, NONCONVERGED_VARIABLE, RESULT_SERIES_BYTES, VARIABLES
from ..values import (
    format_time, is_absolute_time_axis, memory_text, normalize_time_unit, time_in_hours, unique_time_labels)
from ..settings import current_setting, setting_value, voltage_band, voltages_assessed
from ..pf.objects import (
    class_name, element_grid_name, element_location, grid_in_scope, grid_scope_text, is_dc_terminal, is_internal_node,
    nominal_voltage, object_id, object_key, object_name, voltage_level)
from ..pf.columns import (
    READ_CELLS, READ_CHECK, READ_COLUMNS, READ_CONVERT, READ_HEADERS, READ_SERVICE, read_column, time_column)
from ..core.series import array_statistics, value_array
from ..core.operation import row_runs
from .run_size import memory_problem


def result_category(obj, variable):
    for category in CLASS_CATEGORIES.get(class_name(obj), ()):
        if variable in VARIABLES[category]:
            return category
    return None


def collect_series(elmres, counters=None):
    """Read supported in-scope series from an already loaded ElmRes.

    Keep full-resolution arrays for assessment and sampled points for plots.
    Validate the time axis and result size before extracting series. The caller
    owns Load/Release; optional counters receive extraction diagnostics.
    """
    rows = int(elmres.GetNumberOfRows())
    columns = int(elmres.GetNumberOfColumns())
    if rows <= 0:
        raise RuntimeError('ElmRes contains no result rows.')
    if columns <= 0:
        raise RuntimeError('ElmRes contains no result columns.')
    t_column = time_column(elmres, columns, rows)
    try:
        time_unit = normalize_time_unit(elmres.GetUnit(t_column))
    except Exception as exc:
        raise RuntimeError('The ElmRes time-column unit could not be read: {}'.format(exc)) from exc
    if time_unit not in {'s', 'min', 'h', 'd'}:
        raise RuntimeError('The ElmRes time column has {}; Outage Assessment reads s, min, h or d only and does not '
                           'guess one.'.format("the unit '{}'".format(time_unit) if time_unit else 'no unit'))
    raw_times = []
    hours = []
    for row, raw in enumerate(read_column(elmres, t_column, rows)):
        if raw is None:
            raise RuntimeError('Invalid time value in ElmRes cell ({}, {}).'.format(row, t_column))
        raw_times.append(raw)
        hours.append(time_in_hours(raw, time_unit, row))
    if any((current <= previous for previous, current in zip(hours, hours[1:]))):
        raise RuntimeError('The ElmRes time axis is not strictly increasing.')
    absolute = is_absolute_time_axis(hours)
    origin = hours[0] if absolute else None
    if absolute:
        labels = unique_time_labels(hours)
        plot_times = [value - hours[0] for value in hours]
    else:
        labels = [format_time(raw, row, time_unit) for row, raw in enumerate(raw_times)]
        plot_times = list(hours)
    chosen = {}
    out_of_scope = 0
    grids = {}
    dc_nodes = set()
    internal_nodes = set()
    noconv_column = None
    recorded = {}  # what the result object records that Outage Assessment does not assess, for the error message
    # Without a grid selection every element is assessed, so its grid is not read at all.
    filtered = bool(current_setting('monitoring_grids'))
    by_class, by_variable = {}, {}
    scanning = time.monotonic()
    for column in range(columns):
        try:
            obj = elmres.GetObject(column)
            variable = str(elmres.GetVariable(column))
            category = result_category(obj, variable)
        except Exception:
            continue
        if column != t_column:
            kind = class_name(obj) or 'unknown'
            by_class[kind] = by_class.get(kind, 0) + 1
            by_variable[variable] = by_variable.get(variable, 0) + 1
        if variable == NONCONVERGED_VARIABLE and noconv_column is None:
            noconv_column = column
        if not category or variable not in VARIABLES[category]:
            if column != t_column:
                name = '{} {}'.format(class_name(obj) or 'unknown object', variable)
                recorded[name] = recorded.get(name, 0) + 1
            continue
        # Before the full path is fetched and before any value is read.
        if filtered:
            grid_name = element_grid_name(obj)
            in_scope = grid_in_scope(grid_name)
            counted = grids.setdefault(grid_name or '(no grid)', [0, in_scope])
            counted[0] += 1
            if not in_scope:
                out_of_scope += 1
                continue
        identity = object_key(obj)
        if category == 'voltage' and not voltages_assessed():
            continue
        if category == 'voltage' and is_dc_terminal(obj):
            dc_nodes.add(identity)
            continue
        if category == 'voltage' and is_internal_node(obj):
            internal_nodes.add(identity)
            continue
        key = (category, identity)
        priority = VARIABLES[category].index(variable)
        if key not in chosen or priority < chosen[key][0]:
            chosen[key] = (priority, column, obj, variable)
    run_state.RUN_STATS.part(READ_SERVICE, READ_HEADERS, time.monotonic() - scanning, columns)
    if counters is not None:
        counters['columns'], counters['rows'] = columns, rows
        counters['columns_by_class'], counters['columns_by_variable'] = by_class, by_variable
        counters['out_of_scope'] = out_of_scope
        counters['grids'] = {name: tuple(value) for name, value in grids.items()}
        counters['dc_nodes'] = len(dc_nodes)
        counters['internal_nodes'] = len(internal_nodes)
        counters['deenergized_nodes'] = 0
        counters['deenergized_steps'] = 0
        counters['dark_keys'] = set()
        counters['loading_gap_steps'] = 0
        counters['unvalued_branches'] = 0
        counters['partial_series'] = 0
    if not chosen and out_of_scope:
        raise RuntimeError(
            'No result series belongs to the assessed equipment ({}; {} series were out of scope). Grids in the '
            'result: {}. Choose one of these grids under "Equipment in the report" (step 3), or "Every grid" '
            'to assess every element.'.format(grid_scope_text(), out_of_scope, _grid_listing(grids)))
    needed = len(chosen) * (8 * rows + RESULT_SERIES_BYTES)
    problem = memory_problem(needed)
    if problem:
        raise RuntimeError('Reading this result object needs about {} for {} series x {} time steps, {}. Choose fewer '
                           'grids under "Equipment in the report" (step 3), or a shorter period or larger QDS step.'.format(
                               memory_text(needed), len(chosen), rows, problem))
    # Convergence comes from PowerFactory's flag only, never from the values: b:noconv not 0 is a load flow that did
    # not converge; a step whose flag has no value - or every step when the flag is not recorded - has an unknown
    # convergence. Both are left out of the assessment, no element has a value there.
    flagged, unknown = set(), set()
    if noconv_column is not None:
        for row, value in enumerate(read_column(elmres, noconv_column, rows)):
            if value is None:
                unknown.add(row)
            elif value != 0:
                flagged.add(row)
    else:
        unknown = set(range(rows))
    left_rows = sorted(flagged | unknown)
    left_out = len(left_rows)
    skip = bytearray(rows)
    for row in left_rows:
        skip[row] = 1
    series = []
    dark_series = 0
    energized = setting_value('energized_min_pu')
    # Rows where at least one line or transformer has a loading value; a converged row without any is a data problem
    # (counted and named), not a load flow that failed.
    valued = bytearray(rows)
    every_row_valued = False
    branches = 0
    # The Python share of the series loop: its time without the PowerFactory calls and the conversion of read_column.
    looping = time.monotonic()
    calls_before = sum(run_state.RUN_STATS.part_seconds(READ_SERVICE, name) for name in (READ_COLUMNS, READ_CELLS, READ_CONVERT))
    for (_, _), (_, column, obj, variable) in sorted(chosen.items()):
        values = []
        category = result_category(obj, variable)
        is_voltage = category == 'voltage'
        dark = missing = 0
        column_values = read_column(elmres, column, rows)
        # A value at every assessed step and no de-energised node: the column is the series, without the steps left
        # out. Those are filled for the check, so that one step without convergence does not slow every series down.
        for row in left_rows:
            column_values[row] = energized
        complete = None not in column_values and (not is_voltage or min(column_values) >= energized)
        for row in left_rows:
            column_values[row] = None
        if complete:
            values = column_values
            every_row_valued = every_row_valued or not is_voltage
        for row, value in enumerate(() if complete else column_values):
            if skip[row]:
                values.append(None)
                continue
            if is_voltage:
                if value is None or value < energized:
                    # A node an outage cuts off is reported as 0 or as NaN: both mean de-energised, no value.
                    value = None
                    dark += 1
            elif value is None:
                # No loading at this step: the branch is not in operation then (a time-dependent expansion or
                # switching stage) or the case cuts it off. No value, never 0; compared only where it has one.
                missing += 1
            else:
                valued[row] = 1
            values.append(value)
        if counters is not None:
            counters['deenergized_steps'] += dark
        if not is_voltage:
            if missing == len(values) - left_out:
                if counters is not None:
                    counters['unvalued_branches'] += 1
                    counters['dark_keys'].add(object_key(obj))
                continue
            branches += 1
            if counters is not None:
                counters['loading_gap_steps'] += missing
        if dark == len(values) - left_out:
            dark_series += 1
            if counters is not None:
                counters['deenergized_nodes'] += 1
                counters['dark_keys'].add(object_key(obj))
            continue
        try:
            unit = str(elmres.GetUnit(column) or '')
        except Exception:
            unit = ''
        if not unit:
            unit = 'p.u.' if category == 'voltage' else '%'
        nominal = nominal_voltage(obj)
        # Every time step stays available for the comparison with the
        # reference at the same instant; only the plot is sampled, and only
        # the plotted points are built as (label, time, value) tuples.
        array_values = array('d', values) if complete and not left_rows else value_array(values)
        gaps = row_runs(left_rows) if complete else row_runs(row for row, value in enumerate(values) if value is None)
        if gaps and counters is not None:
            counters['partial_series'] += 1
        series.append({
            'category': category,
            'object': obj,
            'key': object_key(obj),
            'element_id': object_id(obj),
            'element_name': object_name(obj),
            'location': element_location(obj),
            'voltage_level': voltage_level(obj),
            'nominal_kv': nominal,
            'limits': voltage_band(nominal) if category == 'voltage' else None,
            'variable_id': variable,
            'variable': 'Voltage magnitude' if category == 'voltage' else 'Loading',
            'unit': unit,
            'statistics': array_statistics(array_values, labels),
            'values': array_values,
            'gaps': gaps,
        })
    run_state.RUN_STATS.part(READ_SERVICE, READ_CHECK, time.monotonic() - looping - (
        sum(run_state.RUN_STATS.part_seconds(READ_SERVICE, name) for name in (READ_COLUMNS, READ_CELLS, READ_CONVERT)) - calls_before))
    # A converged step where no line or transformer has a loading value: the values stay as read (no value is no
    # measurement); the step is counted as a step without values and makes the result incomplete.
    unvalued = [row for row in range(rows) if not valued[row] and not skip[row]] if branches and not every_row_valued else []
    if counters is not None:
        counters['nonconverged_rows'] = sorted(flagged)
        counters['convergence_unknown_rows'] = sorted(unknown)
        counters['unvalued_rows'] = unvalued
        counters['nonconverged_flagged'] = len(flagged)
        counters['nonconverged_flag'] = noconv_column is not None
    if rows and len(flagged) == rows:
        raise RuntimeError('The load flow of the quasi-dynamic simulation converged at none of its {} time steps ({} '
                           'flagged by {}). Read the PowerFactory messages of the quasi-dynamic simulation.'.format(
                               rows, len(flagged), NONCONVERGED_VARIABLE))
    if rows and left_out == rows:
        raise RuntimeError('No time step of the quasi-dynamic simulation can be assessed: the convergence flag {} has '
                           'no value at {} of its {} time steps and {} are flagged as not converged. The result object '
                           'must record {} of the quasi-dynamic simulation; calculate the case again.'.format(
                               NONCONVERGED_VARIABLE, len(unknown), rows, len(flagged), NONCONVERGED_VARIABLE))
    if not series:
        raise RuntimeError(missing_series_message(recorded, dark_series))
    return (series, labels, plot_times, time_unit, absolute, origin)


def missing_series_message(recorded, dark_series=0):
    """Why a result object yields nothing to assess, and what the engineer can do about it."""
    needed = 'the loading of lines and transformers (c:loading or m:loading)'
    if voltages_assessed():
        needed += ' and the voltage of terminals (m:u or m:u1)'
    if dark_series:
        return ('The result object has no usable result: all {} recorded terminal voltages are 0 or not a number '
                '(de-energised) and no line or transformer loading is recorded. Outage Assessment needs {}. Check the study '
                'case and the network state of the quasi-dynamic simulation.'.format(dark_series, needed))
    ordered = sorted(recorded.items(), key=lambda entry: (-entry[1], entry[0]))
    found = ', '.join('{} ({} column{})'.format(name, count, '' if count == 1 else 's') for name, count in ordered[:8])
    if len(ordered) > 8:
        found += ' and {} more'.format(len(ordered) - 8)
    return ('The result object records none of the results Outage Assessment assesses. Outage Assessment needs {}. Recorded are: {}. '
            'Add these variables to the result variables of the quasi-dynamic simulation (ComStatsim, '
            '"Result Variables") or choose a study case that records them, then run Outage Assessment again.'.format(
                needed, found or 'no result variables at all'))


def _grid_listing(grids):
    ordered = sorted(grids.items(), key=lambda entry: (-entry[1][0], entry[0]))
    return '; '.join('{!r} ({} series)'.format(name, value[0]) for name, value in ordered[:8]) or 'none'
