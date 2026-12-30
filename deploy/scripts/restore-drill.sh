#!/bin/sh
# AusMT restore drill — the tested half of the backup story. Invariant 10: a backup that has never been
# restored is a hypothesis, not a backup. This proves a snapshot's gateway.sqlite is actually
# restorable WITHOUT touching production: it copies the DB to a scratch temp, opens it with sqlite3,
# and checks the things a real restore depends on.
#
# WHAT IT VERIFIES (each is a hard gate — any failure => loud message + non-zero exit):
#   1. the snapshot's gateway.sqlite exists and can be read
#   2. PRAGMA integrity_check == 'ok'         (the DB is not torn/corrupt — the WAL-safe copy worked)
#   3. the uploader_keys table EXISTS         (schema v2 — a restore into a v2 gateway needs it; a v1
#                                              DB would silently lose curator-managed keys)
# ...then PRINTS, for the operator to eyeball:
#   - the full table list
#   - the uploader_keys row count
#   - the newest submission created_utc (proves the audit history is present + queryable)
#
# WHEN TO RUN IT: once, right after installing the backup timer and taking the first backup, then weekly
# from ausmt-drill.timer (README "Backups & restore" has the install steps). alert.sh wants a pass less
# than AUSMT_ALERT_DRILL_MAX_H hours old (default 192, 8 days), so one drill by hand quiets it for
# 8 days only.
#
# USAGE:
#   ./deploy/scripts/restore-drill.sh [SNAPSHOT_DIR]
#     SNAPSHOT_DIR defaults to the `latest` snapshot under $AUSMT_BACKUP_DIR (else
#     $AUSMT_DATA_DIR/backups). Point it at any snapshot dir to drill an older one: that prints its
#     verdict and leaves backups/latest-drill.json, the record of the newest snapshot, alone.
#
# ENV:
#   AUSMT_BACKUP_DIR   backups root (else $AUSMT_DATA_DIR/backups); `latest` is found under it
#   AUSMT_DATA_DIR     host root (used only to derive the default backups dir)
#   AUSMT_BACKUP_SQLITE  the sqlite3 command (default `sqlite3`)
#
# It NEVER writes to production: the DB is copied to a mktemp scratch that is removed on exit.
# EXIT STATUS: given a snapshot, the drill answers for that snapshot, and the status is the verdict of the
# checks alone: the workbench restore reads nothing else. With no argument it answers for the box, so a
# verdict that cannot be written to backups/latest-drill.json exits non-zero, a pass included.
# A drill that cannot copy a readable snapshot into the scratch folder exits non-zero and records nothing:
# the snapshot was not judged.
# A drill stopped by a signal exits non-zero and records nothing: an interrupted drill is no verdict.

set -eu

# A write to a closed error output ends the shell before the verdict is recorded, so a run started
# without one has it discarded.
( : >&2 ) || exec 2>/dev/null

SQLITE_CMD="${AUSMT_BACKUP_SQLITE:-sqlite3}"

# record_verdict <pass|fail>: leave a machine-readable record of THIS drill beside the snapshots,
# atomically. alert.sh reads backups/latest-drill.json and nothing else, so BOTH verdicts are written:
# a stale "pass" must never stand as the last word. The alert takes the record to be about the newest
# snapshot, so a drill of any other one leaves it alone and says so. Returns 1, and says so, when the
# record cannot be written; a drill of the box must then end non-zero, or a pass that no alert can see
# looks like success.
record_verdict() {
  _v="$1"
  # A signal from here on must not separate the verdict from its record.
  trap '' HUP INT QUIT TERM
  _record="$BACKUPS_DIR/latest-drill.json"
  _tmp="$BACKUPS_DIR/.latest-drill.$$"
  case "$IS_LATEST" in
    unknown) return 0 ;;
    no)
      printf 'restore-drill: latest-drill.json was left alone: %s is not the snapshot that "latest" names.\n' \
        "$SNAPSHOT"
      return 0 ;;
  esac
  # mv onto a directory would succeed by moving the file inside it.
  if [ ! -d "$_record" ] && {
    printf '{"verdict":"%s","at":"%s","snapshot":"%s"}\n' \
      "$_v" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$(basename "$SNAPSHOT")" > "$_tmp" &&
      mv -f "$_tmp" "$_record"
  } 2>/dev/null; then
    return 0
  fi
  rm -f "$_tmp" 2>/dev/null || true
  printf 'restore-drill: ERROR: could not write the verdict (%s) to %s, so the alert cannot see this drill. Check that %s can write to that folder.\n' \
    "$_v" "$_record" "$(id -un 2>/dev/null || echo 'this account')" >&2
  return 1
}

die() {
  printf 'restore-drill: FAIL: %s\n' "$*" >&2
  record_verdict fail || true
  exit 1
}

# real_dir <dir>: print the path with every symlink resolved, so two spellings of one snapshot compare
# equal. A missing directory keeps its own name under its resolved parent.
real_dir() {
  if _r="$(CDPATH='' cd -P -- "$1" 2>/dev/null && pwd -P)"; then
    printf '%s\n' "$_r"
  elif _r="$(CDPATH='' cd -P -- "$(dirname -- "$1")" 2>/dev/null && pwd -P)"; then
    printf '%s/%s\n' "$_r" "$(basename -- "$1")"
  else
    printf '%s\n' "$1"
  fi
}

# latest_path <backups-dir>: print the path that `latest` names, links unresolved, in either form
# backup.sh leaves (a symlink, or latest.txt where symlinks do not work). Returns 1 when there is neither.
latest_path() {
  if [ -L "$1/latest" ]; then
    _t="$(readlink "$1/latest")"
  elif [ -f "$1/latest.txt" ]; then
    _t="$(cat "$1/latest.txt")"
  else
    return 1
  fi
  case "$_t" in
    /*) printf '%s\n' "$_t" ;;
    *)  printf '%s\n' "$1/$_t" ;;
  esac
}

# latest_snapshot <backups-dir>: print the snapshot that `latest` names, links resolved. Returns 1 when
# there is no `latest`.
latest_snapshot() {
  _p="$(latest_path "$1")" || return 1
  real_dir "$_p"
}

# is_backups_dir <dir>: whether `latest` in this folder names an entry of the folder itself, as backup.sh
# leaves it. A link called `latest` that leads out of its folder is only somebody's shortcut.
is_backups_dir() {
  _p="$(latest_path "$1")" || return 1
  [ "$(real_dir "$(dirname -- "$_p")")" = "$(real_dir "$1")" ]
}

# ----- locate the snapshot -----------------------------------------------------------------------
# IS_LATEST is settled here, before the checks: a backup that finishes during the drill moves `latest`,
# and the weekly drill must still leave its record.
IS_LATEST=unknown
RECORD_REQUIRED=yes
CONFIGURED_DIR="${AUSMT_BACKUP_DIR:-${AUSMT_DATA_DIR:+$AUSMT_DATA_DIR/backups}}"
BACKUPS_DIR="$CONFIGURED_DIR"
if [ -n "${1:-}" ]; then
  RECORD_REQUIRED=no
  SNAPSHOT="$(real_dir "$1")"
  IS_LATEST=no
  # The configured folder is the one the alert reads, so it comes first. The argument may be a link to a
  # snapshot kept elsewhere, so the folder of the name given comes next, then the folder it leads to.
  for BACKUPS_DIR in "$CONFIGURED_DIR" "$(real_dir "$(dirname -- "$1")")" "$(dirname -- "$SNAPSHOT")"; do
    if [ -n "$BACKUPS_DIR" ] && _latest="$(latest_snapshot "$BACKUPS_DIR")" && [ "$_latest" = "$SNAPSHOT" ] &&
      { [ "$BACKUPS_DIR" = "$CONFIGURED_DIR" ] || is_backups_dir "$BACKUPS_DIR"; }; then
      IS_LATEST=yes
      break
    fi
  done
else
  [ -n "$CONFIGURED_DIR" ] || \
    die "no SNAPSHOT_DIR given and neither AUSMT_BACKUP_DIR nor AUSMT_DATA_DIR is set, so 'latest' cannot be found."
  SNAPSHOT="$(latest_snapshot "$BACKUPS_DIR")" || \
    die "no 'latest' snapshot under $BACKUPS_DIR (no backup has run yet?). Pass a SNAPSHOT_DIR explicitly."
  IS_LATEST=yes
fi

[ -d "$SNAPSHOT" ] || die "snapshot dir does not exist: $SNAPSHOT"
DB="$SNAPSHOT/gateway.sqlite"
[ -f "$DB" ] || die "no gateway.sqlite in snapshot: $SNAPSHOT (an empty/portal-only snapshot cannot be restore-drilled)."

sqlite_bin=${SQLITE_CMD%% *}
command -v "$sqlite_bin" >/dev/null 2>&1 || \
  die "sqlite3 ('$sqlite_bin') not found — the drill needs it to run integrity_check. See deploy/README.md \"Backups & restore\" troubleshooting."

# ----- copy to scratch (never touch the snapshot itself) -----------------------------------------
# The copy holds submitter personal data, so every way out removes it. A signal must END the run: a
# script that carried on would find its copy gone and record a failure for a snapshot nobody finished
# checking. The signal traps are set before the copy exists, and `exit` in them runs the EXIT trap.
# A trap runs under the redirections of the command it interrupts, so the line for the operator goes to
# descriptor 3, a copy of the error output the run started with.
exec 3>&2
WORK=""
cleanup() {
  [ -z "$WORK" ] || rm -rf "$WORK"
}
interrupted() {
  trap '' HUP INT QUIT TERM
  printf 'restore-drill: interrupted by a signal; no verdict was reached and none was recorded.\n' >&3
  exit "$1"
}
trap cleanup EXIT
trap 'interrupted 129' HUP
trap 'interrupted 130' INT
trap 'interrupted 131' QUIT
trap 'interrupted 143' TERM
# copy_failed: end the run for a copy that could not be made. Reading the whole database settles whose
# fault it was, because a disk can refuse a file whose permissions allow the read.
SCRATCH_ROOT="${TMPDIR:-/tmp}"
copy_failed() {
  cat "$DB" >/dev/null 2>&1 || \
    die "cannot read $DB, so this snapshot would NOT restore. Check the file's owner and mode, and the disk."
  printf 'restore-drill: ERROR: could not copy the database into the scratch folder %s, so the snapshot was not judged and nothing was recorded. Check that the folder exists, has room and can be written.\n' \
    "$SCRATCH_ROOT" >&2
  exit 1
}
WORK="$(mktemp -d "$SCRATCH_ROOT/ausmt-drill.XXXXXX" 2>/dev/null)" || copy_failed
SCRATCH="$WORK/gateway.sqlite"
cp "$DB" "$SCRATCH" 2>/dev/null || copy_failed

# Tiny sqlite helper: run a query against the scratch DB, print result. `set -e` will abort on a
# non-zero sqlite exit unless we capture it, so callers that must inspect failure capture rc.
q() {
  # shellcheck disable=SC2086 -- SQLITE_CMD may be a multi-word override (e.g. `sh shim.sh`).
  $SQLITE_CMD "$SCRATCH" "$1"
}

printf 'restore-drill: drilling snapshot %s\n' "$SNAPSHOT"
printf 'restore-drill: DB copied to scratch (%s), running checks...\n' "$SCRATCH"

# ----- 1. integrity_check ------------------------------------------------------------------------
# integrity_check prints 'ok' on a clean DB, or one-or-more problem lines otherwise. A corrupt/garbage
# file may make sqlite exit non-zero instead — treat EITHER as failure. Capture rc under set -e.
if ! integ="$(q 'PRAGMA integrity_check;' 2>&1)"; then
  die "integrity_check could not run — the DB is unreadable/malformed:
      $integ
      This snapshot is CORRUPT and would NOT restore. Investigate backup.sh's sqlite path (host
      sqlite3 present? WAL-safe .backup used?). See deploy/README.md \"Backups & restore\"."
fi
if [ "$integ" != "ok" ]; then
  die "integrity_check did NOT return ok:
      $integ
      This snapshot is CORRUPT and would NOT restore. Do not rely on it."
fi
printf 'restore-drill: [ok] integrity_check\n'

# ----- 2. schema v2: uploader_keys table must exist ----------------------------------------------
has_uk="$(q "SELECT name FROM sqlite_master WHERE type='table' AND name='uploader_keys';" 2>/dev/null || true)"
if [ "$has_uk" != "uploader_keys" ]; then
  die "the uploader_keys table is MISSING (schema < v2):
      This DB predates curator-managed uploader keys. Restoring it into a v2 gateway would lose the
      managed keys. Back up from a v2 gateway, or migrate before relying on this snapshot.
      See gateway/db.py (_migrate_v2_uploader_keys) and deploy/README.md \"Backups & restore\"."
fi
printf 'restore-drill: [ok] uploader_keys table present (schema v2)\n'

# ----- 3. eyeball figures ------------------------------------------------------------------------
printf '\nrestore-drill: --- eyeball report (operator, confirm these look sane) ---\n'

printf 'tables:\n'
q ".tables" 2>/dev/null || q "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;"

uk_count="$(q 'SELECT COUNT(*) FROM uploader_keys;' 2>/dev/null || echo '?')"
printf 'uploader_keys rows: %s\n' "$uk_count"

# Newest submission created_utc — proves the audit history restored + is queryable. Guarded: an empty
# submissions table (a brand-new box) prints '(none)' rather than failing the drill.
newest="$(q "SELECT COALESCE(MAX(created_utc), '(none)') FROM submissions;" 2>/dev/null || echo '(query failed)')"
printf 'newest submission created_utc: %s\n' "$newest"

record_verdict pass || [ "$RECORD_REQUIRED" = no ] || exit 1
printf '\nrestore-drill: PASS — snapshot %s is restorable (integrity ok, schema v2). Eyeball the figures above.\n' "$SNAPSHOT"
