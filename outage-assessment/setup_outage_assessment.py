"""Checks the Python of PowerFactory for Outage Assessment and, when asked to, completes it.

Run this file as a ComPython of its own. Without a configuration it only checks and changes nothing: the Python version,
PyQt6 or PyQt5 for the case manager, numpy and scipy for the n-1 method 'Flow estimate' (numpy also speeds up the HTML report),
and the installed files.

It installs packages or fetches the code from Azure DevOps only when setup.ini in the folder OutageAssessment of the user
folder says so; setup_outage_assessment.ini is the template. From the server it only reads (clone, fetch). A clone is only
moved forward; one with local changes stays as it is. Git asks for the sign-in itself, no credentials are kept here.
"""

import configparser
import importlib.metadata
import importlib.util
import os
import re
import shutil
import subprocess
import sys

# The configuration file; empty: OutageAssessment/setup.ini in the user folder.
CONFIG_FILE = r''

MINIMUM_PYTHON = (3, 11)
PACKAGES = ('PyQt6', 'PyQt5', 'numpy', 'scipy')
PLACEHOLDER = '<AZURE-DEVOPS-URL>'
DEFAULTS = {'install_packages': '', 'update_code': 'no', 'clone_folder': '', 'repository_url': ''}
START_SCRIPT = 'start_outage_assessment.py'
INSTALL_TIMEOUT_S = 1200
GIT_TIMEOUT_S = 600


class SetupError(Exception):
    """A step was not done; the text says why and what to do."""


def without_credentials(text):
    """The text with 'user:password@' taken out of every address."""
    return re.sub(r"([A-Za-z][A-Za-z0-9+.-]*://)[^\s'\"]*@", r'\1', text)


def say(text):
    """One message in the output window of PowerFactory. Every output passes here, so none shows credentials."""
    text = '[OA setup] ' + without_credentials(text)
    try:
        import powerfactory
        powerfactory.GetApplication().PrintPlain(text)
    except Exception:
        print(text, flush=True)


def run_program(arguments, timeout=60):
    """(exit code, output) of a program without a window; its error message when it fails."""
    environment = dict(os.environ, GIT_TERMINAL_PROMPT='0')
    try:
        done = subprocess.run([str(item) for item in arguments], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              encoding='utf-8', errors='replace', timeout=timeout, env=environment,
                              creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except subprocess.TimeoutExpired:
        return 1, 'no answer within {} s'.format(timeout)
    except OSError as error:
        return 1, str(error)
    if done.returncode:
        return done.returncode, (done.stderr.strip() or done.stdout.strip())[-1500:]
    return 0, done.stdout.strip()


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
def config_path():
    return CONFIG_FILE or os.path.join(os.path.expanduser('~'), 'OutageAssessment', 'setup.ini')


def read_config():
    """The settings of setup.ini; the defaults, which change nothing, when there is no such file."""
    parser = configparser.ConfigParser(interpolation=None)
    try:
        with open(config_path(), encoding='utf-8-sig') as stream:
            parser.read_file(stream)
        values = dict(DEFAULTS, **parser['setup'])
    except FileNotFoundError:
        values = dict(DEFAULTS)
    except (OSError, ValueError, KeyError, configparser.Error) as error:
        raise SetupError('{} cannot be read: {}'.format(config_path(), error)) from None
    unknown = sorted(set(values) - set(DEFAULTS))
    if unknown:
        raise SetupError('{} has unknown settings: {}.'.format(config_path(), ', '.join(unknown)))
    update = values['update_code'].strip().lower()
    if update not in ('yes', 'no'):
        raise SetupError('{}: update_code must be yes or no.'.format(config_path()))
    install = [name.strip() for name in values['install_packages'].split(',') if name.strip()]
    if set(install) - set(PACKAGES):
        raise SetupError('{}: install_packages may name only {}.'.format(config_path(), ', '.join(PACKAGES)))
    url = values['repository_url'].strip()
    if re.search(r'''[\s'"]''', url):
        # Such a sign-in part would not be recognised as one, neither here nor in the messages of Git.
        raise SetupError('{}: repository_url must not contain blanks or quotation marks.'.format(config_path()))
    config = {'install_packages': install, 'update_code': update == 'yes',
              'clone_folder': os.path.expanduser(values['clone_folder'].strip()),
              'repository_url': '' if url == PLACEHOLDER else url}
    if config['update_code'] and not os.path.isabs(config['clone_folder']):
        raise SetupError('{}: update_code = yes needs clone_folder with its full path.'.format(config_path()))
    return config


# ---------------------------------------------------------------------------
# Python and its packages
# ---------------------------------------------------------------------------
def python_program():
    """python.exe of this Python. Inside PowerFactory sys.executable is PowerFactory.exe, which must not be started."""
    if os.path.basename(sys.executable or '').lower().startswith('python'):
        return sys.executable
    return os.path.join(sys.base_prefix, 'python.exe')


def python_version(program):
    """'3.12' of that program, or None when it does not start."""
    code, text = run_program([program, '-I', '-c', "import sys; print('{}.{}'.format(*sys.version_info[:2]))"])
    return None if code else text


def installed_version(name):
    """The installed version of a package, or None. The package is not loaded."""
    try:
        if importlib.util.find_spec(name) is None:
            return None
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return 'version unknown'
    except ValueError:
        return None


def check_python():
    """Report the Python version and python.exe; whether Outage Assessment can run with this version."""
    here = '{}.{}'.format(*sys.version_info[:2])
    good = tuple(sys.version_info[:2]) >= MINIMUM_PYTHON
    say('Python {}: {}'.format(here, 'ok' if good else 'TOO OLD, Outage Assessment needs {}.{} or later. Choose a later '
                               'version in the PowerFactory configuration (Python).'.format(*MINIMUM_PYTHON)))
    program = python_program()
    version = python_version(program)
    if version == here:
        say('Python program: ok ({})'.format(program))
    else:
        say('Python program: {} {}. The n-1 comparison then runs inside PowerFactory, which takes far longer.'.format(
            program, 'is Python ' + version + ', not ' + here if version else 'does not start'))
    return good, version == here


def check_packages():
    """Report the packages; whether the case manager can open."""
    versions = {name: installed_version(name) for name in PACKAGES}
    qt = ['{} {}'.format(name, versions[name]) for name in ('PyQt6', 'PyQt5') if versions[name]]
    say('PyQt6 or PyQt5: {}'.format('installed ({})'.format(', '.join(qt)) if qt else
                                    'MISSING. The case manager cannot open without one of them.'))
    for name, use in (('numpy', "Needed for the n-1 method 'Flow estimate'; also speeds up the HTML report."),
                      ('scipy', "Needed only for the n-1 method 'Flow estimate'.")):
        say('{}: {}'.format(name, 'installed ({})'.format(versions[name]) if versions[name] else
                            'missing. ' + use))
    return bool(qt)


def install_packages(names):
    """Install the named packages that are missing; packages that are there keep their version."""
    missing = [name for name in names if not installed_version(name)]
    if not missing:
        say('Install: nothing to do, {} already installed.'.format(', '.join(names)))
        return
    say('Install: {} with pip. PowerFactory waits until this is finished.'.format(', '.join(missing)))
    # -E: PowerFactory's own Python settings do not reach pip. -P: nor does a file in the current folder.
    code, text = run_program([python_program(), '-E', '-P', '-m', 'pip', 'install', '--no-input',
                              '--disable-pip-version-check', *missing], INSTALL_TIMEOUT_S)
    if code:
        raise SetupError('pip did not install {}: {}'.format(', '.join(missing), text))
    importlib.invalidate_caches()
    unseen = [name for name in missing if not installed_version(name)]
    say('Install: done. Restart PowerFactory before the next run.{}'.format(
        ' Not visible to PowerFactory yet: {}. Run this check again after the restart.'.format(', '.join(unseen))
        if unseen else ''))


# ---------------------------------------------------------------------------
# Code from Azure DevOps
# ---------------------------------------------------------------------------
def address(url):
    """An http address without its sign-in part; Git would store that part in the clone."""
    return without_credentials(url) if url.lower().startswith(('http://', 'https://')) else url


def update_clone(folder, url):
    """Clone the repository, or move an existing clone forward to the state of the server."""
    program = shutil.which('git')
    if not program:
        raise SetupError('Git was not found on this computer. Install Git for Windows or copy the folder by hand.')
    url = address(url)

    def git(*arguments, timeout=60):
        code, text = run_program([program, '-C', folder, *arguments], timeout)
        return text if code == 0 else None, text

    if not os.path.isdir(folder) or not os.listdir(folder):
        if not url:
            raise SetupError('{}: repository_url is needed to clone into {}.'.format(config_path(), folder))
        say('Code: cloning {} into {}. Git may open a window for the sign-in.'.format(url, folder))
        code, text = run_program([program, 'clone', '--', url, folder], GIT_TIMEOUT_S)
        if code:
            raise SetupError('Git could not clone the repository: {}'.format(text))
        say('Code: cloned.')
        return
    prefix, _text = git('rev-parse', '--show-prefix')
    if prefix != '':
        raise SetupError('{} is not a clone of the repository (or lies inside another one). Nothing was changed there; '
                         'choose an empty folder.'.format(folder))
    origin, text = git('remote', 'get-url', 'origin')
    if origin is None:
        raise SetupError('The clone names no server: {}'.format(text))
    if url and address(origin).rstrip('/').lower() != url.rstrip('/').lower():
        raise SetupError('{} is a clone of another repository ({}). Nothing was changed there.'.format(folder, origin))
    changes, text = git('--no-optional-locks', 'status', '--porcelain', '--untracked-files=no')
    if changes is None:
        raise SetupError('Git could not read the state of the clone: {}'.format(text))
    if changes:
        raise SetupError('The clone {} has local changes, so it was not updated and stays as it is:\n{}'.format(folder, changes))
    before, _text = git('rev-parse', 'HEAD')
    say('Code: asking the server for changes. Git may open a window for the sign-in.')
    for arguments in (('fetch', 'origin'), ('merge', '--ff-only', '@{upstream}')):
        done, text = git(*arguments, timeout=GIT_TIMEOUT_S)
        if done is None:
            raise SetupError('git {} failed; the files of the clone are unchanged: {}'.format(arguments[0], text))
    after, _text = git('rev-parse', 'HEAD')
    say('Code: {}'.format('already up to date ({})'.format((after or '')[:7]) if before == after else
                          'updated from {} to {}'.format((before or '')[:7], (after or '')[:7])))


def package_version(program, folder):
    """Version and fingerprint of the package in this folder, as every log of a run shows them, or None."""
    code, text = run_program([program, '-I', '-B', '-X', 'utf8', '-c',
                              'import sys; sys.path.insert(0, sys.argv[1]); '
                              'from outage_assessment.version import VERSION_TEXT; print(VERSION_TEXT)', folder])
    return None if code else text


def check_files(folder):
    """Report the installed files; whether the start script is there."""
    script = os.path.join(folder, START_SCRIPT)
    if not os.path.isfile(script):
        say('Files: MISSING, there is no {}.'.format(script))
        return False
    say('Files: {} in {}'.format(package_version(python_program(), folder) or 'version not readable', folder))
    say('Script file for the ComPython of the report: {}'.format(script))
    return True


def main():
    """Check, then do what the configuration asks for; the exit code of the ComPython."""
    try:
        config = read_config()
    except SetupError as error:
        say('ERROR: {} Nothing was changed.'.format(error))
        return 1
    if not config['install_packages'] and not config['update_code']:
        say('Only checking; {} asks for no change.'.format(config_path()))
    version_good, program_good = check_python()
    good = version_good
    if config['install_packages']:
        try:
            if not (version_good and program_good):
                raise SetupError('Nothing was installed: no python.exe of the version PowerFactory uses.')
            install_packages(config['install_packages'])
        except SetupError as error:
            say('ERROR: {}'.format(error))
            good = False
    good = check_packages() and good
    script = globals().get('__file__')
    folders = [os.path.dirname(os.path.abspath(script))] if script else []
    if config['update_code']:
        try:
            update_clone(config['clone_folder'], config['repository_url'])
        except SetupError as error:
            say('ERROR: {}'.format(error))
            good = False
    if config['clone_folder']:
        folders.append(os.path.join(config['clone_folder'], 'outage-assessment'))
    for folder in dict.fromkeys(os.path.normpath(folder) for folder in folders):
        good = check_files(folder) and good
    say('Result: {}'.format('ready' if good else 'NOT READY, see above'))
    return 0 if good else 1


if __name__ == '__main__':
    code = main()
    if code:
        raise SystemExit(code)
