"""main_qt.py derived from main.py (ui/build_runtime.py).

Skipped where the development tools are not part of the checkout (the delivery holds only the two scripts).
"""

from __future__ import annotations

import importlib.util

import pytest

from _paths import delivered, tool

BUILD = tool("build_runtime.py")
if BUILD is None:
    pytest.skip("ui/build_runtime.py is not in this checkout", allow_module_level=True)
SPEC = importlib.util.spec_from_file_location("build_runtime", BUILD)
br = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(br)


def _texts():
    return (delivered("main.py", runtime="tk").read_text(encoding="utf-8"),
            delivered("main.py", runtime="qt").read_text(encoding="utf-8"))


def test_main_qt_is_what_the_tool_derives_from_main():
    tk, qt = _texts()
    assert br.build(tk, qt) == qt, "main_qt.py is out of date: run python3 ui/build_runtime.py"


def test_deriving_twice_changes_nothing():
    tk, qt = _texts()
    once = br.build(tk, qt)
    assert br.build(tk, once) == once
    assert once.count(br.NOTICE) == 1 and once.count("from __future__ import annotations") == 1


def test_a_change_to_main_reaches_main_qt_and_the_qt_window_stays():
    tk, qt = _texts()
    changed = tk.replace("PUBLISHER_VERSION = '", "PUBLISHER_VERSION = '9.", 1)
    derived = br.build(changed, qt)
    assert "PUBLISHER_VERSION = '9." in derived
    assert br.WINDOW.findall(derived) == br.WINDOW.findall(qt), "the PyQt window is kept"
    assert "QT_BINDING" in derived and "import tkinter" not in br.WINDOW.findall(derived)[0]


def test_an_edit_outside_the_qt_window_is_overwritten():
    tk, qt = _texts()
    tampered = qt.replace("def validate_payload(payload):", "def validate_payload(payload):  # edited", 1)
    assert br.build(tk, tampered) == qt


@pytest.mark.parametrize("change, message", [
    (lambda tk, qt: (tk.replace("# <<< end of the window of the case manager\n", "", 1), qt), "window blocks"),
    (lambda tk, qt: (tk, qt.replace("# >>> window of the case manager", "# >>> window of the case manager\n"
                                    "import numpy\n# >>> window of the case manager", 1)), "window blocks"),
    (lambda tk, qt: (tk, qt.replace("QT_BINDING = 'auto'", "QT_BINDING = 'auto'\nimport numpy", 1)),
     "PowerFactory does not provide"),
    (lambda tk, qt: (tk.replace("def run_case_manager(", "def run_tk_case_manager(", 1), qt),
     "from only one window"),
    (lambda tk, qt: (tk.replace("def validate_payload(payload):", "def validate_payload(payload:", 1), qt),
     "does not compile|invalid syntax|was never closed"),
])
def test_the_tool_refuses_unsafe_input(change, message):
    tk, qt = change(*_texts())
    with pytest.raises((br.BuildError, SyntaxError), match=message):
        br.build(tk, qt)


def test_check_mode_reports_a_stale_main_qt(monkeypatch, capsys):
    monkeypatch.setattr(br, "build", lambda: "stale\n")
    monkeypatch.setattr("sys.argv", ["build_runtime.py", "--check"])
    assert br.main() == 1
    assert "out of date" in capsys.readouterr().out
