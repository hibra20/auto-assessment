"""Write an example of the interactive HTML report with an invented network: python ui/build_html_example.py [folder]

Two weeks in steps of one hour, three grids with 380 and 110 kV, three planning cases, n-0/(n-0)' and n-1/(n-1)'. The
flows come from a small DC load flow in this file, the assessment and the tables from the package. Nothing here comes
from a PowerFactory model.
"""
from __future__ import annotations

import json
import math
import random
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'outage-assessment'))
from outage_assessment import values as oa_values  # noqa: E402
from outage_assessment.config import N1_PRIME, N1_REFERENCE, PLAN_READY  # noqa: E402
from outage_assessment.core import cases as core_cases  # noqa: E402
from outage_assessment.core import compare as core_compare  # noqa: E402
from outage_assessment.core import key_figures as core_key_figures  # noqa: E402
from outage_assessment.core import judgement as core_judgement  # noqa: E402
from outage_assessment.core import profiles as core_profiles  # noqa: E402
from outage_assessment.core import series as core_series  # noqa: E402
from outage_assessment.core import study_times as core_study_times  # noqa: E402
from outage_assessment.html_report import launch, make_report  # noqa: E402
from outage_assessment.n1 import evaluate as n1_evaluate  # noqa: E402
from outage_assessment.report import payload as report_payload  # noqa: E402
from outage_assessment.report import publish as report_publish  # noqa: E402

START = datetime(2027, 2, 1).timestamp() / 3600.0
HOURS = 14 * 24
STUDY = 'Winter maintenance 2027 (invented example)'
GRIDS = {'N': 'North', 'C': 'Centre', 'S': 'South'}
RANDOM = random.Random(7)

BUSES = ['N380', 'E380', 'S380', 'W380', 'C380'] + [grid + str(number) for grid in 'NCS' for number in range(1, 7)]
# (name, from, to, reactance)
BRANCHES = [('380 ' + a[0] + '-' + b[0] + tail, a, b, 0.02) for a, b, tail in (
    ('N380', 'E380', ''), ('E380', 'S380', ''), ('S380', 'W380', ''), ('W380', 'N380', ''), ('N380', 'C380', ' 1'),
    ('N380', 'C380', ' 2'), ('C380', 'S380', ''), ('C380', 'E380', ''))]
for grid in 'NCS':
    BRANCHES += [('110 {}{}-{}{}'.format(grid, a, grid, b), grid + str(a), grid + str(b), 0.09) for a, b in (
        (1, 2), (2, 3), (3, 4), (4, 5), (5, 6), (6, 1), (2, 5))]
    BRANCHES += [('T {} {}'.format(GRIDS[grid], number), grid + '380', grid + str(low), 0.05) for number, low in ((1, 1), (2, 4))]
BRANCHES += [('110 N4-C1', 'N4', 'C1', 0.12), ('110 C4-S1', 'C4', 'S1', 0.12), ('110 N6-C6', 'N6', 'C6', 0.14)]
NAMES = [branch[0] for branch in BRANCHES]

CASES = (  # id, name, ((outage, equipment, first hour, last hour), ...); a case is a package of several outages
    ('C1', 'Maintenance North', (('FS 380 N-C 1', '380 N-C 1', 56, 104), ('FS 110 N2-N3', '110 N2-N3', 64, 92),
                                 ('FS T North 1', 'T North 1', 80, 120))),
    ('C2', 'Renewal Centre', (('FS T Centre 1', 'T Centre 1', 128, 176), ('FS 110 C2-C5', '110 C2-C5', 152, 188),
                              ('FS 380 C-S', '380 C-S', 140, 164))),
    ('C3', 'Combined works', (('FS 380 N-C 1', '380 N-C 1', 200, 248), ('FS T Centre 1', 'T Centre 1', 212, 260),
                              ('FS 110 S3-S4', '110 S3-S4', 224, 272), ('FS 380 E-S', '380 E-S', 236, 250))))


def inverse(off):
    """The bus impedance matrix without the branches in `off`; None when the network falls apart."""
    size = len(BUSES)
    place = {bus: number for number, bus in enumerate(BUSES)}
    matrix = [[0.0] * size + [float(row == column) for column in range(size)] for row in range(size)]
    for name, a, b, reactance in BRANCHES:
        if name not in off:
            i, j = place[a], place[b]
            for row, column, sign in ((i, i, 1), (j, j, 1), (i, j, -1), (j, i, -1)):
                matrix[row][column] += sign / reactance
    matrix[0][0] += 1e3  # the slack
    for column in range(size):
        pivot = max(range(column, size), key=lambda row: abs(matrix[row][column]))
        if abs(matrix[pivot][column]) < 1e-9:
            return None
        matrix[column], matrix[pivot] = matrix[pivot], matrix[column]
        factor = matrix[column][column]
        matrix[column] = [value / factor for value in matrix[column]]
        for row in range(size):
            if row != column and matrix[row][column]:
                factor = matrix[row][column]
                matrix[row] = [value - factor * other for value, other in zip(matrix[row], matrix[column])]
    return [row[size:] for row in matrix]


def injections():
    """Per hour the active and reactive power of every bus: load by day and week, wind in the north."""
    size = {bus: RANDOM.uniform(14, 34) * (1.3 if bus[0] == 'C' else 1.0) for bus in BUSES if not bus.endswith('380')}
    wind, found = 0.5, []
    for hour in range(HOURS):
        clock, day = hour % 24, hour // 24
        shape = 0.62 + 0.25 * math.exp(-((clock - 11) / 4.0) ** 2) + 0.36 * math.exp(-((clock - 18.5) / 2.6) ** 2)
        shape *= 0.8 if day % 7 > 4 else 1.0
        wind = min(1.0, max(0.05, wind + RANDOM.gauss(0, 0.07) + 0.03 * math.sin(hour / 27.0)))
        load = {bus: size[bus] * shape * RANDOM.uniform(0.95, 1.05) for bus in size}
        active = [-load.get(bus, 0.0) for bus in BUSES]
        for bus, share in (('N3', 90), ('N5', 70), ('N380', 160)):
            active[BUSES.index(bus)] += share * wind
        for bus, share in (('S380', 0.3), ('E380', 0.4), ('W380', 0.3)):
            active[BUSES.index(bus)] -= share * sum(active)
        found.append((active, [-0.33 * load.get(bus, 0.0) for bus in BUSES]))
    return found


def solve(matrix, vector):
    return [sum(value * other for value, other in zip(row, vector)) for row in matrix]


def flows(matrix, active, off):
    angles = dict(zip(BUSES, solve(matrix, active)))
    return [0.0 if name in off else abs(angles[a] - angles[b]) / reactance for name, a, b, reactance in BRANCHES]


def voltages(matrix, reactive):
    return [1.06 + 0.04 * value for value in solve(matrix, reactive)]


def off_at(outages, hour):
    return frozenset(equipment for _name, equipment, first, last in outages if first <= hour < last)


class Network:
    """Flows and voltages per hour and set of equipment out of service, with ratings that fit the base network."""

    def __init__(self):
        self.power, self.matrices = injections(), {}
        base = [flows(self.matrix(frozenset()), active, ()) for active, _ in self.power]
        peak = [max(row[column] for row in base) for column in range(len(NAMES))]
        after = [0.0] * len(NAMES)
        for name in NAMES:
            matrix = self.matrix(frozenset((name,)))
            for hour in range(0, HOURS, 6):
                after = [max(pair) for pair in zip(after, flows(matrix, self.power[hour][0], (name,)))]
        self.rating = [max(one / RANDOM.uniform(0.6, 0.97), two / RANDOM.uniform(0.9, 1.12), 12.0)
                       for one, two in zip(peak, after)]

    def matrix(self, off):
        if off not in self.matrices:
            self.matrices[off] = inverse(off)
        return self.matrices[off]

    def at(self, hour, off):
        """({branch: loading in %}, {bus: voltage})"""
        active, reactive = self.power[hour]
        matrix = self.matrix(off)
        return ({name: 100.0 * flow / rating for name, flow, rating in zip(NAMES, flows(matrix, active, off), self.rating)},
                dict(zip(BUSES, voltages(matrix, reactive))))


def location(name):
    if name.startswith('380') or name.endswith('380'):
        return 'Transmission'
    letter = name[4] if name.startswith('110') else name[2] if name.startswith('T ') else name[0]
    return GRIDS[letter] + ' / Substation ' + (name[2:] if name.startswith('T ') else name)


def category(name):
    return 'voltage' if name in BUSES else 'transformer' if name.startswith('T ') else 'line'


def kilovolts(name):
    return 380.0 if '380' in name or name.startswith('T ') else 110.0


def run(network, case_id, name, outages, diverged=()):
    """The quasi-dynamic result of one run, as the package takes it over from PowerFactory."""
    hours = [START + hour for hour in range(HOURS)]
    labels = oa_values.unique_time_labels(hours)
    found = [network.at(hour, off_at(outages, hour)) for hour in range(HOURS)]
    items = []
    for element in NAMES + BUSES:
        values = core_series.value_array(
            [None if hour in diverged else row[element in BUSES][element] for hour, row in enumerate(found)])
        items.append({
            'category': category(element), 'key': '\\Example\\' + element, 'element_id': element, 'element_name': element,
            'location': location(element), 'voltage_level': '{:.0f} kV'.format(kilovolts(element)),
            'nominal_kv': kilovolts(element), 'unit': 'p.u.' if element in BUSES else '%', 'variable': 'Loading',
            'limits': (0.9, 1.1) if element in BUSES else None, 'points': [], 'values': values,
            'statistics': core_series.array_statistics(values, labels)})
    return core_cases.case_result(
        {'id': case_id, 'name': name, 'hours': hours, 'absolute': True,
         'counters': {'nonconverged_rows': list(diverged)}},
        items, labels, [float(hour) for hour in range(HOURS)], 'h')


def sweep(network, outages, hours):
    """The contingency analysis: every branch fails once at every study time."""
    keys = {name: '\\Example\\' + name for name in NAMES + BUSES}
    found = {'times': {}, 'present': {}, 'absent': {}, 'elements': {key: name for name, key in keys.items()},
             'contingencies': {'\\Example\\Fail ' + name: name for name in NAMES},
             'categories': {key: category(name) for name, key in keys.items()},
             'nominal_kv': {key: kilovolts(name) for name, key in keys.items()},
             'grids': {key: location(name).split(' / ')[0] for name, key in keys.items()},
             # as a contingency analysis records: what it leaves out lies inside these and is no violation
             'recording_limits': {'loading': (80.0,), 'voltage': (0.95, 1.05)}}
    for hour in hours:
        off, values, present = off_at(outages, hour), {}, set()
        for failed in NAMES:
            if failed in off or network.matrix(off | {failed}) is None:
                continue
            contingency = '\\Example\\Fail ' + failed
            present.add(contingency)
            loading, voltage = network.at(hour, off | {failed})
            values.update({(contingency, keys[name], 'loading'): value for name, value in loading.items()
                           if name != failed and name not in off})
            values.update({(contingency, keys[name], 'voltage'): value for name, value in voltage.items()})
        moment = (START + hour) * 3600.0
        found['times'][moment], found['present'][moment], found['absent'][moment] = values, present, set()
    return found


def highest_factor(network, off):
    """(factor, outage, branch): the flow change per MW of the lost branch equals the flow a transfer of 1 MW between
    its ends causes without it."""
    found = []
    for failed, a, b, _reactance in BRANCHES:
        matrix = network.matrix(off | {failed})
        if failed not in off and matrix is not None:
            transfer = [float(bus == a) - float(bus == b) for bus in BUSES]
            found += [(flow, failed, name) for name, flow in zip(NAMES, flows(matrix, transfer, off | {failed}))]
    return max(found)


def worked(network, off, hour):
    """The estimate of one hour in numbers, as screening.worked_estimate gives it: here a DC model, so exact."""
    active = network.power[hour][0]

    def signed(without):
        angles = dict(zip(BUSES, solve(network.matrix(without), active)))
        return {name: 0.0 if name in without else (angles[a] - angles[b]) / reactance for name, a, b, reactance in BRANCHES}
    before, found = signed(off), []
    rating = dict(zip(NAMES, network.rating))
    for failed in NAMES:
        if failed in off or network.matrix(off | {failed}) is None:
            continue
        after = signed(off | {failed})
        loading, name = max((100.0 * abs(flow) / rating[name], name) for name, flow in after.items() if name != failed)
        factor = (after[name] - before[name]) / before[failed] if before[failed] else 0.0
        found.append(('\\Example\\Fail ' + failed, name, before[name], factor, before[failed], loading))
    return sorted(found, key=lambda row: -row[5])


def screen(network, sides, outages):
    """Stands for the flow estimate: per topology the study time with the highest loading after any outage, calculated
    on both sides with every contingency; the other study times lose their results. The groups of the estimate."""
    groups = []
    for number, (level, side, fixed) in enumerate(zip((N1_REFERENCE, N1_PRIME), sides, ((), outages))):
        topologies = {}
        for moment in side['times']:
            topologies.setdefault(frozenset(off_at(fixed, int(moment / 3600.0 - START))), []).append(moment)
        for off, moments in topologies.items():
            scores = {}
            for moment in moments:
                key, value = max((item for item in side['times'][moment].items() if item[0][2] == 'loading'),
                                 key=lambda item: item[1])
                scores[moment] = (value, value - 100.0, key[0], key[1].rsplit('\\', 1)[1])
            ranking = sorted(scores, key=lambda moment: (-scores[moment][1], moment))
            groups.append({'side': number, 'level': level, 'moments': moments, 'estimable': len(NAMES), 'always': [],
                           'unusable': [], 'scores': scores, 'ranking': ranking, 'chosen': ranking[:1],
                           'fallback': {}, 'lodf': highest_factor(network, off),
                           'worked': worked(network, off, int(ranking[0] / 3600.0 - START))})
    selected = {moment for group in groups for moment in group['chosen']}
    for side in sides:
        for name in ('times', 'present', 'absent'):
            side[name] = {moment: found for moment, found in side[name].items() if moment in selected}
    return groups


def n1_result(network, plan, outages, screened=False):
    hours = [hour for hour in range(HOURS) if off_at(outages, hour)]
    sides = sweep(network, (), hours), sweep(network, outages, hours)
    # the planned outages of each side with their windows, as the calculation hands them over
    windows = [(set(record['component_keys']), record['window']) for record in plan['members']]
    entry = {'status': 'CALCULATED', 'kind': N1_PRIME, 'reference': {}, 'scenario': {}, 'times': len(hours),
             'off': {N1_REFERENCE: [], N1_PRIME: windows}}
    if screened:
        sweeps = {'chosen_times': True, 'window_times': sorted(sides[0]['times'])}
        entry.update(method='E', reference=dict(sweeps), scenario=dict(sweeps), estimate_trace=screen(network, sides, outages),
                     names={'\\Example\\Fail ' + name: name for name in NAMES})
    kept, n1_evaluate.load_sides = n1_evaluate.load_sides, lambda *_sweeps: sides
    try:
        return n1_evaluate.evaluate_n1_case(
            entry, plan, {'\\Example\\Fail ' + name: {'\\Example\\' + name} for name in NAMES}, 'EXAMPLE')
    finally:
        n1_evaluate.load_sides = kept


def example():
    """(tables of the report, what only the HTML report shows)"""
    network = Network()
    reference = run(network, 'REF', 'Reference', ())
    core_compare.reference_episodes(reference)
    results, plans = [reference], []
    for case_id, name, outages in CASES:
        records = [{'key': '\\Example\\' + outage, 'id': outage, 'name': outage, 'equipment_name': equipment,
                    'component_keys': ['\\Example\\' + equipment],
                    'window': ((START + first) * 3600.0, (START + last) * 3600.0)}
                   for outage, equipment, first, last in outages]
        plan = {'id': case_id, 'name': name, 'status': PLAN_READY, 'reason': '', 'description': '', 'members': records,
                'windows': {record['key']: record['window'] for record in records}, 'warnings': []}
        case = run(network, case_id, name, outages, (210, 211, 212) if case_id == 'C3' else ())
        case['plan'] = plan
        core_compare.compare_case(case, reference, list(plan['windows'].values()),
                                  {key for record in records for key in record['component_keys']})
        case['n1'] = n1_result(network, plan, outages, screened=case_id == 'C2')
        case['profile'] = core_profiles.run_profile(case, core_profiles.notable_keys(reference), reference)
        results.append(case)
        plans.append(plan)
    reference['profile'] = core_profiles.run_profile(
        reference, {key for case in results[1:] for key in case['profile']['courses']})
    core_cases.apply_reference(results)
    core_judgement.judge_cases(results)
    request = {'run_id': 'EXAMPLE', 'assessments': ['n-0', 'n-1', N1_PRIME], 'records': [record for plan in plans for record in plan['members']], 'cases': plans}

    class StudyCase:
        loc_name, desc = 'Example study case', ['']

        def GetFullName(self):
            return '\\Example\\Example study case.IntCase'

        def GetClassName(self):
            return 'IntCase'
    payload = report_payload.build_cases_payload(StudyCase(), results, 'Invented network', 'Invented results', request,
                                                 'example', 'EXAMPLE - NOT A POWERFACTORY RESULT')
    report_publish.validate_payload(payload)
    return payload, {'study': STUDY, 'profiles': core_profiles.report_profiles(results),
                     'key_figures': core_key_figures.report_key_figures(results),
                     'study_times': core_study_times.report_study_times(results, [])}


if __name__ == '__main__':
    folders = [value for value in sys.argv[1:] if value != '--keep']
    folder = Path(folders[0]) if folders else ROOT / 'output' / 'html-bericht'
    folder.mkdir(parents=True, exist_ok=True)
    tables, extras = example()
    saved, report = folder / 'beispiel.json', folder / 'beispiel.html'
    saved.write_text(json.dumps(dict(extras, tables={name: launch._json_rows(rows) for name, rows in tables.items()}),
                                ensure_ascii=False, default=str), encoding='utf-8')
    make_report.write_report(saved, report)
    if '--keep' not in sys.argv:
        saved.unlink()
    print(report)
