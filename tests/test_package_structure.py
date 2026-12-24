"""How the package holds together: which module may use which, and what a from-import must not freeze."""

from __future__ import annotations

import ast
import json
import subprocess
import sys

from _paths import PACKAGE, package_files

# From the bottom to the top; a module imports only from its own group or from groups to its left.
BASE = ("config", "contract", "version", "values", "state", "settings", "runtime")
LAYERS = {**dict.fromkeys(BASE, 0), "pf": 1, "core": 2, "planning": 3, "qds": 3, "n1": 4, "report": 5, "gui": 5, "html_report": 5, "app": 6}
# Read through their module everywhere, because a run or a test replaces them.
REPLACED = {"RUN_STATS", "COLUMN_BUFFER", "_ACTIVE_SETTINGS", "OFFLINE", "LOG_LEVEL", "CASE_SOURCE", "CASE_CONFIG_DIR",
            "RUN_REFERENCE_CASE"}


def _name(path):
    return path.relative_to(PACKAGE).with_suffix("").as_posix()


def _imports(path):
    """(module, name) of every import from the package in this file; the module as 'n1/run'."""
    here = path.relative_to(PACKAGE).parent.parts
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.level:
            base = here[:len(here) - node.level + 1] + tuple((node.module or "").split(".") if node.module else ())
            for alias in node.names:
                yield "/".join(base), alias.name


def test_no_module_keeps_a_copy_of_a_value_that_is_replaced_later():
    replaced = set(REPLACED)
    for path in package_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        replaced |= {name for node in ast.walk(tree) if isinstance(node, ast.Global) for name in node.names}
    frozen = [(_name(path), name) for path in package_files() for _module, name in _imports(path) if name in replaced]
    assert not frozen, "import the module, not the name"


def test_every_module_uses_only_modules_below_it():
    wrong = []
    for path in package_files():
        group = _name(path).split("/")[0]
        if group == "__init__":
            continue
        for module, name in _imports(path):
            other = (module or name).split("/")[0]
            if LAYERS[other] > LAYERS[group] or (LAYERS[other] == LAYERS[group] and other != group and LAYERS[group]):
                wrong.append((_name(path), module, name))
    assert not wrong


def test_no_file_collects_the_names_of_others():
    for path in package_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        assert not [node for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.names[0].name == "*"]
        if path.name == "__init__.py":
            assert all(isinstance(node, ast.Expr) for node in tree.body), path


def test_loading_the_package_loads_neither_the_window_library_nor_numpy():
    program = ("import json, sys; sys.path.insert(0, sys.argv[1]); import outage_assessment.app.main; "
               "print(json.dumps(sorted({name.split('.')[0] for name in sys.modules})))")
    done = subprocess.run([sys.executable, "-I", "-B", "-c", program, str(PACKAGE.parent)], capture_output=True, text=True,
                          timeout=60, check=True)
    assert not {"PyQt6", "PyQt5", "numpy", "scipy", "powerfactory"} & set(json.loads(done.stdout))
