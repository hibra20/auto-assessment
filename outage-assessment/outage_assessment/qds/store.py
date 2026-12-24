"""Result objects kept in the study case for later evaluation."""

from __future__ import annotations

import re
from datetime import datetime

from ..config import SNAPSHOT_PREFIX
from ..version import PUBLISHER_VERSION
from ..runtime.errors import OutageAssessmentError, _friendly_exception
from ..pf.objects import _as_objects, _contents, object_description, object_key, object_name


class ResultStore:
    """The ElmRes of every run. They stay in the study case after the run, one per case.

    Names read OA_<yymmdd-HHMMSS>_<case id> (at most 39 characters), so the runs of one Outage Assessment
    execution sort together and every case can be opened in PowerFactory.
    """

    def __init__(self, stamp=None, study_case=None):
        if stamp is None:
            moment = datetime.now().timestamp()
            used = set(kept_stamps(study_case)) if study_case is not None else set()
            stamp = datetime.fromtimestamp(moment).strftime('%y%m%d-%H%M%S')
            while stamp in used:
                moment += 1
                stamp = datetime.fromtimestamp(moment).strftime('%y%m%d-%H%M%S')
        self.stamp = stamp
        self.objects = []
        self.by_case = {}

    def name_for(self, case_id):
        return "{}{}_{}".format(SNAPSHOT_PREFIX, self.stamp, case_id)

    def append(self, obj, case_id=None):
        self.objects.append(obj)
        if case_id is not None:
            self.by_case[case_id] = object_name(obj)

    def __bool__(self):
        return bool(self.objects)

    def __len__(self):
        return len(self.objects)

    def __iter__(self):
        return iter(self.objects)


def _case_result_object(study_case, template, case_id, name=None):
    """The kept copy of a calculated result object, in the study case, named for its case."""
    name = name or "{}{}_{}".format(SNAPSHOT_PREFIX, datetime.now().strftime("%y%m%d-%H%M%S"), case_id)
    snapshot = None
    if template is not None:
        copier = getattr(study_case, "AddCopy", None)
        if callable(copier):
            try:
                copies = _as_objects(copier(template))
                snapshot = copies[0] if copies else None
            except Exception:
                snapshot = None
        if snapshot is None:
            copier = getattr(study_case, "CopyObject", None)
            if callable(copier):
                try:
                    copies = _as_objects(copier(template, name))
                    snapshot = copies[0] if copies else None
                except Exception:
                    snapshot = None
    if snapshot is None:
        raise OutageAssessmentError(
            "PowerFactory could not copy the result object of {} after its run, so the run cannot be kept; the "
            "next run would overwrite it.".format(case_id),
            details=["Result object to copy: {}".format(object_key(template) if template is not None else "none"),
                     "Study case: {}".format(object_key(study_case))])
    # A copy that cannot carry its name is removed again: it would be an
    # anonymous duplicate of the configured result object.
    try:
        snapshot.loc_name = name
    except Exception:
        try:
            snapshot.SetAttribute("loc_name", name)
        except Exception as exc:
            try:
                snapshot.Delete()
            except Exception:
                pass
            raise OutageAssessmentError(
                "PowerFactory could not name the result object of the case: {}".format(
                    _friendly_exception(exc))) from None
    if object_name(snapshot) != name:
        try:
            snapshot.Delete()
        except Exception:
            pass
        raise OutageAssessmentError("PowerFactory did not retain the name of the result object of the case.")
    return snapshot


def mark_result_object(obj, case_id, fingerprint=''):
    """Write case and fingerprint into the description of a kept result object, for a later re-evaluation."""
    try:
        obj.desc = ["Outage Assessment {}; case {}; fingerprint {}".format(PUBLISHER_VERSION, case_id, fingerprint or '-')]
    except Exception:
        pass


def result_fingerprint(obj):
    """The fingerprint in the description of a kept QDS or n-1 result object, or None."""
    match = re.search(r'fingerprint ([^\s;]+)', object_description(obj))
    return match.group(1) if match and match.group(1) != '-' else None


KEPT_STAMP = re.compile(r'^' + re.escape(SNAPSHOT_PREFIX) + r'(\d{6}-\d{6})_')


def kept_stamps(study_case):
    """The stamps of earlier Outage Assessment runs whose result objects are kept in the study case, newest first."""
    stamps = set()
    for obj in _contents(study_case, '*.ElmRes'):
        match = KEPT_STAMP.match(object_name(obj))
        if match:
            stamps.add(match.group(1))
    return sorted(stamps, reverse=True)
