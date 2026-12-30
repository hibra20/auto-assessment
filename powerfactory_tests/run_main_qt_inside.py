"""Standalone ComPython: main_qt.py mit allen Berechnungen in PowerFactory, als Referenz für das Package.

Mit EXTERNAL_PROCESSES = True gibt main_qt.py den Vergleich von (n-1)' mit n-1 an einen eigenen Python-Prozess ab, die
Vorgabe ist False. Dieses Skript schaltet das für einen Lauf in jedem Fall ab. Die Datei main_qt.py bleibt dabei unverändert, geändert wird nur die geladene Kopie im Speicher.

Anleitung
1. Diese Datei als Skriptdatei des ComPython eintragen, das sonst main_qt.py ausführt. Unter einem IntReport werden die
   Tabellen veröffentlicht, sonst nur berechnet und geprüft.
2. Findet das Skript main_qt.py nicht, unten MAIN_QT eintragen.
3. Einen Fall rechnen und Ausgabefenster samt Laufzeiten aufheben.
4. Denselben Fall mit start_outage_assessment.py rechnen und beide Läufe vergleichen.

Python rechnet in PowerFactory viel langsamer als in einem eigenen Prozess. Mit einem kurzen Zeitraum anfangen.
"""

import importlib.util
import os
import sys

# Voller Pfad zu main_qt.py. Leer: outage-assessment/main_qt.py im selben Repository wie dieses Skript.
MAIN_QT = r''

MODULE = 'outage_assessment_main_qt_inside'


def main_qt_path():
    if MAIN_QT:
        return MAIN_QT
    try:
        here = os.path.dirname(os.path.abspath(__file__))
    except NameError:       # als Text eingefügter Code kennt seinen Ordner nicht
        return ''
    return os.path.join(os.path.dirname(here), 'outage-assessment', 'main_qt.py')


def load_inside(path):
    """main_qt.py als Modul, das keinen eigenen Prozess startet."""
    spec = importlib.util.spec_from_file_location(MODULE, path)
    module = importlib.util.module_from_spec(spec)
    previous = sys.modules.get(MODULE)
    sys.modules[MODULE] = module
    kept, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(MODULE)
        if previous is not None:
            sys.modules[MODULE] = previous
        raise
    finally:
        sys.dont_write_bytecode = kept
    # Die QApplication eines früheren Laufs lebt nur, solange jemand auf sie verweist.
    module._QT_APPLICATION = getattr(previous, '_QT_APPLICATION', None)
    if not callable(getattr(module, 'n1_worker_program', None)):
        raise RuntimeError('{} hat keine Funktion n1_worker_program: Der Lauf wäre keine Referenz.'.format(path))
    module.n1_worker_program = lambda: None
    return module


def start():
    """Der Rückgabewert von main_qt.py: 0 nach einem veröffentlichten Bericht."""
    path = main_qt_path()
    if not os.path.isfile(path):
        print('[Referenz] FEHLER: main_qt.py nicht gefunden ({}). MAIN_QT oben im Skript eintragen.'.format(
            path or 'kein Pfad'), flush=True)
        return 1
    module = load_inside(path)
    print('[Referenz] main_qt.py {}: alle Berechnungen in PowerFactory, kein eigener Prozess.'.format(
        module.PUBLISHER_VERSION), flush=True)
    return module.exit_code(module.main())


if __name__ == '__main__':
    code = start()
    if code:
        # Wie in main_qt.py: ohne veröffentlichte Tabellen darf kein Bericht entstehen.
        raise SystemExit(code)
