"""One matrix multiplication inside PowerFactory and the same one in a Python process of its own. Changes nothing."""
import inspect
import os
import subprocess
import sys
import time

SIZE = 200


def multiply(size):
    a = [[(row + column) % 7 for column in range(size)] for row in range(size)]
    columns = list(zip(*a))
    return sum(sum(x * y for x, y in zip(row, column)) for row in a for column in columns)


def run(say):
    began = time.perf_counter()
    result = multiply(SIZE)
    here = time.perf_counter() - began
    program = os.path.join(sys.base_prefix, 'python.exe') if os.name == 'nt' else sys.executable
    code = inspect.getsource(multiply) + 'print(multiply({}))'.format(SIZE)
    began = time.perf_counter()
    done = subprocess.run([program, '-I', '-c', code], capture_output=True, text=True, timeout=300,
                          creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    own = time.perf_counter() - began
    say('MATRIX {0} x {0}: here {1:.2f} s, own process {2:.2f} s ({3:.1f} times as fast), same result: {4}'.format(
        SIZE, here, own, here / own, 'yes' if done.stdout.strip() == str(result) else 'NO ' + done.stderr[-300:]))


try:
    import powerfactory
except ImportError:
    run(print)
else:
    run(powerfactory.GetApplication().PrintPlain)
