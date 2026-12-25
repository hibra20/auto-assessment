"""Turns the saved report tables into one interactive HTML file.

A program of its own: the run starts it and does not wait for it. It needs only the Python standard library, knows nothing of
PowerFactory and never writes into its Python. On the first use it creates the environment `report_env` beside the package
and works in it from then on.

    python make_report.py <tables.json> <report.html> <environment folder> [--open]
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import webbrowser
from pathlib import Path

TEMPLATE = Path(__file__).with_name('template.html')
PLACE = '__DATA__'
ENVIRONMENT_WAIT_S = 300


def environment_python(folder, windows=os.name == 'nt'):
    return Path(folder, 'Scripts', 'python.exe') if windows else Path(folder, 'bin', 'python')


def works(program):
    """Whether this Python starts; a copied or half-created environment does not."""
    try:
        return program.is_file() and subprocess.run(
            [str(program), '-I', '-c', 'pass'], stdin=subprocess.DEVNULL, capture_output=True, timeout=60,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def ensure_environment(folder, note):
    """The Python of the report environment, created when it is missing; this Python when that is impossible."""
    folder = Path(folder)
    program, lock = environment_python(folder), folder.with_name(folder.name + '.lock')
    if works(program):
        return program
    try:
        import venv     # some installations of Python leave it out
        deadline = time.monotonic() + ENVIRONMENT_WAIT_S
        while True:
            try:
                lock.mkdir()
                break
            except FileExistsError:
                # Another report is creating it. A lock older than the wait was left behind by a stopped program.
                try:
                    old = time.time() - lock.stat().st_mtime > ENVIRONMENT_WAIT_S
                except FileNotFoundError:
                    continue    # just finished
                if old:
                    lock.rmdir()
                elif time.monotonic() > deadline:
                    raise TimeoutError('another report still holds {}'.format(lock)) from None
                else:
                    time.sleep(0.5)
        try:
            if not works(program):
                note('Creating the report environment {}'.format(folder))
                venv.EnvBuilder(clear=folder.exists(), with_pip=False).create(folder)
        finally:
            lock.rmdir()
        if works(program):
            return program
        raise OSError('its Python does not start')
    except Exception as error:
        note('The report environment {} could not be created ({}). The report is written with {}.'.format(
            folder, error, sys.executable))
        return Path(sys.executable)


def compact(tables):
    """Each table as its field names and rows of values; the names stand in the file once."""
    result = {}
    for name, rows in tables.items():
        fields = list(dict.fromkeys(field for row in rows for field in row))
        result[name] = {'fields': fields, 'rows': [[row.get(field) for field in fields] for row in rows]}
    return result


def write_report(source, target):
    """Write the HTML file; it appears complete or not at all."""
    with open(source, encoding='utf-8') as stream:
        saved = json.load(stream)
    # "<" would allow a name of the network to end the script element that holds the data.
    data = json.dumps(dict(saved, tables=compact(saved['tables'])), ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    before, after = TEMPLATE.read_text(encoding='utf-8').split(PLACE)
    handle, partial = tempfile.mkstemp(prefix=Path(target).name, suffix='.part', dir=Path(target).parent)
    try:
        with os.fdopen(handle, 'w', encoding='utf-8') as stream:
            stream.write(before)
            stream.write(data.replace('<', '\\u003c').replace('\u2028', '\\u2028').replace('\u2029', '\\u2029'))
            stream.write(after)
        os.replace(partial, target)
    except BaseException:
        Path(partial).unlink(missing_ok=True)
        raise


def main(arguments):
    source, target, environment = (Path(item).absolute() for item in arguments[:3])
    log = source.with_suffix('.log')

    def note(text):
        with open(log, 'a', encoding='utf-8') as stream:
            stream.write('{} {}\n'.format(time.strftime('%Y-%m-%d %H:%M:%S'), text))

    try:
        if '--inside' not in arguments:
            program = ensure_environment(environment, note)
            return subprocess.run([str(program), '-I', '-B', '-X', 'utf8', str(Path(__file__).absolute()), *arguments,
                                   '--inside'], stdin=subprocess.DEVNULL,
                                  creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).returncode
        write_report(source, target)
        source.unlink(missing_ok=True)
        note('Report written with {}: {}'.format(sys.executable, target))
        if '--open' in arguments:
            webbrowser.open(target.as_uri())
        return 0
    except Exception as error:
        note('The HTML report was not written. The tables stay in {} ({}: {}).'.format(
            source, type(error).__name__, error))
        return 1


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
