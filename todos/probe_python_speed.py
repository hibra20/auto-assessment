"""Probe: how fast does plain Python run inside PowerFactory?

The n-1 evaluation is pure Python and ran far slower than on a development
computer. This measures the same work in both places. Run it in PowerFactory
and send the output. It reads and changes nothing.
"""
import gc
import sys
import time


def work():
    """Build and compare two tables of 500 000 cells, as the n-1 comparison does."""
    keys = [('contingency %d' % c, 'element %d' % e, 'loading') for c in range(100) for e in range(50)]
    counts = {}
    for step in range(100):
        before = {key: None if number % 5 else float(number % 120) for number, key in enumerate(keys)}
        after = dict(before)
        for key in sorted(set(before)):
            status = 'OVER' if (after.get(key) or 0.0) > 100.0 else 'OK'
            counts[status] = counts.get(status, 0) + 1
    return counts


def report(say):
    say('SPEED PROBE: Python {} · tracing {} · profiler {} · gc {}'.format(
        sys.version.split()[0], 'on' if sys.gettrace() else 'off', 'on' if sys.getprofile() else 'off',
        gc.get_threshold()))
    for collecting in (True, False):
        (gc.enable if collecting else gc.disable)()
        began, used = time.perf_counter(), time.process_time()
        work()
        say('SPEED PROBE: garbage collection {}: {:.2f} s elapsed, {:.2f} s CPU'.format(
            'on' if collecting else 'off', time.perf_counter() - began, time.process_time() - used))
    gc.enable()


try:
    import powerfactory
except ImportError:
    report(print)
else:
    report(powerfactory.GetApplication().PrintPlain)
