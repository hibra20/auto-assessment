"""Result objects kept in the study case for later evaluation."""

from __future__ import annotations

import functools
import re
from datetime import datetime

from ..config import REFERENCE_CASE_ID, SNAPSHOT_PREFIX
from ..version import PUBLISHER_VERSION
from ..runtime.errors import OutageAssessmentError, _friendly_exception
from ..pf.objects import _contents, object_description, object_key, object_name
from ..pf.restore import StateGuard


OBJECT_NAME_LENGTH = 40
# The longest ending of an n-1 result object: a repetition of (n-1)' in several blocks, _N1PR_99.
LONGEST_ENDING = 8


def study_part(study, case_ids=()):
    """The study name as it stands in the names of the result objects; '' when the case ids leave no room for it."""
    longest = max([len(REFERENCE_CASE_ID)] + [len(case_id) for case_id in case_ids])
    room = OBJECT_NAME_LENGTH - len(run_prefix('yymmdd-HHMMSS')) - 1 - longest - LONGEST_ENDING
    part = re.sub(r'[\W_]+', '-', str(study or '')).strip('-')[:max(0, room)].strip('-')
    return part if len(part) > 1 or part == str(study) else ''


def run_prefix(stamp, part=''):
    """How the names of all result objects of a run begin."""
    return '{}{}_{}'.format(SNAPSHOT_PREFIX, stamp, part + '_' if part else '')


class ResultStore:
    """The ElmRes of every run. They stay in the study case after the run, one per case.

    Names read OA_<yymmdd-HHMMSS>_<case id>, with a study name OA_<yymmdd-HHMMSS>_<study>_<case id>, so the runs of one
    Outage Assessment execution sort together and every case can be opened in PowerFactory. PowerFactory keeps 40
    characters: the study is shortened as far as the longest case id needs it; its full name is in the description.
    """

    def __init__(self, stamp=None, study_case=None, study='', case_ids=()):
        if stamp is None:
            moment = datetime.now().timestamp()
            used = set(kept_stamps(study_case)) if study_case is not None else set()
            stamp = datetime.fromtimestamp(moment).strftime('%y%m%d-%H%M%S')
            while stamp in used:
                moment += 1
                stamp = datetime.fromtimestamp(moment).strftime('%y%m%d-%H%M%S')
        self.stamp = stamp
        self.study = ' '.join(str(study or '').split())
        self.study_part = study_part(self.study, case_ids)
        self.objects = []
        self.by_case = {}

    def name_for(self, case_id):
        return run_prefix(self.stamp, self.study_part) + case_id

    def study_mark(self):
        """What the description of every kept result says about the study; '' without one."""
        # Without the characters that end a part of a description or stand for a place to fill.
        return '; name part {}; study {}'.format(self.study_part or '-', re.sub(r'[;{}]', ',', self.study)) if self.study else ''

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
    with StateGuard() as guard:
        snapshot = None
        for method, arguments in (("AddCopy", (template,)), ("CopyObject", (template, name))):
            copier = getattr(study_case, method, None)
            if snapshot is None and template is not None and callable(copier):
                try:
                    snapshot = guard.copy(study_case, template, "copy of the result object of " + case_id,
                                          functools.partial(copier, *arguments))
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
                raise OutageAssessmentError(
                    "PowerFactory could not name the result object of the case: {}".format(
                        _friendly_exception(exc))) from None
        if object_name(snapshot) != name:
            raise OutageAssessmentError("PowerFactory did not retain the name of the result object of the case.")
        guard.keep()
    return snapshot


def mark_result_object(obj, case_id, fingerprint='', study_mark=''):
    """Write case and fingerprint into the description of a kept result object, for a later re-evaluation."""
    try:
        obj.desc = ["Outage Assessment {}; case {}; fingerprint {}{}".format(
            PUBLISHER_VERSION, case_id, fingerprint or '-', study_mark)]
    except Exception:
        pass


def result_fingerprint(obj):
    """The fingerprint in the description of a kept QDS or n-1 result object, or None."""
    match = re.search(r'fingerprint ([^\s;]+)', object_description(obj))
    return match.group(1) if match and match.group(1) != '-' else None


KEPT_STAMP = re.compile(r'^' + re.escape(SNAPSHOT_PREFIX) + r'(\d{6}-\d{6})_')


KEPT_STUDY = re.compile(r'; name part (\S+); study ([^;\r\n]+)')


def kept_studies(study_case):
    """{stamp: (study name, its part in the object names)} of the earlier runs kept in the study case, newest first."""
    found = {}
    for obj in _contents(study_case, '*.ElmRes'):
        match = KEPT_STAMP.match(object_name(obj))
        if match and not found.get(match.group(1), ('',))[0]:
            study = KEPT_STUDY.search(object_description(obj))
            found[match.group(1)] = (study.group(2), '' if study.group(1) == '-' else study.group(1)) if study else ('', '')
    return dict(sorted(found.items(), reverse=True))


def kept_stamps(study_case):
    """The stamps of earlier Outage Assessment runs whose result objects are kept in the study case, newest first."""
    return list(kept_studies(study_case))
