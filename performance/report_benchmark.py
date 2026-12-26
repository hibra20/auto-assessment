"""Time everything after the PowerFactory calculations on synthetic data:

    python performance/report_benchmark.py --size medium --repeat 3 [--package FOLDER] [--profile FILE]

FOLDER holds the package `outage_assessment` (default: this repository), so that two states can be compared with
identical input: `git archive <commit> outage-assessment | tar -x -C <folder>`. Every repetition is its own process.

Measured: statistics of the series, comparison with the reference, verdicts, n-1 evaluation, report tables, their check
and the HTML report; peak memory and file sizes. Not measured: QDS, contingency analysis, reading their results and
writing the tables into PowerFactory. The numbers say nothing about those.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# lines, transformers, nodes, hours of the QDS, planning cases, contingencies, study times of n-1 per case,
# recorded values per contingency and study time (the recording limits keep only values near a limit)
SIZES = {
    'small': (60, 20, 60, 336, 2, 40, 48, 6),
    'medium': (250, 100, 250, 8760, 3, 200, 168, 8),
    'large': (800, 300, 900, 8760, 5, 300, 336, 8),
}
START = datetime(2027, 1, 1).timestamp() / 3600.0


def peak_memory_mb():
    try:
        import resource
    except ImportError:  # Windows
        return None
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (1024.0 * 1024.0 if sys.platform == 'darwin' else 1024.0)


def measure(size):
    """One complete pass; {'seconds': {stage: s}, 'counts': ..., 'html_mb': ..., 'peak_mb': ...}."""
    from outage_assessment import values as oa_values
    from outage_assessment.config import N1_PRIME, PLAN_READY
    from outage_assessment.core import cases as core_cases
    from outage_assessment.core import compare as core_compare
    from outage_assessment.core import judgement as core_judgement
    from outage_assessment.core import profiles as core_profiles
    from outage_assessment.core import series as core_series
    from outage_assessment.core import study_times as core_study_times
    from outage_assessment.html_report import launch, make_report
    from outage_assessment.n1 import evaluate as n1_evaluate
    from outage_assessment.report import payload as report_payload
    from outage_assessment.report import publish as report_publish

    lines, transformers, nodes, hour_count, case_count, contingency_count, study_count, recorded = SIZES[size]
    seconds = {}

    def timed(name, function, *args):
        begin = time.perf_counter()
        result = function(*args)
        seconds[name] = seconds.get(name, 0.0) + time.perf_counter() - begin
        return result

    chance = random.Random(11)
    hours = [START + hour for hour in range(hour_count)]
    labels = oa_values.unique_time_labels(hours)
    daily = [0.75 + 0.25 * math.sin((hour % 24 - 6) / 24.0 * 2 * math.pi) for hour in range(24)]
    elements = [('line', 'L {:04d}'.format(n)) for n in range(lines)]
    elements += [('transformer', 'T {:04d}'.format(n)) for n in range(transformers)]
    elements += [('voltage', 'N {:04d}'.format(n)) for n in range(nodes)]
    keys = {name: '\\Bench\\' + name for _category, name in elements}
    # the reference series of every element; one in fifty lines and transformers passes its limit at the daily peak
    base = {}
    for category, name in elements:
        if category == 'voltage':
            level = chance.uniform(0.98, 1.06)
            base[name] = [level + 0.02 * daily[hour % 24] + chance.gauss(0, 0.004) for hour in range(hour_count)]
        else:
            level = chance.uniform(95, 112) if chance.random() < 0.02 else chance.uniform(20, 80)
            base[name] = [level * daily[hour % 24] + chance.gauss(0, 1.0) for hour in range(hour_count)]

    # planning cases: two weeks each with three outages
    cases = []
    for number in range(case_count):
        first = (number + 1) * hour_count // (case_count + 2)
        window = first, min(hour_count, first + max(48, hour_count // 26))
        records = [{'key': '\\Bench\\FS {} {}'.format(number, part), 'id': 'FS {} {}'.format(number, part),
                    'name': 'FS {} {}'.format(number, part), 'equipment_name': 'L {:04d}'.format(7 * number + part),
                    'component_keys': ['\\Bench\\L {:04d}'.format(7 * number + part)],
                    'window': ((START + window[0]) * 3600.0, (START + window[1]) * 3600.0)} for part in range(3)]
        cases.append(('C{}'.format(number + 1), 'Case {}'.format(number + 1), window, records))

    def series(case_number, category, name, window):
        values = base[name]
        if case_number is None:
            return values
        shift = random.Random('{} {}'.format(case_number, name))
        factor = shift.uniform(0.97, 1.03) if shift.random() > 0.05 else shift.uniform(1.1, 1.35)
        if category == 'voltage':
            factor = 1.0 + (factor - 1.0) * 0.1
        inside = [value * factor for value in values[window[0]:window[1]]]
        return values[:window[0]] + inside + values[window[1]:]

    def run(case_id, name, case_number, window):
        raw = [(category, element, series(case_number, category, element, window)) for category, element in elements]

        def take():
            items = []
            for category, element, found in raw:
                values = core_series.value_array(found)
                items.append({
                    'category': category, 'key': keys[element], 'element_id': element, 'element_name': element,
                    'location': 'Grid / Substation {}'.format(element[-2:]), 'voltage_level': '110 kV',
                    'nominal_kv': 110.0, 'unit': 'p.u.' if category == 'voltage' else '%', 'variable': 'Loading',
                    'limits': (0.9, 1.1) if category == 'voltage' else None, 'points': [], 'values': values,
                    'statistics': core_series.array_statistics(values, labels)})
            return core_cases.case_result(
                {'id': case_id, 'name': name, 'hours': hours, 'absolute': True, 'counters': {}},
                items, labels, [float(hour) for hour in range(hour_count)], 'h')
        return timed('series statistics', take)

    reference = run('REF', 'Reference', None, None)
    timed('comparison', core_compare.reference_episodes, reference)

    contingencies = ['\\Bench\\Fail L {:04d}'.format(n) for n in range(min(contingency_count, lines))]
    contingencies += ['\\Bench\\Fail T {:04d}'.format(n) for n in range(contingency_count - len(contingencies))]
    rated = [(category, name) for category, name in elements if category != 'voltage']
    voltage_names = [name for category, name in elements if category == 'voltage']
    names = {keys[name]: name for _category, name in elements}
    categories = {keys[name]: category for category, name in elements}

    def sweep(times, shift):
        """What the contingency analysis recorded: per study time a few values per contingency, some beyond."""
        draw = random.Random(shift)
        found = {'times': {}, 'present': {}, 'absent': {}, 'elements': names,
                 'contingencies': {key: key.rsplit('\\', 1)[1] for key in contingencies}, 'categories': categories,
                 'nominal_kv': {key: 110.0 for key in names}, 'grids': {key: 'Grid' for key in names}}
        # every contingency loads its own few neighbours, the same at every study time
        near = {key: ([rated[(number * 7 + step) % len(rated)][1] for step in range(recorded - 2)],
                      [voltage_names[(number * 3 + step) % len(voltage_names)] for step in range(2)])
                for number, key in enumerate(contingencies)}
        for position, hour in enumerate(times):
            moment = (START + hour) * 3600.0
            values = {}
            peak = daily[hour % 24]
            for key, (branches, buses) in near.items():
                for element in branches:
                    # one in ten lies inside the recording limits (no value), one in a thousand is no number
                    chance_of = draw.random()
                    values[key, keys[element], 'loading'] = (None if chance_of < 0.1 else float('nan')
                                                             if chance_of > 0.999 else 70.0 + 40.0 * peak * draw.random())
                for element in buses:
                    values[key, keys[element], 'voltage'] = 0.91 + 0.1 * draw.random()
            unreadable = {key for key in values if draw.random() < 0.001}
            for key in unreadable:
                del values[key]
            found['times'][moment], found['present'][moment] = values, set(contingencies)
            found['absent'][moment] = unreadable
            found['recording_limits'] = {'loading': (80.0,), 'voltage': (0.95, 1.05)}
        return found

    results, plans, values_n1 = [reference], [], 0
    for number, (case_id, name, window, records) in enumerate(cases):
        plan = {'id': case_id, 'name': name, 'status': PLAN_READY, 'reason': '', 'description': '',
                'members': records, 'windows': {record['key']: record['window'] for record in records},
                'warnings': []}
        case = run(case_id, name, number, window)
        case['plan'] = plan
        timed('comparison', core_compare.compare_case, case, reference, list(plan['windows'].values()),
              {key for record in records for key in record['component_keys']})
        times = list(range(window[0], window[1]))[:study_count]
        sides = sweep(times, 100 + number), sweep(times, 200 + number)
        values_n1 += sum(len(side_values) for side in sides for side_values in side['times'].values())
        entry = {'status': 'CALCULATED', 'kind': N1_PRIME, 'reference': {}, 'scenario': {}, 'times': len(times)}
        kept, n1_evaluate.load_sides = n1_evaluate.load_sides, lambda *_sweeps, found=sides: found
        try:
            case['n1'] = timed('n-1 evaluation', n1_evaluate.evaluate_n1_case, entry, plan,
                               {key: {'\\Bench\\' + key.rsplit('Fail ', 1)[1]} for key in contingencies}, 'BENCH')
        finally:
            n1_evaluate.load_sides = kept
        del sides
        case['profile'] = timed('profiles', core_profiles.run_profile, case,
                                core_profiles.notable_keys(reference), reference)
        results.append(case)
        plans.append(plan)
    reference['profile'] = timed('profiles', core_profiles.run_profile, reference,
                                 {key for case in results[1:] for key in case['profile']['courses']})
    timed('verdicts', core_cases.apply_reference, results)
    timed('verdicts', core_judgement.judge_cases, results)
    request = {'run_id': 'BENCH', 'assessments': ['n-0', 'n-1', N1_PRIME], 'cases': plans,
               'records': [record for plan in plans for record in plan['members']]}

    class StudyCase:
        loc_name, desc = 'Benchmark', ['']

        def GetFullName(self):
            return '\\Bench\\Benchmark.IntCase'

        def GetClassName(self):
            return 'IntCase'

    tables = timed('report tables', report_payload.build_cases_payload, StudyCase(), results, 'Synthetic network',
                   'Synthetic results', request, 'benchmark', 'BENCHMARK')
    timed('table check', report_publish.validate_payload, tables)
    extras = {'study': 'Benchmark', 'profiles': timed('HTML data', core_profiles.report_profiles, results),
              'study_times': timed('HTML data', core_study_times.report_study_times, results, [])}
    with tempfile.TemporaryDirectory() as folder:
        saved, report = Path(folder) / 'run.json', Path(folder) / 'run.html'
        timed('HTML hand-over (JSON)', lambda: saved.write_text(json.dumps(
            dict(extras, tables={name: launch._json_rows(rows) for name, rows in tables.items()}),
            ensure_ascii=False, default=str), encoding='utf-8'))
        timed('HTML report', make_report.write_report, saved, report)
        sizes = saved.stat().st_size / 1e6, report.stat().st_size / 1e6
        # of everything handed to the HTML report, without the time it was generated
        content = json.loads(saved.read_text(encoding='utf-8'))
        for row in content['tables'].get('ScriptedReportMeta') or ():
            row.pop('generation_date', None)
        fingerprint = hashlib.sha256(json.dumps(content, sort_keys=True).encode('utf-8')).hexdigest()[:16]
        if KEEP:
            Path(KEEP).write_bytes(report.read_bytes())
    return {'seconds': seconds, 'fingerprint': fingerprint, 'peak_mb': peak_memory_mb(), 'json_mb': sizes[0], 'html_mb': sizes[1],
            'counts': {'values n-0': len(elements) * hour_count * (case_count + 1), 'values n-1': values_n1,
                       'table rows': sum(len(rows) for rows in tables.values())}}


KEEP = ''


def main():
    global KEEP
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--size', choices=sorted(SIZES), default='medium')
    parser.add_argument('--repeat', type=int, default=3)
    parser.add_argument('--package', default=str(ROOT / 'outage-assessment'))
    parser.add_argument('--profile', help='write a cProfile file of one pass')
    parser.add_argument('--keep-html', default='', help='keep the HTML report of the last pass here')
    parser.add_argument('--one', action='store_true', help=argparse.SUPPRESS)
    arguments = parser.parse_args()
    KEEP = arguments.keep_html
    sys.path.insert(0, str(Path(arguments.package).resolve()))
    if arguments.one:
        print(json.dumps(measure(arguments.size)))
        return
    if arguments.profile:
        import cProfile
        profile = cProfile.Profile()
        profile.runcall(measure, arguments.size)
        profile.dump_stats(arguments.profile)
        return
    passes = []
    for _number in range(arguments.repeat):
        command = [sys.executable, __file__, '--one', '--size', arguments.size, '--package', arguments.package]
        command += ['--keep-html', KEEP] if KEEP else []
        # a fixed hash seed: the order of sets, and with it the fingerprint, is the same in every pass
        passes.append(json.loads(subprocess.run(command, check=True, capture_output=True, text=True,
                                                env=dict(os.environ, PYTHONHASHSEED='0'))
                                 .stdout.strip().splitlines()[-1]))
    print('size {} ({} passes, median and spread), package {}'.format(arguments.size, len(passes), arguments.package))
    print('  ' + ', '.join('{} {:,}'.format(name, number) for name, number in passes[0]['counts'].items()))
    total = []
    for name in passes[0]['seconds']:
        found = [one['seconds'][name] for one in passes]
        total.append(found)
        print('  {:<24} {:8.2f} s   ({:.2f} to {:.2f})'.format(name, statistics.median(found), min(found), max(found)))
    sums = [sum(column) for column in zip(*total)]
    print('  fingerprint of the data  {}'.format(' / '.join(sorted({one['fingerprint'] for one in passes}))))
    print('  {:<24} {:8.2f} s   ({:.2f} to {:.2f})'.format('total', statistics.median(sums), min(sums), max(sums)))
    for name, unit in (('peak_mb', 'MB peak memory'), ('json_mb', 'MB hand-over file'), ('html_mb', 'MB HTML report')):
        if passes[0][name] is not None:
            print('  {:8.1f} {}'.format(statistics.median(one[name] for one in passes), unit))


if __name__ == '__main__':
    main()
