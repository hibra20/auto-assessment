"""Prepare the user venv in a separate Python process and expose each stage when it is usable."""

from __future__ import annotations

import contextlib
import importlib
import importlib.util
import os
import signal
import site
import subprocess
import sys
import sysconfig
import tempfile
import time
from pathlib import Path

_ACTIVE = None
NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
NUMERICAL_PACKAGES = ('numpy', 'scipy')
# Fixed, so that every computer installs what was tried. All three have wheels for Python 3.11 to 3.14.
VERSIONS = {'PyQt6': '6.12.1', 'numpy': '2.4.6', 'scipy': '1.17.1'}


class RuntimeSetupError(RuntimeError):
    """The background process did not provide the requested dependencies."""


def external_processes():
    """Whether work may go to Python processes beside PowerFactory. Imported here: this file also runs on its own."""
    from .. import config
    return config.EXTERNAL_PROCESSES


def python_signature():
    abi = 't' if sysconfig.get_config_var('Py_GIL_DISABLED') else ''
    return sys.implementation.cache_tag + abi + '-' + sysconfig.get_platform()


def runtime_paths(folder):
    if os.name == 'nt':
        return folder / 'Scripts' / 'python.exe', folder / 'Lib' / 'site-packages'
    return folder / 'bin' / 'python', folder / 'lib' / 'python{}.{}'.format(*sys.version_info[:2]) / 'site-packages'


def runtime_ready(program, packages, *, qt_only=False):
    if not program.is_file() or not (packages / 'PyQt6').is_dir():
        return False
    complete = (packages / '.oa-ready').is_file() and all((packages / name).is_dir() for name in NUMERICAL_PACKAGES)
    return complete or (qt_only and (packages / '.oa-qt-ready').is_file())


@contextlib.contextmanager
def installation_lock(folder):
    """Only one child process writes to a given venv at a time."""
    with (folder / '.setup.lock').open('a+b') as handle:
        deadline = time.monotonic() + 1800
        while True:
            try:
                if os.name == 'nt':
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise RuntimeSetupError('Another process is still preparing the Outage Assessment environment.') from None
                time.sleep(0.5)
        yield


def run_install_command(arguments, step, timeout=60):
    print(step, flush=True)
    try:
        subprocess.run(arguments, check=True, stdin=subprocess.DEVNULL, timeout=timeout, creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError) as error:
        raise RuntimeSetupError('{}: {}'.format(step, error)) from None


def install_packages(program, names, verification):
    run_install_command([str(program), '-I', '-m', 'pip', 'install', '--no-input', '--disable-pip-version-check',
                         '--only-binary=:all:', '--force-reinstall',
                         *('{}=={}'.format(name, VERSIONS[name]) for name in names)], 'Installing ' + ', '.join(names), 1200)
    run_install_command([str(program), '-I', '-c', verification], 'Checking ' + ', '.join(names))


def install_runtime(folder, expected_signature):
    """Entry point in the background process. Publish a Qt marker before installing the numerical packages."""
    if python_signature() != expected_signature:
        raise RuntimeSetupError('{} must match PowerFactory Python ({}). Set PYTHON_EXECUTABLE in the starter.'.format(
            sys.executable, expected_signature))
    folder.mkdir(parents=True, exist_ok=True)
    program, packages = runtime_paths(folder)
    with installation_lock(folder):
        if runtime_ready(program, packages):
            return
        complete = packages / '.oa-ready'
        complete.unlink(missing_ok=True)
        if not runtime_ready(program, packages, qt_only=True):
            qt_marker = packages / '.oa-qt-ready'
            qt_marker.unlink(missing_ok=True)
            run_install_command([sys.executable, '-I', '-m', 'venv', str(folder)], 'Creating the venv at ' + str(folder), 300)
            install_packages(program, ('PyQt6',), 'from PyQt6 import QtWidgets')
            qt_marker.touch()
        install_packages(program, NUMERICAL_PACKAGES, 'import numpy, scipy.sparse')
        complete.touch()
        print('Outage Assessment environment is ready.', flush=True)


def repaint_windows():
    """Process pending paint messages on a cold Windows start, before Qt can run its event loop."""
    if os.name != 'nt':
        return
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    message = wintypes.MSG()
    for _ in range(32):
        if not user32.PeekMessageW(ctypes.byref(message), None, 0x000F, 0x000F, 1):  # WM_PAINT, PM_REMOVE
            break
        user32.DispatchMessageW(ctypes.byref(message))


class RuntimeSetup:
    """A running setup process or a previously prepared environment for the current ComPython run."""

    def __init__(self, home, python):
        self.base = python or os.path.join(sys.base_prefix, 'python.exe')
        self.folder = home / 'runtime' / python_signature()
        self.program, self.packages = runtime_paths(self.folder)
        self.process = self.log = None
        self.problem = ''
        self.notify = print

    def start(self, notify):
        if self.ready():
            return
        try:
            self.folder.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(prefix='setup-', suffix='.log', dir=self.folder.parent, delete=False) as log:
                self.log = log.name
                self.process = subprocess.Popen(
                    [self.base, '-I', '-B', '-u', str(Path(__file__).resolve()), str(self.folder), python_signature()],
                    stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, creationflags=NO_WINDOW,
                    start_new_session=os.name != 'nt')   # its own group, so that stop() reaches pip too
        except OSError as error:
            self.problem = 'Could not start Python setup with {} ({}). Set PYTHON_EXECUTABLE in the starter.'.format(
                self.base, error)
            notify('[OA] WARNING: ' + self.problem)
        else:
            notify('[OA] Python setup is running in the background. Log: {}'.format(self.log))

    def running(self):
        return self.process is not None and self.process.poll() is None

    def stop(self, notify):
        """End a setup that is still running, with the programs it started: none stays behind holding the folder. The
        next start installs what is missing."""
        if not self.running():
            return
        try:
            if os.name == 'nt':
                subprocess.run(['taskkill', '/T', '/F', '/PID', str(self.process.pid)], stdin=subprocess.DEVNULL,
                               capture_output=True, timeout=30, creationflags=NO_WINDOW)
            else:
                os.killpg(self.process.pid, signal.SIGKILL)
        except (OSError, subprocess.SubprocessError):
            pass      # the setup process itself is ended below in any case
        if self.running():
            self.process.kill()
        self.process.wait()
        notify('[OA] Python setup stopped; the next start continues it.')

    def ready(self, *, qt_only=False):
        return runtime_ready(self.program, self.packages, qt_only=qt_only)

    def wait(self, *, qt_only=False):
        """Used only when the caller reaches the first dependency it cannot use yet. Without a setup in the background
        (EXTERNAL_PROCESSES) the installation starts here, once."""
        if self.process is None and not self.problem and not self.ready(qt_only=qt_only):
            self.start(self.notify)
        while not self.ready(qt_only=qt_only):
            if self.process is None or self.process.poll() is not None:
                if self.ready(qt_only=qt_only):
                    break
                raise RuntimeSetupError(self.problem or 'Python setup did not finish. See {}.'.format(self.log))
            repaint_windows()
            time.sleep(0.1)


@contextlib.contextmanager
def active_runtime(home, python, notify):
    """Launch setup if it may run beside PowerFactory, then yield immediately so that the case manager can open."""
    global _ACTIVE
    previous = _ACTIVE
    runtime = RuntimeSetup(home, python)
    _ACTIVE = runtime
    try:
        runtime.notify = notify
        if external_processes():
            runtime.start(notify)
        yield
    finally:
        _ACTIVE = previous
        runtime.stop(notify)


def finish_setup(notify):
    """After a successful run: wait for a setup that is still installing, so that it is neither cut off nor left behind.
    pip has its own time limits."""
    if _ACTIVE is not None and _ACTIVE.running():
        notify('[OA] Waiting for the Python setup to finish; this happens after the first start only.')
        _ACTIVE.process.wait()


@contextlib.contextmanager
def site_packages(*, qt_only=False):
    """Temporarily prefer the verified packages from the venv for new imports."""
    if _ACTIVE is None or not _ACTIVE.ready(qt_only=qt_only):
        yield
        return
    path = str(_ACTIVE.packages)
    added = path not in sys.path
    if added:
        sys.path.insert(0, path)
        importlib.invalidate_caches()
    try:
        yield
    finally:
        if added:
            sys.path.remove(path)


def wait_for_qt():
    if _ACTIVE is not None:
        _ACTIVE.wait(qt_only=True)


def in_powerfactory():
    return os.path.basename(sys.executable or '').lower().startswith('powerfactory')


def install_qt(notify=print):
    """Install PyQt6 into the Python PowerFactory runs on, not into the environment of the tool; True after that.

    Only inside PowerFactory: sys.executable is PowerFactory there, so pip runs with the python.exe of the same
    installation. Where that is write-protected, pip installs for the user. A failure is said and returns False.
    """
    if not in_powerfactory():
        return False
    program = os.path.join(sys.base_prefix, 'python.exe')
    notify('[OA] PyQt is missing. Installing PyQt6 into the Python of PowerFactory ({}); this can take a few '
           'minutes.'.format(sys.base_prefix))
    # -P: nothing from the current folder; not -I, which would forbid the installation for the user
    arguments = [program, '-P', '-m', 'pip', 'install', '--no-input', '--disable-pip-version-check',
                 '--only-binary=:all:', '--force-reinstall', 'PyQt6=={}'.format(VERSIONS['PyQt6'])]
    try:
        run_install_command(arguments, 'Installing PyQt6', 1200)
    except RuntimeSetupError as error:
        notify('[OA] WARNING: PyQt6 could not be installed: {}'.format(error))
        return False
    if site.ENABLE_USER_SITE:      # a user folder pip has just created is not yet on the search path
        site.addsitedir(site.getusersitepackages())
    importlib.invalidate_caches()
    return True


def own_numerical_packages():
    """Whether this Python brings numpy and scipy itself and both load."""
    # Ask for both first: loading only numpy would keep it in use beside a scipy from the venv.
    if not all(importlib.util.find_spec(name) for name in NUMERICAL_PACKAGES):
        return False
    try:
        import numpy
        import scipy.sparse
    except Exception:  # installed, but its libraries do not load
        return False
    return True


def wait_for_numerical_packages():
    """Wait for the venv only when this Python cannot calculate with its own packages."""
    if _ACTIVE is not None and not _ACTIVE.ready() and not own_numerical_packages():
        _ACTIVE.wait()


def worker_program():
    """The Python for work beside PowerFactory, None without one. The base Python will do while setup is running."""
    if _ACTIVE is not None and external_processes():
        if _ACTIVE.ready():
            return str(_ACTIVE.program)
        if _ACTIVE.base and os.path.isfile(_ACTIVE.base):
            return _ACTIVE.base
    return None


if __name__ == '__main__':
    try:
        install_runtime(Path(sys.argv[1]), sys.argv[2])
    except (OSError, RuntimeSetupError) as error:
        raise SystemExit(str(error))
