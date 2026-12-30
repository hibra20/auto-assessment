"""Run-time statistics: how often each step ran and how long it took."""

from __future__ import annotations

import time

from ..config import TOTAL_STEPS


class RunStats:
    """Time and calls per service and the number of calculations of one run, for the summary at its end."""

    # What was calculated, in the words of the engineer; the order of the summary.
    COUNT_LABELS = (
        ('qds_runs', 'Quasi-dynamic simulations run'), ('qds_steps', 'Simulated time steps'),
        ('reused_cases', "Cases that use another case's result (no simulation of their own)"),
        ('series', 'Result curves read (one per element and quantity)'), ('values', 'Result values read'),
        ('columns_bulk', 'Result curves read in one go (fast)'),
        ('values_cellwise', 'Result values read one at a time (slow)'),
        ('n1_created', 'Contingency analyses set up'), ('n1_sweeps', 'Contingency analyses run'),
        ('n1_times', 'Points in time of the n-1/(n-1)\' calculation'),
        ('n1_loadflows', 'Load flows of the contingency analysis (point in time x contingency)'),
        ('n1_classified', 'n-1/(n-1)\' results assessed'), ('report_rows', 'Rows of the report tables'))
    # The work of a run as the summary names it: (group, wording without script or PowerFactory internals).
    # Work not listed here appears under 'Other work' with its own name.
    WORK_GROUPS = ('Preparation', 'Simulation in PowerFactory', 'Reading the results', 'Assessment', 'Report',
                   'Other work')
    WORK_LABELS = {
        'read planned outages': ('Preparation', 'Read the planned outages'),
        'read grids and contingencies': ('Preparation', 'Read the grids and contingencies'),
        'check the size of the run': ('Preparation', 'Check that the run fits into the memory'),
        'read switch states': ('Preparation', 'Read the switch positions'),
        'n-1: define contingencies': ('Preparation', 'Set up the contingencies for n-1/(n-1)\''),
        'n-1: screening': ('Simulation in PowerFactory', 'Screen the n-1/(n-1)\' contingencies (DC screening or Flow estimate)'),
        'n-1: DC time series': ('Simulation in PowerFactory', 'Estimate n-1/(n-1)\' at every study time (DC time series)'),
        'QDS calculation (PowerFactory)': ('Simulation in PowerFactory', 'Quasi-dynamic simulation (QDS)'),
        'n-1 contingency analysis (PowerFactory)': ('Simulation in PowerFactory', 'Contingency analysis (n-1/(n-1)\')'),
        'keep a copy of each QDS result': ('Simulation in PowerFactory', 'Save a copy of each simulation result'),
        'restore PowerFactory state': ('Simulation in PowerFactory', 'Put the PowerFactory settings back'),
        'put the study time back after a run': ('Simulation in PowerFactory', 'Put the study time back after each run'),
        'read QDS results (ElmRes)': ('Reading the results', 'Read the simulation results'),
        'read n-1 results': ('Reading the results', 'Read the n-1/(n-1)\' results'),
        'check the effect of the outages': ('Assessment', 'Check that each planned outage took effect'),
        'compare case with REF': ('Assessment', 'Compare each case with the reference'),
        "classify (n-1)' against n-1": ('Assessment', "Compare (n-1)' with n-1"),
        'n-1 statistics': ('Assessment', 'Summarise the n-1/(n-1)\' results'),
        'hand the n-1 results to a second Python process': ('Assessment', 'Hand the n-1/(n-1)\' results to a second Python'),
        'critical time steps of each run for the report': ('Assessment', 'Find the critical time steps'),
        'n-0 statistics of REF for the report': ('Assessment', 'Summarise the reference'),
        'judge the cases': ('Assessment', 'Give each case its verdict'),
        'distributions for the HTML report': ('Report', 'Distributions and time courses for the HTML report'),
        'log the results': ('Report', 'Write the results into this window'),
        'build report tables': ('Report', 'Build the report tables'),
        'publish report tables': ('Report', 'Hand the tables over to the report'),
        'hand over the HTML report': ('Report', 'Write the HTML report, or start its program'),
        'export to the dashboard': ('Report', 'Store the results in the database of the dashboard'),
        'prepare the request': ('Preparation', 'Prepare the settings and planning cases (case manager not counted)'),
        'describe the run': ('Preparation', 'Read and describe the study case and QDS settings'),
        'follow outage statuses': ('Preparation', 'Follow the statuses of the planned outages'),
        'find kept results': ('Preparation', 'Find the kept results of an earlier run'),
        'set up the QDS': ('Preparation', 'Set up the QDS (variables, parallel computation, time step, period)'),
        'write own outage dates': ('Preparation', 'Write and reset the own outage dates'),
        'n-1: find the contingency analysis': ('Preparation', 'n-1: find or set up the contingency analysis'),
        'n-1: list the equipment': ('Preparation', 'n-1: list the equipment for the contingencies'),
        'n-1: read contingency definitions': ('Preparation', 'n-1: read what each contingency switches off'),
        'n-1: filter contingencies': ('Preparation', 'n-1: apply the filters to the contingency list'),
        'prepare the QDS runs': ('Simulation in PowerFactory', 'Prepare and check each QDS run (switching outages)'),
        'n-1: settings of each run': ('Simulation in PowerFactory', 'n-1: write, check and restore the settings of each run'),
        'n-1: plan the runs': ('Simulation in PowerFactory', 'n-1: split the study times into runs'),
        'n-1: check study times': ('Simulation in PowerFactory', 'n-1: check which study times were calculated'),
        'n-1: look for non-convergence': ('Simulation in PowerFactory', 'n-1: look for load flows without convergence'),
        'n-1: keep results': ('Simulation in PowerFactory', 'n-1: save a copy of each result'),
        'n-1: other work of the calculation': ('Simulation in PowerFactory', 'n-1: other work of the calculation'),
        'take over QDS results': ('Reading the results', 'Arrange the read simulation results'),
        'n-1: find what (n-1)\' makes critical': (
            'Reading the results', 'n-1: find the contingencies and study times that (n-1)\' makes critical'),
        'n-1: take over results': ('Reading the results', 'n-1: join the read results and check the study times'),
        'evaluate the runs': ('Assessment', 'Other work of evaluating the runs'),
        'evaluate each case': ('Assessment', 'Other work of evaluating each case'),
        'free results': ('Assessment', 'Free the memory of compared results'),
        'n-1: apply filter to results': ('Assessment', 'n-1: apply the contingency filter to the results'),
        'n-1: state of every hour': ('Assessment', 'n-1: state of every study time'),
        'n-1: describe results': ('Assessment', 'n-1: describe what each result holds'),
        'n-1: other work of the evaluation': ('Assessment', 'n-1: other work of the evaluation'),
        'log the findings': ('Report', 'Collect the findings for this window'),
        'write messages': ('Report', 'Write messages into the output window'),
        'check report tables': ('Report', 'Check the report tables'),
        'empty the report': ('Report', 'Empty the report database'),
        'create report tables': ('Report', 'Create the report tables and fields'),
        'case manager: build window': ('Preparation', 'Open the case manager'),
        'case manager: refresh after an edit': ('Preparation', 'Update the case manager after an edit'),
    }
    # Parts of reading the results: who does the work, PowerFactory or Outage Assessment.
    PART_LABELS = {
        'column headers and grids (PowerFactory calls)': 'PowerFactory lists what the result contains',
        'GetColumnValues (PowerFactory calls)': 'PowerFactory hands over the values, a whole curve at a time',
        'GetValue cell by cell (PowerFactory calls, slow)': 'PowerFactory hands over the values one at a time (slow)',
        'convert values (Python)': 'Outage Assessment takes over the values',
        'check values, gaps and statistics (Python)': 'Outage Assessment checks the values',
    }
    PHASE_LABELS = {'calculation': 'Simulation', 'reading': 'Reading results', 'comparison': 'Comparison',
                    'n-1': 'n-1'}

    def __init__(self):
        self.started = time.monotonic()
        self.services = {}
        self.counts = {}
        # The time the case manager window stood open (the engineer's time) is no run time; services
        # measured meanwhile (building the window) are kept apart.
        self.waited = 0.0
        self._wait_started = None
        self.wait_services = {}
        self.steps = []
        self._step = None
        self.cases = {}
        # Parts of a service ({service: {part: [calls, seconds]}}), shown indented below it; they are inside its
        # time and do not count twice.
        self.parts = {}
        # Open measured blocks, innermost last: the seconds already counted inside each. `accounted` is the run
        # time counted so far; what a step holds beyond it is listed as the rest of that step.
        self._frames = []
        self.accounted = 0.0
        self.step_rest = []

    def run_time(self):
        """Seconds since the start without the time the case manager window stood open."""
        now = time.monotonic()
        waiting = self.waited + (now - self._wait_started if self._wait_started is not None else 0.0)
        return max(0.0, now - self.started - waiting)

    def wait(self):
        """with RUN_STATS.wait(): the block (the open case manager window) is not run time."""
        stats = self

        class _Wait:
            def __enter__(self):
                stats._wait_started = time.monotonic()
                return self

            def __exit__(self, *_unused):
                stats.waited += time.monotonic() - stats._wait_started
                stats._wait_started = None
                return False
        return _Wait()

    def start_step(self, number, title):
        self.finish_step()
        self._step = (number, title, self.run_time(), self.accounted)

    def finish_step(self):
        if self._step is not None:
            number, title, began, accounted = self._step
            seconds = self.run_time() - began
            self.steps.append((number, title, seconds))
            self.step_rest.append((number, title, max(0.0, seconds - (self.accounted - accounted))))
            self._step = None

    def part(self, service, name, seconds, calls=1):
        """Time of one part of `service`, e.g. the PowerFactory calls while reading results."""
        entry = self.parts.setdefault(service, {}).setdefault(name, [0, 0.0])
        entry[0] += calls
        entry[1] += max(0.0, seconds)

    def part_seconds(self, service, name):
        return self.parts.get(service, {}).get(name, [0, 0.0])[1]

    def case_add(self, case_id, phase, seconds):
        """Time of one phase (calculation, reading, comparison, n-1) of one case."""
        phases = self.cases.setdefault(case_id, {})
        phases[phase] = phases.get(phase, 0.0) + max(0.0, seconds)

    def add(self, service, seconds, calls=1):
        waiting = self._wait_started is not None
        entry = (self.wait_services if waiting else self.services).setdefault(service, [0, 0.0])
        entry[0] += calls
        entry[1] += max(0.0, seconds)
        if not waiting:
            self.accounted += max(0.0, seconds)
            if self._frames:
                self._frames[-1][0] += max(0.0, seconds)

    def count(self, name, number=1):
        self.counts[name] = self.counts.get(name, 0) + number

    def measure(self, service):
        """with RUN_STATS.measure('...'): adds the time of the block to the service.

        Blocks may lie inside one another: each service gets its own time without that of the blocks inside, so
        nothing counts twice. The open case manager window inside a block is left out.
        """
        stats = self

        class _Block:
            def __enter__(self):
                self.waiting = stats._wait_started is not None
                self.started = time.monotonic() if self.waiting else stats.run_time()
                self.frame = [0.0]
                if not self.waiting:
                    stats._frames.append(self.frame)
                return self

            def __exit__(self, *_unused):
                if self.waiting:
                    stats.add(service, time.monotonic() - self.started)
                    return False
                elapsed = stats.run_time() - self.started
                stats._frames.pop()
                stats.add(service, elapsed - self.frame[0])
                if stats._frames:
                    stats._frames[-1][0] += self.frame[0]
                return False
        return _Block()

    CASE_PHASES = ('calculation', 'reading', 'comparison', 'n-1')

    def share(self, seconds):
        """'38 %' of the run time; '<1 %' for a small share that is not nothing."""
        total = self.run_time()
        if not total:
            return '-'
        share = 100.0 * seconds / total
        return '<1 %' if 0 < share < 0.5 else '{:.0f} %'.format(share)

    def step_rows(self):
        return [("STEP {}/{} \u00b7 {}".format(number, TOTAL_STEPS, title), duration_text(seconds), self.share(seconds))
                for number, title, seconds in self.steps]

    def case_rows(self):
        return [(case_id,) + tuple(duration_text(phases[phase]) if phase in phases else '-' for phase in self.CASE_PHASES)
                + (duration_text(sum(phases.values())),) for case_id, phases in self.cases.items()]

    def work(self, service):
        """(group, wording) of a measured piece of work."""
        return self.WORK_LABELS.get(service, ('Other work', service[:1].upper() + service[1:]))

    def rows(self):
        """The work grouped by what it is for: a group line, then each piece of work with how often it was done,
        its duration and its share of the run time; the parts of reading the results indented below it."""
        rows = []
        for group in self.WORK_GROUPS:
            members = [(service, calls, seconds) for service, (calls, seconds) in self.services.items()
                       if self.work(service)[0] == group]
            if not members:
                continue
            rows.append((group, '', '', ''))
            for service, calls, seconds in members:
                rows.append(('  ' + self.work(service)[1], count_text(calls), duration_text(seconds),
                             self.share(seconds)))
                rows += [('      of which: ' + self.PART_LABELS.get(name, name), count_text(part_calls),
                          duration_text(part_seconds), self.share(part_seconds))
                         for name, (part_calls, part_seconds) in self.parts.get(service, {}).items()]
        rest = [item for item in self.step_rest if item[2] >= 0.05]
        if rest:
            if not rows or all(row[0] != 'Other work' for row in rows):
                rows.append(('Other work', '', '', ''))
            rows += [('  Rest of STEP {}/{} \u00b7 {}'.format(number, TOTAL_STEPS, title), '', duration_text(seconds),
                      self.share(seconds)) for number, title, seconds in rest]
        total = self.run_time()
        measured = sum(seconds for _, seconds in self.services.values()) + sum(item[2] for item in self.step_rest)
        rows.append(('Not measured at all (outside the steps)', '', duration_text(max(0.0, total - measured)),
                     self.share(max(0.0, total - measured))))
        rows.append(('Total run time', '', duration_text(total), '100 %'))
        return rows

    def longest_work(self):
        """(wording, seconds) of the piece of work that took longest; None before any was measured."""
        if not self.services:
            return None
        service, (_calls, seconds) = max(self.services.items(), key=lambda item: item[1][1])
        return self.work(service)[1], seconds

    def count_rows(self):
        return [(label, '{:,}'.format(self.counts[key]).replace(',', ' ')) for key, label in self.COUNT_LABELS
                if self.counts.get(key)]


def count_text(count):
    """'3 ×', '52 800 ×': how often a piece of work was done."""
    return '{:,} \u00d7'.format(count).replace(',', ' ')


def duration_text(seconds):
    """'0.4 s', '12 s', '4 min 05 s', '1 h 02 min': how long, as one reads a clock."""
    seconds = max(0.0, seconds)
    if seconds < 10:
        return '{:.1f} s'.format(seconds)
    if seconds < 60:
        return '{:.0f} s'.format(seconds)
    if seconds < 3600:
        minutes, rest = divmod(int(round(seconds)), 60)
        return '{} min {:02d} s'.format(minutes, rest)
    hours, rest = divmod(int(round(seconds)) // 60, 60)
    return '{} h {:02d} min'.format(hours, rest)
