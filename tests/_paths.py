"""Where the package, the report pages and the probes are."""

import ast
import contextlib
import hashlib
import importlib
import pkgutil
import re
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
# The reports the package is checked against.
REPORTS = ("MASTER_OUTAGE_ASSESSMENT_TABLES",)
PACKAGE = ROOT / "outage-assessment" / "outage_assessment"
START_SCRIPT = ROOT / "outage-assessment" / "start_outage_assessment.py"


def package_files():
    """Every Python file of the package, sorted by its path."""
    found = sorted(PACKAGE.rglob("*.py"), key=lambda path: path.relative_to(PACKAGE).as_posix())
    assert len(found) > 10, "the package is missing: {}".format(PACKAGE)
    return found


def package_source():
    """The text of every file of the package and of the start script."""
    return "\n".join(path.read_text(encoding="utf-8") for path in package_files() + [START_SCRIPT])


def package_trees():
    return [ast.parse(path.read_text(encoding="utf-8"), str(path)) for path in package_files()]


def package_modules():
    """Every module of the package, imported."""
    package = importlib.import_module("outage_assessment")
    return [package] + [importlib.import_module(found.name)
                        for found in pkgutil.walk_packages(package.__path__, "outage_assessment.")]


def package_defines(name):
    """Whether any module of the package knows this name."""
    return any(hasattr(module, name) for module in package_modules())


def package_fingerprint():
    """The first eight digits of the SHA-256 over path, size and content of every file of the package."""
    digest = hashlib.sha256()
    for path in package_files():
        content = path.read_bytes()
        digest.update("{} {}\n".format(path.relative_to(PACKAGE).as_posix(), len(content)).encode("utf-8"))
        digest.update(content)
    return digest.hexdigest()[:8]


@contextlib.contextmanager
def package_reloaded():
    """The start script drops the package from sys.modules; afterwards the tests see their own modules again."""
    kept = {name: module for name, module in sys.modules.items() if name.split(".")[0] == "outage_assessment"}
    path = list(sys.path)
    try:
        yield
    finally:
        for name in [name for name in sys.modules if name.split(".")[0] == "outage_assessment"]:
            del sys.modules[name]
        sys.modules.update(kept)
        sys.path[:] = path


def report_folder(name):
    """The folder of one report: its .dct dictionary and its .pg pages."""
    for folder in (ROOT / "designer-pages", ROOT):
        if (folder / name).is_dir():
            return folder / name
    return ROOT / "designer-pages" / name


def report_files(name):
    """(dictionary, [pages in file order]) of one report."""
    folder = report_folder(name)
    return next(folder.glob("*.dct")), sorted(folder.glob("*.pg"), key=lambda path: path.name)


def report_tree(name):
    """One report as the designer assembles it: <Report><Dictionary>…</Dictionary><Pages><PageX>…</PageX>…</Pages></Report>.

    Every page element is named after its file (00_Cover.pg -> PageCover); refs restart in every file.
    """
    dictionary, pages = report_files(name)
    root = ET.Element("Report")
    ET.SubElement(root, "Dictionary").extend(list(ET.parse(dictionary).getroot()))
    container = ET.SubElement(root, "Pages")
    for path in pages:
        page = ET.parse(path).getroot()
        page.tag = "Page" + re.sub(r"^\d+_", "", path.stem)
        container.append(page)
    return root


def report_text(name):
    """The raw text of every file of one report (dictionary and pages)."""
    dictionary, pages = report_files(name)
    return "\n".join(path.read_text(encoding="utf-8-sig") for path in [dictionary] + pages)


def tool(name):
    """A PowerFactory test or probe (powerfactory_tests/) or a development tool (ui/); None when not in this checkout."""
    for folder in (ROOT / "powerfactory_tests", ROOT / "ui"):
        if (folder / name).is_file():
            return folder / name
    return None
