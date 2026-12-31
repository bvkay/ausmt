"""What the usage statistics job may trust and close: its history file, the inputs of a day, and how
long a day waits for them. Imported by aggregate_stats.py, which counts; nothing here counts."""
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

# Written into the log dir by deploy/frontdoor/ship-frontdoor-logs.sh after each good pull and read by
# alert.sh too. The name must not match the access* log globs.
_PULL_RECORD = "frontdoor-pull.json"
# A day short of an input closes on the pass this many days after it. The front door deletes a roll
# after 7 days, so a longer wait would gain nothing and would hold raw lines past their retention.
MAX_HOLD_DAYS = 6
# A pull can start while a fold is under way; a stamp further ahead than this is a wrong clock.
_PULL_CLOCK_SLACK = dt.timedelta(hours=1)

# What every file that carries archive_through also holds. A list and not the current empty file, so a
# part added later cannot make an older healthy file read as damaged.
_ARCHIVED_PARTS = {"": ("by_country_detail", "by_state", "by_state_detail", "by_collection", "handoffs"),
                   "totals": ("download_bytes", "unattributed", "api_requests", "bulk_export_events"),
                   "downloads": ("by_kind",)}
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


def _missing_part(doc: dict) -> str | None:
    """The first part that a file carrying archive_through must hold and this one does not. An empty
    daily list is no fault, because a window with no request in it is empty too."""
    if not iso_day(doc.get("archive_through")):
        return None
    for part, keys in _ARCHIVED_PARTS.items():
        for key in keys:
            if key not in (doc[part] if part else doc):
                return f"{part}.{key}".lstrip(".")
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
    """How far the pulled front-door logs reach: every line of the days up to `through`."""
    through: str | None
    fault: str | None


def pull_state(log_dir, run_dt: dt.datetime) -> PullState | None:
    """The front-door pull, or None on a host that pulls nothing. A record left on a host whose
    setting is gone still counts as a pull, so a lost setting cannot close days short."""
    record = Path(log_dir) / _PULL_RECORD
    if not os.environ.get("AUSMT_FRONTDOOR_LOG_REMOTE", "").strip() and not os.path.lexists(record):
        return None
    if not os.path.lexists(record):
        return PullState(None, "no good pull of the front-door logs is on record")
    try:
        at = dt.datetime.strptime((load_json(record) or {})["last_good_pull"], UTC_FMT).replace(
            tzinfo=dt.timezone.utc)
    except (KeyError, TypeError, ValueError):
        return PullState(None, f"the pull record {record} cannot be read")
    if at > run_dt + _PULL_CLOCK_SLACK:
        return PullState(None, f"the pull record {record} is stamped in the future")
    return PullState(prev_day(min(at, run_dt).date().isoformat()), None)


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


class FoldWindow(NamedTuple):
    """The last day this pass may close (None: close nothing), and whether that day closes short."""
    through: str | None
    short: bool


def fold_window(prev_folded: str | None, run_dt: dt.datetime, faults: list[str],
                pull: PullState | None, *, any_log: bool, hold_days: int) -> FoldWindow:
    """Which days may close. With every input present, all complete days up to the last one the pull
    covers. Otherwise none, until the oldest open day is `hold_days` old: then that one day closes
    short, one per pass, so a host that was switched off does not close a backlog before its first
    pull. With no log at all, or no history yet, nothing waits to be counted and nothing closes."""
    last = prev_day(run_dt.date().isoformat())
    if not faults:
        ready = last if pull is None or pull.through is None else min(last, pull.through)
        if prev_folded is None or ready > prev_folded or prev_folded >= last:
            return FoldWindow(ready if prev_folded is None or ready > prev_folded else last, False)
    first_open = next_day(prev_folded)
    oldest = (run_dt.date() - dt.timedelta(days=hold_days)).isoformat()
    if any_log and first_open is not None and first_open <= oldest:
        return FoldWindow(first_open, True)
    return FoldWindow(None, False)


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
