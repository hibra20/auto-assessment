"""The central report MASTER_GRIDLENS (designer-pages/MASTER_GRIDLENS) against the publisher's data contract.

Every page is checked as the designer assembles the report (dictionary, then Open Page in file order): fields and
sources against main.py, chapters, anchors, profile events, page frame, unique names and the rules the report engine
in PowerFactory needs (learned with the retired 7.3 reports). Nothing here renders: the local render check is ui/build_master_gridlens.py --render, the native
check in PowerFactory is still open (docs/de/BERICHTSSEITEN.md).
"""

from __future__ import annotations

import importlib.util
import re
from xml.etree import ElementTree as ET

import pytest

from _paths import delivered, report_files, report_folder, report_text, report_tree

SPEC = importlib.util.spec_from_file_location("outage_assessment_master_gridlens", delivered("main.py"))
gl = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gl)

NAME = "MASTER_GRIDLENS"
TYPES = {"System.String": "string", "System.Int32": "integer", "System.Double": "number"}
PAGE_WIDTH = 26.7


def _decode(text):
    return re.sub(r"_x([0-9A-Fa-f]{4})_", lambda match: chr(int(match.group(1), 16)), text or "")


def _dictionary():
    dictionary, _pages = report_files(NAME)
    return ET.parse(dictionary).getroot()


def _pages():
    _dictionary_path, pages = report_files(NAME)
    return [(path, ET.parse(path).getroot()) for path in pages]


def _sources():
    """{source name: (table, ((field, kind), ...))}: each source names its table in its SQL."""
    found = {}
    for source in _dictionary().find("DataSources"):
        table = re.search(r'FROM "([^"]+)"', source.findtext("SqlCommand")).group(1)
        columns = tuple((value.text.split(",")[0], TYPES[value.text.split(",")[1]]) for value in source.findall("Columns/value"))
        found[source.findtext("Name")] = (table, columns)
    return found


def _anchors(band):
    return re.findall(r'AddAnchor\("([a-z]+)"\);', band.findtext("BeforePrintEvent") or "")


def test_the_dictionary_holds_the_whole_contract_and_its_aliases():
    sources = _sources()
    tables = dict(gl.TABLES)
    for name, (table, columns) in sources.items():
        assert table in tables, name
        assert columns == tables[table], name
    assert {table for table, _columns in sources.values()} == set(tables)
    assert {name: table for name, (table, _c) in sources.items() if name != table} == {
        name: spec[0] for name, spec in gl.DESIGNER_SOURCES.items()}
    for source in _dictionary().find("DataSources"):
        name = source.findtext("Name")
        order = gl.DESIGNER_SOURCES[name][1] if name in gl.DESIGNER_SOURCES else gl.TABLE_INFO[name][1]
        assert ("ORDER BY" in source.findtext("SqlCommand")) == bool(order), name


def test_every_field_a_page_uses_is_in_its_source():
    sources = _sources()
    declared = {(name, field) for name, (_table, columns) in sources.items() for field, _kind in columns}
    used = set(re.findall(r"\b(Scripted[A-Za-z]+)\.([a-z_]+)\b", _decode(report_text(NAME))))
    assert sorted(used - declared) == []
    bound = {element.text for _path, root in _pages() for element in root.iter("DataSourceName")}
    assert bound <= set(sources), sorted(bound - set(sources))


def test_pages_are_numbered_landscape_and_named_after_their_files():
    pages = _pages()
    assert [path.name[:2] for path, _root in pages] == [
        "{:02d}".format(index) for index in (*range(9), *range(20, 25))]
    for path, root in pages:
        assert root.findtext("Name") == "Page{}:Unit:Stimulsoft.Report.Units.StiCentimetersUnit".format(path.stem[3:])
        assert root.findtext("Orientation") == "Landscape"
        assert (float(root.findtext("PageWidth")), float(root.findtext("PageHeight"))) == (29.7, 21.0)
    assert len({root.findtext("Guid") for _path, root in pages}) == len(pages)


def test_every_chapter_has_one_anchor_in_report_order():
    anchors = [chapter for _path, root in _pages() for band in root.find("Components") for chapter in _anchors(band)]
    assert anchors == [chapter for chapter, _title, _level in gl.REPORT_CHAPTERS]


def _contains(chapter):
    return 'ScriptedPageHeader.included_chapters.Contains(",{},")'.format(chapter)


def _chapter_bands():
    """[(page path, band, chapter)] in report order; a band belongs to the last chapter title above it (None before
    the first one)."""
    chapter, found = None, []
    for path, root in _pages():
        for band in root.find("Components"):
            if band.get("type") in ("PageHeaderBand", "PageFooterBand"):
                continue
            anchors = _anchors(band)
            chapter = anchors[-1] if anchors else chapter
            found.append((path, band, chapter))
    return found


def test_a_page_file_is_skipped_only_when_none_of_its_chapters_prints():
    chapters = {}
    for path, _band, chapter in _chapter_bands():
        if chapter is not None and chapter not in chapters.setdefault(path.name, []):
            chapters[path.name].append(chapter)
    for path, root in _pages():
        event = root.findtext("BeforePrintEvent", "")
        own = chapters.get(path.name, [])
        if not own or set(own) & set(gl.MANDATORY_CHAPTERS):
            assert not event, path.name
        else:
            # The page header table is one row no band runs through: readable whenever the page starts.
            assert event == "((Stimulsoft.Report.Components.StiPage)sender).Skip = !({});".format(
                " || ".join(map(_contains, own))), path.name


def test_every_data_band_of_a_selectable_chapter_prints_only_with_its_chapter():
    for path, band, chapter in _chapter_bands():
        filters = [_decode(value.text) for value in band.findall("Filters/value")]
        if chapter in gl.SELECTABLE_CHAPTERS and band.get("type") == "DataBand":
            assert _contains(chapter) in filters, (path.name, band.tag)
        else:
            assert not [value for value in filters if "included_chapters" in value], (path.name, band.tag)


def test_the_chapter_table_map_of_the_script_is_what_the_pages_read():
    tables = {name: table for name, (table, *_rest) in gl.DESIGNER_SOURCES.items()}
    read = {}
    for _path, band, chapter in _chapter_bands():
        text = _decode(ET.tostring(band, encoding="unicode"))
        sources = set(re.findall(r"\b(Scripted[A-Za-z]+)\.[a-z_]+", text)) | {
            element.text for element in band.iter("DataSourceName") if element.text}
        read.setdefault(chapter or "cover", set()).update(tables.get(source, source) for source in sources)
    frame = set(gl.FRAME_TABLES)
    assert {chapter: found - frame for chapter, found in read.items()} == {
        chapter: set(found) for chapter, found in gl.CHAPTER_TABLES.items()}
    assert set().union(*gl.CHAPTER_TABLES.values()) | frame == set(dict(gl.TABLES)), "every table is read somewhere"


def test_each_chapter_anchor_carries_its_title_as_bookmark():
    titles = {chapter: title for chapter, title, _level in gl.REPORT_CHAPTERS}
    for path, root in _pages():
        for band in root.find("Components"):
            for chapter in _anchors(band):
                assert [element.text for element in band.iter("Bookmark")] == [titles[chapter]], path.name


def test_header_and_footer_are_the_same_on_every_page():
    for path, root in _pages():
        bands = {band.get("type"): band for band in root.find("Components")}
        footer = ET.tostring(bands["PageFooterBand"], encoding="unicode")
        assert "Page {PageNumber} of {TotalPageCount}" in footer, path.name
        assert "{ScriptedPageHeader.data_contract_version}" in footer and "{ScriptedPageHeader.publisher_version}" in footer
        if path.stem.endswith("Cover"):
            assert bands["PageHeaderBand"].findtext("PrintOn") == "ExceptFirstPage"
        header = ET.tostring(bands["PageHeaderBand"], encoding="unicode")
        # A header on ScriptedReportMeta is empty on every sheet after the bands that run through that table.
        assert "{ScriptedPageHeader.study_name}" in header and "ScriptedReportMeta" not in header, path.name


def test_the_contents_lists_the_printed_chapters_with_links_and_pages():
    _path, root = _pages()[0]
    text = _decode(ET.tostring(root, encoding="unicode"))
    assert 'ScriptedChapters.included == "1"' in text
    assert "{GetAnchorPageNumber(ScriptedChapters.chapter_id)}" in text
    assert "<Hyperlink>#{ScriptedChapters.title}</Hyperlink>" in text


def test_names_and_refs_are_unique_and_lists_self_closing():
    names = []
    for path, root in _pages():
        names += [element.findtext("Name") for element in root.iter() if element.get("type") and element.findtext("Name")]
        refs = [element.get("Ref") for element in root.iter() if element.get("Ref")]
        assert len(refs) == len(set(refs)), path.name
        assert {element.get("isRef") for element in root.iter() if element.get("isRef")} <= set(refs) | {"0"}, path.name
        raw = path.read_text(encoding="utf-8-sig")
        assert not re.search(r'isList="true" count="0">\s*</', raw), path.name
        for element in root.iter():
            if element.get("isList") == "true":
                assert int(element.get("count")) == len(element), (path.name, element.tag)
    # The report is compiled as one class: every component name once in the whole report.
    assert len(names) == len(set(names)), sorted({name for name in names if names.count(name) > 1})[:5]
    sources = set(_sources())
    assert not sources & set(names), "a component named like a data source does not compile"


def test_the_powerfactory_rules_hold():
    text = report_text(NAME)
    assert "GroupHeaderBand" not in text, "PowerFactory cannot compile group conditions"
    assert "NewPageBefore" not in text, "the pages break the chapters"
    assert not re.search(r"[A-Za-z]:\\\\|/Users/|/home/", text), "no local path"
    assert "<ConnectionStringEncrypted />" in _decode(ET.tostring(_dictionary(), encoding="unicode")).replace(
        "<ConnectionStringEncrypted/>", "<ConnectionStringEncrypted />") or "ConnectionStringEncrypted" not in text
    fields = [field for _name, (_table, columns) in _sources().items() for field, _kind in columns]
    assert not [field for field in fields if re.search(r"\d", field)], "field names without digits"


def test_the_new_tables_fill_the_page_width():
    for path, root in _pages():
        for band in root.find("Components"):
            if band.get("type") != "HeaderBand":
                continue
            cells = [cell for cell in band.find("Components") if cell.get("type") == "Text"]
            if len(cells) < 2:
                continue
            widths = [float(cell.findtext("ClientRectangle").split(",")[2]) for cell in cells]
            if all(re.fullmatch(r"G\d\d_\d+_H[a-z]", cell.tag) for cell in cells):
                assert sum(widths) == pytest.approx(PAGE_WIDTH), (path.name, band.tag)


def test_profiles_choose_chapters_and_keep_the_decision_report():
    decision = [chapter for chapter, _title, level in gl.REPORT_CHAPTERS if level == "every"]
    assert gl.included_chapters("compact") == decision
    assert gl.included_chapters("detailed") == [*decision, "registers"]


REPORTS = ("MASTER_GRIDLENS", "OA_COMPATIBILITY_TEST")


@pytest.mark.parametrize("report", REPORTS)
def test_no_component_leaves_the_printable_width(report):
    # Bands grow downwards over as many sheets as their rows need; across, nothing may pass the margins.
    _dictionary_path, pages = report_files(report)
    for path in pages:
        root = ET.parse(path).getroot()
        left, _top, right, _bottom = (float(value) for value in root.findtext("Margins").split(","))
        usable = float(root.findtext("PageWidth")) - left - right
        for band in root.find("Components"):
            for item in band.find("Components") if band.find("Components") is not None else ():
                rectangle = item.findtext("ClientRectangle")
                if rectangle:
                    x, _y, width, _height = (float(value) for value in rectangle.split(","))
                    assert x >= 0 and x + width <= usable + 1e-6, (path.name, item.tag, x + width, usable)


def test_the_contents_lists_exactly_the_printed_chapters_for_every_profile():
    for profile, _label in gl.REPORT_PROFILE_CHOICES:
        try:
            gl.activate_settings({"report_profile": profile})
            payload = {"ScriptedChapters": [], "ScriptedPageHeader": []}
            gl._chapters(payload, None, "TEST project", {"run_id": "TEST"})
            chosen = gl.included_chapters()
        finally:
            gl.reset_settings()
        listed = [row["chapter_id"] for row in payload["ScriptedChapters"] if row["included"] == "1"]
        assert listed == chosen, profile
        numbers = [row["number_text"] for row in payload["ScriptedChapters"] if row["included"] == "1"]
        assert numbers == [str(index) for index in range(1, len(listed) + 1)], profile
        assert payload["ScriptedPageHeader"][0]["included_chapters"] == "," + ",".join(chosen) + ","


# ---------------------------------------------------------------------------
# Rules of the report engine in PowerFactory, for every report in designer-pages/
# ---------------------------------------------------------------------------
def test_only_the_report_and_the_compatibility_test_are_delivered():
    # The 7.3 reports (MASTER_OUTAGE_ASSESSMENT, _DETAIL, _TABLES) are retired: MASTER_GRIDLENS replaces them.
    folder = report_folder(NAME).parent
    assert sorted(path.name for path in folder.iterdir() if path.is_dir()) == sorted(REPORTS)
    for report in REPORTS:
        assert len(list(report_folder(report).glob("*.dct"))) == 1
        assert not list(report_folder(report).glob("*.mrt"))


def _charts(root):
    return [element for element in root.iter() if (element.get("type") or "").endswith("StiChart") or
            element.get("type") == "Chart"]


@pytest.mark.parametrize("report", REPORTS)
def test_no_chart_depends_on_a_data_relation(report):
    # PowerFactory's report engine ignores relations on charts and drew the points of every plot into one chart.
    root = report_tree(report)
    assert not [relation for relation in root.iter("Relations") if len(relation)]
    for chart in _charts(root):
        assert not (chart.findtext("DataRelationName") or "").strip(), chart.tag
        assert chart.find("MasterComponent") is None, chart.tag


@pytest.mark.parametrize("report", REPORTS)
def test_no_number_depends_on_the_windows_culture(report):
    # PowerFactory runs on German Windows and printed 1,127 next to 1.127.
    for fmt in report_tree(report).iter("TextFormat"):
        if fmt.get("type") == "NumberFormat":
            assert fmt.findtext("UseLocalSetting") == "False"


@pytest.mark.parametrize("report", REPORTS)
def test_the_template_carries_no_database_connection_or_local_path(report):
    text = report_text(report)
    database = report_tree(report).find("Dictionary/Databases/SQLite")
    assert database is not None and database.findtext("ConnectionStringEncrypted") in (None, "")
    for value in ("/Users/", "/home/", "file://", "C:\\", "C:/"):
        assert value not in text


@pytest.mark.parametrize("report", REPORTS)
def test_visible_report_text_is_english(report):
    visible = "\n".join(element.text or "" for element in report_tree(report).iter("Text")
                        if "{" not in (element.text or ""))
    german = re.compile(r"\b(Szenario|Studie|Auslastung|Spannung|Zeitpunkt|Ergebnis|Grenzwert|Modell|Untersuchung|"
                        r"Referenz|Leitung|Transformator|Knoten|Einheit|Beschreibung|Erstellt)\b", re.IGNORECASE)
    assert german.search(visible) is None


def test_every_published_field_is_printed_or_retained():
    # The report database holds only what the report prints: a field no page and no data source reads is
    # computed for the script itself (UNPUBLISHED_FIELDS) or kept on purpose for the structured values below.
    root = report_tree(NAME)
    sources = {source.findtext("Name"): source for source in root.findall("./Dictionary/DataSources/*")}
    tables = {name: re.search(r'FROM "([^"]+)"', source.findtext("SqlCommand"))[1] for name, source in sources.items()}
    used = {(tables[name], field) for name, source in sources.items()
            for field in re.findall(r'"([a-z_]+)"', source.findtext("SqlCommand"))}
    for page in root.find("Pages"):
        used.update((tables[source], field) for source, field in
                    re.findall(r"\b(Scripted[A-Za-z]+)\.([a-z_]+)\b", _decode(ET.tostring(page, encoding="unicode"))))
    declared = {(name, field) for name, fields in gl.TABLES for field, _kind in fields}
    retained = {("ScriptedIntensity", "element_type"), ("ScriptedElementRanking", "element_type"),
                ("ScriptedElementRanking", "violation"), ("ScriptedListCounts", "shown"), ("ScriptedListCounts", "total"),
                ("ScriptedContingencyEpisodes", "level"), ("ScriptedContingencyEvents", "level"),
                ("ScriptedContingencyRegister", "level"), ("ScriptedOutageWindows", "case_order"),
                ("ScriptedQualityRegister", "case_order"),
                # The verdict of every case as structured values, also for a case that was not calculated.
                ("ScriptedCases", "period_text"), ("ScriptedCases", "priority"), ("ScriptedCases", "equipment_name"),
                ("ScriptedCases", "assessment"), ("ScriptedCases", "assessment_detail"), ("ScriptedCases", "violation")}
    assert declared - used == retained
