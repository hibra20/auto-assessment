"""Standalone ComPython probe: does the topology fingerprint notice a change?

WRITES INTO THE MODEL: it takes one line out of service (outserv = 1), calculates the fingerprint and puts the line
back (outserv as before, read back). With an active recording expansion stage the change is recorded in that stage.

Activate the project and study case, run this file as a ComPython and send back the output window or the log file.
"""

import hashlib
import os
import time
from datetime import datetime

APP = None
LOG_PATH = None


def emit(message):
    if LOG_PATH:
        try:
            with open(LOG_PATH, "a", encoding="utf-8") as stream:
                stream.write(message + "\n")
        except OSError:
            pass
    try:
        APP.PrintPlain(message)
    except Exception:
        print(message, flush=True)


def connections():
    """{terminal: what it is connected to}, regarding breakers, disconnectors and in-service state."""
    return {terminal.GetFullName(): tuple(sorted(item.GetFullName() for item in
                                                 terminal.GetConnectedElements(1, 1, 1) or []))
            for terminal in APP.GetCalcRelevantObjects("*.ElmTerm") or []}


def fingerprint(label):
    started = time.monotonic()
    found = connections()
    text = "\n".join("{}={}".format(key, ",".join(value)) for key, value in sorted(found.items()))
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
    emit("  fingerprint {:<28} {}  ({} terminals, {} connections, {:.2f} s)".format(
        label, digest, len(found), sum(len(value) for value in found.values()), time.monotonic() - started))
    return digest, found


def probe():
    lines = sorted((line for line in APP.GetCalcRelevantObjects("*.ElmLne") or []
                    if line.GetAttribute("outserv") == 0), key=lambda line: line.loc_name)
    if not lines:
        emit("No line in service: nothing tested.")
        return
    line = lines[0]
    try:
        stage = APP.GetRecordingStage()
        emit("Recording stage: {}".format(stage.loc_name if stage is not None else "none"))
    except Exception as exc:
        emit("Recording stage: not readable ({})".format(exc))
    before, reference = fingerprint("before")
    original = line.GetAttribute("outserv")
    emit("Taking line {} out of service".format(line.loc_name))
    try:
        line.SetAttribute("outserv", 1)
        emit("  read back: outserv = {!r}".format(line.GetAttribute("outserv")))
        during, found = fingerprint("line out of service")
        changed = sorted(key for key in set(found) | set(reference) if found.get(key) != reference.get(key))
        emit("RESULT: the fingerprint {} the change ({} terminals differ)".format(
            "NOTICED" if during != before else "DID NOT NOTICE", len(changed)))
        for key in changed[:10]:
            emit("    {}".format(key.rsplit("\\", 1)[-1]))
    finally:
        line.SetAttribute("outserv", original)
        restored = line.GetAttribute("outserv")
        emit("Restore: line {} outserv = {!r}{}".format(
            line.loc_name, restored, "" if restored == original else "  <-- NOT RESTORED, set it back by hand"))
    after, _ = fingerprint("after restoring")
    emit("RESULT: the fingerprint is {} the one before".format("the same as" if after == before else "DIFFERENT from"))


def main():
    global APP, LOG_PATH
    import powerfactory

    APP = powerfactory.GetApplication()
    folder = os.path.join(os.path.expanduser("~"), "OutageAssessment", "probes")
    try:
        os.makedirs(folder, exist_ok=True)
        LOG_PATH = os.path.join(folder, "topology_fingerprint_{}.log".format(datetime.now().strftime("%y%m%d-%H%M%S")))
    except OSError:
        LOG_PATH = None
    emit("[topology fingerprint probe] BEGIN")
    emit("Log file: {}".format(LOG_PATH or "could not be written"))
    try:
        probe()
    except Exception as exc:
        emit("FAILED: {}: {}".format(type(exc).__name__, exc))
    emit("[topology fingerprint probe] END")


if __name__ == "__main__":
    main()
