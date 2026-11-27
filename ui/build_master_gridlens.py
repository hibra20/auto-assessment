"""Build the central modular report designer-pages/MASTER_GRIDLENS (development tool, not part of the delivery).

    python3 ui/build_master_gridlens.py [--check] [--render DIR [--profile NAME] [--payload PROFILE]]

MASTER_GRIDLENS replaces the three 7.3 reports (main, detail, tables) with one report of 26 logical chapters
(REPORT_CHAPTERS in main.py) on 32 pages. Every page of the 7.3 reports is taken over, merged into a chapter or left
out because another page prints the same fields (PAGE_PLAN, DROPPED); the new chapters are built from the bands the
7.3 reports already use. The 7.3 folders are only read; they stay as they are until MASTER_GRIDLENS is validated
in PowerFactory.

What every page gets:
- one page header and footer: Study, Model, Run from ScriptedPageHeader (a one-row table no band runs through, so
  they are filled on every sheet), the template, contract and publisher version, "Page n of m";
- the chapter title as bookmark (PDF outline) and an AddAnchor call, so the contents list (ScriptedChapters) links
  to the chapter and names its page (GetAnchorPageNumber);
- for a chapter that is not mandatory, a page event that skips the page when the chosen report profile leaves the
  chapter out (ScriptedPageHeader.included_chapters);
- component names unique in the whole report (prefix G<page>), Refs renumbered per file.

The dictionary is the 7.4 contract of main.py plus ScriptedContingencyEventRegister, a second source on the table
ScriptedContingencyEvents in register order (the detail report's order; the main report's ranking stays on
ScriptedContingencyEvents). The script also writes the 7.4 contract into the dictionaries of the three 7.3 reports.

--check tells whether the files are up to date (exit code 1 if not). --render renders the report locally with the
Stimulsoft harness from a fictitious payload of ui/render_demo.py; it is not the engine inside PowerFactory.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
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

REGISTER_SOURCE = "ScriptedContingencyEventRegister"
REGISTER_SQL = 'SELECT * FROM "ScriptedContingencyEvents" ORDER BY "case_order", "row_order"'
HEADER_LEFT = "NETWORK STATE AND PLANNED OUTAGE ANALYSIS"
HEADER_RIGHT = ("Study: {ScriptedPageHeader.study_name}  |  Model: {ScriptedPageHeader.model_name}  |  "
                "Run: {ScriptedPageHeader.run_id}")
FOOTER_LEFT = ("PRE-ASSESSMENT | NOT FOR OPERATIONAL USE  ·  {ScriptedPageHeader.template_version} · contract "
               "{ScriptedPageHeader.data_contract_version} · publisher {ScriptedPageHeader.publisher_version}")
FOOTER_RIGHT = "Page {PageNumber} of {TotalPageCount}"
CHAPTER_TITLES = {chapter: title for chapter, title, _level, _group in gl.REPORT_CHAPTERS}
CHAPTER_LEVELS = {chapter: level for chapter, _title, level, _group in gl.REPORT_CHAPTERS}

# (file stem, chapter, action, [(report, page file)]): the pages of MASTER_GRIDLENS in report order.
PAGE_PLAN = (
    ("00_Cover", "cover", "changed", [("tables", "00_Cover.pg")]),
    ("01_Contents", "contents", "new", []),
    ("02_Summary", "summary", "changed", [("main", "02_Overall.pg")]),
    ("03_Matrix", "matrix", "new", []),
    ("04_Scope", "scope", "taken over", [("detail", "02_Scope.pg")]),
    ("05_Outages", "outages", "merged", [("tables", "04_Outages.pg"), ("detail", "03_Register.pg")]),
    ("06_States", "states", "merged", [("main", "04_Cases.pg"), ("main", "05_Casedef.pg")]),
    ("07_Reference", "reference", "merged", [("main", "06_Reference.pg"), ("detail", "04_Basefindings.pg")]),
    ("08_Scenario", "scenario", "taken over", [("tables", "02_Casesummary.pg")]),
    ("09_Relative", "relative", "taken over", [("detail", "09_Classification.pg")]),
    ("10_Comparison", "comparison", "merged", [("main", "07_Comparison.pg"), ("main", "08_Metrics.pg"),
                                               ("tables", "03_Histograms.pg")]),
    ("11_Lines", "lines", "taken over", [("tables", "05_Lines.pg")]),
    ("12_Transformers", "transformers", "taken over", [("tables", "06_Transformers.pg")]),
    ("13_Voltages", "voltages", "taken over", [("tables", "07_Voltages.pg")]),
    # The complete n-1 registers (every contingency, every n-1 episode, every single finding) are the full
    # profile's technical appendix: on a large model they fill hundreds of sheets. Standard keeps the rankings.
    ("14_Contingency", "contingency", "taken over", [("main", "10_Contingency.pg")]),
    ("15_Intensity", "intensity", "new", []),
    ("16_Voltageintensity", "voltageintensity", "new", []),
    ("17_Margins", "margins", "new", []),
    ("18_Episodes", "episodes", "taken over", [("tables", "08_Episodes.pg")]),
    ("19_Time", "time", "taken over", [("main", "11_Time.pg")]),
    ("20_Effectiveness", "effectiveness", "new", []),
    ("21_Quality", "quality", "merged", [("main", "03_Quality.pg"), ("detail", "13_Qualityregister.pg")]),
    ("22_Performance", "performance", "new", []),
    ("23_Method", "method", "merged", [("tables", "11_Method.pg"), ("detail", "15_Method.pg")]),
    ("24_Evidence", "evidence", "merged", [("detail", "14_Provenance.pg"), ("tables", "10_Evidence.pg")]),
    ("25_Appendixcritical", "appendix", "taken over", [("main", "09_Critical.pg")]),
    ("26_Appendixlines", "appendix", "taken over", [("detail", "05_Lines.pg")]),
    ("27_Appendixtransformers", "appendix", "taken over", [("detail", "06_Transformers.pg")]),
    ("28_Appendixvoltagelow", "appendix", "taken over", [("detail", "07_Voltagelow.pg")]),
    ("29_Appendixvoltagehigh", "appendix", "taken over", [("detail", "08_Voltagehigh.pg")]),
    ("30_Appendixcontingencies", "appendix", "taken over", [("detail", "10_Contingencies.pg")]),
    ("31_Appendixepisodes", "appendix", "taken over", [("detail", "12_Episodes.pg")]),
    ("32_Appendixevents", "appendix", "taken over", [("detail", "11_Events.pg")]),
    ("33_Appendixcases", "appendix", "taken over", [("detail", "16_Appendix.pg")]),
)
# 7.3 pages MASTER_GRIDLENS does not take over, with the reason (checked: every field they print is printed by
# the named page; ui/inventory_designer_pages.py lists the fields per page).
DROPPED = (
    ("main", "00_Cover.pg", "one cover for the one report (00_Cover from the tabular report)",
     "ein Deckblatt für den einen Bericht (00_Cover aus dem Tabellenbericht)"),
    ("detail", "00_Cover.pg", "one cover for the one report (00_Cover from the tabular report)",
     "ein Deckblatt für den einen Bericht (00_Cover aus dem Tabellenbericht)"),
    ("main", "01_Contents.pg", "replaced by the contents list built from ScriptedChapters (01_Contents)",
     "ersetzt durch das Inhaltsverzeichnis aus ScriptedChapters (01_Contents)"),
    ("detail", "01_Contents.pg", "replaced by the contents list built from ScriptedChapters (01_Contents)",
     "ersetzt durch das Inhaltsverzeichnis aus ScriptedChapters (01_Contents)"),
    ("tables", "01_Contents.pg", "replaced by the contents list built from ScriptedChapters (01_Contents)",
     "ersetzt durch das Inhaltsverzeichnis aus ScriptedChapters (01_Contents)"),
    ("main", "12_Evidence.pg", "every field is printed by detail 14_Provenance (24_Evidence)",
     "jedes Feld druckt Detail 14_Provenance (24_Evidence)"),
    ("tables", "09_Quality.pg", "every field is printed by main 03_Quality (21_Quality)",
     "jedes Feld druckt Haupt 03_Quality (21_Quality)"),
    ("detail", "17_Appa.pg", "every field is printed by tables 05_Lines (11_Lines)",
     "jedes Feld druckt Tabellen 05_Lines (11_Lines)"),
    ("detail", "18_Appb.pg", "every field is printed by tables 06_Transformers (12_Transformers)",
     "jedes Feld druckt Tabellen 06_Transformers (12_Transformers)"),
    ("detail", "19_Appc.pg", "every field is printed by tables 07_Voltages (13_Voltages)",
     "jedes Feld druckt Tabellen 07_Voltages (13_Voltages)"),
)
# Paragraphs the method chapter gets for the 7.4 figures (one text band each).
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
    "The report profile (compact, standard, full, custom) only chooses the chapters: the assessment and every "
    "figure are the same in every profile, and the mandatory chapters always print.",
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


TEMPLATE = page_root("tables", "09_Quality.pg")
METHOD = page_root("tables", "11_Method.pg")
HISTOGRAMS = page_root("tables", "03_Histograms.pg")


def band_of(root, name):
    found = root.find("Components/" + name)
    if found is None:
        raise KeyError(name)
    return found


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
    """One page of MASTER_GRIDLENS, from 7.3 pages (taken over, merged) or from their bands (new)."""

    def __init__(self, stem, chapter):
        self.stem, self.chapter = stem, chapter
        self.name = "Page" + stem[3:]
        self.prefix = "G{}_".format(stem[:2])
        self.parts = 0
        self.root = None
        self.y = 2.2

    # -- pages taken over or merged -------------------------------------------------------------------------------
    def take(self, report, name):
        """The first page of the chapter, or its content bands appended to it (merge)."""
        source = page_root(report, name)
        self.parts += 1
        prefix = "{}{}".format(self.prefix, "ABCDEFGH"[self.parts - 1])
        if report == "detail":
            text = ET.tostring(source, encoding="unicode")
            text = text.replace(">ScriptedContingencyEvents<", ">{}<".format(REGISTER_SOURCE)).replace(
                "ScriptedContingencyEvents.", REGISTER_SOURCE + ".")
            source = ET.fromstring(text)
        rename(source, prefix + "_")
        if self.root is None:
            self.root = source
            self.y = self._bottom()
            return
        offset = max_ref(self.root)
        container = self.root.find("Components")
        footer = next(item for item in container if item.get("type") == "PageFooterBand")
        for band in list(source.find("Components")):
            if band.get("type") in ("PageHeaderBand", "PageFooterBand"):
                continue
            fragment = copy.deepcopy(band)
            offset_refs(fragment, offset)
            if fragment.tag.endswith("_TitleBand"):
                # The merged page's title stays as a section heading; the chapter keeps one bookmark.
                for item in fragment.iter("Bookmark"):
                    item.text = ""
            values = rectangle(fragment)
            rectangle(fragment, y=self.y + 0.4)
            self.y += 0.4 + values[3]
            container.insert(list(container).index(footer), fragment)
        self._count()

    def _bottom(self):
        return max(sum(float(value) for value in item.findtext("ClientRectangle").split(",")[1::2])
                   for item in self.root.find("Components") if item.get("type") != "PageFooterBand")

    def _count(self):
        container = self.root.find("Components")
        container.attrib = {"isList": "true", "count": str(len(container))}

    # -- new pages ------------------------------------------------------------------------------------------------
    def new(self, subtitle):
        """An empty page with the frame of the tabular report and a title band."""
        self.root = copy.deepcopy(TEMPLATE)
        container = self.root.find("Components")
        bands = [band_of(TEMPLATE, "BandPageHeader_Quality"), band_of(TEMPLATE, "quality_TitleBand"),
                 band_of(TEMPLATE, "BandPageFooter_Quality")]
        container.clear()
        for band in bands:
            container.append(copy.deepcopy(band))
        rename(self.root, self.prefix + "N_")
        title = next(item for item in container if item.tag.endswith("_TitleBand"))
        set_text(child(title, "quality_Subtitle"), subtitle)
        self.y = 4.45
        self._count()
        return self

    def add(self, fragment, source=None):
        """A copy of a 7.3 band as the next band of a new page; Refs and names made unique."""
        self.parts += 1
        element = copy.deepcopy(fragment)
        rename(element, "{}{}_".format(self.prefix, self.parts))
        offset_refs(element, max_ref(self.root))
        if source:
            element.find("DataSourceName").text = source
        values = rectangle(element)
        rectangle(element, y=self.y + 0.4)
        self.y += 0.4 + values[3]
        container = self.root.find("Components")
        footer = next(item for item in container if item.get("type") == "PageFooterBand")
        container.insert(list(container).index(footer), element)
        self._count()
        return element

    def paragraph(self, text):
        band = self.add(band_of(METHOD, "MethodLevels_Band"), "ScriptedReportMeta")
        set_text(child(band, "MethodLevels_Text"), text)
        return band

    def subheading(self, text):
        band = self.add(band_of(TEMPLATE, "Quality_SubheadingBand"))
        set_text(child(band, "Quality_SubheadingText"), text)
        return band

    def note(self, table, text, source=None):
        """The 'no data' line, printed when `table` (or `source`'s table) published no row."""
        band = self.add(band_of(HISTOGRAMS, "OverloadCountsNone_Band"), "ScriptedReportMeta")
        set_text(child(band, "OverloadCountsNone_Text"), text)
        set_list(band, "Filters", [encode('ScriptedReportMeta.empty_tables.Contains(",{},")'.format(table))])
        return band

    def table(self, source, columns, filters=(), empty=None):
        """A table of `columns` [(header, expression, width, conditions)] on `source`, built from the quality
        register's header and cell; the widths fill the page (26.7 cm). Without rows only the note prints."""
        if abs(sum(width for _h, _e, width, _c in columns) - 26.7) > 1e-6:
            raise ValueError("{}: columns are {} cm wide, not 26.7".format(source, sum(c[2] for c in columns)))
        head = self.add(band_of(TEMPLATE, "Quality_HeaderBand"))
        rows = self.add(band_of(TEMPLATE, "Quality_DataBand"), source)
        set_list(rows, "Filters", [encode(expression) for expression in filters])
        for band, kind in ((head, "H"), (rows, "C")):
            container = band.find("Components")
            cells = [item for item in container]
            template = next(item for item in cells if item.tag.endswith("Quality_{}0".format(kind)))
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
            self.note(source if source in dict(gl.TABLES) else "ScriptedContingencyEvents", empty)
        return head, rows

    def chart(self, title, source, argument, series, filters_table):
        """The histogram page's clustered column chart on `source` with `series` [(title, column)] (at most 3)."""
        band = self.add(band_of(HISTOGRAMS, "OverloadCountsChart_Band"), "ScriptedReportMeta")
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
        return band

    # -- every page -----------------------------------------------------------------------------------------------
    def finish(self):
        """Frame, title, bookmark, anchor, profile event, page name and guid of the finished page."""
        container = self.root.find("Components")
        header_template = band_of(METHOD, "BandPageHeader_Method")
        footer_template = band_of(METHOD, "BandPageFooter_Method")
        for kind, template in (("PageHeaderBand", header_template), ("PageFooterBand", footer_template)):
            old = next((item for item in container if item.get("type") == kind), None)
            if old is None and kind == "PageHeaderBand" and self.chapter == "cover":
                continue
            fresh = copy.deepcopy(template)
            rename(fresh, self.prefix + "F_")
            offset_refs(fresh, max_ref(self.root))
            if old is not None:
                rectangle(fresh, y=float(old.findtext("ClientRectangle").split(",")[1]))
                container[list(container).index(old)] = fresh
            else:
                container.insert(0 if kind == "PageHeaderBand" else len(container), fresh)
            if kind == "PageHeaderBand":
                set_text(child(fresh, "HeaderLeft_Method"), HEADER_LEFT)
                set_text(child(fresh, "HeaderRight_Method"), HEADER_RIGHT)
            else:
                set_text(child(fresh, "FooterLeft_Method"), FOOTER_LEFT)
                set_text(child(fresh, "FooterRight_Method"), FOOTER_RIGHT)
                rectangle(child(fresh, "FooterLeft_Method"), width=20.6)
                rectangle(child(fresh, "FooterRight_Method"), x=20.7, width=6)
        title = self._title_band()
        title_text = self._title_text(title)
        first = self.stem == FIRST_PAGE[self.chapter]
        if first:
            set_text(title_text, CHAPTER_TITLES[self.chapter] if self.chapter != "cover" else title_text.findtext("Text"))
        bookmark = CHAPTER_TITLES[self.chapter] if first else (title_text.findtext("Text") or "")
        set_tag(title_text, "Bookmark", bookmark)
        if first:
            event = title.find("BeforePrintEvent")
            if event is None:
                event = ET.Element("BeforePrintEvent")
                title.insert(0, event)
            event.text = 'AddAnchor("{}");'.format(self.chapter)
        if CHAPTER_LEVELS[self.chapter] != "mandatory":
            event = self.root.find("BeforePrintEvent")
            if event is None:
                event = ET.Element("BeforePrintEvent")
                self.root.insert(0, event)
            event.text = '{}.Skip = !ScriptedPageHeader.included_chapters.Contains(",{},");'.format(
                self.name, self.chapter)
        self.root.find("Name").text = self.name + ":Unit:Stimulsoft.Report.Units.StiCentimetersUnit"
        self.root.find("Guid").text = hashlib.md5(("MASTER_GRIDLENS/" + self.name).encode("utf-8")).hexdigest()
        self.root.text = None
        # Header text still reading ScriptedReportMeta (cover subtitle lines stay on it): only the header band moved.
        self._count()
        renumber(self.root)
        return self.root

    def _title_band(self):
        container = self.root.find("Components")
        return next((item for item in container if item.tag.endswith("_TitleBand") or item.tag.endswith("BandCover")),
                    None) or next(item for item in container if item.get("type") == "DataBand")

    def _title_text(self, band):
        found = components(band)
        return next((item for item in found if item.findtext("Bookmark") is not None),
                    None) or next((item for item in found if item.tag.endswith("Title")), found[0])


def renumber(root):
    """Refs 1, 2, 3 ... in document order, every reference mapped; the page itself stays 0."""
    mapping = {}
    for number, item in enumerate((item for item in root.iter() if item.get("Ref")), 1):
        mapping[item.get("Ref")] = str(number)
        item.set("Ref", str(number))
    for item in root.iter():
        if item.get("isRef") and item.get("isRef") != "0":
            item.set("isRef", mapping[item.get("isRef")])


FIRST_PAGE = {}
for _stem, _chapter, _action, _sources in PAGE_PLAN:
    FIRST_PAGE.setdefault(_chapter, _stem)


def contents(builder):
    builder.new("The chapters of the report profile {ScriptedPageHeader.report_profile}; select a chapter to go to it. "
                "Mandatory chapters print in every profile.")
    _head, rows = builder.table("ScriptedChapters", [
        ("No.", "{ScriptedChapters.number_text}", 1.6, ()),
        ("Chapter", "{ScriptedChapters.title}", 12.5, ()),
        ("Page", "{GetAnchorPageNumber(ScriptedChapters.chapter_id)}", 2.6, ()),
        ("Profile", "{ScriptedChapters.profile_text}", 10.0, ())],
        filters=('ScriptedChapters.included == "1"',))
    cell = next(item for item in components(rows) if item.findtext("Text") == "{ScriptedChapters.title}")
    set_tag(cell, "Hyperlink", "#{ScriptedChapters.title}")
    builder.paragraph("Chapters of other profiles are not printed and not listed; their data are published all the same "
                      "and the assessment is the same in every profile. Page numbers need the report property "
                      "NumberOfPass = DoublePass; 0 means it is not set.")


def summary_addition(builder):
    builder.subheading("Technical verdict per planning case (absolute and relative; no operational release)")
    builder.table("ScriptedStateMatrix", [
        ("Planning case", "{ScriptedStateMatrix.case_name}", 6.0, ()),
        ("n-0'", "{ScriptedStateMatrix.scenario_status}", 3.2, state_conditions("ScriptedStateMatrix.scenario_status")),
        ("(n-1)'", "{ScriptedStateMatrix.prime_status}", 3.2, state_conditions("ScriptedStateMatrix.prime_status")),
        ("Verdict", "{ScriptedStateMatrix.verdict_text}", 14.3, ())],
        empty="No planning case was assessed.")


def matrix(builder):
    builder.new("Four network states per planning case: each is assessed on its own (boxes); the arrows name what "
                "the planned outage and the contingencies change. Not an operational release.")
    band = builder.add(band_of(TEMPLATE, "Quality_DataBand"), "ScriptedStateMatrix")
    set_list(band, "Filters", [])
    rectangle(band, height=7.6)
    # One case is one block: it moves to the next sheet as a whole.
    set_tag(band, "CanBreak", "False")
    container = band.find("Components")
    template = next(item for item in container if item.tag.endswith("Quality_C0"))
    container.clear()
    source = "ScriptedStateMatrix"
    boxes = (  # (name, x, y, width, height, text, status field)
        ("Case", 0, 0, 26.7, 0.7, "{ScriptedStateMatrix.case_name}", None),
        ("Ref", 0, 0.9, 10.6, 2.0, "n-0 · REFERENCE NETWORK: {ScriptedStateMatrix.ref_status}\n"
         "{ScriptedStateMatrix.ref_text}", "ref_status"),
        ("Outage", 10.6, 0.9, 5.5, 2.0, "PLANNED OUTAGE ->\n{ScriptedStateMatrix.outage_change_text}", None),
        ("Scenario", 16.1, 0.9, 10.6, 2.0, "n-0' · PLANNING NETWORK: {ScriptedStateMatrix.scenario_status}\n"
         "{ScriptedStateMatrix.scenario_text}", "scenario_status"),
        ("RefDown", 0, 2.9, 10.6, 1.4, "CONTINGENCIES (n-0 above, n-1 below): {ScriptedStateMatrix.ref_vertical_text}", None),
        ("ScenarioDown", 16.1, 2.9, 10.6, 1.4, "CONTINGENCIES (n-0' above, (n-1)' below): {ScriptedStateMatrix.scenario_vertical_text}",
         None),
        ("Nminus", 0, 4.3, 10.6, 2.0, "n-1 · REFERENCE NETWORK WITH CONTINGENCIES: {ScriptedStateMatrix.nminus_status}\n"
         "{ScriptedStateMatrix.nminus_text}", "nminus_status"),
        ("Contingency", 10.6, 4.3, 5.5, 2.0, "PLANNED OUTAGE ->\n{ScriptedStateMatrix.contingency_change_text}", None),
        ("Prime", 16.1, 4.3, 10.6, 2.0, "(n-1)' · PLANNING NETWORK WITH CONTINGENCIES: "
         "{ScriptedStateMatrix.prime_status}\n{ScriptedStateMatrix.prime_text}", "prime_status"),
        ("Verdict", 0, 6.5, 26.7, 0.9, "{ScriptedStateMatrix.verdict_text}", None),
    )
    next_ref = max_ref(builder.root)
    for name, x, y, width, height, text, status in boxes:
        cell = copy.deepcopy(template)
        cell.tag = "{}Matrix{}".format(builder.prefix, name)
        set_tag(cell, "Name", cell.tag)
        next_ref += 1
        cell.set("Ref", str(next_ref))
        set_text(cell, text)
        rectangle(cell, x=x, y=y, width=width, height=height)
        set_tag(cell, "WordWrap", "True")
        # Fixed boxes: a table cell grows to the band height and would cover the boxes below it.
        set_tag(cell, "GrowToHeight", "False")
        set_tag(cell, "CanGrow", "False")
        set_tag(cell, "VertAlignment", "Center")
        set_tag(cell, "HorAlignment", "Center" if name in ("Outage", "Contingency") else "Left")
        if name in ("Case",):
            set_tag(cell, "Font", "Segoe UI,9,Bold")
        elif name in ("RefDown", "ScenarioDown", "Verdict", "Outage", "Contingency"):
            set_tag(cell, "Font", "Segoe UI,7.5")
        set_list(cell, "Conditions", state_conditions("{}.{}".format(source, status)) if status else [])
        container.append(cell)
    container.attrib = {"isList": "true", "count": str(len(boxes))}
    builder.note("ScriptedStateMatrix", "No planning case was assessed: the matrix has no case.")
    builder.subheading("The four states side by side")
    builder.table("ScriptedStateComparison", [
        ("Planning case", "{ScriptedStateComparison.case_name}", 4.2, ()),
        ("State", "{ScriptedStateComparison.state}", 5.6, ()),
        ("Status", "{ScriptedStateComparison.status}", 2.8, state_conditions("ScriptedStateComparison.status")),
        ("Lines", "{ScriptedStateComparison.lines}", 1.5, ()),
        ("Transf.", "{ScriptedStateComparison.transformers}", 1.5, ()),
        ("Nodes", "{ScriptedStateComparison.nodes}", 1.5, ()),
        ("Extremes", "{ScriptedStateComparison.extreme_text}", 5.4, ()),
        ("Assessed", "{ScriptedStateComparison.scope_text}", 4.2, ())])


def intensity(builder):
    builder.new("How far and how long lines and transformers lie over their limit: (loading - limit) x hours, in "
                "PP·h, per case against REF; a priority figure, not a thermal model.")
    builder.chart("Overload intensity per planning case (PP·h): Reference and case", "ScriptedIntensityTotals",
                  "case_name", (("Reference", "loading_ref"), ("Planning case", "loading_case")),
                  "ScriptedIntensityTotals")
    builder.note("ScriptedIntensityTotals", "No planning case was assessed.")
    builder.table("ScriptedIntensityTotals", [
        ("Planning case", "{ScriptedIntensityTotals.case_name}", 8.0, ()),
        ("Overload intensity, lines and transformers", "{ScriptedIntensityTotals.loading_text}", 18.7,
         violation_conditions("ScriptedIntensityTotals.violation"))])
    builder.subheading("Every line and transformer over its limit in REF or the case (complete)")
    builder.table("ScriptedIntensity", [
        ("Planning case", "{ScriptedIntensity.case_name}", 3.8, ()),
        ("Element", "{ScriptedIntensity.element_name}", 4.8, violation_conditions("ScriptedIntensity.violation")),
        ("Grid / station", "{ScriptedIntensity.location_text}", 4.6, ()),
        ("Type", "{ScriptedIntensity.element_type}", 2.2, ()),
        ("REF", "{ScriptedIntensity.ref_text}", 2.6, ()),
        ("Case", "{ScriptedIntensity.case_text}", 2.6, ()),
        ("Change", "{ScriptedIntensity.delta_text}", 3.4, ()),
        ("Hours over", "{ScriptedIntensity.hours_text}", 2.7, ())],
        filters=('ScriptedIntensity.criterion == "loading"',),
        empty="No line or transformer is over its limit in any assessed case.")


def voltage_intensity(builder):
    builder.new("How far and how long nodes lie outside their voltage band, below the lower and above the upper limit "
                "kept apart, in p.u.·h, per case against REF.")
    builder.table("ScriptedIntensityTotals", [
        ("Planning case", "{ScriptedIntensityTotals.case_name}", 6.7, ()),
        ("Below the lower limit", "{ScriptedIntensityTotals.low_text}", 10.0, ()),
        ("Above the upper limit", "{ScriptedIntensityTotals.high_text}", 10.0, ())],
        empty="No planning case was assessed.")
    builder.subheading("Every node outside its band in REF or the case (complete)")
    builder.table("ScriptedIntensity", [
        ("Planning case", "{ScriptedIntensity.case_name}", 3.8, ()),
        ("Node", "{ScriptedIntensity.element_name}", 4.8, violation_conditions("ScriptedIntensity.violation")),
        ("Grid / station", "{ScriptedIntensity.location_text}", 4.6, ()),
        ("Criterion", "{ScriptedIntensity.criterion}", 2.6, ()),
        ("REF", "{ScriptedIntensity.ref_text}", 2.8, ()),
        ("Case", "{ScriptedIntensity.case_text}", 2.8, ()),
        ("Change", "{ScriptedIntensity.delta_text}", 3.0, ()),
        ("Hours outside", "{ScriptedIntensity.hours_text}", 2.3, ())],
        filters=('ScriptedIntensity.criterion != "loading"',))


def margins(builder):
    builder.new("Thermal and voltage margins: limit minus highest loading, distance of the lowest and highest voltage "
                "to the band; per case against REF.")
    builder.table("ScriptedMarginTotals", [
        ("Planning case", "{ScriptedMarginTotals.case_name}", 4.0, ()),
        ("Listed", "{ScriptedMarginTotals.listed_text}", 8.7, ()),
        ("Lowest margin in the case", "{ScriptedMarginTotals.minimum_text}", 6.5, ()),
        ("Newly negative", "{ScriptedMarginTotals.newly_negative}", 2.2, ()),
        ("Smaller than in REF", "{ScriptedMarginTotals.change_text}", 5.3, ())],
        empty="No planning case was assessed.")
    builder.subheading("Margins of the listed elements (NEGATIVE: beyond the limit; REDUCED: smaller than in REF)")
    builder.table("ScriptedMargins", [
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


def effectiveness(builder):
    builder.new("Did each planned outage take effect in its window, and does it last beyond it? Checked from the "
                "loading of its components (indirect evidence, no switching state read).")
    builder.table("ScriptedOutageEffects", [
        ("Planning case", "{ScriptedOutageEffects.case_name}", 3.6, ()),
        ("Planned outage", "{ScriptedOutageEffects.outage_name}", 4.4, ()),
        ("Window", "{ScriptedOutageEffects.window_text}", 4.4, ()),
        ("Check", "{ScriptedOutageEffects.status}", 2.4, violation_conditions("ScriptedOutageEffects.violation")),
        ("Evidence", "{ScriptedOutageEffects.evidence}", 7.6, ()),
        ("After the window", "{ScriptedOutageEffects.after_text}", 4.3, ())],
        empty="No outage effect was checked (no planning case with a QDS result and a reference).")


def performance(builder):
    builder.new("Where the run time went, as measured until the report tables were built; the complete log files of "
                "the run stay on the computer that ran it.")
    builder.table("ScriptedPerformance", [
        ("Section", "{ScriptedPerformance.section}", 3.0, ()),
        ("Item", "{ScriptedPerformance.item}", 7.7, ()),
        ("Value", "{ScriptedPerformance.value_text}", 6.5, ()),
        ("Measured / source", "{ScriptedPerformance.note}", 9.5, ())])
    builder.paragraph("No figure here is an estimate. The publication of these tables and the rendering of this PDF "
                      "follow after the table was written: the publication time is in performance.json of the run "
                      "(folder named by the run ID), the render time is not measured.")


NEW_PAGES = {"contents": contents, "matrix": matrix, "intensity": intensity, "voltageintensity": voltage_intensity,
             "margins": margins, "effectiveness": effectiveness, "performance": performance}


def build_pages():
    pages = []
    for stem, chapter, _action, sources in PAGE_PLAN:
        builder = Builder(stem, chapter)
        if sources:
            for report, name in sources:
                builder.take(report, name)
        else:
            NEW_PAGES[chapter](builder)
        if chapter == "summary":
            summary_addition(builder)
        if chapter == "method":
            for text in METHOD_ADDITIONS:
                builder.paragraph(text)
        if chapter == "evidence":
            builder.paragraph(EVIDENCE_ADDITION)
        pages.append((stem + ".pg", builder.finish()))
    return pages


def dictionary_for(base, extra=False):
    """The dictionary `base` with the 7.4 contract: its own sources kept (key, SQL), the new tables added, the columns
    from the contract; with `extra` the register source of MASTER_GRIDLENS too."""
    root = ET.parse(base).getroot()
    sources = root.find("DataSources")
    existing = {source.tag: source for source in sources}
    template = existing["ScriptedModelQuality"]
    types = {"string": "System.String", "integer": "System.Int32", "number": "System.Double"}
    orders = {"ScriptedChapters": "chapter_order", "ScriptedStateMatrix": "case_order",
              "ScriptedStateComparison": ('case_order", "state_order'), "ScriptedIntensity": 'case_order", "row_order',
              "ScriptedIntensityTotals": "case_order", "ScriptedMargins": 'case_order", "row_order',
              "ScriptedMarginTotals": "case_order", "ScriptedOutageEffects": 'case_order", "row_order',
              "ScriptedPerformance": "row_order"}
    wanted = []
    for name, fields in gl.TABLES:
        element = existing.get(name)
        if element is None:
            element = copy.deepcopy(template)
            element.tag = name
            element.find("Alias").text = element.find("Name").text = name
            element.find("Key").text = hashlib.md5(name.encode("utf-8")).hexdigest()
            order = orders.get(name)
            element.find("SqlCommand").text = 'SELECT * FROM "{}"'.format(name) + (
                ' ORDER BY "{}"'.format(order) if order else "")
        set_list(element, "Columns", ["{},{}".format(field, types[kind]) for field, kind in fields])
        wanted.append(element)
    if extra:
        register = copy.deepcopy(existing["ScriptedContingencyEvents"])
        register.tag = REGISTER_SOURCE
        register.find("Alias").text = register.find("Name").text = REGISTER_SOURCE
        register.find("Key").text = hashlib.md5(REGISTER_SOURCE.encode("utf-8")).hexdigest()
        register.find("SqlCommand").text = REGISTER_SQL
        set_list(register, "Columns", ["{},{}".format(field, types[kind])
                                       for field, kind in dict(gl.TABLES)["ScriptedContingencyEvents"]])
        wanted.append(register)
    sources.clear()
    sources.attrib = {"isList": "true", "count": str(len(wanted))}
    for ref, element in enumerate(wanted, 2):
        element.set("Ref", str(ref))
        sources.append(element)
    return root


ACTIONS = {"de": {"taken over": "übernommen", "changed": "verändert", "merged": "zusammengeführt", "new": "neu"},
           "en": {"taken over": "taken over", "changed": "changed", "merged": "merged", "new": "new"}}
DOC_WORDS = {
    "de": {"title": "Seiten von MASTER_GRIDLENS", "path": ROOT / "docs" / "de" / "BERICHTSSEITEN.md",
           "intro": "Erzeugt von `ui/build_master_gridlens.py` aus seinem Seitenplan; nicht von Hand bearbeiten. "
                    "Englisch: [../REPORT_PAGES.md](../REPORT_PAGES.md). Konzept und Gestaltungsstandard: "
                    "[BERICHTSKONZEPT.md](BERICHTSKONZEPT.md).",
           "pages": "Seiten", "head": ("Datei", "Kapitel", "Profil", "Herkunft", "Quelle (7.3)", "Datenquellen",
                                        "Native Prüfung"),
           "native": "offen", "dropped": "Nicht übernommene 7.3-Seiten",
           "dropped_head": ("Bericht", "Seite", "Grund"), "fate": "Verbleib jeder 7.3-Seite",
           "fate_head": ("Bericht", "Seite", "in MASTER_GRIDLENS"), "left": "entfällt: ",
           "mandatory": "Pflicht", "reports": {"main": "Haupt", "detail": "Detail", "tables": "Tabellen"}},
    "en": {"title": "Pages of MASTER_GRIDLENS", "path": ROOT / "docs" / "REPORT_PAGES.md",
           "intro": "Generated by `ui/build_master_gridlens.py` from its page plan; do not edit by hand. German: "
                    "[de/BERICHTSSEITEN.md](de/BERICHTSSEITEN.md). Concept and design standard: "
                    "[REPORT_CONCEPT.md](REPORT_CONCEPT.md).",
           "pages": "Pages", "head": ("File", "Chapter", "Profile", "Origin", "Source (7.3)", "Data sources",
                                       "Native check"),
           "native": "open", "dropped": "7.3 pages not taken over", "dropped_head": ("Report", "Page", "Reason"),
           "fate": "Where every 7.3 page went", "fate_head": ("Report", "Page", "in MASTER_GRIDLENS"),
           "left": "left out: ", "mandatory": "mandatory", "reports": {"main": "main", "detail": "detail",
                                                                     "tables": "tables"}},
}


def page_documents(pages):
    """The page list of MASTER_GRIDLENS in German and English: origin, profile, sources, native check."""
    out = {}
    for language, w in DOC_WORDS.items():
        rows = []
        for (stem, chapter, action, sources), (_name, root) in zip(PAGE_PLAN, pages):
            used = sorted({element.text for element in root.iter("DataSourceName") if element.text} |
                          set(re.findall(r"\{(Scripted[A-Za-z]+)\.", ET.tostring(root, encoding="unicode"))))
            level = CHAPTER_LEVELS[chapter]
            rows.append((stem + ".pg", CHAPTER_TITLES[chapter], w["mandatory"] if level == "mandatory" else level,
                         ACTIONS[language][action], ", ".join("{} {}".format(w["reports"][report], name)
                                                              for report, name in sources) or "-",
                         ", ".join(used), w["native"]))
        fate = {}
        for stem, _chapter, _action, sources in PAGE_PLAN:
            for report, name in sources:
                fate[(report, name)] = stem + ".pg"
        for report, name, reason_en, reason_de in DROPPED:
            fate[(report, name)] = w["left"] + (reason_de if language == "de" else reason_en)
        every = sorted((report, path.name) for report, folder in SOURCES.items() for path in folder.glob("*.pg"))
        lines = ["# " + w["title"], "", w["intro"], "", "## " + w["pages"], ""]
        lines += ["| " + " | ".join(w["head"]) + " |", "|" + "---|" * len(w["head"])]
        lines += ["| " + " | ".join(cell.replace("|", "\\|") for cell in row) + " |" for row in rows]
        lines += ["", "## " + w["fate"], "", "| " + " | ".join(w["fate_head"]) + " |", "|---|---|---|"]
        lines += ["| {} | {} | {} |".format(w["reports"][report], name, fate.get((report, name), "?"))
                  for report, name in every]
        out[w["path"]] = "\n".join(lines) + "\n"
    return out


def files():
    out = {TARGET / "MASTER_GRIDLENS.dct": serialize(dictionary_for(SOURCES["main"] / "MASTER_OUTAGE_ASSESSMENT.dct",
                                                                   extra=True))}
    pages = build_pages()
    out.update((TARGET / name, serialize(root)) for name, root in pages)
    out.update(page_documents(pages))
    # The 7.3 reports read contract 7.4 too: their dictionaries get the new tables; their pages stay as they are.
    for folder in SOURCES.values():
        path = next(folder.glob("*.dct"))
        out[path] = serialize(dictionary_for(path))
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
               "--dump", "--double-pass", "--mark", render_demo.MARK]
    done = subprocess.run(command, cwd=ROOT / "ui" / "stimulsoft_harness", capture_output=True, text=True)
    print("\n".join(line for line in done.stdout.splitlines() if "trial" not in line.lower()) or done.stderr)
    return done.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--render", metavar="DIR")
    parser.add_argument("--profile", default="standard", choices=("compact", "standard", "full", "custom"))
    parser.add_argument("--payload", default="standard")
    args = parser.parse_args()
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
    TARGET.mkdir(exist_ok=True)
    for path, text in wanted.items():
        path.write_text(text, encoding="utf-8")
    print("wrote {} files ({} pages)".format(len(wanted), len(PAGE_PLAN)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
