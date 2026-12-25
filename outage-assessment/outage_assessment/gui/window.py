"""Opening the case manager and returning the chosen configuration."""

from __future__ import annotations

from ..runtime.errors import OutageAssessmentError, _friendly_exception
from ..runtime.environment import RuntimeSetupError
from .texts import CONTINGENCIES_NOT_READ
from .editor import CaseEditor
from .qt import CaseManagerUnavailable, qt_application, qt_toolkit
from .dialog import CaseManagerDialog


def run_case_manager(records, config, period, config_path, user='', qds_text='', qds_info=None, grids=None,
                     contingencies=CONTINGENCIES_NOT_READ, kept=(), elements=(),
                     stages=(), variations=(), damage=''):
    """Show the case manager; the edited configuration on "Start calculation", None on Cancel.

    `damage` says why the saved configuration could not be read; the window shows it when it opens.
    """
    import sys
    try:
        qt = qt_toolkit()
        qt_application(qt)
    except CaseManagerUnavailable:
        raise
    except RuntimeSetupError as exc:
        raise OutageAssessmentError(str(exc)) from None
    except Exception as exc:
        raise CaseManagerUnavailable('The case manager cannot open a window: {}'.format(_friendly_exception(exc))) from None
    dialog = CaseManagerDialog(qt, CaseEditor(records, config, period, qds_text, qds_info, grids, contingencies, kept,
                                              elements, stages, variations), config_path, user, damage)
    # PyQt ends the whole process on an exception it cannot hand to a replaced excepthook; inside
    # PowerFactory that would close PowerFactory. While the window is open, such errors are shown instead.
    previous_hook = sys.excepthook
    sys.excepthook = dialog.report_error
    try:
        try:
            dialog.build()
        except Exception as exc:
            # Nothing has been shown yet: the same as a missing Qt.
            window = getattr(dialog, 'window', None)
            if window is not None:
                window.deleteLater()
            raise CaseManagerUnavailable('The case manager could not be built: {}'.format(_friendly_exception(exc))) from None
        try:
            dialog.run()
        except Exception as exc:
            raise OutageAssessmentError('The case manager stopped with an error: {}. Nothing was calculated.'.format(
                _friendly_exception(exc))) from None
        finally:
            dialog.window.deleteLater()
    finally:
        sys.excepthook = previous_hook
    return dialog.outcome
