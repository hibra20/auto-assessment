"""Build the central report designer-pages/MASTER_GRIDLENS (development tool, not part of the delivery).

    python3 ui/build_master_gridlens.py [--check] [--render DIR [--profile NAME] [--payload PROFILE]]

MASTER_GRIDLENS is one engineering decision report in twelve chapters (REPORT_CHAPTERS in main.py) on eight page
files, plus the technical registers of the detailed profile on five more. A page file holds one or more chapters one
after the other, so a short chapter does not take a sheet of its own. The pages are built from the design components
(designer/components/) and from single bands of the three 7.3 reports, which are only read; PAGE_PLAN lists the page
files, DROPPED the 7.3 pages none of whose bands is used, with the reason.

What every page gets:
- one page header and footer: Study, Model, Run from ScriptedPageHeader (a one-row table no band runs through, so
  they are filled on every sheet), the template, contract and publisher version, "Page n of m";
- per chapter a title band with bookmark (PDF outline) and an AddAnchor call, so the contents list (ScriptedChapters)
  links to the chapter and names its page (GetAnchorPageNumber);
- for a register page, a page event that skips it unless the report profile prints the registers
  (ScriptedPageHeader.included_chapters);
- component names unique in the whole report (prefix G<page>), Refs renumbered per file.

The decision report prints rankings and totals; a ranking table is published complete and the page filters its
first rows (shown = 1), with the line of ScriptedListCounts that says how many it shows of how many. The dictionary
is the data contract of main.py plus its DESIGNER_SOURCES. The script also writes the dictionaries of the three 7.3
reports from contract 7.3.

--check tells whether the files are up to date (exit code 1 if not). --render renders the report locally with the
Stimulsoft harness from a fictitious payload of ui/render_demo.py; it is not the engine inside PowerFactory.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
PAGES = ROOT / "designer-pages"
TARGET = PAGES / "MASTER_GRIDLENS"
SOURCES = {"main": PAGES / "MASTER_OUTAGE_ASSESSMENT", "detail": PAGES / "MASTER_OUTAGE_ASSESSMENT_DETAIL",
           "tables": PAGES / "MASTER_OUTAGE_ASSESSMENT_TABLES"}
SCRIPT = ROOT / "outage-assessment" / "main.py"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gl = _load("outage_assessment_master", SCRIPT)
compat = _load("build_compatibility_report", ROOT / "ui" / "build_compatibility_report.py")
encode, serialize = compat.encode, compat.serialize

# The detail report's pages read the single n-1 findings in register order: in MASTER_GRIDLENS through this extra
# source on the same table (DESIGNER_SOURCES of the data contract).
REGISTER_SOURCE = "ScriptedContingencyEventRegister"
HEADER_LEFT = "NETWORK STATE AND PLANNED OUTAGE ANALYSIS"
HEADER_RIGHT = ("Study: {ScriptedPageHeader.study_name}  |  Model: {ScriptedPageHeader.model_name}  |  "
                "Run: {ScriptedPageHeader.run_id}")
FOOTER_LEFT = ("PRE-ASSESSMENT | NOT FOR OPERATIONAL USE  ·  {ScriptedPageHeader.template_version} · contract "
               "{ScriptedPageHeader.data_contract_version} · publisher {ScriptedPageHeader.publisher_version}")
FOOTER_RIGHT = "Page {PageNumber} of {TotalPageCount}"
CHAPTER_TITLES = {chapter: title for chapter, title, _level in gl.REPORT_CHAPTERS}
CHAPTER_LEVELS = {chapter: level for chapter, _title, level in gl.REPORT_CHAPTERS}
# Rows of the tables built here: lower and smaller than a 7.3 table row, still readable printed on A4.
ROW_HEIGHT, TABLE_FONT = 0.5, "Segoe UI,8"
# A chapter title starts a new sheet when less than this is left on the sheet (cm), or less than the title and the
# band after it need.
TITLE_ROOM = 4.5
# The published table behind a data source (a designer source reads one of them).
TABLE_OF = {name: table for name, (table, *_rest) in gl.DESIGNER_SOURCES.items()}

# Paragraphs of the method details (registers) for the figures since contract 7.4 (one text band each).
METHOD_ADDITIONS = (
    "Network state matrix. Four states per planning case: n-0 (reference network, with the fixed background outages), "
    "n-0' (with the planned outages of the case), n-1 and (n-1)' (contingency analysis of each). Every state has its "
    "own absolute assessment against the limits. The arrows name the relative changes: the planned outage (n-0 to "
    "n-0', n-1 to (n-1)') as NEW, WORSENED, PRE-EXISTING, IMPROVED and RESOLVED; the contingencies (n-0 to n-1) are "
    "shown side by side only, because n-1 uses other time points (the study times in the outage windows) and, with "
    "PowerFactory ratings, other thermal limits. An improvement is not a safe state: a case with improved and new "
    "violations shows both.",
    "Intensity. Overload intensity is the sum over the time steps of (loading - limit) for every step over the limit, "
    "times the hours the step stands for, in %-points x hours (PP·h): 105 % for one hour against 100 % is 5 PP·h. "
    "Voltage violation intensity is formed the same way below the lower and above the upper limit of the band, in "
    "p.u. x hours, the two kept apart. Durations and intensities use the same steps: a step stands for the time to "
    "the next stored time step (the rule for missing time steps is still open). A priority figure, no thermal model.",
    "Margins. Thermal margin is the limit minus the highest loading (%-points), voltage margins are the lowest "
    "voltage minus the lower limit and the upper limit minus the highest voltage (p.u.). Listed are elements from "
    "the warning threshold on or closer than 0.02 p.u. to the band, in REF or the case, with their number of the "
    "assessed elements. The change is the difference of the two minima, which need not lie at the same time step.",
    "Outage effectiveness and profiles. The effect of a planned outage is checked indirectly from the loading of "
    "its components in the results (no switching state is read); NO EFFECT means the case equals REF in the window. "
    "The report profile (compact, detailed) only chooses whether the technical registers print: the assessment, "
    "every figure and every published table are the same in both.",
)
# The run log of the report's run (publisher 8.4 on): the PDF names the folder of its log files.
EVIDENCE_ADDITION = ("Run log and versions. The log files of this run (text log, events, configuration, performance, "
                     "restore protocol, result inventory, report manifest) are in the folder "
                     "{ScriptedPageHeader.log_run_id} below OutageAssessment/logs on the computer that ran it; they "
                     "are not part of this report. Publisher {ScriptedPageHeader.publisher_version}, template "
                     "{ScriptedPageHeader.template_version}, contract {ScriptedPageHeader.data_contract_version}, "
                     "report profile {ScriptedPageHeader.report_profile}.")
STATUS_COLOURS = {"red": ("[145:13:48]", "[255:232:237]"), "amber": ("[122:86:0]", "[255:243:205]"),
                  "green": ("[0:97:48]", "[226:240:230]"), "grey": ("[90:90:90]", "[235:235:235]")}


def page_root(report, name):
    return ET.parse(SOURCES[report] / name).getroot()


COMPONENTS = ROOT / "designer" / "components"


def component(name):
    """A fresh copy of a design component of designer/components/ (the leading source of every band the generator
    builds pages from; edit the component, not a generated page)."""
    return ET.parse(COMPONENTS / (name + ".xml")).getroot()


def components(element):
    return [item for item in element.iter() if item is not element and item.get("type")]


def child(parent, suffix):
    found = components(parent)
    return next((item for item in found if item.tag.endswith(suffix)), None) or next(
        item for item in found if suffix in item.tag)


def set_text(element, text):
    node = element.find("Text")
    if node is None:
        node = ET.SubElement(element, "Text")
    node.text = text


def set_tag(element, tag, text):
    node = element.find(tag)
    if node is None:
        node = ET.SubElement(element, tag)
    node.text = text


def set_list(element, tag, values):
    node = element.find(tag)
    if node is None:
        node = ET.SubElement(element, tag)
    node.clear()
    node.attrib = {"isList": "true", "count": str(len(values))}
    for value in values:
        ET.SubElement(node, "value").text = value


def rectangle(element, x=None, y=None, width=None, height=None):
    values = [float(value) for value in element.findtext("ClientRectangle").split(",")]
    for index, value in enumerate((x, y, width, height)):
        if value is not None:
            values[index] = value
    element.find("ClientRectangle").text = ",".join("{:g}".format(round(value, 4)) for value in values)
    return values


def offset_refs(fragment, offset):
    """Shift every Ref and every reference to it (not the page, 0) by `offset`; the largest Ref afterwards."""
    largest = offset
    for item in fragment.iter():
        if item.get("Ref"):
            item.set("Ref", str(int(item.get("Ref")) + offset))
            largest = max(largest, int(item.get("Ref")))
        if item.get("isRef") and item.get("isRef") != "0":
            item.set("isRef", str(int(item.get("isRef")) + offset))
    return largest


def max_ref(root):
    return max([int(item.get("Ref")) for item in root.iter() if item.get("Ref")] or [0])


def rename(fragment, prefix):
    """Prefix every component name below and at `fragment`, so names stay unique in the assembled report."""
    for item in fragment.iter():
        name = item.find("Name")
        if item.get("type") and name is not None and name.text == item.tag and not name.text.startswith("Page"):
            item.tag = name.text = prefix + item.tag


def condition(field, value, colour, kind="String", bold=True):
    text, back = STATUS_COLOURS[colour]
    return "{},EqualTo,{},,{},{},{},{},True,False,".format(
        field, encode(value), kind, text, back, encode("Segoe UI,8.5,Bold" if bold else "Segoe UI,8.5"))


def violation_conditions(field):
    """The colours of the 7.3 tables: 1 red (violation caused, worsened, negative), 2 amber (pre-existing or to watch)."""
    return [condition(field, "1", "red", "Numeric"), condition(field, "2", "amber", "Numeric", False)]


def state_conditions(field):
    return [condition(field, gl.STATE_VIOLATION, "red"), condition(field, gl.STATE_WITHIN, "green", bold=False),
            condition(field, gl.STATE_NOT_EVALUATED, "grey", bold=False),
            condition(field, gl.STATE_NOT_REQUESTED, "grey", bold=False)]


class Builder:
    """One page file of MASTER_GRIDLENS: the frame, then chapters, sections, tables and charts from the design
    components (designer/components/) and single bands of the 7.3 pages, one below the other."""

    def __init__(self, stem):
        self.stem = stem
        self.name = "Page" + stem[3:]
        self.prefix = "G{}_".format(stem[:2])
        self.parts = 0
        self.chapters = []
        self.used = []
        self.root = component("page")
        container = self.root.find("Components")
        container.clear()
        for band in (component("page_header"), component("page_footer")):
            container.append(copy.deepcopy(band))
        rename(self.root, self.prefix + "F_")
        self.y = 1.4
        self._count()

    def _count(self):
        container = self.root.find("Components")
        container.attrib = {"isList": "true", "count": str(len(container))}

    def add(self, fragment, source=None, gap=0.4):
        """A copy of a band as the next band of the page; Refs and names made unique."""
        self.parts += 1
        element = copy.deepcopy(fragment)
        rename(element, "{}{}_".format(self.prefix, self.parts))
        offset_refs(element, max_ref(self.root))
        if source:
            element.find("DataSourceName").text = source
        values = rectangle(element)
        rectangle(element, y=self.y + gap)
        self.y += gap + values[3]
        container = self.root.find("Components")
        footer = next(item for item in container if item.get("type") == "PageFooterBand")
        container.insert(list(container).index(footer), element)
        self._count()
        return element

    def band(self, report, page, tag, source=None):
        """One band of a 7.3 page, as it is there (its own header band goes with a data band only if asked)."""
        root = page_root(report, page)
        if report == "detail":
            root = ET.fromstring(ET.tostring(root, encoding="unicode").replace(
                ">ScriptedContingencyEvents<", ">{}<".format(REGISTER_SOURCE)).replace(
                "ScriptedContingencyEvents.", REGISTER_SOURCE + "."))
        found = next(item for item in root.find("Components") if item.tag == tag)
        self.used.append((report, page))
        return self.add(found, source, gap=0.2)

    def bands(self, report, page, skip=()):
        """Every content band of a 7.3 page except its title (a register taken over as it is)."""
        root = page_root(report, page)
        for item in root.find("Components"):
            if item.get("type") in ("PageHeaderBand", "PageFooterBand") or item.tag.endswith("_TitleBand") \
                    or item.tag in skip:
                continue
            self.band(report, page, item.tag)

    def chapter(self, chapter, subtitle):
        """The title of a chapter: bookmark, anchor for the contents list, subtitle. It starts a new sheet when the
        rest of the sheet cannot hold it with the band after it (_keep_titles), so that a title does not stand alone
        at the foot of a sheet."""
        band = self.add(component("chapter_title"), "ScriptedReportMeta", gap=0.6 if self.chapters else 0.4)
        title = child(band, "quality_Title")
        set_text(title, CHAPTER_TITLES[chapter])
        set_tag(title, "Bookmark", CHAPTER_TITLES[chapter])
        pointer = title.find("Pointer")
        if pointer is not None:
            title.remove(pointer)
        subtitle_cell = child(band, "quality_Subtitle")
        set_text(subtitle_cell, subtitle)
        # Smaller than a 7.3 page title: a chapter starts on the sheet where the one before ends.
        rectangle(band, height=1.75)
        rectangle(child(band, "quality_Accent"), y=0.2, height=0.85)
        rectangle(title, y=0.1, height=0.95)
        set_tag(title, "Font", "Segoe UI,15,Bold")
        rectangle(subtitle_cell, y=1.1, height=0.55)
        event = ET.Element("BeforePrintEvent")
        event.text = 'AddAnchor("{}");'.format(chapter)
        band.insert(0, event)
        band.set("chapter", chapter)
        self.chapters.append(chapter)
        return band

    def _keep_titles(self):
        """Each chapter title starts a new sheet when the title and the first band after it (with the first row of
        a table) do not fit on the rest of the sheet."""
        bands = list(self.root.find("Components"))
        for index, band in enumerate(bands):
            chapter = band.attrib.pop("chapter", None)
            if chapter is None:
                continue
            room = rectangle(band)[3]
            for following in bands[index + 1:]:
                room += rectangle(following)[3]
                if following.get("type") not in ("HeaderBand",) and not following.tag.endswith("_SubheadingBand"):
                    break
            event = band.find("BeforePrintEvent")
            event.text = 'if (Engine.FreeSpace < {:g}) Engine.NewPage(); {}'.format(
                round(max(TITLE_ROOM, room + 0.3), 1), event.text)

    def section(self, text, bookmark=False):
        band = self.add(component("subheading"))
        cell = child(band, "Quality_SubheadingText")
        set_text(cell, text)
        if bookmark:
            set_tag(cell, "Bookmark", text)
        return band

    def paragraph(self, text, source="ScriptedReportMeta", filters=()):
        """A paragraph across the page, as high as its text."""
        band = self.add(component("text_block"), source, gap=0.2)
        cell = child(band, "MethodLevels_Text")
        set_text(cell, text)
        rectangle(band, height=0.8)
        rectangle(cell, height=0.6)
        set_tag(band, "CanShrink", "True")
        set_list(band, "Filters", [encode(expression) for expression in filters])
        return band

    def count_line(self, list_id):
        """How many rows of a ranking the page shows of how many (ScriptedListCounts)."""
        band = self.paragraph("{ScriptedListCounts.text}", "ScriptedListCounts",
                              ('ScriptedListCounts.list_id == "{}"'.format(list_id),))
        set_tag(child(band, "MethodLevels_Text"), "Font", "Segoe UI,8.5,Italic")
        return band

    def note(self, table, text):
        """The 'no data' line, printed when `table` published no row."""
        band = self.add(component("no_data_note"), "ScriptedReportMeta", gap=0.2)
        set_text(child(band, "OverloadCountsNone_Text"), text)
        set_list(band, "Filters", [encode('ScriptedReportMeta.empty_tables.Contains(",{},")'.format(table))])
        return band

    def table(self, source, columns, filters=(), empty=None):
        """A table of `columns` [(header, expression, width, conditions)] on `source`; the widths fill the page
        (26.7 cm). Without rows only the note prints."""
        if abs(sum(width for _h, _e, width, _c in columns) - 26.7) > 1e-6:
            raise ValueError("{}: columns are {} cm wide, not 26.7".format(source, sum(c[2] for c in columns)))
        head = self.add(component("table_header"), gap=0.3)
        rows = self.add(component("table_row"), source, gap=0.0)
        set_list(rows, "Filters", [encode(expression) for expression in filters])
        for band, kind in ((head, "H"), (rows, "C")):
            rectangle(band, height=ROW_HEIGHT)
            template = next(item for item in band.find("Components") if item.tag.endswith("Quality_{}0".format(kind)))
            rectangle(template, height=ROW_HEIGHT)
            set_tag(template, "Font", TABLE_FONT + (",Bold" if kind == "H" else ""))
            container = band.find("Components")
            container.clear()
            x = 0.0
            next_ref = max_ref(self.root)
            for index, (header, expression, width, conditions) in enumerate(columns):
                cell = copy.deepcopy(template)
                cell.tag = "{}{}{}".format(band.tag.split("Quality_")[0], kind, chr(ord("a") + index))
                set_tag(cell, "Name", cell.tag)
                next_ref += 1
                cell.set("Ref", str(next_ref))
                set_text(cell, header if kind == "H" else expression)
                rectangle(cell, x=x, width=width)
                set_list(cell, "Conditions", list(conditions) if kind == "C" else [])
                x += width
                container.append(cell)
            container.attrib = {"isList": "true", "count": str(len(columns))}
        if empty:
            self.note(TABLE_OF.get(source, source), empty)
        return head, rows

    def chart(self, title, source, argument, series, filters_table, empty, height=7.0):
        """A clustered column chart on `source` with `series` [(title, column)] (at most 3), `height` cm high."""
        band = chart_band(self.add(component("chart"), "ScriptedReportMeta"), height)
        set_text(child(band, "OverloadCountsChart_Title"), title)
        set_list(band, "Filters", [encode('!ScriptedReportMeta.empty_tables.Contains(",{},")'.format(filters_table))])
        chart = child(band, "OverloadCountsColumns")
        chart.find("DataSourceName").text = source
        items = list(chart.find("Series"))
        for item, (label, column) in zip(items, series):
            item.find("ArgumentDataColumn").text = "{}.{}".format(source, argument)
            item.find("ValueDataColumn").text = "{}.{}".format(source, column)
            item.find("Title").text = label
        for item in items[len(series):]:
            chart.find("Series").remove(item)
        chart.find("Series").attrib = {"isList": "true", "count": str(len(series))}
        self.note(filters_table, empty)
        return band

    def finish(self, skip_unless=None, continues=False):
        """Page event (a register page prints only when its chapter is in the profile), whether the page goes on
        on the sheet the page before ends on, name, guid, Refs."""
        self._keep_titles()
        if continues:
            set_tag(self.root, "PrintOnPreviousPage", "True")
        if skip_unless:
            event = ET.Element("BeforePrintEvent")
            event.text = '{}.Skip = !ScriptedPageHeader.included_chapters.Contains(",{},");'.format(
                self.name, skip_unless)
            self.root.insert(0, event)
        container = self.root.find("Components")
        header = next(item for item in container if item.get("type") == "PageHeaderBand")
        set_text(child(header, "HeaderLeft_Method"), HEADER_LEFT)
        set_text(child(header, "HeaderRight_Method"), HEADER_RIGHT)
        footer = next(item for item in container if item.get("type") == "PageFooterBand")
        set_text(child(footer, "FooterLeft_Method"), FOOTER_LEFT)
        set_text(child(footer, "FooterRight_Method"), FOOTER_RIGHT)
        rectangle(child(footer, "FooterLeft_Method"), width=20.6)
        rectangle(child(footer, "FooterRight_Method"), x=20.7, width=6)
        self.root.find("Name").text = self.name + ":Unit:Stimulsoft.Report.Units.StiCentimetersUnit"
        self.root.find("Guid").text = hashlib.md5(("MASTER_GRIDLENS/" + self.name).encode("utf-8")).hexdigest()
        self.root.text = None
        self._count()
        renumber(self.root)
        return self.root


def renumber(root):
    """Refs 1, 2, 3 ... in document order, every reference mapped; the page itself stays 0."""
    mapping = {}
    for number, item in enumerate((item for item in root.iter() if item.get("Ref")), 1):
        mapping[item.get("Ref")] = str(number)
        item.set("Ref", str(number))
    for item in root.iter():
        if item.get("isRef") and item.get("isRef") != "0":
            item.set("isRef", mapping[item.get("isRef")])



STATUS_TEXT_COLOURS = {"NEW": "red", "WORSENED": "red", "EXCEEDED": "red", "PRE-EXISTING": "amber",
                       "IMPROVED": "amber", "DE-ENERGISED": "amber", "REFERENCE ONLY": "amber"}


def status_conditions(field):
    return [condition(field, status, colour, bold=colour == "red") for status, colour in STATUS_TEXT_COLOURS.items()]


def chart_band(band, height):
    """A chart band of a 7.3 page made `height` cm high, the chart in it with it."""
    old = rectangle(band)[3]
    rectangle(band, height=height)
    for item in components(band):
        if item.get("type", "").endswith("Chart"):
            rectangle(item, height=rectangle(item)[3] - (old - height))
    return band


def cover(page):
    band = page.band("tables", "00_Cover.pg", "BandCover")
    set_text(child(band, "CoverSubtitle"), "Decision report: reference network, planning cases and contingencies")
    title = child(band, "CoverTitle")
    set_tag(title, "Bookmark", CHAPTER_TITLES["cover"])
    event = ET.Element("BeforePrintEvent")
    event.text = 'AddAnchor("cover");'
    band.insert(0, event)
    page.chapters.append("cover")
    header = next(item for item in page.root.find("Components") if item.get("type") == "PageHeaderBand")
    set_tag(header, "PrintOn", "ExceptFirstPage")
    page.section("Contents: the chapters of the report profile {ScriptedPageHeader.report_profile}")
    _head, rows = page.table("ScriptedChapters", [
        ("No.", "{ScriptedChapters.number_text}", 1.6, ()),
        ("Chapter", "{ScriptedChapters.title}", 14.5, ()),
        ("Page", "{GetAnchorPageNumber(ScriptedChapters.chapter_id)}", 2.6, ()),
        ("Printed in", "{ScriptedChapters.profile_text}", 8.0, ())],
        filters=('ScriptedChapters.included == "1"',))
    cell = next(item for item in components(rows) if item.findtext("Text") == "{ScriptedChapters.title}")
    set_tag(cell, "Hyperlink", "#{ScriptedChapters.title}")
    page.section("Scope of the assessment")
    page.paragraph("Scope: {ScriptedReportMeta.assessment_scope}\nPlanning cases: {ScriptedReportMeta.case_source_text}"
                   "\nReference: {ScriptedReportMeta.reference_text}\nQDS: {ScriptedReportMeta.qds_mode_text}"
                   "\nContingencies: {ScriptedReportMeta.contingency_text}\n{ScriptedReportMeta.coverage_statement}")
    page.table("ScriptedScopeTotals", [
        ("Level", "{ScriptedScopeTotals.level}", 2.6, ()),
        ("Class", "{ScriptedScopeTotals.element_class}", 3.0, ()),
        ("Monitored", "{ScriptedScopeTotals.monitored}", 2.6, ()),
        ("Grids and voltage levels", "{ScriptedScopeTotals.grids_text}", 6.0, ()),
        ("Beyond the limit", "{ScriptedScopeTotals.critical_text}", 9.0, ()),
        ("Not completely evaluable", "{ScriptedScopeTotals.incomplete}", 3.5, ())],
        empty="No calculation result: nothing was monitored.")


def summary(page):
    page.chapter("summary", "What the planned outages change, what is already there and how complete the evaluation "
                            "is; technical findings, no operational release.")
    page.band("main", "02_Overall.pg", "KpiBand")
    page.band("main", "02_Overall.pg", "OverallText_Band")
    page.section("Every class of finding and restriction (0: checked, none found)")
    page.table("ScriptedFindingClasses", [
        ("Area", "{ScriptedFindingClasses.area}", 6.6, ()),
        ("Finding", "{ScriptedFindingClasses.finding_class}", 7.8, violation_conditions("ScriptedFindingClasses.violation")),
        ("Found", "{ScriptedFindingClasses.count_text}", 4.6, ()),
        ("Cases", "{ScriptedFindingClasses.cases_text}", 2.9, ()),
        ("Details in", "{ScriptedFindingClasses.read_in}", 4.8, ())])


def matrix(page):
    page.chapter("matrix", "Each network state assessed on its own against the limits, and what the planned outage "
                           "changes; n-0 of the reference network is the same for every case. " + gl.VERDICT_CAVEAT)
    reference = page.add(component("table_row"), "ScriptedStateMatrix", gap=0.3)
    set_list(reference, "Filters", [encode("ScriptedStateMatrix.case_order == 1")])
    _cells(page, reference, (
        ("Ref", 0, 0, 26.7, 1.0, "n-0 · REFERENCE NETWORK (every case): {ScriptedStateMatrix.ref_status}\n"
         "{ScriptedStateMatrix.ref_text}", "ref_status"),))
    block = page.add(component("table_row"), "ScriptedStateMatrix", gap=0.25)
    set_list(block, "Filters", [])
    # One case is one block: it moves to the next sheet as a whole.
    set_tag(block, "CanBreak", "False")
    _cells(page, block, (
        ("Case", 0, 0, 9.0, 0.55, "{ScriptedStateMatrix.case_name}", None),
        ("Verdict", 9.0, 0, 17.7, 0.55, "{ScriptedStateMatrix.verdict_text}", None),
        ("Scenario", 0, 0.6, 8.9, 1.25, "n-0' · PLANNING NETWORK: {ScriptedStateMatrix.scenario_status}\n"
         "{ScriptedStateMatrix.scenario_text}", "scenario_status"),
        ("Nminus", 8.9, 0.6, 8.9, 1.25, "n-1 · REFERENCE NETWORK WITH CONTINGENCIES: {ScriptedStateMatrix.nminus_status}"
         "\n{ScriptedStateMatrix.nminus_text}", "nminus_status"),
        ("Prime", 17.8, 0.6, 8.9, 1.25, "(n-1)' · PLANNING NETWORK WITH CONTINGENCIES: "
         "{ScriptedStateMatrix.prime_status}\n{ScriptedStateMatrix.prime_text}", "prime_status"),
        ("Outage", 0, 1.9, 13.35, 0.5, "n-0 -> n-0': {ScriptedStateMatrix.outage_change_text}", None),
        ("Contingency", 13.35, 1.9, 13.35, 0.5, "n-1 -> (n-1)': {ScriptedStateMatrix.contingency_change_text}", None)))
    page.note("ScriptedStateMatrix", "No planning case was assessed: the matrix has no case.")


def _cells(page, band, boxes):
    """Fixed boxes in a band of the table row component (no growing: a cell would cover the box below it)."""
    container = band.find("Components")
    template = next(item for item in container if item.tag.endswith("Quality_C0"))
    container.clear()
    next_ref = max_ref(page.root)
    for name, x, y, width, height, text, status in boxes:
        cell = copy.deepcopy(template)
        cell.tag = "{}Matrix{}".format(page.prefix, name)
        set_tag(cell, "Name", cell.tag)
        next_ref += 1
        cell.set("Ref", str(next_ref))
        set_text(cell, text)
        rectangle(cell, x=x, y=y, width=width, height=height)
        set_tag(cell, "WordWrap", "True")
        set_tag(cell, "GrowToHeight", "False")
        set_tag(cell, "CanGrow", "False")
        set_tag(cell, "VertAlignment", "Center")
        set_tag(cell, "Font", "Segoe UI,8.5,Bold" if name in ("Case", "Verdict") else "Segoe UI,7.5")
        set_list(cell, "Conditions", state_conditions("ScriptedStateMatrix." + status) if status else [])
        container.append(cell)
    container.attrib = {"isList": "true", "count": str(len(boxes))}
    rectangle(band, height=max(y + height for _n, _x, y, _w, height, _t, _s in boxes) + 0.1)


def cases(page):
    page.chapter("outages", "Every planned outage of every planning case with its window as PowerFactory applies it.")
    chart_band(page.band("main", "04_Cases.pg", "OutageGantt_Band"), 6.0)
    page.table("ScriptedOutageWindows", [
        ("Planning case", "{ScriptedOutageWindows.case_name}", 5.0, ()),
        ("Planned outage", "{ScriptedOutageWindows.outage_name}", 6.0, ()),
        ("Equipment", "{ScriptedOutageWindows.equipment_name}", 6.3, ()),
        ("From", "{ScriptedOutageWindows.start_text}", 3.3, ()),
        ("To", "{ScriptedOutageWindows.end_text}", 3.3, ()),
        ("Duration", "{ScriptedOutageWindows.duration_text}", 2.8, ())],
        empty="No planning case was defined.")
    page.chapter("scenario", "Reference and every planning case in one row (QDS, n-0): highest loading, change against "
                             "REF at the same time step and the elements beyond their limit.")
    page.band("tables", "02_Casesummary.pg", "CaseSummary_HeaderBand")
    page.band("tables", "02_Casesummary.pg", "CaseSummary_DataBand")
    page.band("tables", "02_Casesummary.pg", "CaseSummaryNone_Band")


def assessment(page):
    page.chapter("thermal", "Lines and transformers (QDS, n-0): how many lie over their limit, how far and how long "
                            "(intensity), and the lowest thermal margin, per planning case against REF.")
    page.chart("Overload intensity per planning case (PP·h): Reference and case", "ScriptedThermalTotals", "case_name",
               (("Reference", "intensity_ref"), ("Planning case", "intensity_case")), "ScriptedCriterionTotals",
               "No planning case was calculated.", height=5.5)
    page.table("ScriptedCriterionTotals", [
        ("Planning case", "{ScriptedCriterionTotals.case_name}", 4.2, ()),
        ("Over the limit", "{ScriptedCriterionTotals.elements_text}", 8.2, ()),
        ("Overload intensity", "{ScriptedCriterionTotals.intensity_text}", 6.4, ()),
        ("Lowest thermal margin", "{ScriptedCriterionTotals.margin_text}", 5.6, ()),
        ("Newly negative", "{ScriptedCriterionTotals.newly_negative}", 2.3,
         violation_conditions("ScriptedCriterionTotals.violation"))],
        filters=('ScriptedCriterionTotals.criterion_group == "thermal"',))
    _ranking(page, "thermal", "The most critical lines and transformers over all planning cases")
    page.chapter("voltage", "Nodes (QDS, n-0): how many lie outside their voltage band, how far and how long, and the "
                            "lowest margins to the band, per planning case against REF.")
    page.table("ScriptedCriterionTotals", [
        ("Planning case", "{ScriptedCriterionTotals.case_name}", 4.2, ()),
        ("Outside the band", "{ScriptedCriterionTotals.elements_text}", 6.6, ()),
        ("Voltage violation intensity", "{ScriptedCriterionTotals.intensity_text}", 7.2, ()),
        ("Lowest margins to the band", "{ScriptedCriterionTotals.margin_text}", 6.4, ()),
        ("Newly negative", "{ScriptedCriterionTotals.newly_negative}", 2.3,
         violation_conditions("ScriptedCriterionTotals.violation"))],
        filters=('ScriptedCriterionTotals.criterion_group == "voltage"',), empty="No planning case was calculated.")
    _ranking(page, "voltage", "The most critical nodes over all planning cases")


def _ranking(page, group, title=None, complete=False):
    if title:
        page.section(title)
    if not complete:
        page.count_line(group)
    filters = ['ScriptedElementRanking.criterion_group == "{}"'.format(group)]
    if not complete:
        filters.append("ScriptedElementRanking.shown == 1")
    page.table("ScriptedElementRanking", [
        ("No.", "{ScriptedElementRanking.rank}", 1.1, ()),
        ("Element", "{ScriptedElementRanking.element_name}\n{ScriptedElementRanking.location_text}", 5.2, ()),
        ("Status", "{ScriptedElementRanking.status}", 2.6, status_conditions("ScriptedElementRanking.status")),
        ("Cases", "{ScriptedElementRanking.cases_text}", 5.0, ()),
        ("Worst case", "{ScriptedElementRanking.worst_case}", 3.2, ()),
        ("Extreme in the worst case", "{ScriptedElementRanking.peak_text}", 4.0, ()),
        ("Hours / intensity", "{ScriptedElementRanking.hours_text}\n{ScriptedElementRanking.intensity_text}", 2.6, ()),
        ("REF", "{ScriptedElementRanking.ref_text}", 3.0, ())],
        filters=filters)


def contingency(page):
    page.chapter("contingency", "Contingency analysis of the reference network (n-1) and of each planning network "
                                "((n-1)') at the study times in the outage windows.")
    page.table("ScriptedCaseStatistics", [
        ("Planning case", "{ScriptedCaseStatistics.case_name}", 4.0, ()),
        ("Level", "{ScriptedCaseStatistics.level}", 1.7, ()),
        ("Assessment", "{ScriptedCaseStatistics.assessment}", 5.2,
         violation_conditions("ScriptedCaseStatistics.violation")),
        ("Critical lines", "{ScriptedCaseStatistics.critical_lines}", 1.9, ()),
        ("Critical trafos", "{ScriptedCaseStatistics.critical_transformers}", 1.9, ()),
        ("Critical nodes", "{ScriptedCaseStatistics.critical_nodes}", 1.9, ()),
        ("NEW elements", "{ScriptedCaseStatistics.new_elements}", 1.9, ()),
        ("WORSENED elements", "{ScriptedCaseStatistics.worsened_elements}", 2.2, ()),
        ("Completeness", "{ScriptedCaseStatistics.completeness_text}", 6.0, ())],
        filters=('ScriptedCaseStatistics.level != "n-0"',),
        empty="No contingency analysis was evaluated in this run.")
    page.section("Contingencies with the most findings over all planning cases")
    page.count_line("contingencies")
    page.table("ScriptedContingencyRanking", [
        ("No.", "{ScriptedContingencyRanking.rank}", 1.1, ()),
        ("Contingency", "{ScriptedContingencyRanking.contingency_name}", 15.6, ()),
        ("Findings (study time x element x criterion, every planning case)",
         "{ScriptedContingencyRanking.finding_count}", 10.0, ())])
    page.section("The most critical elements under contingencies over all planning cases")
    page.count_line("n1_elements")
    page.table("ScriptedContingencyElements", [
        ("No.", "{ScriptedContingencyElements.rank}", 1.1, ()),
        ("Element", "{ScriptedContingencyElements.element_name}\n{ScriptedContingencyElements.element_type} · "
                    "{ScriptedContingencyElements.criterion}", 4.6, ()),
        ("Status", "{ScriptedContingencyElements.status}", 2.4,
         violation_conditions("ScriptedContingencyElements.violation")),
        ("Findings", "{ScriptedContingencyElements.findings_text}", 4.4, ()),
        ("Cases", "{ScriptedContingencyElements.cases_text}", 3.6, ()),
        ("Worst finding", "{ScriptedContingencyElements.worst_text}", 6.8, ()),
        ("n-1 (reference)", "{ScriptedContingencyElements.reference_text}", 3.8, ())],
        filters=("ScriptedContingencyElements.shown == 1",))
    page.chapter("time", "When the network is critical: critical elements per n-1 study time and the most critical "
                         "n-0 violation episodes (consecutive time steps beyond the limit).")
    chart_band(page.band("main", "11_Time.pg", "TimeCourse_Band"), 6.5)
    page.section("The most critical n-0 violation episodes of REF and the planning cases")
    page.count_line("episodes")
    _episodes(page, complete=False)


def _episodes(page, complete):
    page.table("ScriptedEpisodeRanking", [
        ("No.", "{ScriptedEpisodeRanking.rank}", 1.1, ()),
        ("Case", "{ScriptedEpisodeRanking.case_name}", 3.6, ()),
        ("Element", "{ScriptedEpisodeRanking.element_name}\n{ScriptedEpisodeRanking.element_type} · "
                    "{ScriptedEpisodeRanking.criterion}", 4.6, ()),
        ("Status", "{ScriptedEpisodeRanking.status}", 2.4, violation_conditions("ScriptedEpisodeRanking.violation")),
        ("Period", "{ScriptedEpisodeRanking.period_text}", 5.4, ()),
        ("Duration", "{ScriptedEpisodeRanking.duration_text}", 1.9, ()),
        ("Peak", "{ScriptedEpisodeRanking.peak_text}", 4.1, ()),
        ("Against REF", "{ScriptedEpisodeRanking.change_text}", 3.6, ())],
        filters=() if complete else ("ScriptedEpisodeRanking.shown == 1",))


def quality(page):
    page.chapter("effectiveness", "Did each planned outage take effect in its window, and does it last beyond it? "
                                  "Checked from the loading of its components (indirect, no switching state read).")
    page.table("ScriptedOutageEffects", [
        ("Planning case", "{ScriptedOutageEffects.case_name}", 3.6, ()),
        ("Planned outage", "{ScriptedOutageEffects.outage_name}", 4.4, ()),
        ("Window", "{ScriptedOutageEffects.window_text}", 4.4, ()),
        ("Check", "{ScriptedOutageEffects.status}", 2.4, violation_conditions("ScriptedOutageEffects.violation")),
        ("Evidence", "{ScriptedOutageEffects.evidence}", 7.6, ()),
        ("After the window", "{ScriptedOutageEffects.after_text}", 4.3, ())],
        empty="No outage effect was checked (no planning case with a QDS result and a reference).")
    page.chapter("quality", "Requested against calculated study times, contingencies and result cells, and the model "
                            "and run checks that did not pass; quality statuses never count as OK.")
    page.band("main", "03_Quality.pg", "Coverage_HeaderBand")
    page.band("main", "03_Quality.pg", "Coverage_DataBand")
    page.band("main", "03_Quality.pg", "CoverageNone_Band")
    page.section("Model and run checks that did not pass")
    page.count_line("checks")
    page.table("ScriptedModelQuality", [
        ("Check", "{ScriptedModelQuality.check_name}", 6.4, ()),
        ("Status", "{ScriptedModelQuality.status}", 2.4, [condition("ScriptedModelQuality.status", "FAIL", "red"),
                                                          condition("ScriptedModelQuality.status", "WARNING", "amber")]),
        ("Details", "{ScriptedModelQuality.message}", 13.8, ()),
        ("Equipment", "{ScriptedModelQuality.affected_element}", 4.1, ())],
        filters=('ScriptedModelQuality.status != "PASS"',))


def method(page):
    page.chapter("method", "How the figures are formed, where every figure comes from and what the run cost.")
    for text in METHOD_TEXT:
        page.paragraph(text)
    page.section("Result objects in PowerFactory")
    page.band("detail", "14_Provenance.pg", "Provenance_HeaderBand")
    page.band("detail", "14_Provenance.pg", "Provenance_DataBand")
    page.paragraph(EVIDENCE_ADDITION)
    page.section("Settings that are not the Outage Assessment default")
    page.count_line("settings")
    page.table("ScriptedAssessmentSettings", [
        ("Section", "{ScriptedAssessmentSettings.section}", 3.2, ()),
        ("Setting", "{ScriptedAssessmentSettings.label}", 9.0, ()),
        ("Value", "{ScriptedAssessmentSettings.value_text}", 7.3, ()),
        ("Unit", "{ScriptedAssessmentSettings.unit}", 2.2, ()),
        ("Origin", "{ScriptedAssessmentSettings.origin}", 2.6, ()),
        ("Status", "{ScriptedAssessmentSettings.status}", 2.4, ())],
        filters=('ScriptedAssessmentSettings.origin != "{}"'.format(gl.SOURCE_OUTAGE_ASSESSMENT),))
    page.section("Performance of the run")
    page.table("ScriptedPerformance", [
        ("Section", "{ScriptedPerformance.section}", 3.0, ()),
        ("Item", "{ScriptedPerformance.item}", 7.7, ()),
        ("Value", "{ScriptedPerformance.value_text}", 6.5, ()),
        ("Measured / source", "{ScriptedPerformance.note}", 9.5, ())])


def register_elements(page):
    page.chapter("registers", "Complete lists behind the rankings and totals of the decision report; printed only in "
                              "the detailed profile.")
    page.section("Lines and transformers over their limit in REF or a case (complete)", bookmark=True)
    _ranking(page, "thermal", complete=True)
    page.section("Nodes outside their voltage band in REF or a case (complete)", bookmark=True)
    _ranking(page, "voltage", complete=True)
    page.section("Intensity per planning case and element (complete)", bookmark=True)
    page.table("ScriptedIntensity", [
        ("Planning case", "{ScriptedIntensity.case_name}", 3.8, ()),
        ("Element", "{ScriptedIntensity.element_name}", 4.8, violation_conditions("ScriptedIntensity.violation")),
        ("Grid / station", "{ScriptedIntensity.location_text}", 4.6, ()),
        ("Criterion", "{ScriptedIntensity.criterion}", 2.6, ()),
        ("REF", "{ScriptedIntensity.ref_text}", 2.6, ()),
        ("Case", "{ScriptedIntensity.case_text}", 2.6, ()),
        ("Change", "{ScriptedIntensity.delta_text}", 3.0, ()),
        ("Hours beyond", "{ScriptedIntensity.hours_text}", 2.7, ())],
        empty="No element lies beyond its limit in any assessed case.")
    page.section("Margins of the elements close to or beyond their limit, per planning case (complete)", bookmark=True)
    page.table("ScriptedMargins", [
        ("Planning case", "{ScriptedMargins.case_name}", 3.6, ()),
        ("Element", "{ScriptedMargins.element_name}", 4.6, ()),
        ("Grid / station", "{ScriptedMargins.location_text}", 4.2, ()),
        ("Type", "{ScriptedMargins.element_type}", 1.9, ()),
        ("Criterion", "{ScriptedMargins.criterion}", 2.2, ()),
        ("REF", "{ScriptedMargins.ref_text}", 2.2, ()),
        ("Case", "{ScriptedMargins.case_text}", 2.2, ()),
        ("Change", "{ScriptedMargins.change_text}", 2.2, ()),
        ("Time", "{ScriptedMargins.time_text}", 2.0, ()),
        ("Status", "{ScriptedMargins.status}", 1.6, violation_conditions("ScriptedMargins.violation"))],
        empty="No element comes close to its limit.")


def register_contingencies(page):
    page.section("Elements with n-1 findings over all planning cases (complete)", bookmark=True)
    page.table("ScriptedContingencyElements", [
        ("No.", "{ScriptedContingencyElements.rank}", 1.1, ()),
        ("Element", "{ScriptedContingencyElements.element_name}\n{ScriptedContingencyElements.element_type} · "
                    "{ScriptedContingencyElements.criterion}", 4.6, ()),
        ("Status", "{ScriptedContingencyElements.status}", 2.4,
         violation_conditions("ScriptedContingencyElements.violation")),
        ("Findings", "{ScriptedContingencyElements.findings_text}", 4.4, ()),
        ("Cases", "{ScriptedContingencyElements.cases_text}", 3.6, ()),
        ("Worst finding", "{ScriptedContingencyElements.worst_text}", 6.8, ()),
        ("n-1 (reference)", "{ScriptedContingencyElements.reference_text}", 3.8, ())],
        empty="No contingency analysis was evaluated in this run.")
    page.section("Critical elements per planning case", bookmark=True)
    page.bands("main", "09_Critical.pg")
    page.section("Every contingency with findings, per planning case", bookmark=True)
    page.bands("detail", "10_Contingencies.pg")
    page.section("Single n-1 findings", bookmark=True)
    page.bands("detail", "11_Events.pg")
    page.section("n-1 violation episodes", bookmark=True)
    page.bands("detail", "12_Episodes.pg")


def register_time(page):
    page.section("n-0 violation episodes of REF and the planning cases (complete)", bookmark=True)
    _episodes(page, complete=True)
    page.note("ScriptedEpisodeRanking", "No limit is violated in REF or in any case.")
    page.section("Critical elements and contingencies per study time and planning case", bookmark=True)
    root = page_root("main", "11_Time.pg")
    for item in root.find("Components"):
        if item.tag.startswith("TimeMatrix") or item.tag == "TimeNone_Band":
            page.band("main", "11_Time.pg", item.tag)


def register_records(page):
    page.section("Planning cases and their definition", bookmark=True)
    page.bands("main", "05_Casedef.pg")
    page.section("Monitored and critical elements per grid, voltage level and class", bookmark=True)
    for tag in ("Scope_HeaderBand", "Scope_DataBand", "ScopeNone_Band"):
        page.band("detail", "02_Scope.pg", tag)
    page.section("Every model and run check", bookmark=True)
    for tag in ("Quality_HeaderBand", "Quality_DataBand"):
        page.band("main", "03_Quality.pg", tag)
    page.section("Quality findings of the n-1 evaluation", bookmark=True)
    for tag in ("QualityRegister_HeaderBand", "QualityRegister_DataBand", "QualityRegisterNone_Band"):
        page.band("detail", "13_Qualityregister.pg", tag)
    page.section("Every setting of the run", bookmark=True)
    for tag in ("Settings_HeaderBand", "Settings_DataBand"):
        page.band("detail", "14_Provenance.pg", tag)
    page.section("Calculation runs", bookmark=True)
    page.bands("tables", "10_Evidence.pg")


def register_method(page):
    page.section("Method details", bookmark=True)
    page.bands("tables", "11_Method.pg")
    page.bands("detail", "15_Method.pg")
    for text in METHOD_ADDITIONS:
        page.paragraph(text)


# (file stem, page function, chapter whose page it is when it prints only in some profiles, goes on on the sheet of
# the page before): the page files of MASTER_GRIDLENS in report order. A page file holds one or more chapters; the
# twelve chapters of the decision report fill the first eight files and follow each other without an empty rest of a
# sheet from the state matrix on. The technical registers start on a sheet of their own.
PAGE_PLAN = (
    ("00_Cover", cover, None, False),
    ("01_Summary", summary, None, False),
    ("02_Matrix", matrix, None, True),
    ("03_Cases", cases, None, True),
    ("04_Assessment", assessment, None, True),
    ("05_Contingency", contingency, None, True),
    ("06_Quality", quality, None, True),
    ("07_Method", method, None, True),
    ("20_Registerelements", register_elements, "registers", False),
    ("21_Registercontingencies", register_contingencies, "registers", True),
    ("22_Registertime", register_time, "registers", True),
    ("23_Registerrecords", register_records, "registers", True),
    ("24_Registermethod", register_method, "registers", True),
)
# 7.3 pages no band of which MASTER_GRIDLENS uses, with the reason (the fields they print and where they went).
DROPPED = (
    ("main", "00_Cover.pg", "one cover for the one report (cover band of the tabular report)",
     "ein Deckblatt für den einen Bericht (Deckblatt des Tabellenberichts)"),
    ("detail", "00_Cover.pg", "one cover for the one report (cover band of the tabular report)",
     "ein Deckblatt für den einen Bericht (Deckblatt des Tabellenberichts)"),
    ("main", "01_Contents.pg", "contents built from ScriptedChapters on the cover page",
     "Inhaltsverzeichnis aus ScriptedChapters auf der Deckblattseite"),
    ("detail", "01_Contents.pg", "contents built from ScriptedChapters on the cover page",
     "Inhaltsverzeichnis aus ScriptedChapters auf der Deckblattseite"),
    ("tables", "01_Contents.pg", "contents built from ScriptedChapters on the cover page",
     "Inhaltsverzeichnis aus ScriptedChapters auf der Deckblattseite"),
    ("main", "06_Reference.pg", "the reference network is assessed once in the state matrix; its single findings are "
     "in the element rankings and registers", "das Referenznetz wird einmal in der Zustandsmatrix bewertet; seine "
     "Einzelbefunde stehen in den Ranglisten und Registern"),
    ("detail", "04_Basefindings.pg", "the reference network is assessed once in the state matrix; its single findings "
     "are in the element rankings and registers", "das Referenznetz wird einmal in der Zustandsmatrix bewertet; seine "
     "Einzelbefunde stehen in den Ranglisten und Registern"),
    ("main", "07_Comparison.pg", "the case summary (Scenario Comparison) and the thermal and voltage totals hold the "
     "same figures per case", "Fallübersicht (Szenariovergleich) und thermische und Spannungssummen enthalten dieselben "
     "Kennzahlen je Fall"),
    ("main", "08_Metrics.pg", "the case summary (Scenario Comparison) holds the same figures per case",
     "die Fallübersicht (Szenariovergleich) enthält dieselben Kennzahlen je Fall"),
    ("main", "12_Evidence.pg", "result objects and settings are under Methodology and Evidence and in the registers",
     "Ergebnisobjekte und Einstellungen stehen unter Methodik und Nachweis und in den Registern"),
    ("detail", "03_Register.pg", "the planned outages with their windows are under Planned Outages",
     "die geplanten Ausfälle mit ihren Fenstern stehen unter Geplante Ausfälle"),
    ("detail", "05_Lines.pg", "condensed into the n-1 element ranking; per case in the critical elements register",
     "verdichtet in der n-1-Rangliste; je Fall im Register der kritischen Betriebsmittel"),
    ("detail", "06_Transformers.pg", "condensed into the n-1 element ranking; per case in the critical elements "
     "register", "verdichtet in der n-1-Rangliste; je Fall im Register der kritischen Betriebsmittel"),
    ("detail", "07_Voltagelow.pg", "condensed into the n-1 element ranking; per case in the critical elements register",
     "verdichtet in der n-1-Rangliste; je Fall im Register der kritischen Betriebsmittel"),
    ("detail", "08_Voltagehigh.pg", "condensed into the n-1 element ranking; per case in the critical elements "
     "register", "verdichtet in der n-1-Rangliste; je Fall im Register der kritischen Betriebsmittel"),
    ("detail", "09_Classification.pg", "the classes per element are in the n-1 element ranking and the critical "
     "elements register", "die Klassen je Betriebsmittel stehen in der n-1-Rangliste und im Register der kritischen "
     "Betriebsmittel"),
    ("detail", "16_Appendix.pg", "the most loaded lines per case are in the element ranking and the case summary",
     "die am höchsten belasteten Leitungen je Fall stehen in der Rangliste und der Fallübersicht"),
    ("detail", "17_Appa.pg", "lines over their limit: element ranking and intensity register",
     "Leitungen über der Grenze: Rangliste und Intensitätsregister"),
    ("detail", "18_Appb.pg", "transformers over their limit: element ranking and intensity register",
     "Transformatoren über der Grenze: Rangliste und Intensitätsregister"),
    ("detail", "19_Appc.pg", "nodes outside their band: element ranking and intensity register",
     "Knoten außerhalb des Bandes: Rangliste und Intensitätsregister"),
    ("tables", "04_Outages.pg", "the planned outages with their windows are under Planned Outages",
     "die geplanten Ausfälle mit ihren Fenstern stehen unter Geplante Ausfälle"),
    ("tables", "05_Lines.pg", "lines over their limit: element ranking and intensity register",
     "Leitungen über der Grenze: Rangliste und Intensitätsregister"),
    ("tables", "06_Transformers.pg", "transformers over their limit: element ranking and intensity register",
     "Transformatoren über der Grenze: Rangliste und Intensitätsregister"),
    ("tables", "07_Voltages.pg", "nodes outside their band: element ranking and intensity register",
     "Knoten außerhalb des Bandes: Rangliste und Intensitätsregister"),
    ("tables", "08_Episodes.pg", "the n-0 episodes are in the episode ranking and its register",
     "die n-0-Episoden stehen in der Episodenrangliste und ihrem Register"),
    ("tables", "09_Quality.pg", "the checks are under Calculation Quality and in the registers",
     "die Prüfungen stehen unter Berechnungsqualität und in den Registern"),
)
# The methodology of the decision report, one paragraph each; the 7.3 method pages and METHOD_ADDITIONS are the
# method details of the registers.
METHOD_TEXT = (
    "States. REF is the quasi-dynamic simulation (QDS) of the network without the planned outages (only fixed "
    "background outages). A planning case is the same QDS with its planned outages active in their windows (n-0'). "
    "n-1 and (n-1)' are the contingency analyses of REF and of the case at the study times in the outage windows. "
    "Every state is assessed on its own against the limits; n-0 and n-1 use other time points and are read side by "
    "side, never as a change.",
    "Classification. A case is compared with REF at the same time steps inside its outage windows: NEW (only the case "
    "violates the limit), WORSENED (both, the case by more than the tolerance), PRE-EXISTING (both, within the "
    "tolerance), IMPROVED and RESOLVED. (n-1)' is compared with n-1 for the same study time, contingency, element, "
    "criterion and phase. Elements count distinct equipment, findings count study time x contingency x element x "
    "criterion.",
    "Intensity and margins. Overload intensity is the sum of (loading - limit) x hours over the time steps beyond the "
    "limit, in %-points x hours (PP·h); voltage intensity is formed the same way below and above the band, in p.u.·h. "
    "The thermal margin is the limit minus the highest loading, the voltage margins the distance of the extreme "
    "voltages to the band. Both rank findings; neither is a thermal model.",
    "Rankings. A ranking puts what the planned outages cause (NEW, WORSENED) before what is there already, then the "
    "largest intensity or violation first. Every ranking is published complete; this report shows its first rows "
    "(setting 'Rows of the Top-N lists') and says how many there are. The detailed profile prints every list in full; "
    "the complete time series stay in the PowerFactory result objects named below.",
    "Colours and limits. Red: caused by the planned outages or a margin turning negative; amber: violations already "
    "in REF and quality restrictions; grey: not evaluated or not requested. A technical pre-assessment, no operational "
    "release: values and time steps without a result are not yet assessed as gaps (they are counted under Calculation "
    "Quality), and the effect of a planned outage is checked indirectly from the loading of its components.",
)


ADOPTED = ROOT / "designer" / "pages"
STATE = ROOT / "designer" / "build-state.json"


def adopted(stem):
    """The page saved from the designer and adopted as the leading source of `stem`, or None."""
    path = ADOPTED / (stem + ".pg")
    return ET.parse(path).getroot() if path.is_file() else None


def build_pages():
    """[(file name, page root, Builder or None)] of every page file in report order."""
    pages = []
    for stem, build, only, continues in PAGE_PLAN:
        own = adopted(stem)
        if own is not None:
            # A page changed in the designer and adopted with --adopt: it is taken as it is.
            pages.append((stem + ".pg", own, None))
            continue
        page = Builder(stem)
        build(page)
        pages.append((stem + ".pg", page.finish(only, continues), page))
    return pages


TYPES = {"string": "System.String", "integer": "System.Int32", "number": "System.Double"}


def dictionary_for(base, legacy=False):
    """The dictionary of a report, from the data contract of main.py (TABLES, TABLE_INFO, DESIGNER_SOURCES).

    `base` is the report's present dictionary: its database entry, the key of every source it already has and,
    for a 7.3 report, its SQL are kept, so the designer sees the same sources it knows. MASTER_GRIDLENS reads every
    table of the contract with the order of TABLE_INFO, plus the extra sources of DESIGNER_SOURCES. A 7.3 report
    (`legacy`) reads only the tables of contract 7.3: it then works with every script that publishes contract 7.3
    or later, because a later contract only adds tables.
    """
    root = ET.parse(base).getroot()
    sources = root.find("DataSources")
    existing = {source.tag: source for source in sources}
    template = existing["ScriptedModelQuality"]
    tables = dict(gl.TABLES)
    wanted = [(name, name, gl.TABLE_INFO[name][1]) for name in tables
              if not legacy or gl.TABLE_INFO[name][0] == gl.LEGACY_CONTRACT]
    wanted = [(name, table, order, None) for name, table, order in wanted]
    if not legacy:
        wanted += [(name, table, order, where) for name, (table, order, where) in sorted(gl.DESIGNER_SOURCES.items())]
    elements = []
    for name, table, order, where in wanted:
        element = copy.deepcopy(existing.get(name, template))
        element.tag = name
        element.find("Alias").text = element.find("Name").text = name
        if name not in existing:
            element.find("Key").text = hashlib.md5(name.encode("utf-8")).hexdigest()
        if not legacy or name not in existing:
            element.find("SqlCommand").text = 'SELECT * FROM "{}"'.format(table) + (" WHERE " + where if where else "") + (
                " ORDER BY " + order if order else "")
        set_list(element, "Columns", ["{},{}".format(field, TYPES[kind]) for field, kind in tables[table]])
        elements.append(element)
    sources.clear()
    sources.attrib = {"isList": "true", "count": str(len(elements))}
    for ref, element in enumerate(elements, 2):
        element.set("Ref", str(ref))
        sources.append(element)
    return root


DOC_WORDS = {
    "de": {"title": "Seiten von MASTER_GRIDLENS", "path": ROOT / "docs" / "de" / "BERICHTSSEITEN.md",
           "intro": "Erzeugt von `ui/build_master_gridlens.py` aus seinem Seitenplan; nicht von Hand bearbeiten. "
                    "Englisch: [../REPORT_PAGES.md](../REPORT_PAGES.md). Konzept und Gestaltungsstandard: "
                    "[BERICHTSKONZEPT.md](BERICHTSKONZEPT.md).",
           "pages": "Seitendateien", "head": ("Datei", "Kapitel", "Profil", "Bänder aus 7.3", "Datenquellen",
                                              "Native Prüfung"),
           "native": "offen", "every": "jedes", "only": "nur detailed", "none": "nur Bausteine",
           "fate": "Verbleib jeder 7.3-Seite", "fate_head": ("Bericht", "Seite", "in MASTER_GRIDLENS"),
           "left": "entfällt: ", "bands": "Bänder in ", "reports": {"main": "Haupt", "detail": "Detail",
                                                                    "tables": "Tabellen"}},
    "en": {"title": "Pages of MASTER_GRIDLENS", "path": ROOT / "docs" / "REPORT_PAGES.md",
           "intro": "Generated by `ui/build_master_gridlens.py` from its page plan; do not edit by hand. German: "
                    "[de/BERICHTSSEITEN.md](de/BERICHTSSEITEN.md). Concept and design standard: "
                    "[REPORT_CONCEPT.md](REPORT_CONCEPT.md).",
           "pages": "Page files", "head": ("File", "Chapters", "Profile", "Bands from 7.3", "Data sources",
                                           "Native check"),
           "native": "open", "every": "every", "only": "detailed only", "none": "components only",
           "fate": "Where every 7.3 page went", "fate_head": ("Report", "Page", "in MASTER_GRIDLENS"),
           "left": "left out: ", "bands": "bands in ", "reports": {"main": "main", "detail": "detail",
                                                                   "tables": "tables"}},
}


def page_documents(pages):
    """The page list of MASTER_GRIDLENS in German and English: chapters, profile, 7.3 bands, sources."""
    out = {}
    for language, w in DOC_WORDS.items():
        rows = []
        fate = {}
        for (_stem, _build, only, _continues), (name, root, page) in zip(PAGE_PLAN, pages):
            used = sorted({element.text for element in root.iter("DataSourceName") if element.text} |
                          set(re.findall(r"\{(Scripted[A-Za-z]+)\.", ET.tostring(root, encoding="unicode"))))
            taken = sorted(set(page.used)) if page is not None else []
            for report, source in taken:
                fate.setdefault((report, source), []).append(name)
            chapters = ", ".join(CHAPTER_TITLES[chapter] for chapter in page.chapters) if page is not None else "-"
            rows.append((name, chapters or "-", w["only"] if only else w["every"],
                         ", ".join("{} {}".format(w["reports"][report], source) for report, source in taken)
                         or w["none"], ", ".join(used), w["native"]))
        texts = {key: w["bands"] + ", ".join(names) for key, names in fate.items()}
        for report, source, reason_en, reason_de in DROPPED:
            texts[(report, source)] = w["left"] + (reason_de if language == "de" else reason_en)
        every = sorted((report, path.name) for report, folder in SOURCES.items() for path in folder.glob("*.pg"))
        lines = ["# " + w["title"], "", w["intro"], "", "## " + w["pages"], ""]
        lines += ["| " + " | ".join(w["head"]) + " |", "|" + "---|" * len(w["head"])]
        lines += ["| " + " | ".join(cell.replace("|", "\\|") for cell in row) + " |" for row in rows]
        lines += ["", "## " + w["fate"], "", "| " + " | ".join(w["fate_head"]) + " |", "|---|---|---|"]
        lines += ["| {} | {} | {} |".format(w["reports"][report], name, texts.get((report, name), "?"))
                  for report, name in every]
        out[w["path"]] = "\n".join(lines) + "\n"
    return out


def files():
    out = {TARGET / "MASTER_GRIDLENS.dct": serialize(dictionary_for(TARGET / "MASTER_GRIDLENS.dct"))}
    pages = build_pages()
    out.update((TARGET / name, serialize(root)) for name, root, _page in pages)
    out.update(page_documents(pages))
    # The 7.3 reports keep the tables of contract 7.3; their pages stay as they are.
    for folder in SOURCES.values():
        path = next(folder.glob("*.dct"))
        out[path] = serialize(dictionary_for(path, legacy=True))
    return out


def render(out, profile, payload_profile):
    sys.path.insert(0, str(ROOT / "ui"))
    import render_demo
    render_demo.gl.activate_settings({"report_profile": profile})
    payload = render_demo.build(payload_profile)
    render_demo.gl.reset_settings()
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    data = out / "master.xml"
    render_demo.write_data(payload, TARGET, data)
    command = ["dotnet", "run", "-c", "Release", "--", str(TARGET), str(data), str(out), "--full", "--compile",
               "--dump", "--layout", "--double-pass", "--mark", render_demo.MARK]
    done = subprocess.run(command, cwd=ROOT / "ui" / "stimulsoft_harness", capture_output=True, text=True)
    print("\n".join(line for line in done.stdout.splitlines() if "trial" not in line.lower()) or done.stderr)
    return done.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--render", metavar="DIR")
    parser.add_argument("--profile", default=gl.PROFILE_COMPACT, choices=[value for value, _ in gl.REPORT_PROFILE_CHOICES])
    parser.add_argument("--payload", default="standard")
    parser.add_argument("--adopt", metavar="STEM", action="append", help="keep a page changed in the designer")
    parser.add_argument("--force", action="store_true", help="overwrite pages changed by hand")
    args = parser.parse_args()
    for stem in args.adopt or ():
        adopt(stem)
    if args.render:
        return render(args.render, args.profile, args.payload)
    wanted = files()
    if args.check:
        stale = [str(path.relative_to(ROOT)) for path, text in wanted.items()
                 if not path.is_file() or path.read_text(encoding="utf-8") != text]
        extra = [path.name for path in TARGET.glob("*") if path not in wanted] if TARGET.is_dir() else []
        missing_fate = [line for text in wanted.values() if isinstance(text, str) for line in text.splitlines()
                        if line.endswith("| ? |")]
        extra += missing_fate
        if stale or extra:
            print("out of date: " + ", ".join(stale + extra) + " (run python3 ui/build_master_gridlens.py)")
            return 1
        return 0
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.is_file() else {}
    edited = edited_by_hand(wanted, state)
    if edited and not args.force:
        print("not written: changed since the last build, probably in the designer: " + ", ".join(edited))
        print("Keep a page with --adopt STEM (it becomes the leading source in designer/pages/), or overwrite "
              "with --force.")
        return 3
    TARGET.mkdir(exist_ok=True)
    for path, text in wanted.items():
        path.write_text(text, encoding="utf-8")
    STATE.write_text(json.dumps({str(path.relative_to(ROOT)): digest(text) for path, text in sorted(wanted.items())},
                                indent=1) + "\n", encoding="utf-8")
    print("wrote {} files ({} pages)".format(len(wanted), len(PAGE_PLAN)))
    return 0


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def edited_by_hand(wanted, state):
    """Files that differ from what the build would write and from what it wrote last: changed by hand."""
    edited = []
    for path, text in wanted.items():
        key = str(path.relative_to(ROOT))
        if path.is_file() and key in state:
            current = path.read_text(encoding="utf-8")
            if current != text and digest(current) != state[key]:
                edited.append(key)
    return edited


def adopt(stem):
    """Make the page `stem` as it lies in designer-pages/MASTER_GRIDLENS the leading source of that page."""
    if stem not in {plan[0] for plan in PAGE_PLAN}:
        raise SystemExit("no page {} in the page plan".format(stem))
    ADOPTED.mkdir(parents=True, exist_ok=True)
    source = TARGET / (stem + ".pg")
    ET.parse(source)
    (ADOPTED / source.name).write_text(source.read_text(encoding="utf-8-sig"), encoding="utf-8")
    print("adopted {} as designer/pages/{}".format(source.name, source.name))


if __name__ == "__main__":
    sys.exit(main())
