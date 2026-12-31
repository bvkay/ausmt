#!/bin/sh
# AusMT front-door log shipping. Runs ON THE BOX (systemd oneshot, fired by
# ausmt-frontdoor-logs.timer every hour, AHEAD of the daily fold). It PULLS the masked
# access-frontdoor*.json logs off the VPS over the tailnet into the box's Caddy log dir — the exact
# directory the aggregator already globs (`access*.json`). Once landed, the daily ausmt-stats fold
# attributes the public downloads/visits/countries just as it does the box's own log.
#
# WHY PULL (box -> VPS), not push: the tailnet ACL grants the front-door tag reach ONLY to the box's
# reader port; it has no inbound path to the box. The box initiates this copy instead (box -> VPS:22),
# a separate ACL grant that never widens the front-door tag. Same trust model as pull-backup.sh.
#
# The masking already happened AT THE EDGE (the front-door Caddyfile) — this script moves bytes, it
# does not (and must not) see a full client IP; the lines it copies are already /24//48-masked.
#
# CONFIG (env or flags; flags win):
#   AUSMT_FRONTDOOR_LOG_REMOTE  (required)  user@vps:/path/to/caddy/logdir
#                                           e.g. caddylog@ausmt-vps:/var/log/caddy   Flag: --remote ...
#   AUSMT_FRONTDOOR_LOG_DEST    (optional)  local dir to land logs in.
#                                           [default $AUSMT_DATA_DIR/logs/caddy]     Flag: --dest ...
#
# TRANSPORT OVERRIDE (optional; for tests):
#   AUSMT_SHIP_RSYNC   the rsync command (default `rsync`)
#   AUSMT_SHIP_SSH     the ssh command rsync tunnels over (default `ssh`)
#
# RECORD: a good pull writes frontdoor-pull.json into DEST with the time the pull began. The fold closes
# a day only when a pull that began after that day ended is on record, and alert.sh watches its age. A
# failed pull leaves the record as it was.
#
# See deploy/frontdoor/RUNBOOK.md ("Log shipping") for the ssh key + first-run verification.

set -eu

REMOTE="${AUSMT_FRONTDOOR_LOG_REMOTE:-}"
DEST="${AUSMT_FRONTDOOR_LOG_DEST:-}"
RSYNC_CMD="${AUSMT_SHIP_RSYNC:-rsync}"
SSH_CMD="${AUSMT_SHIP_SSH:-ssh}"

# ----- flags (override env) ----------------------------------------------------------------------
while [ $# -gt 0 ]; do
  case "$1" in
    --remote) REMOTE="${2:?--remote needs a value}"; shift 2 ;;
    --dest)   DEST="${2:?--dest needs a value}"; shift 2 ;;
    -h|--help) sed -n '2,29p' "$0"; exit 0 ;;
    *) printf 'ship-frontdoor-logs: unknown argument: %s\n' "$1" >&2; exit 2 ;;
  esac
done

die() { printf 'ship-frontdoor-logs: ERROR: %s\n' "$*" >&2; exit 1; }
log() { printf '%s %s\n' "$(date -u +%H:%M:%SZ)" "$*"; }

# ----- resolve DEST from AUSMT_DATA_DIR if not given ----------------------------------------------
if [ -z "$DEST" ]; then
  [ -n "${AUSMT_DATA_DIR:-}" ] || die "neither AUSMT_FRONTDOOR_LOG_DEST nor AUSMT_DATA_DIR is set — cannot place logs."
  DEST="$AUSMT_DATA_DIR/logs/caddy"
fi

# ----- validate config LOUDLY before touching the network ----------------------------------------
[ -n "$REMOTE" ] || die "AUSMT_FRONTDOOR_LOG_REMOTE not set (e.g. caddylog@ausmt-vps:/var/log/caddy) — see --help / RUNBOOK.md."
case "$REMOTE" in
  *:*) : ;;
  *) die "AUSMT_FRONTDOOR_LOG_REMOTE must be user@host:/path (has no ':'): $REMOTE" ;;
esac

# The aggregator reads this dir; create it if absent (matches the box's own logs/caddy mount path).
mkdir -p "$DEST"

# ----- pull the masked front-door logs over the tailnet ------------------------------------------
# rsync over ssh, copying ONLY the front-door access log family (access-frontdoor.json + its rolled
# siblings) so nothing else on the VPS log dir is dragged in and the box's own access.json is never
# touched. -a preserves times (idempotent re-copies are no-ops); -z compresses over the wire; the
# trailing slash on the remote path copies the DIRECTORY CONTENTS (filtered), not the dir itself.
#
# The .gz include is the SALVAGE arm. The front-door Caddyfile sets roll_uncompressed so a new roll
# stays plain, but a roll written before that setting is gzipped, and rsync filters are
# first-match-wins: without an explicit include ahead of the catch-all exclude those archives never
# leave the VPS, and its own 7-day retention then deletes them. The aggregator reads access*.json.gz
# on the box for the same reason.
# The time is taken BEFORE the copy: a line written while rsync runs may not be in it.
began="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
log "pulling access-frontdoor logs from $REMOTE -> $DEST"
# shellcheck disable=SC2086 -- RSYNC_CMD / SSH_CMD may be multi-word overrides (tests pass `sh shim.sh`).
front_door_rsync() {
  $RSYNC_CMD -az \
    -e "$SSH_CMD" \
    --include='access-frontdoor*.json' \
    --include='access-frontdoor*.json.gz' \
    --exclude='*' \
    "$REMOTE/" "$@"
}
front_door_rsync "$DEST/" \
  || die "rsync of front-door logs failed: check the tailnet, the ssh key, and the ACL (box -> VPS:22)."

# rsync also succeeds when it finds nothing to copy, and the server keeps its live log even on a quiet
# day, so a source without that file is the wrong path. With no destination rsync lists the source,
# over the same read-only command the log account's gate admits.
listing="$(front_door_rsync)" || die "the logs were copied but the source could not be listed to check it."
printf '%s\n' "$listing" | grep -q '[[:space:]]access-frontdoor\.json$' \
  || die "$REMOTE holds no access-frontdoor.json: check the path, and that the front door writes its log there."

record="$DEST/frontdoor-pull.json"
if ! { printf '{"last_good_pull": "%s"}\n' "$began" > "$record.tmp.$$" && mv -f "$record.tmp.$$" "$record"; }; then
  rm -f "$record.tmp.$$"
  die "the logs were pulled but $record could not be written, so the fold and the alert cannot count this pull."
fi

log "front-door logs shipped; the daily ausmt-stats fold will pick them up from $DEST."
