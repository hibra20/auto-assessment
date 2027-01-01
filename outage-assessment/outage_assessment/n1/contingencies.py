"""Selecting and creating the contingencies of the n-1 analysis."""

from __future__ import annotations

import hashlib
import itertools

from ..config import DEFINED_CONTINGENCIES, SNAPSHOT_PREFIX
from ..values import finite_number
from ..state import timed
from ..runtime.errors import OutageAssessmentError, _friendly_exception
from ..settings import current_setting
from ..pf.objects import (
    _contents, _set_scalar_attribute, class_name, delete_object, element_grid_name, object_description, object_key,
    object_name, safe_attr)
from ..core.operation import switched_off_at
from ..core.sweep_values import contingencies_with_values, values_of_contingencies
from ..pf.restore import study_time_at
from .results import N1_COMMAND_CLASS


@timed("n-1: read contingency definitions")
def contingency_equipment(command):
    """[(ComOutage, [equipment])] of the contingency analysis, read with ComOutage.GetObject(line)."""
    found = []
    for outage in _contents(command, '*.ComOutage'):
        if class_name(outage) != 'ComOutage':
            continue
        elements = []
        getter = getattr(outage, 'GetObject', None)
        for line in (itertools.count() if callable(getter) else ()):
            try:
                element = getter(line)
            except Exception:
                break
            if element is None:
                break
            elements.append(element)
        found.append((outage, elements))
    return found


# Equipment Outage Assessment defines one contingency each for, in the n-1 grids: branches, transformers,
# reactors, compensation, FACTS, generators and loads, so everything in the grid. Not: busbars
# and terminals, whose outage would take everything connected with it.
N1_CONTINGENCY_CLASSES = ('ElmLne', 'ElmBranch', 'ElmZpu', 'ElmTr2', 'ElmTr3', 'ElmTr4', 'ElmSind', 'ElmScap',
                          'ElmShnt', 'ElmSvs', 'ElmVsc', 'ElmVscmono', 'ElmSym', 'ElmAsm', 'ElmGenstat', 'ElmPvsys',
                          'ElmLod')
N1_SWEEP_OPTION = 'iEnableTS'
# 'Parallel Computation of Time Sweep' (probe 24 December 2026: same loadings, slower on IEEE39).
N1_PARALLEL_SWEEP_OPTION = 'iEnableParalTS'


def contingency_candidates(app, grids):
    """Calculation-relevant equipment of N1_CONTINGENCY_CLASSES in `grids` (empty: every grid), one per contingency.

    A line inside a branch (ElmBranch) is left out: the branch is its contingency.
    """
    found, seen = [], set()
    for kind in N1_CONTINGENCY_CLASSES:
        try:
            objects = list(app.GetCalcRelevantObjects('*.' + kind) or [])
        except Exception:
            objects = []
        for obj in objects:
            if class_name(obj) != kind:
                continue
            key = object_key(obj)
            if key in seen:
                continue
            if kind == 'ElmLne':
                try:
                    if class_name(obj.GetParent()) == 'ElmBranch':
                        continue
                except Exception:
                    pass
            if grids and element_grid_name(obj) not in grids:
                continue
            seen.add(key)
            found.append(obj)
    return found


@timed("n-1: list the equipment")
def contingency_targets(app, grids=None, moments=()):
    """The elements Outage Assessment defines one contingency each for, in the order found: every candidate
    (contingency_candidates) in the n-1 grids, none selected: every grid. `moments`: one study time per network state
    of the period (core.network_states); the candidates of every state are joined."""
    grids = contingency_grid_selection() if grids is None else tuple(grids)
    found = {}
    for moment in moments or (None,):
        with study_time_at(app, moment):
            for element in contingency_candidates(app, grids):
                found.setdefault(object_key(element), element)
    elements = list(found.values())
    if not elements:
        raise OutageAssessmentError("no line, branch, transformer, reactor, compensation, FACTS element, generator or "
                            "load is calculation relevant in {}, so no contingency can be defined".format(
                                ', '.join(grids) if grids else 'the network'))
    return elements


def own_contingency_analyses(study_case):
    """The contingency analyses earlier runs defined and kept in the study case (OA_<stamp>_N1), oldest first."""
    return sorted((item for item in _contents(study_case, '*.' + N1_COMMAND_CLASS)
                   if class_name(item) == N1_COMMAND_CLASS and object_name(item).startswith(SNAPSHOT_PREFIX)
                   and object_name(item).endswith('_N1')), key=object_name)


def defined_elements(command):
    """The element keys of a contingency analysis in which every contingency outages exactly one element and is
    analysed; None when one does not, or when it holds no contingency. An empty one that is not analysed does not count:
    it stands for an element PowerFactory refused."""
    keys = set()
    for outage, elements in contingency_equipment(command):
        if not elements and safe_attr(outage, 'outserv', 0) == 1:
            continue
        if len(elements) != 1 or safe_attr(outage, 'outserv', 0) not in (0, False):
            return None
        keys.add(object_key(elements[0]))
    return keys or None


def _refused_mark(keys):
    """What the description of a contingency analysis says about the elements PowerFactory accepted no contingency for."""
    return '{} element(s) refused {}'.format(len(keys), hashlib.sha256('\n'.join(sorted(keys)).encode()).hexdigest()[:16])


def usable_again(command, wanted):
    """The element keys of `wanted` PowerFactory refused when this contingency analysis was defined for exactly `wanted`; None
    when it was defined for others."""
    defined = defined_elements(command)
    if defined is None or not defined <= wanted:
        return None
    refused = wanted - defined
    return refused if not refused or _refused_mark(refused) in object_description(command) else None


def defined_contingencies(app):
    """The contingencies Outage Assessment would define, in the shape of read_contingencies, for the network scope
    of the case manager: one per candidate of every grid, read only."""
    found = []
    for element in contingency_candidates(app, ()) if app is not None else ():
        name, grid = object_name(element), element_grid_name(element)
        found.append({'name': name, 'number': None, 'analysed': True,
                      'elements': [name],
                      'element_items': [(object_key(element), name, class_name(element), grid)],
                      'grids': [grid or '(no grid)']})
    return {'command': DEFINED_CONTINGENCIES, 'contingencies': found, 'defined': True}


def create_contingency_analysis(study_case, elements, name):
    """A new contingency analysis `name` in the study case with one contingency (ComOutage) per element.

    It is kept after the run, like the QDS result objects. Every contingency
    holds one element as its interrupted component (ComOutage.SetObjs); the
    time sweep is switched on. An element PowerFactory refuses gets no
    contingency, not an empty one. Returns (command, contingencies, [refused elements]).
    """
    try:
        command = study_case.CreateObject(N1_COMMAND_CLASS, name)
    except Exception as exc:
        raise OutageAssessmentError("the contingency analysis '{}' could not be created: {}".format(
            name, _friendly_exception(exc))) from None
    if command is None or class_name(command) != N1_COMMAND_CLASS:
        raise OutageAssessmentError("PowerFactory did not create the contingency analysis '{}'".format(name))
    if not _set_scalar_attribute(command, N1_SWEEP_OPTION, 1):
        raise OutageAssessmentError("the time sweep [{}] of the new contingency analysis '{}' could not be switched on".format(
            N1_SWEEP_OPTION, name))
    made, refused = 0, []
    for element in elements:
        outage = None
        try:
            outage = command.CreateObject('ComOutage', object_name(element))
            done = outage is not None and finite_number(outage.SetObjs([element])) == 0
        except Exception:
            done = False
        if done:
            made += 1
        else:
            refused.append(element)
            if outage is not None and not delete_object(outage):
                _set_scalar_attribute(outage, 'outserv', 1)  # empty, it would calculate the base case under this name
    if not made:
        raise OutageAssessmentError("no contingency could be defined in '{}' (ComOutage.SetObjs refused all {} elements)".format(
            name, len(elements)))
    if refused:     # so that the next run knows this analysis is complete (usable_again)
        try:
            command.desc = ['Outage Assessment: ' + _refused_mark({object_key(element) for element in refused})]
        except Exception:
            pass
    return command, made, refused


# Elements that can feed a network part on their own; a terminal that still reaches one is not dead.
FEEDING_CLASSES = ('ElmXnet', 'ElmSym', 'ElmGenstat', 'ElmPvsys', 'ElmVsc', 'ElmVscmono', 'ElmVac', 'ElmSvs')


def _connection_terminals(obj):
    cubicles = (safe_attr(obj, attribute) for attribute in ('bus1', 'bus2', 'bushv', 'buslv', 'busmv'))
    return [terminal for terminal in (safe_attr(cubicle, 'cterm') for cubicle in cubicles if cubicle) if terminal]


def _connected_at(terminal):
    try:
        cubicles = terminal.GetContents('*.StaCubic') or []
    except Exception:
        return []
    return [item for item in (safe_attr(cubicle, 'obj_id') for cubicle in cubicles) if item]


def _dead_end(element, terminal, switched_off):
    """True when `terminal` of `element` reaches, through closed couplers, only equipment that is switched off.

    Anything that cannot be read counts as connected.
    """
    own = object_key(element)
    if own not in {object_key(item) for item in _connected_at(terminal)} and object_key(terminal) not in switched_off:
        return False
    seen, queue = set(), [terminal]
    while queue:
        node = queue.pop()
        key = object_key(node)
        if key in seen or key in switched_off:
            continue
        seen.add(key)
        for item in _connected_at(node):
            item_key = object_key(item)
            if item_key == own or item_key in switched_off:
                continue
            if class_name(item) == 'ElmCoup':
                if safe_attr(item, 'on_off', 1):
                    queue.extend(_connection_terminals(item))
            elif class_name(item) in FEEDING_CLASSES or len(_connection_terminals(item)) > 1:
                return False
    return True


@timed("n-1: filter contingencies")
def cut_off_contingencies(equipment, switched_off):
    """{contingency key: names} of the contingencies whose equipment the planned outages cut off without naming it,
    for example the compensation at the dead end of a switched-off line.

    PowerFactory does not calculate them in (n-1)', so they are not applicable there, not failed.
    """
    found = {}
    for outage, elements in equipment:
        if not switched_off or {object_key(element) for element in elements} & switched_off:
            continue
        # Dead because of the outages: a stub that leads nowhere even without them does not count.
        cut = [element for element in elements
               if any(_dead_end(element, terminal, switched_off) and not _dead_end(element, terminal, set())
                      for terminal in _connection_terminals(element))]
        if elements and len(cut) == len(elements):
            found[object_key(outage)] = ', '.join(object_name(element) for element in cut)
    return found


def cut_off_by_state(equipment, off, times):
    """{equipment switched off: contingencies cut off} for every combination of planned outages in force at one of `times`.

    `off` holds the planned outages of both sides, each as outage_windows(). What a combination cuts off, all
    outages together cut off or switch off themselves, so only those contingencies are followed through the network again.
    """
    states = {switched_off_at(side, moment) for side in off for moment in times} - {frozenset()}
    if not states:
        return {}
    together = frozenset().union(*states)
    cut = cut_off_contingencies(equipment, together)
    if len(states) == 1:
        return {together: frozenset(cut)}
    possible = [(outage, elements) for outage, elements in equipment
                if object_key(outage) in cut or not together.isdisjoint(map(object_key, elements))]
    return {state: frozenset(cut_off_contingencies(possible, state)) for state in states}


@timed("n-1: apply filter to results")
def drop_contingencies(data, keys):
    """The n-1 data without the contingencies `keys`; (data, names of those actually dropped)."""
    keys = set(keys)
    if not keys:
        return data, []
    present = set().union(*map(contingencies_with_values, data['times'].values()))
    present.update(key for found in (data.get('present') or {}).values() for key in found)
    present.update(key[0] for found in (data.get('absent') or {}).values() for key in found)
    dropped = sorted(data['contingencies'].get(key, key) for key in present & keys)
    if not dropped:
        return data, []
    times = {moment: values_of_contingencies(values, contingencies_with_values(values) - keys)
             for moment, values in data['times'].items()}
    present = {moment: set(found) - keys for moment, found in (data.get('present') or {}).items()}
    absent = {moment: {key for key in found if key[0] not in keys}
              for moment, found in (data.get('absent') or {}).items()}
    contingencies = {key: value for key, value in data['contingencies'].items() if key not in keys}
    nonconverged = {moment: set(found) - keys for moment, found in (data.get('nonconverged') or {}).items()}
    return dict(data, times=times, present=present, absent=absent, contingencies=contingencies,
                nonconverged=nonconverged), dropped


def contingency_grid_selection():
    """The grids whose equipment gets a contingency (empty: every grid). Independent of the report filter."""
    return tuple(current_setting('contingency_grids') or ())


@timed("n-1: filter contingencies")
def excluded_contingencies(equipment, grids=None):
    """{contingency key: reason} of the contingencies the n-1 grid filter leaves out.

    `equipment` is [(ComOutage, [element])]. A contingency is left out when
    none of its equipment lies in the selected grids (no grid selected: every
    grid). Contingencies without readable equipment stay in.
    """
    grids = contingency_grid_selection() if grids is None else tuple(grids)
    found = {}
    for outage, items in equipment:
        if items and grids and not any(element_grid_name(item) in grids for item in items):
            found[object_key(outage)] = 'outside the n-1/(n-1)\' grids'
    return found


def n1_filter_text():
    """The n-1 filters of the current settings, for log, report and the kept result objects."""
    grids = contingency_grid_selection()
    return "n-1 filter: grids {}".format(', '.join(grids) if grids else 'every grid')
