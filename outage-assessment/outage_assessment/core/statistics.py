"""Statistics of a complete n-1 or QDS result per criterion, element, contingency and time."""

from __future__ import annotations

import heapq

from ..values import format_limit
from ..settings import NUMERIC_TOLERANCE, loading_limit, voltage_limits
from ..state import with_progress
from .series import MISSING
from .operation import offline_at
from .classification import STATE_OK, _measured, _recording_sides, classification_parameters
from .criteria import (
    CRITERION_QUANTITY, CRITERION_UNIT, POST_FAULT_PHASE, QUALITY_STATUSES, QUANTITY_CRITERIA, REFERENCE_VIOLATED,
    REPORT_CATEGORY, STATE_NOT_RECORDED_CELL, STATUS_PRIORITY, STATUS_RANK, VIOLATION_STATUSES, _inside_recording,
    classify_criterion, criterion_violation, element_thresholds)
from .comparison_n1 import (
    NO_SCENARIO_VALUE, SWITCHED_OFF, missing_value_cause, not_in_operation_at, unmatched_contingencies)


# Where a (study time, contingency) pair or a value of it belongs. Every one is in exactly one of them; 'other' stays 0
# unless a source holds no row for a reason none of the others names.
BALANCE_CATEGORIES = ('evaluated', 'not_compared', 'failed', 'missing', 'screened_out', 'not_applicable', 'other')
# The category a contingency without a row to compare falls into, by the status unmatched_contingencies() gives it.
# How the cause of an unrecorded value begins that the recording limits do not prove to be no violation.
UNPROVEN_CAUSE = 'values inside the recording limits do not prove the '
UNMATCHED_CATEGORY = {None: 'not_compared', 'FAILED': 'failed', 'NOT_APPLICABLE': 'not_applicable',
                      'NOT_EVALUATED': 'missing'}


class ScenarioAggregate:
    """Streaming comparison of one (n-1)' scenario with n-1 and every statistic the reports need.

    add_time() takes the reference and the scenario of one study time (from
    LoadedSweep.read() or a synthetic source) and keeps only aggregates:
    nothing grows with time x contingency x element except the findings
    themselves. Cells inside the recording limits are counted, not stored.
    Elements the scenario's planned outages switch off are left out (they
    are no finding and no OK), those of `off_at` only at their times. Call finish() once for the statistics.
    """

    def __init__(self, run_id, scenario_id, meta, contingencies, requested_times, switched_off=(),
                 contingency_elements=None, recording=None, parameters=None, event_limit=None):
        self.run_id, self.scenario_id = run_id, scenario_id
        self.meta = meta
        self._contingencies = list(contingencies or ())
        self.requested_times = sorted(requested_times)
        self.switched_off = set(switched_off)
        self.contingency_elements = contingency_elements or {}
        self.recording = recording or {}
        self.parameters = parameters or classification_parameters()
        self.event_limit = event_limit
        self.thresholds = {}
        self.events = {status: 0 for status in STATUS_PRIORITY}
        self.element_status = {}
        self.element_extremes = {}
        self.new_elements, self.worsened_elements, self.critical_elements = set(), set(), set()
        self.critical_contingencies, self.critical_times = set(), set()
        self.max_violation, self.max_worsening = {}, {}
        self.register = {}
        self.time_rows = []
        self.quality = {}
        self.episodes, self._open = [], {}
        self._top, self.events_listed = [], 0
        self.screened = False
        # The flow estimate calculated only the study times it selected; the others are left out, not missing.
        self.chosen_times, self.times_left_out = False, []
        # {study time: contingencies} when n-1 was calculated only for these (n1_targets), else None.
        self.targets = None
        # {'reference' and 'scenario': {study time: contingencies not in operation then}}; None: see not_in_operation_at.
        self.gone = None
        # {study time: elements the case switches off only then} (switched_off_by_case); `switched_off` are off all the time.
        self.off_at = {}
        # {study time: contingencies that did not converge} in n-1 and in (n-1)'.
        self.nonconverged = {}, {}
        self.examined_pairs = self.pairs_not_applicable = self.pairs_failed = self.pairs_missing_time = 0
        self.unreadable = 0
        # By (element, criterion) the cells classified outside a pair.
        self.outside_pairs = {}
        self.balance = {kind: dict.fromkeys(BALANCE_CATEGORIES, 0) for kind in ('pairs', 'cells')}
        self.pairs_applicable = {'reference': 0, 'case': 0}
        self.contingencies_in_case, self.contingencies_selected = set(), set()
        # Cells of elements not in operation at their time (no REF value): left out, only counted; by (element, criterion).
        self.not_in_operation, self.resting_cells = 0, {}
        self.times_calculated, self.contingencies_applicable = [], set()
        self._group_counts, self._group_size = None, -1

    @property
    def contingencies(self):
        """The contingencies defined: as given, else every contingency the sources have named so far."""
        return self._contingencies or list(self.meta['contingencies'])

    # --- helpers --------------------------------------------------------------------
    def _monitored(self):
        return [element for element in self.meta['elements'] if element not in self.switched_off]

    def _groups(self):
        """{(criterion, threshold): monitored elements} to count unrecorded cells without visiting elements."""
        if self._group_counts is None or self._group_size != len(self.meta['elements']):
            self._group_size = len(self.meta['elements'])
            groups = {}
            for element in self._monitored():
                for criterion, threshold in self._thresholds(element).items():
                    groups[(criterion, threshold)] = groups.get((criterion, threshold), 0) + 1
            self._group_counts = groups
        return self._group_counts

    def _thresholds(self, element):
        found = self.thresholds.get(element)
        if found is None:
            found = self.thresholds[element] = element_thresholds(self.meta, element)
        return found

    def _cells(self):
        return sum(self._groups().values())

    def _quality(self, moment, contingency, status, cause, cells):
        key = (moment, contingency, status, cause)
        self.quality[key] = self.quality.get(key, 0) + cells

    def _register(self, contingency):
        entry = self.register.get(contingency)
        if entry is None:
            entry = self.register[contingency] = {'examined': 0, 'not_applicable': 0, 'failed': 0, 'missing': 0,
                                                  'critical_times': set(), 'elements': set(), 'worst': None,
                                                  # {element: (last study time, study times)} without a usable value
                                                  'unread': {},
                                                  'events': {status: 0 for status in VIOLATION_STATUSES}}
        return entry

    # --- one study time -----------------------------------------------------------------
    def add_time(self, index, moment, reference, scenario):
        """One study time; `reference`/`scenario` are (contingencies, values, unreadable) or None when not calculated."""
        cells = self._cells()
        if reference is None and scenario is None and self.chosen_times:
            self._leave_out(index, moment, cells)
            return
        if reference is None or scenario is None:
            side = 'n-1 reference' if reference is None else "(n-1)' scenario"
            gone = self._gone_at(moment)
            missing = [contingency for contingency in self.contingencies if contingency not in gone]
            self.pairs_missing_time += len(missing)
            self.events['NOT_EVALUATED'] += len(missing) * cells
            self._quality(moment, '*', 'NOT_EVALUATED', 'study time not calculated in the ' + side,
                          len(missing) * cells)
            self.pairs_not_applicable += len(gone)
            self.events['NOT_APPLICABLE'] += len(gone) * cells
            for contingency in sorted(gone):
                self._quality(moment, contingency, 'NOT_APPLICABLE', SWITCHED_OFF, cells)
            for contingency in sorted(self.contingencies):
                self._register(contingency)['not_applicable' if contingency in gone else 'missing'] += 1
            self._balance_pairs('missing', missing, cells)
            self._balance_pairs('not_applicable', gone, cells)
            self._applicable(moment, self.contingencies)
            self._close_episodes(index)
            return
        self.times_calculated.append(moment)
        events_before, resting_before = dict(self.events), self.not_in_operation
        outside_before = sum(self.outside_pairs.values())
        ref_present, ref_values, ref_absent = reference
        scen_present, scen_values, scen_absent = scenario
        examined = ref_present & scen_present
        wanted = None if self.targets is None else self.targets.get(moment) or ()
        gone_reference, gone_scenario = not_in_operation_at(
            self.gone, moment, self.switched_off, self.contingency_elements)
        unmatched = unmatched_contingencies(
            ref_present, scen_present, self.contingencies, (gone_reference, gone_scenario), wanted, self.screened)
        not_needed = set()
        for contingency, (status, cause) in sorted(unmatched.items()):
            if status is None:
                not_needed.add(contingency)
                continue
            self.events[status] += cells
            self._quality(moment, contingency, status, cause, cells)
            if status == 'FAILED':
                self.pairs_failed += 1
                self._register(contingency)['failed'] += 1
            elif status == 'NOT_APPLICABLE':
                self.pairs_not_applicable += 1
                self._register(contingency)['not_applicable'] += 1
            else:       # critical in (n-1)', but its n-1 was not calculated
                self.pairs_missing_time += 1
                self._register(contingency)['missing'] += 1
        for contingency in sorted(examined):
            self._register(contingency)['examined'] += 1
        self.examined_pairs += len(examined)
        time_elements, time_contingencies, time_caused, time_reference = set(), set(), set(), set()
        self._extremes_now = {}
        explicit_groups = {}
        unreadable = (ref_absent | scen_absent)
        off_now = (self.off_at.get(moment) or frozenset()) & self.meta['elements'].keys() - self.switched_off
        for element in off_now:     # nothing to assess then: like an element that is not in operation
            for criterion, threshold in self._thresholds(element).items():
                explicit_groups[criterion, threshold] = explicit_groups.get((criterion, threshold), 0) + len(examined)
                self.resting_cells[element, criterion] = self.resting_cells.get((element, criterion), 0) + len(examined)
                self.not_in_operation += len(examined)
        failed = [found.get(moment) or () for found in self.nonconverged]
        keys = set(ref_values) | set(scen_values) | unreadable
        seen = set()
        # In a fixed order: a set has another one in every process, and ties name the first found.
        for contingency, element, quantity in sorted(keys):
            if contingency in not_needed:
                # n-1 was not calculated, and no n-1 value would change this: (n-1)' has none for the element.
                if (contingency, element, quantity) not in scen_absent or offline_at(element, moment):
                    continue
            elif contingency not in examined:
                continue
            if element in self.switched_off or element in off_now or element not in self.meta['elements']:
                continue
            for criterion in QUANTITY_CRITERIA[quantity]:
                threshold = self._thresholds(element).get(criterion)
                if (contingency, element, criterion) in seen:
                    continue
                seen.add((contingency, element, criterion))
                if contingency in not_needed:
                    self.outside_pairs[(element, criterion)] = self.outside_pairs.get((element, criterion), 0) + 1
                else:
                    explicit_groups[(criterion, threshold)] = explicit_groups.get((criterion, threshold), 0) + 1
                key = (contingency, element, quantity)
                if key in unreadable:
                    if key in ref_absent and offline_at(element, moment):
                        self.not_in_operation += 1
                        self.resting_cells[(element, criterion)] = self.resting_cells.get((element, criterion), 0) + 1
                        continue
                    outcome = {'status': 'NOT_EVALUATED', 'change': None, 'delta': None,
                               'reference_violation': None, 'scenario_violation': None, 'indicators': []}
                    self.unreadable += 1
                    self._quality(moment, contingency, 'NOT_EVALUATED', NO_SCENARIO_VALUE if contingency in not_needed else
                                  missing_value_cause(contingency in failed[0], contingency in failed[1],
                                                      key not in ref_absent), 1)
                    ref_value = scen_value = None
                else:
                    ref_value, scen_value = ref_values.get(key), scen_values.get(key)
                    outcome = classify_criterion(
                        criterion, threshold,
                        (STATE_OK, ref_value) if ref_value is not None else (STATE_NOT_RECORDED_CELL, None),
                        (STATE_OK, scen_value) if scen_value is not None else (STATE_NOT_RECORDED_CELL, None),
                        self.parameters, self.recording)
                self._record(index, moment, contingency, element, criterion, threshold, ref_value, scen_value, outcome,
                             time_elements, time_contingencies, time_caused, time_reference)
        # Cells not recorded on either side: inside the recording limits, counted by threshold group.
        for (criterion, threshold), members in self._groups().items():
            implicit = members * len(examined) - explicit_groups.get((criterion, threshold), 0)
            if implicit <= 0:
                continue
            margin = self.parameters[CRITERION_QUANTITY[criterion]]['limit'] + self.parameters['numeric']
            if all(_inside_recording(criterion, bounds.get(CRITERION_QUANTITY[criterion]), threshold, margin)
                   for bounds in _recording_sides(self.recording)):
                self.events['OK'] += implicit
            else:
                self.events['NOT_EVALUATED'] += implicit
                self._quality(moment, '*', 'NOT_EVALUATED', UNPROVEN_CAUSE + criterion.replace('_', ' ') + ' limit',
                              implicit)
        # The balance: what the statuses counted, then the pairs that hold no result at all.
        counted = {status: self.events[status] - events_before[status] for status in self.events}
        found = self.balance['cells']
        found['evaluated'] += sum(counted[status] for status in VIOLATION_STATUSES + ('RESOLVED', 'OK'))
        found['not_compared'] += counted['NOT_COMPARABLE']
        found['failed'] += counted['FAILED']
        found['missing'] += counted['NOT_EVALUATED']
        found['not_applicable'] += counted['NOT_APPLICABLE'] + self.not_in_operation - resting_before
        # n-1 not needed: (n-1)' was calculated, but for the cells a status above already counted.
        found['not_compared'] += len(not_needed) * cells - (sum(self.outside_pairs.values()) - outside_before)
        universe = set(self.contingencies) | examined | set(unmatched)
        self._balance_pairs('evaluated', examined)
        for contingency in universe - examined:
            if contingency in unmatched:
                self._balance_pairs(UNMATCHED_CATEGORY[unmatched[contingency][0]], (contingency,))
            elif contingency in gone_reference or contingency in gone_scenario:
                self._register(contingency)['not_applicable'] += 1
                self._balance_pairs('not_applicable', (contingency,), cells)
            else:
                self._balance_pairs('screened_out' if self.screened else 'other', (contingency,), cells)
        self.contingencies_selected |= examined | {key for key, (status, _cause) in unmatched.items()
                                                   if status != 'NOT_APPLICABLE'}
        self._applicable(moment, universe)
        self._close_episodes(index)
        self.time_rows.append({'time': moment, 'critical_elements': len(time_elements),
                               'critical_contingencies': len(time_contingencies), 'caused_elements': len(time_caused),
                               'reference_elements': len(time_reference), 'critical_set': time_elements,
                               'caused_set': time_caused, 'reference_set': time_reference,
                               'extremes': self._extremes_now})

    def _leave_out(self, index, moment, cells):
        """A study time the flow estimate did not select: screened out, apart from what is not in operation then."""
        self.times_left_out.append(moment)
        gone = self._gone_at(moment)
        for contingency in sorted(self.contingencies):
            entry = self._register(contingency)
            entry['not_applicable'] += contingency in gone
        self._balance_pairs('not_applicable', gone, cells)
        self._balance_pairs('screened_out', set(self.contingencies) - gone, cells)
        self._applicable(moment, self.contingencies)
        self._close_episodes(index)

    def _gone_at(self, moment):
        """The defined contingencies with nothing to compare at `moment`, whether or not anything was calculated then."""
        gone_reference, gone_scenario = not_in_operation_at(
            self.gone, moment, self.switched_off, self.contingency_elements)
        return set(self.contingencies) & (set(gone_reference) | set(gone_scenario))

    def _balance_pairs(self, category, contingencies, cells=None):
        """Count the pairs of one study time in `category`; with `cells` also that many values for each of them."""
        self.balance['pairs'][category] += len(contingencies)
        if cells is not None:
            self.balance['cells'][category] += len(contingencies) * cells

    def _applicable(self, moment, contingencies):
        """Which contingencies are an outage at all at `moment`, in the reference and in the planning case."""
        gone_reference, gone_scenario = not_in_operation_at(
            self.gone, moment, self.switched_off, self.contingency_elements)
        in_case = set(contingencies) - set(gone_scenario)
        self.contingencies_in_case |= in_case
        self.pairs_applicable['case'] += len(in_case)
        self.pairs_applicable['reference'] += len(set(contingencies) - set(gone_reference))

    def _record(self, index, moment, contingency, element, criterion, threshold, ref_value, scen_value, outcome,
                time_elements, time_contingencies, time_caused, time_reference):
        status = outcome['status']
        if status in REFERENCE_VIOLATED:
            time_reference.add(element)
        self.events[status] += 1
        if status == 'NOT_EVALUATED' or (status == 'NOT_COMPARABLE' and outcome['scenario_violation'] is not None):
            unread = self._register(contingency)['unread']
            last, count = unread.get(element, (None, 0))
            if last != moment:      # a node has two criteria at one study time
                unread[element] = moment, count + 1
        counts = self.element_status.setdefault(element, {})
        counts[(criterion, status)] = counts.get((criterion, status), 0) + 1
        if scen_value is not None:     # the highest and lowest recorded value of this study time per kind of element
            category = self.meta['categories'].get(element, 'line')
            for sense in ('max',) if criterion == 'loading' else ('min', 'max'):
                current = self._extremes_now.get((category, sense))
                if current is None or (scen_value > current[0] if sense == 'max' else scen_value < current[0]):
                    self._extremes_now[category, sense] = (scen_value, element)
        for side, value in (('reference', ref_value), ('scenario', scen_value)):
            if value is None:
                continue
            size = criterion_violation(criterion, value, threshold)
            extremes = self.element_extremes.setdefault(element, {})
            current = extremes.get((criterion, side))
            if size is not None and (current is None or size > current[0]):
                extremes[(criterion, side)] = (size, value, moment, contingency)
        if status not in VIOLATION_STATUSES:
            return
        violation = outcome['scenario_violation']
        self.critical_elements.add(element)
        self.critical_contingencies.add(contingency)
        self.critical_times.add(moment)
        time_elements.add(element)
        time_contingencies.add(contingency)
        if status == 'NEW':
            self.new_elements.add(element)
            time_caused.add(element)
        elif status == 'WORSENED':
            self.worsened_elements.add(element)
            time_caused.add(element)
        register = self._register(contingency)
        register['critical_times'].add(moment)
        register['elements'].add(element)
        register['events'][status] += 1
        finding = (STATUS_RANK[status], -(violation or 0.0), element, moment)
        if register['worst'] is None or finding < register['worst'][0]:
            register['worst'] = (finding, status, element, criterion, moment, violation)
        best = self.max_violation.get(criterion)
        if violation is not None and (best is None or violation > best['violation']):
            self.max_violation[criterion] = self._key(moment, contingency, element, criterion, threshold, ref_value,
                                                      scen_value, outcome)
        change = outcome['change']
        best = self.max_worsening.get(criterion)
        if change is not None and change > 0 and (best is None or change > best['change']):
            self.max_worsening[criterion] = self._key(moment, contingency, element, criterion, threshold, ref_value,
                                                      scen_value, outcome)
        self._episode(index, moment, contingency, element, criterion, status, violation)
        self.events_listed += 1
        priority = (-STATUS_RANK[status], violation or 0.0, abs(change or 0.0))
        item = (priority, self.events_listed, (moment, contingency, element, criterion, threshold, ref_value, scen_value,
                                               status, violation, change))
        # Every finding is kept (event_limit None); a limit is only used by tests of the ordering.
        if self.event_limit is None or len(self._top) < self.event_limit:
            heapq.heappush(self._top, item)
        elif item > self._top[0]:
            heapq.heapreplace(self._top, item)

    def _key(self, moment, contingency, element, criterion, threshold, ref_value, scen_value, outcome):
        """A finding with its complete comparison key, for extremes and the event register."""
        return {
            'run_id': self.run_id,
            'scenario_id': self.scenario_id,
            'time': moment,
            'contingency': contingency,
            'phase': POST_FAULT_PHASE,
            'element': element,
            'criterion': criterion,
            'unit': CRITERION_UNIT[criterion],
            'threshold': threshold,
            'reference_value': ref_value,
            'scenario_value': scen_value,
            'violation': outcome.get('scenario_violation'),
            'change': outcome.get('change'),
            'delta': outcome.get('delta'),
            'status': outcome['status'],
        }

    # --- episodes: consecutive examined study times with the same finding ---------------------
    def _episode(self, index, moment, contingency, element, criterion, status, violation):
        key = (contingency, element, criterion, status)
        episode = self._open.get(key)
        if episode is not None and episode['last_index'] == index - 1:
            episode.update(last_index=index, last=moment, points=episode['points'] + 1)
            if (violation or 0.0) > (episode['peak'] or 0.0):
                episode.update(peak=violation, peak_time=moment)
            return
        if episode is not None:
            self.episodes.append(episode)
        self._open[key] = {'scenario_id': self.scenario_id, 'contingency': contingency, 'element': element,
                           'criterion': criterion, 'phase': POST_FAULT_PHASE, 'status': status, 'first': moment,
                           'last': moment, 'last_index': index, 'points': 1, 'peak': violation, 'peak_time': moment}

    def _close_episodes(self, index):
        for key in [key for key, episode in self._open.items() if episode['last_index'] < index]:
            self.episodes.append(self._open.pop(key))

    # --- result -----------------------------------------------------------------------------
    def finish(self):
        """Every statistic of the scenario; counts of distinct elements are never sums of event counts."""
        for episode in self._open.values():
            self.episodes.append(episode)
        self._open = {}
        categories = self.meta['categories']
        grids = self.meta.get('grids', {})

        def by_category(elements):
            counted = {category: 0 for category in ('line', 'transformer', 'node')}
            for element in elements:
                counted[REPORT_CATEGORY.get(categories.get(element), 'line')] += 1
            return counted
        monitored = self._monitored()
        implicit_unassessed = set()
        for element in monitored:
            for criterion, threshold in self._thresholds(element).items():
                quantity = CRITERION_QUANTITY[criterion]
                margin = self.parameters[quantity]['limit'] + self.parameters['numeric']
                if not all(_inside_recording(criterion, bounds.get(quantity), threshold, margin)
                           for bounds in _recording_sides(self.recording)):
                    implicit_unassessed.add((element, criterion))
        scope = {}
        for element in monitored:
            kv = self.meta.get('nominal_kv', {}).get(element)
            key = (grids.get(element) or '', '{} kV'.format(format_limit(kv)) if kv else '-',
                   REPORT_CATEGORY.get(categories.get(element), 'line'))
            entry = scope.setdefault(key, {'monitored': 0, 'critical': 0, 'incomplete': 0})
            entry['monitored'] += 1
            entry['critical'] += element in self.critical_elements
            explicit = self.element_status.get(element, {})
            unknown_implicit = any(
                (element, criterion) in implicit_unassessed and self.examined_pairs > sum(
                    count for (found, _status), count in explicit.items() if found == criterion) - self.outside_pairs.get(
                        (element, criterion), 0) + self.resting_cells.get((element, criterion), 0)
                for criterion in self._thresholds(element))
            entry['incomplete'] += bool(self.pairs_failed or self.pairs_missing_time or unknown_implicit or
                                       any(status in QUALITY_STATUSES for _, status in explicit))
        return {
            'run_id': self.run_id, 'scenario_id': self.scenario_id, 'level': "(n-1)'", 'meta': self.meta,
            'switched_off_keys': sorted(self.switched_off), 'contingency_elements': self.contingency_elements,
            'monitored': by_category(monitored), 'switched_off': len(self.switched_off),
            'critical': by_category(self.critical_elements), 'new_elements': by_category(self.new_elements),
            'worsened_elements': by_category(self.worsened_elements),
            'events': dict(self.events), 'critical_contingencies': len(self.critical_contingencies),
            'critical_times': len(self.critical_times), 'episodes': len(self.episodes),
            'max_violation': dict(self.max_violation), 'max_worsening': dict(self.max_worsening),
            'coverage': {
                'times_requested': len(self.requested_times),
                'times_calculated': len(self.times_calculated),
                'times_screened_out': len(self.times_left_out), 'times_left_out': list(self.times_left_out),
                'times_missing': sorted(set(self.requested_times) - set(self.times_calculated) - set(self.times_left_out)),
                'contingencies_defined': len(self.contingencies),
                'contingencies_applicable': len(self.contingencies_in_case),
                'contingencies_selected': len(self.contingencies_selected),
                'pairs_applicable': dict(self.pairs_applicable),
                'balance': {kind: dict(found) for kind, found in self.balance.items()},
                'pairs_examined': self.examined_pairs,
                'not_in_operation_cells': self.not_in_operation,
                'pairs_not_applicable': self.pairs_not_applicable,
                'pairs_failed': self.pairs_failed,
                'pairs_missing_time': self.pairs_missing_time,
                'cells_required': sum(self.balance['cells'].values()),
                'cells_evaluated': sum(self.events[s] for s in VIOLATION_STATUSES + ('RESOLVED', 'OK')),
                'cells_quality': {status: self.events[status] for status in QUALITY_STATUSES},
            },
            'scope': scope,
            'element_status': self.element_status, 'element_extremes': self.element_extremes,
            'implicit_unassessed': implicit_unassessed, 'outside_pairs': self.outside_pairs,
            'resting_cells': self.resting_cells,
            'element_pairs': {'examined': self.examined_pairs, 'not_applicable': self.pairs_not_applicable,
                              'failed': self.pairs_failed, 'missing_time': self.pairs_missing_time},
            'register': self.register, 'time_criticality': self.time_rows,
            'episode_list': sorted(self.episodes, key=lambda item: (item['element'], item['contingency'], item['first'])),
            'events_top': [self._key(*item[2][:7], {'status': item[2][7], 'scenario_violation': item[2][8],
                                                    'change': item[2][9]})
                           for item in sorted(self._top, reverse=True)],
            'events_listed': self.events_listed,
            'quality': [{'time': key[0], 'contingency': key[1], 'status': key[2], 'cause': key[3], 'cells': value}
                        for key, value in sorted(self.quality.items(), key=lambda entry: (str(entry[0][0]), entry[0][1:]))],
        }


def element_counters(statistics, element, criterion):
    """Status counters of one element and criterion, including the unrecorded OK and the quality cells of the scenario.

    Every examined (study time, contingency) pair contributes one cell per
    criterion: explicitly classified cells are counted as such, the rest of
    the examined pairs are inside the recording limits (OK when the
    recording limit proves it), and pairs without a scenario or reference row
    or study time count as their quality status for every element. Cells at
    a time the element is not in operation are left out.
    """
    explicit = {status: count for (crit, status), count in statistics['element_status'].get(element, {}).items()
                if crit == criterion}
    pairs = statistics['element_pairs']
    counters = {status: explicit.get(status, 0) for status in STATUS_PRIORITY}
    implicit_status = 'NOT_EVALUATED' if (element, criterion) in statistics.get('implicit_unassessed', ()) else 'OK'
    in_pairs = sum(explicit.values()) - statistics.get('outside_pairs', {}).get((element, criterion), 0)
    resting = statistics.get('resting_cells', {}).get((element, criterion), 0)
    counters[implicit_status] += max(0, pairs['examined'] - in_pairs - resting)
    counters['NOT_APPLICABLE'] += pairs['not_applicable']
    counters['FAILED'] += pairs['failed']
    counters['NOT_EVALUATED'] += pairs['missing_time']
    return counters


def compare_scenario(run_id, scenario_id, reference, scenario, requested_times, switched_off=(), contingency_elements=None,
                     contingencies=None, parameters=None, event_limit=None, gone=None, off_at=None):
    """Stream one (n-1)' scenario against the n-1 reference over the requested study times; the statistics.

    `contingencies` = {key: name} of those to be calculated; without it every one that has a row somewhere counts.
    `gone` = {'reference' and 'scenario': {study time: contingencies not in operation}}. `switched_off` are the elements
    the case switches off all the time, `off_at` = {study time: those switched off only then}.

    `reference` and `scenario` are LoadedSweep-like sources: `times`,
    `read(moment)`, `meta` and `recording_limits`. Each study time is read,
    classified and dropped before the next one is read.
    """
    meta = {name: {} for name in ('elements', 'contingencies', 'categories', 'nominal_kv', 'grids')}
    times = sorted(set(requested_times))
    aggregate = ScenarioAggregate(run_id, scenario_id, meta, contingencies, times, switched_off, contingency_elements,
                                  {'reference': reference.recording_limits, 'scenario': scenario.recording_limits},
                                  parameters, event_limit)
    ref_times, scen_times = set(reference.times), set(scenario.times)
    aggregate.screened = getattr(scenario, 'screened', False)
    aggregate.chosen_times = getattr(scenario, 'chosen_times', False)
    aggregate.targets = getattr(reference, 'targets', None)
    aggregate.gone = gone
    aggregate.off_at = off_at or {}
    aggregate.nonconverged = tuple(getattr(source, 'nonconverged', {}) for source in (reference, scenario))
    if isinstance(contingencies, dict):
        meta['contingencies'].update(contingencies)
    for index, moment in enumerate(with_progress(times, 'summarising the n-1 results')):
        ref_step = reference.read(moment) if moment in ref_times else None
        scen_step = scenario.read(moment) if moment in scen_times else None
        for name in meta:
            meta[name].update(reference.meta.get(name, {}))
            meta[name].update(scenario.meta.get(name, {}))
        aggregate.add_time(index, moment, ref_step, scen_step)
    return aggregate.finish()


def sweep_balance(data, requested, contingencies=None, gone=None, targets=None, screened=False, chosen_times=False):
    """Where every (study time, contingency) pair of one sweep belongs, without looking at the other side.

    `data` = the read sweep, `gone` = {study time: contingencies not in operation then on this side}, `targets` =
    {study time: contingencies} when the sweep was calculated for these only. A pair with a row that did not converge
    has failed; 'not_compared' stands for a pair that was not needed.
    """
    found = dict.fromkeys(BALANCE_CATEGORIES, 0)
    defined = set(contingencies or data['contingencies'])
    for moment in requested:
        calculated = moment in data['times']
        present = set((data.get('present') or {}).get(moment) or (key[0] for key in data['times'].get(moment, ())))
        failed = set((data.get('nonconverged') or {}).get(moment) or ())
        resting = (gone or {}).get(moment) or ()
        for contingency in defined | present:
            if contingency in present:
                category = 'failed' if contingency in failed else 'evaluated'
            elif contingency in resting:
                category = 'not_applicable'
            elif not calculated:
                category = 'screened_out' if chosen_times else 'missing'
            elif targets is not None and contingency not in (targets.get(moment) or ()):
                category = 'not_compared'
            else:
                category = 'screened_out' if screened and not chosen_times else 'failed'
            found[category] += 1
    return found


def level_statistics(run_id, level, reader, requested_times=None, parameters=None):
    """Absolute statistics of one sweep on its own (the n-1 reference): critical elements, contingencies and times.

    A value counts as violated when it lies beyond its criterion's threshold
    by more than the limit tolerance; unrecorded cells are inside the
    recording limits and are no violation only when the limits prove it.
    """
    parameters = parameters or classification_parameters()
    times = sorted(set(requested_times if requested_times is not None else reader.times))
    available = set(reader.times)
    critical, contingencies, critical_times, monitored = set(), set(), set(), set()
    maximum, events, calculated = {}, 0, 0
    thresholds = {}    # {element: {criterion: threshold}}: the same at every study time
    margins = {criterion: parameters[quantity]['limit'] + parameters['numeric']
               for criterion, quantity in CRITERION_QUANTITY.items()}
    for moment in times:
        if moment not in available:
            continue
        calculated += 1
        present, values, _absent = reader.read(moment)
        monitored.update(reader.meta['elements'])
        for (contingency, element, quantity), value in values.items():
            if value is None:
                continue
            for criterion in QUANTITY_CRITERIA[quantity]:
                of_element = thresholds.get(element)
                if of_element is None:
                    of_element = thresholds[element] = element_thresholds(reader.meta, element)
                threshold = of_element.get(criterion)
                size = criterion_violation(criterion, value, threshold)
                if size is None or size <= margins[criterion]:
                    continue
                events += 1
                critical.add(element)
                contingencies.add(contingency)
                critical_times.add(moment)
                best = maximum.get(criterion)
                if best is None or size > best['violation']:
                    maximum[criterion] = {'run_id': run_id, 'level': level, 'time': moment, 'contingency': contingency,
                                          'phase': POST_FAULT_PHASE, 'element': element, 'criterion': criterion,
                                          'unit': CRITERION_UNIT[criterion], 'threshold': threshold, 'value': value,
                                          'violation': size}
    categories = reader.meta['categories']

    def by_category(elements):
        counted = {category: 0 for category in ('line', 'transformer', 'node')}
        for element in elements:
            counted[REPORT_CATEGORY.get(categories.get(element), 'line')] += 1
        return counted
    return {
        'run_id': run_id,
        'level': level,
        'monitored': by_category(monitored),
        'critical': by_category(critical),
        'critical_contingencies': len(contingencies),
        'critical_times': len(critical_times),
        'violation_events': events,
        'max_violation': maximum,
        'times_requested': len(times),
        'times_calculated': calculated,
        'critical_set': critical,
        'contingency_set': contingencies,
        'time_set': critical_times,
        'monitored_set': monitored,
    }


def qds_level_statistics(run_id, result):
    """n-0 statistics of a QDS result (REF): monitored and critical elements per class, critical time steps, extremes."""
    cached = result.get('_qds_statistics')
    if cached is not None:
        return dict(cached, run_id=run_id, max_violation={
            criterion: dict(finding, run_id=run_id) for criterion, finding in cached['max_violation'].items()})
    critical, critical_rows, maximum = set(), set(), {}
    monitored = {category: 0 for category in ('line', 'transformer', 'node')}
    labels = result.get('labels') or []
    for category in ('line', 'transformer', 'voltage'):
        for item, _stats in result['by_category'].get(category, ()):
            values = item.get('values')
            if values is None:
                continue
            monitored[REPORT_CATEGORY[category]] += 1
            if category == 'voltage':
                lower, upper = voltage_limits(item)
                checks = (('voltage_low', lower), ('voltage_high', upper))
            else:
                checks = (('loading', loading_limit(category)),)
            for criterion, threshold in checks:
                bound = _measured(threshold)
                if bound is None:
                    continue
                # criterion_violation() of every value, written out: this runs once per value of REF.
                if criterion == 'voltage_low':
                    found = [(bound - value, row) for row, value in enumerate(values)
                             if value != MISSING and bound - value > NUMERIC_TOLERANCE]
                elif not len(values) or max(values) - bound <= NUMERIC_TOLERANCE:
                    continue
                else:
                    found = [(value - bound, row) for row, value in enumerate(values)
                             if value - bound > NUMERIC_TOLERANCE]
                if not found:
                    continue
                critical.add(item['key'])
                critical_rows.update(row for _, row in found)
                size, row = max(found, key=lambda entry: entry[0])
                best = maximum.get(criterion)
                if best is None or size > best['violation']:
                    maximum[criterion] = {
                        'run_id': run_id,
                        'level': 'n-0',
                        'time': labels[row] if row < len(labels) else row,
                        'element': item['key'],
                        'name': item['element_name'],
                        'criterion': criterion,
                        'unit': CRITERION_UNIT[criterion],
                        'threshold': threshold,
                        'value': values[row],
                        'violation': size,
                    }
    counted = {category: 0 for category in ('line', 'transformer', 'node')}
    for category in ('line', 'transformer', 'voltage'):
        for item, _stats in result['by_category'].get(category, ()):
            if item['key'] in critical:
                counted[REPORT_CATEGORY[category]] += 1
    return {'run_id': run_id, 'level': 'n-0', 'monitored': monitored, 'critical': counted,
            'critical_times': len(critical_rows), 'max_violation': maximum, 'times_calculated': len(labels)}
