"""Network variations: which expansion stages are in force at a study time.

A stage is {name, variation, time, active} (planning.topology.read_network_variations). A stage of a variation that is
not active changes nothing. An active stage is in force from its activation time on.
"""

from __future__ import annotations

import math

from ..values import _format_pf_time


def _dated(stages):
    return sorted((stage for stage in stages or () if stage.get('active') is not False),
                  key=lambda stage: (stage['time'], stage.get('variation') or '', stage.get('name') or ''))


def stage_label(stage):
    """'variation/stage', the stage name alone without a variation."""
    return '/'.join(filter(None, (stage.get('variation'), stage.get('name'))))


def stages_in_force(stages, moment):
    """The labels of the stages in force at `moment`, in the order they take effect."""
    return tuple(stage_label(stage) for stage in _dated(stages) if stage['time'] <= moment)


def report_stages(stages):
    """[{label, from}] of the active stages, the activation time as the report names times."""
    return [{'label': stage_label(stage), 'from': _format_pf_time(stage['time'])} for stage in _dated(stages)]


def changing_stages(stages, moments):
    """The stages that take effect between the first and the last of `moments`."""
    if not moments:
        return []
    first, last = min(moments), max(moments)
    return [stage for stage in _dated(stages) if first < stage['time'] <= last]


def moments_to_read(stages, current, begin, end):
    """One study time per network state of [begin, end]; () when the network at `current` (the study time of the
    study case) is the only state of the period, so nothing has to be read at another study time.

    `end` None: the period is open, every later stage counts.
    """
    if begin is None:
        return ()
    last = math.inf if end is None else end
    moments = [begin] + sorted({stage['time'] for stage in _dated(stages) if begin < stage['time'] <= last})
    now = stages_in_force(stages, begin if current is None else current)
    if all(stages_in_force(stages, moment) == now for moment in moments):
        return ()
    return tuple(moments)
