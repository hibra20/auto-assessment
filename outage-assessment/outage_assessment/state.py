"""State of the current run: its statistics and its context. Read RUN_STATS through this module, every run
replaces it."""

from __future__ import annotations

import functools
import time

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


PROGRESS_SECONDS = 30.0      # silence of a long step, after which it says how far it is


def with_progress(items, text):
    """The `items` one after another. When they take long, RUN_CONTEXT['say'] hears about every PROGRESS_SECONDS how many are
    done; without it nothing is said."""
    say = RUN_CONTEXT.get('say')
    if say is None:
        yield from items
        return
    items = list(items)
    began = last = time.monotonic()
    for number, item in enumerate(items):
        now = time.monotonic()
        if now - last >= PROGRESS_SECONDS:
            say('Still {}: {} of {} study times after {:.0f} s.'.format(text, number, len(items), now - began))
            last = now
        yield item


# Where the run is and what it has done, for the failure report; reset at the start of every run.
RUN_CONTEXT = {}


def reset_run_context():
    RUN_CONTEXT.clear()
    RUN_CONTEXT.update(step='before step 1', case='', warnings=[], restore='not reached: nothing was changed yet',
                       kept=[], recording_checked=False, log_level=script_config.LOG_LEVEL)


reset_run_context()

RUN_STATS = RunStats()
