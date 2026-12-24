"""The analysis and the PowerFactory benchmark script of performance/, without PowerFactory and Windows."""
import csv
import importlib.util
import json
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


def recording(folder, cores, busiest, available=30000.0, pages=0.0, seconds=30):
    folder.mkdir(parents=True, exist_ok=True)
    keys = ['epoch', 'cpu_total', 'queue', 'total_mb', 'avail_mb', 'pages_in_s', 'commit_mb', 'commit_limit_mb',
            'pf_cores', 'pf_busiest_thread_cores', 'pf_ws_mb', 'pf_private_mb', 'disk_busy_pct']
    with open(folder / 'samples.csv', 'w', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(keys)
        for second in range(seconds):
            writer.writerow([1000 + second, 100 * cores / 8, 0, 65536, available, pages, 20000, 75000, cores, busiest,
                             4000, 4200, 1])
    (folder / 'system.json').write_text(json.dumps({'computer': {'NumberOfLogicalProcessors': 8,
                                                                 'HypervisorPresent': True}}))
    return report.load_run(folder)


def names(run):
    return {d['name']: d['confidence'] for d in report.diagnose(run, report.summarize(run))}


def test_one_busy_thread_is_a_single_core_limit_however_low_the_total_load_is(tmp_path):
    found = names(recording(tmp_path / 'a', cores=1.02, busiest=0.97))
    assert found['Single-Core-Limit'] == report.HIGH
    assert 'RAM-Kapazität ausreichend' in found and 'Virtualisierung nicht ausschließbar' in found


def test_all_processors_busy_and_paging_are_named(tmp_path):
    found = names(recording(tmp_path / 'b', cores=7.6, busiest=1.0, available=1000.0, pages=900.0))
    assert 'Multi-Core-Limit' in found and found['Memory Paging'] == report.HIGH


def test_a_short_recording_gets_no_diagnosis(tmp_path):
    assert list(names(recording(tmp_path / 'c', cores=1.0, busiest=1.0, seconds=4))) == ['Zu wenig Messwerte']


def test_markers_limit_the_calculation_phase(tmp_path):
    run = recording(tmp_path / 'd', cores=1.0, busiest=1.0)
    run['markers'] = [{'epoch': '1005', 'event': 'begin', 'label': 'x', 'source': 'pf'},
                      {'epoch': '1014', 'event': 'end', 'label': 'x', 'source': 'pf'}]
    summary = report.summarize(run)
    assert summary['samples'] == 9 and summary['duration_s'] == 9


def test_amdahl_recovers_the_serial_fraction():
    points = [(n, 100 * (0.25 + 0.75 / n)) for n in (1, 2, 4, 8)]
    serial, one = report.amdahl(points)
    assert serial == pytest.approx(0.25) and one == pytest.approx(100)
    assert report.amdahl([(8, 10.0), (8, 11.0)]) is None


class Command:
    def __init__(self, kind):
        self.kind, self.executed = kind, 0

    def GetClassName(self):
        return self.kind

    def Execute(self):
        self.executed += 1
        return 0

    def GetAttribute(self, name):
        if name == 'iopt_net':
            return 0
        raise AttributeError(name)


class Case:
    loc_name = '1. Power Flow'

    def __init__(self):
        self.commands = {'ComLdf': Command('ComLdf')}

    def GetContents(self, pattern):
        kind = pattern.split('.')[-1]
        return [self.commands[kind]] if kind in self.commands else []


class App:
    def __init__(self):
        self.case, self.messages = Case(), []

    def GetActiveStudyCase(self):
        return self.case

    def PrintPlain(self, text):
        self.messages.append(text)

    PrintError = PrintPlain


def test_the_benchmark_times_existing_commands_only_and_the_report_reads_it(tmp_path, monkeypatch):
    monkeypatch.setattr(bench, 'OUTPUT_ROOT', tmp_path)
    monkeypatch.setattr(bench, 'REPEATS', 3)
    monkeypatch.setattr(bench, 'MIN_SECONDS', 0.01)
    monkeypatch.setattr(bench, 'MAX_EXECUTIONS', 5)
    app = App()

    folder = bench.run(app)

    assert app.case.commands['ComLdf'].executed >= 4   # one warm-up and three repetitions
    assert any('no ComShc' in message for message in app.messages)
    run = report.load_run(folder)
    rows = report.timing_statistics(run)
    assert [(r['calculation'], r['n']) for r in rows] == [('ldf', 3)]
    assert len(report.phases(run['markers'])) == 3
    page = report.report([folder], out=tmp_path / 'r.html').read_text(encoding='utf-8')
    assert 'Berechnungszeiten (gemessen)' in page


def test_two_processor_counts_give_a_measured_speedup_and_a_marked_prognosis(tmp_path):
    rows = [{'calculation': 'n1', 'kind': 'vCPU', 'processors': n, 'median_s': t} for n, t in ((8, 100.0), (16, 60.0))]
    result, = report.scaling(rows)
    assert result['measured'][1]['speedup'] == pytest.approx(100 / 60)
    assert result['measured'][1]['efficiency'] == pytest.approx(100 / 60 / 2)
    assert result['useful'] == 16 and result['amdahl']['predicted'][32] < 60
    assert report.report([recording(tmp_path / 'e', 1.0, 1.0)['folder']], out=tmp_path / 'e.html').is_file()
