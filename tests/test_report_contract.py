"""The report data contract of main.py: TABLES, REQUIRED_FIELDS, TABLE_INFO and DESIGNER_SOURCES, and how the
dictionaries of the four report templates follow it."""

from __future__ import annotations

import importlib.util
import re
from xml.etree import ElementTree as ET

from _paths import delivered, report_files

SPEC = importlib.util.spec_from_file_location("outage_assessment_contract", delivered("main.py"))
gl = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gl)
TYPES = {"System.String": "string", "System.Int32": "integer", "System.Double": "number"}


def _sources(report):
    dictionary, _pages = report_files(report)
    found = {}
    for source in ET.parse(dictionary).getroot().find("DataSources"):
        sql = source.findtext("SqlCommand")
        query = re.fullmatch(r'SELECT \* FROM "([^"]+)"(?: WHERE (.*?))?(?: ORDER BY (.*))?', sql)
        assert query, (report, sql)
        name = source.findtext("Name")
        assert name == source.tag == source.findtext("Alias") and name not in found, (report, name)
        found[name] = (*query.groups(), tuple((field, TYPES[kind]) for field, kind in
                                             (value.text.split(",", 1) for value in source.findall("Columns/value"))))
    return found


def test_every_table_is_described_once():
    assert set(gl.TABLE_INFO) == set(dict(gl.TABLES)) == set(gl.REQUIRED_FIELDS)
    assert len(gl.TABLES) == len(dict(gl.TABLES)), "no table declared twice"
    for name, (since, order, purpose) in gl.TABLE_INFO.items():
        assert since in ("7.3", "7.4", "7.5", "7.7"), name
        assert purpose and purpose == purpose.strip(), name
        fields = {field for field, _kind in dict(gl.TABLES)[name]}
        assert set(gl.REQUIRED_FIELDS[name]) <= fields, name
        for column in re.findall(r'"([a-z_]+)"', order or ""):
            assert column in fields, (name, column)


def test_designer_sources_read_a_published_table_and_publish_nothing_twice():
    tables = dict(gl.TABLES)
    distribution = {gl.distribution_source(view, block): "ScriptedDistribution"
                    for view, *_rest in gl.DISTRIBUTION_VIEWS for block in range(1, gl.DISTRIBUTION_BLOCKS + 1)}
    assert {name: table for name, (table, _order, _where) in gl.DESIGNER_SOURCES.items()} == dict({
        "ScriptedContingencyEventRegister": "ScriptedContingencyEvents",
        "ScriptedThermalTotals": "ScriptedCriterionTotals",
    }, **distribution)
    # One chart source per view and block of cases; no digit in a source name.
    assert len(distribution) == len(gl.DISTRIBUTION_VIEWS) * gl.DISTRIBUTION_BLOCKS == 36
    assert not [name for name in gl.DESIGNER_SOURCES if any(char.isdigit() for char in name)]
    for name, (table, order, where) in gl.DESIGNER_SOURCES.items():
        assert name not in tables and table in tables
        assert where or order != gl.TABLE_INFO[table][1], name
        fields = dict(tables[table])
        assert set(re.findall(r'"([a-z_]+)"', " ".join(filter(None, (order, where))))) <= fields.keys(), name


def test_master_gridlens_reads_the_whole_contract_in_the_contract_order():
    sources = _sources("MASTER_GRIDLENS")
    tables = dict(gl.TABLES)
    expected = {name: (name, None, gl.TABLE_INFO[name][1], tables[name]) for name in tables}
    expected.update((name, (table, where, order, tables[table]))
                    for name, (table, order, where) in gl.DESIGNER_SOURCES.items())
    assert sources == expected


def test_the_tables_of_the_retired_7_3_templates_are_no_longer_published():
    # Contract 7.6 removed every table only MASTER_OUTAGE_ASSESSMENT, _DETAIL or _TABLES read.
    retired = {"ScriptedAppendixLine", "ScriptedAppendixTransformer", "ScriptedAppendixVoltage", "ScriptedCaseComparison",
               "ScriptedCaseCounts", "ScriptedCaseMetrics", "ScriptedCaseStatusCounts", "ScriptedClassificationMatrix",
               "ScriptedDetailLines", "ScriptedDetailTransformers", "ScriptedDetailVoltageHigh", "ScriptedDetailVoltageLow",
               "ScriptedEpisodes", "ScriptedPieLines", "ScriptedPieTransformers", "ScriptedReferenceFindings",
               "ScriptedTimeShare", "ScriptedTopLinesByCase", "ScriptedLineLoadingBars"}
    assert not retired & set(dict(gl.TABLES))
    assert gl.DATA_CONTRACT_VERSION == "7.7"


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
