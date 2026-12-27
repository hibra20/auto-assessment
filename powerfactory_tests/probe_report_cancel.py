"""Which ending of the extension script keeps PowerFactory from generating the report?

Put this file, instead of start_outage_assessment.py, into the ComPython on the "Extensions" page of the IntReport,
generate the report, and note whether a report opens or an error appears. Then change MODE and repeat. It changes
nothing in the project.
"""

import sys

import powerfactory

# 1: SystemExit(1), what Outage Assessment does today on Cancel    2: an error that nobody catches
# 3: sys.exit(2)                                                   4: the script just ends (for comparison)
MODE = 1

app = powerfactory.GetApplication()
app.PrintPlain('[OA probe] report cancel, MODE {}, __name__ {!r}: the script ends now.'.format(MODE, __name__))
if MODE == 1:
    raise SystemExit(1)
if MODE == 2:
    raise RuntimeError('[OA probe] the report must not be generated')
if MODE == 3:
    sys.exit(2)
