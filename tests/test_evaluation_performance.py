"""The n-1 evaluation does its repeated work once: limits per element or kind, not per value.

Counted calls, not seconds: the result must not depend on the machine.
"""

from __future__ import annotations

import math

import pytest

from outage_assessment import settings
from outage_assessment.core import classification, comparison_n1, statistics


@pytest.fixture(autouse=True)
def _defaults():
    settings.reset_settings()
    yield
    settings.reset_settings()


@pytest.mark.parametrize("value, found", [
    (1.5, 1.5), (2, 2.0), (0.0, 0.0), (True, None), (False, None), (None, None), ("3", None),
    (float("nan"), None), (float("inf"), None), (-float("inf"), None),
])
def test_only_a_finite_number_is_a_measured_value(value, found):
    measured = classification._measured(value)
    assert measured == found and type(measured) is type(found)


def test_a_float_of_a_subclass_is_still_a_measured_value():
    class Reading(float):
        pass

    assert classification._measured(Reading(4.0)) == 4.0 and math.isnan(Reading("nan"))
    assert classification._measured(Reading("nan")) is None


def _counted(monkeypatch, module, name):
    calls, real = [], getattr(module, name)

    def count(*args, **kwargs):
        calls.append(args)
        return real(*args, **kwargs)
    monkeypatch.setattr(module, name, count)
    return calls


class _Reader:
    meta = {'elements': {'L1': 'L1', 'L2': 'L2'}, 'categories': {'L1': 'line', 'L2': 'line'},
            'nominal_kv': {'L1': 110.0, 'L2': 110.0}}
    times = [0.0, 3600.0, 7200.0]

    def read(self, moment):
        return {'K1', 'K2'}, {(contingency, element, 'loading'): 120.0 for contingency in ('K1', 'K2')
                              for element in ('L1', 'L2')}, set()


def test_the_limits_of_an_element_are_read_once_for_the_statistics_of_a_level(monkeypatch):
    calls = _counted(monkeypatch, statistics, 'element_thresholds')
    found = statistics.level_statistics('run', 'n-1', _Reader())
    assert found['violation_events'] == 12 and found['critical']['line'] == 2
    assert len(calls) == 2


def test_the_comparison_builds_one_limit_definition_per_kind_of_element(monkeypatch):
    calls = _counted(monkeypatch, comparison_n1, 'n1_limit')
    sweep = {'times': {moment: _Reader().read(moment)[1] for moment in _Reader.times},
             'present': {moment: {'K1', 'K2'} for moment in _Reader.times}, 'absent': {},
             'elements': _Reader.meta['elements'], 'categories': _Reader.meta['categories'],
             'nominal_kv': _Reader.meta['nominal_kv'], 'contingencies': {'K1': 'K1', 'K2': 'K2'}}
    found = comparison_n1.compare_n1(sweep, sweep)
    assert found['counts'] == {'PRE_EXISTING': 12}
    assert len(calls) == 1, "110 kV lines in loading are one kind"
