"""The four scripts of performance/, without PowerFactory and Windows. The PowerShell tests need pwsh.

The Windows-only protections (icacls, drive types, junctions, SIDs, kernel32) are not exercised here.
"""
import csv
import importlib.util
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / 'performance'


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


report = load('perf_report')
bench = load('pf_benchmark')
PROJECT = 'user.IntUser\\SecretGrid-North.IntPrj'


def policy_file(folder, root, **changes):
    policy = json.loads((ROOT / 'policy.json').read_text())
    policy.update(approved_output_roots=[str(root)], min_free_disk_mb=1, **changes)
    path = folder / 'policy.json'
    path.write_text(json.dumps(policy))
    return path


@pytest.fixture(autouse=True)
def policy(tmp_path, monkeypatch):
    """The approved folder is the temporary folder of the test; `policy(key=value)` changes an entry."""
    def change(**changes):
        path = policy_file(tmp_path, tmp_path.resolve(), **changes)
        for module in (bench, report.rules):
            monkeypatch.setattr(module, 'POLICY_FILE', path)
        return path

    change(approved_test_projects=[PROJECT])
    return change


# ---- report -----------------------------------------------------------------
def write(path, header, rows):
    with open(path, 'w', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def recording(folder, cores=1.0, busiest=0.97, available=30000.0, pages=0.0, samples=30, step=5.0, disk_ms=1.0,
              processors=8, nodes=None, vm=()):
    folder.mkdir(parents=True, exist_ok=True)
    header = ['epoch', 't_s', 'dt_s', 'cpu_total', 'queue', 'total_mb', 'avail_mb', 'pages_in_s', 'commit_mb',
              'commit_limit_mb', 'pf_cpu_delta_s', 'pf_cores', 'pf_busiest_thread_cores', 'pf_ws_mb', 'pf_private_mb',
              'disk_busy_pct', 'disk_read_ms', 'disk_write_ms', 'disk_queue']
    write(folder / 'samples.csv', header, [
        [1000 + step * (i + 1), step * i, step, 100 * cores / processors, 2, 65536, available, pages, 20000, 75000,
         cores * step, cores, busiest, 4000, 4200, 1, disk_ms, disk_ms, 0.1] for i in range(samples)])
    write(folder / 'markers.csv', ['epoch', 'event', 'label', 'source'],
          [[1000, 'begin', 'ldf', 'pf'], [1000 + step * samples, 'end', 'ldf', 'pf']])
    if vm:
        write(folder / 'vm.csv', ['epoch', 'counter', 'value'], vm)
    (folder / 'system.json').write_text(json.dumps({'computer': {
        'NumberOfLogicalProcessors': processors, 'HypervisorPresent': True, 'TotalPhysicalMemory': 64 * 2 ** 30},
        'cpu': [{'Name': 'CPU X'}]}))
    if nodes:
        (folder / 'pf.json').write_text(json.dumps({'elements': {'ElmTerm': nodes}}))
    return folder


def verdicts(folder, bench_data=None):
    run = report.load_run(folder)
    label, spans = next(iter(report.phase_groups(run).items()))
    stats = report.phase_statistics(run, label, spans)
    return stats, {d['category']: d['status'] for d in report.diagnose(run, stats, bench_data)}


def test_cpu_time_follows_the_real_intervals_and_the_phase_borders(tmp_path):
    folder = recording(tmp_path / 'a', cores=2.0, samples=10, step=5.0)
    write(folder / 'markers.csv', ['epoch', 'event', 'label', 'source'],
          [[1002.5, 'begin', 'ldf', 'pf'], [1030, 'end', 'ldf', 'pf']])
    stats, _ = verdicts(folder)
    assert stats['covered_s'] == pytest.approx(27.5)
    assert stats['cpu_seconds'] == pytest.approx(55.0) and stats['pf_cores'] == pytest.approx(2.0)


def test_one_busy_thread_is_a_single_core_limit_however_low_the_total_load_is(tmp_path):
    _, found = verdicts(recording(tmp_path / 'a', cores=1.02))
    assert found['Single-Core'] == report.YES and found['Multi-Core'] == report.NO
    assert found['RAM'] == report.NO and found['Speicherbandbreite'] == report.UNKNOWN
    assert found['Virtualisierung'] == report.UNKNOWN


def test_all_processors_busy_and_paging_are_named(tmp_path):
    _, found = verdicts(recording(tmp_path / 'b', cores=7.6, available=1000.0, pages=900.0))
    assert found['Multi-Core'] == report.YES and found['RAM'] == report.YES


def test_waiting_for_the_disk_needs_slow_disk_and_idle_processors(tmp_path):
    assert verdicts(recording(tmp_path / 'slow', cores=0.3, disk_ms=60.0))[1]['Datenträger'] == report.YES
    assert verdicts(recording(tmp_path / 'busy', cores=7.8, disk_ms=60.0))[1]['Datenträger'] == report.MAYBE
    assert verdicts(recording(tmp_path / 'wait', cores=0.3))[1]['Software/Parallelisierung'] == report.YES


def test_missing_measurements_are_not_assessable(tmp_path):
    folder = recording(tmp_path / 'm')
    rows = report.read_csv(folder / 'samples.csv')
    for row in rows:
        row['avail_mb'] = row['disk_busy_pct'] = row['disk_read_ms'] = row['disk_write_ms'] = row['disk_queue'] = ''
    write(folder / 'samples.csv', list(rows[0]), [list(r.values()) for r in rows])
    _, found = verdicts(folder)
    assert found['RAM'] == report.UNKNOWN and found['Datenträger'] == report.UNKNOWN
    _, short = verdicts(recording(tmp_path / 'short', samples=1))
    assert set(short.values()) == {report.UNKNOWN}


def test_vm_counters_show_stolen_cpu_time(tmp_path):
    name = 'Win32_PerfRawData_vmGuestLib_VCPU.CpuStolenMs'
    stats, found = verdicts(recording(tmp_path / 'v', vm=[[1005, name, 0], [1105, name, 80000]]))
    assert stats['vm']['stolen_share'] == pytest.approx(0.1) and found['Virtualisierung'] == report.YES


def test_amdahl_needs_three_points_and_a_model_that_fits():
    good = report.amdahl({n: [100 * (0.25 + 0.75 / n)] * 3 for n in (1, 2, 4, 8)})['fit']
    assert good['serial'] == pytest.approx(0.25) and good['r2'] == pytest.approx(1.0)
    assert good['predicted'][16]['far'] is False and good['predicted'][32]['far'] is True
    assert 'drei' in report.amdahl({8: [10.0], 16: [6.0]})['rejected']
    assert 'Beschleunigung' in report.amdahl({2: [10.0], 4: [10.1], 8: [10.2]})['rejected']
    assert 'rejected' in report.amdahl({1: [10.0], 2: [20.0], 4: [8.0], 8: [15.0]})
    noisy = report.amdahl({1: [95, 100, 105], 2: [60, 63, 66], 4: [42, 44, 46], 8: [32, 34, 36]})['fit']
    low, high = noisy['serial_band']
    assert low < noisy['serial'] < high


def timing(folder, processors, seconds, signature='s1', status='ok', verified='yes', equivalent='yes', kind='vcpu',
           calculation='ldf', fingerprint='f1'):
    header = bench.TIMING_HEADER
    rows = []
    for repeat in (1, 2, 3):
        row = dict.fromkeys(header, '')
        row.update(calculation=calculation, processors=processors, kind=kind, affinity_verified=verified, repeat=repeat,
                   state='warm', status=status, equivalent=equivalent, calc_s=seconds, signature=signature, fingerprint=fingerprint,
                   start_epoch=1000, end_epoch=1001)
        rows.append([row[k] for k in header])
    write(folder / 'timings.csv', header, rows)


def test_only_comparable_runs_enter_the_scaling(tmp_path):
    folders = []
    for name, processors, seconds, extra in (('a', 8, 100.0, {}), ('b', 16, 60.0, {}), ('c', 24, 45.0, {}),
                                             ('other_settings', 32, 5.0, {'signature': 's2'}),
                                             ('wrong_results', 48, 5.0, {'equivalent': 'no'}),
                                             ('wrong_affinity', 4, 5.0, {'verified': 'no'}),
                                             ('failed', 2, 5.0, {'status': 'not_converged'}),
                                             ('other_results', 12, 5.0, {'fingerprint': 'f2'})):
        folder = recording(tmp_path / name, processors=processors)
        timing(folder, processors, seconds, **extra)
        folders.append(folder)
    rows, excluded = report.timing_rows([report.load_run(f) for f in folders])
    series, = report.scaling(rows)
    assert [p['processors'] for p in series['measured']] == [8, 16, 24]
    assert {r['run'] for r in excluded} == {'other_settings', 'wrong_results', 'wrong_affinity', 'failed',
                                           'other_results'}


def test_a_monitor_that_saw_more_processors_overrules_the_affinity_label(tmp_path):
    folder = recording(tmp_path / 'a')
    timing(folder, 2, 5.0, kind='affinity')
    write(folder / 'processes.csv', ['epoch', 'pid', 'name', 'processors'], [[1000.5, 7, 'pfworker', 8]])
    rows, excluded = report.timing_rows([report.load_run(folder)])
    assert not rows and 'Monitor' in excluded[0]['reason']


def test_the_recommendation_comes_from_the_measurements_or_names_what_is_missing(tmp_path):
    small = recording(tmp_path / 'ieee39', nodes=39)
    timing(small, 8, 0.01)
    page = report.report([small], out=tmp_path / 'small.html').read_text(encoding='utf-8')
    assert 'keine Empfehlung' in page and 'gemessen: 39 Knoten' in page

    folders = []
    for processors, seconds in ((8, 100.0), (16, 60.0), (24, 47.0)):
        folder = recording(tmp_path / str(processors), cores=processors - 0.2, processors=processors, nodes=30000)
        timing(folder, processors, seconds)
        folders.append(folder)
    out = report.report(folders, out=tmp_path / 'big.html')
    advice = json.loads(out.with_suffix('.json').read_text())['recommendation']
    assert advice['possible'] and all(o['cores'] >= 24 for o in advice['options'])
    assert out.with_suffix('.timings.csv').is_file()
    serial = recording(tmp_path / 'serial', cores=1.0, nodes=30000)
    timing(serial, 8, 5.0)
    out = report.report([serial], out=tmp_path / 'serial.html')
    options = json.loads(out.with_suffix('.json').read_text())['recommendation']['options']
    assert options[0]['cores'] == 8 and options[0]['boost_ghz'] >= 5.2


def test_runs_of_different_powerfactory_versions_are_not_compared(tmp_path):
    folders = []
    for name, version, processors in (('a', '26.0.1', 8), ('b', '26.0.1', 16), ('c', '26.0.3', 24)):
        folder = recording(tmp_path / name, processors=processors)
        system = json.loads((folder / 'system.json').read_text())
        system['powerfactory'] = [{'version': version}]
        (folder / 'system.json').write_text(json.dumps(system))
        timing(folder, processors, 100.0 / processors)
        folders.append(folder)
    _, excluded = report.timing_rows([report.load_run(f) for f in folders])
    assert {r['run'] for r in excluded} == {'c'} and 'Version' in excluded[0]['reason']


def test_the_report_escapes_everything_loads_nothing_and_never_overwrites(tmp_path):
    folder = recording(tmp_path / 'a')
    timing(folder, 8, 1.0, calculation='=HYPERLINK("x")<script>alert(1)</script>')
    out = report.report([folder])
    page = out.read_text(encoding='utf-8')
    assert '<script>' not in page and '&lt;script&gt;' in page
    assert "default-src 'none'" in page and 'http://' not in page and 'https://' not in page
    with open(out.with_suffix('.timings.csv'), newline='') as handle:
        assert list(csv.DictReader(handle))[0]['calculation'].startswith("'=")
    with pytest.raises(report.rules.Refused, match='nothing is overwritten'):
        report.report([folder], out=out)
    assert report.report([folder]) != out


def test_the_report_reads_and_writes_only_inside_approved_folders(tmp_path, policy):
    folder = recording(tmp_path / 'a')
    with pytest.raises(report.rules.Refused):
        report.report([folder], out=tmp_path.parent / 'outside.html')
    with pytest.raises(report.rules.Refused):
        report.report([folder], out=folder / 'report.txt')
    policy(max_output_mb=0)
    with pytest.raises(report.rules.Refused, match='size limit'):
        report.report([folder])
    path = policy()
    data = json.loads(path.read_text())
    data['approved_output_roots'] = [str(tmp_path.resolve() / 'elsewhere')]
    path.write_text(json.dumps(data))
    with pytest.raises(report.rules.Refused, match='outside'):
        report.report([folder])


# ---- policy and paths -------------------------------------------------------
@pytest.mark.parametrize('change', [{'extra': 1}, {'allow_affinity': 'no'}, {'max_threads': -1}, {'version': 2},
                                    {'approved_output_roots': []}, {'allowed_calculations': 'ldf'}])
def test_a_wrong_policy_stops_everything(tmp_path, policy, change):
    path = policy()
    data = json.loads(path.read_text())
    data.update(change)
    path.write_text(json.dumps(data))
    with pytest.raises(bench.Refused):
        bench.load_policy()
    app = App()
    assert bench.run(app, Processes()) is None and not app.case.commands['ComLdf'].executed
    path.unlink()
    assert bench.run(app, Processes()) is None and any('policy.json' in m for m in app.messages)


@pytest.mark.parametrize('text', ['', 'relative/folder', '\\\\server\\share', '//server/share', '/a/../b',
                                  '%TEMP%/x', 'a\0b'])
def test_unsafe_paths_are_refused(text):
    with pytest.raises(bench.Refused):
        bench.checked_path(text)


def test_links_and_folders_outside_the_approval_are_refused(tmp_path):
    rules = bench.load_policy()
    root = tmp_path.resolve()
    assert bench.approved_path(root / 'x', rules) == root / 'x'
    with pytest.raises(bench.Refused):
        bench.approved_path(root.parent, rules)
    with pytest.raises(bench.Refused):
        bench.approved_path(str(root) + '-neighbour', rules)
    (root / 'link').symlink_to(root.parent)
    with pytest.raises(bench.Refused, match='link'):
        bench.approved_path(root / 'link' / 'x', rules)
    target = root / 'target.txt'
    target.write_text('x')
    (root / 'file-link').symlink_to(target)
    with pytest.raises(bench.Refused):
        bench.safe_file(root / 'file-link')
    with pytest.raises(FileExistsError):
        bench.write_new(target, 'y')
    assert target.read_text() == 'x'


def test_formulas_in_csv_become_text():
    assert [bench.csv_value(v) for v in ('=1+1', '+a', '-a', '@a', '\ta', 'ldf', -2.5, None)] == [
        "'=1+1", "'+a", "'-a", "'@a", "'\ta", 'ldf', -2.5, '']


def test_missing_rights_stop_the_run_before_anything_is_calculated(benchmark):
    def denied(path):
        raise bench.Refused('Access rights cannot be restricted (icacls code 5).')

    benchmark.setattr(bench, 'restrict', denied)
    app = App()
    benchmark.setattr(bench, 'ask_folder', lambda initial: initial / 'new')
    benchmark.setattr(bench, 'CHOOSE_FOLDER', True)
    assert bench.run(app, Processes()) is None and not app.case.commands['ComLdf'].executed


# ---- PowerFactory benchmark -------------------------------------------------
class Element:
    def __init__(self, name, value):
        self.loc_name, self.value = name, value

    def GetFullName(self):
        return self.loc_name

    def GetAttribute(self, name):
        return self.value


class Command:
    def __init__(self, kind, codes=()):
        self.kind, self.executed, self.codes = kind, 0, list(codes)

    def GetClassName(self):
        return self.kind

    def Execute(self):
        self.executed += 1
        return self.codes.pop(0) if self.codes else 0

    def GetAttribute(self, name):
        if name == 'iopt_net':
            return 0
        raise AttributeError(name)


class Result:
    def __init__(self, flags):
        self.flags = flags
        self.released = False

    def Load(self):
        pass

    def Release(self):
        self.released = True

    def GetNumberOfRows(self):
        return len(self.flags)

    def GetNumberOfColumns(self):
        return 2

    def GetVariable(self, column):
        return ['b:noconv', 'c:loading'][column]

    def GetObject(self, column):
        return Element('line', 0)

    def GetValue(self, row, column):
        return [0, self.flags[row] if column == 0 else 50.0 + row]


class Case:
    loc_name = 'SecretCase Winter Peak'

    def __init__(self):
        self.commands = {'ComLdf': Command('ComLdf')}

    def GetContents(self, pattern):
        kind = pattern.split('.')[-1]
        return [self.commands[kind]] if kind in self.commands else []


class App:
    def __init__(self, project=PROJECT):
        self.case, self.messages, self.resets = Case(), [], 0
        self.loading, self.project = 87.654321, project

    def GetActiveProject(self):
        return Element(self.project, 0)

    def GetActiveStudyCase(self):
        return self.case

    def ResetCalculation(self):
        self.resets += 1

    def GetCalcRelevantObjects(self, pattern):
        return [Element('SecretSubstation' + pattern, self.loading)]

    def PrintPlain(self, text):
        self.messages.append(text)

    PrintError = PrintPlain


class Processes:
    "This process with one worker, plus processes that do not belong to it, on an 8 processor machine."
    available = True

    def __init__(self, stubborn=False, worker_mask=0xff, own_mask=0xff):
        self.own, self.stubborn = os.getpid(), stubborn
        self.masks = {self.own: own_mask, 99: worker_mask, 500: 0xff, 600: 0xff, 700: 0xff}
        self.who = {self.own: ('me', 100), 99: ('me', 200), 500: ('me', 50),        # another instance
                    600: ('other', 200), 700: ('me', 10)}                          # other user; older than "parent"

    def table(self):
        return [(self.own, 1), (99, self.own), (500, 1), (600, self.own), (700, self.own)]

    def identity(self, pid):
        return self.who.get(pid)

    def get_affinity(self, pid):
        return self.masks.get(pid)

    def set_affinity(self, pid, mask):
        if not (self.stubborn and pid == 99):
            self.masks[pid] = mask
        return True


@pytest.fixture
def benchmark(tmp_path, monkeypatch):
    for name, value in (('MODE', 'benchmark'), ('CHOOSE_FOLDER', False), ('REPEATS', 3), ('MIN_SECONDS', 0.001),
                        ('MAX_EXECUTIONS', 3), ('CALCULATIONS', ['ldf', 'shc']),
                        ('free_memory_mb', lambda: 32000.0)):
        monkeypatch.setattr(bench, name, value)
    monkeypatch.setattr(bench.os, 'cpu_count', lambda: 8)     # as many as the fake affinity mask holds
    return monkeypatch


def timings(folder):
    return report.read_csv(folder / 'timings.csv')


def test_passive_is_the_default_and_calculates_nothing(benchmark):
    assert load('pf_benchmark').MODE == 'passive'
    benchmark.setattr(bench, 'MODE', 'passive')
    app = App(project='not approved')
    folder = bench.run(app, Processes())
    assert app.case.commands['ComLdf'].executed == 0 and app.resets == 0
    assert (folder / 'pf.json').is_file() and not (folder / 'timings.csv').exists()


def test_only_approved_projects_and_calculations_are_executed(benchmark):
    app = App(project='user.IntUser\\Production.IntPrj')
    assert bench.run(app, Processes()) is None
    assert app.resets == 0 and app.case.commands['ComLdf'].executed == 0
    assert any('not an approved test project' in m for m in app.messages)
    benchmark.setattr(bench, 'CALCULATIONS', ['ldf', 'qds'])
    app = App()
    assert bench.run(app, Processes()) is None and app.case.commands['ComLdf'].executed == 0


def test_the_benchmark_times_existing_commands_and_compares_results(benchmark):
    app = App()
    folder = bench.run(app, Processes())
    command = app.case.commands['ComLdf']
    assert app.resets == command.executed and command.executed >= 4       # warm-up plus three repetitions
    assert any('no ComShc' in m for m in app.messages)
    rows = timings(folder)
    assert [r['repeat'] for r in rows] == ['1', '2', '3']
    assert {(r['status'], r['equivalent'], r['state'], r['kind']) for r in rows} == {('ok', 'yes', 'warm', 'vcpu')}
    assert len({r['fingerprint'] for r in rows}) == 1 and rows[0]['values_compared'] == '3'
    assert [label for label, _, _ in report.phases(report.read_csv(folder / 'markers.csv'))] == ['ldf', 'ldf:output'] * 3


def test_no_names_and_no_result_values_reach_the_disk(benchmark, tmp_path):
    folder = bench.run(App(), Processes())
    report.report([folder])
    stored = ''.join(p.read_text(encoding='utf-8') for p in tmp_path.rglob('*') if p.is_file()
                     and p.name != 'policy.json')
    for secret in ('SecretGrid', 'SecretCase', 'SecretSubstation', '87.654'):
        assert secret not in stored
    assert not list(folder.glob('results_*'))
    info = json.loads((folder / 'pf.json').read_text())
    assert info['project'].startswith('P-') and info['study_case'].startswith('S-')
    assert info['settings']['ldf']['ComLdf'] == {'iopt_net': 0}
    log = (tmp_path / 'security.log').read_text()
    assert 'benchmark started' in log and 'benchmark finished' in log


def test_without_warmup_the_first_run_is_kept_and_marked_cold(benchmark):
    benchmark.setattr(bench, 'WARMUP', False)
    rows = timings(bench.run(App(), Processes()))
    assert [r['state'] for r in rows] == ['cold', 'warm', 'warm']


def test_affinity_is_off_unless_the_policy_allows_it(benchmark):
    benchmark.setattr(bench, 'AFFINITY', [2])
    processes = Processes()
    assert bench.run(App(), processes) is None and set(processes.masks.values()) == {0xff}


def test_affinity_touches_the_own_family_only_is_verified_and_restored(benchmark, policy):
    policy(allow_affinity=True, approved_test_projects=[PROJECT])
    benchmark.setattr(bench, 'AFFINITY', [2])
    processes, touched = Processes(), set()
    original = processes.set_affinity
    processes.set_affinity = lambda pid, mask: touched.add(pid) or original(pid, mask)
    rows = timings(bench.run(App(), processes))
    assert {(r['processors'], r['kind'], r['affinity_verified']) for r in rows} == {('2', 'affinity', 'yes')}
    assert touched == {processes.own, 99} and set(processes.masks.values()) == {0xff}


def test_affinity_is_never_widened_and_a_failed_change_stops_the_run(benchmark):
    for processes, count in ((Processes(own_mask=0x0c), 4), (Processes(worker_mask=0xf0), 2),
                             (Processes(stubborn=True), 2)):
        before, originals = dict(processes.masks), {}
        with pytest.raises(bench.Refused):
            bench.limit_affinity(processes, processes.own, count, originals)
        bench.restore_affinity(processes, originals)
        assert processes.masks == before
    narrowed = Processes(own_mask=0x0c, worker_mask=0x0c)
    bench.limit_affinity(narrowed, narrowed.own, 1, {})
    assert narrowed.masks[narrowed.own] == 0x04 and narrowed.masks[99] == 0x04


def test_a_worker_started_while_limited_gets_the_earlier_mask_back(benchmark):
    processes, originals = Processes(), {}
    bench.limit_affinity(processes, processes.own, 2, originals)
    table = processes.table()
    processes.table = lambda: table + [(800, processes.own)]
    processes.who[800], processes.masks[800] = ('me', 300), 0x03
    assert bench.restore_affinity(processes, originals) == [] and processes.masks[800] == 0xff


def test_a_reused_process_id_is_not_restored(benchmark):
    processes, originals = Processes(), {}
    bench.limit_affinity(processes, processes.own, 2, originals)
    processes.who[99] = ('other', 999)
    assert bench.restore_affinity(processes, originals) == [] and processes.masks[99] == 0x03


@pytest.mark.parametrize('limit', ['unknown memory', 'memory', 'disk', 'time'])
def test_a_resource_limit_stops_before_the_first_calculation(benchmark, policy, limit):
    if limit == 'unknown memory':
        benchmark.setattr(bench, 'free_memory_mb', lambda: None)
    elif limit == 'memory':
        benchmark.setattr(bench, 'free_memory_mb', lambda: 100.0)
    else:
        path = policy(approved_test_projects=[PROJECT])
        data = json.loads(path.read_text())
        data.update({'min_free_disk_mb': 10 ** 12} if limit == 'disk' else {'max_pf_benchmark_minutes': 0})
        path.write_text(json.dumps(data))
    app = App()
    assert bench.run(app, Processes()) is None and app.case.commands['ComLdf'].executed == 0


def test_a_limit_reached_during_the_run_stops_it(benchmark):
    app = App()
    benchmark.setattr(bench, 'free_memory_mb', lambda: 100.0 if app.case.commands['ComLdf'].executed > 4 else 32000.0)
    assert bench.run(app, Processes()) is None and app.case.commands['ComLdf'].executed == 5
    assert any('Stopped' in m for m in app.messages)


def test_non_convergence_and_changed_results_are_marked(benchmark):
    app = App()
    app.case.commands['ComLdf'] = Command('ComLdf', codes=[1])
    row, = timings(bench.run(app, Processes()))
    assert (row['status'], row['converged']) == ('not_converged', 'no')

    app = App()
    original = app.ResetCalculation

    def drift():
        original()
        app.loading += 1.0

    app.ResetCalculation = drift
    benchmark.setattr(bench, 'MAX_EXECUTIONS', 1)
    rows = timings(bench.run(app, Processes()))
    assert [r['equivalent'] for r in rows][-1] == 'no'


def test_time_steps_without_convergence_make_a_partial_result():
    result = Result([0, 1, 0])
    command = type('Qds', (), {'GetAttribute': lambda self, name: result})()
    values, converged = bench.read_results(None, 'qds', [command])
    assert converged == 'partial' and values and result.released
    assert bench.read_results(None, 'qds', [type('Q', (), {'GetAttribute': lambda s, n: Result([0, 0])})()])[1] == 'yes'


def test_an_aborted_calculation_is_recorded_and_affinity_restored(benchmark, policy, tmp_path):
    policy(allow_affinity=True, approved_test_projects=[PROJECT])
    benchmark.setattr(bench, 'AFFINITY', [2])
    app, processes = App(), Processes()

    def abort():
        raise KeyboardInterrupt

    app.case.commands['ComLdf'].Execute = abort
    with pytest.raises(KeyboardInterrupt):
        bench.run(app, processes)
    folder, = [p for p in tmp_path.iterdir() if p.is_dir()]
    assert timings(folder)[0]['status'] == 'aborted' and set(processes.masks.values()) == {0xff}


def monitor_folder(tmp_path):
    folder = tmp_path.resolve() / '20261224-120000_abc123_vm8'
    folder.mkdir()
    (folder / 'heartbeat.txt').write_text('1')
    (tmp_path / 'current.txt').write_text(str(folder))
    return folder


def test_a_running_monitor_is_joined_but_takes_no_second_model(benchmark, tmp_path):
    folder = monitor_folder(tmp_path)
    app = App()
    assert bench.run(app, Processes()) == folder
    executed = app.case.commands['ComLdf'].executed
    assert bench.run(app, Processes()) is None and app.case.commands['ComLdf'].executed == executed


@pytest.mark.parametrize('target', ['/etc', '..', 'sub/20261224-120000_abc123_vm8', 'not-a-run', '\\\\host\\share'])
def test_a_manipulated_current_txt_is_refused(benchmark, tmp_path, target):
    root = tmp_path.resolve()
    (root / 'current.txt').write_text(target if target.startswith(('/', '\\')) else str(root / target))
    app = App()
    assert bench.run(app, Processes()) is None and app.case.commands['ComLdf'].executed == 0


def test_the_output_goes_into_an_approved_chosen_folder_and_cancel_calculates_nothing(benchmark, tmp_path):
    benchmark.setattr(bench, 'CHOOSE_FOLDER', True)
    chosen = tmp_path.resolve() / 'mine'
    benchmark.setattr(bench, 'ask_folder', lambda initial: chosen)
    app = App()
    folder = bench.run(app, Processes())
    assert folder.parent == chosen and (folder / 'pf.json').is_file()

    for answer in (None, tmp_path.parent):
        benchmark.setattr(bench, 'ask_folder', lambda initial, answer=answer: answer)
        app = App()
        assert bench.run(app, Processes()) is None and app.case.commands['ComLdf'].executed == 0


# ---- PowerShell -------------------------------------------------------------
pwsh = pytest.mark.skipif(not shutil.which('pwsh'), reason='PowerShell 7 not installed')
SCRIPTS = ('Monitor-PowerFactory.ps1', 'Invoke-HardwareBenchmark.ps1')


def installed(tmp_path, replace=(), **changes):
    "A copy of the two scripts with a policy that approves tmp_path/out."
    folder = tmp_path.resolve() / 'scripts'
    folder.mkdir(exist_ok=True)
    out = tmp_path.resolve() / 'out'
    out.mkdir(exist_ok=True)
    for name in SCRIPTS:
        text = (ROOT / name).read_text(encoding='ascii')
        for old, new in replace:
            if old in text:
                text = text.replace(old, new, 1)
        (folder / name).write_text(text, encoding='ascii')
    policy_file(folder, out, **changes)
    return folder, out


def run_ps(path, *arguments):
    return subprocess.run(['pwsh', '-NoProfile', '-File', str(path)] + [str(a) for a in arguments],
                          capture_output=True, text=True, timeout=600)


def powershell(script, tmp_path):
    path = tmp_path / 'case.ps1'
    path.write_text(script)
    done = run_ps(path)
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


@pytest.mark.parametrize('name', SCRIPTS)
def test_the_scripts_are_ascii_and_contain_nothing_that_leaves_the_machine(name):
    text = (ROOT / name).read_bytes().decode('ascii')
    for forbidden in ('Invoke-WebRequest', 'Invoke-RestMethod', 'WebClient', 'http://', 'https://', 'ExecutionPolicy',
                      'RunAs', 'Set-ItemProperty', '$Force', 'Stop-Process'):
        assert forbidden.lower() not in text.lower()


@pytest.mark.parametrize('name', ['pf_benchmark.py', 'perf_report.py'])
def test_the_python_scripts_have_no_network_code(name):
    text = (ROOT / name).read_text(encoding='utf-8')
    for forbidden in ('socket', 'urllib', 'http.client', 'requests', 'ftplib', 'smtplib', 'http://', 'https://'):
        assert forbidden not in text


@pwsh
def test_powershell_paths_policy_and_formulas(tmp_path):
    folder, out = installed(tmp_path)
    (out / 'link').symlink_to(tmp_path.resolve())
    (folder / 'bad.json').write_text((folder / 'policy.json').read_text().replace('"version": 1', '"extra": 1'))
    text = powershell(f'''
. '{folder / 'Monitor-PowerFactory.ps1'}' -DefineOnly
$policy = Read-Policy '{folder / 'policy.json'}'
function T($name, [scriptblock]$action) {{ try {{ $null = & $action; "$name=accepted" }} catch {{ "$name=refused" }} }}
T inside {{ Resolve-ApprovedPath '{out / 'x'}' $policy }}
T outside {{ Resolve-ApprovedPath '{tmp_path.resolve()}' $policy }}
T neighbour {{ Resolve-ApprovedPath '{out}-2' $policy }}
T dots {{ Resolve-ApprovedPath '{out}/../x' $policy }}
T unc {{ Resolve-ApprovedPath '\\\\server\\share' $policy }}
T link {{ Resolve-ApprovedPath '{out / 'link' / 'x'}' $policy }}
T badpolicy {{ Read-Policy '{folder / 'bad.json'}' }}
T nopolicy {{ Read-Policy '{folder / 'missing.json'}' }}
"csv=" + (Format-Value '=1+1') + "|" + (Format-Value '@a') + "|" + (Format-Value (-2.5)) + "|" + (Format-Value $null)
''', tmp_path)
    assert 'inside=accepted' in text and "csv='=1+1|'@a|-2.5|" in text
    for name in ('outside', 'neighbour', 'dots', 'unc', 'link', 'badpolicy', 'nopolicy'):
        assert name + '=refused' in text


@pwsh
def test_only_the_selected_instance_and_its_own_workers_are_followed(tmp_path):
    out = powershell(f'''
. '{ROOT / 'Monitor-PowerFactory.ps1'}' -DefineOnly
function P($id, $parent, $name, $start, $owner) {{ [pscustomobject]@{{ Id = $id; ParentId = $parent; Name = $name; Start = $start; Owner = $owner }} }}
function Get-OwnerId($p) {{ $p.Owner }}
$table = @((P 1 0 'PowerFactory.exe' 100 me), (P 2 1 'cmd.exe' 200 me), (P 3 2 'solver.exe' 300 me),
           (P 4 0 'PowerFactory.exe' 50 me), (P 5 1 'older.exe' 10 me), (P 6 9 'orphan.exe' 400 me),
           (P 7 1 'foreign.exe' 500 other), (P 8 0 'PowerFactory.exe' 60 other))
"ids=" + ((Get-FamilyIds $table '1|100' @{{ '6|400' = $true }} me | Sort-Object) -join ',')
"gone=" + @(Get-FamilyIds $table '1|99' @{{}} me).Count
foreach ($case in @(0, 'many'), @(1, 'one'), @(8, 'foreign'), @(2, 'notpf')) {{
    try {{ "$($case[1])=" + (Select-Instance $table $case[0] 'PowerFactory*' me).Id }} catch {{ "$($case[1])=refused" }}
}}
$state = @{{ 'a' = 10.0; 'gone' = 5.0 }}
$now = @{{ 'a' = 12.0; 'gone' = 6.5; 'new' = 3.0; 'seen-late' = 50.0 }}
$starts = @{{ 'a' = 1; 'gone' = 1; 'new' = 900; 'seen-late' = 2 }}
"delta=" + (Get-CpuDelta $state $now $starts 800)
"first=" + ($null -eq (Get-CpuDelta @{{}} $now $starts $null))
$full = [datetime]::new(638000000001234567, 'Utc'); $cut = [datetime]::new(638000000001234560, 'Utc')
"key=" + ((Get-StartKey $full) -eq (Get-StartKey $cut))
''', tmp_path)
    assert 'ids=1,2,3,6' in out and 'gone=0' in out
    assert 'many=refused' in out and 'one=1' in out and 'foreign=refused' in out and 'notpf=refused' in out
    assert 'delta=6.5' in out and 'first=True' in out and 'key=True' in out


@pwsh
def test_monitor_records_one_chosen_process_and_writes_gaps_not_zeros(tmp_path):
    folder, out = installed(tmp_path)
    script = folder / 'Monitor-PowerFactory.ps1'
    refused = run_ps(script, '-ImageName', 'pwsh', '-PowerFactoryPid', 999999, '-DurationSeconds', 1)
    assert refused.returncode == 2 and 'Not started' in refused.stderr and not [p for p in out.iterdir() if p.is_dir()]
    assert run_ps(script, '-ImageName', '*').returncode != 0
    assert run_ps(script, '-Label', '..\\x').returncode != 0

    target = subprocess.Popen(['pwsh', '-NoProfile', '-Command', 'Start-Sleep 60'])
    try:
        done = run_ps(script, '-ImageName', 'pwsh', '-PowerFactoryPid', target.pid, '-IntervalSeconds', 1,
                      '-DurationSeconds', 3)
    finally:
        target.kill()
        target.wait()
    assert done.returncode == 0, done.stdout + done.stderr
    recorded, = [p for p in out.iterdir() if p.is_dir()]
    run = report.load_run(recorded)
    assert len(run['samples']) >= 2 and run['samples'][0]['pf_cores'] is None
    assert run['samples'][-1]['pf_cores'] is not None and run['samples'][-1]['dt_s'] > 0.5
    assert {int(p['pid']) for p in run['processes']} == {target.pid} and run['system']['interval_s'] == 1
    assert not (recorded / 'heartbeat.txt').exists()
    log = (out / 'security.log').read_text()
    assert 'monitoring started' in log and 'refused' in log


FREE = ('function Get-FreeMemoryMB {', 'function Get-FreeMemoryMB { return 100000.0 }\nfunction Old-FreeMemory {')


@pwsh
def test_the_stress_test_refuses_without_safe_values(tmp_path):
    out = powershell(f'''
. '{ROOT / 'Invoke-HardwareBenchmark.ps1'}' -DefineOnly
$p = [pscustomobject]@{{ min_free_memory_mb = 4096; max_memory_mb = 8192; min_free_disk_mb = 1; max_benchmark_minutes = 30; reserved_processors = 1; max_threads = 6 }}
"threads=" + ((Get-ThreadCounts @('1,2', '4', '32') 16 $p) -join ',')
"reserved=" + @(Get-ThreadCounts @('1', '2') 1 $p).Count
function Get-PowerFactoryCount {{ 0 }}
function Get-OwnMemoryMB {{ 100 }}
function Get-FreeMemoryMB {{ $null }}
"unknown=" + (Test-Limits $p '{tmp_path}' 0 0)
function Get-FreeMemoryMB {{ 5000 }}
"ok=" + ($null -eq (Test-Limits $p '{tmp_path}' 0 0))
"low=" + (Test-Limits $p '{tmp_path}' 0 2000)
"time=" + (Test-Limits $p '{tmp_path}' 31 0)
function Get-PowerFactoryCount {{ 1 }}
"pf=" + (Test-Limits $p '{tmp_path}' 0 0)
"even=" + (Get-Median @(4, 1, 3, 2)) + " odd=" + (Get-Median @(5, 1, 3))
Add-Type -TypeDefinition $source.Replace('PFBench3', 'PFBench5') -CompilerOptions '-langversion:5'
Add-Type -TypeDefinition $diskSource.Replace('PFDisk3', 'PFDisk5') -CompilerOptions '-langversion:5'
"csharp5=ok"
''', tmp_path)
    assert 'threads=1,2,4,6' in out and 'reserved=0' in out
    assert 'unknown=free memory cannot be read' in out and 'ok=True' in out and 'low=less than 4096' in out
    assert 'time=time limit' in out and 'pf=PowerFactory is running' in out
    assert 'even=2.5 odd=3' in out and 'csharp5=ok' in out


@pwsh
def test_the_stress_test_runs_and_writes_a_new_file(tmp_path):
    folder, out = installed(tmp_path, replace=[FREE])
    script = folder / 'Invoke-HardwareBenchmark.ps1'
    assert run_ps(script, '-Force').returncode != 0
    disk = run_ps(script, '-DiskTest')
    assert disk.returncode == 2 and 'not allowed by policy' in disk.stderr
    done = run_ps(script, '-Label', 'mac', '-Threads', '1,2', '-Seconds', 1, '-Repeats', 1, '-GridSide', 60)
    assert done.returncode == 0, done.stdout + done.stderr
    written, = out.glob('bench_mac_*.json')
    data = json.loads(written.read_text())
    assert data['aborted'] is None and data['disk'] is None and str(out) not in written.read_text()
    assert {k['kernel'] for k in data['kernels']} == {'float64', 'matmul', 'lu', 'spmv', 'triad', 'pcg'}
    assert all(k.get('same_result', True) for k in data['kernels']) and len(data['latency']) == 5
    policy_file(tmp_path, tmp_path.resolve())
    report.rules.POLICY_FILE = tmp_path / 'policy.json'
    measured = recording(tmp_path / 'measured')
    page = report.report([measured], [written]).read_text(encoding='utf-8')
    assert 'Synthetische Benchmarks: mac' in page


@pwsh
def test_a_starting_powerfactory_aborts_the_running_stress_test(tmp_path):
    later = ('function Get-PowerFactoryCount {',
             'function Get-PowerFactoryCount { $script:calls++; if ($script:calls -gt 4) { 1 } else { 0 } }\n'
             'function Old-Count {')
    folder, out = installed(tmp_path, replace=[FREE, later])
    done = run_ps(folder / 'Invoke-HardwareBenchmark.ps1', '-Threads', '1', '-Seconds', 30, '-Repeats', 1,
                  '-GridSide', 60)
    assert done.returncode == 3, done.stdout + done.stderr
    data = json.loads(next(out.glob('bench_*.json')).read_text())
    assert 'PowerFactory is running' in data['aborted'] and data['environment']['duration_s'] < 25
    assert 'PowerFactory is running' in (out / 'security.log').read_text()
