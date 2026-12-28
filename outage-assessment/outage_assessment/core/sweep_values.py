"""The n-1 values of one study time as whole columns.

A year with hourly study times holds tens of millions of values. As a dict entry each, they take minutes and gigabytes
inside PowerFactory; as columns they pass through it untouched. SweepValues reads like the dict
{(contingency, element, quantity): value or None} and becomes one only where the values are used, one study time at a time.
"""

from __future__ import annotations

import itertools
from array import array
from collections.abc import Mapping

# Marks in a column. A value is always finite, and unlike NaN these can be counted and compared.
UNRECORDED = float('-inf')      # code 3, inside the recording limits: None in the dict
UNREADABLE = float('inf')       # neither a value nor code 3: not in the dict


class SweepValues(Mapping):
    """`contingencies` names the rows, `columns` = ((element, quantity), ...) the columns, `cells` holds one
    array('d') per column. Not changed after it was built."""

    __slots__ = ('contingencies', 'columns', 'cells', '_places')

    def __init__(self, contingencies, columns, cells):
        self.contingencies, self.columns, self.cells = contingencies, columns, cells
        self._places = None

    def __reduce__(self):
        return SweepValues, (self.contingencies, self.columns, self.cells)

    def as_dict(self, unrecorded=True):
        """The values as a dict; without `unrecorded` the cells inside the recording limits are left out."""
        found = {}
        for (element, quantity), cells in zip(self.columns, self.cells):
            keys = zip(self.contingencies, itertools.repeat(element), itertools.repeat(quantity))
            if UNRECORDED not in cells and UNREADABLE not in cells:
                found.update(zip(keys, cells))
                continue
            for key, value in zip(keys, cells):
                if value == UNRECORDED:
                    if unrecorded:
                        found[key] = None
                elif value != UNREADABLE:
                    found[key] = value
        return found

    def __getitem__(self, key):
        if self._places is None:
            self._places = ({name: row for row, name in enumerate(self.contingencies)},
                            {name: column for column, name in enumerate(self.columns)})
        contingency, element, quantity = key
        value = self.cells[self._places[1][element, quantity]][self._places[0][contingency]]
        if value == UNREADABLE:
            raise KeyError(key)
        return None if value == UNRECORDED else value

    def __iter__(self):
        return iter(self.as_dict())

    def items(self):
        return self.as_dict().items()

    def values(self):
        return self.as_dict().values()

    def __len__(self):
        return sum(len(cells) - cells.count(UNREADABLE) for cells in self.cells)

    def unrecorded(self):
        """How many cells lie inside the recording limits."""
        return sum(cells.count(UNRECORDED) for cells in self.cells)

    def of_contingencies(self, wanted):
        """The rows of the contingencies in `wanted` only."""
        kept = [contingency in wanted for contingency in self.contingencies]
        if all(kept):
            return self
        return SweepValues(tuple(itertools.compress(self.contingencies, kept)), self.columns,
                           [array('d', itertools.compress(cells, kept)) for cells in self.cells])


def plain_values(values):
    """The values of one study time as a dict, for many single lookups."""
    return values.as_dict() if isinstance(values, SweepValues) else values


def recorded_values(values):
    """{key: value} without the cells inside the recording limits."""
    if isinstance(values, SweepValues):
        return values.as_dict(unrecorded=False)
    return {key: value for key, value in values.items() if value is not None}


def unrecorded_count(values):
    return values.unrecorded() if isinstance(values, SweepValues) else list(values.values()).count(None)


def contingencies_with_values(values):
    """The contingencies with at least one cell that is a value or inside the recording limits."""
    if isinstance(values, SweepValues) and values.cells and any(UNREADABLE not in cells for cells in values.cells):
        return set(values.contingencies)
    return {key[0] for key in values}


def values_of_contingencies(values, wanted):
    """The values of one study time for the contingencies in `wanted` only."""
    if isinstance(values, SweepValues):
        return values.of_contingencies(wanted)
    return {key: value for key, value in values.items() if key[0] in wanted}
