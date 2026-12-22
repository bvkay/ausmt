#!/usr/bin/env python3
"""Other processing of a published survey: the sets of transfer functions a package carries beside
its published files, each offered as one EDI bundle.

    <slug>/other-processing.yaml
    <slug>/transfer_functions/other_processing/<set id>/edi/*.edi

A set is never a survey and never a station. It adds no station file, page, map point, catalogue
row, curve, search entry, per-file manifest row, EMTF XML or MTH5: the published survey builds byte
for byte as it would without the side file. This module is the only reader of the set folders; every
other walker of a package globs `transfer_functions/edi/` alone or skips the folder, as the >INFO
pre-flight does.

The side file's `stations` map (bare file name in the set's edi/ folder -> PUBLISHED station id) is
the only join from a set file to a station. A file name or the label inside a file never joins: a
custodian's set reuses published file names for other stations.

Fail closed, in the posture of run-ids.yaml: the corpus validator gates the side file, and the
engine still refuses a set that breaks the package contract, because it never trusts that the gate
ran. A refusal is reported (build_report and a counted survey warning), never half-applied: a set
is built whole from every file it declares or not at all.

What a built set publishes is `bundles/<slug>-processing-<id>-edi.zip`, every member under one
top-level folder `<slug>-processing-<id>/`: LICENSE.txt (the text the survey's own zips carry),
README.txt, FILES.csv, then `<published id>.edi` per station, the custodian's bytes unchanged. The
zip follows the survey EDI zip's convention (fixed member order, timestamps, mode, compression and
host byte) so an unchanged input gives an unchanged sha256.

PyYAML and the engine reader are imported where they are used, so the module imports without them.
"""
from __future__ import annotations

import csv
import datetime as _dt
import hashlib
import io
import re
import unicodedata
import zipfile
from pathlib import Path, PurePath
from typing import NamedTuple

from _contract import LICENSES
from _stationids import station_id_is_safe

SIDE_FILE = "other-processing.yaml"
SET_DIR = ("transfer_functions", "other_processing")
FORMATS = ("edi",)

_ID_RE = re.compile(r"\A[a-z0-9]+(-[a-z0-9]+)*\Z")
ID_MAX_LEN = 40
LABEL_MAX_LEN = 80
NOT_STATED = "not stated"
RESERVED_WORD = "processing"
# Unicode categories a text field may not carry: control characters, the line and paragraph
# separators, and lone surrogates. A one-line field is printed on one line of README.txt and of
# the page; attribution and note may break with a line feed and nothing else. A lone surrogate,
# which a YAML escape can state, cannot be encoded into a text file at all.
_UNPRINTED = ("Cc", "Zl", "Zp", "Cs")
# A refusal reason is printed and written to build_report.json, and can quote the side file.
REASON_MAX_LEN = 400
# ASCII digits only: \d also matches full-width and other Unicode digits, which int() reads as a
# date while the page and README.txt print the value as written.
_DATE_RE = re.compile(r"\A([0-9]{4})(?:-([0-9]{2})(?:-([0-9]{2}))?)?\Z")

_REQUIRED = ("id", "label", "processed_by", "attribution", "files_written", "software", "source",
             "note", "formats", "stations")
_SOURCE_REQUIRED = ("record", "folder")
_SOURCE_KEYS = ("record", "item", "folder")

# FILES.csv column order is a published interface: append, never reorder.
FILES_COLUMNS = ("station_id", "file", "source_path", "sha256", "bytes", "label_in_file",
                 "declared_rotation_deg", "periods", "removed_xy", "removed_yx",
                 "latitude", "longitude", "elevation_m", "start", "end")

ONLY_EDI = "only EDI is built for a set of other processing (formats: [edi])"


class SetEntry(NamedTuple):
    """One validated entry of other-processing.yaml. `stations` is {bare file name: published id}."""

    id: str
    label: str
    processed_by: str
    attribution: str
    files_written: str
    software: str
    source: dict
    note: str
    formats: tuple
    stations: dict


class _Refused(Exception):
    """One entry, or the whole side file, breaks the package contract."""


def _named(value, limit: int = 60) -> str:
    """A value as a refusal quotes it: short text and short scalars, else its type.

    Printing a number of thousands of digits raises, and a list built from YAML aliases can print
    as text of any size, so neither is ever turned into text."""
    if isinstance(value, str):
        return repr(value if len(value) <= limit else value[:limit] + "...")
    kind = type(value).__name__
    if value is None or isinstance(value, (bool, float)) \
            or (isinstance(value, int) and value.bit_length() <= 64):
        return f"{kind} ({value})"
    return f"a {kind}"


def _key(value) -> str:
    """A mapping key as a refusal lists it: short text bare, else as _named."""
    return value if isinstance(value, str) and len(value) <= 60 else _named(value)


def _refusal(set_id, reason: str) -> dict:
    """One refusal row, with text that can always be written and is never long.

    A lone surrogate is shown as an escape, in the id as in the reason, and the reason is cut at
    REASON_MAX_LEN."""
    def clean(text: str) -> str:
        return text.encode("utf-8", "backslashreplace").decode("utf-8")
    reason = clean(reason)
    if len(reason) > REASON_MAX_LEN:
        reason = reason[:REASON_MAX_LEN - 4] + " ..."
    return {"id": clean(set_id) if isinstance(set_id, str) else set_id, "reason": reason}


def has_reserved_word(name: str) -> bool:
    """True when RESERVED_WORD is one of the name's hyphen-separated words.

    Neither a set id nor a survey slug may have it: `<slug>-processing-<id>` would split two ways,
    and one survey's own EDI zip could take the name of another survey's set."""
    return RESERVED_WORD in name.split("-")


def set_root(pkg_dir) -> Path:
    return Path(pkg_dir).joinpath(*SET_DIR)


def bundle_name(slug: str, set_id: str) -> str:
    return f"{slug}-processing-{set_id}-edi.zip"


def bundle_folder(slug: str, set_id: str) -> str:
    return f"{slug}-processing-{set_id}"


def _text(entry: dict, key: str, where: str, max_len: int | None = None,
          multiline: bool = False) -> str:
    value = entry.get(key)
    if not isinstance(value, str) or not value.strip():
        raise _Refused(f"{where}: `{key}` must be non-empty text")
    bad = next((c for c in value if unicodedata.category(c) in _UNPRINTED
                and not (multiline and c == "\n")), None)
    if bad is not None:
        why = "only a line feed may break it" if multiline else "it is printed on one line"
        raise _Refused(f"{where}: `{key}` carries a control character, a lone surrogate or a "
                       f"line or paragraph separator (U+{ord(bad):04X}); {why}")
    value = value.strip()
    if max_len is not None and len(value) > max_len:
        raise _Refused(f"{where}: `{key}` is {len(value)} characters; at most {max_len}")
    return value


def _files_written(value: str, where: str) -> str:
    if value == NOT_STATED:
        return value
    m = _DATE_RE.match(value)
    if not m:
        raise _Refused(f"{where}: `files_written` {value!r} is not YYYY, YYYY-MM, YYYY-MM-DD or "
                       f"{NOT_STATED!r}")
    year, month, day = int(m.group(1)), m.group(2), m.group(3)
    try:
        _dt.date(year, int(month or 1), int(day or 1))
    except ValueError:
        raise _Refused(f"{where}: `files_written` {value!r} is not a calendar date") from None
    return value


def _source(raw, where: str) -> dict:
    if not isinstance(raw, dict):
        raise _Refused(f"{where}: `source` must be a mapping with `record` and `folder`")
    unknown = sorted(_key(k) for k in raw if k not in _SOURCE_KEYS)
    if unknown:
        raise _Refused(f"{where}: `source` carries unknown key(s) {', '.join(unknown)}")
    out = {}
    for key in _SOURCE_KEYS:
        if key not in raw and key not in _SOURCE_REQUIRED:
            continue
        out[key] = _text(raw, key, f"{where} source")
    folder = out["folder"]
    if "\\" in folder or folder.startswith("/"):
        raise _Refused(f"{where}: `source.folder` {folder!r} must be a relative path with POSIX "
                       f"separators")
    return out


def _formats(raw, where: str) -> tuple:
    if not isinstance(raw, list) or not raw:
        raise _Refused(f"{where}: `formats` must be the list [edi]; {ONLY_EDI}")
    bad = [_named(f) for f in raw if not isinstance(f, str) or f not in FORMATS]
    if bad or len(raw) != len(set(raw)):
        raise _Refused(f"{where}: `formats` lists {', '.join(bad) or 'edi twice'}; {ONLY_EDI}")
    return tuple(raw)


def _stations(raw, where: str) -> dict:
    if not isinstance(raw, dict) or not raw:
        raise _Refused(f"{where}: `stations` must map each file in the set's edi/ folder to a "
                       f"published station id")
    out, owner = {}, {}
    for name, sid in raw.items():
        if (not isinstance(name, str) or name != PurePath(name).name or "\\" in name
                or name.startswith(".") or not name.lower().endswith(".edi")):
            raise _Refused(f"{where}: `stations` key {_named(name)} is not a bare .edi file name")
        if any(unicodedata.category(c) in _UNPRINTED for c in name):
            raise _Refused(f"{where}: `stations` key {name!r} carries a control character, a lone "
                           f"surrogate or a line or paragraph separator; FILES.csv prints a file "
                           f"name on one line")
        if not isinstance(sid, str) or not station_id_is_safe(sid):
            raise _Refused(f"{where}: `stations` value for {name!r} is not a published station id")
        if sid in owner:
            raise _Refused(f"{where}: station {sid!r} is mapped from both {owner[sid]!r} and "
                           f"{name!r}; a set holds one file per station")
        owner[sid] = name
        out[name] = sid
    return out


def _entry(raw, index: int) -> SetEntry:
    where = f"entry {index + 1}"
    if not isinstance(raw, dict):
        raise _Refused(f"{where} is not a mapping")
    if isinstance(raw.get("id"), str):
        where = f"set {raw['id']!r}"
    unknown = sorted(_key(k) for k in raw if k not in _REQUIRED)
    if unknown:
        raise _Refused(f"{where} carries unknown key(s) {', '.join(unknown)}")
    missing = [k for k in _REQUIRED if k not in raw]
    if missing:
        raise _Refused(f"{where} lacks {', '.join(missing)}")
    set_id = raw["id"]
    if (not isinstance(set_id, str) or not _ID_RE.match(set_id) or len(set_id) > ID_MAX_LEN
            or has_reserved_word(set_id)):
        raise _Refused(f"{where}: `id` must match [a-z0-9]+(-[a-z0-9]+)*, be at most {ID_MAX_LEN} "
                       f"characters and not have '{RESERVED_WORD}' as one of its hyphen-separated "
                       f"words, so that a bundle name splits at '-processing-' one way only")
    return SetEntry(
        id=set_id,
        label=_text(raw, "label", where, LABEL_MAX_LEN),
        processed_by=_text(raw, "processed_by", where),
        attribution=_text(raw, "attribution", where, multiline=True),
        files_written=_files_written(_text(raw, "files_written", where), where),
        software=_text(raw, "software", where),
        source=_source(raw["source"], where),
        note=_text(raw, "note", where, multiline=True),
        formats=_formats(raw["formats"], where),
        stations=_stations(raw["stations"], where),
    )


def _check_folder(pkg_dir: Path, entry: SetEntry) -> None:
    """The set's folder holds exactly edi/, and edi/ holds exactly the files its map names, every
    one a regular file. Anything else is refused: a stray file is bytes the build would not
    describe, and a symlink is bytes from outside the package."""
    where = f"set {entry.id!r}"
    folder = set_root(pkg_dir) / entry.id
    if folder.is_symlink() or not folder.is_dir():
        raise _Refused(f"{where}: no folder transfer_functions/other_processing/{entry.id}/")
    others = sorted(p.name for p in folder.iterdir() if p.name != "edi")
    if others:
        raise _Refused(f"{where}: the set folder holds {', '.join(others)}; {ONLY_EDI}")
    edi = folder / "edi"
    if edi.is_symlink() or not edi.is_dir():
        raise _Refused(f"{where}: no edi/ folder inside the set folder")
    present = {}
    for p in edi.iterdir():
        if p.is_symlink() or not p.is_file():
            raise _Refused(f"{where}: edi/{p.name} is not a regular file")
        present[p.name] = p
    unmapped = sorted(set(present) - set(entry.stations))
    absent = sorted(set(entry.stations) - set(present))
    if unmapped:
        raise _Refused(f"{where}: edi/ holds file(s) the stations map does not name: "
                       f"{', '.join(unmapped[:8])}")
    if absent:
        raise _Refused(f"{where}: the stations map names file(s) edi/ does not hold: "
                       f"{', '.join(absent[:8])}")


def _strict_loader(yaml):
    """A SafeLoader that refuses a key repeated within one mapping, and a merge key (<<). PyYAML
    keeps the last value of a repeated key without a word, so a file mapped twice would join to
    whichever line came last; a merge key is a second way to state a key that is already there."""

    class _Loader(yaml.SafeLoader):
        pass

    def mapping(loader, node, deep=False):
        seen = set()
        for key_node, _value in node.value:
            if key_node.tag == "tag:yaml.org,2002:merge":
                raise _Refused(f"{SIDE_FILE} uses a YAML merge key (<<) (line "
                               f"{key_node.start_mark.line + 1}); merge keys are not accepted: "
                               f"write every key out")
            key = loader.construct_object(key_node, deep=deep)
            try:
                repeated = key in seen
                seen.add(key)
            except TypeError:  # an unhashable key; construct_mapping refuses it below
                continue
            if repeated:
                raise _Refused(f"{SIDE_FILE} gives the key {key!r} more than once in one mapping "
                               f"(line {key_node.start_mark.line + 1}); only one value can stand")
        return loader.construct_mapping(node, deep=deep)

    _Loader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping)
    return _Loader


def load(pkg_dir) -> tuple[list, list]:
    """(entries, refusals) for one package. `entries` are the sets that meet the package contract,
    in side-file order; `refusals` are [{"id": set id or None, "reason": text}] for every set (or
    the whole side file, id None) that does not, and for every set folder no entry declares.
    ([], []) for a package that carries neither a side file nor a set folder."""
    pkg_dir = Path(pkg_dir)
    side = pkg_dir / SIDE_FILE
    root = set_root(pkg_dir)
    refusals: list = []
    folders: list = []
    if root.is_symlink() or (root.exists() and not root.is_dir()):
        refusals.append(_refusal(None, "transfer_functions/other_processing is not a folder of "
                                       "the package"))
    elif root.is_dir():
        folders = sorted(p.name for p in root.iterdir())
    if side.is_symlink():
        refusals.append(_refusal(None, f"{SIDE_FILE} is a link; a link is bytes from outside the "
                                       f"package"))
        return [], refusals
    if not side.exists():
        refusals += [_refusal(name, f"set folder with no entry in {SIDE_FILE} (the package "
                                    f"carries no {SIDE_FILE})") for name in folders]
        return [], refusals
    try:
        import yaml  # noqa: PLC0415
    except ModuleNotFoundError:
        refusals.append(_refusal(None, f"{SIDE_FILE} needs PyYAML to be read"))
        return [], refusals
    try:
        doc = yaml.load(side.read_text(encoding="utf-8"), Loader=_strict_loader(yaml))  # noqa: S506
    except _Refused as e:
        refusals.append(_refusal(None, str(e)))
        return [], refusals
    except Exception as e:  # noqa: BLE001
        # PyYAML's constructors raise whatever a value breaks them with: ValueError for an unquoted
        # date no calendar holds, AttributeError, KeyError or IndexError for a value under an
        # explicit tag it does not fit, RecursionError for deep nesting. Any of them refuses the
        # file; none may stop the build.
        refusals.append(_refusal(None, f"{SIDE_FILE} could not be read as YAML "
                                       f"({type(e).__name__})"))
        return [], refusals
    if not isinstance(doc, dict) or set(doc) != {"other_processing"}:
        refusals.append(_refusal(None, f"{SIDE_FILE} must be one mapping with the single key "
                                       f"`other_processing`"))
        return [], refusals
    rows = doc["other_processing"]
    if not isinstance(rows, list) or not rows:
        refusals.append(_refusal(None, f"`other_processing` in {SIDE_FILE} must be a non-empty "
                                       f"list of sets"))
        return [], refusals
    ids = [r.get("id") if isinstance(r, dict) else None for r in rows]
    entries = []
    for index, raw in enumerate(rows):
        set_id = ids[index] if isinstance(ids[index], str) else None
        try:
            if set_id is not None and ids.count(set_id) > 1:
                raise _Refused(f"set {set_id!r} is declared {ids.count(set_id)} times; a set id is "
                               f"unique within the survey")
            entry = _entry(raw, index)
            _check_folder(pkg_dir, entry)
        except _Refused as e:
            refusals.append(_refusal(set_id, str(e)))
            continue
        except Exception as e:  # noqa: BLE001
            # A value the checks cannot handle refuses the set; it never stops the build.
            refusals.append(_refusal(set_id, f"entry {index + 1} could not be checked "
                                             f"({type(e).__name__})"))
            continue
        entries.append(entry)
    declared = {i for i in ids if isinstance(i, str)}
    refusals += [_refusal(name, f"set folder with no entry in {SIDE_FILE}")
                 for name in folders if name not in declared]
    return entries, refusals


# ---- the raw-text facts FILES.csv states about each set file --------------------------------------

def dataid_label(text: str) -> str | None:
    """The DATAID label of an EDI's text (latin-1 decoded), read by the one function the build's
    parse names a station by: the catalogue's grab over the text as the build normalises it. A file
    the build drops, and FILES.csv's label_in_file, are so named by the text that names a parsed
    file, whatever the shape of the line. None where that reading finds no label."""
    import _edi_catalog as cat  # noqa: PLC0415  (stdlib-only, as is the normalisation below)
    import _ediparse as ep  # noqa: PLC0415
    return cat.grab(ep._norm(text), "DATAID") or None


def _head_value(lines: list, key: str):
    """The value of `key=` in the >HEAD block, outer whitespace stripped and one pair of surrounding
    double quotes removed, the inside kept as written. None where the block does not carry it."""
    in_head = False
    prefix = key.upper() + "="
    for line in lines:
        s = line.strip()
        if not in_head:
            if s.startswith(">") and "HEAD" in s.upper():
                in_head = True
            continue
        if s.startswith(">"):
            return None
        if s.upper().startswith(prefix):
            value = s[len(prefix):].strip()
            if len(value) >= 2 and value[0] == value[-1] == '"':
                value = value[1:-1]
            return value
    return None


def _number(token: str):
    try:
        return float(token)
    except ValueError:
        return None


def _blocks(lines: list) -> dict:
    """{block name: [value or None per token]} for the data blocks of the section the engine reads.
    A block opens on a `>NAME ...` line and runs to the next line starting with `>`."""
    out, name = {}, None
    for line in lines:
        s = line.strip()
        if s.startswith(">"):
            word = s[1:].split()[0].upper() if s[1:].split() else ""
            name = None if (not word or word.startswith("=") or word == "END") else word
            if name is not None:
                out.setdefault(name, [])
            continue
        if name is not None and s:
            out[name].extend(_number(t) for t in s.split())
    return out


def edi_facts(raw: bytes) -> dict:
    """The raw-text facts of one EDI, read from the data section the engine reader publishes (the
    section of record, for a file that carries several):

      * label_in_file: the DATAID label as written (dataid_label), None where the file has none;
      * declared_rotation_deg: the ZROT the file declares, None when absent or not one constant;
      * removed_xy / removed_yx: per mode, the periods where the apparent-resistivity or phase block
        carries the file's EMPTY value while both parts of that mode's impedance are numbers; None
        when the file declares no EMPTY value."""
    import _mtm as mtm  # noqa: PLC0415  (the reader's own section-of-record rule)
    sectid, _index, total = mtm.section_of_record(raw)
    body = mtm.keep_single_section(raw, sectid) if total > 1 else raw
    lines = body.decode("latin-1").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    head = raw.decode("latin-1").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    blocks = _blocks(lines)
    zrot = blocks.get("ZROT") or []
    rotation = None
    if zrot and all(v is not None for v in zrot) and len(set(zrot)) == 1:
        rotation = zrot[0]
    empty_raw = _head_value(head, "EMPTY")
    empty = _number(empty_raw) if empty_raw is not None else None

    def removed(mode: str):
        if empty is None:
            return None
        rho, phs = blocks.get(f"RHO{mode}") or [], blocks.get(f"PHS{mode}") or []
        zr, zi = blocks.get(f"Z{mode}R") or [], blocks.get(f"Z{mode}I") or []
        n = 0
        for i in range(min(len(zr), len(zi))):
            if zr[i] is None or zi[i] is None or empty in (zr[i], zi[i]):
                continue
            if (i < len(rho) and rho[i] == empty) or (i < len(phs) and phs[i] == empty):
                n += 1
        return n

    return {"label_in_file": dataid_label(raw.decode("latin-1")),
            "declared_rotation_deg": rotation,
            "removed_xy": removed("XY"), "removed_yx": removed("YX")}


# ---- the published station facts FILES.csv carries -----------------------------------------------

def published_station_facts(records, runs_by_id: dict) -> dict:
    """{published station id: {latitude, longitude, elevation_m, start, end}} for the served station
    records of one survey, exactly as the survey serves them: position and elevation from the
    station record, the occupation window from the station's runs (the earliest start and the
    latest end its runs state; None where they state none)."""
    out = {}
    for r in records:
        periods = [(run.get("time_period") or {}) for run in (runs_by_id.get(r["id"]) or [])]
        starts = sorted(p["start"] for p in periods if p.get("start"))
        ends = sorted(p["end"] for p in periods if p.get("end"))
        out[r["id"]] = {"latitude": r.get("lat"), "longitude": r.get("lon"),
                        "elevation_m": r.get("elev_m"),
                        "start": starts[0] if starts else None, "end": ends[-1] if ends else None}
    return out


# ---- the bundle ------------------------------------------------------------------------------------

def _zipinfo(name: str) -> zipfile.ZipInfo:
    """The survey EDI zip's member convention: fixed timestamp, DEFLATE, mode 0644 and a Unix host
    byte, so identical input gives identical bytes on every build host."""
    zi = zipfile.ZipInfo(filename=name, date_time=(1980, 1, 1, 0, 0, 0))
    zi.compress_type = zipfile.ZIP_DEFLATED
    zi.external_attr = 0o644 << 16
    zi.create_system = 3
    return zi


def _cell(value) -> str:
    """A CSV cell: blank for None, a float as JSON writes it (so a position reads exactly as the
    served JSON states it), anything else as text."""
    if value is None:
        return ""
    if isinstance(value, float):
        return repr(value)
    return str(value)


def files_csv(rows: list) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(FILES_COLUMNS)
    for row in rows:
        w.writerow([_cell(row.get(c)) for c in FILES_COLUMNS])
    return buf.getvalue()


def licence_url(canonical_id: str) -> str:
    """The deed URL the licence contract names for a canonical licence id, "" for one it does not."""
    return next((u for k, u in (LICENSES.get("urls") or {}).items()
                 if k.upper() == str(canonical_id).upper()), "")


def readme_text(entry: SetEntry, *, slug: str, survey: str, n_stations: int, licence: str,
                licence_deed: str, licensor: str, citation: str) -> str:
    """README.txt: the entry's own text, then the statements that hold for every set, then the
    survey's licence and, where its page prints one, its citation. Deterministic, so the zip stays
    reproducible."""
    src = entry.source
    lines = [entry.label, "=" * len(entry.label), "",
             f"Survey:        {survey} ({slug})",
             f"Set:           {entry.id}",
             f"Processed by:  {entry.processed_by}",
             f"Attribution:   {entry.attribution}",
             f"Files written: {entry.files_written}",
             f"Software:      {entry.software}",
             f"Source record: {src['record']}"]
    if src.get("item"):
        lines.append(f"Source item:   {src['item']}")
    lines += [f"Source folder: {src['folder']}",
              f"Stations:      {n_stations}",
              "",
              "Curator's note",
              "--------------",
              entry.note,
              "",
              "About these files",
              "-----------------",
              "* Each .edi file is the custodian's file, byte for byte. Only its name was changed: it is",
              "  named by the published station id it belongs to.",
              "* The station label inside each file (DATAID) is the custodian's and is not a join key.",
              "  Use FILES.csv to join a file to its published station.",
              "* Header fields of these files (dates, position, elevation, dipoles, names) may be",
              "  placeholders. The site facts in FILES.csv (latitude, longitude, elevation_m, start, end)",
              "  come from the published station, as the survey serves them.",
              "* declared_rotation_deg in FILES.csv is the rotation (ZROT) the file declares, blank where",
              "  it declares none or more than one.",
              "* removed_xy and removed_yx in FILES.csv count, per mode, the periods where the file's",
              "  apparent-resistivity or phase block carries the file's EMPTY value while that mode's",
              "  impedance is a number. The impedance at those periods is still in the file. Blank means",
              "  the file declares no EMPTY value.",
              "* The map, the curves and the station pages show the published processing of this",
              "  survey, not this set.",
              "",
              "Licence",
              "-------",
              f"Licence:     {licence}"]
    if licence_deed:
        lines.append(f"Licence URL: {licence_deed}")
    lines += [f"Licensor:    {licensor}", ""]
    if citation:
        lines += ["Citation", "--------", f"Cite the survey as: {citation}", ""]
    return "\n".join(lines)


class SetResult(NamedTuple):
    """What one set's build produced. `path` and `rel` are None when the set was not built, and
    `refused` then says why, or is None for a set not offered (`not_offered`). `left_out` and
    `failures` are report rows."""

    id: str
    path: Path | None
    rel: str | None
    stations: list
    left_out: list
    failures: list
    refused: str | None

    @property
    def not_offered(self) -> bool:
        """True for a set left with no row because none of its stations is served in this build: a
        state of the build, not a fault of the package, so it is reported and never refused."""
        return self.path is None and self.refused is None


def _reader(path: Path):
    import _mtm as mtm  # noqa: PLC0415  (the engine reader; imported here so the module stays a leaf)
    return mtm.read_with_parse_facts(path)[0]


def build_set(entry: SetEntry, pkg_dir, slug: str, out, served: dict, *, published, survey: str,
              licence: str, licence_deed: str, licensor: str, citation: str, licence_text: str,
              read=_reader) -> SetResult:
    """Read every file of one set with the engine reader and write its bundle under out/bundles/.

    `served` is published_station_facts() for the stations this build serves; `published` is every
    station id the survey publishes, served in this build or not. A map value outside both is a
    wrong join, not a withheld station, and refuses the whole set before any file is read. A file
    whose bytes cannot be read, or that the reader cannot read, fails the whole set (no bundle),
    reported under its full path inside the package, which cannot collide with a published file's
    `<slug>/<file>` key. A row whose published station is not served is left out of the bundle and
    reported; a set left with no row is not offered: no bundle, `refused` None and every row in
    `left_out`. `licence_text` is the LICENSE.txt the survey's own zips carry, and `citation` the
    line the survey's page prints, "" where it prints none."""
    pkg_dir, out = Path(pkg_dir), Path(out)
    edi_dir = set_root(pkg_dir) / entry.id / "edi"
    zpath = out / "bundles" / bundle_name(slug, entry.id)
    zpath.unlink(missing_ok=True)
    known = set(published) | set(served)
    stray = sorted((sid, name) for name, sid in entry.stations.items() if sid not in known)
    if stray:
        named = ", ".join(f"{sid} (from {name})" for sid, name in stray[:8])
        return SetResult(entry.id, None, None, [], [], [],
                         f"the stations map names {len(stray)} station(s) the survey does not "
                         f"publish: {named}{', ...' if len(stray) > 8 else ''}")
    left_out, failures, rows = [], [], []
    for name, sid in sorted(entry.stations.items(), key=lambda kv: kv[1]):
        key = f"{slug}/{'/'.join(SET_DIR)}/{entry.id}/edi/{name}"
        path = edi_dir / name
        try:
            raw = path.read_bytes()
            tf = read(path)
            periods = int(tf.period.size) if getattr(tf, "period", None) is not None else 0
        except Exception as e:  # noqa: BLE001  (any read failure fails this set, never the build)
            failures.append({"file": key, "error": type(e).__name__,
                             "message": " ".join(str(e).split())[:200]})
            continue
        if sid not in served:
            left_out.append({"file": key, "station": sid,
                             "reason": "the published station is not served in this build"})
            continue
        rows.append({"station_id": sid, "file": f"{sid}.edi",
                     "source_path": f"{entry.source['folder']}/{name}",
                     "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw),
                     "periods": periods, **edi_facts(raw), **served[sid], "_raw": raw})
    if failures:
        return SetResult(entry.id, None, None, [], left_out, failures,
                         f"the engine reader could not read {len(failures)} file(s) of the set")
    if not rows:
        return SetResult(entry.id, None, None, [], left_out, failures, None)
    folder = bundle_folder(slug, entry.id)
    readme = readme_text(entry, slug=slug, survey=survey, n_stations=len(rows), licence=licence,
                         licence_deed=licence_deed, licensor=licensor, citation=citation)
    zpath.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zpath, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        z.writestr(_zipinfo(f"{folder}/LICENSE.txt"), licence_text.encode("utf-8"))
        z.writestr(_zipinfo(f"{folder}/README.txt"), readme.encode("utf-8"))
        z.writestr(_zipinfo(f"{folder}/FILES.csv"), files_csv(rows).encode("utf-8"))
        for row in rows:
            z.writestr(_zipinfo(f"{folder}/{row['file']}"), row["_raw"])
    return SetResult(entry.id, zpath, f"bundles/{zpath.name}", [r["station_id"] for r in rows],
                     left_out, failures, None)


def report_row(set_id, result: SetResult | None = None, refused: str | None = None) -> dict:
    """One build_report row: what the set published, or why it was not built."""
    if result is None:
        return {"id": set_id, "bundle": None, "stations": 0, "left_out": [], "failures": [],
                "refused": refused}
    return {"id": set_id, "bundle": result.rel, "stations": len(result.stations),
            "left_out": list(result.left_out), "failures": list(result.failures),
            "refused": result.refused}


def page_record(entry: SetEntry, result: SetResult, row: dict) -> dict:
    """Everything a page needs to describe one built set: the entry's text fields, the published
    station ids the bundle holds, and the set's manifest row."""
    return {"id": entry.id, "label": entry.label, "processed_by": entry.processed_by,
            "attribution": entry.attribution, "files_written": entry.files_written,
            "software": entry.software, "source": dict(entry.source), "note": entry.note,
            "stations": list(result.stations), "row": dict(row)}
