"""Folders of the user on this computer."""

from __future__ import annotations

import os
import re

CSIDL_DESKTOPDIRECTORY = 0x10


def installation_folder(code):
    """The folder the start script downloaded the code into, seen from the folder `code` that holds this package; the
    folder Outage-Assessments of the user for any other copy. start_outage_assessment.py has the same rule."""
    source = os.path.dirname(code)
    if (os.path.basename(code), os.path.basename(source)) == ('outage-assessment', 'source') \
            and os.path.isfile(os.path.join(source, '.git', 'shallow')):
        return os.path.dirname(source)
    return os.path.join('~', 'Outage-Assessments')


# The HTML reports, one folder per study.
REPORTS_FOLDER = installation_folder(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


def file_part(name):
    """A name as far as every file system accepts it."""
    return re.sub(r'[^\w-]+', '_', str(name)).strip('_')[:60] or 'study'


def study_report_folder(study):
    """Return the study's report folder without creating it."""
    root = os.path.expanduser(REPORTS_FOLDER)
    if not os.path.isabs(root):
        return ''
    return os.path.join(root, file_part(study) if study else '<project>')


def _windows_desktop():
    """The desktop as Windows knows it: also when OneDrive or the company moved it."""
    import ctypes
    path = ctypes.create_unicode_buffer(260)
    failed = ctypes.windll.shell32.SHGetFolderPathW(None, CSIDL_DESKTOPDIRECTORY, None, 0, path)
    return '' if failed else path.value


def desktop_folder():
    """The desktop of the user, the user folder when there is none."""
    home = os.path.expanduser('~')
    try:
        found = _windows_desktop() if os.name == 'nt' else ''
    except Exception:
        found = ''
    return next((folder for folder in (found, os.path.join(home, 'Desktop')) if folder and os.path.isdir(folder)), home)


def folder_problem(folder):
    """Why no file can be written into `folder`; '' when it can. Nothing is created."""
    if not os.path.isabs(folder):
        return 'not a complete path'
    if not os.path.isdir(folder):
        return 'the folder does not exist'
    return '' if os.access(folder, os.W_OK) else 'no permission to write there'
