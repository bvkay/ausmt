"""Shared fixtures for the other-processing tests: a small served survey package built from the two
sample EDIs, and a set of other processing whose files are synthetic edits of those EDIs.

The set deliberately crosses the file names: the set file named like the published A2 file belongs
to A1 and the other way round, so any code that joins a set file to a station by file name, or that
picks up a set file as a published one, produces a visibly different output.
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ENGINE = Path(__file__).resolve().parent.parent
SAMPLE = ENGINE / "data" / "sample-survey"
SAMPLE_EDIS = sorted((SAMPLE / "transfer_functions" / "edi").glob("*.edi"))
EMPTY = "1.000000e+032"

SURVEY_YAML = """schema_version: "0.1"
slug: {slug}
name: "Other Processing Fixture"
country: Australia
organisation: "AusMT CI"
abstract: "Two sample EDIs used to exercise sets of other processing."
license: "{licence}"
data_type: BBMT
access: {access}
identifiers: {{ survey_pid: null, dataset_doi: null }}
"""

SIDE_YAML = """other_processing:
  - id: {set_id}
    label: Contractor processing, fixture
    processed_by: Example Contractor
    attribution: >-
      Named by the folder in the custodian's release. The files name no processor.
    files_written: "2018-03"
    software: not stated
    source:
      record: EXAMPLE record 1
      item: example download item
      folder: Example-Final_EDI_Files
    note: >-
      A synthetic set: the impedance is the published one, with points marked removed.
    formats: [edi]
    stations:
      "Vulcan_A2.edi": A1
      "Vulcan_A1.edi": A2
"""


def edit_block(text: str, block: str, count: int, value: str) -> str:
    """Replace the first `count` numbers of data block `block` with `value`."""
    lines = text.split("\n")
    out, inside, left = [], False, count
    for line in lines:
        s = line.strip()
        if s.startswith(">"):
            words = s[1:].split()
            inside = bool(words) and words[0].upper() == block
            out.append(line)
            continue
        if inside and left > 0 and s:
            toks = line.split()
            for i in range(min(left, len(toks))):
                toks[i] = value
            left -= min(left, len(toks))
            out.append("   " + "   ".join(toks))
            continue
        out.append(line)
    return "\n".join(out)


def set_edi(src: Path, *, dataid: str, zrot: str | None = "7.000000E+00", removed_xy: int = 3,
            removed_yx: int = 2, declare_empty: bool = True) -> bytes:
    """A synthetic set file: `src` with its DATAID replaced, its ZROT set to one constant, and the
    first periods of the XY resistivity and the YX phase marked with the file's EMPTY value."""
    text = src.read_text(encoding="latin-1")
    text = re.sub(r'(?m)^DATAID="[^"]*"', f'DATAID="{dataid}"', text, count=1)
    if zrot is not None:
        text = edit_block(text, "ZROT", 10_000, zrot)
    text = edit_block(text, "RHOXY", removed_xy, EMPTY)
    text = edit_block(text, "PHSYX", removed_yx, EMPTY)
    if not declare_empty:
        text = re.sub(r"(?m)^EMPTY=.*\n", "", text, count=1)
    return text.encode("latin-1")


def make_package(root: Path, *, slug: str = "op-fixture", with_set: bool = True,
                 set_id: str = "contractor-2018", licence: str = "CC-BY-4.0",
                 access: str = "{ level: open }", side: str | None = None,
                 run_sheet: bool = True) -> Path:
    """One survey package under `root` (the --surveys root). Returns the package directory."""
    pkg = root / slug
    edi = pkg / "transfer_functions" / "edi"
    edi.mkdir(parents=True)
    for p in SAMPLE_EDIS:
        shutil.copyfile(p, edi / p.name)
    (pkg / "survey.yaml").write_text(SURVEY_YAML.format(slug=slug, licence=licence, access=access),
                                     encoding="utf-8")
    shutil.copyfile(SAMPLE / "run-ids.yaml", pkg / "run-ids.yaml")
    if run_sheet:
        (pkg / "run-metadata.csv").write_text(
            "station_id,start,end\n"
            "A1,2018-01-02T03:04:05Z,2018-01-04T05:06:07Z\n", encoding="utf-8")
    if with_set:
        add_set(pkg, set_id=set_id, side=side)
    return pkg


def add_set(pkg: Path, *, set_id: str = "contractor-2018", side: str | None = None) -> Path:
    """The set folder and side file for `pkg`. Returns the set's edi/ folder."""
    a1, a2 = (p for p in SAMPLE_EDIS if p.name == "Vulcan_A1.edi"), \
        (p for p in SAMPLE_EDIS if p.name == "Vulcan_A2.edi")
    a1, a2 = next(a1), next(a2)
    sdir = pkg / "transfer_functions" / "other_processing" / set_id / "edi"
    sdir.mkdir(parents=True)
    (sdir / "Vulcan_A2.edi").write_bytes(set_edi(a1, dataid="1 "))
    (sdir / "Vulcan_A1.edi").write_bytes(set_edi(a2, dataid="2", removed_xy=0, removed_yx=4))
    (pkg / "other-processing.yaml").write_text(side or SIDE_YAML.format(set_id=set_id),
                                               encoding="utf-8")
    return sdir


def build(root: Path, out: Path, *extra) -> subprocess.CompletedProcess:
    """One corpus build of the packages under `root` into `out`, with served EDIs, products and
    pages. Asserts the build exited 0."""
    r = subprocess.run([sys.executable, "-m", "extract.build_portal", "--surveys", str(root),
                        "--out", str(out), "--bundle-edi", "--no-validate",
                        "--products", str(out / "products"), "--sitemap-base", "https://example.org",
                        *extra], cwd=str(ENGINE), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r


def read_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))
