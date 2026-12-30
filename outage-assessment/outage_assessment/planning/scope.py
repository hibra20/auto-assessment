"""Grids of the project and scope of the contingencies."""

from __future__ import annotations

import itertools

from ..config import DEFINED_CONTINGENCIES
from ..pf.objects import class_name, element_grid_name, object_key, object_name, objects_in_folders, safe_attr


def project_grids(app):
    """Every grid (ElmNet) of the model as (name, active), sorted by name; read only, [] when none can be read.

    Active grids come from GetCalcRelevantObjects, the others from the project's
    network data, so that every grid of the model can be chosen; equipment of
    an inactive grid is not calculated and is labelled so. The summary grid of
    a study case is no grid of the model and is left out.
    """
    found = {}
    try:
        for grid in app.GetCalcRelevantObjects('*.ElmNet') or []:
            if class_name(grid) == 'ElmNet' and object_name(grid) and not is_summary_grid(grid):
                found[object_name(grid)] = True
    except Exception:
        pass
    try:
        folder = app.GetProjectFolder('netdat') or app.GetActiveProject()
        for grid in objects_in_folders(folder, 'ElmNet', _folders_without_grids(app)):
            if object_name(grid) and not is_summary_grid(grid):
                found.setdefault(object_name(grid), False)
    except Exception:
        pass
    return sorted(found.items(), key=lambda item: item[0].casefold())


def _folders_without_grids(app):
    """The folders of the network data that never hold a grid but may hold many folders: variations and diagrams."""
    found = []
    for kind in ('scheme', 'dia'):
        try:
            found.append(app.GetProjectFolder(kind, 0))  # 0: not created when it is missing
        except Exception:
            continue
    return [folder for folder in found if folder is not None]


def is_summary_grid(grid):
    """The "Summary Grid" every study case carries (an ElmNet stored in the IntCase); it holds no equipment."""
    try:
        return class_name(grid.GetParent()) == 'IntCase'
    except Exception:
        return False


def read_contingencies(study_case):
    """The contingencies of the study case's ComSimoutage with their equipment and grids, read only.

    None when the study case has no contingency analysis. The equipment of a
    contingency is read with ComOutage.GetObject(line), line 0, 1, ... until
    None ("interrupted components"); nothing is executed or changed.
    """
    try:
        commands = [item for item in study_case.GetContents('*.ComSimoutage') or [] if class_name(item) == 'ComSimoutage']
    except Exception:
        commands = []
    if not commands:
        return None
    command = commands[0]
    try:
        outages = [item for item in command.GetContents('*.ComOutage') or [] if class_name(item) == 'ComOutage']
    except Exception:
        outages = []
    found = []
    for outage in outages:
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
        found.append({
            'name': object_name(outage),
            'number': safe_attr(outage, 'number'),
            'analysed': safe_attr(outage, 'outserv', 0) in (0, False),
            'elements': [object_name(element) for element in elements],
            'element_items': [(object_key(element), object_name(element), class_name(element),
                                         element_grid_name(element)) for element in elements],
            'grids': sorted({element_grid_name(element) or '(no grid)' for element in elements}, key=str.casefold),
        })
    return {'command': object_name(command), 'contingencies': found}


def contingency_scope(info, contingency_grids, monitoring_grids=()):
    """Which contingencies the grid selection keeps. None or empty for the contingency grids means every grid.

    A contingency is in scope when all of its equipment lies in the selected
    grids, partly in scope when only some does, outside when none does; with
    no grid selected every contingency is in scope. The n-1 run sets the contingencies outside to 'Not analysed'.
    """
    grids = tuple(contingency_grids or ())
    scope = {'grids': grids, 'in': [], 'partly': [], 'outside': [], 'unknown': [], 'not_analysed': []}
    for contingency in (info or {}).get('contingencies') or ():
        if not contingency['analysed']:
            scope['not_analysed'].append(contingency['name'])
            continue
        if not contingency['grids']:
            scope['unknown'].append(contingency['name'])
            continue
        inside = [grid in grids for grid in contingency['grids']] if grids else [True]
        scope['in' if all(inside) else 'partly' if any(inside) else 'outside'].append(contingency['name'])
    return scope


def contingency_scope_text(info, contingency_grids, monitoring_grids=()):
    """One line for preview, log and report."""
    if info is None:
        return 'no contingency analysis (ComSimoutage) in the active study case'
    scope = contingency_scope(info, contingency_grids, monitoring_grids)
    total = len(info['contingencies'])
    if info.get('defined'):
        return '{} contingencies in scope ({}), {} of {} in the network: Outage Assessment defines {}.'.format(
            len(scope['in']), ', '.join(scope['grids']) if scope['grids'] else 'every grid', len(scope['in']), total,
            DEFINED_CONTINGENCIES)
    parts = ['{} of {} contingencies of {!r} in scope ({})'.format(
        len(scope['in']), total, info['command'], ', '.join(scope['grids']) if scope['grids'] else 'every grid')]
    for key, label in (('partly', 'partly outside'), ('outside', 'outside'), ('unknown', 'equipment not readable'),
                       ('not_analysed', 'already "Not analysed"')):
        if scope[key]:
            parts.append('{} {}'.format(len(scope[key]), label))
    return '; '.join(parts) + ". Applied to the n-1/(n-1)' run: the contingencies outside are 'Not analysed' for the run."
