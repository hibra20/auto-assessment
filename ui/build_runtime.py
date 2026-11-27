"""Bring main_qt.py in line with main.py (development tool, not part of the delivery).

    python3 ui/build_runtime.py [--check]

main.py is the one source of the program: every function, the data contract, the versions, the logging and the
case editor are written there and only there. main_qt.py is main.py with two parts of its own:

- its module docstring (it names PyQt instead of tkinter), and
- the case manager window between the lines
      # >>> window of the case manager ...
      # <<< end of the window of the case manager
  (PyQt in main_qt.py, tkinter in main.py).

The tool writes main_qt.py as: its own docstring, a notice that the file is derived, then main.py after its
docstring with the window block replaced by main_qt.py's own window block. Edit everything in main.py; edit only
the window block (and the docstring) in main_qt.py. A change elsewhere in main_qt.py is overwritten.

The tool refuses to write when a window block is missing or doubled, when the window code imports a module of
this repository or anything PowerFactory does not provide, when the shared code uses a name that only one of the
two windows defines, or when the result does not compile. --check writes nothing and exits with 1 when main_qt.py
differs from what the tool would write; CI runs it.
"""

from __future__ import annotations

import argparse
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "outage-assessment" / "main.py"
QT = ROOT / "outage-assessment" / "main_qt.py"
WINDOW = re.compile(r"(?ms)^# >>> window of the case manager .*?^# <<< end of the window of the case manager\n")
NOTICE = ("# main_qt.py is main.py with the PyQt case manager window: ui/build_runtime.py writes everything outside\n"
          "# the window block from main.py. Edit main.py, and here only the window block.\n")
ALLOWED_THIRD_PARTY = {"powerfactory", "tkinter", "PyQt5", "PyQt6", "PySide2", "PySide6"}


class BuildError(Exception):
    pass


def split(text, name):
    """(docstring, body after it, window block) of one script."""
    if not text.startswith('"""'):
        raise BuildError(name + " does not start with its module docstring")
    end = text.index('\n"""\n', 3) + 5
    docstring, body = text[:end], text[end:]
    windows = WINDOW.findall(body)
    begins = len(re.findall(r"(?m)^# >>> window of the case manager", body))
    ends = len(re.findall(r"(?m)^# <<< end of the window of the case manager", body))
    if len(windows) != 1 or begins != 1 or ends != 1:
        raise BuildError("{} holds {} window blocks, not one".format(name, len(windows)))
    return docstring, body, windows[0]


def defined(tree):
    names = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            for target in (node.targets if isinstance(node, ast.Assign) else [node.target]):
                names.update(item.id for item in ast.walk(target) if isinstance(item, ast.Name))
    return names


def check_window(window, name):
    tree = ast.parse(window, filename=name + " window")
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level:
            raise BuildError(name + ": relative import in the window")
        roots = ([alias.name.split(".")[0] for alias in node.names] if isinstance(node, ast.Import) else
                 [node.module.split(".")[0]] if isinstance(node, ast.ImportFrom) else [])
        for root in roots:
            if root not in sys.stdlib_module_names and root not in ALLOWED_THIRD_PARTY:
                raise BuildError("{}: the window imports {}, which PowerFactory does not provide".format(name, root))
    return tree


def build(main_text=None, qt_text=None):
    """The text main_qt.py must have."""
    main_text = MAIN.read_text(encoding="utf-8") if main_text is None else main_text
    qt_text = QT.read_text(encoding="utf-8") if qt_text is None else qt_text
    _main_doc, body, tk_window = split(main_text, "main.py")
    qt_doc, _qt_body, qt_window = split(qt_text, "main_qt.py")
    tk_names = defined(check_window(tk_window, "main.py"))
    qt_names = defined(check_window(qt_window, "main_qt.py"))
    shared = ast.parse(body.replace(tk_window, ""))
    used = {node.id for node in ast.walk(shared) if isinstance(node, ast.Name)}
    one_sided = {symbol for symbol in used if (symbol in tk_names) != (symbol in qt_names)}
    if one_sided:
        raise BuildError("the shared code uses {} from only one window".format(", ".join(sorted(one_sided))))
    text = qt_doc + NOTICE + body.replace(tk_window, qt_window)
    try:
        compile(text, "main_qt.py", "exec")
    except SyntaxError as exc:
        raise BuildError("the derived main_qt.py does not compile: {}".format(exc)) from None
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="only report whether main_qt.py is in line")
    args = parser.parse_args()
    try:
        text = build()
    except BuildError as exc:
        print("build failed: " + str(exc))
        return 2
    current = QT.read_text(encoding="utf-8")
    if current == text:
        print("main_qt.py is in line with main.py")
        return 0
    if args.check:
        print("out of date: outage-assessment/main_qt.py (run python3 ui/build_runtime.py)")
        return 1
    QT.write_text(text, encoding="utf-8")
    print("wrote outage-assessment/main_qt.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
