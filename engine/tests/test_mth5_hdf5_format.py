"""Every MTH5 the build writes is in the HDF5 1.10 file format, and verify.py holds a build to it.

A build host's HDF5 library can be newer than its readers'. Asked for its newest format, HDF5 2
writes the transfer function array and every summary table with header messages HDF5 1.14 refuses,
so the file opens and lists its groups while its arrays cannot be read. The engine writes under an
explicit 1.10 bound, which every HDF5 from 1.10 on reads.

Pins:
  * the header scanner (extract/_h5compat) reports a table written in the newest format of an
    HDF5 2 library and passes the same table written under the 1.10 bound, and reports a file it
    cannot parse instead of passing it;
  * the station MTH5 files and the survey MTH5 a build writes, and the file
    _mth5.build_mth5_from_edis writes, hold no dataset beyond HDF5 1.10;
  * verify.py passes that build, and fails it, naming the file, once one served MTH5 is replaced by
    a file beyond HDF5 1.10 that the manifest describes correctly.
"""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("mt_metadata")
pytest.importorskip("mth5")
h5py = pytest.importorskip("h5py")
np = pytest.importorskip("numpy")

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SURVEYS = ROOT / "data"
VERIFY = ROOT / "scripts" / "verify.py"
sys.path.insert(0, str(ROOT / "extract"))

import _h5compat  # noqa: E402
import _mth5  # noqa: E402

# Only an HDF5 2 library can write the newer messages, so only there can a file beyond 1.10 be made.
WRITES_NEWER = h5py.version.hdf5_version_tuple >= (2, 0, 0)
needs_hdf5_2 = pytest.mark.skipif(not WRITES_NEWER, reason="this HDF5 cannot write beyond 1.10")
TABLE = np.zeros(3, dtype=[("station", "S30"), ("value", "<c16")])


def _table_file(path: Path, libver) -> Path:
    with h5py.File(path, "w", libver=libver) as f:
        f.create_dataset("group/table", data=TABLE)
    return path


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """One build of the sample survey with station and survey MTH5."""
    out = tmp_path_factory.mktemp("h5-format") / "data"
    r = subprocess.run([sys.executable, "-m", "extract.build_portal", "--surveys", str(SURVEYS),
                        "--out", str(out), "--bundle-edi", "--station-h5", "--survey-h5",
                        "--no-validate"], cwd=str(ROOT), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return out


def _served_mth5(out: Path) -> list:
    man = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    return [r["url"] for r in man["files"] + man["bundles"] if r["format"] == "mth5"]


def _verify(out: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(VERIFY), "--data-dir", str(out)],
                          capture_output=True, text=True)


@needs_hdf5_2
def test_the_scanner_reports_the_newest_format_and_passes_the_110_bound(tmp_path):
    newest = _h5compat.beyond_hdf5_110(_table_file(tmp_path / "newest.h5", "latest"))
    assert len(newest) == 1 and newest[0].startswith("/group/table: datatype message version"), newest
    assert _h5compat.beyond_hdf5_110(_table_file(tmp_path / "bound.h5", ("v110", "v110"))) == []
    assert _h5compat.beyond_hdf5_110(_table_file(tmp_path / "earliest.h5", ("earliest", "v110"))) == []


def test_the_scanner_reports_a_file_it_cannot_parse(tmp_path):
    (tmp_path / "not.h5").write_bytes(b"not an HDF5 file\n")
    (problem,) = _h5compat.beyond_hdf5_110(tmp_path / "not.h5")
    assert problem.startswith("cannot be judged")
    (problem,) = _h5compat.beyond_hdf5_110(tmp_path / "absent.h5")
    assert problem.startswith("cannot be judged")


def test_the_build_writes_every_mth5_in_the_hdf5_110_format(built):
    urls = _served_mth5(built)
    assert [u for u in urls if u.startswith("h5/")] and [u for u in urls if u.startswith("bundles/")]
    beyond = {u: _h5compat.beyond_hdf5_110(built / u) for u in urls}
    assert {u: p[:2] for u, p in beyond.items() if p} == {}


def test_build_mth5_from_edis_writes_the_hdf5_110_format(tmp_path):
    edis = sorted((SURVEYS / "sample-survey" / "transfer_functions" / "edi").glob("*.edi"))
    assert _mth5.build_mth5_from_edis(edis, tmp_path / "preview.h5") == len(edis)
    assert _h5compat.beyond_hdf5_110(tmp_path / "preview.h5") == []


def test_verify_passes_the_build_as_written(built):
    r = _verify(built)
    assert f"mth5 format: {len(_served_mth5(built))} file(s) -> PASS" in r.stdout, r.stdout


@needs_hdf5_2
def test_verify_fails_a_build_holding_an_mth5_beyond_hdf5_110(built, tmp_path):
    bad = tmp_path / "bad"
    shutil.copytree(built, bad)
    url = sorted(u for u in _served_mth5(bad) if u.startswith("h5/"))[0]
    _table_file(bad / url, "latest")
    data = (bad / url).read_bytes()
    man = json.loads((bad / "manifest.json").read_text(encoding="utf-8"))
    for row in man["files"]:
        if row["url"] == url:
            row.update(size=len(data), sha256=hashlib.sha256(data).hexdigest())
    (bad / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    r = _verify(bad)
    assert r.returncode == 1
    (line,) = [ln for ln in r.stdout.splitlines() if "mth5 format:" in ln]
    assert "FAIL" in line and url in line, line
