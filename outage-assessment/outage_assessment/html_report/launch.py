"""Hands the report tables to a program of its own, which writes the interactive HTML report.

The run only saves the tables and starts that program. It does not wait for it, and nothing that goes wrong here
changes the calculation or the PowerFactory report.
"""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys

from ..n1.worker import n1_worker_program

PACKAGE_FOLDER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROGRAM = os.path.join(PACKAGE_FOLDER, 'html_report', 'make_report.py')
# Beside the package, so that the Python of PowerFactory stays as it is.
ENVIRONMENT = os.path.join(os.path.dirname(PACKAGE_FOLDER), 'report_env')


def report_folder():
    return os.path.join(os.path.expanduser('~'), 'OutageAssessment', 'reports')


def _file_name(project, stamp):
    """The name of the project as far as every file system accepts it, then the stamp of the run."""
    return '{}_{}'.format(re.sub(r'[^\w-]+', '_', str(project)).strip('_')[:60] or 'project',
                          re.sub(r'[^\w-]+', '_', str(stamp)))


def _json_rows(rows):
    """The rows with None for a value that is no number: JSON has no NaN."""
    return [{field: None if isinstance(value, float) and not math.isfinite(value) else value
             for field, value in row.items()} for row in rows]


def process_options(windows):
    """The program outlives the run: on Windows without a console window of its own, elsewhere in its own session."""
    if windows:
        return {'creationflags': getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000)
                | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0x00000200)}
    return {'start_new_session': True}


def start_html_report(payload, project, stamp, open_when_finished=False):
    """Save the tables and start the program. Returns the path the report will have; raises when it cannot start."""
    folder = report_folder()
    os.makedirs(folder, exist_ok=True)
    base = name = os.path.join(folder, _file_name(project, stamp))
    number = 1
    while any(os.path.exists(name + ending) for ending in ('.json', '.html')):
        number += 1
        name = '{}_{}'.format(base, number)
    tables, report = name + '.json', name + '.html'
    with open(tables, 'w', encoding='utf-8') as stream:
        json.dump({'tables': {table: _json_rows(rows) for table, rows in payload.items()}},
                  stream, ensure_ascii=False, default=str)
    command = [n1_worker_program() or sys.executable, '-I', '-B', '-X', 'utf8', PROGRAM, tables, report, ENVIRONMENT]
    if open_when_finished:
        command.append('--open')
    subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     cwd=folder, close_fds=True, **process_options(os.name == 'nt'))
    return report
