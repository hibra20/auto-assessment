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

from ..n1 import worker
from ..runtime.environment import worker_program
from ..runtime.folders import desktop_folder, file_part, folder_problem, study_report_folder

PACKAGE_FOLDER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROGRAM = os.path.join(PACKAGE_FOLDER, 'html_report', 'make_report.py')
# Used for runs outside the managed ComPython launcher.
ENVIRONMENT = os.path.join(os.path.dirname(PACKAGE_FOLDER), 'report_env')


def work_folder():
    """Where the saved tables and the log of the program lie; the report itself goes where the user wants it."""
    return os.path.join(os.path.expanduser('~'), 'OutageAssessment', 'reports')


def target_folder(chosen, study):
    """(folder of the report, what went wrong). An empty choice is the folder of the study below REPORTS_FOLDER, which
    is created; the desktop when that cannot be used either."""
    problem = ''
    if chosen:
        reason = folder_problem(chosen)
        if not reason:
            return chosen, ''
        problem = '{}: {}'.format(chosen, reason)
    folder = study_report_folder(study or 'study')
    if folder:
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError as error:
            reason = str(error)
        else:
            reason = folder_problem(folder)
        if not reason:
            return folder, problem
        problem = problem or '{}: {}'.format(folder, reason)
    return desktop_folder(), problem


def _file_name(name, stamp):
    """The study name as far as every file system accepts it, then the stamp of the run."""
    return '{}_{}'.format(file_part(name), re.sub(r'[^\w-]+', '_', str(stamp)))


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


def start_html_report(payload, name, stamp, open_when_finished=False, folder='', extras=None):
    """Save the tables and start the program. Returns the path the report will have; raises when it cannot start.

    `extras` is what only this report shows: the study name and the distributions and time courses of the equipment.
    """
    work = work_folder()
    os.makedirs(work, exist_ok=True)
    base = name = _file_name(name, stamp)
    number = 1
    while os.path.exists(os.path.join(work, name + '.json')) or os.path.exists(os.path.join(folder or work, name + '.html')):
        number += 1
        name = '{}_{}'.format(base, number)
    tables, report = os.path.join(work, name + '.json'), os.path.join(folder or work, name + '.html')
    with open(tables, 'w', encoding='utf-8') as stream:
        json.dump(dict(extras or {}, tables={table: _json_rows(rows) for table, rows in payload.items()}),
                  stream, ensure_ascii=False, default=str)
    managed = worker_program()
    program = managed or worker.n1_worker_program() or sys.executable
    command = [program, '-I', '-B', '-X', 'utf8', PROGRAM, tables, report, ENVIRONMENT]
    if managed:
        command.append('--inside')
    if open_when_finished:
        command.append('--open')
    subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     cwd=work, close_fds=True, **process_options(os.name == 'nt'))
    return report
