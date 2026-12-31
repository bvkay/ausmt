"""Usage-analytics aggregator pins.

These prove the load-bearing aggregator behaviours against INDEPENDENT OBSERVABLES (the emitted
stats.json bytes, the attribution over an ENGINE-TRUTH manifest, the bisect result over a fixture
CSV), Invariant-10 style. Each pin states its failure criterion; the leak + attribution pins carry an
explicit NEGATIVE CONTROL so the test can actually fail (a sweep that cannot catch a planted leak is
vacuous). Pure stdlib python + committed fixtures — runs EVERYWHERE (no caddy, no engine stack, no
network), so it never trips the CI skip tripwire.
"""
from __future__ import annotations

import datetime as dt
import gzip
import importlib.util
import json
import os
import re
import stat
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
_SCRIPT = _REPO / "deploy" / "scripts" / "aggregate_stats.py"
_FIXTURES = Path(__file__).resolve().parent / "fixtures"
_MANIFEST = _FIXTURES / "manifest.engine-truth.json"
_DBIP = _FIXTURES / "dbip-country-lite.sample.csv"

# PROVENANCE of manifest.engine-truth.json, recorded because it is SHARED test data that several pins
# join against and it had silently drifted from the engine before the tier-1 workflow regenerated it.
# It is the real build's own manifest, never hand-typed rows:
#
#   cd engine && python -m extract.build_portal --surveys data --out <tmp> \
#       --bundle-edi --no-validate --survey-h5 --station-h5
#
# then <tmp>/manifest.json TRIMMED to the four keys the aggregator joins on (base_url, files, bundles,
# generated_count); the engine also writes mt_metadata_version / mth5_version, which this file drops
# because nothing here reads them. Regeneration is NOT byte-stable and that is expected rather than a
# fault: HDF5 embeds a creation timestamp, the EMTF-XML embeds a generation stamp, and the xml zip
# carries both, so those rows' sha256 (and the zip's size, by a byte or two of DEFLATE) move on every
# run. The EDI rows and the EDI zip ARE stable, being verbatim copies of the vendored sample.
#
# What is NOT expected, and is what drift looks like: a field appearing or changing value across a
# regeneration. Regenerating for tier 1 flipped `custodian` (null -> "AusMT CI") and `canon_license`
# (null -> "CC-BY-4.0") on all seven pre-existing rows, which are manifest fields this fixture
# had never carried. If a regeneration moves anything other than the h5/xml/xml-zip digests, the
# fixture was stale and the diff is a real engine change to read, not noise to accept.

# IP-like tokens the leak sweep hunts (leak pin): any IPv4 dotted-quad, or an IPv6 token -
# one carrying a `::` (every masked /48 compresses to one) OR >=4 hextet groups (>=3 internal colons).
# That discriminates a real address from a `HH:MM:SS` timestamp (2 colons, no `::`), so the sweep flags
# a leaked address but not the file's own generated_at — a precise, non-vacuous hunt.
_IPV4_RE = re.compile(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b")
_IPV6_RE = re.compile(r"[0-9a-fA-F]{1,4}::[0-9a-fA-F:]*|::[0-9a-fA-F]{1,4}|"
                      r"(?:[0-9a-fA-F]{1,4}:){3,}[0-9a-fA-F]{1,4}")
# A UA fingerprint the leak sweep hunts (the exact strings the synthetic lines carry).
_UA_MARKERS = ("Mozilla", "Chrome", "Safari", "AppleWebKit", "Googlebot", "curl/", "python-requests",
               "ausmt-ops")


def _load_agg():
    spec = importlib.util.spec_from_file_location("aggregate_stats", _SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


AGG = _load_agg()
_RUN = dt.datetime(2026, 7, 12, 3, 30, 0, tzinfo=dt.timezone.utc)   # a fixed run instant for the pins


def _line(uri, addr, *, status=200, size=1000, ua="Mozilla/5.0 (X11) AppleWebKit/537",
          date="2026-07-10", method="GET"):
    """One synthetic Caddy JSON access-log line for `uri` from masked address `addr` on `date` (a
    complete day relative to _RUN). `ts` is a float epoch, exactly as Caddy's default JSON encoder."""
    epoch = dt.datetime.strptime(date + "T05:00:00Z", "%Y-%m-%dT%H:%M:%SZ").replace(
        tzinfo=dt.timezone.utc).timestamp()
    return json.dumps({
        "ts": epoch, "status": status, "size": size,
        "request": {"method": method, "uri": uri, "client_ip": addr, "remote_ip": addr,
                    "headers": {"User-Agent": [ua], "Cookie": ["sess=SECRET"]}},
    })


def _sweep_ip_or_ua(text: str) -> list[str]:
    """Every IP-like or UA-like token in `text` (whitespace between JSON tokens excluded). Country
    codes / dates / url paths must produce NONE."""
    hits = _IPV4_RE.findall(text) + _IPV6_RE.findall(text)
    hits += [m for m in _UA_MARKERS if m in text]
    return hits


# --------------------------------------------------------------------------------------------------
# Leak pin: stats.json carries NO address (masked or not) and NO UA string.
# --------------------------------------------------------------------------------------------------
def test_leak_pin_stats_has_no_ip_or_ua_and_sweep_can_fail():
    """LEAK PIN. The emitted stats.json must contain no IPv4/IPv6 token and no user-agent string —
    only aggregates leave the pipeline. FAILS IF a masked address or a UA fingerprint
    survives into stats.json. NEGATIVE CONTROL (red-proven): the SAME sweep, run over a dict that DID
    store the address + UA, MUST report hits — a sweep that cannot fail would be vacuous."""
    manifest = json.loads(_MANIFEST.read_text(encoding="utf-8"))
    rmap = AGG.build_reverse_map(manifest)
    geoip = AGG.GeoIP.load(_DBIP)
    lines = [
        _line("/data/edi/sample-survey/Vulcan_A1.edi", "203.0.113.5"),
        _line("/data/xml/sample-survey/A1.xml", "1.2.3.0"),
        _line("/data/bundles/sample-survey-tf.h5", "198.51.100.0"),
        _line("/data/catalogue.json", "2001:db8:1234::"),
        _line("/data/edi/UNKNOWN/x.edi", "8.8.8.0"),
    ]
    stats = AGG.aggregate(None, lines, rmap, geoip, _RUN)
    emitted = json.dumps(stats, indent=1)
    hits = _sweep_ip_or_ua(emitted)
    assert hits == [], f"stats.json leaked address/UA tokens: {hits}\n{emitted}"

    # NEGATIVE CONTROL: a would-be-buggy aggregator that stored the raw addresses (v4 AND masked v6) +
    # UA. The sweep MUST catch each, proving this test is non-vacuous AND that both IP branches bite.
    assert _IPV4_RE.findall("stored 203.0.113.5 here"), "the IPv4 branch must catch a dotted quad"
    assert _IPV6_RE.findall("stored 2001:db8:1234:: here"), "the IPv6 branch must catch a masked /48"
    leaky = dict(stats)
    leaky["_debug"] = {"v4": "203.0.113.5", "v6": "2001:db8:1234::",
                       "ua": "Mozilla/5.0 (X11) AppleWebKit/537"}
    assert _sweep_ip_or_ua(json.dumps(leaky)), "the leak sweep failed to catch a planted address/UA"
    # And the sweep must NOT false-positive on the file's own ISO timestamp (a HH:MM:SS is not an IP).
    assert _sweep_ip_or_ua('"generated_at": "2026-07-12T03:30:00Z"') == []


# --------------------------------------------------------------------------------------------------
# Attribution pin: engine-truth manifest -> right survey/station/format; unknown ->
# unattributed, never dropped.
# --------------------------------------------------------------------------------------------------
def test_attribution_pin_over_engine_truth_manifest():
    """ATTRIBUTION PIN. Over a REAL engine-built manifest.json (committed fixture) + synthetic log
    lines for its real URLs, each download attributes to the correct survey/station/format; an unknown
    /data/edi path lands in `unattributed` and is NEVER dropped. FAILS IF a known URL misattributes, an
    unknown path is silently dropped (download count and unattributed disagree), or the by_dataset row
    carries the wrong station/format."""
    manifest = json.loads(_MANIFEST.read_text(encoding="utf-8"))
    rmap = AGG.build_reverse_map(manifest)
    assert rmap, "the engine-truth manifest must yield a non-empty reverse map"
    geoip = AGG.GeoIP.load(_DBIP)
    lines = [
        _line("/data/edi/sample-survey/Vulcan_A1.edi", "203.0.113.5"),   # station A1 edi
        _line("/data/edi/sample-survey/Vulcan_A1.edi", "203.0.113.6"),   # station A1 edi (2nd)
        _line("/data/xml/sample-survey/A2.xml", "1.2.3.0"),               # station A2 emtfxml
        _line("/data/bundles/sample-survey-tf.h5", "198.51.100.0"),       # survey mth5 bundle
        _line("/data/edi/mystery-survey/ghost.edi", "8.8.8.0"),           # UNKNOWN -> unattributed
        _line("/data/catalogue.json?_=1", "203.0.113.5"),                 # visit (query stripped)
    ]
    stats = AGG.aggregate(None, lines, rmap, geoip, _RUN)
    t = stats["totals"]
    assert t["downloads"] == 5, t
    assert t["visits"] == 1, t
    assert t["unattributed"] == 1, "the unknown /data/edi path must land in unattributed, not vanish"
    # download count == attributed rows + unattributed (nothing dropped silently)
    attributed = sum(d["downloads"] for d in stats["downloads"]["by_dataset"].values())
    assert attributed + t["unattributed"] == t["downloads"], (attributed, t)

    ds = stats["downloads"]["by_dataset"]
    a1 = ds["edi/sample-survey/Vulcan_A1.edi"]
    assert a1["survey"] == "CI Sample Survey" and a1["station"] == "A1" and a1["format"] == "edi"
    assert a1["downloads"] == 2
    a2 = ds["xml/sample-survey/A2.xml"]
    assert a2["station"] == "A2" and a2["format"] == "emtfxml"
    bundle = ds["bundles/sample-survey-tf.h5"]
    assert bundle["slug"] == "sample-survey" and bundle["format"] == "mth5" and bundle["station"] is None
    assert stats["downloads"]["by_format"]["unattributed"] == 1


def test_attribution_negative_control_unknown_path_not_attributed():
    """NEGATIVE CONTROL for attribution: a purely-unknown corpus of download paths must attribute ZERO
    datasets and count them ALL as unattributed. FAILS IF an unknown path is credited to a real dataset
    (a reverse map that matched too eagerly) or is dropped (downloads != unattributed)."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    lines = [_line("/data/edi/nope/a.edi", "8.8.8.0"),
             _line("/data/bundles/nope-edi.zip", "8.8.8.0")]
    stats = AGG.aggregate(None, lines, rmap, geoip, _RUN)
    assert stats["downloads"]["by_dataset"] == {}
    assert stats["totals"]["downloads"] == 2 == stats["totals"]["unattributed"]


# --------------------------------------------------------------------------------------------------
# Country pin: bisect resolves known ranges incl a masked /24; missing/stale CSV ->
# unknown, aggregator still completes.
# --------------------------------------------------------------------------------------------------
def test_country_pin_bisect_resolves_known_ranges_including_masked():
    """COUNTRY PIN. The stdlib bisect over the fixture CSV resolves known IPv4/IPv6 ranges, INCLUDING a
    masked /24 address (last octet 0) and a masked /48 IPv6. FAILS IF a masked address in a known range
    resolves wrong, or an out-of-range address is not 'unknown'."""
    geoip = AGG.GeoIP.load(_DBIP)
    assert geoip.loaded and geoip.row_count == 7     # 7 ranges; the fixture's comment rows are skipped
    assert geoip.country("203.0.113.0") == "AU"      # masked /24, network base
    assert geoip.country("202.158.4.0") == "AU"      # AU, but absent from the state table (see below)
    assert geoip.country("203.0.113.200") == "AU"    # anywhere in the /24
    assert geoip.country("1.2.3.0") == "NZ"          # masked /24 in a wider range
    assert geoip.country("198.51.100.0") == "US"
    assert geoip.country("2001:db8::") == "DE"       # masked /48 IPv6 base
    assert geoip.country("2400:cb00::") == "AU"      # a different IPv6 range (proves the sort/bisect)
    assert geoip.country("8.8.8.0") == "unknown"     # outside every range
    assert geoip.country("not-an-ip") == "unknown"
    assert geoip.country(None) == "unknown"


def test_country_missing_csv_degrades_to_unknown_and_still_folds(tmp_path):
    """COUNTRY DEGRADATION PIN. A missing OR malformed CSV must degrade every lookup to 'unknown' and
    the aggregator must STILL complete a full fold. FAILS IF a missing/garbage CSV raises,
    or a lookup returns anything but 'unknown'."""
    # (a) missing file
    missing = AGG.GeoIP.load(tmp_path / "does-not-exist.csv")
    assert not missing.loaded and missing.country("203.0.113.0") == "unknown"
    # (b) malformed / stale content (not valid CSV ranges)
    bad = tmp_path / "bad.csv"
    bad.write_text("this is not,a valid range file\n<html>garbage</html>\n", encoding="utf-8")
    badgeo = AGG.GeoIP.load(bad)
    assert badgeo.country("203.0.113.0") == "unknown"
    # The fold still completes over a degraded geoip -> every request counts under 'unknown'.
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    lines = [_line("/data/edi/sample-survey/Vulcan_A1.edi", "203.0.113.5")]
    stats = AGG.aggregate(None, lines, rmap, badgeo, _RUN)
    assert stats["totals"]["downloads"] == 1
    assert stats["countries"] == {"unknown": 1}


# --------------------------------------------------------------------------------------------------
# Retention / absent-log pin: the aggregator tolerates an absent (already-rotated) log.
# --------------------------------------------------------------------------------------------------
def test_absent_log_is_tolerated(tmp_path):
    """RETENTION / ABSENT-LOG PIN. read_log_lines over a missing dir (logs already rotated away) yields
    no lines and never raises; a fold over zero lines still produces a valid stats.json that advances
    the watermark. FAILS IF an absent log dir raises or yields a broken stats doc."""
    assert AGG.read_log_lines(tmp_path / "no-such-caddy-dir") == []
    assert AGG.read_log_lines(None) == []
    stats = AGG.aggregate(None, [], {}, AGG.GeoIP.load(None), _RUN)
    assert stats["totals"]["downloads"] == 0 and stats["totals"]["visits"] == 0
    assert stats["last_folded_date"] == "2026-07-11"   # advanced to run-date-1 even with no lines
    assert stats["generated_at"] == "2026-07-12T03:30:00Z"


def test_rolled_plain_json_siblings_are_read_beside_the_live_log(tmp_path):
    """ROLLED-SIBLING PIN. Caddy rolls access.json to a timestamped sibling, and the fold reads a day
    exactly once, so a roll that the glob misses loses those lines permanently (the watermark advances
    regardless). Every plain rolled sibling must therefore be read alongside the live file. FAILS IF
    the glob only picks up the live access.json."""
    logdir = tmp_path / "caddy"
    logdir.mkdir()
    (logdir / "access.json").write_text(
        _line("/data/catalogue.json", "203.0.113.5") + "\n", encoding="utf-8")
    (logdir / "access-2026-07-10T03-25-11.004.json").write_text(
        _line("/data/edi/sample-survey/Vulcan_A1.edi", "203.0.113.5") + "\n", encoding="utf-8")
    lines = AGG.read_log_lines(logdir)
    assert len(lines) == 2, lines
    stats = AGG.aggregate(None, lines, AGG.build_reverse_map(
        json.loads(_MANIFEST.read_text(encoding="utf-8"))), AGG.GeoIP.load(_DBIP), _RUN)
    assert stats["totals"]["visits"] == 1 and stats["totals"]["downloads"] == 1


def test_compressed_rolled_logs_are_folded_and_a_corrupt_archive_is_skipped(tmp_path):
    """GZIP-ROLL PIN. Caddy COMPRESSES a rolled log unless `roll_uncompressed` is set, so a box that
    rolled before that setting shipped (or an operator hand-placing a salvaged archive) has whole days
    sitting in access*.json.gz. The fold reads a day once and then advances its watermark past it, so a
    .gz the glob never opens is a day lost for good. Every compressed sibling must be read, and a
    corrupt/truncated archive must be skipped SILENTLY without costing the readable ones. FAILS IF a
    .gz roll is ignored, or if one bad archive raises or suppresses the good ones."""
    logdir = tmp_path / "caddy"
    logdir.mkdir()
    (logdir / "access.json").write_text(
        _line("/data/catalogue.json", "203.0.113.5") + "\n", encoding="utf-8")
    with gzip.open(logdir / "access-2026-07-09T03-25-02.001.json.gz", "wt", encoding="utf-8") as fh:
        fh.write(_line("/data/edi/sample-survey/Vulcan_A1.edi", "203.0.113.5", date="2026-07-09") + "\n")
    with gzip.open(logdir / "access-frontdoor-2026-07-10T03-25-07.002.json.gz", "wt",
                   encoding="utf-8") as fh:
        fh.write(_line("/data/xml/sample-survey/A2.xml", "1.2.3.0", date="2026-07-10") + "\n")
    # A corrupt archive beside them: plain text under a .gz name, exactly what a truncated pull leaves.
    (logdir / "access-2026-07-08T03-25-00.000.json.gz").write_text("not gzip at all\n", encoding="utf-8")

    lines = AGG.read_log_lines(logdir)
    assert len(lines) == 3, f"the two readable archives plus the live file must all be read: {lines}"
    stats = AGG.aggregate(None, lines, AGG.build_reverse_map(
        json.loads(_MANIFEST.read_text(encoding="utf-8"))), AGG.GeoIP.load(_DBIP), _RUN)
    assert stats["totals"]["downloads"] == 2, "both compressed days must fold"
    assert stats["totals"]["visits"] == 1
    assert {d["date"] for d in stats["daily"]} == {"2026-07-09", "2026-07-10"}


def test_a_compressed_log_is_not_also_read_as_a_plain_one(tmp_path):
    """DOUBLE-READ PIN. The plain glob and the compressed glob must be disjoint: `access*.json` must
    not also match `access*.json.gz`, or every gzipped roll would be read twice (once as binary
    garbage, once decompressed) and its day would double-count. FAILS IF the same archive is read by
    both arms."""
    logdir = tmp_path / "caddy"
    logdir.mkdir()
    with gzip.open(logdir / "access-2026-07-10T03-25-02.001.json.gz", "wt", encoding="utf-8") as fh:
        fh.write(_line("/data/catalogue.json", "203.0.113.5") + "\n")
    lines = AGG.read_log_lines(logdir)
    assert len(lines) == 1, f"the archive must be read exactly once: {lines}"
    stats = AGG.aggregate(None, lines, {}, AGG.GeoIP.load(_DBIP), _RUN)
    assert stats["totals"]["visits"] == 1


# --------------------------------------------------------------------------------------------------
# Idempotency: the raw log is NOT the database — re-reading the same lines never double-counts.
# --------------------------------------------------------------------------------------------------
def test_reruns_never_double_count():
    """IDEMPOTENCY PIN. Re-folding the SAME lines (same run instant) over the produced stats must not
    change any total - only complete days AFTER last_folded_date are folded. FAILS IF a
    re-run double-counts, i.e. the cumulative totals grow on a repeated fold."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    lines = [_line("/data/edi/sample-survey/Vulcan_A1.edi", "203.0.113.5"),
             _line("/data/catalogue.json", "203.0.113.5")]
    first = AGG.aggregate(None, lines, rmap, geoip, _RUN)
    second = AGG.aggregate(first, lines, rmap, geoip, _RUN)
    assert second["totals"] == first["totals"]
    assert second["countries"] == first["countries"]
    assert second["daily"] == first["daily"]


def test_incomplete_current_day_is_not_folded_until_complete():
    """PARTIAL-DAY PIN. A line dated on the RUN date (an incomplete day) is not folded; the next day's
    run (that day now complete) folds it exactly once. FAILS IF the current day is counted early
    (risking a partial count that later double-folds)."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    lines = [_line("/data/catalogue.json", "203.0.113.5", date="2026-07-12")]   # == _RUN date
    day0 = AGG.aggregate(None, lines, rmap, geoip, _RUN)
    assert day0["totals"]["visits"] == 0, "the current (incomplete) day must not be folded"
    # Next day: 07-12 is now complete.
    run_next = dt.datetime(2026, 7, 13, 3, 30, 0, tzinfo=dt.timezone.utc)
    day1 = AGG.aggregate(day0, lines, rmap, geoip, run_next)
    assert day1["totals"]["visits"] == 1, "the now-complete day must fold exactly once"


# --------------------------------------------------------------------------------------------------
# End-to-end: main() over a real on-disk layout writes stats.json atomically (0644) and exits 0.
# --------------------------------------------------------------------------------------------------
def test_main_writes_stats_json_end_to_end(tmp_path, monkeypatch):
    """MAIN INTEGRATION PIN. main() over a temp data dir (logs + manifest + CSV + state dir) writes a
    world-readable stats.json with the expected aggregates and returns 0. FAILS IF main() raises,
    returns non-zero, or omits the atomic write."""
    data = tmp_path / "data"
    logdir = data / "logs" / "caddy"
    state = data / "gateway" / "state"
    logdir.mkdir(parents=True)
    state.mkdir(parents=True)
    (logdir / "access.json").write_text("\n".join([
        _line("/data/edi/sample-survey/Vulcan_A1.edi", "203.0.113.5"),
        _line("/data/catalogue.json", "1.2.3.0"),
    ]) + "\n", encoding="utf-8")
    stats_file = state / "stats.json"

    monkeypatch.setenv("AUSMT_DATA_DIR", str(data))
    monkeypatch.setenv("AUSMT_STATS_MANIFEST", str(_MANIFEST))
    monkeypatch.setenv("AUSMT_STATS_DBIP_CSV", str(_DBIP))
    monkeypatch.setenv("AUSMT_STATS_FILE", str(stats_file))
    monkeypatch.setenv("AUSMT_STATS_NOW", "2026-07-12T03:30:00Z")

    rc = AGG.main([])
    assert rc == 0
    assert stats_file.is_file(), "main() must write stats.json"
    doc = json.loads(stats_file.read_text(encoding="utf-8"))
    assert doc["totals"]["downloads"] == 1 and doc["totals"]["visits"] == 1
    assert doc["countries"].get("AU") == 1 and doc["countries"].get("NZ") == 1
    assert doc["timer_period_min"] == 1440
    # No leak through the real file either.
    assert _sweep_ip_or_ua(stats_file.read_text(encoding="utf-8")) == []


def test_main_never_raises_on_broken_env(monkeypatch, tmp_path):
    """TIMER-SAFETY PIN. main() must never raise into the timer, and must never call a broken
    environment a success: a data dir that does not exist returns 1 with a loud note, not a traceback.
    FAILS IF main() raises or returns 0 on a broken environment."""
    monkeypatch.setenv("AUSMT_DATA_DIR", str(tmp_path / "nonexistent-root"))
    monkeypatch.setenv("AUSMT_STATS_MANIFEST", str(_MANIFEST))
    monkeypatch.setenv("AUSMT_STATS_DBIP_CSV", str(_DBIP))
    monkeypatch.setenv("AUSMT_STATS_NOW", "2026-07-12T03:30:00Z")
    monkeypatch.delenv("AUSMT_STATS_FILE", raising=False)
    assert AGG.main([]) == 1
    # And with AUSMT_DATA_DIR entirely unset.
    monkeypatch.delenv("AUSMT_DATA_DIR", raising=False)
    assert AGG.main([]) == 1


# ==================================================================================================
# Funding-detail workflow (schema 2): per-survey volume, format/kind split over time, the API-consumer
# path class, distinct masked networks, permanent monthly rollups, and the split retention window.
# Every dimension below is derived from what the fold ALREADY reads (path + masked address + size);
# nothing new is collected and no beacon exists.
# ==================================================================================================

def _v1_stats(**over) -> dict:
    """A LIVE-SHAPE schema-1 stats.json: bare-int by_survey, no by_kind, no api_requests, no monthly,
    daily rows carrying only date/downloads/visits. This is exactly what is on the box today."""
    doc = {
        "schema": 1, "timer_period_min": 1440, "generated_at": "2026-07-10T03:30:00Z",
        "since": "2026-07-06", "last_folded_date": "2026-07-09",
        "totals": {"downloads": 9, "visits": 20, "download_bytes": 4096, "unattributed": 1},
        "downloads": {
            "by_format": {"edi": 8, "unattributed": 1},
            "by_survey": {"CI Sample Survey": 8},
            "by_dataset": {"edi/sample-survey/Vulcan_A1.edi": {
                "survey": "CI Sample Survey", "station": "A1", "slug": None,
                "format": "edi", "downloads": 8}},
        },
        "countries": {"AU": 25, "unknown": 4},
        "daily": [{"date": "2026-07-06", "downloads": 4, "visits": 9},
                  {"date": "2026-07-09", "downloads": 5, "visits": 11}],
    }
    doc.update(over)
    return doc


def test_per_survey_rows_carry_downloads_and_volume_bundles_credited_to_their_survey():
    """PER-SURVEY PIN (a). The fold must emit per-survey rows carrying BOTH a download count and a byte
    volume, with a whole-survey BUNDLE credited to its own survey exactly like a per-station file. FAILS
    IF by_survey stays a bare count, if the volume is not accumulated, or if a bundle download is not
    attributed to its survey."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    lines = [
        _line("/data/edi/sample-survey/Vulcan_A1.edi", "203.0.113.5", size=1000),
        _line("/data/edi/sample-survey/Vulcan_A2.edi", "203.0.113.5", size=2000),
        _line("/data/bundles/sample-survey-edi.zip", "1.2.3.0", size=20500),   # the survey package
    ]
    stats = AGG.aggregate(None, lines, rmap, geoip, _RUN)
    row = stats["downloads"]["by_survey"]["CI Sample Survey"]
    assert row["downloads"] == 3, "the bundle must be credited to its survey alongside the two files"
    assert row["bytes"] == 23500, row
    # Per-dataset volume too (the top-datasets table's funding column).
    assert stats["downloads"]["by_dataset"]["bundles/sample-survey-edi.zip"]["bytes"] == 20500


def test_station_file_vs_survey_bundle_split_and_format_split_over_time():
    """FORMAT/KIND PIN (b). The fold must split downloads by FORMAT and by KIND (a single-station file
    vs a whole-survey bundle) both cumulatively and PER DAY, so the split can be reported over time.
    FAILS IF the kind split is absent, if a bundle is counted as a station file, or if the daily rows
    carry no per-format detail."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    lines = [
        _line("/data/edi/sample-survey/Vulcan_A1.edi", "203.0.113.5", date="2026-07-09"),
        _line("/data/xml/sample-survey/A1.xml", "203.0.113.5", date="2026-07-09"),
        _line("/data/bundles/sample-survey-edi.zip", "1.2.3.0", date="2026-07-10"),
        _line("/data/bundles/sample-survey-tf.h5", "1.2.3.0", date="2026-07-10"),
    ]
    stats = AGG.aggregate(None, lines, rmap, geoip, _RUN)
    assert stats["downloads"]["by_kind"] == {"file": 2, "bundle": 2}
    assert stats["downloads"]["by_format"] == {"edi": 1, "emtfxml": 1, "edi-zip": 1, "mth5": 1}
    daily = {d["date"]: d for d in stats["daily"]}
    assert daily["2026-07-09"]["formats"] == {"edi": 1, "emtfxml": 1}
    assert daily["2026-07-09"]["kinds"] == {"file": 2}
    assert daily["2026-07-10"]["formats"] == {"edi-zip": 1, "mth5": 1}
    assert daily["2026-07-10"]["kinds"] == {"bundle": 2}
    assert daily["2026-07-10"]["download_bytes"] == 2000


def test_api_consumer_paths_are_classified_from_the_path_alone():
    """API-CONSUMER PIN (c). The DOCUMENTED machine-readable entry points must classify as `api` and
    count on their own line, while every path the portal's own JS fetches on boot must NOT: the
    catalogue is a VISIT, and /data/manifest.json (the SPA's own copy) is neither. The class is a PATH
    class; the client class is a separate, orthogonal axis. FAILS IF an SPA-boot fetch is credited as an
    API consumer, if an API fetch inflates the visit count, or if the API line is missing."""
    assert AGG.classify("/data/products/manifest.json") == ("api", None)
    assert AGG.classify("/data/mtcat.json") == ("api", None)
    assert AGG.classify("/data/catalogue.json") == ("visit", None)
    assert AGG.classify("/data/manifest.json") == ("ignore", None)   # the SPA's own boot fetch
    assert AGG.classify("/data/surveys.json") == ("ignore", None)

    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    lines = [
        _line("/data/products/manifest.json", "8.8.8.0"),
        _line("/data/mtcat.json", "8.8.8.0"),
        _line("/data/manifest.json", "203.0.113.5"),      # SPA boot: not an API consumer
        _line("/data/catalogue.json", "203.0.113.5"),     # SPA boot: a visit
    ]
    stats = AGG.aggregate(None, lines, rmap, geoip, _RUN)
    assert stats["totals"]["api_requests"] == 2
    assert stats["totals"]["visits"] == 1, "an API fetch must not inflate portal visits"
    assert stats["totals"]["downloads"] == 0
    day = stats["daily"][0]
    assert day["api_requests"] == 2
    assert stats["monthly"][0]["api_requests"] == 2


def test_distinct_masked_networks_counted_per_day_without_retaining_any_address():
    """REACH PIN (d). Each folded day must record the COUNT of distinct masked networks seen on it (the
    /24 or /48 Caddy already truncated to), and stats.json must still contain no address. FAILS IF the
    count is wrong, if repeat requests from one network inflate it, or if any address survives the fold."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    lines = [
        _line("/data/catalogue.json", "203.0.113.0", date="2026-07-09"),
        _line("/data/catalogue.json", "203.0.113.0", date="2026-07-09"),   # same network, again
        _line("/data/edi/sample-survey/Vulcan_A1.edi", "1.2.3.0", date="2026-07-09"),
        _line("/data/catalogue.json", "2001:db8::", date="2026-07-10"),
    ]
    stats = AGG.aggregate(None, lines, rmap, geoip, _RUN)
    daily = {d["date"]: d for d in stats["daily"]}
    assert daily["2026-07-09"]["networks"] == 2, "two distinct networks, four requests"
    assert daily["2026-07-10"]["networks"] == 1
    assert _sweep_ip_or_ua(json.dumps(stats)) == [], "a network COUNT must not become a stored address"


def test_monthly_rollups_accumulate_and_survive_daily_pruning():
    """MONTHLY + RETENTION PIN (e). Calendar-month rollups must accumulate as days fold, and a daily
    prune must expire OLD DAILY rows while leaving every monthly row intact -- including months whose
    days are entirely gone from the daily window. FAILS IF the monthly arithmetic is wrong, if monthlies
    are recomputed from the (pruned) daily tail, or if a monthly row is pruned."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    # May: two days. June: one day. Folded with a generous window first.
    may = [_line("/data/edi/sample-survey/Vulcan_A1.edi", "203.0.113.5", date="2026-05-04", size=100),
           _line("/data/catalogue.json", "203.0.113.5", date="2026-05-04"),
           _line("/data/edi/sample-survey/Vulcan_A2.edi", "1.2.3.0", date="2026-05-30", size=200)]
    jun = [_line("/data/bundles/sample-survey-tf.h5", "1.2.3.0", date="2026-06-02", size=900)]
    run_may = dt.datetime(2026, 6, 1, 3, 30, tzinfo=dt.timezone.utc)
    run_jun = dt.datetime(2026, 6, 3, 3, 30, tzinfo=dt.timezone.utc)
    s1 = AGG.aggregate(None, may, rmap, geoip, run_may, daily_keep=92)
    s2 = AGG.aggregate(s1, jun, rmap, geoip, run_jun, daily_keep=92)
    months = {m["month"]: m for m in s2["monthly"]}
    assert months["2026-05"]["downloads"] == 2 and months["2026-05"]["download_bytes"] == 300
    assert months["2026-05"]["visits"] == 1 and months["2026-05"]["days"] == 2
    assert months["2026-05"]["surveys"]["CI Sample Survey"] == {"downloads": 2, "bytes": 300,
                                                              "countries": ["AU", "NZ"],
                                                              "files": 2, "bundles": 0}
    assert months["2026-06"]["downloads"] == 1 and months["2026-06"]["kinds"] == {"bundle": 1}
    assert months["2026-06"]["countries"] == {"NZ": 1}

    # Now a run far in the future with a 92-day window: every May/June daily row falls out of the
    # window, but BOTH monthly rows must survive with their arithmetic untouched.
    run_far = dt.datetime(2026, 11, 1, 3, 30, tzinfo=dt.timezone.utc)
    s3 = AGG.aggregate(s2, [], rmap, geoip, run_far, daily_keep=92)
    assert s3["daily"] == [], "daily rows older than the 92-day window must be pruned"
    months3 = {m["month"]: m for m in s3["monthly"]}
    assert set(months3) == {"2026-05", "2026-06"}, "monthly rollups are kept indefinitely"
    assert months3["2026-05"]["downloads"] == 2 and months3["2026-05"]["download_bytes"] == 300
    assert months3["2026-06"]["downloads"] == 1
    assert s3["totals"]["downloads"] == 3, "cumulative totals are unaffected by daily pruning"


def test_daily_window_keeps_92_days_and_drops_the_93rd():
    """RETENTION BOUNDARY PIN. The daily window is a rolling span of days ending at the fold watermark:
    the oldest day inside it is kept and the day one older is dropped. FAILS IF the window is measured
    in rows rather than days, or is off by one."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    run = dt.datetime(2026, 7, 12, 3, 30, tzinfo=dt.timezone.utc)      # watermark: the day before
    inside = (dt.date(2026, 7, 11) - dt.timedelta(days=91)).isoformat()   # exactly 92 days inclusive
    outside = (dt.date(2026, 7, 11) - dt.timedelta(days=92)).isoformat()  # one day too old
    lines = [_line("/data/catalogue.json", "203.0.113.5", date=outside),
             _line("/data/catalogue.json", "203.0.113.5", date=inside)]
    stats = AGG.aggregate(None, lines, rmap, geoip, run, daily_keep=92)
    dates = [d["date"] for d in stats["daily"]]
    assert inside in dates and outside not in dates, dates
    # The pruned day is still fully represented in its month rollup (and in the totals).
    assert stats["totals"]["visits"] == 2
    assert sum(m["visits"] for m in stats["monthly"]) == 2


def _window_main(tmp_path, monkeypatch, keep_days: int,
                 keep_env: str | None) -> tuple[list[str], str, str]:
    """The daily dates main() keeps for one visit on the oldest day inside a `keep_days` window and
    one on the day before it, with AUSMT_STATS_DAILY_KEEP set to `keep_env` (unset when None), plus
    those two dates."""
    data = tmp_path / "data"
    logdir = data / "logs" / "caddy"
    state = data / "gateway" / "state"
    logdir.mkdir(parents=True)
    state.mkdir(parents=True)
    inside = (dt.date(2026, 7, 11) - dt.timedelta(days=keep_days - 1)).isoformat()
    outside = (dt.date(2026, 7, 11) - dt.timedelta(days=keep_days)).isoformat()
    (logdir / "access.json").write_text("\n".join([
        _line("/data/catalogue.json", "203.0.113.5", date=outside),
        _line("/data/catalogue.json", "203.0.113.5", date=inside),
    ]) + "\n", encoding="utf-8")
    monkeypatch.setenv("AUSMT_DATA_DIR", str(data))
    monkeypatch.setenv("AUSMT_STATS_MANIFEST", str(_MANIFEST))
    monkeypatch.setenv("AUSMT_STATS_DBIP_CSV", str(_DBIP))
    monkeypatch.setenv("AUSMT_STATS_FILE", str(state / "stats.json"))
    monkeypatch.setenv("AUSMT_STATS_NOW", "2026-07-12T03:30:00Z")
    if keep_env is None:
        monkeypatch.delenv("AUSMT_STATS_DAILY_KEEP", raising=False)
    else:
        monkeypatch.setenv("AUSMT_STATS_DAILY_KEEP", keep_env)
    assert AGG.main([]) == 0
    doc = json.loads((state / "stats.json").read_text(encoding="utf-8"))
    assert doc["totals"]["visits"] == 2, "a pruned day still counts in the totals"
    dates = [d["date"] for d in doc["daily"]]
    return dates, inside, outside


def test_default_daily_window_is_184_days(tmp_path, monkeypatch):
    """DEFAULT WINDOW PIN. With no setting, the daily rows cover about six months: 184 days ending at
    the fold watermark, so the oldest of those days is kept and the day before it is dropped. FAILS IF
    the default is any other number of days, in the constant, in aggregate() or in main()."""
    assert AGG.DEFAULT_DAILY_KEEP_DAYS == 184
    dates, inside, outside = _window_main(tmp_path, monkeypatch, 184, None)
    assert inside in dates and outside not in dates, dates
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    lines = [_line("/data/catalogue.json", "203.0.113.5", date=outside),
             _line("/data/catalogue.json", "203.0.113.5", date=inside)]
    stats = AGG.aggregate(None, lines, rmap, AGG.GeoIP.load(_DBIP), _RUN)
    assert [d["date"] for d in stats["daily"]] == [inside]


def test_daily_keep_setting_still_overrides_the_default(tmp_path, monkeypatch):
    """OVERRIDE PIN. AUSMT_STATS_DAILY_KEEP still sets the window in days, and a value that is not a
    number falls back to the default. FAILS IF the setting is ignored or a bad value breaks the run."""
    dates, inside, outside = _window_main(tmp_path / "a", monkeypatch, 30, "30")
    assert inside in dates and outside not in dates, dates
    dates, inside, outside = _window_main(tmp_path / "b", monkeypatch, 184, "not-a-number")
    assert inside in dates and outside not in dates, dates


def test_v1_stats_file_upgrades_in_place_without_losing_or_inventing_anything():
    """MIGRATION PIN. A LIVE schema-1 stats.json must be read tolerantly and upgraded in place: every v1
    total/format/dataset carries forward, by_survey grows a volume field WITHOUT inventing historical
    bytes, monthly rollups are SEEDED from the days already folded (marked seeded_days), and
    detail_since marks where the new dimensions actually begin. FAILS IF a v1 field is lost, if a month
    absent from the daily tail is invented, or if a seeded month claims byte/format detail it lacks."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    run = dt.datetime(2026, 7, 11, 3, 30, tzinfo=dt.timezone.utc)   # folds the day before
    lines = [_line("/data/edi/sample-survey/Vulcan_A1.edi", "203.0.113.5", date="2026-07-10", size=50)]
    stats = AGG.aggregate(_v1_stats(), lines, rmap, geoip, run)

    assert stats["schema"] == 2
    # v1 cumulative counts survive and keep accruing.
    assert stats["totals"]["downloads"] == 10 and stats["totals"]["visits"] == 20
    assert stats["totals"]["api_requests"] == 0
    assert stats["downloads"]["by_format"]["edi"] == 9
    # by_survey migrates int -> {downloads, bytes}; the historical volume is NOT fabricated.
    assert stats["downloads"]["by_survey"]["CI Sample Survey"] == {"downloads": 9, "bytes": 50,
                                                                  "countries": ["AU"],
                                                                  "files": 1, "bundles": 0}
    assert stats["downloads"]["by_dataset"]["edi/sample-survey/Vulcan_A1.edi"]["downloads"] == 9
    # detail_since is the day after the v1 watermark: everything before it predates the new dimensions.
    assert stats["detail_since"] == "2026-07-10"
    # Monthly rollups seeded ONLY from the days the v1 file actually held -- no earlier month invented.
    months = {m["month"]: m for m in stats["monthly"]}
    assert set(months) == {"2026-07"}
    assert months["2026-07"]["seeded_days"] == 2, "both v1 daily rows are marked as seeded"
    assert months["2026-07"]["days"] == 3, "two seeded days plus the day folded now"
    assert months["2026-07"]["downloads"] == 4 + 5 + 1
    assert months["2026-07"]["visits"] == 9 + 11
    # The seeded portion carried no volume, so the month's byte figure covers ONLY the folded day.
    assert months["2026-07"]["download_bytes"] == 50


def test_upgrade_is_stable_and_does_not_reseed_or_restamp_on_later_runs():
    """MIGRATION IDEMPOTENCY PIN. Folding again over an already-upgraded file must NOT re-seed the
    monthly rows (double counting) nor re-stamp detail_since, and a FRESH install (no prior file) must
    never claim a detail_since at all. FAILS IF a second run doubles a month or moves the caveat line."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    run1 = dt.datetime(2026, 7, 11, 3, 30, tzinfo=dt.timezone.utc)
    run2 = dt.datetime(2026, 7, 12, 3, 30, tzinfo=dt.timezone.utc)
    once = AGG.aggregate(_v1_stats(), [], rmap, geoip, run1)
    twice = AGG.aggregate(once, [], rmap, geoip, run2)
    assert twice["monthly"] == once["monthly"], "a later run must not re-seed the rollups"
    assert twice["detail_since"] == once["detail_since"] == "2026-07-10"
    # A fresh install: nothing predates the detail, so there is no caveat to raise.
    fresh = AGG.aggregate(None, [], rmap, geoip, run1)
    assert fresh["detail_since"] is None and fresh["monthly"] == []
    assert fresh["schema"] == 2


def test_v2_fold_still_leaks_nothing():
    """LEAK PIN (schema 2). The richer aggregate must still contain no address and no user-agent: the
    network reach proxy is an integer, the API line is a path-class count, and the per-survey volume is
    a byte sum. FAILS IF any new dimension smuggles an identifier into stats.json."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    lines = [_line("/data/products/manifest.json", "203.0.113.5"),
             _line("/data/mtcat.json", "2001:db8:1234::"),
             _line("/data/bundles/sample-survey-tf.h5", "198.51.100.0"),
             _line("/data/catalogue.json", "1.2.3.0")]
    stats = AGG.aggregate(None, lines, rmap, geoip, _RUN)
    assert _sweep_ip_or_ua(json.dumps(stats, indent=1)) == []


# ==================================================================================================
# Australian STATE workflow (schema 2, additive): a second-level breakdown BENEATH the AU country row.
#
# State, never city -- the design decision. The address resolved here was already truncated
# at the edge (IPv4 /24, IPv6 /48): a /24 geolocates to a city unreliably (carrier and CGNAT pools
# span a state from one prefix), and in a research community this small a city cell is
# quasi-identifying ("3 downloads from Hobart" names a group). These pins fix state as the grain.
#
# Everything below still derives from the SAME masked address the fold already reads. No new
# collection, no per-individual row, and an absent state table is silently country-only.
# ==================================================================================================
_AU_STATES_CSV = _FIXTURES / "dbip-au-states.sample.csv"

# Fixture addresses, by what the two committed tables say about them:
_AU_NSW = "203.0.113.5"          # country AU, state NSW
_AU_NSW2 = "203.0.113.200"       # country AU, state NSW (a second masked network in the same state)
_AU_NOSTATE = "202.158.4.0"      # country AU, NO row in the state table -> unattributed-state
_AU_WA_V6 = "2400:cb00:1234::"   # country AU (v6 /48), state WA
_NZ = "1.2.3.0"                  # not AU: never reaches the state lookup


def _au_lines():
    """One log window touching every AU state case plus a non-AU control."""
    return [
        _line("/data/edi/sample-survey/Vulcan_A1.edi", _AU_NSW, size=100),
        _line("/data/catalogue.json", _AU_NSW2),
        _line("/data/edi/sample-survey/Vulcan_A2.edi", _AU_NOSTATE, size=200),
        _line("/data/catalogue.json", _AU_WA_V6),
        _line("/data/catalogue.json", _NZ),
    ]


def test_au_state_breakdown_folds_from_the_masked_prefix_at_the_month_and_cumulative_grains():
    """STATE PIN. With the compact state table present, every request that classifies as AU must ALSO
    land in a state bucket -- cumulatively and in its calendar-month rollup, the TWO grains that are
    kept -- with the v6 /48 resolving exactly like the v4 /24. The DAILY grain is deliberately not
    recorded at all (see the no-daily-grain pin below). FAILS IF by_state is absent, if a state is
    misattributed, if a v6 prefix is not resolved, or if a non-AU request is given a state."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    states = AGG.AuStates.load(_AU_STATES_CSV)
    assert states.loaded, "the fixture state table must load"

    stats = AGG.aggregate(None, _au_lines(), rmap, geoip, _RUN, au_states=states)
    assert stats["by_state"] == {"NSW": 2, "WA": 1, "unattributed": 1}, stats["by_state"]
    assert stats["countries"] == {"AU": 4, "NZ": 1}
    month = stats["monthly"][0]
    assert month["by_state"] == {"NSW": 2, "WA": 1, "unattributed": 1}, month["by_state"]
    # A state code is a two/three-letter label, never an address: the leak sweep must still be clean.
    assert _sweep_ip_or_ua(json.dumps(stats, indent=1)) == []


def test_no_day_row_ever_records_a_state_breakdown():
    """NO-DAILY-GRAIN PIN. A day-by-state cell would be the FINEST-grained cell in the whole file, and
    the small-cell argument that rules out a city column rules it out at the daily grain too: a single
    Tasmanian download on a named day is quasi-identifying in a community this size. Nothing renders or
    exports it, so it is not recorded in the first place. FAILS IF any day row gains a `states` key,
    with the state table loaded or without it."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    states = AGG.AuStates.load(_AU_STATES_CSV)
    assert states.loaded, "the fixture state table must load"

    with_table = AGG.aggregate(None, _au_lines(), rmap, geoip, _RUN, au_states=states)
    without = AGG.aggregate(None, _au_lines(), rmap, geoip, _RUN)
    assert with_table["by_state"], "the cumulative breakdown must still be recorded"
    for stats in (with_table, without):
        for day in stats["daily"]:
            assert "states" not in day, f"a day row must carry no state buckets: {day}"


def test_a_prior_file_carrying_legacy_day_states_folds_and_is_left_to_age_out():
    """TOLERANT-READ PIN. A box that folded with the build which briefly wrote a per-day `states` map has
    those keys sitting in its stats.json already. The next fold must read that file without a murmur:
    the legacy key is carried forward EXACTLY as written and ages out with the daily window
    (rewriting history on upgrade is the one thing this file never does), while no new day row gains
    one. FAILS IF such a file raises, if the legacy key is stripped or mutated, or if the daily grain
    starts being written again."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    states = AGG.AuStates.load(_AU_STATES_CSV)
    run1 = dt.datetime(2026, 6, 2, 3, 30, tzinfo=dt.timezone.utc)   # folds up to the day before
    run2 = dt.datetime(2026, 6, 4, 3, 30, tzinfo=dt.timezone.utc)   # folds up to the day before

    s1 = AGG.aggregate(None, [_line("/data/catalogue.json", _AU_NSW, date="2026-06-01")],
                       rmap, geoip, run1, au_states=states)
    s1["daily"][0]["states"] = {"NSW": 1}                    # exactly what the pre-drop code wrote
    s1 = json.loads(json.dumps(s1))                          # round-trip: a real file read off disk

    s2 = AGG.aggregate(s1, [_line("/data/catalogue.json", _AU_WA_V6, date="2026-06-03")],
                       rmap, geoip, run2, au_states=states)
    rows = {d["date"]: d for d in s2["daily"]}
    assert rows["2026-06-01"]["states"] == {"NSW": 1}, "a legacy key is left exactly as it was written"
    assert "states" not in rows["2026-06-03"], "the newly folded day must not gain a states key"
    assert s2["by_state"] == {"NSW": 1, "WA": 1}, s2["by_state"]


def test_au_state_rows_plus_unattributed_reconcile_with_the_country_row():
    """RECONCILIATION PIN. The state breakdown sits BENEATH the AU country row, so the state counts plus
    the explicit unattributed bucket must equal the AU country figure exactly -- an AU prefix the table
    does not cover is BUCKETED, never dropped. FAILS IF the two totals disagree (a dropped prefix would
    make the screen's breakdown quietly under-report its own parent row)."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    states = AGG.AuStates.load(_AU_STATES_CSV)
    lines = _au_lines() + [
        _line("/data/edi/sample-survey/Vulcan_A1.edi", _AU_NOSTATE, size=5),   # a 2nd uncovered AU hit
        _line("/data/mtcat.json", _AU_NSW),                    # api: a geo class like every other
    ]
    stats = AGG.aggregate(None, lines, rmap, geoip, _RUN, au_states=states)
    au = stats["countries"]["AU"]
    assert sum(stats["by_state"].values()) == au, (stats["by_state"], au)
    assert stats["by_state"]["unattributed"] == 2, "an uncovered AU prefix must be bucketed, not dropped"
    for m in stats["monthly"]:
        assert sum(m["by_state"].values()) == m["countries"]["AU"], m


def test_absent_state_table_degrades_silently_to_country_only():
    """TOLERANCE PIN. The state table is an OPTIONAL input like every other: absent, unreadable or
    empty, the fold must behave exactly as it does today -- countries counted, no state buckets, no
    warning, no crash. FAILS IF a missing table changes any country/download figure, invents an empty
    state bucket, or raises."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    baseline = AGG.aggregate(None, _au_lines(), rmap, geoip, _RUN)          # no au_states at all
    missing = AGG.AuStates.load(_FIXTURES / "no-such-state-table.csv")
    assert not missing.loaded and missing.state(_AU_NSW) is None
    with_missing = AGG.aggregate(None, _au_lines(), rmap, geoip, _RUN, au_states=missing)

    for stats in (baseline, with_missing):
        assert stats["countries"] == {"AU": 4, "NZ": 1}
        assert stats["totals"]["downloads"] == 2
        assert stats["by_state"] == {}, "no table means no state buckets, not empty-labelled ones"
        assert stats["monthly"][0]["by_state"] == {}
        assert "states" not in stats["daily"][0], "no day row carries state buckets, table or no table"


def test_state_data_is_forward_only_and_never_backfills_a_folded_day():
    """FORWARD-ONLY PIN. Months folded before the state table was installed carry NO state data and must
    stay that way: installing the table later must not rewrite an existing daily row, invent state
    counts for an earlier month, or make the cumulative breakdown claim to cover the whole history.
    FAILS IF a day row gains a states key, if an earlier month gains state counts, or if the cumulative
    state total silently claims every AU request ever counted."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    states = AGG.AuStates.load(_AU_STATES_CSV)
    run1 = dt.datetime(2026, 6, 2, 3, 30, tzinfo=dt.timezone.utc)   # folds up to the day before
    run2 = dt.datetime(2026, 7, 12, 3, 30, tzinfo=dt.timezone.utc)  # folds up to the day before

    before = [_line("/data/catalogue.json", _AU_NSW, date="2026-06-01"),
              _line("/data/catalogue.json", _AU_NSW2, date="2026-06-01")]
    after = [_line("/data/catalogue.json", _AU_WA_V6, date="2026-07-10")]
    s1 = AGG.aggregate(None, before, rmap, geoip, run1)                        # no table yet
    s2 = AGG.aggregate(s1, after, rmap, geoip, run2, au_states=states)         # table installed

    june = [d for d in s2["daily"] if d["date"] == "2026-06-01"][0]
    assert "states" not in june, "no day row records state buckets, and none is ever backfilled"
    months = {m["month"]: m for m in s2["monthly"]}
    assert months["2026-06"]["by_state"] == {}, "an earlier month must not gain state counts"
    assert months["2026-07"]["by_state"] == {"WA": 1}
    # The cumulative breakdown covers only what was counted with the table in place; the difference
    # against the AU country row is real and is what the screen names rather than hides.
    assert s2["countries"]["AU"] == 3
    assert s2["by_state"] == {"WA": 1}
    assert sum(s2["by_state"].values()) < s2["countries"]["AU"]


def test_state_table_rejects_anything_that_is_not_one_of_the_eight_codes():
    """VOCABULARY PIN. The fold accepts only the eight state/territory codes from the table file, so a
    hand-edited or mangled table cannot push an arbitrary label onto the curator Usage page. FAILS IF a
    junk code, a city name, or a lowercase stray is accepted as a state."""
    assert set(AGG.AU_STATE_CODES) == {"NSW", "VIC", "QLD", "SA", "WA", "TAS", "NT", "ACT"}
    t = _FIXTURES.parent / "_junk-states.csv"
    try:
        t.write_text("203.0.113.0,203.0.113.255,Hobart\n"
                     "192.0.2.0,192.0.2.255,<script>\n"
                     "1.0.0.0,1.0.0.255,qld\n", encoding="utf-8")
        table = AGG.AuStates.load(t)
        assert table.state("203.0.113.5") is None, "a city name is not a state code"
        assert table.state("192.0.2.1") is None, "junk must never reach the screen"
        assert table.state("1.0.0.1") == "QLD", "a lowercase code is normalised, not rejected"
    finally:
        t.unlink(missing_ok=True)


def test_main_wires_the_state_table_through_the_env(tmp_path, monkeypatch):
    """WIRING PIN. main() must find the state table by env (or the documented default beside the
    country CSV) and fold state buckets into the written stats.json. FAILS IF the table is read but
    never reaches the fold, or if the env override is ignored."""
    data = tmp_path / "data"
    logdir = data / "logs" / "caddy"
    state = data / "gateway" / "state"
    logdir.mkdir(parents=True)
    state.mkdir(parents=True)
    (logdir / "access.json").write_text("\n".join([
        _line("/data/edi/sample-survey/Vulcan_A1.edi", _AU_NSW),
        _line("/data/catalogue.json", _AU_WA_V6),
        _line("/data/catalogue.json", _NZ),
    ]) + "\n", encoding="utf-8")
    stats_file = state / "stats.json"

    monkeypatch.setenv("AUSMT_DATA_DIR", str(data))
    monkeypatch.setenv("AUSMT_STATS_MANIFEST", str(_MANIFEST))
    monkeypatch.setenv("AUSMT_STATS_DBIP_CSV", str(_DBIP))
    monkeypatch.setenv("AUSMT_STATS_AU_STATES_CSV", str(_AU_STATES_CSV))
    monkeypatch.setenv("AUSMT_STATS_FILE", str(stats_file))
    monkeypatch.setenv("AUSMT_STATS_NOW", "2026-07-12T03:30:00Z")

    assert AGG.main([]) == 0
    doc = json.loads(stats_file.read_text(encoding="utf-8"))
    assert doc["by_state"] == {"NSW": 1, "WA": 1}
    assert doc["countries"]["AU"] == 2 and doc["countries"]["NZ"] == 1
    assert _sweep_ip_or_ua(stats_file.read_text(encoding="utf-8")) == []

    # And with the override removed the DEFAULT path (beside the country CSV under the data dir) is
    # what is consulted -- absent there, the run is country-only and still exits 0.
    monkeypatch.delenv("AUSMT_STATS_AU_STATES_CSV")
    assert AGG.main([]) == 0


# ==================================================================================================
# Counting-honesty workflow: what the numbers actually mean.
#
# Five defects shared one root: the fold's admission rules were written for "a person in a browser"
# and every other real client was either dropped or double counted.
#   * a THREE-WAY client class replaces the bot/not-bot binary. Crawlers are still excluded; SCRIPTED
#     clients (curl, wget, python-requests, and an ABSENT user-agent) are counted and reported
#     separately, because those are exactly the clients the public API documentation teaches;
#   * a download admits status 206 as well as 200, so a resumed or ranged transfer stops vanishing;
#   * within one folded day the same (masked network, path) counts ONCE, which kills the verified
#     abort-then-refetch double count, while the bytes of every line still sum;
#   * the served JSON Schema is an API path, and release-tier bundles are downloads;
#   * the LICENSE sidecars beside each survey MTH5 are not data downloads and stop polluting
#     `unattributed`, which exists to detect build/serve skew.
# Every dimension is still derived from what the fold already reads. Nothing new is collected.
# ==================================================================================================

def test_client_classes_split_crawlers_from_scripted_consumers_from_browsers():
    """CLIENT-CLASS PIN. The user-agent must resolve to exactly one of three classes. A crawler is
    excluded from every count as it always was; a SCRIPTED client is counted, because curl, wget and
    python-requests are the clients the published API examples hand people, and dropping them as bots
    made programmatic scientific use invisible; an ABSENT user-agent is scripted, not human. FAILS IF a
    crawler is admitted, if a documented scripting client is still classed as a crawler, or if a blank
    UA is treated as a browser."""
    for ua in ("Googlebot/2.1", "Mozilla/5.0 (compatible; AhrefsBot/7.0)", "Bytespider",
               "facebookexternalhit/1.1", "HeadlessChrome/120.0", "Scrapy/2.11",
               "zgrab/0.x", "uptime-kuma/1.23", "Datadog/monitoring"):
        assert AGG.classify_client(ua) == "crawler", ua
    for ua in ("curl/8.4.0", "Wget/1.21.4", "python-requests/2.31.0", "Python-urllib/3.12",
               "Go-http-client/2.0", "okhttp/4.12.0", "Java/17.0.9", "axios/1.6.2",
               "node-fetch/3.3", "libwww-perl/6.68", "aria2/1.36.0",
               "Apache-HttpClient/5.3", "python-httpx/0.27.0", "", "   "):
        assert AGG.classify_client(ua) == "scripted", repr(ua)
    for ua in ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
               "Mozilla/5.0 (Macintosh) AppleWebKit/605.1.15 Version/17.0 Safari/605.1.15"):
        assert AGG.classify_client(ua) == "browser", ua


def test_scripted_clients_are_counted_and_reported_beside_browsers():
    """SCRIPTED-COUNTING PIN. A download by curl / wget / python-requests must reach the totals AND be
    attributed to a survey exactly like a browser download, with the browser-vs-scripted split written
    at the cumulative and month grains. A crawler must still change nothing at all. FAILS IF a scripted
    download is dropped, if it is folded into the browser figure with no way to tell them apart, or if
    a crawler is admitted."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    lines = [
        _line("/data/edi/sample-survey/Vulcan_A1.edi", "203.0.113.5", size=100),
        _line("/data/edi/sample-survey/Vulcan_A2.edi", "1.2.3.0", size=200, ua="curl/8.4.0"),
        _line("/data/xml/sample-survey/A1.xml", "198.51.100.0", size=300, ua=""),
        _line("/data/catalogue.json", "8.8.8.0", ua="python-requests/2.31.0"),
        _line("/data/edi/sample-survey/Vulcan_A1.edi", "2001:db8::", ua="Googlebot/2.1"),
        _line("/data/catalogue.json", "2001:db8::", ua="Googlebot/2.1"),
    ]
    stats = AGG.aggregate(None, lines, rmap, geoip, _RUN)
    assert stats["totals"]["downloads"] == 3, "the curl and blank-UA downloads must count"
    assert stats["totals"]["visits"] == 1, "the python-requests catalogue fetch is a real visit"
    assert stats["totals"]["downloads_by_client"] == {"browser": 1, "scripted": 2}
    assert stats["monthly"][0]["downloads_by_client"] == {"browser": 1, "scripted": 2}
    assert stats["downloads"]["by_survey"]["CI Sample Survey"]["downloads"] == 3
    assert "crawler" not in stats["totals"]["downloads_by_client"], \
        "a crawler is excluded, never reported as a counted class"


def test_a_v2_file_without_the_client_split_gains_it_forward_only():
    """CLIENT-SPLIT MIGRATION PIN. A stats.json written before the split existed must read back cleanly
    and start accruing the new counters from the next fold, with no attempt to divide its historical
    downloads between the two classes. FAILS IF an older file raises, or if the split claims to cover
    downloads that were counted before it existed."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    prior = AGG.aggregate(None, [_line("/data/edi/sample-survey/Vulcan_A1.edi", "203.0.113.5",
                                       date="2026-07-09")], rmap, geoip,
                          dt.datetime(2026, 7, 10, 3, 30, tzinfo=dt.timezone.utc))
    prior["totals"].pop("downloads_by_client")
    for m in prior["monthly"]:
        m.pop("downloads_by_client")
    prior = json.loads(json.dumps(prior))
    after = AGG.aggregate(prior, [_line("/data/xml/sample-survey/A1.xml", "1.2.3.0",
                                        date="2026-07-10", ua="curl/8.4.0")], rmap, geoip, _RUN)
    assert after["totals"]["downloads"] == 2, "the historical download is not lost"
    assert after["totals"]["downloads_by_client"] == {"scripted": 1}, \
        "only downloads folded with the split in place may appear in it"


def test_a_ranged_or_resumed_download_is_counted():
    """206 PIN. Caddy's file_server advertises byte ranges and the MTH5 bundles are the largest things
    served, so a download manager, `curl -C -` or aria2 gets 206 Partial Content. Admitting only 200
    made those downloads vanish entirely, not merely undercount their bytes. FAILS IF a 206 download is
    dropped, or if 206 leaks into the visit/API classes (which are cache-revalidation shaped, not
    range shaped)."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    lines = [
        _line("/data/bundles/sample-survey-tf.h5", "203.0.113.5", status=206, size=4000),
        _line("/data/edi/sample-survey/Vulcan_A1.edi", "1.2.3.0", status=404, size=0),
        _line("/data/catalogue.json", "198.51.100.0", status=206),
    ]
    stats = AGG.aggregate(None, lines, rmap, geoip, _RUN)
    assert stats["totals"]["downloads"] == 1, "the 206 download counts; the 404 does not"
    assert stats["totals"]["download_bytes"] == 4000
    assert stats["totals"]["visits"] == 0, "a 206 is not a visit shape"
    assert stats["downloads"]["by_format"] == {"mth5": 1}


def test_within_a_day_the_same_network_and_path_counts_once_while_bytes_still_sum():
    """WITHIN-DAY DEDUPE PIN. The browser download hand-off logs the SAME 200 GET twice for one user
    action: the renderer sees Content-Disposition and cancels (a 0-byte line), the download manager
    refetches (the full line). Range fragments do the same. Within one folded day an identical (masked
    network, path) therefore counts ONCE, while every line's bytes still sum so the volume stays true.
    FAILS IF the double count survives, if the deduped line's bytes are lost, if two DIFFERENT networks
    fetching the same file collapse into one, or if the dedupe leaks across days."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    lines = [
        # One user action, two logged lines: the cancelled leg then the refetch.
        _line("/data/bundles/sample-survey-tf.h5", "203.0.113.5", size=0, date="2026-07-09"),
        _line("/data/bundles/sample-survey-tf.h5", "203.0.113.5", size=5000, date="2026-07-09"),
        # Two range fragments of one transfer.
        _line("/data/bundles/sample-survey-edi.zip", "203.0.113.5", status=206, size=300,
              date="2026-07-09"),
        _line("/data/bundles/sample-survey-edi.zip", "203.0.113.5", status=206, size=700,
              date="2026-07-09"),
        # A DIFFERENT network fetching the same file is a different download.
        _line("/data/bundles/sample-survey-tf.h5", "1.2.3.0", size=5000, date="2026-07-09"),
        # The same network and path on the NEXT day is a new download.
        _line("/data/bundles/sample-survey-tf.h5", "203.0.113.5", size=5000, date="2026-07-10"),
    ]
    stats = AGG.aggregate(None, lines, rmap, geoip, _RUN)
    assert stats["totals"]["downloads"] == 4, "6 lines, 4 distinct (day, network, path) downloads"
    assert stats["totals"]["download_bytes"] == 0 + 5000 + 300 + 700 + 5000 + 5000
    ds = stats["downloads"]["by_dataset"]
    assert ds["bundles/sample-survey-tf.h5"]["downloads"] == 3
    assert ds["bundles/sample-survey-tf.h5"]["bytes"] == 15000
    assert ds["bundles/sample-survey-edi.zip"]["downloads"] == 1, "the range fragments are one download"
    assert ds["bundles/sample-survey-edi.zip"]["bytes"] == 1000, "both fragments' bytes still sum"
    assert stats["downloads"]["by_format"] == {"mth5": 3, "edi-zip": 1}
    daily = {d["date"]: d for d in stats["daily"]}
    assert daily["2026-07-09"]["downloads"] == 3 and daily["2026-07-09"]["download_bytes"] == 11000
    assert daily["2026-07-10"]["downloads"] == 1
    assert stats["downloads"]["by_survey"]["CI Sample Survey"] == {"downloads": 4, "bytes": 16000,
                                                                  "countries": ["AU", "NZ"],
                                                                  "files": 0, "bundles": 4}


def test_visits_and_api_requests_are_not_deduped():
    """DEDUPE SCOPE PIN. The dedupe exists because ONE download action can log two lines; a portal boot
    and an API fetch have no such duplication, and each really is another use. They must be counted
    every time. FAILS IF the dedupe is applied to the visit or API class, which would silently turn the
    visit metric into a distinct-network-per-day count."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    lines = ([_line("/data/catalogue.json", "203.0.113.5")] * 3
             + [_line("/data/mtcat.json", "203.0.113.5")] * 2)
    stats = AGG.aggregate(None, lines, rmap, geoip, _RUN)
    assert stats["totals"]["visits"] == 3, "each SPA boot is a visit"
    assert stats["totals"]["api_requests"] == 2


def test_the_served_json_schema_is_an_api_path():
    """SCHEMA-PATH PIN. /data/mtcat.schema.json is the `$id` every validator and harvester resolves
    when it reads the MTCAT document, which makes it the cleanest programmatic-consumer signal the
    corpus has, and it was counted nowhere. It must classify as `api`. FAILS IF the schema fetch is
    still ignored, or if it is mistaken for a download or a visit."""
    assert AGG.classify("/data/mtcat.schema.json") == ("api", None)
    assert "/data/mtcat.schema.json" in AGG._API_PATHS
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    stats = AGG.aggregate(None, [_line("/data/mtcat.schema.json", "8.8.8.0", ua="python-httpx/0.27")],
                          rmap, AGG.GeoIP.load(_DBIP), _RUN)
    assert stats["totals"]["api_requests"] == 1
    assert stats["totals"]["visits"] == 0 and stats["totals"]["downloads"] == 0


def test_the_served_stations_geojson_is_an_api_path():
    """GEOJSON-PATH PIN. /data/stations.geojson is the corpus as a vector
    layer: a GIS user adds it as a layer straight from the URL, and the portal's own JavaScript never
    fetches it, so every hit is a third party reading the corpus programmatically. It is the fourth
    documented machine-readable entry point and must classify as `api`. FAILS IF the new document is
    counted nowhere (which is what would happen by default: `.geojson` is not a download family and
    would fall through to `ignore`), or if it is mistaken for a download or a visit."""
    assert AGG.classify("/data/stations.geojson") == ("api", None)
    assert "/data/stations.geojson" in AGG._API_PATHS
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    stats = AGG.aggregate(None, [_line("/data/stations.geojson", "8.8.8.0", ua="QGIS/3.34")],
                          rmap, AGG.GeoIP.load(_DBIP), _RUN)
    assert stats["totals"]["api_requests"] == 1
    assert stats["totals"]["visits"] == 0 and stats["totals"]["downloads"] == 0


def test_the_products_mirror_of_an_api_document_counts_as_the_same_entry_point():
    """API MIRROR PIN. Several top-level documents are served at TWO paths and
    docs/docs/reference/index.md publishes both of them: `/data/mtcat.json` alongside
    `/data/products/mtcat.json`, `/data/stations.geojson` alongside `/data/products/stations.geojson`.
    Only the root path was classified, so a reader who used the ADVERTISED mirror counted nowhere:
    `products` is in no download family, so the mirror fell through to `ignore`, which is the exact
    failure the API path class was created to prevent. It bites hardest on the GeoJSON, the first of
    these documents advertised to external GIS consumers.

    A document is ONE entry point however many paths serve it, so the mirrors are DERIVED from
    _API_PATHS rather than listed in it: listing them would inflate the published entry-point count,
    which is a count of documents and not of URLs. FAILS IF an advertised mirror classifies as anything
    other than `api`, if a mirror is credited as a download or a visit, or if the derivation stops
    covering every root entry point."""
    assert AGG.classify("/data/products/stations.geojson") == ("api", None)
    assert AGG.classify("/data/products/mtcat.json") == ("api", None)
    # derived, never hand-listed: every root entry point must have its mirror covered, and the mirrors
    # must not move the published count of entry points.
    for p in AGG._API_PATHS:
        if not p.startswith("/data/products/"):
            assert AGG.classify("/data/products/" + p[len("/data/"):]) == ("api", None), p
    assert len(AGG._API_PATHS) == 4, "the published copy states the number of ENTRY POINTS, not paths"

    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    stats = AGG.aggregate(None, [_line("/data/products/stations.geojson", "8.8.8.0", ua="QGIS/3.34")],
                          rmap, AGG.GeoIP.load(_DBIP), _RUN)
    assert stats["totals"]["api_requests"] == 1, "a GIS reader of the advertised mirror counts nowhere"
    assert stats["totals"]["visits"] == 0 and stats["totals"]["downloads"] == 0
    assert stats["totals"]["unattributed"] == 0, "an api path is never unattributed skew"


def test_the_station_h5_family_is_a_download_family():
    """DOWNLOAD-FAMILY INTERLOCK PIN. `/data/h5/*` was a latent Caddy force-download matcher with NO
    producer, so `h5` was deliberately left out of _DOWNLOAD_FAMILIES and the comment there said why.
    The engine now produces per-station MTH5 files under exactly that path, which makes the exclusion
    wrong in the one direction that is invisible: an excluded family classifies as `ignore`, and an
    ignored path is absent from `unattributed` too, so every station-h5 download would disappear from
    the analytics entirely rather than show up as skew. FAILS IF the family is missing, or if the
    classification stops returning the below-/data/ path the manifest reverse map joins on."""
    assert "h5" in AGG._DOWNLOAD_FAMILIES, (
        "the h5 family has a producer now; leaving it out silently drops every station-h5 download")
    assert AGG.classify("/data/h5/sample-survey/A1.h5") == ("download", "h5/sample-survey/A1.h5")
    # the bare family path carries no file below it and stays ignored, exactly like /data/edi
    assert AGG.classify("/data/h5") == ("ignore", None)


def test_a_station_h5_download_attributes_to_its_station():
    """The other half of the interlock: classified is not the same as attributed. A station h5 carries
    an ordinary manifest files[] row, so it must resolve through the reverse map to its own survey,
    station and format, and count as a per-station FILE rather than a survey bundle. FAILS IF the row
    shape the producer writes does not join, which would land every station-h5 fetch in `unattributed`
    instead: visible, but as skew rather than as science."""
    manifest = json.loads(_MANIFEST.read_text(encoding="utf-8"))
    h5_rows = [r for r in manifest["files"] if r.get("format") == "mth5"]
    assert h5_rows, "the engine-truth manifest fixture must carry a per-station mth5 row"
    url = h5_rows[0]["url"]
    rmap = AGG.build_reverse_map(manifest)
    stats = AGG.aggregate(None, [_line("/data/" + url, "203.0.113.5")], rmap,
                          AGG.GeoIP.load(_DBIP), _RUN)
    assert stats["totals"]["downloads"] == 1 and stats["totals"]["unattributed"] == 0
    row = stats["downloads"]["by_dataset"][url]
    assert row["station"] == h5_rows[0]["station"] and row["format"] == "mth5"
    assert stats["downloads"]["by_kind"]["file"] == 1, "a per-station h5 is a file, not a bundle"


def test_the_published_api_line_copy_counts_what_the_code_counts():
    """API-SURFACE COPY PIN (aggregator half). Two published descriptions state the scope of the API
    line in words: the operator runbook (deploy/README.md) and the public analytics page
    (docs/docs/introduction/usage-analytics.md). Both name the entry points one by one and both spell
    out how many there are, so a path added to _API_PATHS without the copy moving leaves two documents
    understating a figure a custodian is asked to trust. FAILS IF either page omits a path that is in
    _API_PATHS, or still says 'three documented' now that there are four.

    The word is derived from len(_API_PATHS), never hard-coded, so a fifth entry point fails this pin
    rather than silently passing a stale 'four'."""
    _count_word = {2: "two", 3: "three", 4: "four", 5: "five"}[len(AGG._API_PATHS)]
    for page in (_REPO / "deploy" / "README.md",
                 _REPO / "docs" / "docs" / "introduction" / "usage-analytics.md"):
        text = page.read_text(encoding="utf-8")
        assert f"{_count_word} documented machine-readable entry points" in text, (
            f"{page.name} must say '{_count_word} documented machine-readable entry points'")
        for path in AGG._API_PATHS:
            assert path in text, f"{page.name} does not name the API path {path}"


def test_api_requests_are_counted_geographically_like_every_other_request():
    """API GEO PIN. The country table is the reach evidence, and the API line was the one counted class
    that never reached it, so any reach claim built from countries excluded programmatic consumers
    entirely. An API request must count toward its country and, for AU, its state, exactly as a
    download or a visit does. FAILS IF an API request adds no country, or if it adds a country without
    the matching state bucket (which would break the reconciliation the state table promises)."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    states = AGG.AuStates.load(_AU_STATES_CSV)
    lines = [_line("/data/products/manifest.json", _AU_NSW),
             _line("/data/mtcat.schema.json", _AU_WA_V6),
             _line("/data/mtcat.json", _NZ)]
    stats = AGG.aggregate(None, lines, rmap, geoip, _RUN, au_states=states)
    assert stats["totals"]["api_requests"] == 3
    assert stats["countries"] == {"AU": 2, "NZ": 1}
    assert stats["by_state"] == {"NSW": 1, "WA": 1}
    assert sum(stats["by_state"].values()) == stats["countries"]["AU"]
    month = stats["monthly"][0]
    assert sum(month["by_state"].values()) == month["countries"]["AU"]


def test_the_country_total_equals_every_counted_request():
    """GEO SCOPE PIN. After the API class joined the geo count, the country map must total EXACTLY the
    counted downloads plus visits plus API requests, so the screen's caption can state its scope and be
    true. In particular a download that the within-day dedupe collapsed must not leave a stray country
    behind it. FAILS IF the identity breaks in either direction."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    lines = [
        _line("/data/bundles/sample-survey-tf.h5", "203.0.113.5", size=0),
        _line("/data/bundles/sample-survey-tf.h5", "203.0.113.5", size=900),   # the same action
        _line("/data/catalogue.json", "203.0.113.5"),
        _line("/data/catalogue.json", "1.2.3.0"),
        _line("/data/mtcat.schema.json", "198.51.100.0"),
    ]
    stats = AGG.aggregate(None, lines, rmap, geoip, _RUN)
    t = stats["totals"]
    assert sum(stats["countries"].values()) == t["downloads"] + t["visits"] + t["api_requests"]
    assert t["downloads"] == 1, "the abort-then-refetch pair is one download"
    assert sum(stats["monthly"][0]["countries"].values()) == 4


def test_release_tier_bundles_count_and_attribute_by_bundle_filename():
    """RELEASE-TIER PIN. A cut release freezes the citable copy of a bundle under
    /data/releases/<tag>/bundles/, and that is the copy a paper's DOI resolves to, yet the whole family
    classified as `ignore`: the archival download produced no analytics at all while its mutable twin
    under /data/bundles/ was counted. A release bundle must count as a download and attribute to its
    survey by bundle FILENAME against the live manifest; an unmatched filename lands in `unattributed`
    like any other unknown download. The small release JSONs stay uncounted. FAILS IF a release bundle
    is dropped, misattributed, or if the release metadata documents start counting as downloads."""
    assert AGG.classify("/data/releases/v1.2.0/bundles/sample-survey-tf.h5") == (
        "download", "releases/v1.2.0/bundles/sample-survey-tf.h5")
    for ignored in ("/data/releases/releases.json", "/data/releases/v1.2.0/release.json",
                    "/data/releases/v1.2.0/datacite.json", "/data/releases/v1.2.0/mtcat.json",
                    "/data/releases/v1.2.0/bundles"):
        assert AGG.classify(ignored) == ("ignore", None), ignored

    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    lines = [_line("/data/releases/v1.2.0/bundles/sample-survey-tf.h5", "203.0.113.5", size=700),
             _line("/data/releases/v1.2.0/bundles/gone-from-the-manifest.zip", "1.2.3.0", size=9)]
    stats = AGG.aggregate(None, lines, rmap, geoip, _RUN)
    assert stats["totals"]["downloads"] == 2
    assert stats["totals"]["unattributed"] == 1, "an unmatched release bundle is bucketed, not dropped"
    assert stats["downloads"]["by_format"] == {"mth5": 1, "unattributed": 1}
    assert stats["downloads"]["by_kind"] == {"bundle": 1, "unattributed": 1}
    assert stats["downloads"]["by_survey"]["CI Sample Survey"] == {"downloads": 1, "bytes": 700,
                                                                  "countries": ["AU"],
                                                                  "files": 0, "bundles": 1}
    row = stats["downloads"]["by_dataset"]["releases/v1.2.0/bundles/sample-survey-tf.h5"]
    assert row["slug"] == "sample-survey" and row["format"] == "mth5" and row["kind"] == "bundle"
    assert "bundles/sample-survey-tf.h5" not in stats["downloads"]["by_dataset"], \
        "the frozen release copy keeps its own row rather than merging into the live one"


def test_licence_sidecars_beside_a_bundle_are_not_data_downloads():
    """SIDECAR PIN. build_portal writes bundles/<slug>-tf.LICENSE.txt beside every survey MTH5 and adds
    no manifest row for it, so every fetch of one landed in `unattributed`. That bucket exists to
    detect build/serve skew, and nineteen structural sidecars drown the signal it is there to give.
    A licence sidecar is boilerplate travelling with the bytes, not a data download, so it is ignored.
    FAILS IF a sidecar is counted at all, or if the exclusion over-reaches onto a real bundle."""
    assert AGG.classify("/data/bundles/sample-survey-tf.LICENSE.txt") == ("ignore", None)
    assert AGG.classify("/data/releases/v1.2.0/bundles/sample-survey-tf.LICENSE.txt") == \
        ("ignore", None)
    assert AGG.classify("/data/bundles/sample-survey-tf.h5")[0] == "download"
    assert AGG.classify("/data/edi/sample-survey/Vulcan_A1.edi")[0] == "download"

    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    stats = AGG.aggregate(None, [_line("/data/bundles/sample-survey-tf.LICENSE.txt", "203.0.113.5")],
                          rmap, AGG.GeoIP.load(_DBIP), _RUN)
    assert stats["totals"]["downloads"] == 0 and stats["totals"]["unattributed"] == 0
    assert stats["countries"] == {}, "an ignored path is dropped before any counter is touched"


def test_each_month_records_how_many_of_its_days_carried_geo():
    """GEO-DAYS PIN. Per-month country counts are forward-only, so a month can hold a full download
    figure and one day's worth of countries, and an export built from it looks internally consistent
    while under-reporting. Each month must therefore record how many folded days actually contributed
    geo, so the partiality is machine-visible and not a matter of reading prose. FAILS IF the counter
    is absent, counts days with no geo, or double counts a day across runs."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    run1 = dt.datetime(2026, 7, 10, 3, 30, tzinfo=dt.timezone.utc)
    s1 = AGG.aggregate(None, [_line("/data/catalogue.json", "203.0.113.5", date="2026-07-08"),
                              _line("/data/catalogue.json", "1.2.3.0", date="2026-07-09")],
                       rmap, geoip, run1)
    assert s1["monthly"][0]["geo_days"] == 2
    s2 = AGG.aggregate(s1, [_line("/data/catalogue.json", "203.0.113.5", date="2026-07-10")],
                       rmap, geoip, _RUN)
    assert s2["monthly"][0]["geo_days"] == 3, "a later fold adds only its own new days"
    s3 = AGG.aggregate(s2, [], rmap, geoip, _RUN)
    assert s3["monthly"][0]["geo_days"] == 3, "a re-run must not re-count a folded day"
    # A month seeded from a v1 daily tail carries days it has no geo for: that is the whole point.
    seeded = AGG.aggregate(_v1_stats(), [], rmap, geoip,
                           dt.datetime(2026, 7, 11, 3, 30, tzinfo=dt.timezone.utc))
    assert seeded["monthly"][0]["days"] == 2 and seeded["monthly"][0]["geo_days"] == 0


def test_each_month_records_how_many_days_carried_the_current_dimensions():
    """CURRENT-DETAIL PIN. This file has TWO forward-only seams, not one. `seeded_days` marks the
    first (days carried over from a v1 daily tail). A month folded AFTER that upgrade but BEFORE the
    client split, the monthly network peak, the per-survey country list and the within-day download
    dedupe existed sits between them: real volume, real formats, none of those. Without a counter for
    the second seam the screen cannot tell such a month from one that measured them and saw nothing,
    and it renders a fabricated zero. Each month must therefore record how many of its days were
    folded with the current dimensions in place. FAILS IF the counter is absent, counts a day this
    fold did not fold, double counts a day across runs, or credits days carried in from an older
    file."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    run1 = dt.datetime(2026, 7, 10, 3, 30, tzinfo=dt.timezone.utc)
    s1 = AGG.aggregate(None, [_line("/data/catalogue.json", "203.0.113.5", date="2026-07-08"),
                              _line("/data/catalogue.json", "1.2.3.0", date="2026-07-09")],
                       rmap, geoip, run1)
    assert s1["monthly"][0]["detail_days"] == 2 == s1["monthly"][0]["days"], \
        "every day this fold folds is folded with every dimension it knows about"
    s2 = AGG.aggregate(s1, [_line("/data/catalogue.json", "203.0.113.5", date="2026-07-10")],
                       rmap, geoip, _RUN)
    assert s2["monthly"][0]["detail_days"] == 3, "a later fold adds only its own new days"
    s3 = AGG.aggregate(s2, [], rmap, geoip, _RUN)
    assert s3["monthly"][0]["detail_days"] == 3, "a re-run must not re-count a folded day"
    # THE CASE THE SCREEN NEEDS: a month carried in from a file written before these dimensions. Its
    # twenty folded days are real and stay real; only the day THIS fold adds carries the detail.
    prior = {"schema": 2, "last_folded_date": "2026-07-09", "since": "2026-07-01",
             "totals": {"downloads": 30, "visits": 90, "download_bytes": 1048576, "unattributed": 0,
                        "api_requests": 12},
             "downloads": {"by_format": {}, "by_survey": {}, "by_dataset": {}, "by_kind": {}},
             "countries": {"AU": 60}, "daily": [],
             "monthly": [{"month": "2026-07", "downloads": 30, "visits": 90, "days": 20,
                          "seeded_days": 0, "download_bytes": 1048576, "api_requests": 12}]}
    mixed = AGG.aggregate(prior, [_line("/data/catalogue.json", "203.0.113.5", date="2026-07-10")],
                          rmap, geoip, _RUN)
    row = mixed["monthly"][0]
    assert row["days"] == 21, "the days folded before are not forgotten"
    assert row["detail_days"] == 1, "only the day folded with the dimensions in place carries them"
    assert row["seeded_days"] == 0, "the second seam is not the first one and must not borrow it"


def test_the_honesty_lane_still_leaks_nothing():
    """LEAK PIN (counting-honesty workflow). The new dimensions are a client class label, a status code, a
    run-local dedupe set and a per-month day count: none of them may put an address or a user-agent
    into stats.json. The dedupe key in particular is built FROM the masked network and must stay in
    memory. FAILS IF any of it reaches the emitted file."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    states = AGG.AuStates.load(_AU_STATES_CSV)
    lines = [
        _line("/data/bundles/sample-survey-tf.h5", "203.0.113.5", size=0),
        _line("/data/bundles/sample-survey-tf.h5", "203.0.113.5", size=900),
        _line("/data/edi/sample-survey/Vulcan_A1.edi", "2001:db8:1234::", status=206,
              ua="curl/8.4.0"),
        _line("/data/mtcat.schema.json", "198.51.100.0", ua="python-requests/2.31.0"),
        _line("/data/releases/v1.2.0/bundles/sample-survey-edi.zip", "1.2.3.0", ua=""),
        _line("/data/catalogue.json", "203.0.113.5", ua="Googlebot/2.1"),
    ]
    stats = AGG.aggregate(None, lines, rmap, geoip, _RUN, au_states=states)
    emitted = json.dumps(stats, indent=1)
    assert _sweep_ip_or_ua(emitted) == [], emitted
    assert "downloads_by_client" in stats["totals"]


# ==================================================================================================
# State and funding detail: what a report is actually asked for.
#
# The existing by_state map answers "how many requests from each state" and the reconciliation rows
# depend on it, so it is untouched. Beside it now sits a PARALLEL detail map answering "how many
# DOWNLOADS, how many visits, how much VOLUME", plus the per-survey country count behind the custodian
# promise ("downloaded N times from M countries"), a monthly reach figure that can survive the daily
# daily window, and the denominator that turns "12 surveys downloaded" into "12 of 40 served".
#
# All of it forward-only, all of it at the two grains that are kept, and none of it at day-by-state or
# city grain: those exclusions are required and the pins above hold them.
# ==================================================================================================

def test_state_rows_carry_downloads_visits_api_and_volume_beside_the_request_count():
    """STATE DETAIL PIN. A funding report asks how much was DOWNLOADED from a state and how many bytes
    that was, not merely how many requests it made. A parallel by_state_detail map must record
    downloads, visits, API requests and bytes per state, at the cumulative and month grains, including
    the uncovered-prefix bucket. FAILS IF the detail is absent, if a metric lands in the wrong column,
    if bytes are credited to a non-download class, or if the two grains disagree."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    states = AGG.AuStates.load(_AU_STATES_CSV)
    lines = [
        _line("/data/edi/sample-survey/Vulcan_A1.edi", _AU_NSW, size=100),
        _line("/data/bundles/sample-survey-tf.h5", _AU_NSW2, size=900),
        _line("/data/catalogue.json", _AU_NSW),
        _line("/data/mtcat.schema.json", _AU_WA_V6),
        _line("/data/edi/sample-survey/Vulcan_A2.edi", _AU_NOSTATE, size=7),
        _line("/data/catalogue.json", _NZ),
    ]
    stats = AGG.aggregate(None, lines, rmap, geoip, _RUN, au_states=states)
    detail = stats["by_state_detail"]
    assert detail["NSW"] == {"downloads": 2, "visits": 1, "api": 0, "bytes": 1000}
    assert detail["WA"] == {"downloads": 0, "visits": 0, "api": 1, "bytes": 0}
    assert detail["unattributed"] == {"downloads": 1, "visits": 0, "api": 0, "bytes": 7}
    assert "NZ" not in detail and "AU" not in detail, "the detail is a breakdown BENEATH the AU row"
    assert stats["monthly"][0]["by_state_detail"] == detail, \
        "the month grain must agree with the cumulative one over a single-month window"
    # The request map the reconciliation rows depend on is untouched, and the two agree.
    assert stats["by_state"] == {"NSW": 3, "WA": 1, "unattributed": 1}
    for code, row in detail.items():
        assert row["downloads"] + row["visits"] + row["api"] == stats["by_state"][code], code


def test_state_detail_is_forward_only_and_never_reaches_a_day_row():
    """STATE DETAIL SCOPE PIN. The detail map is a new dimension and obeys every rule the request map
    already does: it starts at the fold that first wrote it, no earlier month gains it, and it exists at
    the cumulative and month grains ONLY. A day-by-state cell is the finest cell in the file and the
    small-cell argument that rules out a city rules it out too. FAILS IF an earlier month is backfilled,
    if a day row gains state detail, or if an older file cannot be read."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    states = AGG.AuStates.load(_AU_STATES_CSV)
    run1 = dt.datetime(2026, 6, 2, 3, 30, tzinfo=dt.timezone.utc)
    run2 = dt.datetime(2026, 7, 12, 3, 30, tzinfo=dt.timezone.utc)
    s1 = AGG.aggregate(None, [_line("/data/catalogue.json", _AU_NSW, date="2026-06-01")],
                       rmap, geoip, run1, au_states=states)
    # A file written before the detail map existed, read back off disk.
    s1.pop("by_state_detail")
    for m in s1["monthly"]:
        m.pop("by_state_detail")
    s1 = json.loads(json.dumps(s1))

    s2 = AGG.aggregate(s1, [_line("/data/catalogue.json", _AU_WA_V6, date="2026-07-10")],
                       rmap, geoip, run2, au_states=states)
    months = {m["month"]: m for m in s2["monthly"]}
    assert months["2026-06"]["by_state_detail"] == {}, "an earlier month must not be backfilled"
    assert months["2026-06"]["by_state"] == {"NSW": 1}, "its request map is untouched"
    assert months["2026-07"]["by_state_detail"] == {
        "WA": {"downloads": 0, "visits": 1, "api": 0, "bytes": 0}}
    assert s2["by_state_detail"] == {"WA": {"downloads": 0, "visits": 1, "api": 0, "bytes": 0}}
    for day in s2["daily"]:
        assert "states" not in day and "by_state_detail" not in day, day


def test_no_state_table_means_no_state_detail_either():
    """STATE DETAIL TOLERANCE PIN. The detail map is conditional on exactly the same optional input as
    the request map: no state table, no buckets at all, no empty-labelled zeroes. FAILS IF a box with no
    table starts emitting a detail map, which would render as measured zeroes for every state."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    stats = AGG.aggregate(None, _au_lines(), rmap, geoip, _RUN)
    assert stats["by_state_detail"] == {} and stats["monthly"][0]["by_state_detail"] == {}
    assert stats["countries"] == {"AU": 4, "NZ": 1}, "the country figures are unaffected"


def test_each_survey_accumulates_the_countries_that_downloaded_it():
    """PER-SURVEY COUNTRY PIN. The custodian promise is "your survey was downloaded N times from M
    countries", and M did not exist anywhere in the pipeline. Each survey row must accumulate a sorted,
    de-duplicated list of country codes, at the cumulative and month grains, so the count is derivable.
    The list is held at COUNTRY grain only and only its COUNT is rendered. FAILS IF the list is absent,
    unsorted, duplicated, or if a download with no resolvable country pollutes it with a real code."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    lines = [
        _line("/data/edi/sample-survey/Vulcan_A1.edi", "1.2.3.0", size=1),        # NZ
        _line("/data/edi/sample-survey/Vulcan_A2.edi", "203.0.113.5", size=2),    # AU
        _line("/data/xml/sample-survey/A1.xml", "198.51.100.0", size=3),          # US
        _line("/data/xml/sample-survey/A2.xml", "203.0.113.200", size=4),         # AU again
        _line("/data/bundles/sample-survey-tf.h5", "8.8.8.0", size=5),            # unresolvable
    ]
    stats = AGG.aggregate(None, lines, rmap, geoip, _RUN)
    row = stats["downloads"]["by_survey"]["CI Sample Survey"]
    assert row["downloads"] == 5
    assert row["countries"] == ["AU", "NZ", "US", "unknown"], row["countries"]
    assert stats["monthly"][0]["surveys"]["CI Sample Survey"]["countries"] == \
        ["AU", "NZ", "US", "unknown"]


def test_a_survey_map_written_before_the_country_list_reads_back_and_starts_accruing():
    """PER-SURVEY COUNTRY MIGRATION PIN. by_survey has already migrated once (a bare int to
    {downloads, bytes}); the country list is the third shape and must be just as tolerant. An older row
    reads back with an empty list and starts accruing, and no historical country is invented. FAILS IF
    an older survey map raises, loses its counts, or claims countries it never recorded."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    prior = {"schema": 2, "last_folded_date": "2026-07-09", "monthly": [], "detail_since": None,
             "totals": {"downloads": 4, "visits": 0, "download_bytes": 40, "unattributed": 0,
                        "api_requests": 0},
             "downloads": {"by_format": {"edi": 4}, "by_kind": {"file": 4}, "by_dataset": {},
                           "by_survey": {"CI Sample Survey": {"downloads": 4, "bytes": 40}}},
             "countries": {"AU": 4}, "daily": []}
    after = AGG.aggregate(prior, [_line("/data/edi/sample-survey/Vulcan_A1.edi", "1.2.3.0",
                                        date="2026-07-10", size=5)], rmap, geoip, _RUN)
    row = after["downloads"]["by_survey"]["CI Sample Survey"]
    assert row["downloads"] == 5 and row["bytes"] == 45
    assert row["countries"] == ["NZ"], "only downloads folded with the list in place appear in it"


def test_each_month_records_its_peak_daily_network_count():
    """MONTHLY REACH PIN. The distinct-network reach proxy lived only on daily rows, so it died with the
    daily window and could never reach a quarterly report, which is exactly the horizon a funding
    report asks about. Each month must record the PEAK of its folded days' network counts, accumulated
    as each day folds and never recomputed from a tail that is about to be pruned. FAILS IF the peak is
    absent, if it is an average or a sum, if it is recomputed from the daily rows, or if pruning those
    rows loses it."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    may = [_line("/data/catalogue.json", "203.0.113.5", date="2026-05-04"),
           _line("/data/catalogue.json", "1.2.3.0", date="2026-05-04"),
           _line("/data/catalogue.json", "198.51.100.0", date="2026-05-04"),
           _line("/data/catalogue.json", "203.0.113.5", date="2026-05-30")]
    run_may = dt.datetime(2026, 6, 1, 3, 30, tzinfo=dt.timezone.utc)
    s1 = AGG.aggregate(None, may, rmap, geoip, run_may, daily_keep=92)
    months = {m["month"]: m for m in s1["monthly"]}
    assert months["2026-05"]["networks_peak"] == 3, "the peak day, not the total and not the last day"
    # Far in the future: every May daily row is pruned, and the month keeps its peak.
    run_far = dt.datetime(2026, 11, 1, 3, 30, tzinfo=dt.timezone.utc)
    s2 = AGG.aggregate(s1, [], rmap, geoip, run_far, daily_keep=92)
    assert s2["daily"] == []
    assert {m["month"]: m["networks_peak"] for m in s2["monthly"]} == {"2026-05": 3}


def test_the_served_survey_denominator_is_recorded_at_fold_time():
    """DENOMINATOR PIN. "12 surveys downloaded" reads very differently against 14 served and against
    140, and the screen had no denominator at all. The fold must stamp how many surveys the SERVED
    manifest offers, so the ratio is honest at the moment it was measured. FAILS IF the figure is
    absent, or counts anything other than the distinct surveys the current manifest resolves."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    stats = AGG.aggregate(None, [], rmap, geoip, _RUN)
    assert stats["total_served_surveys"] == 1, "the fixture manifest serves exactly one survey"
    # An absent or unreadable manifest must not fabricate a denominator.
    assert AGG.aggregate(None, [], {}, geoip, _RUN)["total_served_surveys"] == 0


def test_the_state_and_funding_detail_still_leaks_nothing():
    """LEAK PIN (state and funding detail). The new dimensions are per-state counters, a list of
    two-letter country codes, a peak integer and a survey count. None may put an address or a
    user-agent into stats.json, and in particular the per-survey country list must stay at COUNTRY
    grain. FAILS IF any of it reaches the emitted file."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    states = AGG.AuStates.load(_AU_STATES_CSV)
    lines = _au_lines() + [
        _line("/data/mtcat.schema.json", _AU_NSW, ua="curl/8.4.0"),
        _line("/data/bundles/sample-survey-tf.h5", _AU_WA_V6, size=900),
        _line("/data/edi/sample-survey/Vulcan_A1.edi", "2001:db8:1234::", size=3),
    ]
    stats = AGG.aggregate(None, lines, rmap, geoip, _RUN, au_states=states)
    emitted = json.dumps(stats, indent=1)
    assert _sweep_ip_or_ua(emitted) == [], emitted
    assert stats["by_state_detail"], "the new maps really are populated (a vacuous sweep proves nothing)"
    assert stats["downloads"]["by_survey"]["CI Sample Survey"]["countries"]
    for code in stats["by_state_detail"]:
        assert code in AGG.AU_STATE_CODES or code == AGG.AU_STATE_UNATTRIBUTED, code
    # The per-country detail map and the per-survey kind split ride the same promise. A country code is
    # a short label and the split is two integers; neither may carry an address or a user-agent, and a
    # detail key must be a country code (the shape the country map already uses), never anything finer.
    assert stats["by_country_detail"], "the country detail is populated too"
    assert stats["downloads"]["by_survey"]["CI Sample Survey"]["files"] >= 1
    for code in stats["by_country_detail"]:
        assert code == "unknown" or (code.isalpha() and code.isupper() and len(code) == 2), code
        assert set(stats["by_country_detail"][code]) == {"downloads", "visits", "api", "bytes"}, code


# ==================================================================================================
# The APPEND-ONLY DAILY ARCHIVE workflow.
#
# The raw log rotates in a week and the daily rows roll off after the daily window, so the only permanent
# record was the calendar month. Every question finer than a month became unanswerable RETROACTIVELY:
# we had the data, we folded it, and we discarded the detail. The archive is one JSON line per folded
# day at maximal NON-GEO granularity, appended beside stats.json, read by nothing and served by
# nothing.
#
# The boundary these pins hold is the geographic one. The exclusion of day-by-state
# data generalises: no country and no state below month grain, RENDERED OR ARCHIVED. A named country
# on a named day is a smaller cell than a named state in a named month.
# ==================================================================================================
_MTCAT = _FIXTURES / "mtcat.sample.json"


def _archive_of(prev, lines, *, rmap=None, geoip=None, run=_RUN, **kw) -> list[dict]:
    """The archive rows one fold produces, via the out channel `aggregate` fills."""
    rows: list[dict] = []
    AGG.aggregate(prev, lines,
                  rmap if rmap is not None else AGG.build_reverse_map(
                      json.loads(_MANIFEST.read_text(encoding="utf-8"))),
                  geoip if geoip is not None else AGG.GeoIP.load(_DBIP),
                  run, archive_out=rows, **kw)
    return rows


def test_a_fold_archives_each_new_day_once_and_a_rerun_archives_nothing():
    """ARCHIVE APPEND PIN. The fold must hand back exactly one row per day it actually folded, oldest
    first, and a rerun over the same lines must hand back NOTHING: the watermark already guarantees a
    day folds once, and the archive is append-only, so a second row for a day would be a permanent
    duplicate nothing can clean up. FAILS IF a day is archived twice, if the rows are unordered, or if
    a rerun produces any row at all."""
    lines = [_line("/data/edi/sample-survey/Vulcan_A1.edi", "203.0.113.5", date="2026-07-09"),
             _line("/data/catalogue.json", "1.2.3.0", date="2026-07-09"),
             _line("/data/xml/sample-survey/A2.xml", "198.51.100.0", date="2026-07-10")]
    rows: list[dict] = []
    stats = AGG.aggregate(None, lines, AGG.build_reverse_map(
        json.loads(_MANIFEST.read_text(encoding="utf-8"))), AGG.GeoIP.load(_DBIP), _RUN,
        archive_out=rows)
    assert [r["date"] for r in rows] == ["2026-07-09", "2026-07-10"], rows
    assert rows[0]["downloads"] == 1 and rows[0]["visits"] == 1
    assert rows[1]["downloads"] == 1 and "visits" not in rows[1]

    again = _archive_of(stats, lines)
    assert again == [], f"a rerun must append nothing: {again}"


def test_an_archive_line_is_sparse_and_an_active_day_matches_the_fold():
    """ARCHIVE SHAPE PIN. Only NONZERO entries are written: a day of visits alone must carry no
    by_dataset, no by_format and no download keys, so a quiet day is a short line rather than a wall
    of zeroes that reads as measured absence. An ACTIVE day's per-dataset rows must agree with the
    counts the same fold wrote into stats.json. FAILS IF an idle day carries download noise, or if the
    archive and the cumulative maps disagree about the same day."""
    idle = _archive_of(None, [_line("/data/catalogue.json", "203.0.113.5", date="2026-07-09")])
    assert idle[0]["visits"] == 1
    for absent in ("downloads", "download_bytes", "unattributed", "by_dataset", "by_format",
                   "by_kind", "by_survey", "by_collection"):
        assert absent not in idle[0], f"an idle day must not carry {absent}: {idle[0]}"

    lines = [_line("/data/edi/sample-survey/Vulcan_A1.edi", "203.0.113.5", size=100),
             _line("/data/edi/sample-survey/Vulcan_A1.edi", "1.2.3.0", size=100),
             _line("/data/bundles/sample-survey-tf.h5", "203.0.113.5", size=900)]
    rows: list[dict] = []
    stats = AGG.aggregate(None, lines, AGG.build_reverse_map(
        json.loads(_MANIFEST.read_text(encoding="utf-8"))), AGG.GeoIP.load(_DBIP), _RUN,
        archive_out=rows)
    day = rows[0]
    assert day["downloads"] == stats["totals"]["downloads"] == 3
    assert day["download_bytes"] == stats["totals"]["download_bytes"] == 1100
    assert day["by_dataset"]["edi/sample-survey/Vulcan_A1.edi"] == {
        "downloads": 2, "bytes": 200, "format": "edi", "survey": "CI Sample Survey"}
    assert day["by_survey"]["CI Sample Survey"] == {"downloads": 3, "bytes": 1100,
                                                    "files": 2, "bundles": 1}
    assert day["by_format"] == stats["downloads"]["by_format"]
    assert day["networks"] == 2, "the scalar network count is the only per-network datum archived"


def test_no_archive_line_ever_carries_a_country_or_a_state():
    """ARCHIVE GEO PIN. Geography stops at the MONTH, rendered or archived. The day rows here are the
    finest-grained record in the whole pipeline, and a named country on a named day is a smaller cell
    than the named-state-in-a-named-month the small-cell rule already excludes. FAILS IF any geographic key or
    value reaches an archive line, even though the very same fold is counting countries and states
    into stats.json beside it."""
    states = AGG.AuStates.load(_AU_STATES_CSV)
    rows: list[dict] = []
    stats = AGG.aggregate(None, _au_lines(), AGG.build_reverse_map(
        json.loads(_MANIFEST.read_text(encoding="utf-8"))), AGG.GeoIP.load(_DBIP), _RUN,
        au_states=states, archive_out=rows)
    assert stats["countries"] and stats["by_state"] and stats["by_country_detail"], \
        "the same fold must really be counting geography, or this pin is vacuous"
    assert rows, "and it must really have archived something"
    # Every geographic key the fold writes into stats.json, banned at ANY depth of an archive line. The
    # per-country DETAIL map is on this list for exactly the reason the country map itself is: it is a
    # geographic cell, and one attached to a named day is the finest cell the pipeline could produce.
    _BANNED = ("countries", "country", "by_state", "state", "states",
               "by_country_detail", "country_detail", "by_state_detail", "state_detail")
    def _walk(obj, path="$"):
        if isinstance(obj, dict):
            for k, v in obj.items():
                assert k not in _BANNED, \
                    f"the archive must carry no geography: key {k!r} at {path}"
                _walk(v, f"{path}.{k}")
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                _walk(v, f"{path}[{i}]")
    _walk(rows)


def test_the_daily_archive_leaks_no_address_and_no_user_agent():
    """LEAK PIN (daily archive). The archive is a SECOND file leaving the fold, kept forever, so the
    promise has to hold over it exactly as it holds over stats.json: no address, masked
    or not, and no user-agent string. FAILS IF either survives into an archive line. Non-vacuous by
    the same negative control the stats.json sweep uses."""
    states = AGG.AuStates.load(_AU_STATES_CSV)
    lines = [
        _line("/data/edi/sample-survey/Vulcan_A1.edi", "203.0.113.5", size=100),
        _line("/data/edi/sample-survey/Vulcan_A1.edi", "2001:db8:1234::", status=206,
              ua="curl/8.4.0"),
        _line("/data/mtcat.schema.json", "198.51.100.0", ua="python-requests/2.31.0"),
        _line("/data/catalogue.json", "1.2.3.0", ua="Mozilla/5.0 (X11) AppleWebKit/537"),
    ]
    rows = _archive_of(None, lines, au_states=states,
                       collections={"CI Sample Survey": "auslamp"})
    emitted = "\n".join(json.dumps(r, sort_keys=True) for r in rows)
    assert _sweep_ip_or_ua(emitted) == [], emitted
    assert rows[0]["by_client"] and rows[0]["by_collection"], \
        "the maps really are populated (a vacuous sweep proves nothing)"
    assert _sweep_ip_or_ua(emitted + ' "v4": "203.0.113.5"'), \
        "the sweep must still catch a planted address over the archive text"


def test_collection_downloads_reconcile_with_their_member_surveys():
    """COLLECTION ROLLUP PIN. A collection bump must be exactly the sum of its member surveys' bumps
    for the same fold, at the cumulative grain, the month grain and in the archive line, or a
    programme figure quoted in a report will not survive being checked against the surveys under it.
    FAILS IF the three grains disagree, or if a survey the served mtcat.json does not place in a
    collection is credited to one anyway."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    collections = AGG.build_collection_map(json.loads(_MTCAT.read_text(encoding="utf-8")), rmap)
    assert collections == {"CI Sample Survey": "auslamp"}, collections
    lines = [_line("/data/edi/sample-survey/Vulcan_A1.edi", "203.0.113.5", size=100),
             _line("/data/bundles/sample-survey-tf.h5", "1.2.3.0", size=900),
             _line("/data/edi/UNKNOWN/x.edi", "198.51.100.0", size=7)]     # unattributed: no survey
    rows: list[dict] = []
    stats = AGG.aggregate(None, lines, rmap, AGG.GeoIP.load(_DBIP), _RUN,
                          collections=collections, archive_out=rows)
    member = stats["downloads"]["by_survey"]["CI Sample Survey"]
    assert stats["by_collection"] == {"auslamp": {"downloads": member["downloads"],
                                                  "bytes": member["bytes"]}}
    assert stats["monthly"][0]["by_collection"] == stats["by_collection"]
    assert rows[0]["by_collection"] == stats["by_collection"]
    assert stats["by_collection"]["auslamp"]["downloads"] == 2, \
        "the unattributed download belongs to no survey and so to no collection"


def test_no_served_mtcat_means_no_collection_dimension_at_all():
    """COLLECTION ABSENCE PIN. The collection map is OPTIONAL exactly as the state table is: an absent
    or unreadable mtcat.json must leave the maps EMPTY rather than inventing a bucket, and must not
    stop the fold. FAILS IF a missing document fabricates a collection or raises."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    assert AGG.build_collection_map(None, rmap) == {}
    assert AGG.build_collection_map({"surveys": "not a list"}, rmap) == {}
    assert AGG.build_collection_map({"surveys": [{"survey_id": "sample-survey"}]}, rmap) == {}, \
        "a survey in no collection gets no bucket, not an empty-string one"
    stats = AGG.aggregate(None, [_line("/data/edi/sample-survey/Vulcan_A1.edi", "203.0.113.5")],
                          rmap, AGG.GeoIP.load(_DBIP), _RUN)
    assert stats["by_collection"] == {} and stats["monthly"][0]["by_collection"] == {}


def test_the_collection_map_prefers_the_slug_over_the_title():
    """COLLECTION JOIN PIN. MTCAT names a survey twice and the manifest's bundle rows carry the SLUG,
    which is an identifier, while the title is prose that can be re-worded between builds. The slug
    join must win. FAILS IF a re-worded title silently drops a survey out of its collection, or if a
    title collision overrides a slug match."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    retitled = {"surveys": [{"survey_id": "sample-survey", "title": "Renamed Between Builds",
                             "collection_id": "auslamp"}]}
    assert AGG.build_collection_map(retitled, rmap) == {"CI Sample Survey": "auslamp"}
    # And with no slug to join on, the title still carries it (a survey with only file rows).
    files_only = {k: v for k, v in rmap.items() if v.get("kind") == "file"}
    assert AGG.build_collection_map(
        {"surveys": [{"survey_id": "not-this-one", "title": "CI Sample Survey",
                      "collection_id": "auslamp"}]}, files_only) == {"CI Sample Survey": "auslamp"}


def test_an_unreadable_log_file_is_named_and_counted_rather_than_swallowed(tmp_path, capsys):
    """UNREADABLE-LOG PIN. The box's access.json was root:root 0600;
    every open raised, this reader swallowed it, and the fold ran for DAYS on the shipped front-door
    file alone while producing a complete-looking stats.json. Tolerant must not mean silent: a file
    the glob matched but could not open must be NAMED on stderr and counted, while the readable
    siblings still fold and nothing raises. FAILS IF the skip is silent, uncounted, or fatal."""
    logdir = tmp_path / "caddy"
    logdir.mkdir()
    (logdir / "access.json").write_text(
        _line("/data/catalogue.json", "203.0.113.5") + "\n", encoding="utf-8")
    locked = logdir / "access-2026-07-09T03-25-02.001.json"
    locked.write_text(_line("/data/edi/sample-survey/Vulcan_A1.edi", "1.2.3.0",
                            date="2026-07-09") + "\n", encoding="utf-8")
    locked.chmod(0o000)
    try:
        skipped: list[str] = []
        lines = AGG.read_log_lines(logdir, skipped=skipped)
        err = capsys.readouterr().err
        assert len(lines) == 1, f"the readable sibling must still fold: {lines}"
        assert skipped == [str(locked)], f"the unreadable file must be counted: {skipped}"
        assert "access-2026-07-09T03-25-02.001.json" in err, f"and named on stderr: {err}"
        # A corrupt gz is a different case and stays a silent skip: it is the documented salvage
        # path, not an operational fault, and it must not become a nightly warning.
        (logdir / "access-2026-07-08T03-25-00.000.json.gz").write_text("not gzip", encoding="utf-8")
        quiet: list[str] = []
        AGG.read_log_lines(logdir, skipped=quiet)
        capsys.readouterr()
        assert quiet == [str(locked)], f"a corrupt archive is not an unreadable file: {quiet}"
    finally:
        locked.chmod(0o644)


def test_main_writes_the_archive_beside_stats_json_outside_the_served_tree(tmp_path, monkeypatch):
    """ARCHIVE LOCATION PIN. The archive must land in the gateway STATE dir beside stats.json and NOT
    anywhere under site-data, because everything under site-data is served to the public web and this
    file is the finest-grained record the pipeline holds. Its journal line must also report how many
    days it archived. FAILS IF the default path falls inside the served tree, if main() does not write
    it, or if a second run duplicates a day already in the file."""
    data = tmp_path / "data"
    logdir = data / "logs" / "caddy"
    state = data / "gateway" / "state"
    served = data / "site-data" / "current"
    logdir.mkdir(parents=True)
    state.mkdir(parents=True)
    served.mkdir(parents=True)
    (served / "manifest.json").write_text(_MANIFEST.read_text(encoding="utf-8"), encoding="utf-8")
    (served / "mtcat.json").write_text(_MTCAT.read_text(encoding="utf-8"), encoding="utf-8")
    (served / "build.json").write_text(json.dumps({"build_id": "abc123-7776900-2026-07-11"}),
                                       encoding="utf-8")
    (logdir / "access.json").write_text("\n".join([
        _line("/data/edi/sample-survey/Vulcan_A1.edi", "203.0.113.5", date="2026-07-09", size=100),
        _line("/data/catalogue.json", "1.2.3.0", date="2026-07-10"),
    ]) + "\n", encoding="utf-8")

    monkeypatch.setenv("AUSMT_DATA_DIR", str(data))
    monkeypatch.setenv("AUSMT_STATS_MANIFEST", str(served / "manifest.json"))
    monkeypatch.setenv("AUSMT_STATS_DBIP_CSV", str(_DBIP))
    monkeypatch.setenv("AUSMT_STATS_NOW", "2026-07-12T03:30:00Z")
    monkeypatch.delenv("AUSMT_STATS_FILE", raising=False)
    monkeypatch.delenv("AUSMT_STATS_DAILY_ARCHIVE", raising=False)
    assert AGG.main([]) == 0

    archive = state / "daily_archive.jsonl"
    assert archive.is_file(), f"main() must write the archive beside stats.json: {list(state.iterdir())}"
    assert (data / "site-data") not in archive.parents, "the archive must never sit in the served tree"
    rows = [json.loads(ln) for ln in archive.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert [r["date"] for r in rows] == ["2026-07-09", "2026-07-10"], rows
    assert rows[0]["by_collection"] == {"auslamp": {"downloads": 1, "bytes": 100}}
    assert all(r["served_build"] == "abc123-7776900-2026-07-11" for r in rows), \
        "the served tree names itself, so each line carries that name"
    assert _sweep_ip_or_ua(archive.read_text(encoding="utf-8")) == []

    # A second run folds no new day and must therefore append nothing.
    assert AGG.main([]) == 0
    assert archive.read_text(encoding="utf-8").count("\n") == 2, "append-only means appended ONCE"


def test_an_unwritable_archive_warns_and_still_lets_stats_json_land(tmp_path, monkeypatch, capsys):
    """ARCHIVE NEVER-RAISE PIN. The archive is a bonus record, not the fold. An archive path that
    cannot be written (a directory in its place, a read-only mount) must produce a loud note and leave
    stats.json exactly as the run found it, and exit non-zero so the timer shows it. FAILS IF the run
    raises, returns 0, or costs the stats write."""
    data = tmp_path / "data"
    logdir = data / "logs" / "caddy"
    state = data / "gateway" / "state"
    logdir.mkdir(parents=True)
    state.mkdir(parents=True)
    (logdir / "access.json").write_text(
        _line("/data/catalogue.json", "203.0.113.5") + "\n", encoding="utf-8")
    blocked = state / "daily_archive.jsonl"
    blocked.mkdir()                     # a DIRECTORY where the archive file should be

    monkeypatch.setenv("AUSMT_DATA_DIR", str(data))
    monkeypatch.setenv("AUSMT_STATS_MANIFEST", str(_MANIFEST))
    monkeypatch.setenv("AUSMT_STATS_DBIP_CSV", str(_DBIP))
    monkeypatch.setenv("AUSMT_STATS_FILE", str(state / "stats.json"))
    monkeypatch.setenv("AUSMT_STATS_NOW", "2026-07-12T03:30:00Z")
    monkeypatch.delenv("AUSMT_STATS_DAILY_ARCHIVE", raising=False)

    assert AGG.main([]) == 1
    err = capsys.readouterr().err
    assert "daily archive" in err, f"the failure must be loud: {err}"
    doc = json.loads((state / "stats.json").read_text(encoding="utf-8"))
    assert doc["totals"]["visits"] == 1, "stats.json still lands in full"


def _gateway_sources() -> list[Path]:
    gateway = _REPO / "gateway"
    assert gateway.is_dir(), "this pin runs from a full checkout, never skipped"
    return sorted(gateway.rglob("*.py")) + sorted((gateway / "static").glob("*.js"))


def test_nothing_in_the_gateway_reads_the_daily_archive():
    """NEVER-SERVED PIN. The archive is written by the host timer and read by NOTHING: no gateway
    route, no render path, no export, no browser script. It holds the finest-grained record in the
    pipeline precisely because nothing consumes it, so a reference to it from the serving stack is the
    change that must be caught here rather than in review. The one exception is the count-free date
    archive_through, which the fold writes into stats.json and only the Usage page renderer may read;
    the Usage page test file may name it too, to write it into a fixture. FAILS IF any gateway Python
    source, test or served script names the archive file, its setting or a .jsonl file, or if any
    gateway file other than usagepage.py and its test names archive_through."""
    sources = _gateway_sources()
    assert any(p.suffix == ".js" for p in sources), "the served scripts are scanned too"
    offenders = []
    for p in sources:
        text = p.read_text(encoding="utf-8", errors="replace")
        for token in ("daily_archive", "AUSMT_STATS_DAILY_ARCHIVE", ".jsonl"):
            if token in text:
                offenders.append(f"{p.relative_to(_REPO)}: {token}")
        if "archive_through" in text and p.relative_to(_REPO).as_posix() not in (
                "gateway/usagepage.py", "gateway/tests/test_usage_page.py"):
            offenders.append(f"{p.relative_to(_REPO)}: archive_through")
    assert offenders == [], f"the gateway must not read the daily archive: {offenders}"


# --------------------------------------------------------------------------------------------------
# archive_through: the last fold watermark the archive is known to hold, written into stats.json so
# the Usage page can warn when the permanent record has fallen behind. It is a date, never a count.
# --------------------------------------------------------------------------------------------------
_ISO_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _archive_env(tmp_path, monkeypatch, days: tuple[str, ...]) -> Path:
    """A data dir whose live log holds one download and one visit on each of `days`; returns the
    state dir. The archive takes its default path beside stats.json."""
    data = tmp_path / "data"
    logdir = data / "logs" / "caddy"
    state = data / "gateway" / "state"
    logdir.mkdir(parents=True, exist_ok=True)
    state.mkdir(parents=True, exist_ok=True)
    _archive_log(tmp_path, days)
    monkeypatch.setenv("AUSMT_DATA_DIR", str(data))
    monkeypatch.setenv("AUSMT_STATS_MANIFEST", str(_MANIFEST))
    monkeypatch.setenv("AUSMT_STATS_DBIP_CSV", str(_DBIP))
    monkeypatch.setenv("AUSMT_STATS_FILE", str(state / "stats.json"))
    monkeypatch.delenv("AUSMT_STATS_DAILY_ARCHIVE", raising=False)
    monkeypatch.delenv("AUSMT_STATS_DAILY_KEEP", raising=False)
    monkeypatch.delenv("AUSMT_STATS_LABELS_FROM", raising=False)
    return state


def _archive_log(tmp_path, days: tuple[str, ...]) -> None:
    (tmp_path / "data" / "logs" / "caddy" / "access.json").write_text("".join(
        _line("/data/edi/sample-survey/Vulcan_A1.edi", "203.0.113.5", date=d) + "\n"
        + _line("/data/catalogue.json", "198.51.100.0", date=d) + "\n" for d in days),
        encoding="utf-8")


def _fold_at(monkeypatch, state: Path, now: str, *, code: int = 0) -> dict:
    monkeypatch.setenv("AUSMT_STATS_NOW", now)
    assert AGG.main([]) == code
    return json.loads((state / "stats.json").read_text(encoding="utf-8"))


def _archived_dates(state: Path) -> list[str]:
    text = (state / "daily_archive.jsonl").read_text(encoding="utf-8")
    return [json.loads(ln)["date"] for ln in text.splitlines() if ln.strip()]


def test_archive_through_follows_a_successful_append(tmp_path, monkeypatch, capsys):
    """When every newly folded day lands in the archive, archive_through is the new fold watermark,
    and the journal line names it. FAILS IF the date is missing, lags the watermark after a complete
    append, or is left out of the journal."""
    state = _archive_env(tmp_path, monkeypatch, ("2026-07-09", "2026-07-10"))
    doc = _fold_at(monkeypatch, state, "2026-07-12T03:30:00Z")
    assert doc["last_folded_date"] == "2026-07-11"
    assert doc["archive_through"] == "2026-07-11"
    assert _archived_dates(state) == ["2026-07-09", "2026-07-10"]
    assert "archive_through=2026-07-11" in capsys.readouterr().err

    _archive_log(tmp_path, ("2026-07-09", "2026-07-10", "2026-07-12"))
    doc = _fold_at(monkeypatch, state, "2026-07-14T03:30:00Z")
    assert doc["last_folded_date"] == "2026-07-13"
    assert doc["archive_through"] == "2026-07-13"
    assert _archived_dates(state) == ["2026-07-09", "2026-07-10", "2026-07-12"]
    assert "archive_through=2026-07-13" in capsys.readouterr().err


def test_archive_through_never_passes_a_partial_append():
    """archive_through moves only when every offered day landed in the archive, so a partial append
    leaves the carried date however many lines did land. FAILS IF any landed line is enough to move
    it past days that are not in the archive."""
    step = AGG._next_archive_through
    assert step("2026-07-10", "2026-07-10", "2026-07-13", archived=1, offered=2) == "2026-07-10"
    assert step("2026-07-10", "2026-07-10", "2026-07-13", archived=2, offered=3) == "2026-07-10"
    assert step(None, None, "2026-07-13", archived=1, offered=2) is None
    assert step("2026-07-10", "2026-07-10", "2026-07-13", archived=2, offered=2) == "2026-07-13"


def test_archive_through_stays_put_when_the_append_fails(tmp_path, monkeypatch, capsys):
    """A failed append leaves archive_through where it was, so the page can say the archive is behind.
    A failed second stats write leaves the older date on disk, the conservative direction. FAILS IF a
    failed append moves the date, or a failed second write costs the run or the first write."""
    state = _archive_env(tmp_path, monkeypatch, ("2026-07-09",))
    assert _fold_at(monkeypatch, state, "2026-07-10T03:30:00Z")["archive_through"] == "2026-07-09"

    (state / "daily_archive.jsonl").unlink()
    (state / "daily_archive.jsonl").mkdir()           # a directory in the archive's place
    _archive_log(tmp_path, ("2026-07-09", "2026-07-10", "2026-07-11"))
    doc = _fold_at(monkeypatch, state, "2026-07-12T03:30:00Z", code=1)
    assert doc["last_folded_date"] == "2026-07-11"
    assert doc["archive_through"] == "2026-07-09", "a failed append must not move the date"
    err = capsys.readouterr().err
    assert "daily archive" in err and "archive_through=2026-07-09" in err

    (state / "daily_archive.jsonl").rmdir()
    real_write = AGG.write_stats_atomic
    calls = []

    def second_write_fails(path, stats):
        calls.append(stats.get("archive_through"))
        if len(calls) > 1:
            raise OSError("no space left on device")
        real_write(path, stats)

    monkeypatch.setattr(AGG, "write_stats_atomic", second_write_fails)
    _archive_log(tmp_path, ("2026-07-12",))
    doc = _fold_at(monkeypatch, state, "2026-07-13T03:30:00Z", code=1)
    assert calls == ["2026-07-09", "2026-07-12"], calls
    assert doc["last_folded_date"] == "2026-07-12"
    assert doc["archive_through"] == "2026-07-09", "the file keeps the older date"
    assert _archived_dates(state) == ["2026-07-12"]
    err = capsys.readouterr().err
    assert "aborted" not in err and "archive_through=2026-07-09" in err, err


def test_archive_through_on_an_empty_run_advances_only_when_current(tmp_path, monkeypatch):
    """A run that folds days with no traffic has nothing to append. archive_through then moves to the
    new watermark only when it already stood at the old one; an archive that was behind stays behind.
    A run that folds no day at all writes nothing new. FAILS IF an empty run lets a behind archive look
    current, or leaves a current archive looking behind."""
    state = _archive_env(tmp_path, monkeypatch, ("2026-07-09",))
    assert _fold_at(monkeypatch, state, "2026-07-10T03:30:00Z")["archive_through"] == "2026-07-09"
    doc = _fold_at(monkeypatch, state, "2026-07-14T03:30:00Z")
    assert doc["last_folded_date"] == "2026-07-13"
    assert doc["archive_through"] == "2026-07-13", "a quiet run keeps a current archive current"
    assert _archived_dates(state) == ["2026-07-09"]
    assert _fold_at(monkeypatch, state, "2026-07-14T09:00:00Z")["archive_through"] == "2026-07-13"

    behind = json.loads((state / "stats.json").read_text(encoding="utf-8"))
    behind["archive_through"] = "2026-07-11"
    (state / "stats.json").write_text(json.dumps(behind), encoding="utf-8")
    doc = _fold_at(monkeypatch, state, "2026-07-16T03:30:00Z")
    assert doc["last_folded_date"] == "2026-07-15"
    assert doc["archive_through"] == "2026-07-11", "a behind archive stays behind on a quiet run"


def test_archive_through_is_a_date_and_nothing_else(tmp_path, monkeypatch):
    """archive_through is an ISO day or absent. A prior file carrying anything else under that name
    has it dropped rather than carried, and the fold never writes a count, a list or a timestamp there.
    FAILS IF a malformed value survives a fold, or a written value is not a bare ISO day."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    good = AGG.aggregate(None, [], rmap, geoip, _RUN)
    good["archive_through"] = "2026-07-09"
    assert AGG.aggregate(good, [], rmap, geoip, _RUN)["archive_through"] == "2026-07-09"
    for bad in (5, None, "", "yes", "2026-7-09", "2026-13-01", "2026-07-09T00:00:00Z",
                ["2026-07-09"], {"date": "2026-07-09"}):
        prior = AGG.aggregate(None, [], rmap, geoip, _RUN)
        prior["archive_through"] = bad
        assert "archive_through" not in AGG.aggregate(prior, [], rmap, geoip, _RUN), bad
    assert "archive_through" not in AGG._empty_stats()

    state = _archive_env(tmp_path, monkeypatch, ("2026-07-09", "2026-07-10"))
    doc = _fold_at(monkeypatch, state, "2026-07-12T03:30:00Z")
    assert isinstance(doc["archive_through"], str) and _ISO_DAY.match(doc["archive_through"])


def test_an_old_file_without_archive_through_gains_it_only_on_a_successful_append(tmp_path,
                                                                                   monkeypatch):
    """A stats.json written before archive_through existed says nothing about the archive, so a quiet
    run must not claim the archive is current; the first complete append is what stamps the date.
    FAILS IF an old file gains the date without an append, or does not gain it after one."""
    state = _archive_env(tmp_path, monkeypatch, ("2026-07-09",))
    doc = _fold_at(monkeypatch, state, "2026-07-10T03:30:00Z")
    doc.pop("archive_through")
    (state / "stats.json").write_text(json.dumps(doc), encoding="utf-8")

    doc = _fold_at(monkeypatch, state, "2026-07-12T03:30:00Z")
    assert doc["last_folded_date"] == "2026-07-11"
    assert "archive_through" not in doc, "a quiet run on an old file says nothing about the archive"

    _archive_log(tmp_path, ("2026-07-12",))
    doc = _fold_at(monkeypatch, state, "2026-07-13T03:30:00Z")
    assert doc["archive_through"] == "2026-07-12"


def test_labels_configured_from_is_stamped_from_the_setting(tmp_path, monkeypatch):
    """labels_configured_from is the configured label start date, written on every run whose
    AUSMT_STATS_LABELS_FROM is valid, including a month not yet reached. Unset or invalid, the key is
    absent, and it is never carried from a previous file, so removing the setting removes it. It is a
    date, never a count. FAILS IF a valid setting is not stamped, an unset or invalid one leaves the
    key, or the pure fold writes it on its own."""
    state = _archive_env(tmp_path, monkeypatch, ("2026-07-09",))
    monkeypatch.setenv("AUSMT_STATS_LABELS_FROM", "2026-09-01")
    doc = _fold_at(monkeypatch, state, "2026-07-10T03:30:00Z")
    assert doc["labels_configured_from"] == "2026-09-01"
    assert "labels_since" not in doc, "a month not yet reached labels nothing"

    monkeypatch.setenv("AUSMT_STATS_LABELS_FROM", "2026-07-01")
    assert _fold_at(monkeypatch, state, "2026-07-11T03:30:00Z")["labels_configured_from"] == \
        "2026-07-01"

    for bad in ("2026-09-02", "2026-9-01", "yes", "   "):
        monkeypatch.setenv("AUSMT_STATS_LABELS_FROM", bad)
        assert "labels_configured_from" not in _fold_at(monkeypatch, state, "2026-07-11T09:00:00Z"), bad
    monkeypatch.setenv("AUSMT_STATS_LABELS_FROM", "2026-07-01")
    _fold_at(monkeypatch, state, "2026-07-11T09:00:00Z")
    monkeypatch.delenv("AUSMT_STATS_LABELS_FROM")
    assert "labels_configured_from" not in _fold_at(monkeypatch, state, "2026-07-11T09:00:00Z")

    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    prior = AGG.aggregate(None, [], rmap, AGG.GeoIP.load(_DBIP), _RUN)
    prior["labels_configured_from"] = "2026-07-01"
    for labels_from in (None, "2026-07-01"):
        out = AGG.aggregate(prior, [], rmap, AGG.GeoIP.load(_DBIP), _RUN, labels_from=labels_from)
        assert "labels_configured_from" not in out, labels_from


def test_a_new_archive_file_is_group_writable(tmp_path, monkeypatch):
    """An archive file the fold creates is mode 0664 whatever the umask, so the fold account and the
    state dir's group can both keep appending to it. FAILS IF a new file has any other mode."""
    old_umask = os.umask(0o077)
    try:
        state = _archive_env(tmp_path, monkeypatch, ("2026-07-09",))
        _fold_at(monkeypatch, state, "2026-07-10T03:30:00Z")
    finally:
        os.umask(old_umask)
    assert stat.S_IMODE((state / "daily_archive.jsonl").stat().st_mode) == 0o664

    direct = tmp_path / "direct.jsonl"
    assert AGG.append_daily_archive(direct, [{"date": "2026-07-09"}]) == 1
    assert stat.S_IMODE(direct.stat().st_mode) == 0o664


def test_an_existing_archive_keeps_its_mode(tmp_path, monkeypatch):
    """The fold never changes the mode of an archive file that already exists; it only appends.
    FAILS IF an append to an existing file changes its mode or rewrites its earlier lines."""
    state = _archive_env(tmp_path, monkeypatch, ("2026-07-09",))
    archive = state / "daily_archive.jsonl"
    archive.write_text('{"date": "2026-07-01"}\n', encoding="utf-8")
    os.chmod(archive, 0o640)
    _fold_at(monkeypatch, state, "2026-07-10T03:30:00Z")
    assert stat.S_IMODE(archive.stat().st_mode) == 0o640
    assert _archived_dates(state) == ["2026-07-01", "2026-07-09"]


# --------------------------------------------------------------------------------------------------
# Pulled log copies expire. The front-door copies the box pulls are kept only as long as the stated
# raw-log retention, and a copy is never removed while it may hold a line the fold has not passed.
# --------------------------------------------------------------------------------------------------
_EXPIRY_NOW = "2026-07-14T03:30:00Z"


def _epoch(stamp: str) -> float:
    return dt.datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(
        tzinfo=dt.timezone.utc).timestamp()


def _aged(path: Path, stamp: str, text: str | None = None) -> Path:
    """`path` written with `text` (kept as it is when None) and its modification time set to `stamp`."""
    if text is not None:
        path.write_text(text, encoding="utf-8")
    os.utime(path, (_epoch(stamp), _epoch(stamp)))
    return path


def _expiry_env(tmp_path, monkeypatch) -> tuple[Path, Path]:
    state = _archive_env(tmp_path, monkeypatch, ("2026-07-09",))
    monkeypatch.delenv("AUSMT_STATS_LOG_RETAIN_DAYS", raising=False)
    return state, state.parent.parent / "logs" / "caddy"


def _journal(err: str) -> str:
    lines = [ln for ln in err.splitlines() if ln.startswith("aggregate_stats: folded up to")]
    assert len(lines) == 1, err
    return lines[0]


def test_pulled_frontdoor_copies_expire_after_the_fold(tmp_path, monkeypatch, capsys):
    """A pulled front-door roll, plain or gzipped, and a renamed retired-host copy are removed once
    their modification time is more than seven days before the run, after their lines have been
    folded. A younger roll stays. The journal counts the removals and names no file and no address.
    FAILS IF an old copy survives, a young one goes, an expired copy's lines are not counted, or the
    journal names a file."""
    state, logdir = _expiry_env(tmp_path, monkeypatch)
    old_roll = _aged(logdir / "access-frontdoor-2026-07-03T00-00-00.000.json", "2026-07-03T00:00:00Z",
                     _line("/data/edi/sample-survey/Vulcan_A1.edi", "203.0.113.5", date="2026-07-02")
                     + "\n")
    old_gz = logdir / "access-frontdoor-2026-07-02T00-00-00.000-size.json.gz"
    with gzip.open(old_gz, "wt", encoding="utf-8") as fh:
        fh.write(_line("/data/catalogue.json", "198.51.100.0", date="2026-07-01") + "\n")
    _aged(old_gz, "2026-07-02T06:00:00Z")
    retired = _aged(logdir / "access-frontdoor-ausmt-test.json", "2026-07-04T00:00:00Z", "")
    young = _aged(logdir / "access-frontdoor-2026-07-08T00-00-00.000.json", "2026-07-08T00:00:00Z", "")

    doc = _fold_at(monkeypatch, state, _EXPIRY_NOW)
    assert doc["last_folded_date"] == "2026-07-13"
    assert doc["totals"]["downloads"] == 2 and doc["totals"]["visits"] == 2, doc["totals"]
    for gone in (old_roll, old_gz, retired):
        assert not os.path.lexists(gone), gone.name
    assert young.is_file()
    journal = _journal(capsys.readouterr().err)
    assert re.search(r"(?:^|\s)logs_expired=3(?:\s|$)", journal), journal
    assert "logs_expire_failed" not in journal
    assert "access-frontdoor" not in journal and not _IPV4_RE.search(journal), journal


def test_the_live_log_and_the_box_listener_logs_never_expire(tmp_path, monkeypatch, capsys):
    """The live access-frontdoor.json, the box listener's access.json and its own rolls, and any file
    not named with the access-frontdoor prefix and a hyphen, are never removed whatever their age. FAILS IF the
    expiry considers any name outside the pulled-copy family."""
    state, logdir = _expiry_env(tmp_path, monkeypatch)
    ancient = "2020-01-01T00:00:00Z"
    kept = [_aged(logdir / "access.json", ancient)]
    for name in ("access-frontdoor.json", "access-frontdoor.json.gz", "access-frontdoor_old.json",
                 "access-2026-01-01T00-00-00.000.json", "access-2026-01-01T00-00-00.000-size.json.gz",
                 "access-salvage.json", "access.log", "frontdoor-access-frontdoor-x.json"):
        kept.append(_aged(logdir / name, ancient, ""))
    _fold_at(monkeypatch, state, _EXPIRY_NOW)
    assert [p.name for p in kept if not p.is_file()] == []
    assert re.search(r"(?:^|\s)logs_expired=0(?:\s|$)", _journal(capsys.readouterr().err))


def test_a_stalled_watermark_expires_nothing_later_than_it(tmp_path):
    """A copy is removed only when its modification time is before 00:00 UTC of the day after the
    fold watermark, so a stalled fold can never lose a line it has not passed, however old the copy.
    With no usable watermark nothing is removed. FAILS IF a copy written after the watermark day goes,
    or one written on or before it stays."""
    logdir = tmp_path / "logs"
    logdir.mkdir()
    run = dt.datetime(2026, 7, 20, 3, 30, tzinfo=dt.timezone.utc)
    passed = _aged(logdir / "access-frontdoor-a.json", "2026-07-01T23:59:59Z", "")
    boundary = _aged(logdir / "access-frontdoor-b.json", "2026-07-02T00:00:00Z", "")
    later = _aged(logdir / "access-frontdoor-c.json", "2026-07-05T00:00:00Z", "")
    for watermark in (None, "", "2026-07", "2026-02-30", 20260701):
        assert AGG.expire_pulled_logs(logdir, run, watermark, 7) == (0, 0), watermark
    assert AGG.expire_pulled_logs(logdir, run, "2026-07-01", 7) == (1, 0)
    assert not passed.exists() and boundary.is_file() and later.is_file()
    assert AGG.expire_pulled_logs(logdir, run, "2026-07-12", 7) == (2, 0)
    assert list(logdir.iterdir()) == []


def test_a_link_or_directory_with_a_matching_name_is_left(tmp_path, monkeypatch, capsys):
    """Only regular files expire. A symbolic link named like a pulled roll, its target, and a
    directory named like one are left whatever their age. FAILS IF the expiry follows a link,
    removes a link, or touches a directory."""
    state, logdir = _expiry_env(tmp_path, monkeypatch)
    ancient = "2020-01-01T00:00:00Z"
    target = _aged(tmp_path / "elsewhere.json", ancient, "")
    link = logdir / "access-frontdoor-2026-07-01T00-00-00.000.json"
    link.symlink_to(target)
    os.utime(link, (_epoch(ancient), _epoch(ancient)), follow_symlinks=False)
    folder = logdir / "access-frontdoor-2026-07-02T00-00-00.000.json"
    folder.mkdir()
    _aged(folder, ancient)
    _fold_at(monkeypatch, state, _EXPIRY_NOW)
    assert link.is_symlink() and target.is_file() and folder.is_dir()
    assert re.search(r"(?:^|\s)logs_expired=0(?:\s|$)", _journal(capsys.readouterr().err))


def test_the_retain_setting_zero_disables_and_an_invalid_value_reads_as_seven(tmp_path, monkeypatch,
                                                                              capsys):
    """AUSMT_STATS_LOG_RETAIN_DAYS is a whole number of days. 0 disables expiry; a larger value keeps
    copies longer; anything that is not a whole number of zero or more reads as the default of seven.
    FAILS IF 0 removes a file, a longer setting is ignored, or an invalid value disables expiry or
    changes the window."""
    state, logdir = _expiry_env(tmp_path, monkeypatch)
    ten = logdir / "access-frontdoor-ten.json"
    five = logdir / "access-frontdoor-five.json"

    def lay():
        _aged(ten, "2026-07-04T03:00:00Z", "")
        _aged(five, "2026-07-09T03:00:00Z", "")

    lay()
    monkeypatch.setenv("AUSMT_STATS_LOG_RETAIN_DAYS", "0")
    _fold_at(monkeypatch, state, _EXPIRY_NOW)
    assert ten.is_file() and five.is_file()
    monkeypatch.setenv("AUSMT_STATS_LOG_RETAIN_DAYS", "30")
    _fold_at(monkeypatch, state, _EXPIRY_NOW)
    assert ten.is_file() and five.is_file()
    capsys.readouterr()
    for bad in ("seven", "-3", "1.5", " "):
        lay()
        monkeypatch.setenv("AUSMT_STATS_LOG_RETAIN_DAYS", bad)
        _fold_at(monkeypatch, state, _EXPIRY_NOW)
        assert not ten.exists() and five.is_file(), bad
        assert re.search(r"(?:^|\s)logs_expired=1(?:\s|$)", _journal(capsys.readouterr().err)), bad
    assert AGG._log_retain_days(None) == AGG._log_retain_days("") == 7
    assert AGG._log_retain_days("0") == 0 and AGG._log_retain_days(" 3 ") == 3


def test_an_unwritable_log_dir_is_tolerated(tmp_path, monkeypatch, capsys):
    """A removal that fails is counted, the fold still writes stats.json, the exit code says that raw
    copies are past their retention, and the journal carries logs_expire_failed with no file name.
    FAILS IF the failure raises, aborts the fold, goes uncounted, exits 0, or names the file."""
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        import pytest
        pytest.skip("root can remove from a read-only directory, so the failure cannot be staged")
    state, logdir = _expiry_env(tmp_path, monkeypatch)
    old = _aged(logdir / "access-frontdoor-2026-07-01T00-00-00.000.json", "2026-07-01T00:00:00Z", "")
    os.chmod(logdir, 0o555)
    try:
        doc = _fold_at(monkeypatch, state, _EXPIRY_NOW, code=1)
    finally:
        os.chmod(logdir, 0o755)
    assert doc["last_folded_date"] == "2026-07-13"
    assert old.is_file()
    journal = _journal(capsys.readouterr().err)
    assert re.search(r"(?:^|\s)logs_expired=0 logs_expire_failed=1(?:\s|$)", journal), journal
    assert "access-frontdoor" not in journal


def test_logs_expire_only_after_stats_json_lands(tmp_path, monkeypatch):
    """The expiry runs only after stats.json has been written, so a fold that could not record its
    progress keeps every log it read. FAILS IF a failed stats write or a missing state dir still
    removes a copy."""
    state, logdir = _expiry_env(tmp_path, monkeypatch)
    old = _aged(logdir / "access-frontdoor-2026-07-01T00-00-00.000.json", "2026-07-01T00:00:00Z", "")
    monkeypatch.setenv("AUSMT_STATS_NOW", _EXPIRY_NOW)

    def refuse(path, stats):
        raise OSError("read-only file system")

    with monkeypatch.context() as m:
        m.setattr(AGG, "write_stats_atomic", refuse)
        assert AGG.main([]) == 1
    assert old.is_file() and not (state / "stats.json").exists()

    state.rmdir()
    assert AGG.main([]) == 1
    assert old.is_file()


# ==================================================================================================
# COUNTRY-CLASS DETAIL and the PER-SURVEY KIND SPLIT.
#
# The AU state table already answers "what did this place DO" -- downloads, visits, API requests and
# bytes -- while the country table beside it answered only "how many requests". Every country now
# carries the same four-column breakdown, at the SAME two grains the state detail uses (cumulative and
# calendar month) and NOWHERE ELSE: a named country on a named day is the smaller cell, and the
# small-cell argument that keeps the state detail off the daily grain keeps this off it too.
#
# The per-survey rows gain the split the format/kind maps already carried globally: how many of a
# survey's downloads were single-station files and how many were whole-survey packages.
# ==================================================================================================
_US = "198.51.100.0"        # country US
_UNRESOLVED = "8.8.8.0"     # in no range of the country fixture -> the 'unknown' code


def _country_class_lines():
    """One window touching every request class against three real countries and the unknown code."""
    return [
        _line("/data/edi/sample-survey/Vulcan_A1.edi", _AU_NSW, size=100),
        _line("/data/bundles/sample-survey-tf.h5", _AU_NSW, size=900),
        _line("/data/catalogue.json", _AU_NSW),
        _line("/data/mtcat.schema.json", _US),
        _line("/data/edi/sample-survey/Vulcan_A2.edi", _US, size=7),
        _line("/data/catalogue.json", _NZ),
        _line("/data/catalogue.json", _UNRESOLVED),
    ]


def test_country_rows_carry_downloads_visits_api_and_volume_beside_the_request_count():
    """COUNTRY DETAIL PIN. "Requests from Germany" is not what a custodian conversation asks; it asks
    how much was DOWNLOADED from there and how many bytes that was. A parallel by_country_detail map
    must record downloads, visits, API requests and bytes per country, at the cumulative and month
    grains, for every country the fold sees including the unresolved `unknown` code. FAILS IF the
    detail is absent, if a metric lands in the wrong column, if bytes are credited to a non-download
    class, if the two grains disagree, or if the combined `countries` map the AU-state reconciliation
    depends on is disturbed."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    stats = AGG.aggregate(None, _country_class_lines(), rmap, geoip, _RUN)
    detail = stats["by_country_detail"]
    assert detail["AU"] == {"downloads": 2, "visits": 1, "api": 0, "bytes": 1000}
    assert detail["US"] == {"downloads": 1, "visits": 0, "api": 1, "bytes": 7}
    assert detail["NZ"] == {"downloads": 0, "visits": 1, "api": 0, "bytes": 0}
    assert detail["unknown"] == {"downloads": 0, "visits": 1, "api": 0, "bytes": 0}
    assert stats["monthly"][0]["by_country_detail"] == detail, \
        "the month grain must agree with the cumulative one over a single-month window"
    # The COMBINED map is untouched: it is what the AU state rows reconcile against, and the detail is
    # a breakdown of exactly those same requests, never an additional measurement.
    assert stats["countries"] == {"AU": 3, "US": 2, "NZ": 1, "unknown": 1}
    for code, row in detail.items():
        assert row["downloads"] + row["visits"] + row["api"] == stats["countries"][code], code


def test_country_detail_needs_no_state_table_and_covers_countries_with_no_state_grain():
    """COUNTRY DETAIL SCOPE PIN. The state detail is conditional on the OPTIONAL AU state table; the
    country detail is not, because the country lookup is the fold's own and every counted request
    already resolves through it. A box with no state table must still get the full country breakdown.
    FAILS IF the country detail is gated on the state table, or if a non-AU country is denied one."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    without = AGG.aggregate(None, _country_class_lines(), rmap, geoip, _RUN)
    states = AGG.AuStates.load(_AU_STATES_CSV)
    with_table = AGG.aggregate(None, _country_class_lines(), rmap, geoip, _RUN, au_states=states)
    assert without["by_state"] == {} and without["by_state_detail"] == {}
    assert without["by_country_detail"] == with_table["by_country_detail"], \
        "the state table must change nothing about the country breakdown"
    assert with_table["by_state_detail"]["NSW"] == {"downloads": 2, "visits": 1, "api": 0,
                                                    "bytes": 1000}


def test_country_detail_is_forward_only_and_never_reaches_a_day_row():
    """COUNTRY DETAIL SEAM PIN. The detail map is a new dimension and obeys every rule its siblings do:
    it starts at the fold that first wrote it, no earlier month gains it, and it exists at the
    cumulative and month grains ONLY. A day-by-country cell is a smaller cell than the day-by-state one
    already excluded. FAILS IF an older file cannot be read, if an earlier month is backfilled, or if
    a day row gains country detail."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    run1 = dt.datetime(2026, 6, 2, 3, 30, tzinfo=dt.timezone.utc)
    run2 = dt.datetime(2026, 7, 12, 3, 30, tzinfo=dt.timezone.utc)
    s1 = AGG.aggregate(None, [_line("/data/catalogue.json", _AU_NSW, date="2026-06-01")],
                       rmap, geoip, run1)
    # A file written before the country detail existed, read back off disk.
    s1.pop("by_country_detail", None)
    for m in s1["monthly"]:
        m.pop("by_country_detail", None)
    s1 = json.loads(json.dumps(s1))

    s2 = AGG.aggregate(s1, [_line("/data/edi/sample-survey/Vulcan_A1.edi", _NZ, date="2026-07-10",
                                  size=42)], rmap, geoip, run2)
    months = {m["month"]: m for m in s2["monthly"]}
    assert months["2026-06"]["by_country_detail"] == {}, "an earlier month must not be backfilled"
    assert months["2026-06"]["countries"] == {"AU": 1}, "its combined country map is untouched"
    assert months["2026-07"]["by_country_detail"] == {
        "NZ": {"downloads": 1, "visits": 0, "api": 0, "bytes": 42}}
    assert s2["by_country_detail"] == {"NZ": {"downloads": 1, "visits": 0, "api": 0, "bytes": 42}}
    assert s2["countries"] == {"AU": 1, "NZ": 1}, "the cumulative combined map still covers both"
    for day in s2["daily"]:
        assert "countries" not in day and "by_country_detail" not in day, day


def test_each_survey_splits_its_downloads_into_station_files_and_whole_survey_bundles():
    """PER-SURVEY KIND PIN. The station-file vs survey-bundle split existed only as a GLOBAL counter,
    so "was this survey pulled file by file or taken whole" was unanswerable per survey -- which is the
    form the question actually takes. Each survey row must carry the split at the cumulative and month
    grains and in the daily archive, and a de-duplicated repeat must not bump it. FAILS IF the split is
    absent, if a bundle is counted as a file, if the grains disagree, or if the dedupe leaks into it."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    lines = [
        _line("/data/edi/sample-survey/Vulcan_A1.edi", _AU_NSW, size=100),
        _line("/data/xml/sample-survey/A2.xml", _NZ, size=200),
        _line("/data/bundles/sample-survey-tf.h5", _NZ, size=900),
        # The same network fetching the same file again on the same day: bytes sum, nothing counts.
        _line("/data/edi/sample-survey/Vulcan_A1.edi", _AU_NSW, size=50),
    ]
    rows: list[dict] = []
    stats = AGG.aggregate(None, lines, rmap, geoip, _RUN, archive_out=rows)
    row = stats["downloads"]["by_survey"]["CI Sample Survey"]
    assert row["downloads"] == 3 and row["bytes"] == 1250
    assert (row["files"], row["bundles"]) == (2, 1), row
    month = stats["monthly"][0]["surveys"]["CI Sample Survey"]
    assert (month["files"], month["bundles"]) == (2, 1), month
    # The archive's own per-survey row carries it too: it is a NON-GEO day fact, exactly the kind of
    # detail the archive exists to keep once the daily window has dropped the day it came from.
    assert rows[0]["by_survey"]["CI Sample Survey"] == {"downloads": 3, "bytes": 1250,
                                                        "files": 2, "bundles": 1}
    assert stats["downloads"]["by_kind"] == {"file": 2, "bundle": 1}, "the global split is unchanged"


def test_a_survey_map_written_before_the_kind_split_reads_back_and_starts_accruing():
    """PER-SURVEY KIND MIGRATION PIN. by_survey has migrated twice already (a bare int to
    {downloads, bytes}, then the country list); the kind split is the fourth shape and must be just as
    tolerant. An older row reads back with an EMPTY split -- files and bundles both zero beside a real
    download count -- and starts accruing, so the screen can tell "not measured" from "measured and
    none". FAILS IF an older survey map raises, loses its counts, or claims a split it never took."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    prior = {"schema": 2, "last_folded_date": "2026-07-09", "monthly": [], "detail_since": None,
             "totals": {"downloads": 4, "visits": 0, "download_bytes": 40, "unattributed": 0,
                        "api_requests": 0},
             "downloads": {"by_format": {"edi": 4}, "by_kind": {"file": 4}, "by_dataset": {},
                           "by_survey": {"CI Sample Survey": {"downloads": 4, "bytes": 40,
                                                              "countries": ["AU"]}}},
             "countries": {"AU": 4}, "daily": []}
    carried = AGG.aggregate(prior, [], rmap, geoip, _RUN)["downloads"]["by_survey"]["CI Sample Survey"]
    assert carried == {"downloads": 4, "bytes": 40, "countries": ["AU"], "files": 0, "bundles": 0}, \
        "an older row keeps every figure it had and takes an empty, not a fabricated, split"
    after = AGG.aggregate(prior, [_line("/data/bundles/sample-survey-tf.h5", _AU_NSW,
                                        date="2026-07-10", size=5)], rmap, geoip, _RUN)
    row = after["downloads"]["by_survey"]["CI Sample Survey"]
    assert row["downloads"] == 5 and row["bytes"] == 45
    assert (row["files"], row["bundles"]) == (0, 1), \
        "only downloads folded with the split in place appear in it; the earlier four are not guessed"


# ==================================================================================================
# The BULK-EXPORT LABEL.
#
# The portal's multi-file export marks its OWN file fetches with a query flag (sel=bulk), so the fold
# can tell a drag-selected bulk export from a single station download. It is a label on a request that
# already happens: no new request, no beacon, no identity. These pins hold the four properties that
# make the label mean something:
#   * it is read from the RAW request line, BEFORE the query strip that produces the attribution path;
#   * the dedupe key stays the query-stripped path, so one file fetched with and without the flag is
#     still ONE download;
#   * a deduped download counts as bulk if ANY of its requests that day carried the flag, whichever
#     order they arrived in;
#   * the export-event count is distinct (network, day) pairs, held in memory for the fold exactly like
#     networks_seen and never persisted per network.
# ==================================================================================================
_BULK = "?sel=bulk"


def test_the_bulk_flag_is_read_from_the_raw_line_before_the_query_is_stripped():
    """FLAG READ PIN. The attribution path is the query-STRIPPED one, and it has to stay that way or a
    flagged fetch would attribute to a different dataset than the same file fetched plainly. So the
    flag must be read from the RAW uri first and handed on beside the stripped path. FAILS IF the flag
    is invisible to the parser, if reading it disturbs the path, or if a query that merely mentions the
    token in another parameter is accepted."""
    plain = AGG.parse_caddy_line(_line("/data/edi/sample-survey/Vulcan_A1.edi", _AU_NSW))
    flagged = AGG.parse_caddy_line(_line("/data/edi/sample-survey/Vulcan_A1.edi" + _BULK, _AU_NSW))
    assert plain["path"] == flagged["path"] == "/data/edi/sample-survey/Vulcan_A1.edi", \
        "the flag must never reach the path the manifest is looked up by"
    assert plain["bulk"] is False and flagged["bulk"] is True
    # Other query strings are not the label, and neither is the token buried in another parameter.
    for uri in ("/data/edi/sample-survey/Vulcan_A1.edi?v=2",
                "/data/edi/sample-survey/Vulcan_A1.edi?ref=sel=bulk",
                "/data/edi/sample-survey/Vulcan_A1.edi?sel=single"):
        assert AGG.parse_caddy_line(_line(uri, _AU_NSW))["bulk"] is False, uri
    # It survives a companion parameter on either side of it.
    for uri in ("/data/edi/sample-survey/Vulcan_A1.edi?sel=bulk&v=2",
                "/data/edi/sample-survey/Vulcan_A1.edi?v=2&sel=bulk"):
        assert AGG.parse_caddy_line(_line(uri, _AU_NSW))["bulk"] is True, uri


def test_the_same_file_with_and_without_the_flag_is_still_one_download():
    """DEDUPE PIN. The within-day dedupe key is the query-stripped path, and adding a label must not
    quietly double the headline figure by making the same file look like two. One network fetching one
    file twice on one day, once labelled and once not, is ONE download whose bytes both sum. FAILS IF
    the flag enters the dedupe key, or if the bytes stop summing."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    lines = [_line("/data/edi/sample-survey/Vulcan_A1.edi", _AU_NSW, size=100),
             _line("/data/edi/sample-survey/Vulcan_A1.edi" + _BULK, _AU_NSW, size=40)]
    stats = AGG.aggregate(None, lines, rmap, geoip, _RUN)
    assert stats["totals"]["downloads"] == 1, "one file, one network, one day: one download"
    assert stats["totals"]["download_bytes"] == 140, "every admitted line's bytes still sum"
    assert stats["downloads"]["by_survey"]["CI Sample Survey"]["downloads"] == 1


def test_a_deduped_download_counts_as_bulk_if_any_of_its_requests_carried_the_flag():
    """ANY-FLAGGED PIN. A browser saving a file logs the request twice (cancel, then the download
    manager refetches) and a ranged transfer logs one line per fragment, so the ONE download the fold
    keeps may have arrived flagged or unflagged first. It counts as bulk if ANY of that day's requests
    for it carried the label, which means the classification must be revisable after the count is
    already taken. FAILS IF the class is fixed by whichever line happened to arrive first, or if a
    reclassification loses or duplicates the download."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    for order in (("", _BULK), (_BULK, "")):
        lines = [_line("/data/edi/sample-survey/Vulcan_A1.edi" + q, _AU_NSW, size=10) for q in order]
        stats = AGG.aggregate(None, lines, rmap, geoip, _RUN)
        assert stats["totals"]["downloads"] == 1, order
        assert stats["totals"]["downloads_by_select"] == {"single": 0, "bulk": 1}, \
            f"either arrival order must classify the one download as bulk: {order}"
        assert stats["monthly"][0]["downloads_by_select"] == {"single": 0, "bulk": 1}, order
    # And a wholly unflagged download stays single.
    solo = AGG.aggregate(None, [_line("/data/edi/sample-survey/Vulcan_A1.edi", _AU_NSW, size=10)],
                         rmap, geoip, _RUN)
    assert solo["totals"]["downloads_by_select"] == {"single": 1, "bulk": 0}


def test_bulk_export_events_count_distinct_networks_per_day_and_sum_into_the_month():
    """EXPORT EVENT PIN. One export action fetches many files, so counting flagged downloads counts
    files, not exports. The event proxy is distinct (network, day) pairs that carried at least one bulk
    download, summed into the month: a second export from the same network on the same day is not
    separable from the first and is not claimed to be. FAILS IF events count files, if two networks on
    one day collapse to one event, if one network across two days collapses, or if the month does not
    sum its days."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    lines = [
        # Day 1: TWO networks export. The first takes three files, the second one: 2 events, 4 files.
        _line("/data/edi/sample-survey/Vulcan_A1.edi" + _BULK, _AU_NSW, date="2026-07-09", size=1),
        _line("/data/edi/sample-survey/Vulcan_A2.edi" + _BULK, _AU_NSW, date="2026-07-09", size=1),
        _line("/data/xml/sample-survey/A1.xml" + _BULK, _AU_NSW, date="2026-07-09", size=1),
        _line("/data/edi/sample-survey/Vulcan_A1.edi" + _BULK, _NZ, date="2026-07-09", size=1),
        # ... plus an ordinary single download from a third network, which is no event at all.
        _line("/data/xml/sample-survey/A2.xml", _US, date="2026-07-09", size=1),
        # Day 2: the FIRST network again. A different day is a different event.
        _line("/data/edi/sample-survey/Vulcan_A1.edi" + _BULK, _AU_NSW, date="2026-07-10", size=1),
    ]
    stats = AGG.aggregate(None, lines, rmap, geoip, _RUN)
    assert stats["totals"]["downloads_by_select"] == {"single": 1, "bulk": 5}
    assert stats["totals"]["bulk_export_events"] == 3, "2 networks on day 1, the same one again on day 2"
    month = stats["monthly"][0]
    assert month["bulk_export_events"] == 3 and month["downloads_by_select"] == {"single": 1, "bulk": 5}
    # Nothing per-network is persisted: the sets die with the fold, exactly like networks_seen.
    assert _sweep_ip_or_ua(json.dumps(stats, indent=1)) == []


def test_the_select_split_accumulates_across_folds_and_is_never_backfilled():
    """SELECT SEAM PIN. The split is forward-only like every other dimension here: a file written
    before it existed reads back with no split at all, no earlier month gains one, and the fold stamps
    `select_since` so the screen can NAME the day it begins instead of declining to. FAILS IF an older
    file raises, if an earlier month is backfilled, if the stamp is missing, or if it is re-stamped on
    every later run (which would walk the disclosed date forward forever)."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    run1 = dt.datetime(2026, 6, 2, 3, 30, tzinfo=dt.timezone.utc)    # folds up to the day before
    run2 = dt.datetime(2026, 7, 12, 3, 30, tzinfo=dt.timezone.utc)
    run3 = dt.datetime(2026, 7, 14, 3, 30, tzinfo=dt.timezone.utc)

    first = AGG.aggregate(None, [_line("/data/edi/sample-survey/Vulcan_A1.edi", _AU_NSW,
                                       date="2026-06-01", size=9)], rmap, geoip, run1)
    assert first["select_since"] is None, "a first-ever fold has nothing predating the split to caveat"
    # A file written before the split existed, read back off disk.
    first["totals"].pop("downloads_by_select", None)
    first["totals"].pop("bulk_export_events", None)
    first.pop("select_since", None)
    for m in first["monthly"]:
        m.pop("downloads_by_select", None)
        m.pop("bulk_export_events", None)
    first = json.loads(json.dumps(first))

    s2 = AGG.aggregate(first, [_line("/data/xml/sample-survey/A1.xml" + _BULK, _NZ,
                                     date="2026-07-10", size=3)], rmap, geoip, run2)
    assert s2["select_since"] == "2026-06-02", "the day after the watermark the older file left"
    months = {m["month"]: m for m in s2["monthly"]}
    assert months["2026-06"]["downloads_by_select"] == {"single": 0, "bulk": 0}, \
        "an earlier month takes an empty split, never a backfilled one"
    assert months["2026-06"]["downloads"] == 1, "its real download figure is untouched"
    assert months["2026-07"]["downloads_by_select"] == {"single": 0, "bulk": 1}
    assert s2["totals"]["downloads_by_select"] == {"single": 0, "bulk": 1}, \
        "the cumulative split covers only what was folded with it in place"
    assert s2["totals"]["downloads"] == 2, "the headline total still covers the whole history"

    s3 = AGG.aggregate(s2, [], rmap, geoip, run3)
    assert s3["select_since"] == "2026-06-02", "the stamp is written once and carried, never re-stamped"


def test_the_archive_carries_the_select_split_and_the_event_count_and_still_no_geography():
    """ARCHIVE SELECT PIN. The split and the event count are NON-GEO day facts, which is exactly the
    class of detail the archive exists to keep once the daily window has dropped the day. They must
    ride the archive line, and the geographic boundary must not move an inch to let them. FAILS IF the
    archive loses them, if a day with no bulk download carries a fabricated zero pair, or if any
    geography arrives alongside."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    geoip = AGG.GeoIP.load(_DBIP)
    states = AGG.AuStates.load(_AU_STATES_CSV)
    lines = [
        _line("/data/edi/sample-survey/Vulcan_A1.edi" + _BULK, _AU_NSW, date="2026-07-09", size=5),
        _line("/data/xml/sample-survey/A1.xml" + _BULK, _AU_NSW, date="2026-07-09", size=5),
        _line("/data/edi/sample-survey/Vulcan_A2.edi", _NZ, date="2026-07-09", size=5),
        _line("/data/edi/sample-survey/Vulcan_A1.edi", _NZ, date="2026-07-10", size=5),
    ]
    rows: list[dict] = []
    AGG.aggregate(None, lines, rmap, geoip, _RUN, au_states=states, archive_out=rows)
    day1, day2 = rows
    assert day1["by_select"] == {"single": 1, "bulk": 2} and day1["bulk_events"] == 1
    assert day2["by_select"] == {"single": 1}, "a sparse line carries only what it counted"
    assert "bulk_events" not in day2, "a day with no export claims no event, not a zero"
    emitted = "\n".join(json.dumps(r, sort_keys=True) for r in rows)
    assert _sweep_ip_or_ua(emitted) == [], emitted
    for banned in ("countries", "country", "by_state", "by_country_detail"):
        assert banned not in emitted, f"the archive still carries no geography: {banned}"


def test_the_aggregator_and_the_portal_agree_on_the_bulk_flag():
    """CROSS-SUBSYSTEM PIN (mirror). The label is a constant shared by two subsystems whose CI workflows
    never run each other's suites: portal/src/exports.js writes it, this file reads it. Edited on one
    side alone, the split degenerates SILENTLY -- the fold keeps working and every bulk export simply
    counts as a single download. This module (gateway-ci: deploy/** and gateway/**) holds the pin for an
    aggregator-side edit; portal/tests/test_bulk_export_label.py holds it for a portal-side one.

    FAILS IF the two tokens drift, or if the portal stops declaring one at all."""
    exports_js = _REPO / "portal" / "src" / "exports.js"
    assert exports_js.is_file(), "this pin runs from a full checkout, never skipped"
    m = re.search(r"""SEL_BULK_FLAG\s*=\s*["']([^"']+)["']""", exports_js.read_text(encoding="utf-8"))
    assert m, "portal/src/exports.js must declare SEL_BULK_FLAG; the label has no other source"
    assert m.group(1) == AGG._SELECT_BULK_FLAG, (
        f"the portal writes {m.group(1)!r} and this fold reads {AGG._SELECT_BULK_FLAG!r}; "
        f"every bulk export would be counted as a single download")


_COUNT_WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five"}


def _selection_zip_formats() -> list[str]:
    """The manifest formats the portal's selection-zip buttons package, read from the ONE array that
    declares them (portal/src/exports.js SEL_ZIP_BUTTONS). Every one of those buttons writes the bulk
    flag, so this list IS the set of flows the operator copy has to describe."""
    exports_js = _REPO / "portal" / "src" / "exports.js"
    assert exports_js.is_file(), "this pin runs from a full checkout, never skipped"
    block = re.search(r"SEL_ZIP_BUTTONS\s*=\s*\[(.*?)\];", exports_js.read_text(encoding="utf-8"), re.S)
    assert block, "portal/src/exports.js must declare SEL_ZIP_BUTTONS; the button set has no other source"
    # Each row is [buttonId, label, format, metaLineId] since the select-panel redesign added the
    # per-tile meta line; the format token is the THIRD element. The old "last quoted string in the
    # row" read broke silently when the fourth element landed, so read by position and refuse a row
    # that is too short to have one.
    formats = []
    for row in re.findall(r"\[([^\[\]]+)\]", block.group(1)):
        strs = re.findall(r'"([^"]+)"', row)
        assert len(strs) >= 3, f"SEL_ZIP_BUTTONS row shape changed, cannot find the format: {row!r}"
        formats.append(strs[2])
    return formats


def test_the_bulk_export_copy_describes_every_flow_that_writes_the_flag():
    """BULK-EXPORT COPY PIN. The operator runbook's analytics table states, in words, what puts `sel=bulk`
    into the access log, and an operator reading a bulk figure is entitled to know which downloads can be
    in it. That sentence was written when the map selection could only be taken as EDIs, and it still
    described the writer as that one flow after the EMTF XML and MTH5 selection zips shipped writing the
    same flag: the figure silently covered three formats while the document that explains it named one.
    Under-describing a counted class is how a real rise in derived-format use gets read as a rise in EDI
    exports.

    The count word is DERIVED from the portal's own button array, never hard-coded, so a fourth selection
    export fails this pin instead of quietly inheriting a stale 'three'.

    FAILS IF the runbook row stops naming a format the portal packages, or stops agreeing on how many."""
    formats = _selection_zip_formats()
    assert formats == ["edi", "emtfxml", "mth5"], (
        f"the portal's selection zips are {formats}; update this pin and the copy it guards together")
    readme = (_REPO / "deploy" / "README.md").read_text(encoding="utf-8")
    rows = [ln for ln in readme.splitlines() if ln.startswith("| **Bulk map exports**")]
    assert len(rows) == 1, "deploy/README.md must carry exactly one Bulk map exports row"
    row = rows[0]
    assert f"{_COUNT_WORDS[len(formats)]} selection export" in row, (
        f"the row must say '{_COUNT_WORDS[len(formats)]} selection export(s)': the portal has "
        f"{len(formats)} buttons writing the flag, and the row is where an operator learns that")
    for label in ("EDI", "EMTF XML", "MTH5"):
        assert label in row, f"the Bulk map exports row does not name the {label} selection export"
    assert "labelled and unlabelled alike" in row and "independent total" in row, (
        "the runbook must state the bulk figure and the format breakdown are INDEPENDENT totals: "
        "stats.json holds no select-by-format cross-tab, and claiming the format split separates "
        "the three flows invites the exact misreading this pin exists to prevent")


# --------------------------------------------------------------------------------------------------
# Path-URL contract workflow: the tier-1 redirect hop stays OUT of the counts.
# --------------------------------------------------------------------------------------------------
def test_redirect_hops_are_never_counted_as_visits_or_anything_else():
    """PATH-URL ANALYTICS DECISION, pinned. The tier-1 301 hop (/surveys|/stations|/collections at
    the canonical block) lands in the masked access log (the canonical block logs; runtime pin in
    test_frontdoor_pathurl_contract.py), so a path-link visit writes TWO log lines: the hop and the
    SPA boot that follows. It must be counted ONCE. No filter needed adding: TWO independent,
    pre-existing filters each exclude the hop, and both are pinned here with a sensitivity control
    so this pin can fail:

      * PATH CLASS: classify() counts only the /data/* download, visit and API paths plus the
        /go/ts/ archive hand-offs, so a path-shape URI is `ignore` at ANY status (control: the hop
        path at status 200 still counts nothing);
      * STATUS: a visit admits only 200/304 (a download only 200/206), so even a 301 on the visit
        path itself is excluded (this line never occurs live; it pins the filter).

    FAILS IF a redirect hop (or any 301 line) leaks into visits, downloads, API requests or the
    unattributed bucket, i.e. if a path-link visit ever starts double-counting."""
    rmap = {}
    geoip = AGG.GeoIP()
    hop_lines = [
        _line("/surveys/vulcan-2022", "203.0.113.0", status=301, size=0),
        _line("/stations/au.vulcan-2022.MBV07", "203.0.113.0", status=301, size=0),
        _line("/collections/auslamp", "203.0.113.0", status=301, size=0),
        _line("/surveys/vulcan-2022", "203.0.113.0", status=200, size=0),   # path-class control
        _line("/data/catalogue.json", "203.0.113.0", status=301, size=0),   # status-filter pin
    ]
    boot = [_line("/data/catalogue.json", "203.0.113.0", status=200, size=500)]
    stats = AGG.aggregate(None, hop_lines + boot, rmap, geoip, _RUN)
    t = stats["totals"]
    assert t["visits"] == 1, (
        f"a path-link visit must count ONCE (the SPA boot), got {t['visits']}: a redirect hop leaked")
    assert t["downloads"] == 0 and t["api_requests"] == 0 and t["unattributed"] == 0, (
        f"a redirect hop leaked into a non-visit class: {t}")
    # SENSITIVITY CONTROL (the pin can fail): one more admitted visit line moves the counter, so
    # the ==1 above is measuring the filters, not a dead counter (visits are never deduped).
    stats2 = AGG.aggregate(None, hop_lines + boot + boot, rmap, geoip, _RUN)
    assert stats2["totals"]["visits"] == 2, "the visit counter must move on an admitted line"


# ==================================================================================================
# TIME-SERIES HAND-OFFS workflow.
#
# /go/ts/<survey>/<station>/<level> answers 302 with the ONE NCI THREDDS fileServer URL for that
# file. AusMT hands the reader off and hosts none of those bytes, so this class counts REQUESTS and
# can never count completed transfers: everything after the Location is between the browser and NCI,
# and every published string says so.
#
# TWO things the log cannot tell us, and they are the whole of the problem. The `size` on a 302 line is the
# REDIRECT BODY, not the file, and the Location header is never logged at all. So the bytes and the
# destination host come from the register-derived `ts_access.json` the build serves, joined on the
# route path exactly as a frozen release bundle joins on its filename (_release_bundle_row).
#
# THE GEO BOUNDARY DOES NOT MOVE. A hand-off carries a country at the cumulative and calendar-month
# grains and NOWHERE finer, for the same small-cell reason a named state on a named day is refused.
# ==================================================================================================
# A served ts_access.json in the shape build_portal emits: {ausmt_id: {level: {bytes, url_path}}}.
# `C5 [REMOTE].zip` is the module's real fixture -- a published url_path carrying a space and brackets,
# which is why the emitted access_url is percent-encoded and why nothing here rebuilds one by hand.
_TS_ACCESS = {
    "au.sample-survey.A1": {
        "raw_packed": {"bytes": 9_868_836_788,
                       "url_path": "my80/AuScope_AusLAMP/NVP_2019/Packed_Raw/C5 [REMOTE].zip"},
        "level1_mth5": {"bytes": 20_360_000,
                        "url_path": "my80/AuScope_AusLAMP/NVP_2019/level_1/A1.h5"},
    },
    "au.sample-survey.A2": {
        "level0": {"bytes": 512, "url_path": "my80/AuScope_AusLAMP/NVP_2019/level_0/A2.h5"},
    },
}
_TS_A1_RAW = "/go/ts/sample-survey/A1/raw_packed"
_TS_A1_L1 = "/go/ts/sample-survey/A1/level1_mth5"
_TS_A2_L0 = "/go/ts/sample-survey/A2/level0"
_TS_HOST = "thredds.nci.org.au"


def _handoff(uri, addr, **kw):
    """One hand-off log line: a 302 whose `size` is the redirect body and never the file's."""
    kw.setdefault("status", 302)
    kw.setdefault("size", 0)
    return _line(uri, addr, **kw)


def _ts_fold(lines, prev=None, **kw):
    """A fold over hand-off lines with the served index wired in and no download manifest at all, so
    nothing here can borrow an attribution from the download family."""
    return AGG.aggregate(prev, lines, {}, AGG.GeoIP.load(_DBIP), _RUN, ts_access=_TS_ACCESS, **kw)


def test_a_hand_off_route_is_its_own_class_admitted_at_302_alone():
    """CLASS PIN. classify() gains the /go/ts/ prefix, and the route shape is exactly three segments:
    survey, station, level. Anything shorter or longer is not a hand-off route and stays `ignore`, so
    a bare prefix or a probe cannot mint a class. The fold then admits 302 for this class and only
    302: a hand-off IS the redirect, and a 200 or a 404 on one of these paths is not one.

    FAILS IF a non-route path classifies, or if any status other than 302 is counted (control: the
    same line at 302 does count, so the status filter is measured rather than dead)."""
    assert AGG.classify(_TS_A1_RAW) == ("handoff", "sample-survey/A1/raw_packed")
    for path in ("/go/ts", "/go/ts/", "/go/ts/sample-survey", "/go/ts/sample-survey/A1",
                 "/go/ts/sample-survey/A1/raw_packed/more", "/go/ts/sample-survey//raw_packed",
                 "/go", "/gots/a/b/c", "/data/go/ts/a/b/c"):
        assert AGG.classify(path) == ("ignore", None), path
    for status in (200, 206, 301, 304, 404, 500):
        stats = _ts_fold([_handoff(_TS_A1_RAW, _AU_NSW, status=status)])
        assert stats["handoffs"]["requests"] == 0, f"status {status} must not count as a hand-off"
    stats = _ts_fold([_handoff(_TS_A1_RAW, _AU_NSW)])
    assert stats["handoffs"]["requests"] == 1, "the 302 control must count, or the pin is dead"


def test_hand_off_bytes_and_destination_come_from_the_register_never_the_log():
    """JOIN PIN, the whole reason this class needs a join at all. The log CANNOT say how big the file
    is (its `size` is the redirect body) and CANNOT say where it went (the Location header is never
    logged), so both come from the served, register-derived ts_access.json on the route key.

    The query is stripped before the join, exactly as it is stripped before the front door's own
    lookup, so `?u=https://evil.example` can reach neither the counted route nor the destination.

    FAILS IF the redirect body's size is summed as volume, if the destination is guessed from the
    request rather than taken from the emitted access_url, or if a query changes the join."""
    stats = _ts_fold([_handoff(_TS_A1_RAW + "?u=https://evil.example", _AU_NSW, size=17)])
    h = stats["handoffs"]
    assert h["requests"] == 1
    assert h["bytes"] == 9_868_836_788, "the bytes are the register's, never the 17-byte redirect body"
    assert h["by_destination"] == {_TS_HOST: {"requests": 1, "bytes": 9_868_836_788}}
    assert h["by_level"] == {"raw_packed": {"requests": 1, "bytes": 9_868_836_788}}
    assert h["by_survey"] == {"sample-survey": {"requests": 1, "bytes": 9_868_836_788}}
    assert "evil.example" not in json.dumps(stats), "a query must not reach any counted figure"


def test_an_unresolvable_hand_off_route_is_its_own_skew_bucket_and_never_dropped():
    """DRIFT PIN. The route table lives on the front door and the data on the box, so a 302 CAN
    arrive for a route the served index has stopped publishing. That is drift, and drift must be
    visible: the request counts, its bytes do not (nothing measured them), and it lands in the
    hand-off family's OWN unattributed bucket.

    The route's own segments are NOT recorded for it. A 302 the data cannot confirm is exactly the
    case where the path is not evidence of anything, and writing its survey and level would publish
    the table's claim as if the register had made it.

    FAILS IF an unresolvable route is dropped, if it borrows the download family's unattributed
    bucket (which exists to detect build/serve skew of a different kind), or if it invents bytes."""
    stats = _ts_fold([_handoff("/go/ts/sample-survey/A1/level2", _AU_NSW),
                      _handoff("/go/ts/no-such-survey/X9/level0", _AU_NSW)])
    h = stats["handoffs"]
    assert h["requests"] == 2 and h["unattributed"] == 2
    assert h["bytes"] == 0, "nothing measured those bytes, so none are claimed"
    assert h["by_survey"] == {} and h["by_level"] == {} and h["by_destination"] == {}
    assert stats["totals"]["unattributed"] == 0, "the download skew bucket is not shared"
    assert stats["totals"]["downloads"] == 0 and stats["totals"]["download_bytes"] == 0


def test_hand_offs_ride_every_grain_with_by_survey_by_level_and_by_destination():
    """GRAIN PIN. by_survey and by_level ride EVERY grain the family has -- cumulative,
    calendar month, day row and the permanent archive line -- and by_destination rides beside them
    (cardinality is one today, and that is exactly when a missing breakdown is cheap to add).
    The archive additionally keeps the station-grain cell, the by_dataset of this family, because the
    daily window is what otherwise loses "which station, on which day" forever.

    FAILS IF a grain is missing a dimension, if the four disagree on a figure, or if the archive
    stops carrying the route detail."""
    rows: list[dict] = []
    stats = AGG.aggregate(None,
                          [_handoff(_TS_A1_RAW, _AU_NSW), _handoff(_TS_A1_L1, _NZ),
                           _handoff(_TS_A2_L0, _AU_NSW)],
                          {}, AGG.GeoIP.load(_DBIP), _RUN, ts_access=_TS_ACCESS, archive_out=rows)
    total_bytes = 9_868_836_788 + 20_360_000 + 512
    assert len(stats["daily"]) == 1 and len(stats["monthly"]) == 1 and len(rows) == 1
    grains = {"cumulative": stats["handoffs"],
              "month": stats["monthly"][0]["handoffs"],
              "day": stats["daily"][0]["handoffs"],
              "archive": rows[0]["handoffs"]}
    for name, block in grains.items():
        assert block["requests"] == 3, name
        assert block["bytes"] == total_bytes, name
        assert block["by_survey"] == {"sample-survey": {"requests": 3, "bytes": total_bytes}}, name
        assert set(block["by_level"]) == {"raw_packed", "level1_mth5", "level0"}, name
        assert block["by_destination"] == {_TS_HOST: {"requests": 3, "bytes": total_bytes}}, name
    assert rows[0]["handoffs"]["by_route"]["sample-survey/A1/raw_packed"] == {
        "requests": 1, "bytes": 9_868_836_788}
    assert "by_route" not in grains["day"], "station grain belongs to the archive, not the screen"


def test_a_hand_off_carries_a_country_at_month_grain_and_nowhere_finer():
    """GEO BOUNDARY PIN. The hand-off family takes a by-country figure at the cumulative and
    calendar-month grains ONLY. A named country on a named day is the finest cell this
    pipeline could produce and the exclusion of day-by-state data covers it, so
    neither the day row nor the permanent archive may carry one.

    FAILS IF a country reaches a day row or an archive line, or if the month grain stops carrying
    one (control: the same fold really is resolving countries)."""
    rows: list[dict] = []
    stats = AGG.aggregate(None,
                          [_handoff(_TS_A1_RAW, _AU_NSW), _handoff(_TS_A1_L1, _AU_NSW),
                           _handoff(_TS_A2_L0, _NZ)],
                          {}, AGG.GeoIP.load(_DBIP), _RUN, ts_access=_TS_ACCESS, archive_out=rows)
    assert stats["handoffs"]["countries"] == {"AU": 2, "NZ": 1}
    assert stats["monthly"][0]["handoffs"]["countries"] == {"AU": 2, "NZ": 1}
    assert "countries" not in stats["daily"][0]["handoffs"]
    assert "countries" not in rows[0]["handoffs"]
    assert "AU" not in json.dumps(rows[0]) and "NZ" not in json.dumps(rows[0])


def test_hand_offs_leave_every_download_family_figure_exactly_where_it_was():
    """NON-INTERFERENCE PIN. The hand-off class is ADDITIVE: it must not join the download, visit or
    API counters, must not move the country map those three reconcile against, and must not add a
    metric to the shared per-place detail rows (the state rows plus unattributed reconcile with the
    AU country row, and that promise is built on those two maps).

    FAILS IF a hand-off is counted as a download or a visit, if `sum(countries.values())` stops
    equalling downloads + visits + API requests, or if a detail row grows a fifth metric."""
    rmap = AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    lines = [
        _line("/data/edi/sample-survey/Vulcan_A1.edi", _AU_NSW, size=900),
        _line("/data/catalogue.json", _NZ),
        _line("/data/mtcat.schema.json", _AU_NSW),
        _handoff(_TS_A1_RAW, _AU_NSW),
        _handoff(_TS_A2_L0, _NZ),
    ]
    stats = AGG.aggregate(None, lines, rmap, AGG.GeoIP.load(_DBIP), _RUN, ts_access=_TS_ACCESS)
    t = stats["totals"]
    assert (t["downloads"], t["visits"], t["api_requests"]) == (1, 1, 1)
    assert t["download_bytes"] == 900, "the register's hand-off bytes are not download volume"
    assert sum(stats["countries"].values()) == t["downloads"] + t["visits"] + t["api_requests"]
    for row in stats["by_country_detail"].values():
        assert set(row) == {"downloads", "visits", "api", "bytes"}
    assert stats["handoffs"]["requests"] == 2, "and the hand-offs really were folded beside them"


def test_a_stats_file_folded_before_hand_offs_gains_them_forward_only():
    """ADDITIVE-BY-KEY-PRESENCE PIN (the SCHEMA_VERSION discipline). The class is detected by key
    presence, never by a version bump: a month folded before it existed carries NO hand-off key at
    all, so the screen can say 'not measured' instead of rendering a zero nobody measured, and a
    month folded after it starts dense.

    FAILS IF an older month is back-filled with a zeroed block, or if the cumulative figures from an
    older file are lost on the way through."""
    prev = {
        "schema": 2, "last_folded_date": "2026-06-30", "since": "2026-06-01",
        "totals": {"downloads": 5, "visits": 9},
        "monthly": [{"month": "2026-06", "downloads": 5, "visits": 9, "days": 3, "detail_days": 3}],
        "daily": [{"date": "2026-06-30", "downloads": 5, "visits": 9}],
    }
    stats = _ts_fold([_handoff(_TS_A1_RAW, _AU_NSW)], prev=prev)
    old = [m for m in stats["monthly"] if m["month"] == "2026-06"][0]
    new = [m for m in stats["monthly"] if m["month"] == "2026-07"][0]
    assert "handoffs" not in old, "a month that never measured hand-offs must carry no such key"
    assert new["handoffs"]["requests"] == 1
    assert stats["totals"]["downloads"] == 5 and stats["totals"]["visits"] == 9
    # And a file written by THIS build reads back with its cumulative hand-off figures intact.
    again = _ts_fold([], prev=json.loads(json.dumps(stats)))
    assert again["handoffs"]["requests"] == 1
    assert again["handoffs"]["by_destination"] == {_TS_HOST: {"requests": 1, "bytes": 9_868_836_788}}


def test_the_hand_off_fold_leaks_no_address_and_no_user_agent():
    """LEAK PIN (hand-offs). The class adds a route path, a level token, a survey slug, an archive
    host and a byte count. None of it may put an address or a user-agent into stats.json or into the
    permanent archive. FAILS IF one survives; NEGATIVE CONTROL: the same sweep over a planted
    address must report hits, so a vacuous sweep cannot pass."""
    rows: list[dict] = []
    stats = AGG.aggregate(None,
                          [_handoff(_TS_A1_RAW, _AU_NSW), _handoff(_TS_A1_L1, "2001:db8:1234::"),
                           _handoff(_TS_A2_L0, _NZ, ua="curl/8.4.0")],
                          {}, AGG.GeoIP.load(_DBIP), _RUN, ts_access=_TS_ACCESS, archive_out=rows)
    assert stats["handoffs"]["requests"] == 3, "a vacuous sweep proves nothing"
    for text in (json.dumps(stats, indent=1), json.dumps(rows)):
        assert _sweep_ip_or_ua(text) == [], text
    leaky = json.dumps({"handoffs": stats["handoffs"], "_debug": {"v6": "2001:db8:1234::"}})
    assert _sweep_ip_or_ua(leaky), "the leak sweep failed to catch a planted address"


def test_main_reads_the_served_hand_off_index_beside_the_manifest(tmp_path, monkeypatch):
    """WIRING PIN. The join input is the served ts_access.json, which sits beside manifest.json in
    the tree the fold is already reading (the same place mtcat.json and build.json come from). No new
    config knob, and an ABSENT index degrades to route counts with no bytes -- it never crashes and
    never guesses a size.

    FAILS IF main() never reaches the index, or if its absence aborts the run."""
    data = tmp_path / "data"
    served = data / "site-data" / "current"
    logdir = data / "logs" / "caddy"
    state = data / "gateway" / "state"
    for d in (served, logdir, state):
        d.mkdir(parents=True)
    (served / "manifest.json").write_text(_MANIFEST.read_text(encoding="utf-8"), encoding="utf-8")
    (served / "ts_access.json").write_text(json.dumps(_TS_ACCESS), encoding="utf-8")
    # The front door's own log file, which is the file these lines actually arrive in.
    (logdir / "access-frontdoor.json").write_text(
        _handoff(_TS_A1_RAW, _AU_NSW) + "\n", encoding="utf-8")
    stats_file = state / "stats.json"
    monkeypatch.setenv("AUSMT_DATA_DIR", str(data))
    monkeypatch.setenv("AUSMT_STATS_MANIFEST", str(served / "manifest.json"))
    monkeypatch.setenv("AUSMT_STATS_DBIP_CSV", str(_DBIP))
    monkeypatch.setenv("AUSMT_STATS_FILE", str(stats_file))
    (logdir / "access.json").write_text("", encoding="utf-8")     # a quiet box listener
    monkeypatch.setenv("AUSMT_STATS_NOW", "2026-07-12T03:30:00Z")

    assert AGG.main([]) == 0
    doc = json.loads(stats_file.read_text(encoding="utf-8"))
    assert doc["handoffs"]["requests"] == 1
    assert doc["handoffs"]["bytes"] == 9_868_836_788
    assert doc["handoffs"]["by_destination"] == {_TS_HOST: {"requests": 1,
                                                           "bytes": 9_868_836_788}}
    assert _sweep_ip_or_ua(stats_file.read_text(encoding="utf-8")) == []

    (served / "ts_access.json").unlink()
    (state / "stats.json").unlink()
    assert AGG.main([]) == 0, "a deployment that publishes no index still folds"
    bare = json.loads(stats_file.read_text(encoding="utf-8"))
    assert bare["handoffs"]["requests"] == 1 and bare["handoffs"]["unattributed"] == 1
    assert bare["handoffs"]["bytes"] == 0


def test_every_committed_front_door_route_classifies_as_a_hand_off():
    """CROSS-FILE PIN. The front door's committed table is what turns one of these paths into an NCI
    URL, so the shape it emits and the shape this fold parses are ONE contract. Both are checked in,
    so the pin can read them rather than restate them.

    FAILS IF the generator's key shape and the classifier's parse drift apart, or if the Caddyfile
    stops matching the prefix this fold counts."""
    table = (_REPO / "deploy" / "frontdoor" / "ts-routes.map").read_text(encoding="utf-8")
    keys = re.findall(r'^"([^"]+)"\s+"[^"]*"$', table, re.M)
    assert len(keys) > 100, "the committed route table must really carry routes"
    for key in keys[:40] + keys[-40:]:
        kind, rel = AGG.classify(key)
        assert kind == "handoff", f"the committed route {key} does not classify as a hand-off"
        assert rel and rel.count("/") == 2, key
    caddyfile = (_REPO / "deploy" / "frontdoor" / "Caddyfile").read_text(encoding="utf-8")
    assert "path /go/ts /go/ts/*" in caddyfile, "the front door must match the prefix this fold counts"
    assert AGG._HANDOFF_PREFIX == "/go/ts/"


def test_the_destination_host_is_the_one_the_engine_publishes():
    """DESTINATION PIN. by_destination is keyed on the host of the access_url the BUILD emits, and
    that prefix has exactly one source of truth (_stationcheck.TS_ACCESS_PREFIX). This fold restates
    the string because it is stdlib-only and must not import the engine, so the two are held together
    by this pin exactly as the bulk flag is held to the portal's own token.

    FAILS IF the engine's canonical route moves and this fold keeps reporting the old host."""
    text = (_REPO / "engine" / "extract" / "_stationcheck.py").read_text(encoding="utf-8")
    m = re.search(r'^TS_ACCESS_PREFIX = "([^"]+)"', text, re.M)
    assert m, "the engine must declare TS_ACCESS_PREFIX; this pin has no other source"
    assert AGG._TS_ACCESS_PREFIX == m.group(1)
    assert AGG._handoff_destination("some/path.h5") == _TS_HOST


def test_the_hand_off_class_adds_no_client_side_measurement():
    """PRIVACY-POSTURE PIN (framing invariant). Measuring the hand-off adds NOTHING in the
    browser: the 302 is a request the reader was making anyway and the front door already logs it.
    So Plausible stays off, and the six existing track() call sites stay six -- a seventh would be a
    new client-side beacon, which is the one thing this measurement was designed not to need.

    FAILS IF analytics is switched on in the shipped config, or if a track() call site is added."""
    cfg = (_REPO / "portal" / "config.js").read_text(encoding="utf-8")
    assert re.search(r'"enabled"\s*:\s*false', cfg), "Plausible must ship disabled"
    assert re.search(r'"plausible_domain"\s*:\s*""', cfg), "and with no domain"
    block = re.compile(r"/\*.*?\*/", re.S)
    comment = re.compile(r"(?<!:)//.*$")
    call = re.compile(r"(?<![A-Za-z0-9_$])track\s*\(")
    sites = []
    for path in sorted((_REPO / "portal" / "src").glob("*.js")):
        # LINE comments come out FIRST: a `/*` inside one (a prose path like `contract/*.json`) would
        # otherwise open a block match that runs to the next real `*/` anywhere in the file, silently
        # swallowing the code between and under-counting the very call sites this pin exists to count.
        src = "\n".join(comment.sub("", ln) for ln in path.read_text(encoding="utf-8").splitlines())
        # Block comments are replaced by their own newlines, so the reported line numbers stay true.
        for n, ln in enumerate(block.sub(lambda m: "\n" * m.group(0).count("\n"), src).splitlines(), 1):
            if call.search(ln):
                sites.append(f"{path.name}:{n}")
    assert len(sites) == 6, f"the six track() call sites must stay six, got {sites}"
    assert all(s.startswith(("exports.js:", "drawer.js:")) for s in sites), sites


def test_the_hand_off_route_is_logged_from_a_masked_cookie_free_block():
    """MASKED-INPUT PIN. Every figure this class produces is folded from log lines the EDGE already
    truncated: the address is masked to a /24 or /48 at write time and the credential and referrer
    headers are deleted before the line is written. The hand-off handles must therefore sit INSIDE
    that logged block, not in some other server block that logs differently.

    FAILS IF the masking directives are dropped, if Cookie stops being deleted, or if the hand-off
    routes are moved out of the block whose log the fold reads."""
    text = (_REPO / "deploy" / "frontdoor" / "Caddyfile").read_text(encoding="utf-8")
    for directive in ("request>remote_ip ip_mask", "request>client_ip ip_mask",
                      "request>headers>Cookie delete", "request>headers>Referer delete"):
        assert directive in text, directive
    assert re.search(r"ipv4\s+24", text) and re.search(r"ipv6\s+48", text)
    i_log = text.index("request>remote_ip ip_mask")
    i_ts = text.index("path /go/ts /go/ts/*")
    assert i_log < i_ts
    depth = text.count("{", 0, i_log) - text.count("}", 0, i_log)
    for pos in range(i_log, i_ts):
        depth += (text[pos] == "{") - (text[pos] == "}")
        assert depth >= 1, "the hand-off routes left the site block whose log the fold reads"


# --------------------------------------------------------------------------------------------------
# Sets of other processing: the manifest's top-level `other_processing` list. Each row
# carries a bundles row's keys (`survey` the display name, `slug` the slug) plus the set's id and
# label, and its url is a zip under bundles/. Fixture addresses are documentation ranges.
# --------------------------------------------------------------------------------------------------
_SET_URL = "bundles/sample-survey-processing-alt-2018-edi.zip"


def _set_row(**changes) -> dict:
    """One well-formed set row with `changes` applied; `...` removes a key."""
    row = {"survey": "CI Sample Survey", "slug": "sample-survey", "format": "edi-zip",
           "url": _SET_URL, "size": 4321, "sha256": "0" * 64, "tier": "repo",
           "license": "CC-BY-4.0", "canon_license": "CC-BY-4.0", "custodian": "Sample Custodian",
           "n_stations": 2, "id": "alt-2018", "label": "Alternative processing, 2018"}
    row.update(changes)
    return {key: value for key, value in row.items() if value is not ...}


def _manifest_with_sets(*rows) -> dict:
    manifest = json.loads(_MANIFEST.read_text(encoding="utf-8"))
    manifest["other_processing"] = list(rows) or [_set_row()]
    return manifest


def _set_lines():
    return [_line("/data/edi/sample-survey/Vulcan_A1.edi", "203.0.113.5", size=1000),
            _line("/data/bundles/sample-survey-edi.zip", "198.51.100.7", size=2000),
            _line("/" + "data/" + _SET_URL, "192.0.2.9", size=4321),
            _line("/" + "data/" + _SET_URL, "192.0.2.9", size=4321, date="2026-07-09")]


def test_a_set_of_other_processing_resolves_to_its_survey_under_its_own_kind():
    """A set row's url resolves, through its slug, to its survey.

    The entry carries the survey LABEL that survey's bundle rows carry (every per-survey map is
    keyed on the label), the slug, the row's own format (`edi-zip`) and the kind `processing`.
    FAILS IF the set url is not indexed, is credited to the slug as if it were a second survey, or
    takes the kind of a whole-survey bundle.
    """
    rmap = AGG.build_reverse_map(_manifest_with_sets())
    assert rmap[_SET_URL] == {"survey": "CI Sample Survey", "station": None, "slug": "sample-survey",
                              "format": "edi-zip", "kind": "processing"}
    assert AGG._served_survey_count(rmap) == AGG._served_survey_count(
        AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8"))))


def test_a_set_row_whose_survey_name_disagrees_is_credited_by_its_slug():
    """The slug alone decides which survey a set row is credited to.

    A row whose `survey` is another name, another served survey's name, not a string, or absent is
    credited to the name the bundle rows of its slug carry. FAILS IF the row's own name is used,
    which would split one survey's downloads over two names, or if the disagreement leaves the
    download unattributed.
    """
    geoip = AGG.GeoIP.load(_DBIP)
    for name in ("Some Other Name", "Second Survey", ["CI Sample Survey"], None, ...):
        manifest = _manifest_with_sets(_set_row(survey=name))
        manifest["bundles"].append({"survey": "Second Survey", "slug": "second-survey",
                                    "format": "edi-zip", "url": "bundles/second-survey-edi.zip"})
        rmap = AGG.build_reverse_map(manifest)
        assert _SET_URL in rmap, name
        assert rmap[_SET_URL]["survey"] == "CI Sample Survey", name
        stats = AGG.aggregate(None, _set_lines(), rmap, geoip, _RUN)
        assert set(stats["downloads"]["by_survey"]) == {"CI Sample Survey"}, name
        assert stats["totals"]["unattributed"] == 0, name


def test_a_set_row_that_names_its_survey_by_slug_only_in_survey_is_not_credited():
    """A row with its slug under `survey` and no `slug` key is not a set row.

    With a `stations` count and either format, it is not indexed and its download is unattributed.
    FAILS IF `survey` is read as a slug.
    """
    plain = json.loads(_MANIFEST.read_text(encoding="utf-8"))
    base = AGG.build_reverse_map(plain)
    for fmt in ("edi", "edi-zip"):
        row = {"survey": "sample-survey", "id": "alt-2018", "label": "Alternative processing, 2018",
               "format": fmt, "url": _SET_URL, "size": 4321, "sha256": "0" * 64, "stations": 2}
        rmap = AGG.build_reverse_map(_manifest_with_sets(row))
        assert rmap == base, fmt
        stats = AGG.aggregate(None, _set_lines(), rmap, AGG.GeoIP.load(_DBIP), _RUN)
        assert stats["totals"]["unattributed"] == 2, fmt
        assert "processing" not in stats["downloads"]["by_kind"], fmt


def test_the_descriptive_keys_of_a_set_row_reach_no_statistics_output():
    """The descriptive keys of a set row are ignored by the statistics.

    The stats and the archive are the same with the licence, custodian, label, id, station count
    and tier changed or absent, and the row used here has exactly the keys the manifest schema
    defines. FAILS IF any of them is stored, or its absence stops the credit.
    """
    schema = json.loads((_REPO / "engine" / "schema" / "manifest.schema.json").read_text("utf-8"))
    assert set(_set_row()) == set(schema["definitions"]["other_processing"]["properties"])
    geoip = AGG.GeoIP.load(_DBIP)

    def fold(row):
        archive: list = []
        rmap = AGG.build_reverse_map(_manifest_with_sets(row))
        return AGG.aggregate(None, _set_lines(), rmap, geoip, _RUN, archive_out=archive), archive

    keys = ("license", "canon_license", "custodian", "label", "id", "n_stations", "tier")
    expected = fold(_set_row())
    assert expected[0]["downloads"]["by_kind"]["processing"] == 2
    marked = fold(_set_row(**{key: f"marker-{key}" for key in keys}))
    assert marked == expected and "marker-" not in json.dumps(marked)
    assert fold(_set_row(**{key: ... for key in keys})) == expected


def test_a_set_download_counts_for_its_survey_and_never_as_unattributed():
    """A download of a set's bundle is a download of its survey, counted exactly as a bundle download
    is (per survey, per dataset, per day, per month and in the archive), and kept apart by its own
    kind. It lands in the survey's `bundles` split, so files + bundles still equals the survey's
    downloads. FAILS IF it is unattributed, missing from a per-survey or per-kind map, or breaks the
    split."""
    archive: list = []
    stats = AGG.aggregate(None, _set_lines(), AGG.build_reverse_map(_manifest_with_sets()),
                          AGG.GeoIP.load(_DBIP), _RUN, archive_out=archive)
    assert stats["totals"]["downloads"] == 4 and stats["totals"]["unattributed"] == 0
    assert stats["downloads"]["by_kind"] == {"file": 1, "bundle": 1, "processing": 2}
    row = stats["downloads"]["by_survey"]["CI Sample Survey"]
    assert row["downloads"] == 4 and row["bytes"] == 1000 + 2000 + 2 * 4321
    assert (row["files"], row["bundles"]) == (1, 3)
    assert set(stats["downloads"]["by_survey"]) == {"CI Sample Survey"}
    ds = stats["downloads"]["by_dataset"][_SET_URL]
    assert ds["kind"] == "processing" and ds["slug"] == "sample-survey" and ds["downloads"] == 2
    assert ds["survey"] == "CI Sample Survey" and ds["station"] is None and ds["bytes"] == 2 * 4321
    daily = {d["date"]: d for d in stats["daily"]}
    assert daily["2026-07-09"]["kinds"] == {"processing": 1}
    assert daily["2026-07-10"]["kinds"] == {"file": 1, "bundle": 1, "processing": 1}
    month = stats["monthly"][-1]
    assert month["kinds"] == {"file": 1, "bundle": 1, "processing": 2}
    assert month["surveys"]["CI Sample Survey"]["downloads"] == 4
    arc = {r["date"]: r for r in archive}
    assert arc["2026-07-09"]["by_kind"] == {"processing": 1}
    assert arc["2026-07-09"]["by_survey"]["CI Sample Survey"] == {
        "downloads": 1, "bytes": 4321, "files": 0, "bundles": 1}
    assert "unattributed" not in arc["2026-07-09"] and "unattributed" not in arc["2026-07-10"]


def test_a_released_copy_of_a_set_bundle_attributes_like_the_live_one():
    """A cut release copies a set's bundle verbatim under /data/releases/<tag>/bundles/, and the frozen
    copy is matched by file name like every other release bundle. FAILS IF it lands in
    `unattributed` or loses its kind."""
    lines = [_line("/data/releases/v1.2.0/bundles/sample-survey-processing-alt-2018-edi.zip",
                   "203.0.113.5", size=4321)]
    stats = AGG.aggregate(None, lines, AGG.build_reverse_map(_manifest_with_sets()),
                          AGG.GeoIP.load(_DBIP), _RUN)
    assert stats["totals"]["unattributed"] == 0
    assert stats["downloads"]["by_kind"] == {"processing": 1}
    assert stats["downloads"]["by_survey"]["CI Sample Survey"]["bundles"] == 1


def test_a_manifest_without_sets_counts_exactly_as_before():
    """A manifest with no `other_processing` key, or an empty list, gives the same reverse map and the
    same stats as before for every existing download, and a set url it does not list is still an
    unknown download. FAILS IF the new list changes any existing count, or a set url is credited
    without a manifest row."""
    plain = json.loads(_MANIFEST.read_text(encoding="utf-8"))
    empty = dict(plain, other_processing=[])
    base = AGG.build_reverse_map(plain)
    assert AGG.build_reverse_map(empty) == base
    assert {u: r for u, r in AGG.build_reverse_map(_manifest_with_sets()).items()
            if u != _SET_URL} == base
    geoip = AGG.GeoIP.load(_DBIP)
    known = _set_lines()[:2]
    assert (AGG.aggregate(None, known, AGG.build_reverse_map(_manifest_with_sets()), geoip, _RUN)
            == AGG.aggregate(None, known, base, geoip, _RUN))
    stats = AGG.aggregate(None, _set_lines(), base, geoip, _RUN)
    assert stats["totals"]["unattributed"] == 2
    assert "processing" not in stats["downloads"]["by_kind"]


def test_malformed_or_unjoinable_set_rows_never_override_or_invent_a_survey():
    """A set row that is not a mapping, has no url, or shares a url with a file or bundle row adds
    nothing and overrides nothing; a row whose slug no bundle row of the manifest carries has no
    survey label to be credited to and is not indexed, so its download stays an unknown download
    rather than a survey the build never served. FAILS IF a malformed row raises, overrides a bundle,
    or a slug becomes a survey of its own."""
    manifest = _manifest_with_sets(
        "not-a-row", _set_row(url=...), _set_row(url="bundles/sample-survey-edi.zip"),
        _set_row(survey="No Such Survey", slug="no-such-survey",
                 url="bundles/no-such-survey-processing-alt-edi.zip"),
        _set_row(slug="no-such-survey", url="bundles/no-such-survey-processing-name-edi.zip"),
        _set_row(survey="sample-survey", slug="no-such-survey",
                 url="bundles/no-such-survey-processing-slug-edi.zip"))
    rmap = AGG.build_reverse_map(manifest)
    assert rmap == AGG.build_reverse_map(json.loads(_MANIFEST.read_text(encoding="utf-8")))
    assert rmap["bundles/sample-survey-edi.zip"]["kind"] == "bundle"


def test_a_set_or_bundle_row_whose_slug_is_not_a_string_never_crashes():
    """A set or bundle row whose slug is not a usable string stops nothing.

    A set row whose slug is a list, a mapping, a number, null or empty is not indexed. A bundle row
    whose slug is a list still resolves as a bundle while lending no label to any set, with or
    without an `other_processing` list. FAILS IF any of these raises, or such a set row is credited.
    """
    plain = json.loads(_MANIFEST.read_text(encoding="utf-8"))
    base = AGG.build_reverse_map(plain)
    for slug in (["sample-survey"], {"slug": "sample-survey"}, 7, None, ""):
        bad = dict(plain, other_processing=[_set_row(slug=slug)])
        assert AGG.build_reverse_map(bad) == base, slug
    odd = {"bundles": [{"url": "bundles/odd-edi.zip", "survey": "Odd Survey", "slug": ["odd"],
                        "format": "edi-zip"}]}
    for manifest in (odd, dict(odd, other_processing=[
            _set_row(survey="Odd Survey", slug="odd", url="bundles/odd-processing-alt-edi.zip"),
            _set_row(survey="Odd Survey", slug=["odd"],
                     url="bundles/odd-processing-alt-edi.zip")])):
        rmap = AGG.build_reverse_map(manifest)
        assert set(rmap) == {"bundles/odd-edi.zip"}
        assert rmap["bundles/odd-edi.zip"]["kind"] == "bundle"


def test_a_set_row_whose_format_is_not_a_non_empty_string_is_not_indexed():
    """A set row without a usable format is not indexed.

    With a format that is a list, a mapping, a number, null, an empty string or absent, the set's
    download is unattributed, as it is for a manifest without sets, and the fold of every other
    download goes on. FAILS IF such a row is indexed, or its download raises or is credited.
    """
    plain = json.loads(_MANIFEST.read_text(encoding="utf-8"))
    base = AGG.build_reverse_map(plain)
    geoip = AGG.GeoIP.load(_DBIP)
    expected = AGG.aggregate(None, _set_lines(), base, geoip, _RUN)
    for fmt in (["edi-zip"], {"edi-zip": "edi-zip"}, 7, None, "", ...):
        bad = dict(plain, other_processing=[_set_row(format=fmt)])
        rmap = AGG.build_reverse_map(bad)
        assert rmap == base, fmt
        assert AGG.aggregate(None, _set_lines(), rmap, geoip, _RUN) == expected, fmt


def test_an_other_processing_value_that_is_not_a_list_carries_no_sets():
    """A manifest whose `other_processing` value is a number, a boolean, a mapping (even one shaped
    like a set row), a string or null carries no sets: the reverse map is the one a manifest without
    the key gives, and nothing raises. FAILS IF any of the five shapes raises or indexes a set."""
    plain = json.loads(_MANIFEST.read_text(encoding="utf-8"))
    base = AGG.build_reverse_map(plain)
    row = _set_row()
    outcome = {}
    for value in (7, True, row, _SET_URL, None):
        try:
            outcome[repr(value)] = AGG.build_reverse_map(dict(plain, other_processing=value)) == base
        except Exception as exc:  # noqa: BLE001 -- a raise of any type is the outcome the assertion prints
            outcome[repr(value)] = type(exc).__name__
    assert outcome == {repr(v): True for v in (7, True, row, _SET_URL, None)}


def test_a_set_row_is_indexed_only_when_its_url_is_a_bundle_path():
    """A set is a zip in bundles/, so a set row whose url is anywhere else (a station file folder, a
    folder below bundles/, a url joined onto a non-empty base_url) is not indexed and its download is
    unattributed. Under a base_url a set behaves as the survey's own bundles do: neither is credited.
    Two set rows with one url resolve to the first. FAILS IF a set url outside bundles/<file> is
    credited, or a later row with the same url replaces the first."""
    plain = json.loads(_MANIFEST.read_text(encoding="utf-8"))
    base = AGG.build_reverse_map(plain)
    geoip = AGG.GeoIP.load(_DBIP)
    for url in ("edi/sample-survey/alt-2018.zip", "bundles/alt/sample-survey-alt-2018-edi.zip"):
        manifest = _manifest_with_sets(_set_row(url=url))
        assert AGG.build_reverse_map(manifest) == base, url
        stats = AGG.aggregate(None, [_line("/data/" + url, "192.0.2.9", size=4321)],
                              AGG.build_reverse_map(manifest), geoip, _RUN)
        assert stats["totals"]["unattributed"] == 1, url
        assert stats["downloads"]["by_kind"] == {"unattributed": 1}, url

    root = "https://198.51.100.20/data/"
    joined = dict(plain, base_url=root,
                  bundles=[dict(r, url=root + r["url"]) for r in plain["bundles"]],
                  other_processing=[_set_row(url=root + _SET_URL)])
    rmap = AGG.build_reverse_map(joined)
    assert all(r["kind"] != "processing" for r in rmap.values())
    stats = AGG.aggregate(None, _set_lines()[1:3], rmap, geoip, _RUN)
    assert stats["totals"]["unattributed"] == 2
    assert stats["downloads"]["by_kind"] == {"unattributed": 2}

    first, second = _set_row(), _set_row(id="alt-2019", format="xml-zip")
    assert AGG.build_reverse_map(_manifest_with_sets(first, second))[_SET_URL]["format"] == "edi-zip"


def test_a_set_download_counts_as_an_edi_zip_not_as_a_single_edi_file():
    """In the format dimension a set of EDI files is a zip of EDIs, so its download counts under
    `edi-zip` beside the survey's own EDI zip, and `edi` keeps meaning single station files only. The
    kind still keeps the set apart from the survey's bundle. FAILS IF a set download is added to the
    single-file `edi` count at any grain."""
    stats = AGG.aggregate(None, _set_lines(), AGG.build_reverse_map(_manifest_with_sets()),
                          AGG.GeoIP.load(_DBIP), _RUN)
    assert stats["downloads"]["by_format"] == {"edi": 1, "edi-zip": 3}
    assert stats["monthly"][-1]["formats"] == {"edi": 1, "edi-zip": 3}
    daily = {d["date"]: d for d in stats["daily"]}
    assert daily["2026-07-09"]["formats"] == {"edi-zip": 1}
    assert stats["downloads"]["by_dataset"][_SET_URL]["format"] == "edi-zip"
