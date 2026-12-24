"""Measurement: the n-1 evaluation of main_qt.py here against the same work in a Python process of its own.

Both ways run the same three functions on the same invented n-1 results (the
size of one IEEE39 case: 48 study times, 75 contingencies, 46 lines) and the
results are compared. Run it in PowerFactory and send the whole output. It
reads and changes nothing in the project.

If it does not find main_qt.py, put its full path into MAIN_SCRIPT.
"""
import importlib.util
import os
import pickle
import random
import subprocess
import sys
import time

MAIN_SCRIPT = r''
TIMES, CONTINGENCIES, ELEMENTS = 48, 75, 46
MODULE = 'oa_bench'


def load_main(path):
    spec = importlib.util.spec_from_file_location(MODULE, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[MODULE] = module
    spec.loader.exec_module(module)
    return module


def invented_sweep(shift):
    """One n-1 sweep as main_qt reads it: 80 % of the cells lie inside the recording limits (None)."""
    draw = random.Random(1)
    elements = ['grid\\Line %02d.ElmLne' % number for number in range(ELEMENTS)]
    contingencies = ['analysis\\Contingency %02d.ComOutage' % number for number in range(CONTINGENCIES)]
    sweep = {'times': {}, 'present': {}, 'absent': {}, 'grids': {}, 'nominal_kv': {},
             'elements': {key: key for key in elements}, 'categories': {key: 'line' for key in elements},
             'contingencies': {key: key for key in contingencies},
             'recording_limits': {'loading': (80.0, 80.0), 'voltage': None}}
    for step in range(TIMES):
        moment = 1388534400.0 + 3600.0 * step
        sweep['times'][moment] = {
            (contingency, element, 'loading'): None if draw.random() < 0.8 else 60.0 + shift + 60.0 * draw.random()
            for contingency in contingencies for element in elements}
        sweep['present'][moment] = set(contingencies)
        sweep['absent'][moment] = set()
    return sweep


def evaluate(main, reference, scenario):
    """The pure calculation of the n-1 evaluation: {name: (result, seconds)}."""
    times = sorted(reference['times'])
    reference_source, scenario_source = main.LoadedSweep(reference), main.LoadedSweep(scenario)
    steps = (('compare (n-1)\' with n-1', lambda: main.compare_n1(reference, scenario)),
             ('statistics of the n-1 reference',
              lambda: main.level_statistics('BENCH', main.N1_REFERENCE, reference_source, times)),
             ('statistics of (n-1)\'',
              lambda: main.compare_scenario('BENCH', 'C1', reference_source, scenario_source, times)))
    found = {}
    for name, call in steps:
        began = time.perf_counter()
        result = call()
        found[name] = (result, time.perf_counter() - began)
    return found


def child(path):
    """The other process: take the two sweeps from stdin, evaluate, hand the results back."""
    main = load_main(path)
    reference, scenario = pickle.load(sys.stdin.buffer)
    # pickle only ever crosses the pipe between this script and the process it started itself; no file, no network.
    pickle.dump(evaluate(main, reference, scenario), sys.stdout.buffer, protocol=pickle.HIGHEST_PROTOCOL)


def in_own_process(path, probe, reference, scenario):
    """(results, seconds packing, seconds altogether)."""
    program = os.path.join(sys.base_prefix, 'python.exe') if os.name == 'nt' else sys.executable
    code = ('import importlib.util, sys\n'
            'spec = importlib.util.spec_from_file_location("bench_offload", sys.argv[1])\n'
            'module = importlib.util.module_from_spec(spec)\n'
            'spec.loader.exec_module(module)\n'
            'module.child(sys.argv[2])\n')
    began = time.perf_counter()
    data = pickle.dumps((reference, scenario), protocol=pickle.HIGHEST_PROTOCOL)
    packed = time.perf_counter() - began
    done = subprocess.run([program, '-I', '-c', code, probe, path], input=data, capture_output=True, timeout=600,
                          creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if done.returncode:
        raise RuntimeError(done.stderr.decode(errors='replace')[-800:])
    results = pickle.loads(done.stdout)
    return results, packed, time.perf_counter() - began


def run(say):
    here = os.path.abspath(__file__)
    path = MAIN_SCRIPT or os.path.join(os.path.dirname(here), '..', 'outage-assessment', 'main_qt.py')
    if not os.path.isfile(path):
        say('BENCH: main_qt.py not found at {}; put its full path into MAIN_SCRIPT'.format(path))
        return
    main = load_main(path)
    reference, scenario = invented_sweep(0.0), invented_sweep(5.0)
    say('BENCH: {} cells per side, main_qt.py {}'.format(TIMES * CONTINGENCIES * ELEMENTS, main.PUBLISHER_VERSION))
    direct = evaluate(main, reference, scenario)
    try:
        own, packed, total = in_own_process(path, here, reference, scenario)
    except Exception as exc:
        say('BENCH: own process not possible: {!r}'.format(exc))
        return
    say('BENCH: {:<34} {:>10} {:>12}'.format('step', 'here', 'own process'))
    for name, (_result, seconds) in direct.items():
        say('BENCH: {:<34} {:>8.2f} s {:>10.2f} s'.format(name, seconds, own[name][1]))
    here_total = sum(seconds for _result, seconds in direct.values())
    say('BENCH: {:<34} {:>8.2f} s {:>10.2f} s'.format('altogether, hand-over included', here_total, total))
    say('BENCH: of that, packing the data here {:.2f} s'.format(packed))
    same = all(direct[name][0] == own[name][0] for name in direct)
    say('BENCH: results identical: {} · own process {:.1f} times as fast'.format(
        'yes' if same else 'NO', here_total / total))


if __name__ == '__main__':
    try:
        import powerfactory
    except ImportError:
        run(print)
    else:
        run(powerfactory.GetApplication().PrintPlain)
