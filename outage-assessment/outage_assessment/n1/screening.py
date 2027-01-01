"""Screening of the contingencies before the AC calculation."""

from __future__ import annotations

import math
from contextlib import closing

from ..config import N1_METHOD_P, PLANNED_OUTAGE_OPTION, SNAPSHOT_PREFIX
from ..runtime import environment
from ..values import finite_number, times_text
from ..state import timed
from ..runtime.errors import OutageAssessmentError
from ..pf.objects import class_name, element_in_scope, object_key, object_name, safe_attr
from ..pf.columns import _status_pair
from ..pf.restore import StateGuard, study_moment, study_time_at
from ..core.operation import analysed_contingencies, n1_not_in_operation
from ..core.classification import classification_parameters
from ..core.network_states import moments_to_read, stages_in_force
from ..core.criteria import CRITERIA, CRITERION_QUANTITY, _inside_recording, criterion_violation, element_thresholds
from ..qds.period import _write_qds_period, step_setting
from ..qds.outages import _isolate_outages
from .contingencies import _connection_terminals, contingency_equipment
from .sweep import _at_time, _loading_limit_of, _sweep_rows, retry_nonconverged, run_n1_blocks, sweep_period
from .worst_time import Selection


# ---------------------------------------------------------------------------
# n-1 screening: which load flows have to be calculated in AC
#
# DC screening is PowerFactory's own (iopt_Linear 3): a DC load flow per contingency, AC for a loading of at least
# maxLoadAbs, or of at least maxLoad that also changed by stepLoad against the base case. With it n-1 and (n-1)' are
# compared with the same contingencies: what only one side picked is calculated on the other too. A contingency picked
# on neither side has no result: the screening estimated it below the limits. Voltages are not screened.
#
# The Flow estimate selects study times instead: per topology the one with the highest estimated loading relative to
# its limit, calculated with every contingency (worst_time). The other study times have no result.
# ---------------------------------------------------------------------------


def calculate_screened_out(command, equipment, found, step, sides, records, windows, excluded, labels, keeps, notify=None):
    """PowerFactory screens n-1 and (n-1)' each on its own; what only one side picked is calculated on the other in AC.

    `found`, `sides` (active outage keys), `labels` and `keeps` are (n-1, (n-1)').
    Returns both results, the added runs under 'added'. A contingency whose
    equipment the outages of a side switch off has no row there and is not added.
    """
    present = [_sweep_rows(item)[0] for item in found]
    elements = {object_key(outage): {object_key(element) for element in items}
                for outage, items in equipment}
    completed = []
    for side, active_keys in enumerate(sides):
        wanted = {}
        for moment in found[side]['window_times']:
            off = _active_at(records, active_keys, windows, moment)
            missing = {key for key in _at_time(present[1 - side], moment) - _at_time(present[side], moment)
                       if not (elements.get(key) and elements[key] <= off)}
            if missing:
                wanted[moment] = missing
        result = found[side]
        if wanted:
            label = 'the contingencies screened out of ' + labels[side]
            first = run_n1_blocks(command, sorted(wanted), step, active_keys, records, excluded, label, keeps[side],
                                  notify, N1_METHOD_P, wanted, 'adding')
            result = dict(result, added=retry_nonconverged(command, first, step, active_keys, records, excluded, label,
                                                           keeps[side], notify, N1_METHOD_P))
        completed.append(result)
    return completed


def _branch_data(branch):
    """(cubicles, reactance p.u. at 100 MVA, rating MVA) of a line or two-winding transformer; raises without data."""
    if class_name(branch) == 'ElmLne':
        cubicles = [branch.GetAttribute(name) for name in ('bus1', 'bus2')]
        kind = safe_attr(branch, 'typ_id')
        parts = [(kind, branch.GetAttribute('dline'))] if kind is not None else [
            (safe_attr(section, 'typ_id'), safe_attr(section, 'dline')) for section in branch.GetContents('*.ElmLnesec', 1)]
        if not parts or any(part is None or length is None for part, length in parts):
            raise ValueError('line without type')
        voltage = cubicles[0].GetAttribute('cterm').GetAttribute('uknom')
        parallel = branch.GetAttribute('nlnum')
        ohm = sum(part.GetAttribute('xline') * length for part, length in parts)
        current = min(part.GetAttribute('sline') for part, _length in parts)
        return cubicles, ohm / parallel * 100.0 / voltage ** 2, math.sqrt(3) * voltage * current * parallel
    cubicles = [branch.GetAttribute(name) for name in ('bushv', 'buslv')]
    kind, parallel = branch.GetAttribute('typ_id'), branch.GetAttribute('ntnum')
    power = kind.GetAttribute('strn')
    return cubicles, kind.GetAttribute('uktr') / (power * parallel), power * parallel


def network_model(app, branches, switched_off):
    """(modelled branches, ends, node count, reactances, ratings) without the `switched_off` equipment.

    A branch whose data cannot be read, or that is open or switched off, is left out: its contingency is then
    calculated in AC at every study time.
    """
    parent = {}

    def root(key):
        parent.setdefault(key, key)
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    for switch in app.GetCalcRelevantObjects('*.ElmCoup') or []:
        if object_key(switch) in switched_off or safe_attr(switch, 'on_off') != 1 or safe_attr(switch, 'outserv', 0) == 1:
            continue
        ends = _connection_terminals(switch)
        if len(ends) == 2:
            parent[root(object_key(ends[0]))] = root(object_key(ends[1]))
    modelled, ends, reactance, rating, numbers = [], [], [], [], {}
    for branch in branches:
        if object_key(branch) in switched_off or safe_attr(branch, 'outserv', 0) == 1:
            continue
        try:
            cubicles, x, s = _branch_data(branch)
            terminals = [object_key(cubicle.GetAttribute('cterm')) for cubicle in cubicles]
            if not x > 0 or not s > 0 or any(key in switched_off for key in terminals) or not all(
                    cubicle.IsClosed() for cubicle in cubicles):
                continue
        except Exception:
            continue
        ends.append(tuple(numbers.setdefault(root(key), len(numbers)) for key in terminals))
        modelled.append(branch)
        reactance.append(x)
        rating.append(s)
    return modelled, ends, len(numbers), reactance, rating


def lodf_matrix(ends, nodes, reactance):
    """(LODF[k, j] of every branch pair from the DC model, branches whose outage splits the network)."""
    with environment.site_packages():
        import numpy as np
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import connected_components
        from scipy.sparse.linalg import splu

    count = len(ends)
    rows = np.repeat(np.arange(count), 2)
    columns = np.array(ends).ravel()
    incidence = coo_matrix((np.tile([1.0, -1.0], count), (rows, columns)), shape=(count, nodes)).tocsr()
    susceptance = 1.0 / np.array(reactance)
    nodal = (incidence.T.multiply(susceptance) @ incidence).tocsc()
    _, island = connected_components(nodal, directed=False)
    slack = {int(np.argmax(island == number)) for number in range(island.max() + 1)}
    free = np.array([node for node in range(nodes) if node not in slack])
    angles = np.zeros((nodes, count))
    angles[free] = splu(nodal[free][:, free].tocsc()).solve(incidence.T.toarray()[free])
    ptdf = susceptance[:, None] * (incidence @ angles)
    remaining = 1.0 - np.diag(ptdf)
    bridge = np.abs(remaining) < 1e-6
    lodf = np.divide(ptdf, np.where(bridge, 1.0, remaining))
    np.fill_diagonal(lodf, -1.0)
    lodf[:, bridge] = 0.0
    return lodf, set(np.flatnonzero(bridge).tolist())


def highest_lodf(lodf, outages, branches):
    """(factor, outage, line or transformer): the largest share of its flow an outaged branch moves to another one."""
    if not outages or len(branches) < 2:
        return None
    others = abs(lodf[:, outages])
    others[outages, range(len(outages))] = 0.0      # a branch gives up its own flow entirely
    branch, column = divmod(int(others.argmax()), len(outages))
    return float(lodf[branch, outages[column]]), object_name(branches[outages[column]]), object_name(branches[branch])


def worked_estimate(p, estimate, limits, lodf, outages, branches):
    """The estimate of one study time in numbers, one row per outage of `outages` = {key: branch number}, the worst
    first: (outage key, the line or transformer it loads most relative to its limit, the n-0 flow of that branch in MW,
    the factor, the n-0 flow of the outaged branch in MW, the estimated loading in %).
    """
    found = []
    for key, number in outages.items():
        above = estimate[number] - limits
        branch = int(above.argmax())
        found.append((float(above[branch]), key, object_name(branches[branch]), float(p[branch]),
                      float(lodf[branch, number]), float(p[number]), float(estimate[number][branch])))
    return [row[1:] for row in sorted(found, key=lambda row: -row[0])]


def lodf_estimate(p, q, loading, lodf, rating, outages=None):
    """Estimated loading [outage j, element k] in % from the n-0 flows of one time step; `outages` = the outaged
    branches, a row each (None: every branch). A branch is 0 after its own outage."""
    import numpy as np

    rating = np.array(rating)
    apparent = 100.0 * np.hypot(p, q) / rating
    # Correct the flow based loading by what PowerFactory reports for n-0 (voltage, current rating).
    factor = np.where(apparent > 5.0, loading / np.where(apparent > 5.0, apparent, 1.0), 1.0)
    if outages is None:
        outages = np.arange(len(p))
    after = p[None, :] + (lodf[:, outages] * p[outages]).T
    estimate = factor * 100.0 * np.hypot(after, q[None, :]) / rating
    estimate[np.arange(len(outages)), outages] = 0.0
    return estimate


def _n0_flows(study_case, qds, branches, times, step, active_keys, records):
    """n-0 flows of `branches` at every step of the period of `times` from one quasi-dynamic simulation.

    (first time, P, Q, loading as steps x branches, steps without convergence). Everything written is restored.
    """
    import numpy as np

    period = sweep_period(times, step)
    monitors = []

    def record_in(target):
        while monitors:
            made.delete(monitors.pop())
        for number, branch in enumerate(branches):
            side = 'bus1' if class_name(branch) == 'ElmLne' else 'bushv'
            monitor = made.create(target, 'IntMon', '{}screen_{:05d}'.format(SNAPSHOT_PREFIX, number),
                                  'variables of the screening simulation')
            monitors.append(monitor)
            monitor.SetAttribute('obj_id', branch)
            monitor.SetAttribute('vars', ['m:P:' + side, 'm:Q:' + side, 'c:loading'])

    def simulate(target):
        if finite_number(qds.Execute()) != 0:
            raise OutageAssessmentError('the screening simulation (ComStatsim) ended with an error code')
        return safe_attr(qds, 'results') or target

    with StateGuard() as made:
        result, own = safe_attr(qds, 'results'), None
        if result is None:
            result = own = made.create(study_case, 'ElmRes', SNAPSHOT_PREFIX + 'screening',
                                       'result object of the screening simulation')
        record_in(result)
        with StateGuard() as guard:
            if own is not None and not guard.set(qds, 'results', own, 'result object of the screening simulation'):
                raise OutageAssessmentError('ComStatsim did not take a result object for the screening')
            size, unit = step_setting(step)
            for attribute, value in (('stepUnit', unit), ('stepSize', size),
                                     (PLANNED_OUTAGE_OPTION, 1 if active_keys else 0)):
                if not guard.set(qds, attribute, value, 'screening simulation [{}]'.format(attribute)):
                    raise OutageAssessmentError('ComStatsim did not take [{}] for the screening'.format(attribute))
            if active_keys:
                _isolate_outages(guard, active_keys, records, 'the screening simulation')
            refused = _write_qds_period(guard, qds, int(round(period[0])), int(round(period[-1] + step)))
            if refused:
                raise OutageAssessmentError('ComStatsim did not take [{}] for the screening'.format(refused))
            written = simulate(result)
            if object_key(written) != object_key(result):
                # PowerFactory wrote into a result object of its own, which lacks the n-0 variables.
                record_in(written)
                written = simulate(written)
            written.Load()
            try:
                rows = int(written.GetNumberOfRows())
                if rows != len(period):
                    raise OutageAssessmentError('the screening simulation wrote {} rows for {} time steps'.format(
                        rows, len(period)))
                position = {object_key(branch): number for number, branch in enumerate(branches)}
                data = {name: np.zeros((rows, len(branches))) for name in ('P', 'Q', 'L')}
                unusable = np.zeros(rows, dtype=bool)
                filled = set()
                for index in range(int(written.GetNumberOfColumns())):
                    variable = str(written.GetVariable(index))
                    if variable == 'b:noconv':
                        unusable |= np.array([tuple(_status_pair(written.GetValue(row, index))) != (0, 0)
                                              for row in range(rows)])
                        continue
                    element = written.GetObject(index)
                    number = position.get(object_key(element)) if element is not None else None
                    if number is None:
                        continue
                    name = 'L' if variable == 'c:loading' else 'P' if variable.startswith('m:P') else 'Q'
                    for row in range(rows):
                        code, value = _status_pair(written.GetValue(row, index))
                        if code != 0:
                            unusable[row] = True  # no value is not zero: the step is not estimated
                        else:
                            data[name][row, number] = value
                    filled.add((name, number))
                if len(filled) != 3 * len(branches):
                    raise OutageAssessmentError("the screening simulation recorded {} of {} n-0/(n-0)' series".format(
                        len(filled), 3 * len(branches)))
            finally:
                written.Release()
        return period[0], data['P'], data['Q'], data['L'], unusable


def _active_at(records, active_keys, windows, moment):
    """The equipment switched off at `moment` by the outages of one side; an unknown window counts as active."""
    off = set()
    for record in records:
        if record['key'] not in active_keys:
            continue
        begin, end = windows.get(record['key']) or record.get('window') or (None, None)
        if (begin is None or begin <= moment) and (end is None or moment < end):
            off.update(record.get('component_keys') or ())
    return frozenset(off)


def lodf_topologies(app, study_case, qds, command, times, step, sides, records, windows, excluded, what, notify=None,
                    stages=()):
    """Every topology of every side with its distribution factors and n-0 flows, one at a time.

    A topology is the equipment one side switches off at its study times together with the `stages` of the project
    then in force. `what` names the method in messages. Yields {'side', 'moments', 'switched_off', 'modelled' (the
    lines and transformers of the DC model), 'bridges', 'lodf', 'rating', 'limits', 'outages' = {outage key:
    branch number} with an estimate, 'always' = the keys without, 'every' = every outage as (ComOutage, elements),
    'first', 'p', 'q', 'loading', 'unusable'}. The network is read at its own study time where a stage takes effect
    within the period, and stays there until the next topology is asked for.
    """
    if qds is None:
        raise OutageAssessmentError('the {} needs the quasi-dynamic simulation (ComStatsim) for the n-0/(n-0)\' '
                                    'flows'.format(what))
    skipped = {object_key(outage) for outage in excluded}
    defined = [(outage, elements) for outage, elements in contingency_equipment(command)
               if object_key(outage) not in skipped and elements and safe_attr(outage, 'outserv', 0) in (0, False)]
    # A simulation leaves the study time on its last step, so with a stage in the period every group sets its own.
    changing = bool(stages and times and moments_to_read(stages, study_moment(app), min(times), max(times)))
    for side, active_keys in enumerate(sides):
        groups = {}
        for moment in times:
            key = _active_at(records, active_keys, windows, moment), stages_in_force(stages, moment)
            groups.setdefault(key, []).append(moment)
        for (switched_off, _in_force), moments in groups.items():
            with study_time_at(app, moments[0] if changing else None):
                branches = [branch for kind in ('ElmLne', 'ElmTr2')
                            for branch in app.GetCalcRelevantObjects('*.' + kind) or []
                            if safe_attr(branch, 'outserv', 0) != 1]
                modelled, ends, nodes, reactance, rating = network_model(app, branches, switched_off)
                if not modelled:
                    raise OutageAssessmentError('no line or transformer could be modelled for the {}'.format(what))
                lodf, bridges = lodf_matrix(ends, nodes, reactance)
                position = {object_key(branch): number for number, branch in enumerate(modelled)}
                modelled_outages, always = {}, set()
                for outage, elements in defined:
                    number = position.get(object_key(elements[0])) if len(elements) == 1 else None
                    if number is None or number in bridges:
                        always.add(object_key(outage))
                    else:
                        modelled_outages[object_key(outage)] = number
                if notify:
                    notify("{}: n-0/(n-0)' simulation for {} study time(s) of one topology; the loading after "
                           "{} contingencies is estimated, {} have no estimate.".format(
                               what[0].upper() + what[1:], len(moments), len(modelled_outages), len(always)))
                first, p, q, loading, unusable = _n0_flows(study_case, qds, modelled, moments, step, active_keys, records)
                yield {'side': side, 'moments': list(moments), 'switched_off': switched_off, 'modelled': modelled,
                       'lodf': lodf, 'bridges': bridges, 'rating': rating, 'outages': modelled_outages, 'always': always,
                       'every': defined, 'first': first, 'p': p, 'q': q, 'loading': loading, 'unusable': unusable,
                       'limits': [_loading_limit_of('line' if class_name(branch) == 'ElmLne' else 'transformer')
                                  for branch in modelled]}


def _ranked_limits(branches, limits):
    """`limits` with infinity for the branches outside the report grids, so that none of them decides which study time is
    the worst: their results are not read. Unchanged when no line or transformer lies in the report grids."""
    inside = [element_in_scope(branch) for branch in branches]
    return [limit if found else math.inf for limit, found in zip(limits, inside)] if any(inside) else limits


def screen_n1_e(app, study_case, qds, command, times, step, sides, records, windows, excluded, notify=None, stages=()):
    """E: LODF estimates from the n-0 flows; a Selection of the worst study time of every topology, with every
    contingency.

    The worst study time of a topology (lodf_topologies) has the highest estimated loading of a line or transformer in
    the report grids, relative to its limit, after any outage the DC model can estimate (generators, loads,
    three-winding transformers and others, and outages that split the network, have no estimate; without any estimable
    outage the n-0 loading ranks). A study time without a flow result is not ranked; a topology without any is
    calculated at all its study times.

    A group of the result also holds 'estimable' (the outages with an estimate), 'always' (those without), 'unusable'
    (study times without a flow result) and 'scores' = {study time: (estimated loading in %, the same relative to
    the limit, outage key or None, name of that branch)}.
    """
    chosen, topologies, every = set(), [], set()
    with closing(lodf_topologies(app, study_case, qds, command, times, step, sides, records, windows, excluded,
                                 'flow estimate', notify, stages)) as walk:
        for found in walk:
            every = {object_key(outage) for outage, _elements in found['every']}
            moments, modelled, modelled_outages = found['moments'], found['modelled'], found['outages']
            lodf, rating, limits = found['lodf'], found['rating'], _ranked_limits(modelled, found['limits'])
            first, p, q, loading, unusable = (found[name] for name in ('first', 'p', 'q', 'loading', 'unusable'))
            topology = {'side': found['side'], 'moments': list(moments), 'estimable': len(modelled_outages),
                        'always': sorted(found['always']), 'unusable': [], 'scores': {},
                        'lodf': highest_lodf(lodf, sorted(modelled_outages.values()), modelled)}
            for moment in moments:
                row = int(round((moment - first) / step))
                if unusable[row]:
                    topology['unusable'].append(moment)
                    continue
                if modelled_outages:
                    estimate = lodf_estimate(p[row], q[row], loading[row], lodf, rating)
                    excess = estimate - limits
                    worst = excess.argmax(axis=1)
                    key, number = max(modelled_outages.items(), key=lambda item: excess[item[1]][worst[item[1]]])
                    branch = worst[number]
                    value, above = estimate[number][branch], excess[number][branch]
                else:
                    key = None
                    branch = max(range(len(modelled)), key=lambda number: loading[row][number] - limits[number])
                    value, above = loading[row][branch], loading[row][branch] - limits[branch]
                topology['scores'][moment] = (float(value), float(above), key, object_name(modelled[branch]))
            topology['ranking'] = sorted(topology['scores'],
                                         key=lambda moment: (-topology['scores'][moment][1], moment))
            topology['chosen'] = topology['ranking'][:1] or list(moments)
            if topology['ranking'] and modelled_outages:        # only shown: what the worst study time was taken for
                row = int(round((topology['ranking'][0] - first) / step))
                topology['worked'] = worked_estimate(p[row], lodf_estimate(p[row], q[row], loading[row], lodf, rating),
                                                     limits, lodf, modelled_outages, modelled)
            chosen.update(topology['chosen'])
            topologies.append(topology)
            if notify:
                if topology['ranking']:
                    value, _above, key, element = topology['scores'][topology['ranking'][0]]
                    notify('Flow estimate: the worst of these study times is {} with an estimated {:.1f} % on {}.'.format(
                        times_text(topology['ranking'][:1]), value, element))
                else:
                    notify('WARNING: the flow estimate has no n-0 result for this topology; all its study times are '
                           'calculated.')
    return Selection({moment: set(every) for moment in sorted(chosen)}, topologies)


@timed("n-1: find what (n-1)' makes critical")
def n1_targets(data, defined=(), gone=None, parameters=None):
    """{study time: contingencies for which n-1 is needed}, from the (n-1)' result `data`.

    Needed: a value beyond its limit, no convergence, or no row for a contingency of `defined` that
    `gone` (n1_not_in_operation) does not name for that time (leave `defined` empty for a screened result, which has no row for
    what it did not select). None when the recording limits do not prove the values they hold back: then every
    contingency is needed.
    """
    parameters = parameters or classification_parameters()
    margins = {criterion: parameters[CRITERION_QUANTITY[criterion]]['limit'] + parameters['numeric']
               for criterion in CRITERIA}
    thresholds = {element: element_thresholds(data, element) for element in data['elements']}
    bounds = data.get('recording_limits') or {}
    if not all(_inside_recording(criterion, bounds.get(CRITERION_QUANTITY[criterion]), threshold, margins[criterion])
               for found in thresholds.values() for criterion, threshold in found.items()):
        return None
    wanted = {}
    for moment, values in data['times'].items():
        keys = set((data.get('nonconverged') or {}).get(moment) or ())
        for (contingency, element, _quantity), value in values.items():
            if value is None or contingency in keys:
                continue
            for criterion, threshold in thresholds.get(element, {}).items():
                size = criterion_violation(criterion, value, threshold)
                if size is not None and size > margins[criterion]:
                    keys.add(contingency)
        if defined:
            present = (data.get('present') or {}).get(moment)
            if present is None:
                present = {key[0] for key in values}
            keys.update(set(defined) - set(present) - set((gone or {}).get(moment) or ()))
        wanted[moment] = keys
    return wanted


def _case_targets(equipment, scenario, excluded, off, cut_off, screened):
    """n1_targets of the (n-1)' sweep of a case; `off` = its planned outages (outage_windows), `cut_off` as in
    n1_not_in_operation()."""
    elements_of = {object_key(outage): {object_key(element) for element in elements} for outage, elements in equipment}
    defined = () if screened else analysed_contingencies(equipment, {object_key(outage) for outage in excluded})
    present = None if screened else {moment: found for moment, found in (scenario.get('present') or {}).items()
                                     if moment not in (scenario.get('uncalculated') or {})}
    return n1_targets(scenario, defined, n1_not_in_operation(elements_of, off, scenario['times'], cut_off, present))
