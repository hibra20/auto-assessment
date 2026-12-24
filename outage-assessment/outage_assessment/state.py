"""State of the current run: its statistics and its context. Read RUN_STATS through this module, every run
replaces it."""

from __future__ import annotations

import functools

from . import config as script_config
from .runtime.stats import RunStats


def timed(service):
    """Decorator: the time of every call is added to `service` in the run summary."""
    def decorate(function):
        @functools.wraps(function)
        def run(*args, **kwargs):
            with RUN_STATS.measure(service):
                return function(*args, **kwargs)
        return run
    return decorate


# Where the run is and what it has done, for the failure report; reset at the start of every run.
RUN_CONTEXT = {}


def reset_run_context():
    RUN_CONTEXT.clear()
    RUN_CONTEXT.update(step='before step 1', case='', warnings=[], restore='not reached: nothing was changed yet',
                       kept=[], recording_checked=False, log_level=script_config.LOG_LEVEL)


reset_run_context()

RUN_STATS = RunStats()
