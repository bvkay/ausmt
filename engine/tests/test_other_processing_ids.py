"""The id a published file the build dropped counts under, as a set's `stations` map is checked.

One rule for every published file, read or not: its station_ids value; else the id made from its
DATAID line (the first line anywhere in the file that reads DATAID = value with the value on that
line, space around "=" allowed, then the Phoenix unpack and the character rule); else its file
stem under the same character rule. The same reading gives FILES.csv its label_in_file.

Pins, each over a real build written to disk and read back:
  * an unreadable published file whose DATAID line has a space either side of "=" counts under
    that DATAID: a row mapped to it is left out and reported, the set is built from its other row,
    and verify passes once the drop is allow-listed; a row mapped to the file stem refuses the set;
  * an unreadable published file whose only DATAID line sits in >INFO counts under that DATAID;
  * an unreadable published file whose HEAD DATAID line is empty counts under its stem, never under
    the text of the line after it;
  * a published file the build reads and drops counts under its label with the character rule
    applied, so a label holding a space counts with "-" in its place: a convention-gate drop over a
    real build, and the no-coordinates drop row over the same file;
  * a set file whose DATAID line has a space either side of "=" carries that DATAID in FILES.csv.
"""
import csv
import io
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

pytest.importorskip("mt_metadata")

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent
sys.path.insert(0, str(ENGINE / "extract"))
sys.path.insert(0, str(HERE))

import _edi_catalog as cat  # noqa: E402
import _ediparse as ep  # noqa: E402
import _other_processing as op  # noqa: E402
import _otherproc_fixtures as fx  # noqa: E402

SLUG = "op-fixture"
SET_ID = "contractor-2018"
ZIP = f"bundles/{SLUG}-processing-{SET_ID}-edi.zip"
SET_KEY = f"{SLUG}/transfer_functions/other_processing/{SET_ID}/edi"
VERIFY = ENGINE / "scripts" / "verify.py"
NOT_SERVED = "the published station is not served in this build"
ROW = '"Vulcan_A1.edi": A2'
_json = fx.read_json


def _side(station: str) -> str:
    """The fixture side file with the row of the set file Vulcan_A1.edi mapped to `station`."""
    return fx.SIDE_YAML.format(set_id=SET_ID).replace(ROW, f'"Vulcan_A1.edi": {station}')


def _published(pkg: Path) -> Path:
    return pkg / "transfer_functions" / "edi" / "Vulcan_A2.edi"


def _head_only(pkg: Path, head_line: str, tail: str = "") -> None:
    """Cut the published Vulcan_A2.edi to its >HEAD block, so the engine reader refuses it, with its
    DATAID line replaced by `head_line` (dropped when empty) and `tail` written after the block."""
    path = _published(pkg)
    head = path.read_text(encoding="latin-1").split(">INFO", 1)[0]
    lines = []
    for line in head.split("\n"):
        if line.startswith("DATAID="):
            lines += [head_line] if head_line else []
            continue
        lines.append(line)
    path.write_text("\n".join(lines) + tail + ">END\n", encoding="latin-1")


def _per_period_rotation(pkg: Path, dataid: str) -> None:
    """Give the published Vulcan_A2.edi the DATAID `dataid` and a ZROT that differs at every period,
    which the rotation-frame convention gate refuses after the reader has read the file."""
    path = _published(pkg)
    text = path.read_text(encoding="latin-1").replace('DATAID="A2"', f'DATAID="{dataid}"')
    out, inside, k = [], False, 0
    for line in text.split("\n"):
        s = line.strip()
        if s.startswith(">"):
            words = s[1:].split()
            inside = bool(words) and words[0].upper() == "ZROT"
            out.append(line)
            continue
        if inside and s:
            toks = line.split()
            out.append("  " + "  ".join(f"{float(k + i):.6E}" for i in range(len(toks))))
            k += len(toks)
            continue
        out.append(line)
    path.write_text("\n".join(out), encoding="latin-1")


def _verify(out: Path, allow: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(VERIFY), "--data-dir", str(out),
                           "--allow-parse-failures", str(allow),
                           "--allow-stations-dropped", str(allow)],
                          capture_output=True, text=True)


def _allow(tmp_path: Path) -> Path:
    allow = tmp_path / "allow.txt"
    allow.write_text(f"{SLUG}/Vulcan_A2.edi\n", encoding="utf-8")
    return allow


def _set_row(out: Path) -> dict:
    (row,) = _json(out / "build_report.json")["surveys"][SLUG]["other_processing"]
    return row


def _assert_left_out(out: Path, station: str) -> None:
    row = _set_row(out)
    assert row["refused"] is None, row
    assert row["bundle"] == ZIP and row["stations"] == 1, row
    assert row["left_out"] == [{"file": f"{SET_KEY}/Vulcan_A1.edi", "station": station,
                                "reason": NOT_SERVED}]
    with zipfile.ZipFile(out / ZIP) as z:
        assert [n.rsplit("/", 1)[1] for n in z.namelist()] == ["README.txt", "FILES.csv", "A1.edi"]


def _assert_refused(out: Path, station: str) -> None:
    assert not (out / ZIP).exists()
    assert _json(out / "manifest.json")["other_processing"] == []
    row = _set_row(out)
    assert row["bundle"] is None
    assert row["refused"] == ("the stations map names 1 station(s) the survey does not publish: "
                              f"{station} (from Vulcan_A1.edi)"), row


def _build(tmp_path: Path, station: str, edit) -> Path:
    root, out = tmp_path / "s", tmp_path / "out"
    pkg = fx.make_package(root, side=_side(station))
    edit(pkg)
    fx.build(root, out)
    return out


def _spaced(pkg: Path) -> None:
    _head_only(pkg, 'DATAID = "A2"')


def test_an_unreadable_file_with_space_around_the_equals_counts_under_its_dataid(tmp_path):
    out = _build(tmp_path, "A2", _spaced)
    rep = _json(out / "build_report.json")["surveys"][SLUG]
    assert [d["file"] for d in rep["stations_dropped"]] == ["Vulcan_A2.edi"]
    _assert_left_out(out, "A2")
    (man_row,) = _json(out / "manifest.json")["other_processing"]
    assert man_row["stations"] == 1
    r = _verify(out, _allow(tmp_path))
    assert "other_processing: PASS" in r.stdout, r.stdout


def test_an_unreadable_file_with_space_around_the_equals_is_not_its_stem(tmp_path):
    out = _build(tmp_path, "Vulcan_A2", _spaced)
    _assert_refused(out, "Vulcan_A2")
    r = _verify(out, _allow(tmp_path))
    assert r.returncode == 1
    assert "other_processing: FAIL" in r.stdout, r.stdout


def test_an_unreadable_file_whose_dataid_sits_in_info_counts_under_it(tmp_path):
    out = _build(tmp_path, "A2",
                 lambda pkg: _head_only(pkg, "", tail='>INFO\nMAXINFO=1\nDATAID="A2"\n'))
    _assert_left_out(out, "A2")


@pytest.mark.parametrize("station, counted", [("Vulcan_A2", True), ("ACQBY-FIXTURE", False)])
def test_an_unreadable_file_with_an_empty_dataid_counts_under_its_stem(tmp_path, station, counted):
    out = _build(tmp_path, station,
                 lambda pkg: _head_only(pkg, "DATAID=\nACQBY=FIXTURE"))
    if counted:
        _assert_left_out(out, station)
    else:
        _assert_refused(out, station)


def test_a_read_file_dropped_by_a_gate_counts_under_its_label_made_safe(tmp_path):
    out = _build(tmp_path, "A-2", lambda pkg: _per_period_rotation(pkg, "A 2"))
    rep = _json(out / "build_report.json")["surveys"][SLUG]
    assert [(d["file"], d["station"]) for d in rep["stations_dropped"]] == [("Vulcan_A2.edi",
                                                                             "A 2")]
    _assert_left_out(out, "A-2")


def test_a_no_coordinates_drop_row_counts_under_the_label_made_safe(tmp_path):
    import build_portal as bp  # noqa: PLC0415
    path = tmp_path / "Vulcan_A2.edi"
    text = (fx.SAMPLE / "transfer_functions" / "edi" / "Vulcan_A2.edi").read_text(encoding="latin-1")
    path.write_text(text.replace('DATAID="A2"', 'DATAID="A 2"'), encoding="latin-1")
    report = {"stations_dropped": [{"station": "A 2", "file": path.name,
                                    "reason": "no coordinates/periods recovered by mt_metadata"}]}
    ids = bp._published_station_ids([], {}, report, [path])
    assert ids == {"A-2"}


def test_files_csv_carries_a_dataid_written_with_space_around_the_equals(tmp_path):
    root, out = tmp_path / "s", tmp_path / "out"
    pkg = fx.make_package(root)
    path = op.set_root(pkg) / SET_ID / "edi" / "Vulcan_A1.edi"
    text = path.read_text(encoding="latin-1")
    path.write_text(re.sub(r'(?m)^DATAID="2"', 'DATAID = "2"', text, count=1), encoding="latin-1")
    fx.build(root, out)
    with zipfile.ZipFile(out / ZIP) as z:
        rows = list(csv.DictReader(io.StringIO(
            z.read(f"{SLUG}-processing-{SET_ID}/FILES.csv").decode("utf-8"))))
    assert {r["station_id"]: r["label_in_file"] for r in rows} == {"A1": "1 ", "A2": "2"}


# One table for both gates: the surveys validator's tests hold the same rows against its own
# reading. The label is None where the build reads none and names the file by its stem.
DATAID_READINGS = [
    ('DATAID="A2"\n', "A2"),
    ('DATAID = "A2"\n', "A2"),
    ('dataid="A2"\n', "A2"),
    ('   DATAID="A2"\n', "A2"),
    ('DATAID="A2"\r\n', "A2"),
    ('DATAID\t=\t"A2"\n', "A2"),
    ('DATAID\xa0=\xa0"A2"\n', "A2"),
    ('DATAID\x0c="A2"\n', "A2"),
    ('DATAID="A2"\xa0\n', "A2"),
    ('DATAID\n="A2"\n', "A2"),
    ('DATAID\n\n=\n"A2"\n', "A2"),
    ('DATAID="A2"\nDATAID="B3"\n', "A2"),
    ('ACQBY="X"\n>INFO\nDATAID="A2"\n', "A2"),
    ('DATAID="A2 "\n', "A2 "),
    ('DATAID=A2\n', "A2"),
    ('DATAID=" "\n', " "),
    ('DATAID=\nACQBY="X"\n', 'ACQBY="X'),
    ('DATAID=\xa0\nACQBY="X"\n', 'ACQBY="X'),
    ('DATAID=""\n>INFO\nDATAID="B3"\n', None),
    ('DATAID=\n', None),
    ('DATAID="\n', None),
    ('ACQBY="X"\n', None),
    ('XDATAID="A2"\n', None),
    ('DATAID "A2"\n', None),
]


@pytest.mark.parametrize("text, label", DATAID_READINGS)
def test_a_dropped_file_is_named_by_the_reading_that_names_a_parsed_file(text, label):
    assert (cat.grab(ep._norm(text), "DATAID") or None) == label
    assert op.dataid_label(text) == label


def test_a_dropped_file_whose_dataid_breaks_over_two_lines_counts_as_the_parse_names_it(tmp_path):
    import build_portal as bp  # noqa: PLC0415
    path = tmp_path / "Vulcan_A2.edi"
    text = (fx.SAMPLE / "transfer_functions" / "edi" / "Vulcan_A2.edi").read_text(encoding="latin-1")
    assert 'DATAID="A2"\n' in text and ">INFO\n" in text
    path.write_text(text.replace('DATAID="A2"\n', 'DATAID\n="A 2"\n')
                    .replace(">INFO\n", '>INFO\nDATAID="B3"\n', 1), encoding="latin-1")
    report = {"stations_dropped": [{"station": "A 2", "file": path.name, "gate": "rotation-frame",
                                    "reason": "the frame differs at every period"}]}
    assert bp._published_station_ids([], {}, report, [path]) == {"A-2"}


def test_a_dropped_file_that_cannot_be_read_again_counts_under_its_drop_row(tmp_path):
    import build_portal as bp  # noqa: PLC0415
    report = {"stations_dropped": [{"station": "A 2", "file": "gone.edi",
                                    "reason": "the file could not be read"}]}
    try:
        ids = bp._published_station_ids([], {}, report, [tmp_path / "gone.edi"])
    except OSError as e:
        ids = e
    assert ids == {"A-2"}
