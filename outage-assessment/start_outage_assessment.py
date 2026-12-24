"""Starts Outage Assessment in PowerFactory.

Enter this file as the script file of the ComPython below the IntReport. It loads the package outage_assessment that
lies in the same folder. If the text of this file is pasted into the ComPython instead, write that folder into
PACKAGE_FOLDER.
"""

import importlib
import importlib.util
import os
import re
import sys

# The folder that contains the folder outage_assessment; empty: the folder of this file.
PACKAGE_FOLDER = r''

PACKAGE = 'outage_assessment'


class InstallationError(Exception):
    """The package cannot be loaded; the text says which file is the reason."""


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
    try:
        import powerfactory
        powerfactory.GetApplication().PrintPlain(text)
    except Exception:
        print(text, flush=True)


def start():
    """Run Outage Assessment; the exit code of the ComPython."""
    script = globals().get('__file__')
    folder = PACKAGE_FOLDER or (os.path.dirname(os.path.abspath(script)) if script else '')
    if not folder:
        say('[OA] ERROR: PowerFactory does not tell this script its folder. Write the folder that contains the folder '
            "{0} into PACKAGE_FOLDER at the top of this script, for example PACKAGE_FOLDER = r'C:\\Tools\\outage-assessment'. "
            'Nothing was calculated or changed.'.format(PACKAGE))
        return 1
    try:
        entry = load(folder)
    except InstallationError as error:
        say('[OA] ERROR: Outage Assessment cannot start, its files in {} are incomplete.\n     {}\n     Copy the complete '
            'folder {} there again, replacing the old one. Nothing was calculated or changed.'.format(folder, error, PACKAGE))
        return 1
    return entry.exit_code(entry.main())


if __name__ == '__main__':
    code = start()
    if code:
        # Ends the ComPython with an error code: nothing was published, so the report must not be generated.
        raise SystemExit(code)
