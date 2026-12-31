"""No program names a folder of one particular computer: a place is chosen by the user or follows from the user folder or
from where the code lies."""

from __future__ import annotations

import ast
import re
import runpy
from pathlib import Path

import pytest

from outage_assessment.runtime import folders

ROOT = Path(__file__).resolve().parents[1]
STARTER = ROOT / "outage-assessment" / "start_outage_assessment.py"
FIXED = re.compile(r"^(?:[A-Za-z]:[\\/]\w|/(?:Users|home|opt|usr/local|Applications|private)/)")
FIXED_IN_SHELL = re.compile(r"""(?:^|[\s"'=(:])(?:[A-Za-z]:\\\w|/(?:Users|home|opt|usr/local|Applications)/)""")


def python_paths(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return ["{}:{} {!r}".format(path.relative_to(ROOT), node.lineno, node.value) for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and FIXED.match(node.value)]


def shell_paths(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    return ["{}:{} {}".format(path.relative_to(ROOT), number, line.strip()) for number, line in enumerate(lines, 1)
            if not line.lstrip().startswith("#") and FIXED_IN_SHELL.search(line)]


def test_no_program_names_a_folder_of_one_computer():
    found, looked_at = [], 0
    for folder in ("outage-assessment", "powerfactory_tests", "scripts", "ui", "performance"):
        for path in sorted((ROOT / folder).rglob("*")):
            read = {".py": python_paths, ".sh": shell_paths, ".ps1": shell_paths}.get(path.suffix)
            # The environment of the HTML report is created beside the package and holds the activation scripts of Python.
            if read and not {"__pycache__", "report_env", "bin", "obj"} & set(path.relative_to(ROOT).parts):
                looked_at += 1
                found += read(path)
    assert looked_at and not found, "\n".join(found)


@pytest.mark.parametrize("name, shallow, installed", [
    ("source", True, True), ("source", False, False), ("GridLensAssessment", True, False)])
def test_the_start_script_and_the_reports_agree_on_the_installation(tmp_path, monkeypatch, name, shallow, installed):
    monkeypatch.setenv("HOME", str(tmp_path / "user"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "user"))
    code = tmp_path / "Any where" / name / "outage-assessment"
    (code.parent / ".git").mkdir(parents=True)
    if shallow:
        (code.parent / ".git" / "shallow").touch()
    expected = tmp_path / "Any where" if installed else tmp_path / "user" / "Outage-Assessments"
    starter = runpy.run_path(str(STARTER))
    assert starter["install_folder"](code) == expected
    assert Path(folders.installation_folder(str(code))).expanduser() == expected


def test_a_chosen_installation_folder_wins(tmp_path):
    starter = runpy.run_path(str(STARTER))
    starter["install_folder"].__globals__["INSTALL_FOLDER"] = str(tmp_path / "chosen")
    assert starter["install_folder"](None) == tmp_path / "chosen"
