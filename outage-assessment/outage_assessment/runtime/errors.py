"""Exceptions of the tool and their texts for the user."""

from __future__ import annotations


class OutageAssessmentError(RuntimeError):
    """Expected runtime error with an actionable user-facing message.

    `details` are the facts behind it (objects, values read back, what was
    found), one line each; `hint` is what the engineer can do. Both appear in
    the failure report.
    """

    def __init__(self, message='', details=(), hint=''):
        super().__init__(message)
        self.details = [str(line) for line in details or ()]
        self.hint = hint


class RecordingError(OutageAssessmentError):
    """The kept result object records none of the assessed variables; every further run would do the same."""


class OutageAssessmentCancelled(OutageAssessmentError):
    """The engineer cancelled the case manager; nothing was calculated or changed."""


# PowerFactory reports why it refused a command only in its output window; Python sees "method call failed".
REFUSED_HINT = ("PowerFactory names the cause in its own message just above this line, for example a licence that "
                "does not include the quasi-dynamic simulation or the contingency analysis. The result object of this "
                "run stays in the study case and may be empty.")


def _friendly_exception(exc):
    if exc is None:
        return "unknown error"
    messages = []
    current = exc
    seen = set()
    while current is not None and id(current) not in seen and len(messages) < 3:
        seen.add(id(current))
        text = str(current).strip()
        label = type(current).__name__
        messages.append("{}: {}".format(label, text) if text else label)
        if current.__cause__ is not None:
            current = current.__cause__
        elif not current.__suppress_context__:
            current = current.__context__
        else:
            current = None
    return " -> ".join(messages)
