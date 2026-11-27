"""The release build (ui/build_release.py): package, manifest, checksums and the checks before packing.

Skipped where the development tools are not part of the checkout.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import zipfile

import pytest

from _paths import ROOT, delivered, tool

RELEASE = tool("build_release.py")
if RELEASE is None:
    pytest.skip("ui/build_release.py is not in this checkout", allow_module_level=True)
SPEC = importlib.util.spec_from_file_location("build_release", RELEASE)
rel = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rel)


@pytest.fixture(scope="module")
def release(tmp_path_factory):
    out = tmp_path_factory.mktemp("dist")
    found = rel.check_sources()
    folder, archive, manifest = rel.package(out, found, None, None)
    return folder, archive, manifest, found


def test_the_package_holds_the_scripts_templates_and_instructions(release):
    folder, archive, manifest, found = release
    assert folder.name == "GridLensAssessment-" + found["PUBLISHER_VERSION"]
    for name in ("main.py", "main_qt.py", "CHANGELOG.md", "INSTALLATION.md", "INSTALLATION.de.md",
                 "release-manifest.json", "SHA256SUMS", "designer-pages/MASTER_GRIDLENS/MASTER_GRIDLENS.dct",
                 "designer-pages/MASTER_GRIDLENS/00_Cover.pg", "designer-pages/OA_COMPATIBILITY_TEST/00_Cover.pg",
                 "powerfactory_tests/publish_compatibility_test.py",
                 "designer-pages/legacy/MASTER_OUTAGE_ASSESSMENT/MASTER_OUTAGE_ASSESSMENT.dct"):
        assert (folder / name).is_file(), name
    assert (folder / "main.py").read_bytes() == delivered("main.py", runtime="tk").read_bytes()
    with zipfile.ZipFile(archive) as handle:
        names = set(handle.namelist())
    assert {"{}/{}".format(folder.name, path.relative_to(folder).as_posix())
            for path in folder.rglob("*") if path.is_file()} == names


def test_the_manifest_names_every_version_from_main_py(release):
    _folder, _archive, manifest, found = release
    written = json.loads((release[0] / "release-manifest.json").read_text(encoding="utf-8"))
    assert written == manifest
    versions = manifest["versions"]
    assert versions["publisher"] == found["PUBLISHER_VERSION"] == manifest["release_version"]
    assert versions["template"] == found["MASTER_TEMPLATE_VERSION"]
    assert versions["legacy_template"] == found["TEMPLATE_VERSION"]
    for key in ("data_contract", "classification", "logging_schema", "settings", "case_configuration"):
        assert versions[key], key
    assert manifest["git"]["commit"] and manifest["git"]["working_tree"]


def test_a_release_without_native_validation_is_a_development_release(release):
    manifest = release[2]
    assert manifest["release_kind"] == "development"
    assert manifest["native_validation"].startswith("open")
    assert "not run" in manifest["tests"]


def test_every_delivered_file_has_its_checksum(release):
    folder, _archive, manifest, _found = release
    files = {path.relative_to(folder).as_posix() for path in folder.rglob("*") if path.is_file()}
    assert set(manifest["sha256"]) == files - {"release-manifest.json", "SHA256SUMS"}
    for relative, digest in manifest["sha256"].items():
        assert hashlib.sha256((folder / relative).read_bytes()).hexdigest() == digest
    lines = (folder / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    assert lines == ["{}  {}".format(digest, relative) for relative, digest in manifest["sha256"].items()]


def test_the_compatibility_matrix_tells_which_script_reads_which_template(release):
    rows = release[2]["compatibility"]
    assert any(row["works"] and "MASTER_GRIDLENS" in row["template"] for row in rows)
    assert any(not row["works"] and "contract 7.3" in row["script"] and "MASTER_GRIDLENS" in row["template"]
               for row in rows)


def test_two_builds_deliver_the_same_files(release, tmp_path):
    folder, _archive, manifest, found = release
    _again, _zip, second = rel.package(tmp_path, found, None, None)
    assert second["sha256"] == manifest["sha256"]


def test_the_release_is_refused_when_main_qt_is_out_of_date(monkeypatch):
    runtime = rel._load("build_runtime", ROOT / "ui" / "build_runtime.py")
    monkeypatch.setattr(rel, "_load", lambda name, path: type("Stale", (), {"build": staticmethod(lambda: "x")})
                        if name == "build_runtime" else runtime)
    with pytest.raises(rel.ReleaseError, match="main_qt.py is not in line"):
        rel.check_sources()
