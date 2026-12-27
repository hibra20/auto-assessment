"""Loading PyQt6 or PyQt5 when the case manager opens."""

from __future__ import annotations

from ..runtime.errors import OutageAssessmentError
from ..runtime import environment
from .widgets import _build_qt_toolkit


class CaseManagerUnavailable(OutageAssessmentError):
    """PyQt or Qt cannot open a window in this PowerFactory installation."""


# Which PyQt the case manager loads: 'auto' reuses a binding PowerFactory already
# loaded, otherwise tries PyQt6 and then PyQt5. Two Qt versions never share a process.
QT_BINDING = 'auto'
QT_BINDINGS = ('PyQt6', 'PyQt5')
_QT = None
_QT_APPLICATION = None


def load_qt():
    """(binding, QtCore, QtGui, QtWidgets) of one PyQt binding; CaseManagerUnavailable when none can be loaded."""
    # The Python of PowerFactory first: its own PyQt, else PyQt6 installed into it. The environment of the tool is what
    # is left when that installation is not possible.
    qt = find_qt()
    if qt is None and QT_BINDING != 'PyQt5' and environment.install_qt():
        qt = find_qt()
    if qt is None:
        with environment.site_packages(qt_only=True):
            qt = find_qt()
    if qt is None and environment.wait_for_qt():
        with environment.site_packages(qt_only=True):
            qt = find_qt()
    if qt is not None:
        return qt
    import platform
    import sys
    raise CaseManagerUnavailable('Neither PyQt6 nor PyQt5 is installed in the Python environment of PowerFactory '
                                 '(Python {}, {}).'.format(platform.python_version(), sys.prefix))


def find_qt():
    """Try the Qt bindings already available to this interpreter, preserving any binding already loaded."""
    import importlib
    import sys
    if QT_BINDING not in ('auto',) + QT_BINDINGS:
        raise CaseManagerUnavailable("QT_BINDING must be 'auto', 'PyQt6' or 'PyQt5', not {!r}.".format(QT_BINDING))
    loaded = {name for name in QT_BINDINGS + ('PySide6', 'PySide2')
              if any(key == name or key.startswith(name + '.') for key in sys.modules)}
    if loaded & {'PySide6', 'PySide2'} or len(loaded) > 1:
        raise CaseManagerUnavailable('Qt bindings already loaded in this process: {}. The case manager does not load a '
                                     'second Qt version.'.format(', '.join(sorted(loaded))))
    if loaded and QT_BINDING != 'auto' and QT_BINDING not in loaded:
        raise CaseManagerUnavailable('{} is already loaded; QT_BINDING = {!r} would mix two Qt versions.'.format(
            next(iter(loaded)), QT_BINDING))
    candidates = sorted(loaded) if loaded else (list(QT_BINDINGS) if QT_BINDING == 'auto' else [QT_BINDING])
    for name in candidates:
        try:
            importlib.import_module(name)
        except ModuleNotFoundError as exc:
            if exc.name != name:
                raise CaseManagerUnavailable('{} is installed but a dependency is missing: {}'.format(name, exc)) from None
            continue
        try:
            modules = [importlib.import_module(name + '.' + part) for part in ('QtCore', 'QtGui', 'QtWidgets')]
        except (ImportError, OSError) as exc:
            if isinstance(exc, ModuleNotFoundError) and str(exc.name).startswith(name + '.'):
                # A folder an uninstall left behind, or a half installation: not installed. Forgotten, so that the next
                # look does not take it for a loaded binding and finds what is installed meanwhile.
                for key in [key for key in sys.modules if key == name or key.startswith(name + '.')]:
                    del sys.modules[key]
                continue
            raise CaseManagerUnavailable('{} could not be loaded: {}. Check the Python version, the architecture and '
                                         'the Qt installation.'.format(name, exc)) from None
        return (name,) + tuple(modules)
    return None


def qt_toolkit():
    """The loaded PyQt binding with the enums and widget classes of the case manager, built once per process."""
    global _QT
    if _QT is None:
        _QT = _build_qt_toolkit(*load_qt())
    return _QT


def qt_application(qt):
    """The QApplication of this process: PowerFactory's when it has one, else one created once and kept alive.

    The case manager never quits, restyles or replaces the host application.
    """
    import threading
    global _QT_APPLICATION
    app = qt.QtWidgets.QApplication.instance()
    if app is None:
        if threading.current_thread() is not threading.main_thread():
            raise CaseManagerUnavailable('Qt needs the GUI main thread. Start the ComPython directly from PowerFactory.')
        if qt.binding == 'PyQt5':
            for name in ('AA_EnableHighDpiScaling', 'AA_UseHighDpiPixmaps'):
                attribute = getattr(qt.Qt, name, None)
                if attribute is not None:
                    qt.QtCore.QCoreApplication.setAttribute(attribute, True)
        app = qt.QtWidgets.QApplication(['Outage Assessment'])
    if not isinstance(app, qt.QtWidgets.QApplication):
        raise CaseManagerUnavailable('The Qt application of this process has no widget support.')
    if qt.QtCore.QThread.currentThread() != app.thread():
        raise CaseManagerUnavailable('The ComPython runs outside the Qt GUI thread. Start it directly from PowerFactory.')
    _QT_APPLICATION = app
    return app
