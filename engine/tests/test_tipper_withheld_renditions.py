"""A tipper the build withholds is withheld from every rendition AusMT derives.

A survey or a station declared without a vertical coil has its tipper masked in the catalogue and
the curves. The served EMTF XML and both MTH5 tiers are rebuilt by re-reading the source file, so
they carry no tipper only if the emitters withhold it too. The custodian's EDI is served byte for
byte, tipper block and all: it is their file.

Pins, each over a real build with every derived rendition switched on:
  * with no declaration, the XML and both MTH5 tiers carry the file's tipper (the control);
  * a survey declared without a vertical coil serves an XML and MTH5 files with the impedance the
    file holds and no tipper, name no vertical magnetometer in them, and says so in the station
    record and the build report, while the served EDI is the source file's bytes;
  * a station_channels declaration strips the named station and leaves its neighbour's tipper;
  * a station declared without a vertical coil whose file names a vertical channel and holds no
    tipper names no vertical magnetometer in its XML or MTH5 either, under both declarations, and
    no build warning says a tipper was masked for it;
  * a tipper-only station declared without a vertical coil has nothing left to derive and gets no
    XML and no MTH5;
  * a warm build over a cache strips exactly as the cold build did;
  * _mtm.withhold_tipper leaves the impedance and its error untouched, and removes the vertical
    channel only when asked to.
"""
import json
import re
import shutil
import sys
from pathlib import Path

import pytest

pytest.importorskip("mt_metadata")
pytest.importorskip("mth5")
np = pytest.importorskip("numpy")

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "extract"))
sys.path.insert(0, str(REPO))
import _mtm as mtm          # noqa: E402
import build_portal         # noqa: E402
import cache as cache_mod   # noqa: E402

# Minted fixtures that carry both an impedance and a tipper, and one that carries a tipper alone.
ZT = HERE / "fixtures" / "epikit" / "roxby-info-remote-h1.edi"                # DATAID 603
ZT_OTHER = HERE / "fixtures" / "create-time" / "info-over-filedate.edi"      # DATAID INFODATE1
T_ONLY = HERE / "fixtures" / "impedance" / "tipper-only-no-impedance.edi"    # DATAID TIPONLY1
FLAT = HERE / "real_dialects" / "phoenix_empower_A01.edi"                    # holds covariances
BARE = HERE / "fixtures" / "epikit" / "roxby-info-single.edi"                # DATAID 119, no tipper
NO_COIL = "[Ex, Ey, Bx, By]"
RENDITIONS = ("--bundle-edi", "--survey-h5", "--station-h5")
NOTE = mtm.TIPPER_NOT_RECORDED

SURVEY_YAML = ("schema_version: \"0.1\"\nname: {name}\nslug: {slug}\ncountry: Australia\n"
               "organisation: Test Org\naccess: open\nlicense: CC-BY-4.0\n"
               "abstract: Tipper rendition fixture survey.\n{declaration}")


def _survey(tmp_path, slug, sources, declaration=""):
    pkg = tmp_path / "surveys" / slug
    edir = pkg / "transfer_functions" / "edi"
    edir.mkdir(parents=True)
    (pkg / "survey.yaml").write_text(
        SURVEY_YAML.format(name=f"Fixture {slug}", slug=slug, declaration=declaration),
        encoding="utf-8")
    for source in sources:
        shutil.copy(source, edir / source.name)
    return pkg


def _build(tmp_path, *extra, out="out"):
    out = tmp_path / out
    rc = build_portal.main(["--surveys", str(tmp_path / "surveys"), "--out", str(out),
                            "--no-validate", "--products", str(out / "products"), *RENDITIONS,
                            *extra])
    assert rc == 0
    return out


def _source_impedance(source: Path):
    return np.asarray(mtm.read(source).impedance.data)


def _xml(out: Path, slug: str, station: str):
    """(the XML text, the TF read back from it) for one served station."""
    from mt_metadata.transfer_functions.core import TF  # noqa: PLC0415
    path = out / "xml" / slug / f"{station}.xml"
    assert path.is_file(), sorted(p.name for p in (out / "xml").rglob("*.xml"))
    tf = TF()
    tf.read(str(path))
    return path.read_text(encoding="utf-8"), tf


def _mth5(path: Path, station: str):
    """One station of an MTH5 file, as read back.

    Returns (tf_summary row, the TF, every group path, the station's channels_recorded)."""
    import h5py  # noqa: PLC0415
    from mth5.mth5 import MTH5  # noqa: PLC0415
    assert path.is_file(), path
    m = MTH5()
    m.open_mth5(str(path), mode="r")
    try:
        frame = m.tf_summary.to_dataframe()
        (row,) = [r for _i, r in frame.iterrows() if r["station"] == station]
        tf = m.get_transfer_function(row["station"], row["tf_id"], survey=row["survey"])
    finally:
        m.close_mth5()
    groups, recorded = [], []
    with h5py.File(path, "r") as f:
        f.visit(groups.append)
        for name in groups:
            if name.endswith(f"/Stations/{station}"):
                raw = f[name].attrs.get("channels_recorded")
                recorded = json.loads(raw.decode() if isinstance(raw, bytes) else str(raw))
    return row, tf, groups, recorded


def _carries_tipper_blocks(text: str) -> bool:
    """True for a tipper, tipper variance or covariance block, or any Hz output."""
    return bool(re.search(r'<T[.\s>]|output="Hz"', text))


def _names_vertical_channel(text: str) -> bool:
    return _carries_tipper_blocks(text) or bool(re.search(r"<Name>hz</Name>", text, re.I))


def _station_doc(out: Path, slug: str, station: str) -> dict:
    return json.loads((out / "products" / slug / station / "station.json")
                      .read_text(encoding="utf-8"))


def _assert_stripped(out: Path, slug: str, station: str, source: Path):
    """Every derived rendition of `station` holds the source impedance and no tipper."""
    want = _source_impedance(source)
    text, tf = _xml(out, slug, station)
    assert not tf.has_tipper(), "the EMTF XML carries a tipper"
    assert not _names_vertical_channel(text), "the EMTF XML names a vertical magnetic channel"
    assert np.allclose(np.asarray(tf.impedance.data), want, rtol=1e-3), "the XML impedance moved"
    for path in (out / "h5" / slug / f"{station}.h5", out / "bundles" / f"{slug}-tf.h5"):
        row, tf5, groups, recorded = _mth5(path, station)
        assert not bool(row["has_tipper"]) and not tf5.has_tipper(), f"{path.name} carries a tipper"
        assert bool(row["has_impedance"]), path.name
        assert np.allclose(np.asarray(tf5.impedance.data), want), f"{path.name}: impedance moved"
        assert not [g for g in groups if f"/Stations/{station}/" in g
                    and g.rsplit("/", 1)[-1] == "hz"], f"{path.name}: hz group"
        assert "hz" not in recorded, f"{path.name}: station channels_recorded {recorded}"


def _assert_carries_tipper(out: Path, slug: str, station: str):
    text, tf = _xml(out, slug, station)
    assert tf.has_tipper() and _names_vertical_channel(text)
    for path in (out / "h5" / slug / f"{station}.h5", out / "bundles" / f"{slug}-tf.h5"):
        row, tf5, _groups, _recorded = _mth5(path, station)
        assert bool(row["has_tipper"]) and tf5.has_tipper(), path.name


def test_an_undeclared_survey_keeps_its_tipper_in_every_rendition(tmp_path):
    _survey(tmp_path, "undeclared", [ZT])
    out = _build(tmp_path)
    _assert_carries_tipper(out, "undeclared", "603")
    notes = _station_doc(out, "undeclared", "603").get("canonical_conditioning") or []
    assert not any(NOTE in n for n in notes), notes


def test_a_survey_declared_without_a_vertical_coil_serves_no_tipper_in_xml_or_mth5(tmp_path):
    _survey(tmp_path, "nocoil", [ZT], declaration=f"channels_recorded: {NO_COIL}\n")
    out = _build(tmp_path)
    cat = json.loads((out / "catalogue.json").read_text(encoding="utf-8"))
    assert len(cat) == 1
    _assert_stripped(out, "nocoil", "603", ZT)
    served = out / "edi" / "nocoil" / ZT.name
    assert served.read_bytes() == ZT.read_bytes(), "the custodian's EDI was changed"
    assert b">TX" in served.read_bytes().upper(), "the fixture no longer carries a tipper block"
    notes = _station_doc(out, "nocoil", "603").get("canonical_conditioning") or []
    assert any(NOTE in n and "vertical" in n for n in notes), notes
    report = json.loads((out / "build_report.json").read_text(encoding="utf-8"))
    warnings = report["surveys"]["nocoil"]["warnings"]
    assert any("tipper masked survey-wide" in w and "EMTF XML and MTH5" in w for w in warnings), warnings


def test_a_declared_station_whose_file_carries_covariances_keeps_no_tipper_block(tmp_path):
    """The writer emits tipper covariance blocks from the covariance estimates alone."""
    assert "T.RESIDCOV" in _undeclared_xml(tmp_path), "the fixture no longer carries covariances"
    _survey(tmp_path, "nocoil-cov", [FLAT], declaration=f"channels_recorded: {NO_COIL}\n")
    out = _build(tmp_path)
    _assert_stripped(out, "nocoil-cov", "A01", FLAT)


def test_normalize_refuses_a_station_left_with_nothing_once_its_tipper_is_withheld(tmp_path):
    from ausmt_science.ingest.normalize import normalize  # noqa: PLC0415
    with pytest.raises(RuntimeError, match="nothing"):
        normalize(T_ONLY, tmp_path / "bare", survey_id="bare", station_id="TIPONLY1",
                  tipper_withheld=mtm.TIPPER_NOT_RECORDED)
    assert not list((tmp_path / "bare").glob("*")), "a refused station left a file behind"


def _undeclared_xml(tmp_path) -> str:
    """The XML mt_metadata writes for the covariance fixture with nothing withheld."""
    from ausmt_science.ingest.normalize import normalize  # noqa: PLC0415
    res = normalize(FLAT, tmp_path / "plain", survey_id="plain", station_id="A01")
    return res.canonical_xml.read_text(encoding="utf-8")


@pytest.mark.parametrize("declaration", [
    f"channels_recorded: {NO_COIL}\n", f'station_channels:\n  "119": {NO_COIL}\n',
], ids=["survey", "station"])
def test_a_declared_station_whose_file_holds_no_tipper_names_no_vertical_channel(
        tmp_path, declaration):
    """The file names an HZ channel in its header and carries no tipper block."""
    source = BARE.read_bytes().upper()
    assert b"CHTYPE=HZ" in source and b">TX" not in source, "the fixture changed"
    _survey(tmp_path, "bare", [BARE])
    _survey(tmp_path, "nocoil-bare", [BARE], declaration=declaration)
    out = _build(tmp_path)
    control, _tf = _xml(out, "bare", "119")
    assert _names_vertical_channel(control), "undeclared, the XML no longer names the channel"
    _assert_stripped(out, "nocoil-bare", "119", BARE)
    notes = _station_doc(out, "nocoil-bare", "119").get("canonical_conditioning") or []
    assert mtm.TIPPER_NOT_RECORDED in notes, notes
    assert mtm.TIPPER_NOT_RECORDED not in (
        _station_doc(out, "bare", "119").get("canonical_conditioning") or [])
    report = json.loads((out / "build_report.json").read_text(encoding="utf-8"))
    warnings = report["surveys"]["nocoil-bare"]["warnings"]
    assert not any("tipper masked" in w for w in warnings), warnings


def test_a_station_declaration_strips_that_station_and_not_its_neighbour(tmp_path):
    _survey(tmp_path, "mixed", [ZT, ZT_OTHER],
            declaration=f'station_channels:\n  "603": {NO_COIL}\n')
    out = _build(tmp_path)
    _assert_stripped(out, "mixed", "603", ZT)
    _assert_carries_tipper(out, "mixed", "INFODATE1")
    report = json.loads((out / "build_report.json").read_text(encoding="utf-8"))
    warnings = report["surveys"]["mixed"]["warnings"]
    assert any("station_channels" in w and "603" in w and "EMTF XML and MTH5" in w
               for w in warnings), warnings


def test_a_tipper_only_station_declared_without_a_vertical_coil_gets_no_rendition(tmp_path):
    _survey(tmp_path, "nothing-left", [T_ONLY], declaration="channels_recorded: [Bx, By]\n")
    out = _build(tmp_path)
    assert not sorted((out / "xml").rglob("*.xml")), "an EMTF XML with nothing to serve shipped"
    assert not sorted(out.rglob("*.h5")), "an MTH5 with nothing to serve shipped"
    served = out / "edi" / "nothing-left" / T_ONLY.name
    assert served.read_bytes() == T_ONLY.read_bytes()


def test_a_warm_cache_build_strips_exactly_as_the_cold_build(tmp_path, capfd, monkeypatch):
    monkeypatch.setattr(cache_mod, "_dirty_checkout", lambda cwd: False)
    monkeypatch.setattr(build_portal, "_git_commit_at",
                        lambda cwd: "testpin" if Path(cwd) == build_portal.HERE else None)
    monkeypatch.delenv("AUSMT_ENGINE_COMMIT", raising=False)
    monkeypatch.delenv("AUSMT_CACHE_MAX_MB", raising=False)
    _survey(tmp_path, "nocoil", [ZT], declaration=f"channels_recorded: {NO_COIL}\n")
    cache = tmp_path / "cache"
    logs = {}
    for name in ("cold", "warm"):
        _build(tmp_path, "--incremental", "--cache-dir", str(cache), "--cache-mode", "rw", out=name)
        captured = capfd.readouterr()
        logs[name] = captured.out + captured.err
    assert "C18 cache [rw]: hits=" in logs["warm"] and "hits=0" not in logs["warm"], \
        "the warm build hit nothing, so it proves nothing about a cached rendition"
    for name in ("cold", "warm"):
        _assert_stripped(tmp_path / name, "nocoil", "603", ZT)
    assert ((tmp_path / "cold" / "xml" / "nocoil" / "603.xml").read_bytes()
            == (tmp_path / "warm" / "xml" / "nocoil" / "603.xml").read_bytes())


@pytest.mark.parametrize("reason, keeps_channel", [(mtm.TIPPER_NOT_RECORDED, False)])
def test_withholding_leaves_the_impedance_and_removes_the_channel_only_when_not_recorded(
        reason, keeps_channel):
    tf = mtm.read(ZT)
    before, before_error = np.array(tf.impedance.data), np.array(tf.impedance_error.data)
    assert tf.has_tipper() and "hz" in tf.station_metadata.channels_recorded
    mtm.withhold_tipper(tf, reason)
    assert not tf.has_tipper() and tf.has_impedance()
    assert np.array_equal(before, np.array(tf.impedance.data))
    assert np.array_equal(before_error, np.array(tf.impedance_error.data))
    recorded = tf.station_metadata.channels_recorded
    runs = [c.component for r in tf.station_metadata.runs for c in r.channels]
    assert ("hz" in recorded) is keeps_channel and ("hz" in runs) is keeps_channel
    assert {"ex", "ey", "hx", "hy"} <= set(recorded)
