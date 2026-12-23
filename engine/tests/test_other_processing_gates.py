"""Sets of other processing at the two gates after the build: verify.py and the snapshot cut.

Pins, each over a real build written to disk and read back:
  * verify.py recomputes every other_processing row's size and sha256, checks that its zip holds
    exactly `n_stations` EDI members plus LICENSE.txt, README.txt and FILES.csv under the one
    top-level folder, and that its url is no files or bundles url;
  * a set a served survey declares with no manifest row FAILs verify, naming the set and the reason,
    whether the declaration is read from build_report.json or, with --surveys, from the package's
    own side file;
  * cut_release claims the rows like bundles rows: copied, re-hashed against the claim, and a
    claimed set absent from the build fails the cut.
"""
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

pytest.importorskip("mt_metadata")

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent
sys.path.insert(0, str(ENGINE / "extract"))
sys.path.insert(0, str(ENGINE))
sys.path.insert(0, str(HERE))

import _other_processing as op  # noqa: E402
import _otherproc_fixtures as fx  # noqa: E402

VERIFY = ENGINE / "scripts" / "verify.py"
SLUG = "op-fixture"
ZIP = f"bundles/{SLUG}-processing-contractor-2018-edi.zip"
_json = fx.read_json


@pytest.fixture(scope="module")
def pair(tmp_path_factory):
    """A build of the package with its set. The tuple keeps the build tests' fixture shape."""
    base = tmp_path_factory.mktemp("op-gates")
    fx.make_package(base / "with")
    fx.build(base / "with", base / "out-with")
    return None, base / "out-with", ""


@pytest.fixture(scope="module")
def refused(tmp_path_factory):
    base = tmp_path_factory.mktemp("op-gates-refused")
    pkg = fx.make_package(base / "s")
    (op.set_root(pkg) / "contractor-2018" / "edi" / "Vulcan_A1.edi").write_bytes(b"not an edi\n")
    fx.build(base / "s", base / "out")
    return base


def _verify(data_dir: Path, *extra) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(VERIFY), "--data-dir", str(data_dir), *extra],
                          capture_output=True, text=True)


def _line(r: subprocess.CompletedProcess) -> str:
    return "\n".join(ln for ln in r.stdout.splitlines() if "other_processing" in ln
                     or ln.startswith("      "))


def test_verify_passes_a_good_set_and_fails_a_tampered_one(pair, tmp_path):
    import shutil
    _plain, with_set, _log = pair
    r = _verify(with_set)
    assert "other_processing: PASS (1 set(s) published" in r.stdout, r.stdout
    bad = tmp_path / "tampered"
    shutil.copytree(with_set, bad)
    with zipfile.ZipFile(bad / ZIP, "a") as z:
        z.writestr(f"{SLUG}-processing-contractor-2018/extra.txt", b"x")
    man = _json(bad / "manifest.json")
    r = _verify(bad)
    assert "other_processing: FAIL" in r.stdout and "does not match its manifest" in r.stdout, _line(r)
    data = (bad / ZIP).read_bytes()
    man["other_processing"][0].update(size=len(data), sha256=hashlib.sha256(data).hexdigest())
    (bad / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    r = _verify(bad)
    assert "does not hold exactly 2 EDI member(s)" in r.stdout, _line(r)
    man["other_processing"][0]["url"] = man["bundles"][0]["url"]
    (bad / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    r = _verify(bad)
    assert "is also a files or bundles row" in r.stdout, _line(r)


def test_verify_fails_a_set_bundle_without_its_licence_file(pair, tmp_path):
    import shutil
    _plain, with_set, _log = pair
    bad = tmp_path / "unlicensed"
    shutil.copytree(with_set, bad)
    with zipfile.ZipFile(with_set / ZIP) as src, zipfile.ZipFile(bad / ZIP, "w") as dst:
        for info in src.infolist():
            if not info.filename.endswith("/LICENSE.txt"):
                dst.writestr(info, src.read(info))
    data = (bad / ZIP).read_bytes()
    man = _json(bad / "manifest.json")
    man["other_processing"][0].update(size=len(data), sha256=hashlib.sha256(data).hexdigest())
    (bad / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    r = _verify(bad)
    assert "other_processing: FAIL" in r.stdout and "LICENSE.txt" in r.stdout, _line(r)


def test_verify_fails_a_declared_set_with_no_row_naming_it_and_why(refused):
    r = _verify(refused / "out")
    assert r.returncode == 1
    assert ("op-fixture set contractor-2018 has no manifest row: the engine reader could not read "
            "1 file(s) of the set") in r.stdout, _line(r)


def test_a_map_value_naming_no_station_of_the_survey_refuses_the_set(tmp_path):
    side = fx.SIDE_YAML.format(set_id="contractor-2018").replace('"Vulcan_A2.edi": A1',
                                                                  '"Vulcan_A2.edi": ZZ9')
    fx.make_package(tmp_path / "s", side=side)
    out = tmp_path / "out"
    fx.build(tmp_path / "s", out)
    assert not (out / ZIP).exists()
    assert _json(out / "manifest.json")["other_processing"] == []
    rep = _json(out / "build_report.json")["surveys"][SLUG]
    (row,) = rep["other_processing"]
    reason = ("the stations map names 1 station(s) the survey does not publish: ZZ9 "
              "(from Vulcan_A2.edi)")
    assert row["bundle"] is None and row["left_out"] == [] and row["refused"] == reason
    assert f"other processing contractor-2018 NOT built: {reason}" in rep["warnings"]
    r = _verify(out)
    assert r.returncode == 1
    assert f"op-fixture set contractor-2018 has no manifest row: {reason}" in r.stdout, _line(r)


def test_verify_reads_the_side_file_itself_when_given_the_surveys_root(pair, tmp_path):
    import shutil
    _plain, with_set, _log = pair
    bad = tmp_path / "unreported"
    shutil.copytree(with_set, bad)
    man = _json(bad / "manifest.json")
    man["other_processing"] = []
    (bad / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    rep = _json(bad / "build_report.json")
    rep["surveys"][SLUG].pop("other_processing")
    (bad / "build_report.json").write_text(json.dumps(rep), encoding="utf-8")
    assert "other_processing: PASS" in _verify(bad).stdout
    r = _verify(bad, "--surveys", str(with_set.parent / "with"))
    assert ("op-fixture set contractor-2018 has no manifest row: the build recorded no row for "
            "it") in r.stdout, _line(r)


def test_a_snapshot_claims_the_set_rows(pair, tmp_path):
    import os
    import shutil
    from extract import cut_release as cr
    _plain, with_set, _log = pair
    data_root = tmp_path / "site-data"
    build = data_root / "builds" / "20260101T000000Z"
    shutil.copytree(with_set, build)
    os.symlink(build.relative_to(data_root), data_root / "current")
    claims = cr.bundle_claims(_json(build / "manifest.json"))
    assert ZIP in claims
    assert cr.cut(data_root, "2099-Q1", now="2099-01-01T00:00:00Z") == 0
    rel = data_root / "releases" / "2099-Q1"
    assert (rel / ZIP).read_bytes() == (with_set / ZIP).read_bytes()
    assert ZIP in {f["path"] for f in _json(rel / "release.json")["files"]}
    man = _json(build / "manifest.json")
    man["other_processing"][0]["sha256"] = "0" * 64
    (build / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    with pytest.raises(cr.CutError, match="processing-contractor-2018-edi.zip: manifest claims"):
        cr.cut(data_root, "2099-Q2", now="2099-01-01T00:00:00Z")
    (build / ZIP).unlink()
    man["other_processing"][0]["sha256"] = claims[ZIP]
    (build / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    with pytest.raises(cr.CutError, match="absent from the build"):
        cr.cut(data_root, "2099-Q3", now="2099-01-01T00:00:00Z")
