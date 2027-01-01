"""What the usage statistics job may trust and close: its history file, the inputs of a day, how long
a day waits for them, and when a pulled log copy goes. Imported by aggregate_stats.py, which counts;
nothing here counts.

Run as a script it writes the record of a good front-door pull, for deploy/frontdoor/
ship-frontdoor-logs.sh:  stats_inputs.py record-pull <record file> <time the pull began>"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
from pathlib import Path
from typing import NamedTuple

# The stats.json schema version. v2 adds: per-survey volume, per-dataset volume, the station-file vs
# survey-bundle split, an API-consumer request class, per-day volume/format/kind/network detail, and the
# permanent monthly rollups. v1 files are UPGRADED IN PLACE by _coerce_prev (tolerant read, no migration
# script): every v1 field is carried forward, the new dimensions simply start accruing from the next fold.
#
# The AU state breakdown (`by_state`, cumulative and per calendar month) is an ADDITIVE v2 dimension
# and does NOT bump this number: like every other optional input to the fold it is detected by KEY
# PRESENCE, never by version, and a v2 file written before it existed reads back cleanly with the maps
# empty. Bumping the version would gate nothing and would only invite a migration step that is not
# needed. That also covers the reverse case: a file folded by a build that briefly wrote a `states` map
# onto each DAY row reads back fine here -- the key is simply carried forward untouched and ages out
# with the daily window (see _count_geo for why no day-by-state cell is written any more).
SCHEMA_VERSION = 2
UTC_FMT = "%Y-%m-%dT%H:%M:%SZ"

_ISO_DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# The pulled copies that expire: the front-door name followed by a hyphen, which covers a timestamped
# roll and a renamed retired-host copy and never the live access-frontdoor.json.
_EXPIRING_LOG_PREFIX = "access-frontdoor-"
# Written into the log dir by deploy/frontdoor/ship-frontdoor-logs.sh after each good pull and read by
# alert.sh too. The name must not match the access* log globs.
_PULL_RECORD = "frontdoor-pull.json"
# A day short of an input closes on the pass this many days after it. The front door deletes a roll
# after 7 days, so a longer wait would gain nothing and would hold raw lines past their retention.
MAX_HOLD_DAYS = 6
# roll_keep_for in deploy/frontdoor/Caddyfile, in days. A pull that comes later than this after the one
# before it finds the older rolls already deleted.
FRONTDOOR_KEEP_DAYS = 7
# Written beside stats.json by a pass that lets logs go uncounted: the last day they may have held.
_AGED_OUT_RECORD = "stats-aged-out.json"
# A web server writes its log many times a day, so logs older than this mean a wrong clock or a host
# that has only just come back.
LOG_SILENCE_DAYS = 2
# A pull can start while a fold is under way; a stamp further ahead than this is a wrong clock.
_PULL_CLOCK_SLACK = dt.timedelta(hours=1)

# What every file that carries archive_through also holds. A list and not the current empty file, so a
# part added later cannot make an older healthy file read as damaged.
_ARCHIVED_PARTS = {"": ("by_country_detail", "by_state", "by_state_detail", "by_collection", "handoffs"),
                   "totals": ("download_bytes", "unattributed", "api_requests", "bulk_export_events"),
                   "downloads": ("by_kind",)}
# The same promise for the cumulative hand-off block and for each row. A month row may lack the whole
# hand-off block, which says it was not measured, and a day row may be older than most of its fields.
_ARCHIVED_HANDOFFS = ("requests", "bytes", "unattributed", "by_survey", "by_level", "by_destination",
                      "countries")
_ARCHIVED_DAY = ("downloads", "visits")
_ARCHIVED_MONTH = ("downloads", "visits", "download_bytes", "unattributed", "api_requests", "days",
                   "seeded_days", "geo_days", "detail_days", "networks_peak", "bulk_export_events",
                   "formats", "kinds", "surveys", "countries", "by_country_detail", "by_state",
                   "by_state_detail", "downloads_by_client", "downloads_by_select", "by_collection")
# The parts of stats.json that hold counts, and the fields inside them that hold text.
_COUNT_PARTS = ("totals", "downloads", "handoffs", "countries", "by_country_detail", "by_state",
                "by_state_detail", "by_collection", "daily", "monthly")
_TEXT_FIELDS = frozenset({"survey", "station", "slug", "format", "kind", "date", "month"})


def iso_day(value) -> str | None:
    """`value` when it is a bare, real ISO day, else None."""
    if not isinstance(value, str) or not _ISO_DAY_RE.match(value):
        return None
    try:
        dt.date.fromisoformat(value)
    except ValueError:
        return None
    return value


def next_day(date_str) -> str | None:
    """The ISO day after `date_str`, or None if it is not an ISO date. It stamps `detail_since` when
    a v1 file is upgraded: the richer dimensions begin the day AFTER that file's fold watermark."""
    if not isinstance(date_str, str):
        return None
    try:
        return (dt.date.fromisoformat(date_str) + dt.timedelta(days=1)).isoformat()
    except ValueError:
        return None


def prev_day(date_str: str) -> str:
    return (dt.date.fromisoformat(date_str) - dt.timedelta(days=1)).isoformat()


def load_json(path) -> dict | None:
    if not path:
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
        return doc if isinstance(doc, dict) else None
    except (OSError, ValueError):
        return None


class HistoryFault(Exception):
    """The statistics file is there and cannot be trusted, so it must not be replaced."""


def _count_fault(value, where: str) -> str | None:
    """The path of the first value under `where` that should be a whole number and is not."""
    if isinstance(value, dict):
        for key, val in value.items():
            if key == "countries" and isinstance(val, list):
                continue
            if key in _TEXT_FIELDS and (val is None or isinstance(val, str)):
                continue
            found = _count_fault(val, f"{where}.{key}")
            if found:
                return found
        return None
    return None if type(value) is int else where


def _shape_fault(value, like, where: str = "") -> str | None:
    """The path of the first part of `value` that is not the kind `like` has there. A part that is
    absent is no fault, and a list in `like` holds one sample row."""
    if isinstance(like, list):
        if not isinstance(value, list):
            return where
        return next(filter(None, (_shape_fault(row, like[0], f"{where}[{i}]")
                                  for i, row in enumerate(value))), None) if like else None
    if isinstance(like, dict):
        if not isinstance(value, dict):
            return where
        return next(filter(None, (_shape_fault(value[key], like[key], f"{where}.{key}".lstrip("."))
                                  for key in like if key in value)), None)
    return where if type(like) is int and type(value) is not int else None


def _archived_blocks(doc: dict):
    """(where, block, required keys) for every part of a file that carries archive_through. The top
    level comes first, so a caller that stops at a missing key never reads a block that is not there."""
    for part, keys in _ARCHIVED_PARTS.items():
        yield part, doc[part] if part else doc, keys
    yield "handoffs", doc["handoffs"], _ARCHIVED_HANDOFFS
    for i, row in enumerate(doc["daily"]):
        yield f"daily[{i}]", row, _ARCHIVED_DAY
    for i, row in enumerate(doc.get("monthly", [])):
        yield f"monthly[{i}]", row, _ARCHIVED_MONTH
        if "handoffs" in row:
            yield f"monthly[{i}].handoffs", row["handoffs"], _ARCHIVED_HANDOFFS


def _missing_part(doc: dict) -> str | None:
    """The first part that a file carrying archive_through must hold and this one does not. An empty
    daily list is no fault, because a window with no request in it is empty too."""
    if not iso_day(doc.get("archive_through")):
        return None
    for where, block, keys in _archived_blocks(doc):
        for key in keys:
            if key not in block:
                return f"{where}.{key}".lstrip(".")
    counted = any(doc["totals"][key] for key in ("downloads", "visits", "api_requests"))
    return "monthly" if counted and not doc.get("monthly") else None


def _history_fault(doc, today: str, like: dict) -> str | None:
    """Why `doc` cannot be the history this job wrote, or None. The tolerant read in _coerce_prev
    drops what it does not recognise, so anything it would drop has to be refused here."""
    if not isinstance(doc, dict):
        return "it is not a JSON object"
    schema = doc.get("schema", 1)
    if type(schema) is not int or not 1 <= schema <= SCHEMA_VERSION:
        return "its schema number is not one this version reads"
    if not iso_day(doc.get("last_folded_date")):
        return "last_folded_date is missing or is not a day"
    if doc["last_folded_date"] >= today:
        return f"last_folded_date is {doc['last_folded_date']}, and at this pass that day has not ended"
    lists = ("daily", "monthly") if schema > 1 or "monthly" in doc else ("daily",)
    for key in ("totals", "downloads", "countries", *lists):
        if key not in doc:
            return f"{key} is missing"
    shape = _shape_fault(doc, like)
    if shape:
        return f"{shape} is not in its stored shape"
    for key in ("downloads", "visits"):
        if key not in doc["totals"]:
            return f"totals.{key} is missing"
    for key in ("by_format", "by_survey", "by_dataset"):
        if not isinstance(doc["downloads"].get(key), dict):
            return f"downloads.{key} is not in its stored shape"
    for part, field, day in (("daily", "date", ""), ("monthly", "month", "-01")):
        for i, row in enumerate(doc.get(part, [])):
            if not isinstance(row, dict) or not iso_day(f"{row.get(field)}{day}"):
                return f"{part}[{i}] has no valid {field}"
            found = _count_fault(row, f"{part}[{i}]")
            if found:
                return f"{found} is not a whole number"
    for key in _COUNT_PARTS:
        found = None if key in ("daily", "monthly") else _count_fault(doc.get(key, {}), key)
        if found:
            return f"{found} is not a whole number"
    lost = _missing_part(doc)
    return f"{lost} is missing" if lost else None


def load_history(stats_file, today: str, like: dict) -> dict | None:
    """The statistics file, or None when there is no file at all, which is a first run. Raises
    HistoryFault for a file that is there and cannot be read or is damaged. `today` is the UTC day of
    the pass, and `like` is an empty statistics file with one sample row in each list."""
    if not os.path.lexists(stats_file):
        return None
    try:
        doc = json.loads(Path(stats_file).read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as exc:
        raise HistoryFault(f"{type(exc).__name__}: {exc}") from exc
    fault = _history_fault(doc, today, like)
    if fault:
        raise HistoryFault(fault)
    return doc


class PullState(NamedTuple):
    """How far the pulled front-door logs reach: every line of the days up to `through`, except the
    days in `gaps`, which are (first, last) pairs whose rolls the front door had deleted before a pull
    came. A first day of None means every day up to the last one."""
    through: str | None
    fault: str | None
    gaps: tuple = ()


def _stamp(value) -> dt.datetime | None:
    try:
        return dt.datetime.strptime(value, UTC_FMT).replace(tzinfo=dt.timezone.utc)
    except (TypeError, ValueError):
        return None


def _read_gaps(doc: dict) -> tuple | None:
    """The gaps in a pull record, or None when they cannot be read."""
    gaps = doc.get("gaps", [])
    if not isinstance(gaps, list) or not all(
            isinstance(g, list) and len(g) == 2 and (g[0] is None or iso_day(g[0])) and iso_day(g[1])
            for g in gaps):
        return None
    return tuple((first, last) for first, last in gaps)


def record_pull(record: str, began: str) -> None:
    """Write the record of a good pull that began at `began`, with the gap it leaves behind the pull
    before it. With no readable earlier record, no day older than the front door's rolls is vouched for."""
    now = dt.datetime.strptime(began, UTC_FMT).replace(tzinfo=dt.timezone.utc)
    kept_from = now - dt.timedelta(days=FRONTDOOR_KEEP_DAYS)
    before = load_json(record) or {}
    last, gaps = _stamp(before.get("last_good_pull")), _read_gaps(before)
    if last is None or gaps is None or last > now:
        gaps = ((None, kept_from.date().isoformat()),)
    elif last < kept_from:
        gaps = (*gaps, (last.date().isoformat(), kept_from.date().isoformat()))
    tmp = f"{record}.tmp.{os.getpid()}"
    try:
        Path(tmp).write_text(json.dumps({"last_good_pull": began, "gaps": gaps}) + "\n", encoding="utf-8")
        os.replace(tmp, record)
    except OSError:
        Path(tmp).unlink(missing_ok=True)
        raise


def pull_state(log_dir, run_dt: dt.datetime) -> PullState | None:
    """The front-door pull, or None on a host that pulls nothing. A record left on a host whose
    setting is gone still counts as a pull, so a lost setting cannot close days short."""
    record = Path(log_dir) / _PULL_RECORD
    if not os.environ.get("AUSMT_FRONTDOOR_LOG_REMOTE", "").strip() and not os.path.lexists(record):
        return None
    if not os.path.lexists(record):
        return PullState(None, "no good pull of the front-door logs is on record")
    doc = load_json(record) or {}
    at, gaps = _stamp(doc.get("last_good_pull")), _read_gaps(doc)
    if at is None or gaps is None:
        return PullState(None, f"the pull record {record} cannot be read")
    if at > run_dt + _PULL_CLOCK_SLACK:
        return PullState(None, f"the pull record {record} is stamped in the future")
    return PullState(prev_day(min(at, run_dt).date().isoformat()), None, gaps)


def input_faults(log_dir, sources: set, skipped: list, first_open: str | None, *,
                  manifest_read: bool, pull: PullState | None) -> list[str]:
    """Every input a day cannot close without and that this pass did not have. An unreadable log file
    last written before `first_open` holds no line of an open day, so it is not among them."""
    faults = [] if manifest_read else ["the served manifest.json cannot be read"]
    if not Path(log_dir).is_dir():
        return [*faults, f"the log dir {log_dir} does not exist"]
    if "box" not in sources:
        faults.append(f"no box access log could be read in {log_dir}")
    if pull is not None and "frontdoor" not in sources:
        faults.append(f"no front-door access log could be read in {log_dir}")
    if pull is not None and pull.fault:
        faults.append(pull.fault)
    opened = -1.0 if first_open is None else dt.datetime.fromisoformat(first_open).replace(
        tzinfo=dt.timezone.utc).timestamp()
    for path in skipped:
        if os.path.isdir(path):      # a directory with a log's name is no log
            continue
        try:
            if os.stat(path).st_mtime < opened:
                continue
        except OSError:
            pass
        faults.append(f"the log file {path} cannot be read")
    return faults


def hold_days_for(retain_days: int) -> int:
    """MAX_HOLD_DAYS, or the pulled-log retention when that is shorter: a held day keeps the raw
    lines it waits with, and holding must never keep them past their stated retention."""
    return min(MAX_HOLD_DAYS, retain_days) if retain_days > 0 else MAX_HOLD_DAYS


def _aged_limit(run_dt: dt.datetime, retain_days: int) -> str:
    """The last day a pass at `run_dt` finds old enough for its logs to have been deleted: past the
    pulled-log retention, or past the week the web servers keep a roll."""
    days = min(FRONTDOOR_KEEP_DAYS, retain_days or FRONTDOOR_KEEP_DAYS)
    return (run_dt.date() - dt.timedelta(days=days)).isoformat()


def aged_out_through(stats_file, run_dt: dt.datetime, retain_days: int) -> str | None:
    """The last day whose logs may have gone before the job could count them, or None. A record that
    cannot be read, or that names a day not yet over, counts as every day old enough to be affected."""
    record = Path(stats_file).with_name(_AGED_OUT_RECORD)
    if not os.path.lexists(record):
        return None
    day = iso_day((load_json(record) or {}).get("through"))
    return day if day and day < run_dt.date().isoformat() else _aged_limit(run_dt, retain_days)


def record_aged_out(stats_file, log_dir, run_dt: dt.datetime, retain_days: int) -> bool:
    """Record that logs past their retention may go uncounted at this pass, and say whether that
    worked. With no log file there is nothing to lose and nothing is recorded."""
    if not any(Path(log_dir).glob("access*")):
        return True
    record = Path(stats_file).with_name(_AGED_OUT_RECORD)
    through = max(_aged_limit(run_dt, retain_days), aged_out_through(stats_file, run_dt, retain_days) or "")
    tmp = record.with_name(f"{record.name}.tmp.{os.getpid()}")
    try:
        tmp.write_text(json.dumps({"through": through}) + "\n", encoding="utf-8")
        os.replace(tmp, record)
    except OSError as exc:
        print(f"aggregate_stats: {record} not written ({type(exc).__name__}), so no pulled log copy is "
              f"removed", file=sys.stderr)
        return False
    return True


def expire_pulled_logs(log_dir, run_dt: dt.datetime, last_folded, retain_days: int) -> tuple[int, int]:
    """Remove the pulled front-door log copies that are past the stated raw-log retention, and
    return (removed, failed). A file goes only when all of these hold:
      * it is a regular file (never a symbolic link or a directory) whose name begins with
        _EXPIRING_LOG_PREFIX, so the live access-frontdoor.json and the box listener's own files are
        never considered;
      * its modification time is more than `retain_days` before `run_dt`;
      * its modification time is before 00:00 UTC of the day after `last_folded`, so a copy that may
        hold a line later than the watermark stays however old it is.
    0 days, no usable watermark or an unreadable directory removes nothing. Never raises."""
    if retain_days <= 0 or not log_dir or not iso_day(last_folded):
        return 0, 0
    try:
        folded_end = (dt.datetime.strptime(last_folded, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc)
                      + dt.timedelta(days=1))
        cutoff = min((run_dt - dt.timedelta(days=retain_days)).timestamp(), folded_end.timestamp())
        entries = list(os.scandir(log_dir))
    except (OSError, OverflowError, ValueError):
        return 0, 0
    removed = failed = 0
    for entry in entries:
        if not entry.name.startswith(_EXPIRING_LOG_PREFIX):
            continue
        try:
            if not entry.is_file(follow_symlinks=False):
                continue
            if entry.stat(follow_symlinks=False).st_mtime >= cutoff:
                continue
            os.unlink(entry.path)
            removed += 1
        except OSError:
            failed += 1
    return removed, failed


def expire_uncounted_logs(stats_file, log_dir, run_dt: dt.datetime, retain_days: int) -> None:
    """Expire the pulled copies on age alone, for a pass that counts nothing: waiting must not hold raw
    lines past their stated retention. The loss is recorded first, so no copy goes without a word."""
    if record_aged_out(stats_file, log_dir, run_dt, retain_days):
        expire_pulled_logs(log_dir, run_dt, prev_day(run_dt.date().isoformat()), retain_days)


def logs_are_current(log_dir, run_dt: dt.datetime) -> bool:
    """Whether any access log was written in the LOG_SILENCE_DAYS before `run_dt`. A clock that jumped
    ahead leaves every log far behind it."""
    since = (run_dt - dt.timedelta(days=LOG_SILENCE_DAYS)).timestamp()
    for path in Path(log_dir).glob("access*"):
        try:
            if path.stat().st_mtime >= since:
                return True
        except OSError:
            continue
    return False


class FoldWindow(NamedTuple):
    """The last day this pass may close (None: close nothing), and which of the days it closes are
    short of their logs."""
    through: str | None
    short: tuple[str, ...] = ()


def fold_window(prev_folded: str | None, run_dt: dt.datetime, faults: list[str],
                pull: PullState | None, *, any_log: bool, current: bool, aged_out: str | None,
                retain_days: int) -> FoldWindow:
    """Which days may close. With every input present, all complete days up to the last one the pull
    covers. A day after those closes short once it is hold_days_for() days old.

    One such day closes per pass, because a host that was switched off may fold before its first pull,
    which still brings the rest. The exception is a day so old that the front door has deleted its
    rolls or its pulled copies are due to expire: waiting gains nothing, so all of those close at once.
    That needs a `current` log, because a clock that jumped ahead makes recent days look as old. Days up
    to `aged_out` are short whenever they close. With no log at all, or no history yet, nothing closes
    short."""
    def back(days: int) -> str:
        return (run_dt.date() - dt.timedelta(days=days)).isoformat()

    last, closed = back(1), prev_folded
    if not faults:
        ready = last if pull is None or pull.through is None else min(last, pull.through)
        closed = ready if prev_folded is None else max(ready, prev_folded)
        if prev_folded is None or closed >= last:
            return FoldWindow(closed, _days_that_lost_logs(prev_folded, closed, pull, aged_out))
    if closed is None:
        return FoldWindow(None)
    first_open, through = next_day(closed), closed
    if any_log and first_open <= back(hold_days_for(retain_days)):
        through = max(first_open, _aged_limit(run_dt, retain_days)) if current else first_open
    if through == prev_folded:
        return FoldWindow(None)
    return FoldWindow(through, (*_days_that_lost_logs(prev_folded, closed, pull, aged_out),
                                *_days_after(closed, through)))


def _days_after(day: str, through: str) -> list[str]:
    days = []
    while day < through:
        day = next_day(day)
        days.append(day)
    return days


def _in_gaps(day: str, pull: PullState | None) -> bool:
    return pull is not None and any((first or day) <= day <= last for first, last in pull.gaps)


def _days_that_lost_logs(prev_folded: str | None, through: str, pull: PullState | None,
                         aged_out: str | None) -> tuple[str, ...]:
    """The newly closed days whose rolls were gone before a pull came, or whose logs went before the job
    could count them. A first run promises nothing about the days before it, so it has none."""
    if prev_folded is None:
        return ()
    return tuple(day for day in _days_after(prev_folded, through)
                 if _in_gaps(day, pull) or day <= (aged_out or ""))


def report_short_days(days: tuple[str, ...], faults: list[str], pull: PullState | None, *,
                      current: bool, aged_out: str | None) -> None:
    """Name the days that closed without all of their logs, and why. Silent when there are none."""
    if not days:
        return
    which = days[0] if len(days) == 1 else f"{len(days)} days from {days[0]} to {days[-1]}"
    why = list(faults)
    if any(_in_gaps(day, pull) for day in days):
        why.append(f"no pull came for more than {FRONTDOOR_KEEP_DAYS} days, so the front door had deleted "
                   f"logs that were never pulled")
    if days[0] <= (aged_out or ""):
        why.append(f"the job could not count for so long that logs of days up to {aged_out} may have been "
                   f"deleted first")
    if not current:
        why.append(f"no log was written in the {LOG_SILENCE_DAYS} days before this pass, so check the clock")
    print(f"aggregate_stats: SHORT -- {which} closed without all of the logs, listed in incomplete_days: "
          f"{'; '.join(why) or 'no good front-door pull covers them'}", file=sys.stderr)


def report_open_days(first_open: str | None, faults: list[str], pull: PullState | None,
                      hold_days: int, *, any_log: bool) -> None:
    """Say which day waits, for what, and when it closes short."""
    why = "; ".join(faults) or f"the last good front-door pull covers days up to {pull.through}"
    since = f"{first_open} and later days stay" if first_open else "every day stays"
    until = "" if first_open is None or not any_log else (
        f" With the input still missing, {first_open} closes short on the pass "
        f"{hold_days} days after it.")
    print(f"aggregate_stats: HELD -- {since} open: {why}. Nothing is counted for them yet; the first "
          f"pass that has their logs counts them.{until}", file=sys.stderr)


def main(argv: list[str]) -> int:
    if len(argv) != 3 or argv[0] != "record-pull":
        print("usage: stats_inputs.py record-pull <record file> <UTC time the pull began>", file=sys.stderr)
        return 2
    try:
        record_pull(argv[1], argv[2])
    except (OSError, ValueError) as exc:
        print(f"stats_inputs: {argv[1]} not written ({type(exc).__name__}: {exc})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
