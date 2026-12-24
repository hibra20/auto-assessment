"""Every word a user sees in the window or the report is explained in docs/tool-dokumentation.html.

A new setting, button, report column or status fails here until the documentation names it. Skipped where the
documentation is not part of the delivery.
"""
from __future__ import annotations

import ast
import html
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from _paths import package_modules, package_source, package_trees
from outage_assessment import config as oa_config
from outage_assessment import settings
from outage_assessment import version
from outage_assessment.core import compare as core_compare
from outage_assessment.core import criteria as core_criteria
from outage_assessment.n1 import contingencies as n1_contingencies
from outage_assessment.n1 import results as n1_results
from outage_assessment.n1 import sweep as n1_sweep
from outage_assessment.pf import columns as pf_columns
from outage_assessment.pf import restore as pf_restore
from outage_assessment.qds import recording as qds_recording

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "tool-dokumentation.html"
PAGES = ROOT / "designer-pages" / "MASTER_OUTAGE_ASSESSMENT_TABLES"
pytestmark = pytest.mark.skipif(not DOC.exists(), reason="the documentation is not part of this delivery")



def plain(text):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).replace("′", "'").split())


def missing(names):
    page = plain(DOC.read_text(encoding="utf-8")) if DOC.exists() else ""
    return sorted({name for name in names if plain(name) not in page})


def test_the_documentation_names_the_current_version():
    assert version.PUBLISHER_VERSION in DOC.read_text(encoding="utf-8")


def test_every_setting_is_explained():
    assert missing(setting["label"] for setting in settings.SETTINGS_BY_KEY.values()) == []


def test_every_button_and_check_box_of_the_window_is_explained():
    """Literal texts of QPushButton and QCheckBox in the script; texts built at run time are not found here."""
    texts = set()
    for node in (node for tree in package_trees() for node in ast.walk(tree)):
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
    verdicts = [value for module in package_modules() for name, value in vars(module).items()
                if name.startswith("ASSESSMENT_") and isinstance(value, str)]
    assert verdicts
    statuses = [status.replace("_", "-") for status in core_criteria.STATUS_PRIORITY if status != "OK"]
    statuses += [core_compare.STATUS_PREEXISTING, core_compare.STATUS_EXCEEDED, core_compare.STATUS_DEENERGIZED, oa_config.ASSESSMENT_SKIPPED]
    assert missing(verdicts + statuses) == []


def test_every_value_written_and_object_created_in_the_project_is_explained():
    """The attributes the script sets on PowerFactory objects and the classes it creates there."""
    attributes = {oa_config.PLANNED_OUTAGE_OPTION, qds_recording.PARALLEL_OPTION, n1_contingencies.N1_SWEEP_OPTION, n1_results.N1_PLANNED_OPTION,
                  "outserv", n1_contingencies.N1_PARALLEL_SWEEP_OPTION, "cDate", "cTime", "stepUnit", "stepSize", "stepNumber", "calcPeriod", "startTime", "endTime"}
    attributes |= {name for name, _value in n1_sweep.N1_RETRY_SETTINGS}
    script = package_source()
    classes = set(re.findall(r"(?:CreateObject\(|\.create\(\w+, )'(\w+)'", script)) | {n1_results.N1_COMMAND_CLASS}
    assert missing(attributes | classes) == []


def test_every_step_named_in_the_run_log_is_explained():
    script = package_source()
    steps = set(re.findall(r"(?:RUN_STATS\.(?:measure|add)|@timed)\([\"']([^\"']+)[\"']", script))
    steps |= {pf_columns.READ_SERVICE, pf_restore.RESTORE_SERVICE}
    assert missing(steps) == []
