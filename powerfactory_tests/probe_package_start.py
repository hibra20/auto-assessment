"""Standalone ComPython probe: how does PowerFactory run a script that loads the package outage_assessment?

Anleitung
1. Diese Datei als Skriptdatei eines eigenen ComPython eintragen. PACKAGE_FOLDER kann dann leer bleiben.
2. Zweimal nacheinander ausführen, ohne PowerFactory dazwischen zu schließen. Ein Projekt muss nicht aktiv sein.
3. Den Text der Datei in ein zweites ComPython einfügen, PACKAGE_FOLDER unten eintragen (der Ordner, in dem der Ordner
   outage_assessment liegt) und einmal ausführen. Das zeigt, ob eingefügter Code seinen Ordner kennt.
4. Das Ausgabefenster aller drei Läufe zurückschicken, oder die Protokolldateien aus der jeweils zweiten Zeile.

Die Probe ändert nichts am Projekt und liest daraus nur die Attribute des ausgeführten ComPython; sie nennt keine
Projektnamen, der Benutzerordner erscheint als ~. Sie lädt PyQt und legt eine QApplication an, wenn PowerFactory keine hat, wie es der Fallmanager auch tut.
CHECK_QT = False lässt das weg.

It answers: which program and version Python reports (sys.executable, sys.version), whether __file__ is set, which
folders are searched, whether modules stay loaded between two runs, whether a QApplication outlives the module that held
it, whether python.exe starts with -I and imports the package, and which package versions are installed.
"""

import importlib
import importlib.metadata
import importlib.util
import os
import subprocess
import sys
import types
from datetime import datetime

# The folder that contains the folder outage_assessment; empty: outage-assessment beside the folder of this file.
PACKAGE_FOLDER = r''
CHECK_QT = True

APP = None
LOG_PATH = None
MARKER = 'outage_assessment_start_probe'      # stays in sys.modules, so the next run can find it
HOLDER = 'outage_assessment_probe_holder'     # holds the QApplication and is dropped, as the start script does
PACKAGES = ('PyQt6', 'PyQt5', 'PySide6', 'numpy', 'scipy')
CHILD = ('import sys\n'
         'print("version", sys.version.split()[0], "isolated", sys.flags.isolated)\n'
         'sys.path.insert(0, sys.argv[1])\n'
         'sys.dont_write_bytecode = True\n'
         'import outage_assessment.n1.worker\n'
         'from outage_assessment.version import VERSION_TEXT\n'
         'print("package", VERSION_TEXT)\n')


def shown(value):
    """The text of a value with the user folder as ~."""
    home = os.path.expanduser('~')
    text = str(value)
    return text.replace(home, '~') if len(home) > 1 else text


def emit(message):
    message = shown(message)
    if LOG_PATH:
        try:
            with open(LOG_PATH, 'a', encoding='utf-8') as stream:
                stream.write(message + '\n')
        except OSError:
            pass
    try:
        APP.PrintPlain(message)
    except Exception:
        print(message, flush=True)


def interpreter():
    emit('sys.executable      {}'.format(sys.executable))
    emit('sys.version         {}'.format(sys.version.replace('\n', ' ')))
    emit('sys.prefix          {}'.format(sys.prefix))
    emit('sys.base_prefix     {}'.format(sys.base_prefix))
    emit('user packages       {}'.format('searched' if sys.flags.no_user_site == 0 else 'not searched'))
    names = globals()
    emit('__name__            {}'.format(names.get('__name__')))
    emit('__file__            {}'.format(names.get('__file__', 'NOT SET')))
    loaded = sys.modules.get('__main__')
    emit('__main__ is this script: {}; its __file__: {}'.format(
        'yes' if loaded is not None and vars(loaded) is names else 'no', getattr(loaded, '__file__', 'NOT SET')))
    emit('current folder      {}'.format(os.getcwd()))
    for number, folder in enumerate(sys.path):
        emit('sys.path[{}]{} {}'.format(number, ' ' * (10 - len(str(number))), folder or '(empty: the current folder)'))


def script_object():
    """Whether PowerFactory names the script file at the ComPython; the attribute, never its value."""
    try:
        script = APP.GetCurrentScript()
    except Exception as exc:
        emit('GetCurrentScript: not readable ({})'.format(type(exc).__name__))
        return
    if script is None:
        emit('GetCurrentScript: None')
        return
    names, found = [], []
    try:
        names = [name for name in script.GetAvailableAttributes() or [] if isinstance(name, str)]
    except Exception as exc:
        emit('GetAvailableAttributes: not readable ({})'.format(type(exc).__name__))
    for name in names:
        try:
            value = script.GetAttribute(name)
        except Exception:
            continue
        if isinstance(value, str) and value.lower().endswith('.py'):
            found.append('{} ({})'.format(name, 'an existing file' if os.path.isfile(value) else 'no existing file'))
    emit('ComPython attributes that name a .py file: {} (of {} attributes)'.format(', '.join(found) or 'none', len(names)))


def earlier_run():
    """What the previous run left behind; the marker module of this process."""
    marker = sys.modules.get(MARKER)
    kept = globals().get('PROBE_WAS_HERE')
    if marker is None:
        marker = types.ModuleType(MARKER)
        marker.runs, marker.application = 0, None
        sys.modules[MARKER] = marker
    marker.runs += 1
    emit('RESULT modules between two runs: {}'.format(
        'KEPT, this is run {} in the same Python'.format(marker.runs) if marker.runs > 1 else
        'no earlier run found (expected in the first run; in the second run it means NOT KEPT)'))
    emit('Names of the previous script run: {}'.format('kept' if kept else 'not found'))
    globals()['PROBE_WAS_HERE'] = True
    emit('Modules of outage_assessment already loaded: {}'.format(
        sum(name.split('.')[0] == 'outage_assessment' for name in sys.modules)))
    return marker


def qt(marker):
    loaded = [name for name in ('PyQt6', 'PyQt5', 'PySide6', 'PySide2') if name in sys.modules]
    emit('Qt for Python already loaded: {}'.format(', '.join(loaded) or 'none'))
    if not CHECK_QT:
        emit('QApplication: SKIPPED (CHECK_QT = False)')
        return
    if [name for name in loaded if name.startswith('PySide')]:
        emit('QApplication: SKIPPED, a second Qt version must not be loaded')
        return
    widgets = None
    for name in loaded or ('PyQt6', 'PyQt5'):
        try:
            widgets = importlib.import_module(name + '.QtWidgets')
            break
        except ImportError as exc:
            emit('{}: not loaded ({})'.format(name, exc))
    if widgets is None:
        emit('RESULT QApplication: NOT TESTED, no PyQt')
        return
    import threading
    emit('{}: loaded; main thread: {}'.format(name, threading.current_thread() is threading.main_thread()))
    application = widgets.QApplication.instance()
    if marker.application is not None:
        emit('RESULT QApplication of the previous run: {}'.format(
            'STILL THERE' if application is marker.application else 'GONE' if application is None else 'ANOTHER ONE'))
    if application is None:
        if threading.current_thread() is not threading.main_thread():
            emit('RESULT QApplication: NOT TESTED, the script runs outside the main thread')
            return
        application = widgets.QApplication(['Outage Assessment'])
        emit('QApplication: none there, created by this probe')
    else:
        emit('QApplication: there already ({})'.format(type(application).__name__))
    holder = types.ModuleType(HOLDER)
    holder.application = marker.application = application
    sys.modules[HOLDER] = holder
    del holder, application
    del sys.modules[HOLDER]
    emit('RESULT QApplication after dropping the module that held it: {}'.format(
        'STILL THERE' if widgets.QApplication.instance() is marker.application else 'GONE'))


def package_folder():
    if PACKAGE_FOLDER:
        return PACKAGE_FOLDER
    script = globals().get('__file__')
    if not script:
        return None
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(script))), 'outage-assessment')


def second_process():
    inside = os.path.basename(sys.executable or '').lower().startswith('python')
    program = sys.executable if inside else os.path.join(sys.base_prefix, 'python.exe')
    folder = package_folder()
    emit('Second process: {} ({})'.format(program, 'exists' if os.path.isfile(program) else 'DOES NOT EXIST'))
    if folder is None:
        emit('RESULT second process: NOT TESTED, __file__ is not set; write the folder into PACKAGE_FOLDER')
        return
    try:
        done = subprocess.run([program, '-I', '-X', 'utf8', '-c', CHILD, folder], stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=60, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except (OSError, subprocess.TimeoutExpired) as exc:
        emit('RESULT second process: FAILED ({}: {})'.format(type(exc).__name__, exc))
        return
    for line in done.stdout.decode('utf-8', 'replace').splitlines():
        emit('  ' + line)
    if done.returncode:
        emit('  ' + done.stderr.decode('utf-8', 'replace').strip()[-600:])
    emit('RESULT second process: {}'.format('OK, it imports the package' if done.returncode == 0 else 'FAILED'))


def packages():
    for name in PACKAGES:
        try:
            text = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            text = 'not installed'
        emit('{:<19} {}'.format(name, text))


def main():
    global APP, LOG_PATH
    try:
        import powerfactory
        APP = powerfactory.GetApplication()
    except ImportError:
        APP = None
    folder = os.path.join(os.path.expanduser('~'), 'OutageAssessment', 'probes')
    try:
        os.makedirs(folder, exist_ok=True)
        LOG_PATH = os.path.join(folder, 'package_start_{}.log'.format(datetime.now().strftime('%y%m%d-%H%M%S-%f')))
    except OSError:
        LOG_PATH = None
    emit('[package start probe] BEGIN')
    emit('Log file: {}'.format(LOG_PATH or 'could not be written'))
    print('[package start probe] This line comes from print(). If it is missing, print() does not reach this window.',
          flush=True)
    marker = None
    for title, part in (('Interpreter', interpreter), ('Script object', script_object), ('Previous run', earlier_run),
                        ('Packages', packages), ('Second process', second_process), ('Qt', None)):
        emit('--- ' + title)
        try:
            if part is None:
                if marker is not None:
                    qt(marker)
            elif part is earlier_run:
                marker = earlier_run()
            else:
                part()
        except Exception as exc:
            emit('FAILED: {}: {}'.format(type(exc).__name__, exc))
    emit('[package start probe] END')


if __name__ == '__main__':
    main()
