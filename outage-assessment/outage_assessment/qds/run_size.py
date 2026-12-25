"""Memory check before a calculation and before reading its results."""

from __future__ import annotations

import os
import time

from .. import state as run_state
from ..config import CASE_SERIES_BYTES, CLASS_CATEGORIES, MEMORY_SHARE, RESULT_SERIES_BYTES
from ..values import memory_text
from ..runtime.errors import OutageAssessmentError
from ..settings import current_setting
from ..runtime.logger import LOG_DETAILED
from ..pf.objects import element_grid_name, grid_in_scope, grid_scope_text, is_dc_terminal, is_internal_node


def available_memory_bytes():
    """Physical memory free for this process in bytes; None when the system does not tell (no memory check then)."""
    try:
        if os.name == 'nt':
            import ctypes

            class MemoryStatus(ctypes.Structure):
                _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong),
                            ('ullTotalPhys', ctypes.c_ulonglong), ('ullAvailPhys', ctypes.c_ulonglong),
                            ('ullTotalPageFile', ctypes.c_ulonglong), ('ullAvailPageFile', ctypes.c_ulonglong),
                            ('ullTotalVirtual', ctypes.c_ulonglong), ('ullAvailVirtual', ctypes.c_ulonglong),
                            ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]
            status = MemoryStatus()
            status.dwLength = ctypes.sizeof(MemoryStatus)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return None
            # The address space bounds a 32-bit process; on 64 bit the physical memory is the limit.
            return int(min(status.ullAvailPhys, status.ullAvailVirtual))
        return int(os.sysconf('SC_AVPHYS_PAGES') * os.sysconf('SC_PAGE_SIZE'))
    except (AttributeError, ValueError, OSError, TypeError):
        return None


def memory_problem(needed):
    """Why `needed` bytes do not fit into MEMORY_SHARE of the free memory; '' when they fit or nothing is known."""
    free = available_memory_bytes()
    if free is None or needed <= MEMORY_SHARE * free:
        return ''
    return 'but only {} of memory are free (the run uses at most {:.0f} %)'.format(memory_text(free), 100 * MEMORY_SHARE)


def run_memory_estimate(series, rows, cases):
    """Peak memory of the evaluation: the values of REF and of the case being compared (8 bytes per time step),
    REF's elements and every compared case's statistics and comparison."""
    return series * (2 * 8 * rows + RESULT_SERIES_BYTES + CASE_SERIES_BYTES * cases)


def assessed_element_counts(app):
    """{class: number} of the equipment the QDS results will be assessed for: lines, transformers and AC nodes
    (without DC and internal station nodes) in the network scope."""
    filtered = bool(current_setting('monitoring_grids'))
    counts = {}
    for kind in CLASS_CATEGORIES:
        if kind == 'ElmTerm' and not current_setting('assess_voltage'):
            continue
        try:
            objects = app.GetCalcRelevantObjects('*.' + kind) or []
        except Exception:
            objects = []
        for obj in objects:
            if kind == 'ElmTerm' and (is_dc_terminal(obj) or is_internal_node(obj)):
                continue
            if filtered and not grid_in_scope(element_grid_name(obj)):
                continue
            counts[kind] = counts.get(kind, 0) + 1
    return counts


SIZE_LABELS = {'ElmLne': 'lines', 'ElmTr2': 'two-winding transformers', 'ElmTr3': 'three-winding transformers',
               'ElmTerm': 'nodes'}


def check_run_size(app, grid, cases, logger):
    """Before any calculation: stop when the evaluation of this run would need more than MEMORY_SHARE of the free
    memory. `grid` is (start, end, step) or None."""
    if grid is None or not grid[2] or grid[1] is None:
        logger.write("CALCULATION", "The size of the run is not checked beforehand: the QDS period or step is not "
                     "readable.", 4, "WARNING")
        return None
    start, end, step = grid
    rows = int((end - start) // step) + 1
    started = time.monotonic()
    counts = assessed_element_counts(app)
    series = sum(counts.values())
    needed = run_memory_estimate(series, rows, cases)
    run_state.RUN_STATS.add("check the size of the run", time.monotonic() - started)
    sizes = ', '.join('{} {}'.format(counts[kind], SIZE_LABELS.get(kind, kind)) for kind in sorted(counts)) or 'none'
    problem = memory_problem(needed)
    if problem:
        raise OutageAssessmentError(
            "The evaluation of this run needs about {} of memory, {}; no run was started.".format(memory_text(needed), problem),
            details=["Equipment in the network scope: {} ({}).".format(series, sizes),
                     "QDS time steps per run: {}; planning cases: {}.".format(rows, cases),
                     "Network scope: {}.".format(grid_scope_text())],
            hint="Choose fewer grids under 'Equipment in the report' (step 3), fewer planning cases or a larger QDS step.")
    free = available_memory_bytes()
    logger.write("CALCULATION", "Size of the run: {} elements in the network scope ({}), {} time steps, {} case(s); "
                 "the evaluation needs about {}{}.".format(
                     series, sizes, rows, cases, memory_text(needed),
                     "" if free is None else " of {} free".format(memory_text(free))), 4, verbosity=LOG_DETAILED)
    return needed
