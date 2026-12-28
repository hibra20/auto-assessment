"""Output window: log levels, tables, grouped warnings and the summary of a run."""

from __future__ import annotations

import re
import textwrap
from datetime import datetime

from .. import config as script_config
from .. import state as run_state
from ..config import TOTAL_STEPS
from ..version import PUBLISHER_VERSION, VERSION_TEXT
from ..values import clip_text
from .stats import duration_text
from ..state import RUN_CONTEXT, timed


def log_error_details(logger, exc, level="ERROR"):
    """The detail lines and the hint of a OutageAssessmentError below its message."""
    for line in getattr(exc, 'details', None) or ():
        logger.detail("  " + line, level)
    if getattr(exc, 'hint', ''):
        logger.detail("  What to do: " + exc.hint, level)


def _cause_chain(exc):
    chain, current, seen = [], exc, set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        chain.append(current)
        current = current.__cause__ or (None if current.__suppress_context__ else current.__context__)
    return chain


def log_failure(logger, exc):
    """The failure report: what failed, where, why, what PowerFactory holds now and what to do."""
    logger.section("FAILURE REPORT · the run stopped")

    def block(title, lines):
        lines = [line for line in lines if line not in (None, '')]
        if not lines:
            return
        logger.detail(title + ":", "ERROR")
        for line in lines:
            for part in textwrap.wrap(str(line), 104) or ['']:
                logger.detail("    " + part, "ERROR")

    chain = _cause_chain(exc)
    block("Error", ["{}: {}".format(type(exc).__name__, str(exc).strip() or "(no message)")])
    block("Version", [VERSION_TEXT])
    step, case = RUN_CONTEXT.get('failed_at') or (RUN_CONTEXT.get('step'), RUN_CONTEXT.get('case'))
    block("Where", [step, "case: " + case if case else ''])
    block("Caused by", ["{}: {}".format(type(cause).__name__, str(cause).strip()) for cause in chain[1:]])
    block("Details", [line for cause in chain for line in getattr(cause, 'details', None) or ()])
    frames, link = [], exc.__traceback__
    while link is not None:
        module = str(link.tb_frame.f_globals.get('__name__')).replace('outage_assessment.', '')
        frames.append("{}: {}() line {}".format(module, link.tb_frame.f_code.co_name, link.tb_lineno))
        link = link.tb_next
    block("Code location in Outage Assessment (innermost last)", frames[-6:])
    block("PowerFactory state", [RUN_CONTEXT.get('restore')])
    block("Result objects kept in the study case", RUN_CONTEXT.get('kept') or ["none"])
    block("Warnings before the failure", (RUN_CONTEXT.get('warnings') or [])[-6:])
    block("What to do", [next((cause.hint for cause in chain if getattr(cause, 'hint', '')),
                              "Correct the reported condition, verify the active study case, and run Outage Assessment again.")])


LOG_COMPACT, LOG_STANDARD, LOG_DETAILED, LOG_DIAGNOSTIC = LOG_LEVELS = ('compact', 'standard', 'detailed', 'diagnostic')
LOG_LEVEL_LABELS = {LOG_COMPACT: 'Compact', LOG_STANDARD: 'Standard', LOG_DETAILED: 'Detailed', LOG_DIAGNOSTIC: 'Diagnostic'}
LOG_LEVEL_HELP = {
    LOG_COMPACT: 'the four steps, the end of each calculation, errors, the result and what to check before using it',
    LOG_STANDARD: 'compact plus project, assessments, cases and the start of each calculation',
    LOG_DETAILED: 'standard plus the settings, QDS period, applied outages, outage checks, every warning where it '
                  'happens, result series, the publication of each table and the time measurement',
    LOG_DIAGNOSTIC: 'detailed plus project paths, the complete data of every planned outage and the object interfaces',
}


def normalized_log_level(level):
    """A known log level; anything else is LOG_LEVEL of the script, and the standard level when that is unknown."""
    if level in LOG_LEVELS:
        return level
    return script_config.LOG_LEVEL if script_config.LOG_LEVEL in LOG_LEVELS else LOG_STANDARD


def set_log_level(level):
    """The level of every logger of the running run, also the one that reports a failure."""
    RUN_CONTEXT['log_level'] = normalized_log_level(level)


def elapsed_text(seconds):
    """'+12.3s', '+4m05s', '+2h03m': the run time so far, short enough for every line."""
    seconds = max(0.0, seconds)
    if seconds < 60:
        return '+{:.1f}s'.format(seconds)
    if seconds < 3600:
        minutes, rest = divmod(int(seconds), 60)
        return '+{}m{:02d}s'.format(minutes, rest)
    hours, rest = divmod(int(seconds) // 60, 60)
    return '+{}h{:02d}m'.format(hours, rest)


class RunLogger:
    """Structured progress output for the PowerFactory output window.

    Every line has a severity (INFO, WARNING, ERROR) and a verbosity (LOG_LEVELS):
    a line shows when its verbosity is within the chosen level. Errors and section
    headings are always shown. Below the detailed level a warning is not printed
    where it happens: check_list() prints every one once, at the end of the run.

    The layout keeps a long run readable, with blocks apart and nothing lost in dense lines:

        [OA 8.3.1] == STEP 2/4 · Calculation ====================  section: one step of the run
        [OA 8.3.1] 17:05:51 +12.3s   message                        one action, wrapped under itself
        [OA 8.3.1]                   detail                         details aligned under the message
        [OA 8.3.1] 17:05:52 +13.0s   WARNING  message               warnings and errors marked, nothing else

        [OA 8.3.1] -- Case OUT01 · NE_L1 ------------------------  case: one QDS run, with a blank line before
        [OA 8.3.1]                   Key ........ value            settings as key and value (fields)
    """

    WIDTH = 78
    # Every line names the version, so that a copied part of the log still says which script wrote it.
    PREFIX = '[OA {}]'.format(PUBLISHER_VERSION)
    # Width of the clock column ('17:05:51 +12.3s'); messages and details start right after it.
    CLOCK = 17
    TEXT_WIDTH = 104
    # Stages that end a run; they are marked like a warning so the outcome is found at a glance.
    OUTCOMES = ('COMPLETE', 'INCOMPLETE', 'CANCELLED', 'FAILED', 'ABORTED')
    # Stages marked like a warning: the outcome of the run, and diagnostic lines that only the diagnostic level shows.
    MARKED_STAGES = OUTCOMES + ('DIAGNOSTIC',)

    def __init__(self, app, level=None):
        self.app = app
        self._level = None if level is None else normalized_log_level(level)

    @property
    def level(self):
        return self._level or normalized_log_level(RUN_CONTEXT.get('log_level', script_config.LOG_LEVEL))

    @level.setter
    def level(self, value):
        self._level = normalized_log_level(value)

    def shows(self, verbosity):
        return LOG_LEVELS.index(normalized_log_level(verbosity)) <= LOG_LEVELS.index(self.level)

    def _hidden(self, level, verbosity):
        return level not in ("WARNING", "ERROR") and not self.shows(verbosity)

    @timed("write messages")
    def _emit(self, line):
        printer = getattr(self.app, "PrintPlain", None)
        if callable(printer):
            try:
                printer(line)
                return
            except Exception:
                pass
        print(line, flush=True)

    def write(self, stage, message, step=None, level="INFO", verbosity=LOG_STANDARD):
        if self._hidden(level, verbosity):
            return
        # `stage` and `step` are kept by the callers for the meaning of a line; the section heading shows the step.
        if level in ("WARNING", "ERROR") and stage != "FAILED":
            _remember_warning(message)
        if self._held_back(level):
            return
        # Clock time, and the run time without the time the case manager window stood open.
        clock = "{} {}".format(datetime.now().strftime("%H:%M:%S"), elapsed_text(run_state.RUN_STATS.run_time()))
        marker = stage if stage in self.MARKED_STAGES else level if level in ("WARNING", "ERROR") else ""
        if marker and message.startswith(marker + ": "):
            message = message[len(marker) + 2:]
        self._wrapped(clock.ljust(self.CLOCK) + " ", (marker + "  " if marker else "") + message)

    def _wrapped(self, head, text):
        """`head` and `text`; a long text continues on further lines under itself. One message stays one output
        call (its lines joined by line breaks), so it is never torn apart by PowerFactory's own messages."""
        indent = " " * (len(self.PREFIX) + 1 + len(head))
        lines = textwrap.wrap(text, width=self.TEXT_WIDTH, break_long_words=False, break_on_hyphens=False) or [""]
        self._emit("\n".join(["{} {}{}".format(self.PREFIX, head, lines[0]).rstrip()] + [indent + line for line in lines[1:]]))

    def _held_back(self, level):
        """A warning that waits for check_list()."""
        return level == "WARNING" and not self.shows(LOG_DETAILED) and not RUN_CONTEXT.get('checks_listed')

    def remember(self, message):
        """`message` for check_list() only."""
        _remember_warning(message)

    def check_list(self):
        """Every warning of the run once, with the cases it came from. Later warnings are printed where they happen."""
        RUN_CONTEXT['checks_listed'] = True
        found = {}
        for case, message in RUN_CONTEXT.get('warning_pairs') or ():
            cases = found.setdefault(message, [])
            if case and case not in cases:
                cases.append(case)
        if not found:
            return
        self.blank()
        self.detail("Check before using the result ({}):".format(len(found)), verbosity=LOG_COMPACT, wrap=False)
        for message, cases in found.items():
            # The case by its number; not repeated where the warning names it itself.
            names = ", ".join(number for number in dict.fromkeys(map(_case_number, cases)) if number not in message)
            self.detail("  - " + message + (" ({})".format(names) if names else ""), verbosity=LOG_COMPACT)

    def _plain(self, text, level="INFO"):
        self._emit("{} {}{}".format(self.PREFIX, "" if level == "INFO" else level + ": ", text).rstrip())

    def blank(self):
        self._emit("")

    def section(self, title):
        self._emit("")
        head = "== " + title + " "
        self._plain(head + "=" * max(3, self.WIDTH - len(head)))

    def step(self, number, title):
        RUN_CONTEXT['step'] = "STEP {}/{} \u00b7 {}".format(number, TOTAL_STEPS, title)
        RUN_CONTEXT['case'] = ''
        run_state.RUN_STATS.start_step(number, title)
        self.section(RUN_CONTEXT['step'])

    def case(self, title, verbosity=LOG_STANDARD):
        """The heading of one case; with `verbosity` detailed it only names the case for what follows."""
        RUN_CONTEXT['case'] = title
        if verbosity == LOG_DETAILED and not self.shows(verbosity):
            return
        head = "-- " + title + " "
        self._emit("")
        self._plain(head + "-" * max(3, self.WIDTH - len(head)))

    def detail(self, message, level="INFO", verbosity=LOG_STANDARD, wrap=True):
        if self._hidden(level, verbosity):
            return
        if level == "WARNING":
            _remember_warning(message)
        if self._held_back(level):
            return
        text = message if level == "INFO" else level + ": " + message
        if not text.strip():
            self._emit("")
        elif wrap:
            self._wrapped(" " * (self.CLOCK + 1), text)
        else:
            self._emit("{} {}{}".format(self.PREFIX, " " * (self.CLOCK + 1), text).rstrip())

    def fields(self, title, pairs, verbosity=LOG_STANDARD):
        """A block of settings: the title, then one aligned 'name   value' line each; a long value wraps under itself."""
        pairs = [(str(name), str(value)) for name, value in pairs if value is not None]
        if not pairs or not self.shows(verbosity):
            return
        self._emit("")
        self.detail(title + ":", wrap=False)
        width = max(len(name) for name, _ in pairs) + 4
        for name, value in pairs:
            self._wrapped(" " * (self.CLOCK + 3) + (name + " ").ljust(width, "."), " " + value)

    def table(self, header, rows, level="INFO", verbosity=LOG_STANDARD):
        """Rows of strings in aligned columns, with a blank line before; the last column is not padded.

        A column is padded to at most TABLE_PAD_LIMIT characters; a longer cell (a list of names) moves only its
        own row to the right instead of filling every other row with blanks.
        """
        if self._hidden(level, verbosity):
            return
        lines = ([tuple(header)] if header else []) + [
            tuple(str(cell) for cell in row) for row in rows]
        if not lines:
            return
        self._emit("")
        widths = [min(TABLE_PAD_LIMIT, max(len(line[i]) for line in lines)) for i in range(len(lines[0]))]
        for number, line in enumerate(lines):
            self.detail("  ".join(
                cell.ljust(widths[i]) if i < len(line) - 1 else cell
                for i, cell in enumerate(line)), level, wrap=False)
            if header and number == 0:
                self.detail("  ".join(
                    "-" * widths[i] if i < len(line) - 1 else "-" * min(widths[i], 40)
                    for i in range(len(line))), wrap=False)


# Widest padding of a column of a log table.
TABLE_PAD_LIMIT = 80


class WarningGroup:
    """Warnings of one kind about many objects: one line each from the detailed level on, else one line per kind."""

    def __init__(self, logger, stage, step, noun='planned outage(s)'):
        self.logger, self.stage, self.step, self.noun = logger, stage, step, noun
        self.kinds = {}

    def add(self, kind, message, name):
        if self.logger.shows(LOG_DETAILED):
            self.logger.write(self.stage, message, self.step, "WARNING")
        else:
            self.kinds.setdefault(kind, []).append(name)

    def flush(self):
        for kind, names in self.kinds.items():
            self.logger.write(self.stage, "{} {}: {}: {}.".format(
                len(names), self.noun, kind, clip_text(', '.join(names), 300)), self.step, "WARNING")
        self.kinds = {}


def _case_number(heading):
    """'OUT01' of 'Case OUT01 \u00b7 NE_L1' and of 'Evaluation \u00b7 Case OUT01 \u00b7 NE_L1'."""
    found = re.search(r"Case (\S+)|\bREF\b", heading)
    return (found.group(1) or found.group(0)) if found else heading


def _remember_warning(message):
    warnings = RUN_CONTEXT.setdefault('warnings', [])
    if len(warnings) >= 200:
        return
    case, text = RUN_CONTEXT.get('case') or '', message.strip()
    if text.startswith('WARNING: '):
        text = text[len('WARNING: '):]
    warnings.append((case + ': ' if case else '') + text)
    pairs = RUN_CONTEXT.setdefault('warning_pairs', [])
    # An indented line explains the warning before it (log_error_details).
    if message.startswith('  ') and pairs:
        pairs[-1] = (pairs[-1][0], pairs[-1][1] + ' ' + text)
    else:
        pairs.append((case, text))


def log_run_summary(logger, stats=None):
    """The time per step, case and service and the number of calculations, at the end of every run (also a failed
    one). Run time leaves out the time the case manager window stood open; that time is named apart."""
    stats = stats or run_state.RUN_STATS
    stats.finish_step()
    waited = ("the case manager window stood open for {}, which is not counted".format(duration_text(stats.waited))
              if stats.waited else "")
    longest = stats.longest_work()
    longest_text = "Most of the time went into: {}, {} ({} of the run time).".format(
        longest[0], duration_text(longest[1]), stats.share(longest[1])) if longest and longest[1] > 0 else ""
    if not logger.shows(LOG_DETAILED):
        logger.write("SUMMARY", "Run time {}{}. {}".format(
            duration_text(stats.run_time()), " ({})".format(waited) if waited else "", longest_text).strip(),
            verbosity=LOG_COMPACT)
        return
    logger.section("RUN SUMMARY · where the run time went")
    logger.detail("Run time {}{}.".format(duration_text(stats.run_time()), "; " + waited if waited else ""))
    if longest_text:
        logger.detail(longest_text)
    if stats.steps:
        logger.table(("Step", "Duration", "Share of the run time"), stats.step_rows())
    if stats.cases:
        logger.table(("Case",) + tuple(stats.PHASE_LABELS[phase] for phase in stats.CASE_PHASES) + ("Total",),
                     stats.case_rows())
    logger.table(("Work", "Done", "Duration", "Share of the run time"), stats.rows())
    if stats.wait_services:
        logger.detail("While the case manager window stood open (not counted): {}.".format(", ".join(
            "{} {}".format(stats.work(service)[1], duration_text(seconds))
            for service, (_calls, seconds) in stats.wait_services.items())), verbosity=LOG_DETAILED)
    counted = stats.count_rows()
    if counted:
        logger.table(("What was calculated", "Number"), counted)
