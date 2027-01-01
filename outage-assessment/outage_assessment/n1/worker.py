"""Comparison and statistics of the n-1 results, here or in a second Python process (EXTERNAL_PROCESSES)."""

from __future__ import annotations

import os
import pickle
import subprocess
import sys
import threading
import time

from .. import settings
from ..core import operation as core_operation
from ..config import N1_PRIME_ALONE, N1_REFERENCE
from ..core.comparison_n1 import compare_n1
from ..core.statistics import compare_scenario, level_statistics, sweep_balance
from ..runtime.environment import external_processes, in_powerfactory, worker_program
from .results import LoadedSweep


# ---------------------------------------------------------------------------
# The n-1 calculations, with EXTERNAL_PROCESSES in a Python process of their own. The Python inside PowerFactory runs plain Python code far
# slower than the same interpreter on its own (measured on PowerFactory 2026 SP3: a matrix product 42 s there, 0.3 s
# in its own process). PowerFactory still reads every result; comparing and summarising are plain Python on those
# values, so they can go through a pipe to python.exe on this computer and come back. No file, no network.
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
    contingencies, gone, off_at = job.get('contingencies'), job.get('gone'), job.get('off_at')
    missing_rows = dict(defined=contingencies or (), gone=gone, screened=job['screened'])
    reference_source = LoadedSweep(reference)
    reference_source.screened, reference_source.chosen_times = job['screened'], job.get('chosen_times', False)
    reference_source.targets = job['targets']
    found = {'reference_statistics': None if alone else timed(
        'n-1 statistics', level_statistics, run_id, N1_REFERENCE, reference_source, requested)}
    if scenario is None:
        # One sweep, compared with itself: n-1 alone, or (n-1)' alone with what its case switches off.
        off = job['switched_off']       # nothing without the outages of a case
        found['comparison'] = compare_n1(reference, reference, off, elements_of if alone else None, off_at=off_at, **missing_rows)
        found['statistics'] = dict(timed('n-1 statistics', compare_scenario, run_id, job['case_id'], reference_source,
                                         reference_source, requested, off, elements_of, contingencies, gone=gone,
                                         off_at=off_at),
                                   level=N1_PRIME_ALONE if alone else N1_REFERENCE)
    else:
        found['comparison'] = timed("classify (n-1)' against n-1", compare_n1, reference, scenario, job['switched_off'],
                                    elements_of, targets=job['targets'], off_at=off_at, **missing_rows)
        scenario_source = LoadedSweep(scenario)
        scenario_source.screened, scenario_source.chosen_times = job['screened'], job.get('chosen_times', False)
        found['statistics'] = timed('n-1 statistics', compare_scenario, run_id, job['case_id'], reference_source,
                                    scenario_source, requested, job['switched_off'], elements_of, contingencies, gone=gone,
                                    off_at=off_at)
        found['statistics']['coverage']['reference_balance'] = sweep_balance(
            reference, requested, contingencies, (gone or {}).get('reference'), job['targets'], job['screened'],
            job.get('chosen_times', False))
    return found, seconds


def n1_worker_program():
    """python.exe for the calculations, or None to calculate here: without EXTERNAL_PROCESSES, and outside PowerFactory,
    whose Python alone is slow."""
    if not external_processes():
        return None
    managed = worker_program()
    if managed:
        return managed
    if not in_powerfactory():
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


class N1Calculation:
    """n1_calculations(job) in a process of its own, which works while PowerFactory reads the next case.

    PowerFactory itself is only used by the main thread; the thread here moves bytes between the processes. Where a
    second process is no faster, or when it fails, result() calculates here.
    """

    def __init__(self, job, notify=None):
        self.job, self.notify, self.program = job, notify, n1_worker_program()
        self.process = self.thread = self.error = None
        self.output, self.size, self.elapsed = b'', 0, 0.0
        if not self.program:
            return
        began = time.monotonic()
        try:
            data = pickle.dumps({'settings': settings._ACTIVE_SETTINGS, 'offline': core_operation.OFFLINE, 'job': job},
                                protocol=pickle.HIGHEST_PROTOCOL)
            self.size = len(data)
            self.process = subprocess.Popen([self.program, '-I', '-c', N1_WORKER_CODE, PACKAGE_PARENT],
                                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            self.thread = threading.Thread(target=self._exchange, args=(data, began), daemon=True)
            self.thread.start()
        except Exception as exc:
            self.stop()
            self.error = exc

    def _exchange(self, data, began):
        try:
            self.output, errors = self.process.communicate(data, timeout=N1_WORKER_TIMEOUT_S)
            if self.process.returncode:
                raise RuntimeError(errors.decode(errors='replace').strip()[-600:])
        except Exception as exc:
            self.stop()
            self.error = exc
        self.elapsed = time.monotonic() - began

    def running(self):
        """Whether a second process works on it; otherwise result() calculates here."""
        return self.thread is not None and self.error is None

    def stop(self):
        """End the process when nobody needs its result any more."""
        if self.process is not None and self.process.poll() is None:
            self.process.kill()

    def result(self):
        """(found, {run-time entry: seconds}). The seconds are those the run waited: work done while PowerFactory was
        reading costs no time."""
        if self.program:
            began = time.monotonic()
            try:
                if self.thread is not None:
                    self.thread.join()
                if self.error is not None:
                    raise self.error
                found, seconds = pickle.loads(self.output)
                self.output = b''
                seconds[N1_HANDOVER] = max(0.0, self.elapsed - sum(seconds.values()))
                waited = time.monotonic() - began
                share = min(1.0, waited / self.elapsed) if self.elapsed else 0.0
                return found, {name: spent * share for name, spent in seconds.items()}
            except Exception as exc:
                if self.notify:
                    self.notify('WARNING: the second Python process {} delivered no result ({}: {}); calculating inside '
                                'PowerFactory, which takes far longer.'.format(self.program, type(exc).__name__, exc))
        return n1_calculations(self.job)
