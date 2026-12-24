"""Probe: how fast does plain Python run inside PowerFactory?

The n-1 evaluation is pure Python and ran far slower than on a development
computer. This measures the same work in both places. Run it in PowerFactory,
then outside on the same computer (py -3.12 probe_python_speed.py) and send
both outputs. It reads and changes nothing.
"""
import gc
import os
import platform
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


def arithmetic():
    """Work without creating objects in memory: the speed of the processor alone."""
    total = 0
    for number in range(20_000_000):
        total = (total + number) & 1023
    return total


def environment(say):
    monitoring = getattr(sys, 'monitoring', None)
    tools = [monitoring.get_tool(number) for number in range(6)] if monitoring else []
    say('SPEED PROBE: {} · {} · {} processors · {}'.format(
        platform.platform(), platform.processor() or platform.machine(), os.cpu_count(), sys.executable))
    say('SPEED PROBE: debug build {} · monitoring tools {}'.format(
        'yes' if hasattr(sys, 'gettotalrefcount') else 'no', [tool for tool in tools if tool] or 'none'))


def report(say):
    environment(say)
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
    began = time.perf_counter()
    arithmetic()
    say('SPEED PROBE: processor only: {:.2f} s'.format(time.perf_counter() - began))


try:
    import powerfactory
except ImportError:
    report(print)
else:
    report(powerfactory.GetApplication().PrintPlain)
