"""The report data contract of main.py: TABLES, REQUIRED_FIELDS, TABLE_INFO and DESIGNER_SOURCES, and how the
dictionaries of the four report templates follow it."""

from __future__ import annotations

import importlib.util
import re
from xml.etree import ElementTree as ET

from _paths import REPORTS, delivered, report_files

SPEC = importlib.util.spec_from_file_location("outage_assessment_contract", delivered("main.py"))
gl = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gl)
TYPES = {"System.String": "string", "System.Int32": "integer", "System.Double": "number"}


def _sources(report):
    dictionary, _pages = report_files(report)
    found = {}
    for source in ET.parse(dictionary).getroot().find("DataSources"):
        sql = source.findtext("SqlCommand")
        table = re.search(r'FROM "([^"]+)"', sql).group(1)
        order = re.search(r" ORDER BY (.*)$", sql)
        found[source.findtext("Name")] = (table, order.group(1) if order else None,
                                          tuple((value.text.split(",")[0], TYPES[value.text.split(",")[1]])
                                                for value in source.findall("Columns/value")))
    return found


def test_every_table_is_described_once():
    assert set(gl.TABLE_INFO) == set(dict(gl.TABLES)) == set(gl.REQUIRED_FIELDS)
    assert len(gl.TABLES) == len(dict(gl.TABLES)), "no table declared twice"
    for name, (since, order, purpose) in gl.TABLE_INFO.items():
        assert since in (gl.LEGACY_CONTRACT, gl.DATA_CONTRACT_VERSION), name
        assert purpose and purpose == purpose.strip(), name
        fields = {field for field, _kind in dict(gl.TABLES)[name]}
        assert set(gl.REQUIRED_FIELDS[name]) <= fields, name
        for column in re.findall(r'"([a-z_]+)"', order or ""):
            assert column in fields, (name, column)


def test_designer_sources_read_a_published_table_and_publish_nothing_twice():
    for name, (table, order) in gl.DESIGNER_SOURCES.items():
        assert name not in dict(gl.TABLES) and table in dict(gl.TABLES)
        assert order and order != gl.TABLE_INFO[table][1], "another order is the only reason for a second source"
    assert "ScriptedContingencyEventRegister" in gl.DESIGNER_SOURCES


def test_master_gridlens_reads_the_whole_contract_in_the_contract_order():
    sources = _sources("MASTER_GRIDLENS")
    tables = dict(gl.TABLES)
    expected = {name: (name, gl.TABLE_INFO[name][1], tables[name]) for name in tables}
    expected.update((name, (table, order, tables[table])) for name, (table, order) in gl.DESIGNER_SOURCES.items())
    assert sources == expected


def test_the_7_3_templates_read_only_contract_7_3_and_keep_their_own_order():
    legacy = {name for name, (since, _order, _purpose) in gl.TABLE_INFO.items() if since == gl.LEGACY_CONTRACT}
    for report in REPORTS:
        sources = _sources(report)
        assert set(sources) == legacy, report
        assert all(table == name for name, (table, _order, _columns) in sources.items()), report
    detail = _sources("MASTER_OUTAGE_ASSESSMENT_DETAIL")["ScriptedContingencyEvents"][1]
    assert detail == gl.DESIGNER_SOURCES["ScriptedContingencyEventRegister"][1], "the detail report's register order"


def test_required_fields_are_never_empty_and_other_fields_may_be():
    payload = gl.empty_payload()
    payload["ScriptedReportMeta"].append({field: "x" for field in gl.REQUIRED_FIELDS["ScriptedReportMeta"]})
    for name, fields in gl.TABLES:
        if name == "ScriptedReportMeta":
            continue
        kinds = dict(fields)
        row = {field: (1 if kinds[field] != "string" else "x") for field in gl.REQUIRED_FIELDS[name]}
        payload[name].append(dict(row))
    gl.validate_payload(payload)
    for name in ("ScriptedIntensity", "ScriptedCases"):
        broken = {key: [dict(row) for row in rows] for key, rows in payload.items()}
        broken[name][0].pop(gl.REQUIRED_FIELDS[name][-1])
        try:
            gl.validate_payload(broken)
        except ValueError as exc:
            assert "required field is missing" in str(exc)
        else:
            raise AssertionError(name + ": a missing required field must stop the publication")
