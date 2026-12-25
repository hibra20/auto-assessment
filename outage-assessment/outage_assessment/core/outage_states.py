"""Outage states: the stretches of time during which one set of planned outages is active."""

from __future__ import annotations


def outage_states(members, start, end):
    """[(begin, end, positions of the active outages)] of every stretch with at least one active outage, in time order.

    `members` = [(label, begin, end)]; a window is half open, [begin, end), and an open side (None) reaches to the
    bound `start` or `end`. A new stretch starts wherever the set of active outages changes, so outages that only
    follow each other are two stretches.
    """
    windows = [(start if begin is None else max(begin, start), end if stop is None else min(stop, end))
               for _label, begin, stop in members]
    bounds = sorted({bound for begin, stop in windows if begin < stop for bound in (begin, stop)})
    states = []
    for begin, stop in zip(bounds, bounds[1:]):
        active = tuple(position for position, (first, last) in enumerate(windows) if first <= begin < last)
        if active:
            states.append((begin, stop, active))
    return states
