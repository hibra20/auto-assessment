"""Key figures of the planning cases and what connects the four network states; only the HTML report shows this."""

from __future__ import annotations

from ..config import LOADING_CATEGORIES, N1_PRIME, N1_PRIME_ALONE
from .series import row_steps


def _moves(before, after):
    """[elements beyond a limit only after the step, only before it]; None when one of the two states is unknown."""
    return None if before is None or after is None else [len(after - before), len(before - after)]


def _n0(result):
    """(n-0 set, (n-0)' set, overloaded elements, figures) of a case over its assessed time steps."""
    records = [record for found in (result.get('comparison') or {}).values() for record in found]
    if not (result.get('assessment') or {}).get('rows'):
        return None, None, set(), {}
    in_case = [record for record in records if not record['out_of_service'] and record['violation_hours'] > 0]
    before = {record['item']['key'] for record in records if record['ref_violation_hours'] > 0}
    loadings = [record for record in records if record['item']['category'] in LOADING_CATEGORIES]
    overloaded = [record for record in in_case if record['item']['category'] in LOADING_CATEGORIES]
    figures = {}
    if overloaded:
        longest = max(overloaded, key=lambda record: record['violation_hours'])
        figures['longest'] = {'hours': longest['violation_hours'], 'element': longest['item']['element_name'],
                              'share': longest['violation_hours'] / (sum(row_steps(result['hours'])) or 1.0)}
    raised = [record for record in loadings if (record['coincident_delta'] or 0.0) > 0 and not record['out_of_service']]
    if raised:
        most = max(raised, key=lambda record: record['coincident_delta'])
        figures['change'] = {'value': most['coincident_delta'], 'element': most['item']['element_name'],
                             'time': most['coincident_time']}
    return (before, {record['item']['key'] for record in in_case},
            {record['item']['key'] for record in overloaded}, figures)


def _n1(entry):
    """(n-1 set, (n-1)' set, overloaded elements, figures) of a case over its study times."""
    statistics = entry.get('statistics')
    if entry.get('status') != 'EVALUATED' or not statistics:
        return None, None, set(), {}
    own = entry.get('reference_statistics')
    reference = None if own is None else set(own['critical_set'])
    if statistics['level'] not in (N1_PRIME, N1_PRIME_ALONE):      # n-1 only: no planned outage was applied
        return reference, None, set(), {}
    names, times = statistics['meta']['elements'], {}
    case = {element for register in statistics['register'].values() for element in register['elements']}
    for event in statistics['events_top']:
        if event['criterion'] == 'loading' and (event['violation'] or 0.0) > 0:
            times.setdefault(event['element'], set()).add(event['time'])
    figures = {}
    if times:
        most = min(times, key=lambda element: (-len(times[element]), str(names.get(element, element))))
        figures['longest'] = {'times': len(times[most]), 'element': names.get(most, most),
                              'of': statistics['coverage']['times_calculated']}
    raised = statistics['max_worsening'].get('loading')
    if raised and statistics['level'] == N1_PRIME:
        figures['change'] = {'value': raised['change'], 'element': names.get(raised['element'], raised['element']),
                             'contingency': statistics['meta']['contingencies'].get(raised['contingency'],
                                                                                    raised['contingency'])}
    return reference, case, set(times), figures


def _lodf(entry):
    """The largest outage distribution factor of the topologies of the flow estimate; None without one."""
    found = [group['lodf'] for group in entry.get('estimate_trace') or () if group.get('lodf')]
    if not found:
        return None
    value, outage, element = max(found, key=lambda item: abs(item[0]))
    return {'value': value, 'outage': outage, 'element': element}


def report_key_figures(results):
    """{'cases': {case: figures}, 'overloaded' and 'shared': {level: elements of any case, of two or more cases}}.

    'states' counts the different elements beyond a limit in n-0, (n-0)', n-1 and (n-1)', None where not calculated;
    'moves' = [added, gone] of each step between two of them. n-0 is taken over the time steps (n-0)' is assessed at, so
    both sides of a step cover the same time.
    """
    cases, sets = {}, {'n0': [], 'n1': []}
    for result in results:
        if not result.get('plan'):
            continue
        entry = result.get('n1') or {}
        n0, n0_case, n0_over, n0_figures = _n0(result)
        n1, n1_case, n1_over, n1_figures = _n1(entry)
        sets['n0'].append(n0_over)
        sets['n1'].append(n1_over)
        states = {'n0': n0, 'n0_case': n0_case, 'n1': n1, 'n1_case': n1_case}
        cases[result['name']] = {
            'states': {name: None if found is None else len(found) for name, found in states.items()},
            'moves': {'outage': _moves(n0, n0_case), 'outage_after': _moves(n1, n1_case),
                      'contingency': _moves(n0, n1), 'contingency_case': _moves(n0_case, n1_case)},
            'n0': dict(n0_figures, overloaded=len(n0_over)), 'n1': dict(n1_figures, overloaded=len(n1_over)),
            'lodf': _lodf(entry)}
    return {'cases': cases,
            'overloaded': {level: len(set().union(*found)) for level, found in sets.items()},
            'shared': {level: sum(1 for element in set().union(*found) if sum(element in one for one in found) > 1)
                       for level, found in sets.items()}}
