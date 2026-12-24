"""The setup script: it only checks unless the configuration asks for more, never discards local changes in a clone and
never shows credentials. No package is installed and no repository is reached here; both programs are stand-ins."""

from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

import pytest

DELIVERED = Path(__file__).resolve().parents[1] / "outage-assessment"
SPEC = importlib.util.spec_from_file_location("setup_outage_assessment", DELIVERED / "setup_outage_assessment.py")
setup = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(setup)

URL = "https://dev.azure.com/organisation/project/_git/repository"
SECRET = "user:t0ken-Secret"


@pytest.fixture(autouse=True)
def home(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setattr(setup, "CONFIG_FILE", "")
    return tmp_path


@pytest.fixture
def lines(monkeypatch):
    found = []
    monkeypatch.setitem(sys.modules, "powerfactory", types.SimpleNamespace(
        GetApplication=lambda: types.SimpleNamespace(PrintPlain=found.append)))
    return found


@pytest.fixture
def installed(monkeypatch):
    """The packages of the stand-in Python; pip adds what it is asked for."""
    found = {"PyQt6": "6.9", "numpy": "2.1", "scipy": "1.15"}
    monkeypatch.setattr(setup, "installed_version", found.get)
    return found


class Programs:
    """Answers instead of python.exe and git, and remembers every call."""

    def __init__(self, installed):
        self.calls, self.installed = [], installed
        self.local_changes, self.origin, self.prefix, self.failing = "", URL, "", {}
        self.commits = ["1111111aaaa", "2222222bbbb"]

    def __call__(self, arguments, timeout=None):
        arguments = [str(item) for item in arguments]
        self.calls.append(arguments)
        for word, answer in self.failing.items():
            if word in arguments:
                return 1, answer
        if "pip" in arguments:
            self.installed.update({name: "new" for name in arguments if name in setup.PACKAGES})
            return 0, "Successfully installed"
        if "clone" in arguments:
            Path(arguments[-1]).mkdir(parents=True)
            return 0, ""
        if "status" in arguments:
            return 0, self.local_changes
        if "get-url" in arguments:
            return 0, self.origin
        if "--show-prefix" in arguments:
            return 0, self.prefix
        if "HEAD" in arguments:
            return 0, self.commits.pop(0)
        if arguments[0] == "git" or "git" in Path(arguments[0]).name:
            return 0, ""
        return 0, "{}.{}".format(*sys.version_info[:2])

    def git(self):
        return [call for call in self.calls if "git" in Path(call[0]).name]


@pytest.fixture
def programs(monkeypatch, installed):
    found = Programs(installed)
    monkeypatch.setattr(setup, "run_program", found)
    monkeypatch.setattr(setup.shutil, "which", lambda name: name)
    return found


def configure(home, **values):
    folder = home / "OutageAssessment"
    folder.mkdir(exist_ok=True)
    (folder / "setup.ini").write_text("[setup]\n" + "".join("{} = {}\n".format(*item) for item in values.items()),
                                      encoding="utf-8")


def test_without_a_configuration_it_only_checks(home, lines, installed, programs):
    installed.clear()
    assert setup.main() == 1
    text = "\n".join(lines)
    assert "PyQt6 or PyQt5: MISSING" in text and "case manager" in text
    assert "numpy: missing" in text and "scipy: missing" in text and "Flow estimate" in text
    assert not programs.git() and not [call for call in programs.calls if "pip" in call]
    assert not list(home.iterdir()), "a check writes nothing"


def test_only_a_missing_window_library_or_python_version_is_an_error(monkeypatch, lines, installed, programs):
    installed.pop("numpy"), installed.pop("scipy")
    assert setup.main() == 0
    installed["PyQt5"] = installed.pop("PyQt6")
    assert setup.main() == 0
    monkeypatch.setattr(setup.sys, "version_info", (3, 9, 1, "final", 0))
    assert setup.main() == 1
    assert "3.11" in "\n".join(lines)


def test_the_template_changes_nothing(home, lines, programs, installed):
    installed.clear()
    folder = home / "OutageAssessment"
    folder.mkdir()
    template = (DELIVERED / "setup_outage_assessment.ini").read_text(encoding="utf-8")
    (folder / "setup.ini").write_text(template, encoding="utf-8")
    config = setup.read_config()
    assert config == {"install_packages": [], "update_code": False, "clone_folder": "", "repository_url": ""}
    setup.main()
    assert not programs.git() and not [call for call in programs.calls if "pip" in call]


def test_it_installs_only_what_is_named_and_missing(home, lines, installed, programs):
    installed.pop("scipy")
    installed.pop("PyQt6")
    configure(home, install_packages="PyQt6, numpy")
    assert setup.main() == 0
    pip, = [call for call in programs.calls if "pip" in call]
    assert "PyQt6" in pip and "numpy" not in pip and "scipy" not in pip and "--upgrade" not in pip
    assert pip[0] == setup.python_program()


def test_nothing_is_installed_with_a_python_of_another_version(home, lines, installed, programs, monkeypatch):
    installed.clear()
    configure(home, install_packages="PyQt6")
    monkeypatch.setattr(setup, "python_version", lambda program: "3.8")
    assert setup.main() == 1
    assert not [call for call in programs.calls if "pip" in call]


def test_a_failed_installation_is_reported(home, lines, installed, programs):
    installed.pop("scipy")
    programs.failing["pip"] = "ERROR: no index at https://{}@packages.example/simple".format(SECRET)
    configure(home, install_packages="scipy")
    assert setup.main() == 1
    text = "\n".join(lines)
    assert "no index at https://packages.example/simple" in text and "t0ken" not in text


@pytest.mark.parametrize("values", [
    {"install_packages": "--index-url=http://elsewhere"}, {"install_packages": "pandas"}, {"update_code": "perhaps"},
    {"install": "PyQt6"}, {"update_code": "yes"}, {"repository_url": "https://user:t0k'en@host/x"},
    {"repository_url": 'https://user:t0k"en@host/x'}, {"repository_url": "https://user:t0k en@host/x"},
])
def test_an_unclear_configuration_changes_nothing(home, lines, installed, programs, values):
    installed.clear()
    configure(home, **values)
    assert setup.main() == 1
    assert not programs.git() and not [call for call in programs.calls if "pip" in call]
    assert "setup.ini" in "\n".join(lines) and "t0k" not in "\n".join(lines)


def test_inside_powerfactory_the_program_is_the_python_beside_its_libraries(monkeypatch):
    assert setup.python_program() == sys.executable
    monkeypatch.setattr(setup.sys, "executable", r"C:/Program Files/DIgSILENT/PowerFactory 2026 SP3/PowerFactory.exe")
    monkeypatch.setattr(setup.sys, "base_prefix", "C:/Python312")
    assert setup.python_program().replace("\\", "/") == "C:/Python312/python.exe"
    monkeypatch.setattr(setup.sys, "executable", None)
    assert setup.python_program().replace("\\", "/") == "C:/Python312/python.exe"


def test_the_first_time_the_repository_is_cloned_without_the_sign_in_part(home, lines, programs):
    clone = home / "clone"
    configure(home, update_code="yes", clone_folder=clone, repository_url=URL.replace("https://", "https://" + SECRET + "@"))
    assert setup.main() == 1, "the stand-in clone holds no start script"
    call, = programs.git()
    assert call[1:] == ["clone", "--", URL, str(clone)]
    text = "\n".join(lines)
    assert "t0ken" not in text and "user:" not in text


def existing_clone(home, **values):
    clone = home / "clone"
    (clone / "outage-assessment").mkdir(parents=True)
    (clone / "outage-assessment" / "start_outage_assessment.py").write_text("", encoding="utf-8")
    configure(home, update_code="yes", clone_folder=clone, repository_url=URL, **values)
    return clone


def test_an_existing_clone_is_only_moved_forward(home, lines, programs):
    clone = existing_clone(home)
    assert setup.main() == 0
    commands = [call[3:] for call in programs.git()]
    assert all(call[1:3] == ["-C", str(clone)] for call in programs.git())
    assert ["fetch", "origin"] in commands and ["merge", "--ff-only", "@{upstream}"] in commands
    text = "\n".join(lines)
    assert "1111111" in text and "2222222" in text and "start_outage_assessment.py" in text


def test_no_command_can_send_or_discard_anything(home, lines, programs):
    existing_clone(home)
    setup.main()
    words = {word for call in programs.git() for word in call}
    assert not words & {"push", "reset", "checkout", "clean", "stash", "pull", "rebase", "commit", "restore", "--force", "-f"}


@pytest.mark.parametrize("change, said", [
    ({"local_changes": " M outage-assessment/outage_assessment/config.py"}, "config.py"),
    ({"origin": "https://{}@dev.azure.com/other".format(SECRET)}, "another repository"),
    ({"prefix": "sub/"}, "not a clone"),
    ({"failing": {"--show-prefix": "fatal: not a git repository"}}, "not a clone"),
])
def test_a_clone_that_is_not_as_expected_stays_as_it_is(home, lines, programs, change, said):
    existing_clone(home)
    vars(programs).update(change)
    assert setup.main() == 1
    assert not [call for call in programs.git() if "fetch" in call or "merge" in call]
    text = "\n".join(lines)
    assert said in text and "t0ken" not in text


@pytest.mark.parametrize("step", ["fetch", "merge"])
def test_a_failed_update_is_reported_without_credentials(home, lines, programs, step):
    existing_clone(home)
    programs.failing[step] = "fatal: unable to access 'https://{}@dev.azure.com/x/'".format(SECRET)
    assert setup.main() == 1
    text = "\n".join(lines)
    assert "unable to access" in text and "t0ken" not in text


def test_without_git_the_clone_is_not_updated(home, lines, programs, monkeypatch):
    existing_clone(home)
    monkeypatch.setattr(setup.shutil, "which", lambda name: None)
    assert setup.main() == 1
    assert "Git" in "\n".join(lines) and not programs.git()


@pytest.mark.parametrize("text, shown", [
    ("https://user:pass@host/x", "https://host/x"), ("https://token@host/x y@z", "https://host/x y@z"),
    ("'https://u:p@ss@host/x'", "'https://host/x'"), ("https://u:pa/ss@host/x", "https://host/x"),
    ("ssh://u:p@host/x", "ssh://host/x"), ("https://host/x", "https://host/x"),
])
def test_credentials_are_removed_from_every_address(text, shown):
    assert setup.without_credentials(text) == shown


def test_a_configuration_that_cannot_be_read_shows_no_credentials(home, lines, programs):
    folder = home / "OutageAssessment"
    folder.mkdir()
    (folder / "setup.ini").write_text("repository_url = https://{}@dev.azure.com/x\n".format(SECRET), encoding="utf-8")
    assert setup.main() == 1
    assert "setup.ini" in "\n".join(lines) and "t0ken" not in "\n".join(lines)


def test_an_address_with_encoded_blanks_is_read(home):
    configure(home, repository_url="https://dev.azure.com/organisation/My%20Project/_git/r")
    assert setup.read_config()["repository_url"].endswith("My%20Project/_git/r")


def test_a_program_that_cannot_start_or_fails_gives_its_message(tmp_path):
    assert setup.run_program([str(tmp_path / "none.exe")])[0] != 0
    code, text = setup.run_program([sys.executable, "-c", "import sys; print('out'); sys.exit('went wrong')"])
    assert code == 1 and "went wrong" in text
    assert setup.run_program([sys.executable, "-c", "print('out')"]) == (0, "out")


def test_the_installed_files_are_named_with_version_and_fingerprint():
    version = setup.package_version(sys.executable, str(DELIVERED))
    assert "sha256" in version and version[0].isdigit()
