"""Checking the report tables against the data contract and writing them to PowerFactory."""

from __future__ import annotations

import time

from .. import state as run_state
from ..config import HOST_TABLE_PREFIX, PUBLICATION_LOG_INTERVAL_SECONDS
from ..contract import FIELD_TYPES, REQUIRED_FIELDS, TABLES, UNPUBLISHED_FIELDS
from ..values import finite_number
from ..state import timed
from ..pf.objects import class_name


def _place(where):
    return '{} row {}.{}'.format(*where)


def coerce_value(value, kind, where):
    """`value` as the declared type; an error names the cell `where` = (table, row, field)."""
    if value is None:
        return None
    if kind == 'string':
        return str(value)
    if type(value) is bool:
        raise ValueError(_place(where) + ': boolean is not a numeric value')
    if kind == 'integer':
        numeric = finite_number(value)
        if numeric is None or not numeric.is_integer():
            raise ValueError(_place(where) + ': invalid integer ' + repr(value))
        result = int(numeric)
        if not -2 ** 31 <= result < 2 ** 31:
            raise ValueError(_place(where) + ': integer outside 32-bit range')
        return result
    if kind == 'number':
        result = finite_number(value)
        if result is None:
            raise ValueError(_place(where) + ': invalid finite number ' + repr(value))
        return result
    raise ValueError(_place(where) + ': unsupported type ' + repr(kind))


def api_error_code(value):
    if value is None:
        return None
    if isinstance(value, (tuple, list)):
        value = value[0] if value else None
    code = finite_number(value)
    if code is None or code == 0.0:
        return None
    return code


@timed("check report tables")
def validate_payload(payload):
    expected = {name for name, _ in TABLES}
    if set(payload) != expected:
        raise ValueError('Internal table declaration and payload do not match.')
    if set(REQUIRED_FIELDS) != expected:
        raise ValueError('Required-field declaration does not cover all tables.')
    for name, fields in TABLES:
        rows = payload[name]
        if not isinstance(rows, list):
            raise ValueError(name + ': rows must be a list')
        if name == 'ScriptedReportMeta' and len(rows) != 1:
            raise ValueError(name + ': exactly one row is required')
        field_names = {field for field, _ in fields} | set(UNPUBLISHED_FIELDS.get(name, ()))
        required = REQUIRED_FIELDS[name]
        checks = [(field, kind, field in required) for field, kind in fields]
        for index, row in enumerate(rows):
            if not row.keys() <= field_names:
                raise ValueError(name + ': unknown fields ' + repr(sorted(set(row) - field_names)))
            for field, kind, needed in checks:
                value = row.get(field)
                # Most cells are texts that need no change; the place of a cell is only written out for an error.
                if value is not None and not (kind == 'string' and type(value) is str):
                    value = row[field] = coerce_value(value, kind, (name, index, field))
                if needed:
                    if value is None:
                        raise ValueError(_place((name, index, field)) + ': required field is missing')
                    if kind == 'string' and not value.strip():
                        raise ValueError(_place((name, index, field)) + ': required text is empty')


def _check(returned, context):
    code = api_error_code(returned)
    if code is not None:
        raise RuntimeError('{} returned error code {:g}'.format(context, code))


def publish_report(report, payload, log=None):
    started = time.monotonic()
    last_message = started

    def emit(message):
        nonlocal last_message
        if log:
            log(message)
        last_message = time.monotonic()

    def heartbeat(phase, table, completed, total, unit, rows=None):
        # Stay on the PowerFactory thread. A blocking API call must return
        # before progress can be reported; this is not a background timer.
        if not log:
            return
        now = time.monotonic()
        if now - last_message < PUBLICATION_LOG_INTERVAL_SECONDS:
            return
        row_progress = '{} / {} rows complete; '.format(*rows) if rows else ''
        emit('Publication heartbeat: {} [{}]; {}{} / {} {}; '
             '{:.1f}s since publication started.'.format(
                 table, phase, row_progress, completed, total, unit,
                 now - started))

    emit('Validating report tables before publication.')
    validate_payload(payload)
    emit('Report table validation completed in {:.1f}s.'.format(
        time.monotonic() - started))
    if report is None or class_name(report) != 'IntReport':
        raise RuntimeError('Run this ComPython as a child of an IntReport.')
    for method in ('Reset', 'CreateTable', 'CreateField', 'SetValue'):
        if not callable(getattr(report, method, None)):
            raise RuntimeError('IntReport is missing method ' + method)
    cell_counts = {
        name: sum(row.get(field) is not None
                  for row in payload[name] for field, _ in fields)
        for name, fields in TABLES
    }
    total_cells = sum(cell_counts.values())
    total_rows = sum(len(rows) for rows in payload.values())
    emit('Publishing {} validated report tables: {} rows, {} cell writes. '
         'Progress interval: {:g}s between API calls; a blocking call can '
         'delay the next message.'.format(
             len(TABLES), total_rows, total_cells,
             PUBLICATION_LOG_INTERVAL_SECONDS))
    context = 'Reset'
    try:
        emit('Resetting report database.')
        reset_started = time.monotonic()
        with run_state.RUN_STATS.measure("empty the report"):
            report.Reset()
        emit('Report database reset completed in {:.1f}s.'.format(
            time.monotonic() - reset_started))
        for table_index, (name, fields) in enumerate(TABLES, 1):
            if not name.startswith(HOST_TABLE_PREFIX):
                raise ValueError('Table lacks host prefix: ' + name)
            native_name = name[len(HOST_TABLE_PREFIX):]
            row_count = len(payload[name])
            cell_count = cell_counts[name]
            emit('Table {}/{}: {} -> {}: {} rows, {} cell writes; '
                 'creating table.'.format(
                     table_index, len(TABLES), native_name, name,
                     row_count, cell_count))
            table_started = time.monotonic()
            with run_state.RUN_STATS.measure("create report tables"):
                context = 'CreateTable({})'.format(native_name)
                _check(report.CreateTable(native_name), context)
                emit('Table {} created in {:.1f}s; creating {} fields.'.format(
                    native_name, time.monotonic() - table_started, len(fields)))
                fields_started = time.monotonic()
                for field_index, (field, kind) in enumerate(fields, 1):
                    context = 'CreateField({}.{})'.format(native_name, field)
                    _check(report.CreateField(native_name, field, FIELD_TYPES[kind]), context)
                    heartbeat('CREATE FIELDS', native_name, field_index,
                              len(fields), 'fields')
            emit('Table {} fields created in {:.1f}s; writing {} cells.'.format(
                native_name, time.monotonic() - fields_started, cell_count))
            write_started = time.monotonic()
            written = 0
            set_value, names = report.SetValue, [field for field, _ in fields]
            field, index = None, 0
            try:
                for index, row in enumerate(payload[name]):
                    for field in names:
                        value = row.get(field)
                        if value is None:
                            continue
                        returned = set_value(native_name, field, index, value)
                        if returned is not None and returned != 0:
                            _check(returned, 'SetValue({}.{}, row {})'.format(native_name, field, index))
                        written += 1
                        heartbeat('WRITE CELLS', native_name, written, cell_count,
                                  'cells', rows=(index, row_count))
            except Exception:
                context = 'SetValue({}.{}, row {})'.format(native_name, field, index)
                raise
            write_seconds = time.monotonic() - write_started
            rate = '{:.1f} cells/s'.format(written / write_seconds) if written and write_seconds > 0 else 'n/a'
            emit('Outage Assessment: {} -> {}: {} rows, {} cells; writes {:.1f}s '
                 '({}); table total {:.1f}s.'.format(
                     native_name, name, row_count, written, write_seconds,
                     rate, time.monotonic() - table_started))
    except Exception as exc:
        try:
            report.Reset()
        except Exception:
            pass
        raise RuntimeError('Outage Assessment publication failed at ' + context) from exc
    emit('Publication finished: {} tables, {} rows, {} cells in {:.1f}s.'.format(
        len(TABLES), total_rows, total_cells, time.monotonic() - started))
    return {name: len(rows) for name, rows in payload.items()}
