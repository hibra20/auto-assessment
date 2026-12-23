"""Where the script, the report pages and the probes are."""

import re
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
# The reports the script is checked against.
REPORTS = ("MASTER_OUTAGE_ASSESSMENT_TABLES",)
def delivered(name):
    """The delivered script; the tests still call it main.py."""
    return ROOT / "outage-assessment" / ("main_qt.py" if name == "main.py" else name)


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
