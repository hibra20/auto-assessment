"""Pack the report pages and their dictionary into one .mrt: python ui/pack_report.py

Open the file in the Stimulsoft designer of PowerFactory instead of loading the .dct and each .pg.
"""
import os
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
NAME = 'MASTER_OUTAGE_ASSESSMENT_TABLES'
HARNESS = ROOT / 'ui' / 'stimulsoft_harness'
TARGET = ROOT / 'output' / 'report' / (NAME + '.mrt')


def dotnet():
    found = shutil.which('dotnet') or shutil.which('dotnet', path=os.environ.get('DOTNET_ROOT') or '')
    if not found:
        raise SystemExit('dotnet was not found. Add it to PATH or set DOTNET_ROOT to its folder.')
    return found


def harness(*arguments):
    subprocess.run([dotnet(), 'run', '-c', 'Release', '--project', str(HARNESS), '--', *map(str, arguments)], check=True)


if __name__ == '__main__':
    harness('--pack', ROOT / 'designer-pages' / NAME, TARGET)
    sys.exit(0)
