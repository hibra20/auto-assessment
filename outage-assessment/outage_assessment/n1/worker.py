"""Comparison and statistics of the n-1 results, where possible in a second Python process."""

from __future__ import annotations

import os
import pickle
import subprocess
import sys
import time

from .. import settings
from ..core import operation as core_operation
from ..config import N1_PRIME_ALONE, N1_REFERENCE
from ..core.comparison_n1 import compare_n1
from ..core.statistics import compare_scenario, level_statistics
from .results import LoadedSweep


# ---------------------------------------------------------------------------
# The n-1 calculations in a Python process of their own. The Python inside PowerFactory runs plain Python code far
# slower than the same interpreter on its own (measured on PowerFactory 2026 SP3: a matrix product 42 s there, 0.3 s
# in its own process). PowerFactory still reads every result; comparing and summarising are plain Python on those
# values, so they go through a pipe to python.exe on this computer and come back. No file, no network.
# ---------------------------------------------------------------------------
N1_HANDOVER = 'hand the n-1 results to a second Python process'
N1_WORKER_TIMEOUT_S = 3600
# Imports the package from its folder in the second process; -I keeps the current folder and user packages off its path.
N1_WORKER_CODE = ('import sys\n'
                  'sys.path.insert(0, sys.argv[1])\n'
                  'from outage_assessment.n1.worker import n1_worker_main\n'
                  'n1_worker_main()\n')
# The folder that holds the package, for the second process.
PACKAGE_PARENT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def n1_calculations(job):
    """The plain calculations of one planning case: (statistics and comparison, {run-time entry: seconds}).

    `job` holds the read n-1 results ('reference' and, with planned outages, 'scenario') and what classifies them.
    """
    seconds = {}

    def timed(entry, function, *arguments, **options):
        began = time.monotonic()
        found = function(*arguments, **options)
        seconds[entry] = seconds.get(entry, 0.0) + time.monotonic() - began
        return found

    reference, scenario = job['reference'], job['scenario']
    run_id, requested, elements_of = job['run_id'], job['requested'], job['elements_of']
    alone = job.get('level') == N1_PRIME_ALONE
    contingencies, gone = job.get('contingencies'), job.get('gone')
    missing_rows = dict(defined=contingencies or (), gone=gone, screened=job['screened'])
    reference_source = LoadedSweep(reference)
    reference_source.screened = job['screened']
    reference_source.targets = job['targets']
    found = {'reference_statistics': None if alone else timed(
        'n-1 statistics', level_statistics, run_id, N1_REFERENCE, reference_source, requested)}
    if scenario is None:
        # One sweep, compared with itself: n-1 alone, or (n-1)' alone with what its case switches off.
        off = job['switched_off'] if alone else ()
        found['comparison'] = compare_n1(reference, reference, off, elements_of if alone else None, **missing_rows)
        found['statistics'] = dict(timed('n-1 statistics', compare_scenario, run_id, job['case_id'], reference_source,
                                         reference_source, requested, off, elements_of, contingencies, gone=gone),
                                   level=N1_PRIME_ALONE if alone else N1_REFERENCE)
    else:
        found['comparison'] = timed("classify (n-1)' against n-1", compare_n1, reference, scenario, job['switched_off'],
                                    elements_of, targets=job['targets'], **missing_rows)
        scenario_source = LoadedSweep(scenario)
        scenario_source.screened = job['screened']
        found['statistics'] = timed('n-1 statistics', compare_scenario, run_id, job['case_id'], reference_source,
                                    scenario_source, requested, job['switched_off'], elements_of, contingencies, gone=gone)
    return found, seconds


def n1_worker_program():
    """python.exe for the calculations, or None to calculate here: only the Python inside PowerFactory is slow."""
    if not os.path.basename(sys.executable or '').lower().startswith('powerfactory'):
        return None
    return os.path.join(sys.base_prefix, 'python.exe')


def n1_worker_main():
    """The second process: the job from stdin, the results to stdout. Only the script that started it writes to it."""
    target, sys.stdout = sys.stdout.buffer, sys.stderr
    state = pickle.load(sys.stdin.buffer)
    settings._ACTIVE_SETTINGS = state['settings']
    core_operation.OFFLINE.clear()
    core_operation.OFFLINE.update(state['offline'])
    pickle.dump(n1_calculations(state['job']), target, protocol=pickle.HIGHEST_PROTOCOL)
    target.flush()


def run_n1_calculations(job, notify=None):
    """n1_calculations(job), in a process of its own where that is faster; here when that process fails."""
    program = n1_worker_program()
    if program:
        began = time.monotonic()
        try:
            data = pickle.dumps({'settings': settings._ACTIVE_SETTINGS, 'offline': core_operation.OFFLINE, 'job': job},
                                protocol=pickle.HIGHEST_PROTOCOL)
            done = subprocess.run([program, '-I', '-c', N1_WORKER_CODE, PACKAGE_PARENT], input=data,
                                  capture_output=True, timeout=N1_WORKER_TIMEOUT_S,
                                  creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            if done.returncode:
                raise RuntimeError(done.stderr.decode(errors='replace').strip()[-600:])
            found, seconds = pickle.loads(done.stdout)
            seconds[N1_HANDOVER] = max(0.0, time.monotonic() - began - sum(seconds.values()))
            return found, seconds
        except Exception as exc:
            if notify:
                notify('WARNING: the second Python process {} delivered no result ({}: {}); calculating inside '
                       'PowerFactory, which takes far longer.'.format(program, type(exc).__name__, exc))
    return n1_calculations(job)
