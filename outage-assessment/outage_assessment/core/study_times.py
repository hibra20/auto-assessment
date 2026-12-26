"""The study times of n-1 and (n-1)', grouped by what is switched off at them; only the HTML report shows this."""

from __future__ import annotations

from ..config import N1_METHOD_FULL, N1_METHOD_NAMES, N1_PRIME, N1_REFERENCE
from ..values import _format_pf_time, unique_time_labels
from .network_states import changing_stages, stage_label


def _letter(number):
    return chr(65 + number) if number < 26 else chr(64 + number // 26) + chr(65 + number % 26)


def _active(records, windows, moment):
    """The planned outages in force at `moment`; an open or unknown end of a window always counts."""
    found = []
    for record in records:
        begin, end = windows.get(record['key']) or record.get('window') or (None, None)
        if (begin is None or begin <= moment) and (end is None or moment < end):
            found.append(record)
    return found


def _estimate(trace, calculated, names, level, moments):
    """Which of the `moments` of one topology and level the flow estimate selected, why, and the outages calculated
    there; None when nothing was selected (another method, or a result of every study time).

    `trace` = the groups of the estimate (screening.screen_n1_e, with 'level' and 'fallback'), `calculated` =
    {study time: (contingencies with a row, not converged ones)}; a result evaluated again has no trace.

    'rows' = one per study time: {position (in `moments`), why, rank (1 = worst), value (highest estimated loading in
    %), element (that branch), outage (after which; None for the n-0 loading), carried (contingencies that had not
    converged at a study time ranked above), calculated and failed (outage names)}. why: 'worst', 'next', 'other'
    (selected for another topology or side), 'no_flow' (the topology has no flow result, so all are calculated),
    'kept' (calculated, the estimate is not kept with the result), 'not' and 'not_flow' (not calculated; lower
    estimate or no flow result).

    'lodf' = the largest distribution factor of the topology ({value, outage, element}), None when not kept.
    'worked' = the estimate of its worst study time, one row per outage with an estimate (screening.worked_estimate).
    """
    groups = {round(moment): group for group in trace if group['level'] == level for moment in group['moments']}
    calculated = {round(moment): found for moment, found in (calculated or {}).items()}
    mine = [groups.get(round(moment)) for moment in moments]
    if not any(mine) and not any(round(moment) in calculated for moment in moments):
        return None

    def named(keys):
        return sorted((names.get(key, key) for key in keys), key=str.casefold)
    rows = []
    for position, (moment, group) in enumerate(zip(moments, mine)):
        at, found = round(moment), calculated.get(round(moment))
        row = {'position': position, 'rank': None, 'value': None, 'element': None, 'outage': None, 'carried': None,
               'calculated': named(found[0]) if found else [], 'failed': named(found[1]) if found else []}
        scores = ranking = carried = ()
        if group is not None:
            scores = {round(other): score for other, score in group['scores'].items()}
            ranking = [round(other) for other in group['ranking']]
            carried = {round(other): count for other, count in group.get('fallback', {}).items()}
        score = scores.get(at) if group is not None else None
        if score is not None:
            value, _above, key, element = score
            row.update(rank=ranking.index(at) + 1, value=value, element=element,
                       outage=None if key is None else names.get(key, key))
        if found is None:
            row['why'] = 'not_flow' if group is not None and score is None else 'not'
        elif group is None:
            row['why'] = 'kept'
        elif ranking[:1] == [at]:
            row['why'] = 'worst'
        elif at in carried:
            row.update(why='next', carried=carried[at])
        else:
            row['why'] = 'other' if ranking else 'no_flow'
        rows.append(row)
    seen = [group for group in mine if group is not None]
    factors = [group['lodf'] for group in seen if group.get('lodf')]
    largest = max(factors, key=lambda item: abs(item[0])) if factors else None
    worked = next((group['worked'] for group in seen if group.get('worked')), [])
    return {'worked': [{'outage': names.get(key, key), 'element': element, 'p_k': p_k, 'lodf': factor, 'p_j': p_j,
                        'loading': loading} for key, element, p_k, factor, p_j, loading in worked],
            'lodf': None if largest is None else dict(zip(('value', 'outage', 'element'), largest)),
            'estimable': max((group['estimable'] for group in seen), default=None),
            'always': named({key for group in seen for key in group['always']}),
            'unusable': sum(1 for moment, group in zip(moments, mine)
                            if group is not None and round(moment) in {round(other) for other in group['unusable']}),
            'rows': rows}


def report_study_times(results, background, stages=()):
    """One row per case, level and topology: {case, level, method, topology, off, times, counts, states, estimate
    (_estimate)}.

    A topology is the set of equipment switched off together with the expansion `stages` that have taken effect since
    the first study time of the run, with the same letter wherever it occurs. `counts` are the
    contingencies calculated in AC at each study time. `background` = the outages that are on both sides.
    """
    letters, rows = {}, []
    changing = changing_stages(stages, [hour[1] for result in results for hour in (result.get('n1') or {}).get('hours') or ()])
    for result in results:
        entry = result.get('n1') or {}
        hours = entry.get('hours')
        if not hours:
            continue
        plan = result.get('plan') or {}
        members, windows = list(plan.get('members') or ()), plan.get('windows') or {}
        method = entry.get('method') or N1_METHOD_FULL
        blocks = {}
        for level, moment, count, state in sorted(hours, key=lambda row: (row[0] != N1_REFERENCE, row[1])):
            records = list(background) + (members if level == N1_PRIME else [])
            active = _active(records, windows, moment)
            off = frozenset(part for record in active for part in record.get('component_keys') or (record['key'],))
            in_force = tuple(stage_label(stage) for stage in changing if stage['time'] <= moment)
            block = blocks.get((level, off, in_force))
            if block is None:
                letter = letters.setdefault((off, in_force), _letter(len(letters)))
                block = blocks[level, off, in_force] = {
                    'case': result['name'], 'level': level,
                    'method': 'full AC' if method == N1_METHOD_FULL else N1_METHOD_NAMES.get(method, method),
                    'topology': letter, 'stages': list(in_force), 'moments': [], 'stamps': [], 'counts': [], 'states': [],
                    'off': ['{} ({})'.format(record.get('name') or record['key'], record.get('equipment_name') or '-')
                            for record in active]}
            block['moments'].append(moment)
            block['stamps'].append(_format_pf_time(moment))    # as a finding names its study time
            block['counts'].append(count)
            block['states'].append(state)
        for (level, _off, _in_force), block in blocks.items():
            block['estimate'] = _estimate(entry.get('estimate_trace') or (),
                                          (entry.get('calculated') or {}).get(level), entry.get('names') or {}, level,
                                          block['moments'])
            block['times'] = unique_time_labels([moment / 3600.0 for moment in block.pop('moments')])
            rows.append(block)
    return rows
