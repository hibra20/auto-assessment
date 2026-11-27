"""Build a local release package of Outage Assessment (development tool, not part of the delivery).

    python3 ui/build_release.py [--out DIR] [--run-tests] [--native-validation FILE]

The package dist/GridLensAssessment-<publisher version>/ holds what is installed in PowerFactory:

    main.py, main_qt.py                 the two scripts (tkinter and PyQt case manager)
    designer-pages/MASTER_GRIDLENS/     the central report template (.dct + .pg)
    designer-pages/OA_COMPATIBILITY_TEST/ and powerfactory_tests/publish_compatibility_test.py
                                        the native compatibility test of the report engine
    designer-pages/legacy/...           the three 7.3 templates, still readable with this script
    INSTALLATION.md, INSTALLATION.de.md, CHANGELOG.md
    release-manifest.json, SHA256SUMS

and next to it the same as a zip. The delivered files and their checksums are the same for the same sources (the
zip entries carry a fixed date); only release-manifest.json differs between two builds, because it records the
build time and the state of the working tree. Before packing, the tool refuses a release whose main_qt.py or designer files are not what their builds
write, whose two scripts name different versions, or whose CHANGELOG does not describe the publisher version.

Without --native-validation the package is a development release: nothing in it has been checked in PowerFactory,
and the manifest says so. --native-validation names a file with the record of a native acceptance; it is copied
into the package and the manifest marks the release as natively validated. --run-tests runs the test suite for
both scripts and writes the result into the manifest; otherwise the manifest says the tests were not run.
Nothing is published or uploaded.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = {"tk": ROOT / "outage-assessment" / "main.py", "qt": ROOT / "outage-assessment" / "main_qt.py"}
VERSIONS = ("PUBLISHER_VERSION", "TEMPLATE_VERSION", "MASTER_TEMPLATE_VERSION", "DATA_CONTRACT_VERSION",
            "CLASSIFICATION_VERSION", "LOG_SCHEMA_VERSION", "SETTINGS_VERSION", "CASE_CONFIG_SCHEMA_VERSION")
TEMPLATES = {"MASTER_GRIDLENS": "central template", "OA_COMPATIBILITY_TEST": "native compatibility test"}
LEGACY = ("MASTER_OUTAGE_ASSESSMENT", "MASTER_OUTAGE_ASSESSMENT_DETAIL", "MASTER_OUTAGE_ASSESSMENT_TABLES")
FIXED_DATE = (2026, 1, 1, 0, 0, 0)


class ReleaseError(Exception):
    pass


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def versions(path):
    """The version constants a script assigns, read without running it."""
    found = {}
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if node.targets[0].id in VERSIONS and isinstance(node.value, ast.Constant):
                found[node.targets[0].id] = node.value.value
    missing = set(VERSIONS) - set(found)
    if missing:
        raise ReleaseError("{} does not set {}".format(path.name, ", ".join(sorted(missing))))
    return found


def check_sources():
    """Refuse sources whose generated parts are stale or whose versions disagree; the versions of main.py."""
    runtime = _load("build_runtime", ROOT / "ui" / "build_runtime.py")
    if runtime.build() != SCRIPTS["qt"].read_text(encoding="utf-8"):
        raise ReleaseError("main_qt.py is not in line with main.py: run python3 ui/build_runtime.py")
    master = _load("build_master_gridlens", ROOT / "ui" / "build_master_gridlens.py")
    stale = [str(path.relative_to(ROOT)) for path, text in master.files().items()
             if not path.is_file() or path.read_text(encoding="utf-8") != text]
    compat = _load("build_compatibility_report", ROOT / "ui" / "build_compatibility_report.py")
    stale += [name for name, text in compat.files().items()
              if (compat.TARGET / name).read_text(encoding="utf-8") != text]
    if stale:
        raise ReleaseError("designer files out of date: {} (run the designer builds)".format(", ".join(stale)))
    tk, qt = versions(SCRIPTS["tk"]), versions(SCRIPTS["qt"])
    if tk != qt:
        raise ReleaseError("main.py and main_qt.py name different versions: {} / {}".format(tk, qt))
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    if not re.search(r"(?m)^## {}\b".format(re.escape(tk["PUBLISHER_VERSION"])), changelog):
        raise ReleaseError("CHANGELOG.md has no section for publisher {}".format(tk["PUBLISHER_VERSION"]))
    return tk


def git(*arguments):
    command = shutil.which("git") or "/Library/Developer/CommandLineTools/usr/bin/git"
    try:
        done = subprocess.run([command, *arguments], cwd=ROOT, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def run_tests():
    """{runtime: summary line} of the test suite without GUI tests, for both scripts."""
    results = {}
    for runtime in ("tk", "qt"):
        done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-m", "not gui", "-p", "no:cacheprovider"],
                              cwd=ROOT, capture_output=True, text=True,
                              env=dict(os.environ, OUTAGE_ASSESSMENT_TEST_RUNTIME=runtime))
        lines = [line for line in done.stdout.splitlines() if " passed" in line or " failed" in line]
        results[runtime] = {"exit_code": done.returncode, "summary": lines[-1].strip("= ") if lines else "no result"}
    return results


def compatibility(found):
    return [
        {"script": "publisher {} (contract {})".format(found["PUBLISHER_VERSION"], found["DATA_CONTRACT_VERSION"]),
         "template": "MASTER_GRIDLENS {}".format(found["MASTER_TEMPLATE_VERSION"]), "works": True,
         "note": "the template reads every table of contract {}".format(found["DATA_CONTRACT_VERSION"])},
        {"script": "publisher {} (contract {})".format(found["PUBLISHER_VERSION"], found["DATA_CONTRACT_VERSION"]),
         "template": "MASTER_OUTAGE_ASSESSMENT, _DETAIL, _TABLES {}".format(found["TEMPLATE_VERSION"]), "works": True,
         "note": "the 7.3 templates read only the tables of contract 7.3, which this script still publishes"},
        {"script": "publisher 8.3.x (contract 7.3)", "template": "MASTER_OUTAGE_ASSESSMENT, _DETAIL, _TABLES 7.3.0",
         "works": True, "note": "unchanged"},
        {"script": "publisher 8.3.x (contract 7.3)", "template": "MASTER_GRIDLENS {}".format(
            found["MASTER_TEMPLATE_VERSION"]), "works": False,
         "note": "contract 7.3 lacks the tables of the central template (ScriptedPageHeader and nine more)"},
    ]


def package(out, found, tests, native):
    name = "GridLensAssessment-" + found["PUBLISHER_VERSION"]
    folder = out / name
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    copies = {"main.py": SCRIPTS["tk"], "main_qt.py": SCRIPTS["qt"], "CHANGELOG.md": ROOT / "CHANGELOG.md",
              "INSTALLATION.md": ROOT / "docs" / "INSTALLATION.md",
              "INSTALLATION.de.md": ROOT / "docs" / "de" / "INSTALLATION.md",
              "powerfactory_tests/publish_compatibility_test.py":
                  ROOT / "powerfactory_tests" / "publish_compatibility_test.py"}
    for template in TEMPLATES:
        for path in sorted((ROOT / "designer-pages" / template).glob("*")):
            copies["designer-pages/{}/{}".format(template, path.name)] = path
    for template in LEGACY:
        for path in sorted((ROOT / "designer-pages" / template).glob("*")):
            copies["designer-pages/legacy/{}/{}".format(template, path.name)] = path
    if native:
        copies["native-validation" + Path(native).suffix] = Path(native)
    for relative, source in copies.items():
        target = folder / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    checksums = {relative: hashlib.sha256((folder / relative).read_bytes()).hexdigest() for relative in sorted(copies)}
    commit = git("rev-parse", "HEAD")
    dirty = git("status", "--porcelain")
    manifest = {
        "schema": "outage_assessment.release", "schema_version": "1.0",
        "release_version": found["PUBLISHER_VERSION"],
        "release_kind": "validated" if native else "development",
        "versions": {
            "publisher": found["PUBLISHER_VERSION"], "template": found["MASTER_TEMPLATE_VERSION"],
            "legacy_template": found["TEMPLATE_VERSION"], "data_contract": found["DATA_CONTRACT_VERSION"],
            "classification": found["CLASSIFICATION_VERSION"], "logging_schema": found["LOG_SCHEMA_VERSION"],
            "settings": found["SETTINGS_VERSION"], "case_configuration": found["CASE_CONFIG_SCHEMA_VERSION"]},
        "git": {"commit": commit or "unknown", "working_tree": "unknown" if dirty is None else (
            "clean" if not dirty else "not clean: the package holds uncommitted changes")},
        "build_time": datetime.now().astimezone().isoformat(timespec="seconds"),
        "powerfactory": {"developed_for": "PowerFactory 2026", "tested_natively": [] if not native else ["see "
                         "native-validation" + Path(native).suffix]},
        "gui_variants": {"main.py": "tkinter (standard library)",
                         "main_qt.py": "PyQt6 or PyQt5, installed in PowerFactory's Python"},
        "templates": dict({template: TEMPLATES[template] for template in TEMPLATES},
                          **{"legacy/" + template: "7.3 template, kept until MASTER_GRIDLENS is validated"
                             for template in LEGACY}),
        "compatibility": compatibility(found),
        "tests": tests or "not run by this release build (use --run-tests)",
        "native_validation": "done: see native-validation" + Path(native).suffix if native else
                             "open: nothing in this package has been run in PowerFactory",
        "sha256": checksums,
    }
    (folder / "release-manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + "\n",
                                                  encoding="utf-8")
    (folder / "SHA256SUMS").write_text("".join("{}  {}\n".format(digest, relative)
                                               for relative, digest in checksums.items()), encoding="utf-8")
    archive = out / (name + ".zip")
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as handle:
        for path in sorted(item for item in folder.rglob("*") if item.is_file()):
            info = zipfile.ZipInfo(path.relative_to(out).as_posix(), FIXED_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            handle.writestr(info, path.read_bytes())
    return folder, archive, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=str(ROOT / "dist"))
    parser.add_argument("--run-tests", action="store_true")
    parser.add_argument("--native-validation", metavar="FILE")
    args = parser.parse_args()
    try:
        found = check_sources()
        tests = run_tests() if args.run_tests else None
        if tests and any(result["exit_code"] for result in tests.values()):
            raise ReleaseError("the tests failed: {}".format(tests))
        folder, archive, manifest = package(Path(args.out), found, tests, args.native_validation)
    except ReleaseError as exc:
        print("release refused: " + str(exc))
        return 1
    print("{} release {} in {} and {}".format(manifest["release_kind"], manifest["release_version"], folder, archive))
    print("git: {} ({})".format(manifest["git"]["commit"][:12], manifest["git"]["working_tree"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
