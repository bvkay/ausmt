"""Every MTH5 the build writes is in the HDF5 1.10 file format, and verify.py holds a build to it.

A build host's HDF5 library can be newer than its readers'. Asked for its newest format, HDF5 2
writes the transfer function array and every summary table with header messages HDF5 1.14 refuses,
so the file opens and lists its groups while its arrays cannot be read. The engine writes under an
explicit 1.10 bound, which every HDF5 from 1.10 on reads.

Pins:
  * the header scanner (extract/_h5compat) reports a table written in the newest format of an
    HDF5 2 library and passes the same table written under the 1.10 bound, and reports a file it
    cannot parse instead of passing it;
  * it reports an attribute or a committed datatype stored in the newer format in a file otherwise
    within the bound, reports a virtual dataset as one it cannot judge, and gives one line, not an
    exception, for an empty file and for a damaged object header;
  * the station MTH5 files and the survey MTH5 a build writes, and the file
    _mth5.build_mth5_from_edis writes, hold no dataset beyond HDF5 1.10;
  * verify.py passes that build, and fails it with its own line, naming the file, once one served
    MTH5 is replaced by a file beyond HDF5 1.10, or by an empty one, that the manifest describes
    correctly.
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


def _appended(path: Path, change) -> Path:
    """A table within the 1.10 bound, then changed by `change` under the newest format."""
    _table_file(path, _mth5.HDF5_LIBVER)
    with h5py.File(path, "a", libver="latest") as f:
        change(f)
    return path


def _judged(path: Path) -> list:
    """The scanner's findings, failing the test where it raises instead of reporting."""
    try:
        return _h5compat.beyond_hdf5_110(path)
    except Exception as e:  # noqa: BLE001
        pytest.fail(f"the scanner raised {type(e).__name__}: {e}")


def _virtual(f) -> None:
    layout = h5py.VirtualLayout(shape=TABLE.shape, dtype=TABLE.dtype)
    layout[:] = h5py.VirtualSource(f["group/table"])
    f.create_virtual_dataset("group/view", layout)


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


@needs_hdf5_2
@pytest.mark.parametrize("change, where", [
    (lambda f: f["group"].attrs.create("flag", True), "/group@flag"),
    (lambda f: f["group/table"].attrs.create("gain", 1 + 2j), "/group/table@gain"),
    (lambda f: f.attrs.create("flag", True), "/@flag"),
    (lambda f: [f["group"].attrs.create(f"k{i:02d}", i == 30 or i) for i in range(40)], "/group@k30"),
    (lambda f: f.__setitem__("kind", TABLE.dtype), "/kind"),
], ids=["group attribute", "dataset attribute", "root attribute", "one of forty attributes",
        "committed datatype"])
def test_the_scanner_reports_a_newer_datatype_outside_a_dataset(tmp_path, change, where):
    problems = _judged(_appended(tmp_path / "appended.h5", change))
    assert len(problems) == 1 and problems[0].startswith(f"{where}: datatype version"), problems


def test_the_scanner_passes_attributes_and_committed_datatypes_within_the_bound(tmp_path):
    with h5py.File(_table_file(tmp_path / "bound.h5", _mth5.HDF5_LIBVER), "a",
                   libver=_mth5.HDF5_LIBVER) as f:
        f["group"].attrs.create("flag", True)
        f["group/table"].attrs.create("gain", 1 + 2j)
        f["kind"] = TABLE.dtype
    assert _judged(tmp_path / "bound.h5") == []


def test_the_scanner_judges_an_object_whose_name_is_not_utf8(tmp_path):
    with h5py.File(_table_file(tmp_path / "named.h5", _mth5.HDF5_LIBVER), "a",
                   libver=_mth5.HDF5_LIBVER) as f:
        f.create_group(b"bad\xff").attrs.create("flag", True)
        f.create_dataset(b"also\xff", data=TABLE)
    assert _judged(tmp_path / "named.h5") == []


def test_the_scanner_does_not_judge_a_virtual_dataset(tmp_path):
    with h5py.File(_table_file(tmp_path / "virtual.h5", _mth5.HDF5_LIBVER), "a",
                   libver=_mth5.HDF5_LIBVER) as f:
        _virtual(f)
    problems = _judged(tmp_path / "virtual.h5")
    assert len(problems) == 1 and problems[0].startswith("/group/view:"), problems
    assert "cannot be judged" in problems[0]


def test_the_scanner_reports_a_damaged_file_in_one_line(tmp_path):
    (tmp_path / "empty.h5").write_bytes(b"")
    problems = _judged(tmp_path / "empty.h5")
    assert len(problems) == 1 and problems[0].startswith("cannot be judged"), problems
    damaged = _table_file(tmp_path / "damaged.h5", _mth5.HDF5_LIBVER)
    with h5py.File(damaged, "r") as f:
        header = h5py.h5o.get_info(f["group/table"].id).addr
    data = bytearray(damaged.read_bytes())
    assert data[header:header + 4] == b"OHDR"
    data[header + 4] = 9
    damaged.write_bytes(bytes(data))
    problems = _judged(damaged)
    assert len(problems) == 1 and problems[0].startswith("cannot be judged"), problems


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


@pytest.mark.parametrize("replace, finding", [
    pytest.param(lambda path: _table_file(path, "latest"), "datatype message version",
                 marks=needs_hdf5_2, id="beyond the bound"),
    pytest.param(lambda path: path.write_bytes(b""), "cannot be judged", id="empty"),
])
def test_verify_fails_a_build_holding_an_mth5_it_cannot_pass(built, tmp_path, replace, finding):
    bad = tmp_path / "bad"
    shutil.copytree(built, bad)
    url = sorted(u for u in _served_mth5(bad) if u.startswith("h5/"))[0]
    replace(bad / url)
    data = (bad / url).read_bytes()
    man = json.loads((bad / "manifest.json").read_text(encoding="utf-8"))
    for row in man["files"]:
        if row["url"] == url:
            row.update(size=len(data), sha256=hashlib.sha256(data).hexdigest())
    (bad / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    r = _verify(bad)
    assert r.returncode == 1
    lines = [ln for ln in r.stdout.splitlines() if "mth5 format:" in ln]
    assert len(lines) == 1, r.stdout[-600:] + r.stderr[-600:]
    assert "FAIL" in lines[0] and url in lines[0] and finding in lines[0], lines[0]
    assert "or cannot be judged" in lines[0], lines[0]
    assert "Traceback" not in r.stderr, r.stderr[-600:]
