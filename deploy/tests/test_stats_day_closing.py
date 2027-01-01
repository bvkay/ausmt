"""When the usage statistics job may close a day, and what it does when it cannot
(deploy/scripts/aggregate_stats.py, with the pull record deploy/frontdoor/ship-frontdoor-logs.sh writes).

A folded day is never read again, so closing one without its logs loses them for good, and replacing
a history that cannot be read loses everything before it. Every test drives main() over a data dir in
tmp_path and reads the files it leaves and its exit code. The day under test is DAY; NIGHT is the
first pass that could close it.
"""
from __future__ import annotations

import datetime as dt
import gzip
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[2]
_SCRIPT = _REPO / "deploy" / "scripts" / "aggregate_stats.py"
_SHIP = _REPO / "deploy" / "frontdoor" / "ship-frontdoor-logs.sh"
_FIXTURES = Path(__file__).resolve().parent / "fixtures"
_SH = shutil.which("sh")

_spec = importlib.util.spec_from_file_location("aggregate_stats", _SCRIPT)
AGG = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(AGG)
INPUTS = sys.modules["stats_inputs"]

BEFORE, DAY, NEXT = "2026-07-09", "2026-07-10", "2026-07-11"
NIGHT = "2026-07-11T03:40:00Z"
RECORD = "frontdoor-pull.json"


def _visit(date: str, addr: str = "203.0.113.0") -> str:
    epoch = dt.datetime.fromisoformat(f"{date}T05:00:00+00:00").timestamp()
    return json.dumps({"ts": epoch, "status": 200, "size": 1000, "request": {
        "method": "GET", "uri": "/data/catalogue.json", "client_ip": addr, "remote_ip": addr,
        "headers": {"User-Agent": ["Mozilla/5.0 (X11) AppleWebKit/537"]}}}) + "\n"


def _at(stamp: str) -> float:
    return dt.datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()


class Box:
    """A host with both logs, a served manifest and a history closed through BEFORE."""

    def __init__(self, root: Path, monkeypatch, *, pulls: bool = True, history: bool = True):
        self.mp = monkeypatch
        self.logs = root / "data" / "logs" / "caddy"
        self.state = root / "data" / "gateway" / "state"
        self.manifest = root / "data" / "site-data" / "current" / "manifest.json"
        for d in (self.logs, self.state, self.manifest.parent):
            d.mkdir(parents=True)
        shutil.copy(_FIXTURES / "manifest.engine-truth.json", self.manifest)
        for name in [k for k in os.environ if k.startswith(("AUSMT_STATS_", "AUSMT_FRONTDOOR_"))]:
            monkeypatch.delenv(name)
        monkeypatch.setenv("AUSMT_DATA_DIR", str(root / "data"))
        monkeypatch.setenv("AUSMT_STATS_DBIP_CSV", str(_FIXTURES / "dbip-country-lite.sample.csv"))
        if pulls:
            monkeypatch.setenv("AUSMT_FRONTDOOR_LOG_REMOTE", "caddylog@front-door:")
        self.log("access.json", BEFORE)
        if pulls:
            self.log("access-frontdoor.json", BEFORE)
            self.pulled("2026-07-10T03:00:20Z")
        if history:
            assert self.fold("2026-07-10T03:40:00Z") == 0
            assert self.stats()["last_folded_date"] == BEFORE

    @property
    def file(self) -> Path:
        return self.state / "stats.json"

    def log(self, name: str, *dates: str) -> Path:
        path = self.logs / name
        path.write_text("".join(_visit(d) for d in dates), encoding="utf-8")
        return path

    def pulled(self, stamp: str) -> None:
        (self.logs / RECORD).write_text(json.dumps({"last_good_pull": stamp}), encoding="utf-8")

    def fold(self, now: str) -> int:
        self.mp.setenv("AUSMT_STATS_NOW", now)
        return AGG.main([])

    def stats(self) -> dict:
        return json.loads(self.file.read_text(encoding="utf-8"))

    def visits(self) -> dict[str, int]:
        return {d["date"]: d["visits"] for d in self.stats()["daily"]}

    def archived(self) -> list[str]:
        lines = (self.state / "daily_archive.jsonl").read_text(encoding="utf-8").splitlines()
        return [json.loads(ln)["date"] for ln in lines]


# ---- unreadable or damaged history ----------------------------------------------------------------
def _without(key):
    return lambda doc: json.dumps({k: v for k, v in doc.items() if k != key})


def _with(**changes):
    return lambda doc: json.dumps({**doc, **changes})


_DAMAGE = {
    "empty": lambda doc: "",
    "cut short": lambda doc: json.dumps(doc)[:-40],
    "not an object": lambda doc: "[]",
    "an empty object": lambda doc: "{}",
    "no watermark": _with(last_folded_date=None),
    "a watermark that is no day": _with(last_folded_date="2026-02-30"),
    "no totals": _without("totals"),
    "no months": _without("monthly"),
    "a null daily list": _with(daily=None),
    "a country map that is a list": _with(countries=[]),
    "a month row that is text": _with(monthly=["2026-07"]),
    "a total that is text": lambda doc: json.dumps(
        {**doc, "totals": {**doc["totals"], "downloads": "many"}}),
    "a survey count that is null": lambda doc: json.dumps(
        {**doc, "downloads": {**doc["downloads"], "by_survey": {"a": {"downloads": None}}}}),
    "a newer schema": _with(schema=99),
    "a watermark in the future": _with(last_folded_date="2099-01-01"),
    "a watermark on the day of the pass": _with(last_folded_date=NEXT),
    "a total that is an object": lambda doc: json.dumps(
        {**doc, "totals": {**doc["totals"], "visits": {}}}),
    "a day count that is an object": lambda doc: json.dumps(
        {**doc, "daily": [{**doc["daily"][0], "visits": {}}]}),
    "a day's network count that is an object": lambda doc: json.dumps(
        {**doc, "daily": [{**doc["daily"][0], "networks": {}}]}),
    "a month's label counter that is an object": lambda doc: json.dumps(
        {**doc, "monthly": [{**doc["monthly"][0], "label_days": {}}]}),
    "an operator count that is an object": lambda doc: json.dumps(
        {**doc, "totals": {**doc["totals"], "operator": {"downloads": {}}}}),
    "a month map that is a number": lambda doc: json.dumps(
        {**doc, "monthly": [{**doc["monthly"][0], "surveys": 3}]}),
    "no hand-offs": _without("handoffs"),
    "no country detail": _without("by_country_detail"),
    "no states": _without("by_state"),
    "no API total": lambda doc: json.dumps(
        {**doc, "totals": {k: v for k, v in doc["totals"].items() if k != "api_requests"}}),
    "an emptied month list": _with(monthly=[]),
    "an emptied hand-off block": _with(handoffs={}),
    "a day row with no visits": lambda doc: json.dumps(
        {**doc, "daily": [{k: v for k, v in doc["daily"][0].items() if k != "visits"}]}),
    "a month row with no bytes": lambda doc: json.dumps(
        {**doc, "monthly": [{k: v for k, v in doc["monthly"][0].items() if k != "download_bytes"}]}),
    "a month with an emptied hand-off block": lambda doc: json.dumps(
        {**doc, "monthly": [{**doc["monthly"][0], "handoffs": {}}]}),
}


@pytest.mark.parametrize("damage", _DAMAGE.values(), ids=_DAMAGE.keys())
def test_a_damaged_history_is_refused_and_left_alone(tmp_path, monkeypatch, capsys, damage):
    """FAILS IF a statistics file that cannot be trusted is replaced, the archive grows, or the job reports success."""
    box = Box(tmp_path, monkeypatch, pulls=False)
    box.log("access.json", BEFORE, DAY)
    broken = damage(box.stats())
    box.file.write_text(broken, encoding="utf-8")
    before = box.archived()
    assert box.fold(NIGHT) == 1
    assert box.file.read_text(encoding="utf-8") == broken
    assert box.archived() == before
    assert "REFUSED" in capsys.readouterr().err


def test_a_history_of_a_box_nobody_visited_is_healthy(tmp_path, monkeypatch):
    """FAILS IF the empty lists of a host with no request yet read as damage."""
    box = Box(tmp_path, monkeypatch, pulls=False, history=False)
    box.log("access.json")
    assert box.fold("2026-07-10T03:40:00Z") == 0
    assert box.stats()["archive_through"] == BEFORE and box.stats()["monthly"] == []
    box.log("access.json", DAY)
    assert box.fold(NIGHT) == 0 and box.visits() == {DAY: 1}


def test_a_history_that_is_not_text_or_cannot_be_opened_is_refused(tmp_path, monkeypatch):
    """FAILS IF undecodable bytes, or a link to nothing, read as a first run."""
    box = Box(tmp_path, monkeypatch, pulls=False)
    box.file.write_bytes(b"\xff\xfe\x00")
    assert box.fold(NIGHT) == 1
    assert box.file.read_bytes() == b"\xff\xfe\x00"
    box.file.unlink()
    box.file.symlink_to(tmp_path / "gone.json")
    assert box.fold(NIGHT) == 1
    assert box.file.is_symlink()


def test_a_history_older_than_the_hand_offs_is_healthy(tmp_path, monkeypatch):
    """FAILS IF a month that never measured hand-offs, or a day row that holds only the two oldest
    counts, reads as damage."""
    box = Box(tmp_path, monkeypatch, pulls=False)
    box.log("access.json", DAY)
    doc = box.stats()
    del doc["monthly"][0]["handoffs"]
    doc["daily"] = [{k: doc["daily"][0][k] for k in ("date", "downloads", "visits")}]
    box.file.write_text(json.dumps(doc), encoding="utf-8")
    assert box.fold(NIGHT) == 0 and box.visits() == {BEFORE: 1, DAY: 1}


def test_a_true_first_run_still_works(tmp_path, monkeypatch):
    """FAILS IF a host with no statistics file cannot start one."""
    box = Box(tmp_path, monkeypatch, history=False)
    assert box.fold("2026-07-10T03:40:00Z") == 0
    assert box.visits() == {BEFORE: 2}


def test_a_history_from_the_first_schema_is_still_upgraded(tmp_path, monkeypatch):
    """FAILS IF the damage check refuses a healthy file written before the monthly rows existed."""
    box = Box(tmp_path, monkeypatch, pulls=False)
    box.log("access.json", DAY)
    box.file.write_text(json.dumps({
        "schema": 1, "since": BEFORE, "last_folded_date": BEFORE, "countries": {"AU": 4},
        "totals": {"downloads": 3, "visits": 1},
        "downloads": {"by_format": {"edi": 3}, "by_survey": {"a": 3}, "by_dataset": {
            "/data/edi/a/x.edi": {"survey": "a", "station": None, "format": "edi", "downloads": 3}}},
        "daily": [{"date": BEFORE, "downloads": 3, "visits": 1}]}), encoding="utf-8")
    assert box.fold(NIGHT) == 0
    assert box.stats()["totals"]["visits"] == 2 and box.stats()["totals"]["downloads"] == 3


# ---- a day waits for its inputs -------------------------------------------------------------------
def _no_dir(box):
    box.logs.rename(box.logs.with_name("away"))
    return lambda: box.logs.with_name("away").rename(box.logs)


def _no_file(name):
    def remove(box):
        kept = box.logs.parent / name
        (box.logs / name).rename(kept)
        return lambda: kept.rename(box.logs / name)
    return remove


def _no_manifest(box):
    text = box.manifest.read_text(encoding="utf-8")
    box.manifest.write_text("{", encoding="utf-8")
    return lambda: box.manifest.write_text(text, encoding="utf-8")


def _unreadable(name):
    def lock(box):
        (box.logs / name).chmod(0)
        return lambda: (box.logs / name).chmod(0o644)
    return lock


_MISSING = {
    "log dir": _no_dir,
    "box log": _no_file("access.json"),
    "front-door log": _no_file("access-frontdoor.json"),
    "pull record": _no_file(RECORD),
    "manifest": _no_manifest,
    "unreadable box log": _unreadable("access.json"),
}


@pytest.mark.parametrize("take_away", _MISSING.values(), ids=_MISSING.keys())
def test_a_day_with_a_missing_input_stays_open_and_folds_later(tmp_path, monkeypatch, capsys, take_away):
    """FAILS IF the day closes without the input, the pass reports success, the message does not name
    the open day, or the later pass that has the input does not count the day once and in full."""
    if take_away is _MISSING["unreadable box log"] and os.geteuid() == 0:
        pytest.skip("root can read a file of any mode, so the fault cannot be staged")
    box = Box(tmp_path, monkeypatch)
    box.log("access.json", BEFORE, DAY)
    box.log("access-frontdoor.json", BEFORE, DAY)
    box.pulled("2026-07-11T03:00:20Z")
    written = box.file.read_bytes()
    give_back = take_away(box)
    assert box.fold(NIGHT) == 1
    assert box.file.read_bytes() == written
    err = capsys.readouterr().err
    assert "HELD" in err and DAY in err, err
    give_back()
    assert box.fold("2026-07-11T09:00:00Z") == 0
    assert box.visits() == {BEFORE: 2, DAY: 2}
    assert box.archived() == [BEFORE, DAY]
    assert "incomplete_days" not in box.stats()


def test_lines_pulled_after_the_fold_are_counted(tmp_path, monkeypatch):
    """FAILS IF a day closes on a pull that began before the day ended, so that the lines a later pull
    brings are skipped."""
    box = Box(tmp_path, monkeypatch)
    box.log("access.json", BEFORE, DAY, NEXT)
    box.log("access-frontdoor.json", BEFORE)
    box.pulled("2026-07-10T23:59:59Z")
    assert box.fold(NIGHT) == 1
    assert box.visits() == {BEFORE: 2}
    box.log("access-frontdoor.json", BEFORE, DAY, DAY, NEXT)
    box.pulled("2026-07-12T00:00:00Z")
    assert box.fold("2026-07-12T03:40:00Z") == 0
    assert box.visits() == {BEFORE: 2, DAY: 3, NEXT: 2}


def test_only_the_days_a_pull_covers_close(tmp_path, monkeypatch):
    """FAILS IF one open day holds back an earlier day whose logs are all in, or the pass that leaves
    a day open reports success."""
    box = Box(tmp_path, monkeypatch)
    box.log("access.json", BEFORE, DAY, NEXT)
    box.log("access-frontdoor.json", BEFORE, DAY)
    box.pulled("2026-07-11T20:00:00Z")
    assert box.fold("2026-07-12T03:40:00Z") == 1
    assert box.stats()["last_folded_date"] == DAY and box.visits() == {BEFORE: 2, DAY: 2}


@pytest.mark.parametrize("record", ["", "[]", '{"last_good_pull": null}', '{"last_good_pull": "today"}',
                                    '{"last_good_pull": "2026-07-11T06:00:00Z"}'])
def test_a_pull_record_that_proves_nothing_holds_the_day(tmp_path, monkeypatch, record):
    """FAILS IF an unreadable record, or one stamped ahead of the clock, counts as a good pull."""
    box = Box(tmp_path, monkeypatch)
    (box.logs / RECORD).write_text(record, encoding="utf-8")
    assert box.fold(NIGHT) == 1
    assert box.stats()["last_folded_date"] == BEFORE


def test_a_lost_pull_setting_does_not_close_days(tmp_path, monkeypatch):
    """FAILS IF removing AUSMT_FRONTDOOR_LOG_REMOTE by accident lets days close with no pull."""
    box = Box(tmp_path, monkeypatch)
    monkeypatch.delenv("AUSMT_FRONTDOOR_LOG_REMOTE")
    assert box.fold(NIGHT) == 1
    assert box.stats()["last_folded_date"] == BEFORE


def test_an_unreadable_file_with_no_line_of_an_open_day_holds_nothing(tmp_path, monkeypatch):
    """FAILS IF an old roll nobody can open stops days it cannot hold a line for."""
    if os.geteuid() == 0:
        pytest.skip("root can read a file of any mode, so the fault cannot be staged")
    box = Box(tmp_path, monkeypatch, pulls=False)
    old = box.log("access-2026-07-09T00-00-00.000.json", "2026-07-08")
    os.utime(old, (_at("2026-07-09T00:00:00Z"),) * 2)
    old.chmod(0)
    box.log("access.json", DAY)
    assert box.fold(NIGHT) == 0
    os.utime(old, (_at("2026-07-11T00:00:00Z"),) * 2)
    assert box.fold("2026-07-12T03:40:00Z") == 1


# ---- how long a day may stay open -----------------------------------------------------------------
def test_an_open_day_closes_short_on_the_sixth_day_and_is_listed(tmp_path, monkeypatch, capsys):
    """During an outage each day waits until the pass six days after it, then closes on what arrived.
    FAILS IF it closes earlier or later, more than one day closes in a pass, the day is not listed in
    incomplete_days, or the pass reports success."""
    box = Box(tmp_path, monkeypatch)
    box.log("access.json", BEFORE, DAY, NEXT)
    for night in range(11, 16):
        assert box.fold(f"2026-07-{night}T03:40:00Z") == 1
        assert box.stats()["last_folded_date"] == BEFORE, night
    capsys.readouterr()
    assert box.fold("2026-07-16T03:40:00Z") == 1
    assert box.stats()["last_folded_date"] == DAY
    assert box.stats()["incomplete_days"] == [DAY]
    assert box.visits() == {BEFORE: 2, DAY: 1}
    assert "SHORT" in capsys.readouterr().err
    # The pull works again: everything still open is counted, and the short day stays on the list.
    box.log("access-frontdoor.json", BEFORE, DAY, NEXT)
    box.pulled("2026-07-17T03:00:20Z")
    assert box.fold("2026-07-17T03:40:00Z") == 0
    assert box.visits() == {BEFORE: 2, DAY: 1, NEXT: 2}
    assert box.stats()["last_folded_date"] == "2026-07-16"
    assert box.stats()["incomplete_days"] == [DAY]


def _days(first: str, last: str) -> list[str]:
    a, b = dt.date.fromisoformat(first), dt.date.fromisoformat(last)
    return [(a + dt.timedelta(days=n)).isoformat() for n in range((b - a).days + 1)]


def _record(box, began: str) -> None:
    assert INPUTS.main(["record-pull", str(box.logs / RECORD), began]) == 0


def test_a_host_back_from_a_long_stop_keeps_the_days_a_pull_still_brings(tmp_path, monkeypatch):
    """The first pass after a stop can run before the first pull. FAILS IF it closes a day whose rolls
    the front door has, or a day whose rolls are gone is not listed as short."""
    box = Box(tmp_path, monkeypatch)
    box.log("access.json", BEFORE)
    assert box.fold("2026-07-25T03:40:00Z") == 1
    assert box.stats()["last_folded_date"] == "2026-07-18"
    assert box.stats()["incomplete_days"] == _days(DAY, "2026-07-18")
    box.log("access-frontdoor.json", "2026-07-19", "2026-07-24")
    _record(box, "2026-07-25T04:00:00Z")
    assert box.fold("2026-07-25T04:40:00Z") == 0
    assert box.visits() == {BEFORE: 2, "2026-07-19": 1, "2026-07-24": 1}
    assert box.stats()["incomplete_days"] == _days(DAY, "2026-07-18")


def test_a_pull_after_a_stop_longer_than_the_rolls_last_lists_the_lost_days(tmp_path, monkeypatch, capsys):
    """FAILS IF one good pull closes days as complete although the front door had deleted their rolls,
    or a stop shorter than that lists any day."""
    box = Box(tmp_path / "long", monkeypatch)
    _record(box, "2026-07-11T03:00:00Z")
    box.log("access-frontdoor.json", "2026-07-19", "2026-07-21")
    _record(box, "2026-07-22T03:00:00Z")
    _record(box, "2026-07-22T03:30:00Z")
    capsys.readouterr()
    assert box.fold("2026-07-22T03:40:00Z") == 1
    assert "SHORT" in capsys.readouterr().err
    assert box.stats()["last_folded_date"] == "2026-07-21"
    assert box.stats()["incomplete_days"] == _days(NEXT, "2026-07-15"), "10 July was pulled before the stop"
    assert box.fold("2026-07-22T04:40:00Z") == 0, "the days are final and do not keep the job failing"
    box = Box(tmp_path / "short", monkeypatch)
    _record(box, "2026-07-11T03:00:00Z")
    _record(box, "2026-07-18T03:00:00Z")
    assert box.fold("2026-07-18T03:40:00Z") == 0
    assert "incomplete_days" not in box.stats()


@pytest.mark.parametrize("record", [None, "{", '{"last_good_pull": "2027-01-01T00:00:00Z"}',
                                    '{"last_good_pull": "2026-07-21T03:00:00Z", "gaps": [["x", 1]]}'])
def test_a_pull_with_no_earlier_record_vouches_only_for_what_the_front_door_keeps(tmp_path, monkeypatch, record):
    """The first pull after an update, or after a damaged record. FAILS IF it closes an older open day as
    complete, or lists a day the front door still held."""
    box = Box(tmp_path, monkeypatch)
    (box.logs / RECORD).unlink()
    if record is not None:
        (box.logs / RECORD).write_text(record, encoding="utf-8")
    _record(box, "2026-07-22T03:00:00Z")
    assert box.fold("2026-07-22T03:40:00Z") == 1
    assert box.stats()["incomplete_days"] == _days(DAY, "2026-07-15")
    _record(box, "2026-07-23T03:00:00Z")
    assert box.fold("2026-07-23T03:40:00Z") == 0


@pytest.mark.parametrize("gaps", ['"none"', "[[]]", '[["2026-07-10", null]]'])
def test_gaps_that_cannot_be_read_hold_the_day(tmp_path, monkeypatch, gaps):
    """FAILS IF a damaged list of gaps reads as no gap."""
    box = Box(tmp_path, monkeypatch)
    (box.logs / RECORD).write_text(f'{{"last_good_pull": "2026-07-11T03:00:20Z", "gaps": {gaps}}}',
                                   encoding="utf-8")
    assert box.fold(NIGHT) == 1
    assert box.stats()["last_folded_date"] == BEFORE


@pytest.mark.parametrize("path", ["frontdoor/Caddyfile", "docker/caddy/Caddyfile"])
def test_the_gap_rule_uses_the_age_the_web_servers_really_keep(path):
    """FAILS IF roll_keep_for changes in either Caddyfile and the constant does not follow."""
    caddy = (_REPO / "deploy" / path).read_text(encoding="utf-8")
    assert re.findall(r"^\s*roll_keep_for\s+(\S+)", caddy, flags=re.M) == [f"{INPUTS.FRONTDOOR_KEEP_DAYS * 24}h"]


def test_a_damaged_archive_holds_the_day_it_may_have_lines_for(tmp_path, monkeypatch, capsys):
    """FAILS IF a cut-short compressed roll is skipped in silence and its day closes without it."""
    box = Box(tmp_path, monkeypatch, pulls=False)
    box.log("access.json", NEXT)
    roll = box.logs / "access-2026-07-10T23-00-00.000.json.gz"
    whole = gzip.compress((_visit(DAY) * 50).encode())
    roll.write_bytes(whole[:len(whole) // 2])
    os.utime(roll, (_at("2026-07-10T23:00:00Z"),) * 2)
    assert box.fold(NIGHT) == 1
    assert box.stats()["last_folded_date"] == BEFORE and roll.name in capsys.readouterr().err
    roll.write_bytes(whole)
    assert box.fold(NIGHT) == 0 and box.visits() == {BEFORE: 1, DAY: 50}


def test_with_no_log_at_all_a_day_never_closes(tmp_path, monkeypatch, capsys):
    """FAILS IF a data disk that is not mounted costs days: there is nothing to count and nothing that
    waiting could lose, so the day stays open however long it takes."""
    box = Box(tmp_path, monkeypatch, pulls=False)
    box.logs.rename(box.logs.with_name("away"))
    assert box.fold("2026-09-30T03:40:00Z") == 1
    assert box.stats()["last_folded_date"] == BEFORE
    assert "closes short" not in capsys.readouterr().err


def test_a_held_day_keeps_no_raw_log_past_its_retention(tmp_path, monkeypatch):
    """FAILS IF a pulled copy outlives AUSMT_STATS_LOG_RETAIN_DAYS because the days it holds are open,
    or a copy the fold passed long ago stays because the pass closed nothing."""
    box = Box(tmp_path, monkeypatch)
    passed = box.log("access-frontdoor-passed.json", "2026-07-05")
    os.utime(passed, (_at("2026-07-05T06:00:00Z"),) * 2)
    waiting = box.log("access-frontdoor-waiting.json", DAY)
    os.utime(waiting, (_at("2026-07-10T06:00:00Z"),) * 2)
    assert box.fold("2026-07-13T03:40:00Z") == 1
    assert not passed.exists() and waiting.exists()
    for night in range(14, 19):
        box.fold(f"2026-07-{night}T03:40:00Z")
    assert not waiting.exists(), "seven days after it was written the copy is gone"
    assert [AGG.hold_days_for(n) for n in (0, 1, 3, 7, 30)] == [6, 1, 3, 6, 6]


def _copy(box, stamp: str) -> Path:
    path = box.log("access-frontdoor-waiting.json", stamp[:10])
    os.utime(path, (_at(stamp),) * 2)
    return path


def _first_run(box):
    box.file.unlink(missing_ok=True)
    (box.logs / RECORD).unlink()


def _refused(box):
    box.file.write_text("{", encoding="utf-8")


def _backlog(box):
    box.manifest.write_text("{", encoding="utf-8")


def _locked(box):
    for path in box.logs.glob("access*"):
        path.chmod(0)


@pytest.mark.parametrize("state", [_first_run, _refused, _backlog, _locked])
def test_no_held_state_keeps_a_pulled_copy_past_its_retention(tmp_path, monkeypatch, state):
    """FAILS IF a pulled copy is on disk after the first pass more than seven days after it was written,
    or goes earlier, while the job holds a first run, refuses its history, works through a backlog or
    cannot read its logs."""
    if state is _locked and os.geteuid() == 0:
        pytest.skip("root can read a file of any mode, so the fault cannot be staged")
    box = Box(tmp_path, monkeypatch)
    copy = _copy(box, "2026-07-19T06:00:00Z")
    history = box.file.read_text(encoding="utf-8")
    state(box)
    for night in ("2026-07-20", "2026-07-25", "2026-07-26"):
        assert box.fold(f"{night}T03:40:00Z") == 1
        assert copy.exists(), night
    assert box.fold("2026-07-27T03:40:00Z") == 1
    assert not copy.exists()
    if state is _first_run:
        return
    if state is _refused:
        assert box.file.read_text(encoding="utf-8") == "{"
        box.file.write_text(history, encoding="utf-8")
        box.pulled("2026-07-27T04:00:00Z")
        assert box.fold("2026-07-27T04:40:00Z") == 1
    assert box.stats()["incomplete_days"] == _days(DAY, "2026-07-20"), "19 July went with the copy"


# ---- a job that could not count for a week --------------------------------------------------------
def _nights(box, last: int, *, begin: int = 11) -> None:
    """Hourly pulls stay good and the job runs each night, from `begin` to `last` July."""
    for night in range(begin, last + 1):
        copy = box.log(f"access-frontdoor-2026-07-{night - 1}.json", f"2026-07-{night - 1}")
        os.utime(copy, (_at(f"2026-07-{night - 1}T23:00:00Z"),) * 2)
        _record(box, f"2026-07-{night}T03:00:00Z")
        box.fold(f"2026-07-{night}T03:40:00Z")


def test_days_whose_copies_expired_while_the_history_was_refused_are_listed(tmp_path, monkeypatch, capsys):
    """FAILS IF a history that reads again after more than a week closes, as complete, days whose pulled
    copies the job itself removed, or any day after those is listed, or the job keeps failing."""
    box = Box(tmp_path, monkeypatch)
    history = box.file.read_text(encoding="utf-8")
    box.file.write_text("{", encoding="utf-8")
    _nights(box, 20)
    box.file.write_text(history, encoding="utf-8")
    capsys.readouterr()
    assert box.fold("2026-07-20T09:00:00Z") == 1
    err = capsys.readouterr().err
    assert "SHORT" in err and "deleted" in err
    assert box.stats()["last_folded_date"] == "2026-07-19"
    assert box.stats()["incomplete_days"] == _days(DAY, "2026-07-13")
    assert set(_days("2026-07-13", "2026-07-19")) <= set(box.visits())
    _nights(box, 21, begin=21)
    assert box.fold("2026-07-21T04:40:00Z") == 0, "the days are final and do not keep the job failing"
    assert box.stats()["incomplete_days"] == _days(DAY, "2026-07-13")


def test_a_history_repaired_within_the_week_loses_no_day(tmp_path, monkeypatch):
    """FAILS IF a short refusal lists a day although every log was still there."""
    box = Box(tmp_path, monkeypatch)
    history = box.file.read_text(encoding="utf-8")
    box.file.write_text("{", encoding="utf-8")
    _nights(box, 16)
    box.file.write_text(history, encoding="utf-8")
    assert box.fold("2026-07-16T09:00:00Z") == 0
    assert "incomplete_days" not in box.stats()
    assert box.visits() == {BEFORE: 2, **dict.fromkeys(_days(DAY, "2026-07-15"), 1)}


def test_an_older_snapshot_put_back_after_a_refusal_lists_the_days_it_cannot_recount(tmp_path, monkeypatch):
    """FAILS IF days between an old snapshot and the oldest log left close as complete."""
    box = Box(tmp_path, monkeypatch)
    old = box.file.read_text(encoding="utf-8")
    _nights(box, 25)
    assert "incomplete_days" not in box.stats()
    box.file.write_text("{", encoding="utf-8")
    _nights(box, 26, begin=26)
    box.file.write_text(old, encoding="utf-8")
    assert box.fold("2026-07-26T09:00:00Z") == 1
    assert box.stats()["incomplete_days"] == _days(DAY, "2026-07-19")


def _aged_out(box) -> Path:
    return box.state / "stats-aged-out.json"


@pytest.mark.parametrize("record", ["", "[]", '{"through": "soon"}', '{"through": "2099-01-01"}'])
def test_a_record_of_lost_logs_that_cannot_be_read_counts_as_a_loss(tmp_path, monkeypatch, record):
    """FAILS IF a damaged record, or one a wrong clock wrote, reads as no loss, or lists a day on a host
    with no day more than a week old."""
    box = Box(tmp_path, monkeypatch)
    _aged_out(box).write_text(record, encoding="utf-8")
    box.log("access.json", DAY)
    _record(box, "2026-07-11T03:00:00Z")
    assert box.fold(NIGHT) == 0 and "incomplete_days" not in box.stats()
    _record(box, "2026-07-18T03:00:00Z")
    _record(box, "2026-07-20T03:00:00Z")
    assert box.fold("2026-07-20T03:40:00Z") == 1
    assert box.stats()["incomplete_days"] == _days(NEXT, "2026-07-13")


def test_a_loss_that_cannot_be_recorded_does_not_happen(tmp_path, monkeypatch, capsys):
    """FAILS IF pulled copies are removed uncounted although the record of it could not be written."""
    box = Box(tmp_path, monkeypatch)
    copy = _copy(box, "2026-07-10T06:00:00Z")
    box.file.write_text("{", encoding="utf-8")
    _aged_out(box).mkdir()
    assert box.fold("2026-07-27T03:40:00Z") == 1
    assert copy.exists() and "no pulled log copy is removed" in capsys.readouterr().err


def test_a_disk_that_was_away_for_weeks_lists_no_day(tmp_path, monkeypatch):
    """FAILS IF nights with no log file at all count as a loss, although nothing was removed."""
    box = Box(tmp_path, monkeypatch, pulls=False)
    history = box.file.read_text(encoding="utf-8")
    box.file.write_text("{", encoding="utf-8")
    box.logs.rename(box.logs.with_name("away"))
    assert box.fold("2026-07-25T03:40:00Z") == 1
    box.logs.with_name("away").rename(box.logs)
    box.file.write_text(history, encoding="utf-8")
    assert box.fold("2026-07-25T04:40:00Z") == 0 and "incomplete_days" not in box.stats()


def test_a_clock_that_jumped_ahead_closes_no_backlog(tmp_path, monkeypatch, capsys):
    """FAILS IF one pass with the clock a month ahead closes days that have not happened, so that the
    history is refused once the clock is right."""
    box = Box(tmp_path, monkeypatch)
    for path in box.logs.glob("access*"):
        os.utime(path, (_at("2026-07-10T03:00:00Z"),) * 2)
    assert box.fold("2026-08-12T03:40:00Z") == 1
    assert box.stats()["last_folded_date"] == DAY and box.stats()["incomplete_days"] == [DAY]
    assert "check the clock" in capsys.readouterr().err
    box.log("access.json", NEXT)
    _record(box, "2026-07-12T03:00:00Z")
    assert box.fold("2026-07-12T03:40:00Z") == 0
    assert box.stats()["last_folded_date"] == NEXT


@pytest.mark.parametrize("retain,through", [("3", "2026-07-22"), ("7", "2026-07-18"), ("30", "2026-07-18"),
                                            ("0", "2026-07-18")])
def test_a_backlog_closes_up_to_the_age_the_logs_really_reach(tmp_path, monkeypatch, retain, through):
    """FAILS IF a shorter pulled-log retention does not move the point at which a backlog closes at once,
    or a longer one, or none, puts it past the week the front door keeps."""
    box = Box(tmp_path, monkeypatch)
    monkeypatch.setenv("AUSMT_STATS_LOG_RETAIN_DAYS", retain)
    _backlog(box)
    assert box.fold("2026-07-25T03:40:00Z") == 1
    assert box.stats()["last_folded_date"] == through
    assert box.stats()["incomplete_days"] == _days(DAY, through)


# ---- exit codes and healthy output ----------------------------------------------------------------
def test_every_failure_exits_non_zero(tmp_path, monkeypatch):
    """FAILS IF the job reports success with no data dir, no state dir, a failed statistics write, a
    failed archive append, or an unexpected error."""
    box = Box(tmp_path, monkeypatch, pulls=False)
    box.log("access.json", DAY)
    for name in ("write_stats_atomic", "aggregate"):
        with monkeypatch.context() as m:
            m.setattr(AGG, name, lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))
            assert box.fold(NIGHT) == 1, name
    assert box.stats()["last_folded_date"] == BEFORE
    with monkeypatch.context() as m:
        m.setattr(AGG, "append_daily_archive", lambda *a: 0)
        assert box.fold(NIGHT) == 1
    shutil.rmtree(box.state)
    assert box.fold(NIGHT) == 1
    monkeypatch.delenv("AUSMT_DATA_DIR")
    assert AGG.main([]) == 1


def test_a_recorded_pull_changes_no_figure(tmp_path, monkeypatch):
    """FAILS IF the statistics file or the archive differs by a byte between a host that records its
    pulls and one that folds the same logs with no pull configured."""
    out = []
    for pulls in (True, False):
        box = Box(tmp_path / str(pulls), monkeypatch, history=False)
        box.log("access.json", BEFORE, DAY)
        box.log("access-frontdoor.json", BEFORE, DAY, DAY)
        box.pulled("2026-07-11T03:00:20Z")
        if not pulls:
            monkeypatch.delenv("AUSMT_FRONTDOOR_LOG_REMOTE")
            (box.logs / RECORD).unlink()
        assert box.fold(NIGHT) == 0
        out.append((box.file.read_bytes(), (box.state / "daily_archive.jsonl").read_bytes()))
    assert out[0] == out[1]


# ---- the record the pull leaves -------------------------------------------------------------------
_LISTING = """-rw-r-----  10,485,760 2026/07/11 02:10:00 access-frontdoor-2026-07-11T02-10-00.000.json
-rw-r-----     120,331 2026/07/11 03:00:00 access-frontdoor.json"""


def _ship(tmp_path: Path, body: str, listing: str = _LISTING) -> tuple[subprocess.CompletedProcess, Path]:
    """Run the real script. `body` stands in for the copy; the call with no destination prints `listing`."""
    shim = tmp_path / "rsync.sh"
    (tmp_path / "listing").write_text(listing + "\n", encoding="utf-8")
    shim.write_text(f'#!/bin/sh\nfor last; do :; done\ncase "$last" in *:/) cat "{tmp_path}/listing"; '
                    f"exit 0 ;; esac\n{body}\n", encoding="utf-8")
    dest = tmp_path / "logs"
    env = {"PATH": os.environ["PATH"], "AUSMT_FRONTDOOR_LOG_REMOTE": "caddylog@front-door:",
           "AUSMT_FRONTDOOR_LOG_DEST": str(dest), "AUSMT_SHIP_RSYNC": f"sh {shim}"}
    return subprocess.run([_SH, str(_SHIP)], capture_output=True, text=True, env=env), dest / RECORD


def test_a_good_pull_records_when_it_began_and_the_fold_reads_it(tmp_path):
    """FAILS IF a good pull leaves no record, the record holds the time the copy ended, or the fold
    cannot read the record the script really writes."""
    stamp = tmp_path / "during"
    r, record = _ship(tmp_path, f"sleep 2; date -u +%Y-%m-%dT%H:%M:%SZ > '{stamp}'")
    assert r.returncode == 0, r.stderr
    began = json.loads(record.read_text(encoding="utf-8"))["last_good_pull"]
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", began)
    assert began < stamp.read_text(encoding="utf-8").strip()
    now = dt.datetime.now(dt.timezone.utc)
    covered = (dt.date.fromisoformat(began[:10]) - dt.timedelta(days=1)).isoformat()
    assert AGG.pull_state(record.parent, now)[:2] == (covered, None)
    assert [p.name for p in record.parent.iterdir()] == [RECORD]


@pytest.mark.parametrize("listing", ["", "-rw-r--r-- 10 2026/07/11 03:00:00 access.json",
                                     "-rw-r--r-- 10 2026/07/01 03:00:00 access-frontdoor-old.json"])
def test_a_pull_from_a_source_without_the_live_log_is_not_good(tmp_path, listing):
    """rsync exits 0 when it finds nothing to copy. FAILS IF such a pull leaves a record or passes, so
    that days close without the public traffic."""
    r, record = _ship(tmp_path, "exit 0", listing)
    assert r.returncode != 0 and not record.exists()
    assert "holds no access-frontdoor.json" in r.stderr


def test_a_failed_pull_leaves_the_older_record(tmp_path):
    """FAILS IF a pull that failed moves the record, or a record that cannot be written passes."""
    (tmp_path / "logs").mkdir()
    old = '{"last_good_pull": "2026-07-10T03:00:20Z"}'
    (tmp_path / "logs" / RECORD).write_text(old, encoding="utf-8")
    r, record = _ship(tmp_path, "exit 23")
    assert r.returncode != 0
    assert record.read_text(encoding="utf-8") == old
    if os.geteuid() != 0:
        record.parent.chmod(0o555)
        try:
            r, record = _ship(tmp_path, "exit 0")
        finally:
            record.parent.chmod(0o755)
        assert r.returncode != 0 and record.read_text(encoding="utf-8") == old
