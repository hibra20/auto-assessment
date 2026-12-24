"""Standalone ComPython: create test planned outages in the 39 Bus New England System (IEEE39).

Activate the project and study case, then run this whole file as a separate ComPython. The outages are placed in the
first week from the start time of the ComStatsim and stay in the project's outage folder. Running it again skips the
ones that exist; delete them in PowerFactory when they are no longer needed.
"""

import re

# name, class, bus numbers, (day, hour) of the begin and of the end; day 1 is the day of the ComStatsim start time
OUTAGES = (
    ("M1", "ElmLne", (16, 17), (1, 7), (1, 17)),    # one day, central corridor
    ("M2", "ElmLne", (4, 14), (2, 6), (3, 18)),     # across a night
    ("M3", "ElmLne", (26, 29), (3, 8), (3, 16)),    # overlaps M2
    ("M4", "ElmLne", (21, 22), (4, 7), (4, 19)),    # generation area of bus 22 and 23
    ("M5", "ElmTr2", (11, 12), (4, 0), (6, 0)),     # transformer, two days
    ("M6", "ElmLne", (5, 6), (5, 8), (5, 16)),      # heavily used line
    ("M7", "ElmLne", (13, 14), (5, 10), (5, 14)),   # together with M5 and M6
    ("M8", "ElmLne", (2, 25), (6, 6), (7, 20)),     # weekend
)


def main():
    import powerfactory

    app = powerfactory.GetApplication()
    say = app.PrintPlain
    qds = app.GetFromStudyCase("ComStatsim")
    start = qds.GetAttribute("startTime") if qds is not None else None
    folder = app.GetProjectFolder("outage")
    if start is None or folder is None:
        say("FAILED  needs a study case with a ComStatsim start time and a project outage folder")
        return

    elements = {}
    for kind in ("ElmLne", "ElmTr2"):
        for item in app.GetCalcRelevantObjects("*." + kind) or []:
            numbers = [int(number) for number in re.findall(r"\d+", item.loc_name)]
            if len(numbers) == 2:
                elements[kind, frozenset(numbers)] = item

    existing = {item.loc_name for item in folder.GetContents("*.IntPlannedout", 1) or []}
    created = 0
    for number, kind, buses, begin, end in OUTAGES:
        element = elements.get((kind, frozenset(buses)))
        if element is None:
            say("MISSING {}: no {} between bus {} and {}".format(number, kind, *buses))
            continue
        name = "IEEE39 {} {}".format(number, element.loc_name)
        if name in existing:
            say("EXISTS  {}".format(name))
            continue
        first, last = (int(start + (day - 1) * 86400 + hour * 3600) for day, hour in (begin, end))
        outage = folder.CreateObject("IntPlannedout", name)
        # PowerFactory checks every write ("end before beginning"), so the end comes first when it has to.
        writes = [("starttime", first), ("endtime", last)]
        if first > (outage.GetAttribute("endtime") or 0):
            writes.reverse()
        for attribute, value in writes + [("components", [element])]:
            outage.SetAttribute(attribute, value)
        if (outage.GetAttribute("starttime"), outage.GetAttribute("endtime")) != (first, last) \
                or len(outage.GetAttribute("components") or []) != 1:
            say("FAILED  {}: PowerFactory did not take the values".format(name))
            outage.Delete()
            continue
        created += 1
        say("CREATED {}: day {} {:02d}:00 to day {} {:02d}:00".format(name, *begin, *end))
    say("{} planned outages created in {}".format(created, folder.loc_name))


if __name__ == "__main__":
    main()
