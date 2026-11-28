"""Build the compatibility test report designer-pages/OA_COMPATIBILITY_TEST (development tool, not part of the delivery).

    python3 ui/build_compatibility_report.py [--check] [--render DIR [--hide-optional] [--single-pass]]

The test report checks, in the report engine inside PowerFactory, the constructs the modular report needs
(T1 to T12, see powerfactory_tests/publish_compatibility_test.py, which also holds its data contract). It is built
only from bands of the productive pages that PowerFactory already draws (page header and footer, chapter title,
table header, register row, text block, chart host and its "no data" note) plus exactly the constructs under test:
a page event that skips the optional page, AddAnchor/GetAnchorPageNumber for page numbers in the contents, a contents
list from a chapter table with links, "Page n of m" and chapter bookmarks. Every page says SYNTHETIC TEST DATA.

The productive pages are only read. With --check the script tells whether the files in designer-pages are what it
would write (exit code 1 if not). With --render it renders the test report locally with the Stimulsoft harness
(ui/stimulsoft_harness, compiled as PowerFactory does, DoublePass unless --single-pass) from the probe's synthetic
data and prints the texts of every sheet; --hide-optional is the run with SHOW_OPTIONAL = False. The local engine is
not the one inside PowerFactory: only the native test decides.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import re
import sqlite3
import subprocess
import sys
from xml.sax.saxutils import escape
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "designer-pages" / "MASTER_GRIDLENS"
TARGET = ROOT / "designer-pages" / "OA_COMPATIBILITY_TEST"
PROBE = ROOT / "powerfactory_tests" / "publish_compatibility_test.py"
SPEC = importlib.util.spec_from_file_location("publish_compatibility_test", PROBE)
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)

HEADER_TEXT = "COMPATIBILITY TEST REPORT · SYNTHETIC TEST DATA"
# T11: the header reads ScriptedCompatHeader, a one-row table that no band runs through.
HEADER_RIGHT = "Run: {ScriptedCompatHeader.run_id}  |  Contract {ScriptedCompatHeader.contract_version}  |  " \
               "{ScriptedCompatHeader.publisher_version}"
FOOTER_LEFT = "SYNTHETIC TEST DATA | NOT A NETWORK ASSESSMENT"
FOOTER_RIGHT = "Page {PageNumber} of {TotalPageCount}"
SYSTEM_TYPES = {"string": "System.String", "integer": "System.Int32", "number": "System.Double"}
ORDER = {"ScriptedCompatChapters": "chapter_order", "ScriptedCompatRegister": "row_order",
         "ScriptedCompatEmpty": "row_order", "ScriptedCompatChart": "category_order"}
# Colours of the design standard: red violation, green within the limit, grey not available (always with the word).
STATUS_COLOURS = (("VIOLATION", "[145:13:48]", "[255:232:237]", True), ("WITHIN LIMIT", "[0:97:48]", "[226:240:230]", False),
                  ("NOT AVAILABLE", "[90:90:90]", "[235:235:235]", False))


def encode(text):
    """Stimulsoft's encoding of filter and condition values (XmlConvert.EncodeName): _xNNNN_ for other characters."""
    out = []
    for index, char in enumerate(text):
        keep = char.isalnum() and char.isascii() or char in "._"
        if keep and not (index == 0 and char.isdigit()):
            out.append(char)
        else:
            out.append("_x{:04X}_".format(ord(char)))
    return "".join(out)


COMPONENTS = ROOT / "designer" / "components"


def component(name):
    """A fresh copy of a design component of designer/components/, the same ones MASTER_GRIDLENS is built from."""
    return ET.parse(COMPONENTS / (name + ".xml")).getroot()


class Page:
    """One test page: bands cloned from the productive pages, renamed with a page prefix, Refs renumbered."""

    def __init__(self, key, title, anchor, subtitle):
        self.key, self.title, self.anchor = key, title, anchor
        self.root = component("page")
        self.root.find("Components").clear()
        self.bands = []
        self.next_ref = 1
        self.y = 2.2
        self.count = 0
        header = self.add(component("page_header"), y=0.4)
        self.text(header, "HeaderLeft", HEADER_TEXT)
        self.text(header, "HeaderRight", HEADER_RIGHT)
        title_band = self.add(component("chapter_title"), source="ScriptedCompatMeta")
        self.text(title_band, "quality_Title", title)
        self.text(title_band, "quality_Subtitle", subtitle)
        # T9: the bookmark is the chapter title (PDF outline); T3/T4: the contents links to it and asks its page.
        self.child(title_band, "quality_Title").find("Bookmark").text = title
        event = ET.Element("BeforePrintEvent")
        event.text = 'AddAnchor("{}");'.format(anchor)
        title_band.insert(0, event)
        self.footer = component("page_footer")

    def child(self, parent, suffix):
        """The component below `parent` named ...`suffix` (or, failing that, containing it)."""
        found = [element for element in parent.iter() if element is not parent and element.get("type")]
        return next((element for element in found if element.tag.endswith(suffix)), None) or next(
            element for element in found if suffix in element.tag)

    def text(self, parent, suffix, text):
        self.child(parent, suffix).find("Text").text = text

    def add(self, fragment, y=None, source=None, height=None):
        """A copy of the band `fragment` as the next band of the page, reading the data source `source`."""
        self.count += 1
        element = copy.deepcopy(fragment)
        prefix = "{}{}_".format(self.key, self.count)
        for item in element.iter():
            name = item.find("Name")
            if item.get("type") and name is not None and name.text == item.tag:
                item.tag = name.text = prefix + item.tag
        mapping = {}
        for item in element.iter():
            if item.get("Ref"):
                mapping[item.get("Ref")] = str(self.next_ref)
                item.set("Ref", str(self.next_ref))
                self.next_ref += 1
        for item in element.iter():
            if item.get("isRef") and item.get("isRef") != "0":
                item.set("isRef", mapping[item.get("isRef")])
        if source:
            element.find("DataSourceName").text = source
        rectangle = [float(value) for value in element.findtext("ClientRectangle").split(",")]
        if height is not None:
            rectangle[3] = height
        rectangle[1] = self.y if y is None else y
        if y is None:
            self.y = rectangle[1] + rectangle[3] + 0.4
        element.find("ClientRectangle").text = ",".join("{:g}".format(value) for value in rectangle)
        self.root.find("Components").append(element)
        return element

    def filters(self, element, *expressions):
        filters = element.find("Filters")
        filters.clear()
        filters.set("isList", "true")
        filters.set("count", str(len(expressions)))
        for expression in expressions:
            ET.SubElement(filters, "value").text = encode(expression)

    def paragraph(self, text):
        """A text block (the band of the method page)."""
        element = self.add(component("text_block"), source="ScriptedCompatMeta")
        self.text(element, "MethodLevels_Text", text)
        return element

    def finish(self, page_name, event=None):
        footer = self.add(self.footer, y=17.4)
        self.text(footer, "FooterLeft", FOOTER_LEFT)
        self.text(footer, "FooterRight", FOOTER_RIGHT)
        components = self.root.find("Components")
        # clear() took the attributes too; isList first, as Stimulsoft writes it.
        components.attrib = {"isList": "true", "count": str(len(components))}
        self.root.find("Name").text = "Page{}:Unit:Stimulsoft.Report.Units.StiCentimetersUnit".format(page_name)
        self.root.find("Guid").text = hashlib.md5(page_name.encode("utf-8")).hexdigest()
        if event:
            element = ET.Element("BeforePrintEvent")
            element.text = event
            self.root.insert(0, element)
        return self.root


def register(page, source, columns, header_texts, conditions=()):
    """Table header and one data band on `source` with the four columns of the quality register."""
    head = page.add(component("table_header"))
    for index, text in enumerate(header_texts):
        page.text(head, "Quality_H{}".format(index), text)
    rows = page.add(component("table_row"), source=source)
    # The quality register filters its own rows; the copy shows every row of `source`.
    page.filters(rows)
    for index, text in enumerate(columns):
        page.text(rows, "Quality_C{}".format(index), text)
        cell = page.child(rows, "Quality_C{}".format(index))
        cell.find("Conditions").clear()
        values = [condition for column, condition in conditions if column == index]
        cell.find("Conditions").set("isList", "true")
        cell.find("Conditions").set("count", str(len(values)))
        for value in values:
            ET.SubElement(cell.find("Conditions"), "value").text = value
    return head, rows


def status_conditions(field, column):
    return [(column, "{},EqualTo,{},,String,{},{},{},True,False,".format(
        field, encode(word), text, back, encode("Segoe UI,8.5,Bold" if bold else "Segoe UI,8.5")))
        for word, text, back, bold in STATUS_COLOURS]


def note(page, table, text):
    """The 'no data' band of the histogram page, shown when `table` is empty."""
    element = page.add(component("no_data_note"), source="ScriptedCompatMeta")
    page.text(element, "OverloadCountsNone_Text", text)
    page.filters(element, 'ScriptedCompatMeta.empty_tables.Contains(",{},")'.format(table))
    return element


def pages():
    chapters = {anchor: title for anchor, title, _mandatory in probe.CHAPTERS}
    built = []

    def new(anchor, subtitle):
        return Page(anchor.split("-")[1].capitalize(), chapters[anchor], anchor, subtitle)

    page = new("compat-cover", "T1 mandatory page, T8 data from the IntReport database, T10 contract version.")
    page.paragraph("{ScriptedCompatMeta.data_marker}. Published by {ScriptedCompatMeta.publisher_version} on "
                   "{ScriptedCompatMeta.generated}; run {ScriptedCompatMeta.run_id}. This report expects test data "
                   "contract " + probe.CONTRACT_VERSION + "; the script published contract "
                   "{ScriptedCompatMeta.contract_version} (T10: both must read " + probe.CONTRACT_VERSION + "). If this sentence shows its fields filled, the report reads the tables "
                   "the script published into this IntReport (T8).")
    built.append(("00_Cover.pg", page.finish("Cover")))

    page = new("compat-contents", "T3 contents from the chapter table, T4 page numbers; links open the chapter.")
    filler = 'ScriptedCompatChapters.mandatory == "1" ? "mandatory" : "optional, included by the script"'
    _head, rows = register(page, "ScriptedCompatChapters",
                           ("{ScriptedCompatChapters.title}", "{GetAnchorPageNumber(ScriptedCompatChapters.anchor)}",
                            "{" + filler + "}", "{ScriptedCompatChapters.anchor}"),
                           ("Chapter", "Page", "Kind", "Anchor"))
    page.filters(rows, 'ScriptedCompatChapters.included == "1"')
    page.child(rows, "Quality_C0").append(ET.fromstring("<Hyperlink>#{ScriptedCompatChapters.title}</Hyperlink>"))
    page.paragraph("T3: only included chapters are listed; with SHOW_OPTIONAL = False the optional chapter is missing "
                   "here. T4: a page number 0 means the report property NumberOfPass is not DoublePass, or the "
                   "chapter was not printed.")
    built.append(("01_Contents.pg", page.finish("Contents")))

    page = new("compat-mandatory", "T1: printed whatever the profile; T4 continuous page numbers in the footer.")
    page.paragraph("This chapter is always printed. The footer counts every printed sheet as Page n of m; with the "
                   "optional chapter left out, m is one less and no number is skipped.")
    included = 'ScriptedCompatHeader.included_chapters.Contains(",compat-optional,")'
    page.filters(page.paragraph("T12: this line prints only while the optional chapter is included (band filter on "
                                "the chapter list of the page header table)."), included)
    page.filters(page.paragraph("T12: this line prints only while the optional chapter is left out."), "!" + included)
    built.append(("02_Mandatory.pg", page.finish("Mandatory")))

    page = new("compat-optional", "T2: printed only with SHOW_OPTIONAL = True; otherwise left out without an empty sheet.")
    page.paragraph("If this sheet is printed although the script ran with SHOW_OPTIONAL = False, or an empty sheet "
                   "with only header and footer stands in its place, the page event (Skip) does not work here.")
    # T2 and T12: the page event of MASTER_GRIDLENS, an OR over the chapters of the page file.
    built.append(("03_Optional.pg", page.finish("Optional", '((Stimulsoft.Report.Components.StiPage)sender).Skip = !(ScriptedCompatHeader.included_chapters'
                                                '.Contains(",compat-optional,") || ScriptedCompatHeader.included_chapters'
                                                '.Contains(",compat-none,"));')))

    page = new("compat-register", "T5: {ScriptedCompatMeta.register_rows} rows over several sheets, the header on every sheet.")
    register(page, "ScriptedCompatRegister",
             ("{ScriptedCompatRegister.element_name}", "{ScriptedCompatRegister.status}",
              "{ScriptedCompatRegister.loading}", "{ScriptedCompatRegister.row_order}"),
             ("Element", "Status", "Loading (%) - empty where not available", "Row"),
             status_conditions("ScriptedCompatRegister.status", 1))
    built.append(("04_Register.pg", page.finish("Register")))

    page = new("compat-empty", "T6: a register without rows prints no table header, only the note.")
    register(page, "ScriptedCompatEmpty", ("{ScriptedCompatEmpty.element_name}", "{ScriptedCompatEmpty.status}",
                                           "-", "{ScriptedCompatEmpty.row_order}"),
             ("Element", "Status", "Details", "Row"))
    note(page, "ScriptedCompatEmpty", "No entries: the register ScriptedCompatEmpty holds no row (expected).")
    built.append(("05_Empty.pg", page.finish("Empty")))

    page = new("compat-chart", "T7: a clustered column chart that reads its own table directly.")
    chart_band = page.add(component("chart"), source="ScriptedCompatMeta")
    page.text(chart_band, "OverloadCountsChart_Title", "Loading per test category (%): reference, scenario and limit")
    page.filters(chart_band, '!ScriptedCompatMeta.empty_tables.Contains(",ScriptedCompatChart,")')
    raw = ET.tostring(chart_band, encoding="unicode")
    for old, new_text in (("ScriptedCaseCounts.case_name", "ScriptedCompatChart.category"),
                          ("ScriptedCaseCounts.line_count", "ScriptedCompatChart.reference_value"),
                          ("ScriptedCaseCounts.transformer_count", "ScriptedCompatChart.scenario_value"),
                          ("ScriptedCaseCounts.node_count", "ScriptedCompatChart.limit_value"),
                          ("<DataSourceName>ScriptedCaseCounts<", "<DataSourceName>ScriptedCompatChart<"),
                          ("<Title>Lines</Title>", "<Title>Reference</Title>"),
                          ("<Title>Transformers</Title>", "<Title>Scenario</Title>"),
                          ("<Title>Nodes</Title>", "<Title>Limit</Title>")):
        raw = raw.replace(old, new_text)
    if "ScriptedCaseCounts" in raw:
        raise ValueError("the chart still names ScriptedCaseCounts")
    components = page.root.find("Components")
    components[list(components).index(chart_band)] = ET.fromstring(raw)
    note(page, "ScriptedCompatChart", "No chart data was published.")
    built.append(("06_Chart.pg", page.finish("Chart")))

    page = new("compat-checklist", "Fill in for both runs (SHOW_OPTIONAL True and False) and send the PDFs.")
    for text in (
            "T1 cover and mandatory chapter printed: yes / no.   T2 optional chapter printed with True, absent without "
            "an empty sheet with False: yes / no.   T3 contents lists exactly the printed chapters, a click opens the "
            "chapter: yes / no.",
            "T4 contents shows the real page of every chapter (not 0), footer Page n of m without gaps: yes / no.   T5 "
            "register over several sheets, header on every sheet, status VIOLATION red, WITHIN LIMIT green, NOT AVAILABLE "
            "grey, each with its word: yes / no.",
            "T6 empty register shows only the note, no orphan table header: yes / no.   T7 chart with three series, "
            "categories TEST A to C: yes / no.   T8 fields of the cover filled: yes / no.",
            "T9 PDF bookmarks: one per printed chapter titled as the chapter, none for an omitted one: yes / no.   T10 "
            "cover reads contract " + probe.CONTRACT_VERSION + " twice: yes / no.   T11 header Run and Contract filled "
            "on every sheet: yes / no.",
            "T12 on the mandatory chapter exactly one of the two T12 lines is printed: the first with SHOW_OPTIONAL = "
            "True, the second with False: yes / no.   Generation time in PowerFactory (stopwatch, optional): ____ s."):
        page.paragraph(text)
    built.append(("07_Checklist.pg", page.finish("Checklist")))
    return built


def dictionary():
    root = ET.parse(next(SOURCE.glob("*.dct"))).getroot()
    sources = root.find("DataSources")
    template = sources.find("ScriptedModelQuality")
    sources.clear()
    sources.set("isList", "true")
    sources.set("count", str(len(probe.TABLES)))
    for ref, (name, fields) in enumerate(probe.TABLES, 2):
        element = copy.deepcopy(template)
        element.tag = name
        element.set("Ref", str(ref))
        element.find("Alias").text = element.find("Name").text = name
        columns = element.find("Columns")
        columns.clear()
        columns.set("isList", "true")
        columns.set("count", str(len(fields)))
        for field, kind in fields:
            ET.SubElement(columns, "value").text = "{},{}".format(field, SYSTEM_TYPES[kind])
        element.find("Key").text = hashlib.md5(name.encode("utf-8")).hexdigest()
        order = ' ORDER BY "{}"'.format(ORDER[name]) if name in ORDER else ""
        element.find("SqlCommand").text = 'SELECT * FROM "{}"{}'.format(name, order)
        sources.append(element)
    return root


def serialize(root):
    ET.indent(root, space="  ")
    text = ET.tostring(root, encoding="unicode", short_empty_elements=True)
    # Empty lists must be self-closing: whitespace inside one crashes the designer.
    text = re.sub(r'(<(\w+) isList="true" count="0")>\s*</\2>', r"\1 />", text)
    return '﻿<?xml version="1.0" encoding="utf-8" standalone="yes"?>\n' + text


def files():
    out = {"OA_COMPATIBILITY_TEST.dct": serialize(dictionary())}
    out.update((name, serialize(root)) for name, root in pages())
    return out


def data_xml(rows, path):
    """The probe's rows as a DataSet with schema, each source filled by its own SQL from the dictionary."""
    db = sqlite3.connect(":memory:")
    kinds = {"string": "TEXT", "integer": "INTEGER", "number": "REAL"}
    xs = {"string": "xs:string", "integer": "xs:int", "number": "xs:double"}
    schema, body = [], []
    for name, fields in probe.TABLES:
        db.execute('CREATE TABLE "{}" ({})'.format(name, ", ".join('"{}" {}'.format(f, kinds[k]) for f, k in fields)))
        db.executemany('INSERT INTO "{}" VALUES ({})'.format(name, ",".join("?" * len(fields))),
                       [[row.get(field) for field, _ in fields] for row in rows[name]])
    for source in dictionary().find("DataSources"):
        name, fields = source.findtext("Name"), dict(dict(probe.TABLES)[source.findtext("Name")])
        cursor = db.execute(source.findtext("SqlCommand"))
        columns = [column[0] for column in cursor.description]
        schema.append('<xs:element name="{}"><xs:complexType><xs:sequence>{}</xs:sequence></xs:complexType>'
                      '</xs:element>'.format(name, "".join('<xs:element name="{}" type="{}" minOccurs="0"/>'.format(
                          column, xs[fields[column]]) for column in columns)))
        for row in cursor:
            body.append("<{0}>{1}</{0}>".format(name, "".join("<{0}>{1}</{0}>".format(column, escape(str(value)))
                                                             for column, value in zip(columns, row) if value is not None)))
    path.write_text('<?xml version="1.0" standalone="yes"?><Data><xs:schema id="Data" xmlns="" '
                    'xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:msdata="urn:schemas-microsoft-com:xml-msdata">'
                    '<xs:element name="Data" msdata:IsDataSet="true"><xs:complexType><xs:choice minOccurs="0" '
                    'maxOccurs="unbounded">' + "".join(schema) + "</xs:choice></xs:complexType></xs:element></xs:schema>"
                    + "".join(body) + "</Data>", encoding="utf-8")


def render(out, show_optional=True, double_pass=True):
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    data = out / "compatibility.xml"
    data_xml(probe.payload(show_optional=show_optional, run_id="LOCAL-TEST", generated="local render"), data)
    command = ["dotnet", "run", "-c", "Release", "--", str(TARGET), str(data), str(out), "--full", "--compile",
               "--dump", "--designer-names", "--begin-render", str(ROOT / "tests" / "fixtures" / "report_begin_render.cs"),
               "--mark", "SYNTHETIC TEST DATA"] + (["--double-pass"] if double_pass else [])
    done = subprocess.run(command, cwd=ROOT / "ui" / "stimulsoft_harness", capture_output=True, text=True)
    print("\n".join(line for line in done.stdout.splitlines() if "trial" not in line.lower()) or done.stderr)
    return done.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--render", metavar="DIR")
    parser.add_argument("--hide-optional", action="store_true")
    parser.add_argument("--single-pass", action="store_true")
    args = parser.parse_args()
    if args.render:
        return render(args.render, not args.hide_optional, not args.single_pass)
    wanted = files()
    if args.check:
        stale = [name for name, text in wanted.items()
                 if not (TARGET / name).is_file() or (TARGET / name).read_text(encoding="utf-8") != text]
        extra = [path.name for path in TARGET.glob("*") if path.name not in wanted] if TARGET.is_dir() else []
        if stale or extra:
            print("out of date: " + ", ".join(stale + extra) + " (run python3 ui/build_compatibility_report.py)")
            return 1
        return 0
    TARGET.mkdir(exist_ok=True)
    for name, text in wanted.items():
        (TARGET / name).write_text(text, encoding="utf-8")
    print("wrote {} files to {}".format(len(wanted), TARGET.relative_to(ROOT)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
