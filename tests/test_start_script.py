"""The start script of the ComPython: every start loads the package from its own folder, and says what is missing."""

from __future__ import annotations

import os
import runpy
import shutil
import subprocess
import sys
import types
import zipfile
from pathlib import Path

import pytest

from outage_assessment.runtime import environment
DELIVERED = Path(__file__).resolve().parents[1] / "outage-assessment"
START = DELIVERED / "start_outage_assessment.py"
PACKAGE = "outage_assessment"

# A package as small as possible: it says which version runs and what the exit code is.
MAIN = '''from ..core import figures
from ..core.figures import VERSION
def main():
    import powerfactory
    powerfactory.seen.append((VERSION, __file__))
    return figures.PUBLISHED
def exit_code(published):
    return 0 if published else 1
'''


def write_package(parent, version="first", published=True):
    for name, text in (("__init__.py", ""), ("app/__init__.py", ""), ("app/main.py", MAIN), ("core/__init__.py", ""),
                       ("core/figures.py", "VERSION = {!r}\nPUBLISHED = {!r}\n".format(version, published))):
        path = parent / PACKAGE / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return parent


@pytest.fixture(autouse=True)
def interpreter(monkeypatch):
    """Starts without the package; afterwards its modules, the search path and what the start script keeps are as before."""
    kept = {name: module for name, module in sys.modules.items() if name.split(".")[0] == PACKAGE}
    for name in kept:
        del sys.modules[name]
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    monkeypatch.setattr(sys, "outage_assessment_qt_application", None, raising=False)
    yield
    for name in [name for name in sys.modules if name.split(".")[0] == PACKAGE]:
        del sys.modules[name]
    sys.modules.update(kept)


@pytest.fixture
def powerfactory(monkeypatch):
    """PowerFactory's module with an application that collects the lines of the output window."""
    lines = []
    module = types.SimpleNamespace(seen=[], lines=lines,
                                   GetApplication=lambda: types.SimpleNamespace(PrintPlain=lines.append))
    monkeypatch.setitem(sys.modules, "powerfactory", module)
    return module


@pytest.fixture
def installed(tmp_path):
    folder = tmp_path / "installed"
    write_package(folder)
    shutil.copy(START, folder)
    return folder


def start(folder):
    """The exit code of the start script in this folder, run as PowerFactory runs a script file."""
    try:
        runpy.run_path(str(folder / START.name), run_name="__main__")
    except SystemExit as stopped:
        return stopped.code
    return 0


def test_the_package_runs_and_the_exit_code_is_the_one_of_the_run(installed, powerfactory):
    assert start(installed) == 0
    write_package(installed, "unpublished", published=False)
    assert start(installed) == 1
    assert [version for version, _ in powerfactory.seen] == ["first", "unpublished"]
    assert powerfactory.lines == [], "the start script itself says nothing when all is well"


def test_loading_the_file_without_running_it_starts_nothing(installed, powerfactory):
    runpy.run_path(str(installed / START.name), run_name="start")
    assert powerfactory.seen == []


def test_the_second_start_runs_the_changed_files(installed, powerfactory):
    start(installed)
    stale = sys.modules[PACKAGE + ".core.figures"]
    write_package(installed, "a later version")
    start(installed)
    assert [version for version, _ in powerfactory.seen] == ["first", "a later version"]
    assert sys.modules[PACKAGE + ".core.figures"] is not stale


def test_a_file_added_between_two_starts_is_found(installed, powerfactory):
    figures = installed / PACKAGE / "core" / "figures.py"
    text = figures.read_text(encoding="utf-8")
    figures.unlink()
    assert start(installed) == 1
    figures.write_text(text, encoding="utf-8")
    assert start(installed) == 0


def test_another_package_of_the_same_name_on_the_path_or_loaded_does_not_win(installed, powerfactory, tmp_path):
    other = write_package(tmp_path / "other", "another copy")
    sys.path.insert(0, str(other))
    before = list(sys.path)
    __import__(PACKAGE + ".app.main")
    assert sys.modules[PACKAGE].__file__.startswith(str(other))

    assert start(installed) == 0
    version, path = powerfactory.seen[-1]
    assert version == "first" and Path(path).is_relative_to(installed)
    assert sys.path == before, "the search path belongs to every script in PowerFactory"


def test_the_qt_application_outlives_the_modules_that_held_it(installed, powerfactory):
    import gc
    import weakref

    class Application:
        pass

    start(installed)
    window_module = types.ModuleType(PACKAGE + ".gui.qt")
    window_module._QT_APPLICATION = Application()
    sys.modules[PACKAGE + ".gui.qt"] = window_module
    alive = weakref.ref(window_module._QT_APPLICATION)
    del window_module
    for _ in range(2):
        start(installed)
        gc.collect()
        assert PACKAGE + ".gui.qt" not in sys.modules
        assert alive() is not None, "Qt ends with its application object"


@pytest.mark.parametrize("missing, named", [
    (PACKAGE, "outage_assessment"),
    (PACKAGE + "/__init__.py", "__init__.py"),
    (PACKAGE + "/app/main.py", "app/main.py"),
    (PACKAGE + "/core/figures.py", "core/figures.py"),
    (PACKAGE + "/core/__init__.py", "core/__init__.py"),
    (PACKAGE + "/core", "core"),
])
def test_a_missing_file_is_named_with_what_to_do(installed, powerfactory, missing, named):
    path = installed / missing
    shutil.rmtree(path) if path.is_dir() else path.unlink()

    assert start(installed) == 1
    text = "\n".join(powerfactory.lines).replace("\\", "/")
    assert named in text and str(installed) in text.replace("//", "/")
    assert "Copy the complete folder" in text and "Traceback" not in text
    assert powerfactory.seen == [], "nothing ran"


@pytest.mark.parametrize("name, text, said", [
    ("core/figures.py", "PUBLISHED = True\n", "different versions"),
    ("core/figures.py", "VERSION = (\n", "figures.py"),
    ("app/main.py", MAIN.split("def exit_code")[0], "exit_code"),
])
def test_an_incomplete_or_older_file_is_reported(installed, powerfactory, name, text, said):
    (installed / PACKAGE / name).write_text(text, encoding="utf-8")
    assert start(installed) == 1
    assert said in "\n".join(powerfactory.lines) and "Traceback" not in "\n".join(powerfactory.lines)
    assert powerfactory.seen == []


@pytest.mark.parametrize("name", ["app/main.py", "core/figures.py", "core/__init__.py"])
def test_a_file_with_null_bytes_stops_the_start_and_is_named(installed, powerfactory, name):
    path = installed / PACKAGE / name
    path.write_bytes(path.read_bytes() + b"\0\0\0\0")
    assert start(installed) == 1
    text = "\n".join(powerfactory.lines).replace("\\", "/")
    assert name in text and "None" not in text and "Copy the complete folder" in text
    assert powerfactory.seen == []


def test_windows_line_ends_are_no_damage(installed, powerfactory):
    for path in (installed / PACKAGE).rglob("*.py"):
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    assert start(installed) == 0


def pasted(folder=""):
    """The text of the script, run without a file as after pasting it into the ComPython."""
    text = START.read_text(encoding="utf-8")
    assert text.count("PACKAGE_FOLDER = r''") == 1
    space = {"__name__": "__main__"}
    try:
        exec(compile(text.replace("PACKAGE_FOLDER = r''", "PACKAGE_FOLDER = r'{}'".format(folder)), "<script>", "exec"), space)
    except SystemExit as stopped:
        return stopped.code
    return 0


def test_a_pasted_script_uses_the_folder_written_at_its_top(installed, powerfactory):
    assert pasted(installed) == 0
    assert len(powerfactory.seen) == 1


def test_a_pasted_script_without_a_folder_says_where_to_write_it(powerfactory):
    assert pasted() == 1
    assert "PACKAGE_FOLDER" in "\n".join(powerfactory.lines)


def write_test_wheel(folder, name, files):
    version = environment.VERSIONS[name]
    metadata = "{}-{}.dist-info/".format(name, version)
    contents = dict(files)
    contents[metadata + "WHEEL"] = "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    contents[metadata + "METADATA"] = "Metadata-Version: 2.1\nName: {}\nVersion: {}\n".format(name, version)
    contents[metadata + "RECORD"] = "".join(path + ",,\n" for path in [*contents, metadata + "RECORD"])
    with zipfile.ZipFile(folder / "{}-{}-py3-none-any.whl".format(name, version), "w") as archive:
        for path, content in contents.items():
            archive.writestr(path, content)


def test_one_script_installs_in_parallel_and_reuses_the_code_and_environment(powerfactory, tmp_path, monkeypatch):
    git = shutil.which("git")
    if not git:
        pytest.skip("Git is needed to exercise a first installation")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    wheels = tmp_path / "wheels"
    wheels.mkdir()
    release = tmp_path / "release-numerical-setup"
    monkeypatch.setenv("PIP_NO_INDEX", "1")
    monkeypatch.setenv("PIP_FIND_LINKS", str(wheels))
    monkeypatch.setenv("PIP_CONFIG_FILE", os.devnull)
    write_test_wheel(wheels, "PyQt6", {"PyQt6/__init__.py": "", "PyQt6/QtWidgets.py": ""})
    write_test_wheel(wheels, "numpy", {"numpy/__init__.py": """import time
from pathlib import Path
release = Path({!r})
deadline = time.monotonic() + 30
while not release.exists() and time.monotonic() < deadline:
    time.sleep(0.05)
assert release.exists()
""".format(str(release))})
    write_test_wheel(wheels, "scipy", {"scipy/__init__.py": "", "scipy/sparse.py": ""})
    upstream = tmp_path / "upstream"
    package = write_package(upstream / "outage-assessment") / PACKAGE
    (package / "runtime").mkdir()
    (package / "runtime" / "__init__.py").touch()
    shutil.copy(DELIVERED / PACKAGE / "runtime" / "environment.py", package / "runtime")
    (package / "config.py").write_text("EXTERNAL_PROCESSES = True\n", encoding="utf-8")
    main = package / "app" / "main.py"
    main.write_text(MAIN.replace("    return figures", """    from pathlib import Path
    from ..runtime import environment
    release = Path({!r})
    environment.wait_for_qt()
    with environment.site_packages(qt_only=True):
        assert Path(environment.worker_program()).is_file()
    if not release.exists():
        assert not environment._ACTIVE.ready(), "the case manager may open while NumPy and SciPy are still installing"
        release.touch()
    environment._ACTIVE.wait()
    assert Path(environment.worker_program()).is_relative_to(environment._ACTIVE.folder)
    return figures""".format(str(release))), encoding="utf-8")
    for args in (["init", "-b", "main"], ["add", "outage-assessment"],
                 ["-c", "user.name=OA Test", "-c", "user.email=oa@example.invalid",
                  "-c", "commit.gpgsign=false", "commit", "-m", "Test package"]):
        subprocess.run([git, *args], cwd=upstream, check=True, capture_output=True)

    starter = {"__name__": "installed_starter"}
    exec(compile(START.read_text(encoding="utf-8"), str(START), "exec"), starter)
    starter.update(in_powerfactory=lambda: True, REPOSITORY_URL=upstream.as_uri(), PYTHON_EXECUTABLE=sys.executable,
                   INSTALL_FOLDER=str(tmp_path / "install"))
    home = tmp_path / "install"
    path_before = list(sys.path)
    assert starter["start"]() == 0
    logs = list((home / "runtime").glob("setup-*.log"))
    assert len(logs) == 1
    assert starter["start"]() == 0
    assert list((home / "runtime").glob("setup-*.log")) == logs
    assert sys.path == path_before
    assert len(powerfactory.seen) == 2
    assert all(Path(path).is_relative_to(home / "source") for _, path in powerfactory.seen)


def test_a_first_installation_without_an_address_says_where_to_write_it(powerfactory, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    starter = {"__name__": "installed_starter"}
    exec(compile(START.read_text(encoding="utf-8"), str(START), "exec"), starter)
    starter.update(in_powerfactory=lambda: True, INSTALL_FOLDER=str(tmp_path / "install"))
    assert starter["start"]() == 1
    assert "REPOSITORY_URL" in "\n".join(powerfactory.lines)
    assert not (tmp_path / "install" / "source").exists()


def test_the_downloaded_code_follows_the_server_and_starts_without_it(powerfactory, tmp_path):
    git = shutil.which("git")
    if not git:
        pytest.skip("Git is needed to exercise an update")
    upstream = tmp_path / "upstream"
    upstream.mkdir()
    marker = upstream / "outage-assessment" / PACKAGE / "marker.py"
    marker.parent.mkdir(parents=True)
    (marker.parent / "__init__.py").touch()
    (marker.parent / "app").mkdir()
    (marker.parent / "app" / "main.py").touch()

    def publish(text):
        marker.write_text(text, encoding="utf-8")
        for args in (["add", "-A"], ["-c", "user.name=OA Test", "-c", "user.email=oa@example.invalid",
                                     "-c", "commit.gpgsign=false", "commit", "-m", text]):
            subprocess.run([git, *args], cwd=upstream, check=True, capture_output=True)

    subprocess.run([git, "init", "-b", "main"], cwd=upstream, check=True, capture_output=True)
    publish("first")
    starter = {"__name__": "installed_starter"}
    exec(compile(START.read_text(encoding="utf-8"), str(START), "exec"), starter)
    starter.update(REPOSITORY_URL=upstream.as_uri())
    home = tmp_path / "home"
    home.mkdir()
    installed = starter["fetch_package"](home) / PACKAGE / "marker.py"
    assert installed.read_text(encoding="utf-8") == "first"

    starter["fetch_package"](home)
    assert "up to date" in powerfactory.lines[-1]

    publish("second")
    starter["fetch_package"](home)
    assert installed.read_text(encoding="utf-8") == "second"

    installed.write_text("changed here", encoding="utf-8")
    publish("third")
    starter["fetch_package"](home)
    assert installed.read_text(encoding="utf-8") == "changed here"
    assert "local changes" in powerfactory.lines[-1]

    starter.update(REPOSITORY_URL=(tmp_path / "gone").as_uri())
    starter["fetch_package"](home)
    assert installed.read_text(encoding="utf-8") == "changed here"
    assert "No update" in powerfactory.lines[-1]


def test_without_git_the_first_installation_and_the_update_both_say_so(powerfactory, tmp_path, monkeypatch):
    starter = {"__name__": "installed_starter"}
    exec(compile(START.read_text(encoding="utf-8"), str(START), "exec"), starter)
    starter.update(REPOSITORY_URL="https://example.invalid/repository", in_powerfactory=lambda: True,
                   INSTALL_FOLDER=str(tmp_path / "install"))
    monkeypatch.setattr(shutil, "which", lambda _name: None)

    assert starter["start"]() == 1
    assert "Git was not found" in powerfactory.lines[-1] and "No calculation was started" in powerfactory.lines[-1]

    (tmp_path / "home" / "source" / ".git").mkdir(parents=True)
    starter["fetch_package"](tmp_path / "home")
    assert "Git was not found" in powerfactory.lines[-1] and "installed code starts" in powerfactory.lines[-1]


@pytest.mark.parametrize("found, waits", [(True, 0), (False, 1)])
def test_the_flow_estimate_waits_only_without_own_numpy_and_scipy(monkeypatch, found, waits):
    waited = []
    runtime = types.SimpleNamespace(ready=lambda: False, wait=lambda: waited.append(True))
    monkeypatch.setattr(environment, "_ACTIVE", runtime)
    monkeypatch.setattr(environment.importlib.util, "find_spec", lambda name: object() if found else None)
    for name in ("numpy", "scipy", "scipy.sparse"):
        monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    sys.modules["scipy"].sparse = sys.modules["scipy.sparse"]
    environment.wait_for_numerical_packages()
    assert len(waited) == waits


def test_without_powerfactory_the_message_is_printed(installed, monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "powerfactory", None)
    shutil.rmtree(installed / PACKAGE)
    assert start(installed) == 1
    assert "Copy the complete folder" in capsys.readouterr().out


def test_an_error_during_the_run_is_not_taken_for_a_missing_file(installed, powerfactory):
    main = installed / PACKAGE / "app" / "main.py"
    main.write_text(MAIN.replace("    return figures", "    raise KeyError('during the run')\n    return figures"), encoding="utf-8")
    with pytest.raises(KeyError, match="during the run"):
        start(installed)
    assert powerfactory.lines == []


def test_the_probe_reports_the_second_run_and_no_names_of_the_project(powerfactory, monkeypatch, tmp_path, capsys):
    path = DELIVERED.parent / "powerfactory_tests" / "probe_package_start.py"
    if not path.exists():
        pytest.skip("development tool not in this checkout")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    script = types.SimpleNamespace(GetAvailableAttributes=lambda: ["loc_name", "file"],
                                   GetAttribute={"loc_name": "SECRET", "file": "C:/SECRET/start.py"}.get)
    application = types.SimpleNamespace(PrintPlain=powerfactory.lines.append, GetCurrentScript=lambda: script)
    powerfactory.GetApplication = lambda: application
    text = path.read_text(encoding="utf-8").replace("CHECK_QT = True", "CHECK_QT = False")
    space = {"__name__": "__main__", "__file__": str(path)}
    try:
        for _ in range(2):
            exec(compile(text, str(path), "exec"), dict(space))
    finally:
        sys.modules.pop("outage_assessment_start_probe", None)
    output = "\n".join(powerfactory.lines)
    assert "no earlier run found" in output and "KEPT, this is run 2" in output
    assert "RESULT second process: OK" in output and "FAILED" not in output
    assert "file (no existing file)" in output and "SECRET" not in output
    assert str(tmp_path) not in output, "the user folder is shown as ~"


RUNS = '''
import runpy, sys, types
from pathlib import Path
import test_outage_assessment_report as report

folder = Path(sys.argv[1])
for number in (1, 2):
    app = report.App((report.PlannedOutage("FS1"),))
    sys.modules["powerfactory"] = types.SimpleNamespace(GetApplication=lambda: app)
    try:
        runpy.run_path(str(folder / "start_outage_assessment.py"), run_name="__main__")
        code = 0
    except SystemExit as stopped:
        code = stopped.code
    log = "\\n".join(app.messages)
    print("RUN", number, code, len(app.report.tables), "Report published successfully" in log, log.count("[OA second]"),
          Path(sys.modules["outage_assessment"].__file__).parent.parent == folder)
    if code:
        print(log[-3000:])
    version = folder / "outage_assessment" / "version.py"
    text = version.read_text(encoding="utf-8")
    version.write_text(text.replace("PUBLISHER_VERSION = '", "PUBLISHER_VERSION = 'second'  # '", 1), encoding="utf-8")
'''


def test_two_complete_runs_in_one_interpreter_the_second_with_changed_files(tmp_path):
    folder = tmp_path / "installed"
    shutil.copytree(DELIVERED / PACKAGE, folder / PACKAGE, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(START, folder)
    config = folder / PACKAGE / "config.py"
    text = config.read_text(encoding="utf-8")
    assert text.count("\nCASE_SOURCE = 'gui'") == 1
    config.write_text(text.replace("\nCASE_SOURCE = 'gui'", "\nCASE_SOURCE = 'per_outage'"), encoding="utf-8")
    tests = Path(__file__).parent
    program = "import sys\nsys.path[:0] = {!r}\n".format([str(tests), str(tests.parent), str(DELIVERED)]) + RUNS
    done = subprocess.run([sys.executable, "-B", "-c", program, str(folder)], capture_output=True, text=True, encoding="utf-8",
                          timeout=50, env=dict(os.environ, HOME=str(tmp_path), USERPROFILE=str(tmp_path),
                                               PYTHONIOENCODING="utf-8"))
    assert done.returncode == 0, done.stderr[-3000:]
    runs = [line.split() for line in done.stdout.splitlines() if line.startswith("RUN")]
    assert len(runs) == 2, done.stdout
    for run, second in zip(runs, (False, True)):
        assert run[2] == "0" and int(run[3]) > 10 and run[4] == "True" and run[6] == "True", done.stdout
        assert (int(run[5]) > 10) is second, "every log line names the version of the files that ran"


def test_the_script_in_the_downloaded_code_updates_that_code(powerfactory, tmp_path):
    """The ComPython points at the script inside the clone, which holds no address of the repository."""
    git = shutil.which("git")
    if not git:
        pytest.skip("Git is needed to exercise an update")
    upstream = tmp_path / "upstream"
    package = upstream / "outage-assessment" / PACKAGE
    (package / "app").mkdir(parents=True)
    (package / "__init__.py").touch()
    (package / "app" / "main.py").touch()
    shutil.copy(START, upstream / "outage-assessment" / START.name)

    def publish(text):
        (package / "marker.py").write_text(text, encoding="utf-8")
        for args in (["add", "-A"], ["-c", "user.name=OA Test", "-c", "user.email=oa@example.invalid",
                                     "-c", "commit.gpgsign=false", "commit", "-m", text]):
            subprocess.run([git, *args], cwd=upstream, check=True, capture_output=True)

    subprocess.run([git, "init", "-b", "main"], cwd=upstream, check=True, capture_output=True)
    publish("first")
    home = tmp_path / "install"
    home.mkdir()
    subprocess.run([git, "clone", "--depth", "1", "--branch", "main", upstream.as_uri(), str(home / "source")],
                   check=True, capture_output=True)
    publish("second")
    script = home / "source" / "outage-assessment" / START.name
    starter = {"__name__": "installed_starter", "__file__": str(script)}
    exec(compile(script.read_text(encoding="utf-8"), str(script), "exec"), starter)

    def stop_after_the_update(_folder):
        raise starter["InstallationError"]("enough for this test")
    starter.update(in_powerfactory=lambda: True, INSTALL_FOLDER=str(home), load=stop_after_the_update)

    assert starter["start"]() == 1
    assert (script.parent / PACKAGE / "marker.py").read_text(encoding="utf-8") == "second"
    assert any("Updated Outage Assessment" in line for line in powerfactory.lines)
    assert "run a copy of the start script once" in powerfactory.lines[-1]
