"""Entry point: connect to PowerFactory, run and report failures."""

from __future__ import annotations

from . import run as app_run
from ..runtime.environment import finish_setup
from ..runtime.errors import OutageAssessmentCancelled, _friendly_exception
from ..settings import reset_settings
from ..runtime.logger import LOG_COMPACT, RunLogger, log_failure, log_run_summary

# Said when a run fails without publication: generating the report then
# fails in PowerFactory with "exit with error, see ReportsNet.log" because the
# Scripted... tables do not exist.
NO_REPORT_DATA = ("No report tables were published in this run. Outage Assessment ends with exit code {} so that "
                  "PowerFactory does not generate the report from them; generating it by hand would fail with "
                  "'Scripted... not found' (see ReportsNet.log). Generate the report only after a run that ends "
                  "with 'Report published successfully'.")
# Exit code of the ComPython when a run ends without publication (Cancel or an
# error): not 0, so that an IntReport does not go on to render its report.
NO_REPORT_EXIT_CODE = 1


def main():
    """Connect to PowerFactory, report failures and reset the active settings."""
    try:
        import powerfactory
    except ImportError:
        print(
            "{} ERROR [STARTUP] The PowerFactory Python module is not available. Run start_outage_assessment.py from DIgSILENT "
            "PowerFactory 2026.".format(RunLogger.PREFIX),
            flush=True)
        return False
    app = powerfactory.GetApplication()
    if app is None:
        print(
            "{} ERROR [STARTUP] PowerFactory did not return an application object.".format(RunLogger.PREFIX),
            flush=True)
        return False
    logger = RunLogger(app)
    try:
        app_run.execute_outage_assessment(app)
        finish_setup(app.PrintPlain)
        return True
    except OutageAssessmentCancelled as exc:
        logger.check_list()
        logger.write("CANCELLED", "{} Report generation cancelled.".format(exc), level="INFO", verbosity=LOG_COMPACT)
        return False
    except KeyboardInterrupt:
        logger.check_list()
        logger.write(
            "ABORTED",
            "The run was cancelled. Outage Assessment attempted to restore all state; "
            "review the RESTORE messages above before continuing.",
            level="ERROR")
    except BaseException as exc:
        logger.write(
            "FAILED",
            "{} Recommended action: correct the reported condition, verify the "
            "active study case, and run Outage Assessment again. {}".format(
                _friendly_exception(exc), NO_REPORT_DATA.format(NO_REPORT_EXIT_CODE)), level="ERROR")
        log_failure(logger, exc)
        logger.check_list()
        log_run_summary(logger)
    finally:
        # The interpreter can outlive the run; the next run starts from the defaults.
        reset_settings()
    return False


def exit_code(published):
    """0 after a published report, otherwise NO_REPORT_EXIT_CODE: Cancel or an error stops the report."""
    return 0 if published else NO_REPORT_EXIT_CODE
