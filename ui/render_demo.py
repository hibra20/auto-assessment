"""Render the report pages with invented demo data: python ui/render_demo.py

The rows come from the report builders of the package, fed with the fake networks of the tests. The PDF is written
to output/pdf-preview/ and marked as invented; nothing here comes from a PowerFactory model.
"""
import importlib.util
import re
import sqlite3
import sys
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

from pack_report import NAME, ROOT, harness

sys.path[:0] = [str(ROOT / 'tests'), str(ROOT / 'outage-assessment')]
from outage_assessment import contract
from outage_assessment.core import compare as core_compare
from outage_assessment.core import judgement as core_judgement
from outage_assessment.n1 import contingencies as n1_contingencies
from outage_assessment.pf import objects as pf_objects
from outage_assessment.report import payload as report_payload
from outage_assessment.report import publish as report_publish


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


n1_tests = load('demo_n1', ROOT / 'tests' / 'test_n1_core.py')
tables = load('demo_tables', ROOT / 'tests' / 'test_tabular_report.py')


def n1_entry(lose_a_contingency=False):
    analysis, records, plan, *_ = n1_tests._scenario()
    if lose_a_contingency:           # one contingency without a result row in (n-1)': shown as not assessable
        calculate = analysis.Execute

        def execute():
            outages = analysis._outages
            if analysis.isPlannedOutages:
                analysis._outages = outages[:-1]
            try:
                return calculate()
            finally:
                analysis._outages = outages
        analysis.Execute = execute
    elements_of = {pf_objects.object_key(o): {pf_objects.object_key(e) for e in els} for o, els in n1_contingencies.contingency_equipment(analysis)}
    request = {'background': [], 'assessments': ['n-0', 'n-1', "(n-1)'"]}
    return n1_tests._run_n1_case(analysis, plan, request, records, n1_tests.GRID, [], elements_of, True, {})


def demo_payload():
    series = [('line', 'L1', [50.0, 60.0, 90.0, 95.0, 90.0, 60.0]), ('voltage', 'Bus 1', [1.0] * 6)]
    reference = tables._result('REF', series)
    window = [(reference['hours'][0] * 3600.0, (reference['hours'][-1] + 1) * 3600.0)]
    core_compare.reference_episodes(reference)
    results = [reference]
    for number, peak in ((1, 112.4), (2, 96.0), (3, 98.0)):
        case = tables._result('C{}'.format(number), [('line', 'L1', [50.0, 60.0, 95.0, peak, 92.0, 60.0]),
                                                      ('voltage', 'Bus 1', [1.0, 0.99, 0.97, 0.97, 0.99, 1.0])])
        core_compare.compare_case(case, reference, window)
        results.append(case)
    core_judgement.judge_cases(results)
    results[1]['n1'] = n1_entry()
    results[2]['n1'] = {'status': 'NOT EVALUATED', 'reason': 'no study time inside the outage windows', 'times': 0}
    results[3]['n1'] = n1_entry(lose_a_contingency=True)
    request = {'run_id': 'DEMO', 'assessments': ['n-0', 'n-1', "(n-1)'"], 'records': [],
               'cases': [tables._plan('C{}'.format(number)) for number in (1, 2, 3)]}
    payload = report_payload.build_cases_payload(n1_tests.Obj('Demo study', 'IntCase'), results, 'Invented network',
                                     'Demo result', request, 'demo', 'DEMO')
    report_publish.validate_payload(payload)
    return payload


def write_data(payload, dictionary, target):
    """A .NET DataSet with schema: every data source of the dictionary, filled by its own SQL command."""
    database = sqlite3.connect(':memory:')
    for name, fields in contract.TABLES:
        columns = [field for field, _kind in fields]
        database.execute('CREATE TABLE "{}" ({})'.format(name, ','.join('"{}"'.format(c) for c in columns)))
        database.executemany('INSERT INTO "{}" VALUES ({})'.format(name, ','.join('?' * len(columns))),
                             [[row.get(c) for c in columns] for row in payload[name]])
    schema, rows = [], []
    for source in ET.parse(dictionary).getroot().find('DataSources'):
        columns = [value.text.split(',') for value in source.find('Columns')]
        cursor = database.execute(source.findtext('SqlCommand'))
        found = [item[0] for item in cursor.description]
        types = {'System.Int32': 'xs:int', 'System.Double': 'xs:double'}
        schema.append('<xs:element name="{}"><xs:complexType><xs:sequence>{}</xs:sequence></xs:complexType></xs:element>'.format(
            source.findtext('Name'), ''.join('<xs:element name="{}" type="{}" minOccurs="0"/>'.format(
                column, types.get(kind, 'xs:string')) for column, kind in columns)))
        for values in cursor:
            row = dict(zip(found, values))
            rows.append('<{0}>{1}</{0}>'.format(source.findtext('Name'), ''.join(
                '<{0}>{1}</{0}>'.format(column, escape(re.sub('[\x00-\x08\x0b\x0c\x0e-\x1f]', '', str(row[column]))))
                for column, _kind in columns if row.get(column) is not None)))
    target.write_text(
        '<?xml version="1.0" encoding="utf-8"?><Data>'
        '<xs:schema id="Data" xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:msdata="urn:schemas-microsoft-com:xml-msdata">'
        '<xs:element name="Data" msdata:IsDataSet="true"><xs:complexType><xs:choice minOccurs="0" maxOccurs="unbounded">'
        + ''.join(schema) + '</xs:choice></xs:complexType></xs:element></xs:schema>' + ''.join(rows) + '</Data>',
        encoding='utf-8')


if __name__ == '__main__':
    pages = ROOT / 'designer-pages' / NAME
    out = ROOT / 'output' / 'pdf-preview'
    out.mkdir(parents=True, exist_ok=True)
    data = out / 'demo-data.xml'
    write_data(demo_payload(), pages / (NAME + '.dct'), data)
    harness(pages, data, out, '--full', '--compile', '--mark', 'INVENTED DEMO DATA', *sys.argv[1:])
