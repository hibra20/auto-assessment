"""Errors PowerFactory writes into its output window.

A contingency analysis can fail at single study times and still return no error code; then the message in the output
window is the only sign of it.
"""

from __future__ import annotations

import contextlib
import re

ERROR_LINE = re.compile(r'err(or)?\b', re.IGNORECASE)

# The output window of the running calculation, None where it cannot be read.
_WINDOW = None


@contextlib.contextmanager
def watched(app):
    """Within the block errors_since() reads the output window of `app`, if PowerFactory offers it."""
    global _WINDOW
    try:
        window = app.GetOutputWindow()
    except Exception:
        window = None
    _WINDOW = window
    if errors() is None:
        _WINDOW = None
    try:
        yield
    finally:
        _WINDOW = None


def errors():
    """The error messages in the output window, oldest first; None when they cannot be read."""
    if _WINDOW is None:
        return None
    with contextlib.suppress(Exception):
        _WINDOW.Flush()
    try:
        return _lines(_WINDOW.GetContent(_WINDOW.MessageType.Error))
    except Exception:
        pass
    try:        # without the filter the lines name their kind: 'err  - The contingency analysis failed ...'
        return [line for line in _lines(_WINDOW.GetContent()) if ERROR_LINE.match(line)]
    except Exception:
        return None


def _lines(content):
    found = content.splitlines() if isinstance(content, str) else content or ()
    return [' '.join(str(line).split()) for line in found]


def errors_since(before):
    """The errors written after errors() returned `before`; [] when the window cannot be read."""
    now = errors()
    if not now or before is None:
        return []
    # The window drops its oldest lines when it is full or cleared; then only what still matches is known.
    known = len(before) if now[:len(before)] == before else next(
        (len(before) - gone for gone in range(1, len(before) + 1)
         if now[:len(before) - gone] == before[gone:]), 0)
    return now[known:]
