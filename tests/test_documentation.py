"""Every word a user sees in the window or the report is explained in docs/tool-dokumentation.html.

A new setting, button, report column or status fails here until the documentation names it. Skipped where the
documentation is not part of the delivery.
"""
from __future__ import annotations

import ast
import html
import importlib.util
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from _paths import delivered

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "tool-dokumentation.html"
PAGES = ROOT / "designer-pages" / "MASTER_OUTAGE_ASSESSMENT_TABLES"
pytestmark = pytest.mark.skipif(not DOC.exists(), reason="the documentation is not part of this delivery")

SPEC = importlib.util.spec_from_file_location("outage_assessment_doc", delivered("main_qt.py"))
gl = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gl)


def plain(text):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).replace("′", "'").split())


def missing(names):
    page = plain(DOC.read_text(encoding="utf-8")) if DOC.exists() else ""
    return sorted({name for name in names if plain(name) not in page})


def test_the_documentation_names_the_current_version():
    assert gl.PUBLISHER_VERSION in DOC.read_text(encoding="utf-8")


def test_every_setting_is_explained():
    assert missing(setting["label"] for setting in gl.SETTINGS_BY_KEY.values()) == []


def test_every_button_and_check_box_of_the_window_is_explained():
    """Literal texts of QPushButton and QCheckBox in the script; texts built at run time are not found here."""
    texts = set()
    for node in ast.walk(ast.parse(Path(delivered("main_qt.py")).read_text(encoding="utf-8"))):
        if (isinstance(node, ast.Call) and node.args and getattr(node.func, "attr", getattr(node.func, "id", "")) in
                ("QPushButton", "QCheckBox") and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)):
            text = node.args[0].value.replace("&&", "&").strip()
            if len(text) > 1:
                texts.add(text)
    assert missing(texts) == []


def test_every_report_page_and_column_is_explained():
    names = set()
    for path in PAGES.glob("*.pg"):
        for band in ET.parse(path).getroot().find("Components"):
            cells = band.find("Components")
            if cells is None:
                continue
            title = band.tag.endswith("_TitleBand")
            if title or band.get("type") == "HeaderBand":
                names.update(cell.findtext("Text") for cell in cells if cell.findtext("Text"))
    # Columns that differ only in the kind of element are explained together.
    together = {"Line", "Transformer", "Terminal / busbar", "Reference maximum", "Case maximum", "Reference voltage",
                "Case voltage", "Reference hours over limit", "Case hours over limit", "Reference hours outside band",
                "Case hours outside band", "Start", "End", "Duration", "Peak", "Peak at", "Run", "Kind"}
    assert missing(name for name in names if name not in together) == []


def test_every_verdict_and_status_is_explained():
    verdicts = [getattr(gl, name) for name in dir(gl) if name.startswith("ASSESSMENT_")
                and isinstance(getattr(gl, name), str)]
    statuses = [status.replace("_", "-") for status in gl.STATUS_PRIORITY if status != "OK"]
    statuses += [gl.STATUS_PREEXISTING, gl.STATUS_EXCEEDED, gl.STATUS_DEENERGIZED, gl.ASSESSMENT_SKIPPED]
    assert missing(verdicts + statuses) == []


def test_every_value_written_and_object_created_in_the_project_is_explained():
    """The attributes the script sets on PowerFactory objects and the classes it creates there."""
    attributes = {gl.PLANNED_OUTAGE_OPTION, gl.PARALLEL_OPTION, gl.N1_SWEEP_OPTION, gl.N1_PLANNED_OPTION,
                  "outserv", gl.N1_PARALLEL_SWEEP_OPTION, "cDate", "cTime", "stepUnit", "stepSize", "stepNumber", "calcPeriod", "startTime", "endTime"}
    attributes |= {name for name, _value in gl.N1_RETRY_SETTINGS}
    script = Path(delivered("main_qt.py")).read_text(encoding="utf-8")
    classes = set(re.findall(r"CreateObject\('(\w+)'", script)) | {gl.N1_COMMAND_CLASS}
    assert missing(attributes | classes) == []


def test_every_step_named_in_the_run_log_is_explained():
    script = Path(delivered("main_qt.py")).read_text(encoding="utf-8")
    steps = set(re.findall(r"(?:RUN_STATS\.(?:measure|add)|@timed)\([\"']([^\"']+)[\"']", script))
    steps |= {gl.READ_SERVICE, gl.RESTORE_SERVICE}
    assert missing(steps) == []
