"""The only ComPython needed to install and run Outage Assessment under the IntReport."""

import importlib
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# Optional local folder containing outage_assessment. An adjacent copy also works.
PACKAGE_FOLDER = r''
# Address of the Azure DevOps repository, for the first installation and the updates. Git uses its existing sign-in; no credentials
# in the address. Set the script file of the ComPython to
# <installation>\source\outage-assessment\start_outage_assessment.py once the code is downloaded: the script then
# updates itself with the code and takes the address the code was downloaded from.
REPOSITORY_URL = '<AZURE-DEVOPS-URL>'
REPOSITORY_REF = 'main'
# The downloaded code (source) and its Python environment (runtime) go here, beside the folders of the HTML reports.
# Empty: where the downloaded code already is when this script runs from it, else Outage-Assessments in the user folder.
INSTALL_FOLDER = r''
# Optional path if PowerFactory's Python has no python.exe beside it.
PYTHON_EXECUTABLE = r''

PACKAGE = 'outage_assessment'
GIT_MISSING = 'Git was not found on this computer. Install Git for Windows with "Git on PATH" and restart PowerFactory'


class InstallationError(Exception):
    """The package cannot be loaded; the text says which file is the reason."""


def in_powerfactory():
    return os.path.basename(sys.executable or '').lower().startswith('powerfactory')


def install_folder(folder):
    """Where the code is or will be installed; `folder` holds this script. Only a download has a shallow clone."""
    if INSTALL_FOLDER:
        return Path(INSTALL_FOLDER).expanduser().absolute()
    if folder and (folder.name, folder.parent.name) == ('outage-assessment', 'source') \
            and (folder.parent / '.git' / 'shallow').is_file():
        return folder.parent.parent
    return Path.home() / 'Outage-Assessments'


def run_program(arguments, step, timeout=60):
    try:
        result = subprocess.run(arguments, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                encoding='utf-8', errors='replace', timeout=timeout,
                                env=dict(os.environ, GIT_TERMINAL_PROMPT='0'),
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except (OSError, subprocess.TimeoutExpired) as error:
        raise InstallationError('{}: {}'.format(step, error)) from None
    if result.returncode:
        detail = (result.stderr.strip() or result.stdout.strip())[-1600:]
        raise InstallationError('{} (exit {}){}'.format(step, result.returncode, ': ' + detail if detail else ''))
    return result.stdout.strip()


def update_clone(clone):
    """Bring the downloaded code to the state of the server. Without the server the installed code starts."""
    if not (clone / '.git').is_dir():
        return
    # The script in the downloaded code holds no address; that folder knows where it came from.
    address = 'origin' if REPOSITORY_URL.startswith('<') else REPOSITORY_URL
    git = shutil.which('git')
    if not git:
        say('[OA] WARNING: {}. No update; the installed code starts.'.format(GIT_MISSING))
        return

    def run(*arguments, seconds=60):
        return run_program([git, '-C', str(clone), *arguments], 'git ' + arguments[0], seconds)

    try:
        run('fetch', '--depth', '1', '--', address, REPOSITORY_REF, seconds=90)
        installed, latest = run('rev-parse', 'HEAD'), run('rev-parse', 'FETCH_HEAD')
        if installed == latest:
            say('[OA] Outage Assessment is up to date ({}).'.format(installed[:7]))
            return
        if run('status', '--porcelain', '--untracked-files=no'):
            say('[OA] WARNING: {} has local changes, so it was not updated.'.format(clone))
            return
        run('checkout', '--quiet', '--detach', latest)
        say('[OA] Updated Outage Assessment from {} to {}.'.format(installed[:7], latest[:7]))
    except InstallationError as error:
        say('[OA] WARNING: No update, the installed code starts. {}'.format(error))


def fetch_package(home):
    """The downloaded code: cloned on the first start, updated on every later one."""
    clone = home / 'source'
    folder = clone / 'outage-assessment'
    if clone.exists():
        update_clone(clone)
        return folder
    if REPOSITORY_URL.startswith('<'):
        raise InstallationError('Write the address of the repository into REPOSITORY_URL at the top of this script')
    git = shutil.which('git')
    if not git:
        raise InstallationError('{}. Without it the code cannot be downloaded'.format(GIT_MISSING))
    say('[OA] Downloading Outage Assessment to {}.'.format(clone))
    home.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='download-', dir=home) as staging:
        incoming = Path(staging) / 'source'
        run_program([git, 'clone', '--depth', '1', '--single-branch', '--branch', REPOSITORY_REF,
                     '--', REPOSITORY_URL, str(incoming)],
                    'Could not download {}. Check network and Git access to the repository'.format(REPOSITORY_URL), 600)
        package = incoming / 'outage-assessment' / PACKAGE
        if not (package / '__init__.py').is_file() or not (package / 'app' / 'main.py').is_file():
            raise InstallationError('The downloaded repository does not contain outage-assessment/{}'.format(PACKAGE))
        try:
            incoming.rename(clone)
        except OSError:
            # Another launcher may have published its complete copy while Git was running.
            if not (folder / PACKAGE / '__init__.py').is_file():
                raise
    return folder


def prepare_source(folder, home):
    if sys.version_info < (3, 11):
        raise InstallationError('Outage Assessment requires Python 3.11 or later. Select it in PowerFactory.')
    folder = folder or fetch_package(home)
    if not (folder / PACKAGE / '__init__.py').is_file():
        raise InstallationError('Missing {}. Check the package folder or rename the incomplete source folder '
                                'before downloading it again'.format(folder / PACKAGE / '__init__.py'))
    return folder


def discard_modules():
    """Forget the package of the previous run: PowerFactory keeps its Python, and with it every loaded module."""
    window = sys.modules.get(PACKAGE + '.gui.qt')
    application = getattr(window, '_QT_APPLICATION', None)
    if application is not None:
        # Qt ends when its application object is deleted, so that object must outlive the module that holds it.
        sys.outage_assessment_qt_application = application
    for name in [name for name in sys.modules if name.split('.')[0] == PACKAGE]:
        del sys.modules[name]
    importlib.invalidate_caches()


def check_complete(root):
    """No file holds null bytes, as an interrupted copy leaves them; Python's own message would not name the file."""
    for folder, folders, names in os.walk(root):
        folders[:] = [name for name in folders if name != '__pycache__']
        for name in names:
            if name.endswith('.py'):
                path = os.path.join(folder, name)
                with open(path, 'rb') as stream:
                    content = stream.read()
                if b'\0' in content:
                    raise InstallationError('The file {} is incomplete or damaged.'.format(path))


def import_problem(error):
    """What is wrong with the files, in one sentence."""
    if isinstance(error, SyntaxError):
        return 'The file {}, line {}, is incomplete or damaged ({}).'.format(error.filename, error.lineno, error.msg)
    name = getattr(error, 'name', None) or ''
    if isinstance(error, ImportError) and name.split('.')[0] == PACKAGE:
        wanted = re.search(r"cannot import name '(\w+)'", str(error))
        if wanted and error.path and os.path.basename(error.path) != '__init__.py':
            return "The file {} has no '{}': the files are from different versions.".format(error.path, wanted.group(1))
        parts = (name + '.' + wanted.group(1) if wanted else name).split('.')
        missing = os.path.join(*parts)
        return 'Missing: {}.py{}'.format(missing, '' if len(parts) > 2 else ' or the folder {}'.format(missing))
    return '{}: {}'.format(type(error).__name__, error)


def load(folder):
    """The entry module of the package in this folder, whatever else is called outage_assessment on the search path."""
    root = os.path.join(folder, PACKAGE)
    first = os.path.join(root, '__init__.py')
    if not os.path.isfile(first):
        raise InstallationError('Missing: {}'.format(first))
    discard_modules()
    try:
        check_complete(root)
        spec = importlib.util.spec_from_file_location(PACKAGE, first, submodule_search_locations=[root])
        package = importlib.util.module_from_spec(spec)
        sys.modules[PACKAGE] = package
        spec.loader.exec_module(package)
        # The entry module imports every other module, so a missing file shows here and not in the middle of a run.
        entry = importlib.import_module(PACKAGE + '.app.main')
        for name in ('main', 'exit_code'):
            if not hasattr(entry, name):
                raise InstallationError("The file {} is incomplete: '{}' is missing.".format(entry.__file__, name))
    except InstallationError:
        raise
    except Exception as error:
        raise InstallationError(import_problem(error)) from None
    for name, module in list(sys.modules.items()):
        # Python also loads a folder without its __init__.py.
        if name.startswith(PACKAGE + '.') and getattr(module, '__file__', None) is None:
            raise InstallationError('Missing: {}'.format(os.path.join(*name.split('.'), '__init__.py')))
    return entry


def say(text):
    """One message in the output window of PowerFactory."""
    text = re.sub(r"(://)[^\s'\"]*@", r'\1', text)
    try:
        import powerfactory
        powerfactory.GetApplication().PrintPlain(text)
    except Exception:
        print(text, flush=True)


def start():
    """Run Outage Assessment; the exit code of the ComPython."""
    script = globals().get('__file__')
    folder = Path(script).absolute().parent if script else None
    if PACKAGE_FOLDER:
        folder = Path(PACKAGE_FOLDER).absolute()
    managed = in_powerfactory()
    home = install_folder(folder) if managed else None
    # Run from the downloaded code itself, the script updates that code like a copy elsewhere does.
    own = managed and folder == home / 'source' / 'outage-assessment'
    download = managed and not PACKAGE_FOLDER and (folder is None or own or not (folder / PACKAGE).is_dir())
    if download:
        folder = None
    if not managed and folder is None:
        say('[OA] ERROR: Run this script from PowerFactory, or set PACKAGE_FOLDER to a local copy of Outage Assessment.')
        return 1
    try:
        if managed:
            folder = prepare_source(folder, home)
    except (InstallationError, OSError) as error:
        say('[OA] ERROR: Setup failed. {}. No calculation was started.'.format(error))
        return 1
    try:
        entry = load(folder)
    except InstallationError as error:
        remedy = ('Rename the cached source folder {} and {} to download a fresh copy.'.format(
                      folder.parent, 'run a copy of the start script once' if own else 'start again')
                  if download else 'Copy the complete folder {} there again, replacing the old one.'.format(PACKAGE))
        say('[OA] ERROR: Outage Assessment cannot start from {}.\n     {}\n     {} No calculation was started.'.format(
            folder, error, remedy))
        return 1
    if not managed:
        return entry.exit_code(entry.main())
    try:
        environment = importlib.import_module(PACKAGE + '.runtime.environment')
    except ImportError as error:
        say('[OA] ERROR: The installed code does not provide background setup ({}). '
            'Update the source to match this starter. No calculation was started.'.format(error))
        return 1
    with environment.active_runtime(home, PYTHON_EXECUTABLE, say):
        return entry.exit_code(entry.main())


if __name__ == '__main__':
    code = start()
    if code:
        # Ends the ComPython with an error code: nothing was published, so the report must not be generated.
        raise SystemExit(code)
