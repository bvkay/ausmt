#!/bin/sh
# AusMT external alerting agent. POSIX sh — one pass, timer-driven (deploy/systemd/ausmt-alert.timer
# fires it every 15 min). It runs the health checks below and reports the result to an EXTERNAL
# dead-man monitoring service (healthchecks.io class) via a single ping URL:
#   ALL checks OK  -> ping   $AUSMT_ALERT_URL            (a success/"alive" beat)
#   ANY check FAIL -> ping   $AUSMT_ALERT_URL/fail       with the failure summary as the body,
#                     then EXIT NONZERO so the failure is also journal-visible on the box.
# A check counts as OK only when it reports OK itself. One that stops part way, prints nothing or has
# no usable threshold is a failure of the alert, reported by check or setting name.
#
# WHY A DEAD-MAN PING AND NOT A BOX-SENT EMAIL:
#   * The SERVICE routes the email (to the curator). The box holds NO SMTP
#     credentials and NO recipient config, so changing who is alerted is a DASHBOARD change at the
#     service — zero repo edits, zero box edits, nothing to redeploy.
#   * A fully DEAD box (power/network/kernel) can never send its own "I am dead" email. The monitoring
#     service detects that as an ABSENT ping (the check goes red when no beat arrives within its grace
#     window) — the one failure a box-sent email can never report. This script covers the "box is up
#     but a subsystem stalled" half; the service's absent-ping timeout covers the "box is gone" half.
#   * This repo ships the BOX SIDE ONLY. Creating the check + setting the alert email is a one-time
#     runbook step at the service (deploy/README.md "Alerting").
#
# SILENT-STALL MODES THIS CATCHES (all real or design-known):
#   * gw-runner crash-loop  -> "submissions stuck at SCANNED" (a known incident): the runner
#     has NO compose healthcheck by design, so a not-running / restart-looping runner is caught here by
#     STATE, the only observable compose exposes for it.
#   * a service down / unhealthy (portal, gateway, clamd have healthchecks; a failed rebuild leaves the
#     build-runner untouched but a wedged portal/gateway shows unhealthy here).
#   * a full disk (uploads + builds + the DB all live under $AUSMT_DATA_DIR).
#   * a stale / failed serve-reconcile pass (reconcile-status.json age + action), and a failed
#     publish to the serving replica (publish=failed in the same document).
#   * a survey repository that can no longer be fetched (last_sync_ok in the same document), which
#     fails no unit and leaves the last build serving.
#   * a stale or failed nightly backup (newest snapshot age + `systemctl is-failed`).
#   * a statistics job that stops closing its days, and a front-door log pull that stops.
#   * KERNEL-side memory growth: unreclaimable slab (/proc/meminfo SUnreclaim) is memory no PROCESS
#     owns, so container healthchecks, `df` and every RSS figure stay green while the kernel walks
#     the box into a wedge. Only a procfs read sees it.
#   * a FIRMWARE ACPI event storm: a General Purpose Event that will not clear re-fires the System
#     Control Interrupt and burns a whole core, again with no process to attribute it to.
#
# NO SECRETS: the ONLY sensitive-ish value is the ping URL. It is confidential-ish (anyone who has it
# can spoof a beat) but NON-PRIVILEGED (it grants no access to the box or any data). It lives in
# deploy/.env — which is gitignored and password-manager-canonical — NEVER hardcoded here. Everything
# else is a public threshold. Nothing this script reads or sends contains PII or a credential.
#
# ENV (all documented in deploy/.env.example; the systemd unit's EnvironmentFile provides them):
#   AUSMT_ALERT_URL             (required to alert) the service ping URL. UNSET/EMPTY => this script
#                               prints ONE loud "alerting NOT configured" note and exits 0 — it never
#                               fakes a ping and never breaks the timer. It exits 1 only when
#                               the alert itself could not judge a check.
#   AUSMT_DATA_DIR              (required) host root: gateway/state/, backups/, site-data/ live under it
#   AUSMT_CODE_DIR              (required for the service check) this checkout; its deploy/ holds
#                               compose.yaml, so the compose ps runs from $AUSMT_CODE_DIR/deploy
#   AUSMT_ALERT_DISK_PCT        (default 85)  disk-usage %% of the $AUSMT_DATA_DIR filesystem that fails
#   AUSMT_ALERT_RECONCILE_MAX_MIN (default 45) reconcile-status.json older than this (min) fails
#   AUSMT_ALERT_SYNC_MAX_H      (default 6)   last good sync of the survey repository older than this
#                               (hours) fails
#   AUSMT_ALERT_BACKUP_MAX_H    (default 26)  newest backup snapshot older than this (hours) fails
#   AUSMT_ALERT_DRILL_MAX_H     (default 192) last restore-drill verdict older than this fails
#   AUSMT_ALERT_STATS_MAX_H     (default 26)  last good statistics write older than this (hours) fails
#   AUSMT_ALERT_PULL_MAX_MIN    (default 180) last good front-door log pull older than this (min) fails
#   AUSMT_ALERT_SUNRECLAIM_MB   (default 2048) unreclaimable kernel slab over this many MB fails
#   AUSMT_ALERT_SCI_PER_MIN     (default 600)  ACPI interrupts per minute over this rate fails
#   AUSMT_ALERT_MEMINFO         (default /proc/meminfo) the file the slab reading comes from
#   AUSMT_ALERT_INTERRUPTS      (default /proc/interrupts) the file the ACPI counter comes from
#   AUSMT_ALERT_COMPOSE         (optional) override the `docker compose` command (a test shim hooks here)
#   AUSMT_ALERT_CURL            (optional) override the `curl` command (a test shim hooks here)
# Every numeric setting takes a plain whole number of 1 to 9 digits with no leading zero. Any other
# value is reported by setting name and the default is used for that pass. systemd keeps a comment that
# follows a value on the same line, so such a line is not a plain number.
#
# Dependency-light on purpose: POSIX sh, coreutils, `docker compose`, and `curl`. python3/python is
# used ONLY to parse the JSON inputs and the times in them: the same interpreter
# reconcile.sh/backup.sh already require on the deploy host; a fragile grep would misparse reordered
# JSON. Read it top to bottom.

set -u

# --------------------------------------------------------------------------------------------------
# Verdicts
# --------------------------------------------------------------------------------------------------
# Accumulate human-readable failure lines here (newline-separated). Empty at the end == all OK, which
# holds only because run_check adds a line for every check that did not report OK.
FAILURES=""
# The checks and settings that leave the alert itself unable to judge, comma-separated.
AT_FAULT=""
# The check in progress, empty between checks.
CHECK=""
CHECK_OK=0
CHECK_RETURNED=0
FAILURES_BEFORE=""

add_failure() {
  # Append one failure line. Leading newline is stripped at send time.
  FAILURES="$FAILURES
$1"
}

log() { printf '%s %s\n' "$(date -u +%H:%M:%SZ)" "$*"; }

# Name a check the alert could not judge, once.
add_at_fault() {
  case ", $AT_FAULT, " in
    *", $1, "*) ;;
    *) AT_FAULT="${AT_FAULT:+$AT_FAULT, }$1" ;;
  esac
}

# The verdicts a check reports. A problem it found goes through add_failure instead.
check_ok() { CHECK_OK=1; }
check_no_reading() { log "$CHECK: no verdict to give, $1"; CHECK_OK=1; }
check_broken() {
  add_at_fault "$CHECK"
  add_failure "alert: the $CHECK check could not run: $1"
}

# Close the check in progress; a check that gave no verdict becomes a failure.
finish_check() {
  [ -n "$CHECK" ] || return 0
  if [ "$CHECK_RETURNED" != 1 ]; then
    check_broken "it stopped part way (see journalctl -u ausmt-alert.service)"
  elif [ "$CHECK_OK" != 1 ] && [ "$FAILURES" = "$FAILURES_BEFORE" ]; then
    check_broken "it ended without a verdict"
  fi
  CHECK=""
}

# Run one check: run_check <name> <function>. On an expansion error some shells abandon the whole
# command and carry on, so the check left open is closed by the next call or by the end of the run.
run_check() {
  finish_check
  CHECK="$1"; CHECK_OK=0; CHECK_RETURNED=0; FAILURES_BEFORE="$FAILURES"
  "$2"
  CHECK_RETURNED=1
  finish_check
}

# Validate one numeric setting: number_setting <name> <value> <default> <checks that need it>. Sets
# NUMBER. The value is never echoed: the failure line leaves the box.
number_setting() {
  case "$2" in
    '') NUMBER="$3" ;;
    *[!0-9]*|0?*|??????????*)
      NUMBER="$3"
      add_at_fault "$4"
      add_failure "alert: $1 is not a plain whole number, so the alert cannot judge: $4 (default $3 used for this pass). Set digits only in deploy/.env, with any comment on its own line." ;;
    *) NUMBER="$2" ;;
  esac
}

# --------------------------------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------------------------------
ALERT_URL="${AUSMT_ALERT_URL:-}"
number_setting AUSMT_ALERT_DISK_PCT "${AUSMT_ALERT_DISK_PCT:-}" 85 disk
DISK_PCT_MAX="$NUMBER"
number_setting AUSMT_ALERT_RECONCILE_MAX_MIN "${AUSMT_ALERT_RECONCILE_MAX_MIN:-}" 45 reconcile
RECONCILE_MAX_MIN="$NUMBER"
# A pass writes its record only when it ends, so behind two cold rebuilds in a row (about 93 min each)
# a healthy record is more than 3 h old.
number_setting AUSMT_ALERT_SYNC_MAX_H "${AUSMT_ALERT_SYNC_MAX_H:-}" 6 survey-sync
SYNC_MAX_H="$NUMBER"
number_setting AUSMT_ALERT_BACKUP_MAX_H "${AUSMT_ALERT_BACKUP_MAX_H:-}" 26 backup
BACKUP_MAX_H="$NUMBER"
# 8 days: the drill runs weekly, so this is one missed run plus slack. Wider than the backup
# threshold on purpose - the drill proves the backup's SHAPE, which changes with a gateway
# migration rather than nightly.
number_setting AUSMT_ALERT_DRILL_MAX_H "${AUSMT_ALERT_DRILL_MAX_H:-}" 192 backup
DRILL_MAX_H="$NUMBER"
# The fold runs once a day with up to 30 min of jitter and a 5 min limit, so a healthy write is at most
# 24 h 35 min old and one missed fold passes the threshold the same morning.
number_setting AUSMT_ALERT_STATS_MAX_H "${AUSMT_ALERT_STATS_MAX_H:-}" 26 usage-stats
STATS_MAX_H="$NUMBER"
# The pull runs hourly with up to 5 min of jitter and a 5 min limit, so a healthy pull is at most
# 70 min old: one missed pull never fails here, three in a row always do.
number_setting AUSMT_ALERT_PULL_MAX_MIN "${AUSMT_ALERT_PULL_MAX_MIN:-}" 180 log-pull
PULL_MAX_MIN="$NUMBER"
COMPOSE_CMD="${AUSMT_ALERT_COMPOSE:-docker compose}"
CURL_CMD="${AUSMT_ALERT_CURL:-curl}"
# A curator pause of auto-rebuild that is active or slow-re-armed past this
# CUMULATIVE threshold flips the ops-floor Freshness/Serve card amber AND fails a check here — so an
# authenticated attacker (stolen session / curator-page XSS) cannot silently keep serving frozen
# forever by re-arming the pause once per expiry window (which would slip a single-flag age check).
# The pin check takes this threshold too when it has none of its own.
pause_max_users="pause"
[ -n "${AUSMT_ALERT_PIN_MAX_H:-}" ] || pause_max_users="pause, pin"
number_setting AUSMT_ALERT_PAUSE_MAX_H "${AUSMT_ALERT_PAUSE_MAX_H:-}" 24 "$pause_max_users"
PAUSE_MAX_H="$NUMBER"
# The alarm must key on the SAME freshness reconcile honours: an EXPIRED pause.flag reconcile
# IGNORES is NOT freezing serving, so it must not alarm (and does not extend the cumulative span). Kept
# in step with reconcile's AUSMT_RECONCILE_PAUSE_EXPIRY_MIN (default 6 h).
number_setting AUSMT_RECONCILE_PAUSE_EXPIRY_MIN "${AUSMT_RECONCILE_PAUSE_EXPIRY_MIN:-}" 360 pause
PAUSE_EXPIRY_MIN="$NUMBER"
# A standing rollback.pin freezes auto-rebuild with NO expiry, so it takes the same persistent-
# freeze visibility as a pause: a pin held continuously past this many hours raises an ops fact + fails.
number_setting AUSMT_ALERT_PIN_MAX_H "${AUSMT_ALERT_PIN_MAX_H:-}" "$PAUSE_MAX_H" pin
PIN_MAX_H="$NUMBER"

# KERNEL-side resource exhaustion. Both readings come from procfs and both are file-overridable, so
# the checks can be driven from a fixture off-box and stay silent on a host with no procfs at all.
# Unreclaimable slab is memory no process owns: an idle box sits near 270 MB, so a gigabytes-high
# reading is a leak that ends in a wedged box, visible days before it lands and invisible to every
# user-space measure. The threshold must stay well under RAM so the alarm arrives with time to act.
MEMINFO_FILE="${AUSMT_ALERT_MEMINFO:-/proc/meminfo}"
number_setting AUSMT_ALERT_SUNRECLAIM_MB "${AUSMT_ALERT_SUNRECLAIM_MB:-}" 2048 kernel-memory
SUNRECLAIM_MAX_MB="$NUMBER"
# A General Purpose Event that will not clear re-fires the System Control Interrupt continuously and
# burns a core. 600/min is ten a second sustained across the timer period, far above the handful a
# quiet box logs and far below a storm.
INTERRUPTS_FILE="${AUSMT_ALERT_INTERRUPTS:-/proc/interrupts}"
number_setting AUSMT_ALERT_SCI_PER_MIN "${AUSMT_ALERT_SCI_PER_MIN:-}" 600 acpi
SCI_PER_MIN_MAX="$NUMBER"

# This timer is ALSO the ops-status.json writer. Its cadence (the systemd
# ausmt-alert.timer period, ~15 min) is the staleness clock the curator ops floor reads: a file older
# than ~2 periods flips every dependent card STALE. Override only if you retimed the unit.
number_setting AUSMT_ALERT_PERIOD_MIN "${AUSMT_ALERT_PERIOD_MIN:-}" 15 ops-status
TIMER_PERIOD_MIN="$NUMBER"
# The gateway state dir (10002-owned, group-writable to the operator — the same shared-group prep the
# reconcile agent uses) is where reconcile-status.json AND ops-status.json live. Empty when
# AUSMT_DATA_DIR is unset (we then skip the ops-status write, loudly, rather than write into `/`).
DATA_DIR_ROOT="${AUSMT_DATA_DIR:-}"
STATE_DIR="${DATA_DIR_ROOT:+$DATA_DIR_ROOT/gateway/state}"
OPS_STATUS_FILE="${STATE_DIR:+$STATE_DIR/ops-status.json}"
SITE_DATA="${DATA_DIR_ROOT:+$DATA_DIR_ROOT/site-data}"
# The previous ACPI sample (count + timestamp) lives beside ops-status.json in the same state dir: a
# rate needs two readings, and the timer is a fresh process each pass, so the earlier one must persist.
ACPI_SAMPLE_FILE="${STATE_DIR:+$STATE_DIR/acpi-sample.json}"

# Facts the check_* functions compute for the fail-ping ARE ALSO the ops-floor facts — hoisted into
# these globals as each check runs so the ops writer reuses them (one `docker compose ps`, one `df`).
OPS_PS_JSON=""
OPS_DISK_PCT=""
# Persistent-pause tracking. check_pause computes these ONCE (carrying the
# continuous-span first_seen forward from the previous ops-status.json) so BOTH the fail-ping and the
# ops-status.json pause fact use the same verdict.
OPS_PAUSE_ACTIVE=0
OPS_PAUSE_PAUSED_AT=""
OPS_PAUSE_FIRST_SEEN=""
OPS_PAUSE_CUMULATIVE_H=""
OPS_PAUSE_PERSISTENT=0
# Rollback-pin persistent-freeze tracking, parallel to the pause block above.
OPS_PIN_ACTIVE=0
OPS_PIN_BUILD=""
OPS_PIN_FIRST_SEEN=""
OPS_PIN_CUMULATIVE_H=""
OPS_PIN_PERSISTENT=0
# Kernel-side readings. EMPTY means "not observable on this host" and is rendered null in the ops
# document: a threshold with no series behind it is a cliff rather than a gauge, so the value is
# recorded on every pass whether or not it fails.
OPS_SUNRECLAIM_MB=""
OPS_ACPI_COUNT=""
OPS_ACPI_PER_MIN=""

# The four long-running compose services this box monitors. build-runner is EXCLUDED on purpose: it is
# a one-shot job (compose profile "jobs") that is SUPPOSED to be absent between builds, so "not running"
# is its normal state — alerting on it would fire constantly. gw-runner IS included: it is long-running
# and its silent death is the headline failure mode. Kept in sync with compose.yaml.
MONITORED_SERVICES="portal gateway clamd gw-runner"
# The services that HAVE a compose healthcheck (compose.yaml). gw-runner deliberately does NOT (see its
# comment there), so an EMPTY Health for gw-runner is expected, not a fault — we never fail it on Health,
# only on State. Any OTHER of these three reporting a non-empty, non-"healthy" Health is a fault.
HEALTHCHECKED_SERVICES="portal gateway clamd"

# Full ISO-8601 UTC (the EXACT format reconcile.sh writes into last_run) — the ops-status.json
# generated_at the gateway's staleness clock parses. Kept identical so both files parse the same way.
now_utc() { date -u +%Y-%m-%dT%H:%M:%SZ; }

# python3/python for the two JSON parses. Probe by EXECUTION (a Windows dev box can have a non-functional
# `python3` App-Store shim), exactly as reconcile.sh does. Only the service + reconcile checks need it;
# if it is absent we still run the disk + backup checks and note the gap as a failure (fail loud, never
# silently skip a check).
PY=""
for _cand in python3 python; do
  if command -v "$_cand" >/dev/null 2>&1 && "$_cand" -c "import sys" >/dev/null 2>&1; then
    PY="$_cand"
    break
  fi
done

# --------------------------------------------------------------------------------------------------
# Check a: compose service health.
#   Reads `docker compose ps --format json` (run from $AUSMT_CODE_DIR/deploy with --profile gateway so
#   the gateway-profile services are in scope). For EACH monitored service, a fail line if it is:
#     * absent from the ps output entirely (not created / never came up), OR
#     * State != "running" (exited, restarting, dead, paused, created), OR
#     * (healthchecked services only) Health is present and not "healthy"/"starting", OR
#     * RestartCount present and > 0 while restarting (belt-and-braces crash-loop signal).
#   compose emits either a JSON ARRAY or newline-delimited objects depending on the compose version;
#   the python reader below tolerates both. Field names (Service, State, Health, RestartCount) are the
#   compose ps schema. A "restarting" State is the exact crash-loop signal for the healthcheck-less
#   gw-runner ("submissions stuck at SCANNED").
# --------------------------------------------------------------------------------------------------
check_services() {
  code_dir="${AUSMT_CODE_DIR:-}"
  if [ -z "$code_dir" ]; then
    add_failure "services: AUSMT_CODE_DIR unset -- cannot locate deploy/compose.yaml to check container health"
    return
  fi
  deploy_dir="$code_dir/deploy"
  if [ ! -f "$deploy_dir/compose.yaml" ]; then
    add_failure "services: no compose.yaml at $deploy_dir (AUSMT_CODE_DIR wrong?) -- cannot check container health"
    return
  fi
  if [ -z "$PY" ]; then
    add_failure "services: no working python3/python on PATH -- cannot parse 'docker compose ps' output"
    return
  fi

  # --profile gateway so gateway/clamd/gw-runner (all under that profile) are listed alongside portal.
  # shellcheck disable=SC2086 -- COMPOSE_CMD may be a multi-word command (e.g. `docker compose` or a shim).
  ps_json="$($COMPOSE_CMD --profile gateway ps --format json --all 2>/dev/null)" ||
    check_broken "'docker compose ps' ended with an error, so its list may be incomplete"
  OPS_PS_JSON="$ps_json"   # hoist for the ops-status writer (the Box card's service list)
  if [ -z "$ps_json" ]; then
    # No output at all: the compose invocation itself failed (docker down? wrong dir?) — that IS a fault,
    # every monitored service is unaccounted for.
    add_failure "services: 'docker compose ps' returned nothing (docker daemon down, or wrong AUSMT_CODE_DIR/deploy) -- cannot confirm any service is running"
    return
  fi

  # The python reader emits ONE line per PROBLEM service: "<service>: <reason>", or the single line OK.
  # No output, or a nonzero exit, is a reader that did not finish.
  # ps_json is passed via env (NOT a pipe): the python script itself is fed on stdin via the heredoc, so
  # stdin is already taken -- a `printf | python -` would collide the pipe with the heredoc.
  problems="$(AUSMT_PS_JSON="$ps_json" AUSMT_MON="$MONITORED_SERVICES" AUSMT_HC="$HEALTHCHECKED_SERVICES" "$PY" - <<'PYEOF'
import json, os

raw = os.environ.get("AUSMT_PS_JSON", "")
monitored = os.environ["AUSMT_MON"].split()
healthchecked = set(os.environ["AUSMT_HC"].split())

# compose emits EITHER a JSON array OR one JSON object per line (JSONL). Accept both.
records = []
stripped = raw.strip()
if stripped.startswith("["):
    try:
        records = json.loads(stripped)
    except Exception:
        records = []
else:
    for line in stripped.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            records.append(json.loads(line))
        except Exception:
            pass

by_service = {}
for rec in records:
    if not isinstance(rec, dict):
        continue
    name = rec.get("Service") or rec.get("Name") or ""
    if name:
        by_service[name] = rec

problems = []
for svc in monitored:
    rec = by_service.get(svc)
    if rec is None:
        problems.append(f"{svc}: not present in 'docker compose ps' (container not created / never started)")
        continue
    state = (rec.get("State") or "").lower()
    health = (rec.get("Health") or "").lower()
    if state != "running":
        # exited / restarting / dead / paused / created — all faults for a long-running service.
        exit_code = rec.get("ExitCode")
        extra = f" exit={exit_code}" if exit_code not in (None, "", 0) else ""
        problems.append(f"{svc}: state={state or 'unknown'}{extra} (expected running)")
        continue
    # Running: for a healthchecked service, a present-and-not-healthy Health is a fault. "starting" is
    # the transient warm-up window (the compose start_period) — not yet a fault. gw-runner has no
    # healthcheck, so its Health is legitimately empty and never fails here.
    if svc in healthchecked and health and health not in ("healthy", "starting"):
        problems.append(f"{svc}: health={health} (running but healthcheck failing)")
        continue
    # Belt: an explicit RestartCount, when compose exposes it, catches a container that is momentarily
    # "running" between crash-loop restarts.
    rc = rec.get("RestartCount")
    try:
        if rc is not None and int(rc) > 0 and state == "restarting":
            problems.append(f"{svc}: restart-looping (RestartCount={rc})")
    except (TypeError, ValueError):
        pass
print("\n".join(problems) or "OK")
PYEOF
)"
  reader_rc=$?

  if [ "$reader_rc" -ne 0 ] || [ -z "$problems" ]; then
    check_broken "the reader of 'docker compose ps' gave no verdict (exit status $reader_rc)"
  elif [ "$problems" = "OK" ]; then
    check_ok
  else
    # One fail line per problem service, prefixed so the alert body reads clearly. A here-string via a
    # heredoc keeps the read loop in THIS shell (a `printf | while` would run the loop in a subshell and
    # lose the FAILURES appends).
    while IFS= read -r line; do
      [ -n "$line" ] || continue
      add_failure "service $line"
    done <<EOF
$problems
EOF
  fi
}

# --------------------------------------------------------------------------------------------------
# Check b: disk usage of the filesystem holding $AUSMT_DATA_DIR.
#   `df -P <dir>` (POSIX portable output) — read the Use%% column of the data row, strip the '%', and
#   fail if it is > AUSMT_ALERT_DISK_PCT. Uploads, builds, and the DB all land under $AUSMT_DATA_DIR, so
#   this is the filesystem whose exhaustion silently wedges the pipeline.
# --------------------------------------------------------------------------------------------------
check_disk() {
  data_dir="${AUSMT_DATA_DIR:-}"
  if [ -z "$data_dir" ]; then
    add_failure "disk: AUSMT_DATA_DIR unset -- cannot check the data filesystem"
    return
  fi
  if [ ! -d "$data_dir" ]; then
    add_failure "disk: AUSMT_DATA_DIR does not exist: $data_dir (unmounted volume? typo?)"
    return
  fi
  # -P => POSIX one-line-per-fs format; the 5th field of the data row is "NN%".
  used_pct="$(df -P "$data_dir" 2>/dev/null | awk 'NR==2 {gsub(/%/,"",$5); print $5}')"
  OPS_DISK_PCT="$used_pct"   # hoist for the ops-status writer (the Box card's disk gauge)
  if [ -z "$used_pct" ]; then
    add_failure "disk: could not read df output for $data_dir"
    return
  fi
  # Integer compare (df Use% is always an integer). Guard against a non-numeric df quirk.
  case "$used_pct" in
    ''|*[!0-9]*)
      add_failure "disk: unexpected df Use% value '$used_pct' for $data_dir"
      return ;;
  esac
  if [ "$used_pct" -le "$DISK_PCT_MAX" ]; then
    check_ok
  elif [ "$used_pct" -gt "$DISK_PCT_MAX" ]; then
    add_failure "disk: $data_dir filesystem ${used_pct}% used (threshold ${DISK_PCT_MAX}%)"
  fi
}

# --------------------------------------------------------------------------------------------------
# Check b2: KERNEL memory. `df` measures bytes on disk and compose measures containers; neither can
#   see the kernel's own allocations. SUnreclaim (kB, from $AUSMT_ALERT_MEMINFO) is the slab the
#   kernel CANNOT hand back under pressure, so it is not cache and no process holds it: it grows
#   silently while user-space RSS stays flat and ends with a box that will not schedule. The reading
#   is recorded on EVERY pass so the operator has a series, and fails past AUSMT_ALERT_SUNRECLAIM_MB.
#   No file, or no SUnreclaim line, is UNKNOWN, never a failure: this is one of two halves and the
#   monitor's absent-ping timeout still covers a box that has actually gone. A file or a line that is
#   there and cannot be read is a check that could not run.
# --------------------------------------------------------------------------------------------------
check_kernel_memory() {
  [ -f "$MEMINFO_FILE" ] || { check_no_reading "$MEMINFO_FILE does not exist on this host"; return; }
  km_kb=$(awk '$1 == "SUnreclaim:" { print ($2 == "" ? "none" : $2); exit }' "$MEMINFO_FILE") || {
    check_broken "$MEMINFO_FILE could not be read"; return; }
  case "$km_kb" in
    '') check_no_reading "$MEMINFO_FILE has no SUnreclaim line"; return ;;
    *[!0-9]*) check_broken "the SUnreclaim line in $MEMINFO_FILE holds no number"; return ;;
  esac
  OPS_SUNRECLAIM_MB=$((km_kb / 1024))
  if [ "$OPS_SUNRECLAIM_MB" -le "$SUNRECLAIM_MAX_MB" ]; then
    check_ok
  elif [ "$OPS_SUNRECLAIM_MB" -gt "$SUNRECLAIM_MAX_MB" ]; then
    add_failure "kernel-memory: SUnreclaim (unreclaimable kernel slab, held by NO process) is ${OPS_SUNRECLAIM_MB} MB (threshold ${SUNRECLAIM_MAX_MB} MB) -- the kernel is leaking and the box will stop scheduling. Capture /proc/meminfo and /proc/slabinfo for the culprit cache, then schedule a reboot before it wedges."
  fi
}

# --------------------------------------------------------------------------------------------------
# Check b3: ACPI SCI storm. A General Purpose Event the firmware never clears re-arms the System
#   Control Interrupt in a tight loop: one core sits pegged in kernel context, builds slow to a crawl,
#   and no container, log or process table names a cause. The observable is the RATE of the "acpi"
#   IRQ row in $AUSMT_ALERT_INTERRUPTS (its per-CPU columns summed), which needs TWO readings, so the
#   previous sample is carried in $ACPI_SAMPLE_FILE. A first run has nothing to compare against and
#   records only; a counter that went BACKWARDS is a reboot, likewise recorded without a verdict.
# --------------------------------------------------------------------------------------------------
check_acpi_storm() {
  [ -f "$INTERRUPTS_FILE" ] || { check_no_reading "$INTERRUPTS_FILE does not exist on this host"; return; }
  # The per-CPU counts are the fields between the IRQ number and the first non-numeric field (the
  # controller name), so the sum stops at that boundary rather than assuming a column count. %.0f
  # because some awks print a large sum in exponent form.
  acpi_now=$(awk '$1 ~ /^[0-9]+:$/ && $0 ~ /(^|[ ,])acpi([ ,]|$)/ {
                    total = 0
                    for (i = 2; i <= NF; i++) { if ($i ~ /^[0-9]+$/) { total += $i } else { break } }
                    printf "%.0f\n", total
                    exit
                  }' "$INTERRUPTS_FILE") || { check_broken "$INTERRUPTS_FILE could not be read"; return; }
  case "$acpi_now" in
    '') check_no_reading "$INTERRUPTS_FILE has no acpi line"; return ;;
    *[!0-9]*) check_broken "the acpi line in $INTERRUPTS_FILE holds no number"; return ;;
  esac
  OPS_ACPI_COUNT="$acpi_now"
  acpi_epoch=$(date -u +%s 2>/dev/null || true)
  case "${acpi_epoch:-}" in
    ''|*[!0-9]*) check_broken "the clock could not be read"; return ;;
  esac
  [ -d "$STATE_DIR" ] || { check_broken "no gateway/state directory to keep the sample in"; return; }

  if [ -f "$ACPI_SAMPLE_FILE" ]; then
    acpi_prev=$(sed -n 's/.*"count"[^0-9]*\([0-9][0-9]*\).*/\1/p' "$ACPI_SAMPLE_FILE" 2>/dev/null | head -n 1)
    acpi_prev_epoch=$(sed -n 's/.*"epoch"[^0-9]*\([0-9][0-9]*\).*/\1/p' "$ACPI_SAMPLE_FILE" 2>/dev/null | head -n 1)
    if [ -n "${acpi_prev:-}" ] && [ -n "${acpi_prev_epoch:-}" ]; then
      acpi_dsec=$((acpi_epoch - acpi_prev_epoch))
      acpi_dcount=$((acpi_now - acpi_prev))
      if [ "$acpi_dsec" -gt 0 ] && [ "$acpi_dcount" -ge 0 ]; then
        OPS_ACPI_PER_MIN=$((acpi_dcount * 60 / acpi_dsec))
      fi
    fi
  fi
  if [ -z "$OPS_ACPI_PER_MIN" ]; then
    check_no_reading "there is no earlier sample to take a rate against"
  elif [ "$OPS_ACPI_PER_MIN" -le "$SCI_PER_MIN_MAX" ]; then
    check_ok
  elif [ "$OPS_ACPI_PER_MIN" -gt "$SCI_PER_MIN_MAX" ]; then
    add_failure "acpi: the firmware SCI is storming at ${OPS_ACPI_PER_MIN} interrupts/min (threshold ${SCI_PER_MIN_MAX}/min) -- a General Purpose Event is not clearing and is burning a core. Read /sys/firmware/acpi/interrupts/gpe* for the one with the runaway count and mask it (echo disable > that gpe file), then plan a firmware update."
  fi

  # Re-sample on EVERY pass, failing or not: the next rate must be measured against the most recent
  # reading, and a sample left stale would spread one storm's delta over hours and hide it. With no
  # stored sample there is never a rate, so a failed write is a check that could not run.
  acpi_tmp=$(mktemp "$ACPI_SAMPLE_FILE.tmp.XXXXXX") || { check_broken "the sample could not be stored"; return; }
  chmod 0644 "$acpi_tmp" 2>/dev/null || true
  if printf '{\n "count": %s,\n "at": "%s",\n "epoch": %s\n}\n' \
       "$acpi_now" "$(now_utc)" "$acpi_epoch" > "$acpi_tmp" && mv -f "$acpi_tmp" "$ACPI_SAMPLE_FILE"; then
    return
  fi
  rm -f "$acpi_tmp"
  check_broken "the sample could not be stored"
}

# --------------------------------------------------------------------------------------------------
# Check c: serve-reconcile freshness (reconcile.sh writes $AUSMT_DATA_DIR/gateway/state/
#   reconcile-status.json every ~15 min; fields per reconcile.sh: last_run (ISO-8601 UTC
#   %Y-%m-%dT%H:%M:%SZ) + action). Fail if:
#     * the file is missing (the reconcile timer is not running / never wrote one) — WARN-class only on
#       a fresh install; here we treat absence as a fail because on a configured box the timer must run,
#     * last_run is older than AUSMT_ALERT_RECONCILE_MAX_MIN (the timer stalled), OR
#     * action == "failed" (a build/verify failure - the fail-closed state), OR
#     * action == "untracked_blocked" (the reconcile agent REFUSED to rebuild because surveys-live has
#       untracked survey dirs the build would serve; needs an operator, no self-heal).
#   noop/rebuilt/sync_failed do NOT fail here: one failed fetch is a network blip, and check c2 judges
#   how long fetches have been failing.
# --------------------------------------------------------------------------------------------------
check_reconcile() {
  data_dir="${AUSMT_DATA_DIR:-}"
  [ -n "$data_dir" ] || { add_failure "reconcile: AUSMT_DATA_DIR unset -- cannot find reconcile-status.json"; return; }
  status_file="$data_dir/gateway/state/reconcile-status.json"
  if [ ! -f "$status_file" ]; then
    add_failure "reconcile: $status_file missing (reconcile timer not running, or no pass has completed yet)"
    return
  fi
  if [ -z "$PY" ]; then
    add_failure "reconcile: no working python3/python on PATH -- cannot parse reconcile-status.json"
    return
  fi
  # The reader prints a single reason line if the status is stale or failed, else the line OK. No
  # output, or a nonzero exit, is a reader that did not finish.
  reason="$(AUSMT_RS_MAX_MIN="$RECONCILE_MAX_MIN" "$PY" - "$status_file" <<'PYEOF'
import datetime, json, os, sys

path = sys.argv[1]
max_min = int(os.environ["AUSMT_RS_MAX_MIN"])
try:
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
except Exception as exc:
    print(f"reconcile-status.json unreadable/corrupt ({exc})")
    raise SystemExit(0)

action = doc.get("action")
last_run = doc.get("last_run")

if action == "failed":
    if doc.get("oom_kill") is True:
        # reconcile.sh found a kernel out-of-memory kill inside the failed build window. Name it, so
        # the dead-man ping tells the operator what to do (RAM/swap) rather than "see log tail": the
        # cause of a run of "rebuild FAILED" nights otherwise sits unread in the kernel journal.
        # NOTE: no apostrophes or backticks in this heredoc (it sits inside a $(...) substitution and
        # the POSIX sh on macOS cannot parse them there).
        print(f"action=failed - the build was KILLED BY THE KERNEL FOR RUNNING OUT OF MEMORY (OOM kill in "
              f"the build window; kernel lines in reconcile-status.json log_tail; last_run={last_run})")
        raise SystemExit(0)
    print(f"action=failed (last build/verify failed; last_run={last_run})")
    raise SystemExit(0)

if action == "untracked_blocked":
    # The reconcile agent REFUSED to rebuild: surveys-live has untracked survey dirs the build would
    # SERVE though git cannot remove them. This needs an operator and does not
    # self-heal, so it is an ALERT (unlike sync_failed, which is a transient panel state). The offending
    # names are carried in log_tail — surface them so the dead-man ping names the dir(s).
    detail = doc.get("log_tail") or "untracked survey dir(s) present"
    print(f"action=untracked_blocked - reconcile REFUSED the rebuild: {detail} (last_run={last_run})")
    raise SystemExit(0)

if doc.get("publish") == "failed":
    # This host serves the right build and the public serving replica does not have it. The sender
    # names the step it stopped at, and that line is what the operator acts on.
    detail = doc.get("publish_detail") or "see publish_detail in reconcile-status.json"
    print(f"publish=failed - the serving replica did not take the served build: {detail} (last_run={last_run})")
    raise SystemExit(0)

# Age check on last_run (ISO-8601 UTC, e.g. 2026-07-10T03:20:00Z — the format reconcile.sh writes).
if not last_run:
    print("no last_run timestamp in reconcile-status.json (never completed a pass?)")
    raise SystemExit(0)
try:
    ts = datetime.datetime.strptime(last_run, "%Y-%m-%dT%H:%M:%SZ").replace(
        tzinfo=datetime.timezone.utc)
except Exception:
    print(f"unparseable last_run '{last_run}' in reconcile-status.json")
    raise SystemExit(0)
now = datetime.datetime.now(datetime.timezone.utc)
age_min = (now - ts).total_seconds() / 60.0
if age_min > max_min:
    print(f"stale: last_run {last_run} is {int(age_min)} min old (threshold {max_min} min) -- reconcile timer stalled?")
else:
    print("OK")
PYEOF
)"
  reader_rc=$?
  if [ "$reader_rc" -ne 0 ] || [ -z "$reason" ]; then
    check_broken "the reader of reconcile-status.json gave no verdict (exit status $reader_rc)"
  elif [ "$reason" = "OK" ]; then
    check_ok
  else
    add_failure "reconcile: $reason"
  fi
}

# --------------------------------------------------------------------------------------------------
# Check d: nightly-backup freshness.
#   Newest snapshot dir under $AUSMT_BACKUP_DIR (else $AUSMT_DATA_DIR/backups) — dirs are named
#   <utc-ts> matching [0-9]*Z (backup.sh). Fail if the newest is older than AUSMT_ALERT_BACKUP_MAX_H,
#   or if `systemctl is-failed ausmt-backup.service` reports the unit failed. A MISSING backups dir on a
#   configured box is a WARN-class line (fresh install before the first backup) — still surfaced so the
#   operator knows the backup timer has not run, but phrased as a warning.
# --------------------------------------------------------------------------------------------------
check_backup() {
  data_dir="${AUSMT_DATA_DIR:-}"
  [ -n "$data_dir" ] || { add_failure "backup: AUSMT_DATA_DIR unset -- cannot find the backups dir"; return; }
  backups_dir="${AUSMT_BACKUP_DIR:-$data_dir/backups}"

  # systemd's own view of the last backup run, if systemctl exists (it will on the box; not on a Mac/CI).
  if command -v systemctl >/dev/null 2>&1; then
    unit_state="$(systemctl is-failed ausmt-backup.service 2>/dev/null)"
    [ -n "$unit_state" ] || check_broken "systemctl gave no state for ausmt-backup.service"
    if [ "$unit_state" = "failed" ]; then
      add_failure "backup: systemd reports ausmt-backup.service FAILED (last nightly backup errored) -- check 'systemctl status ausmt-backup.service'"
    fi
  fi

  if [ ! -d "$backups_dir" ]; then
    # Fresh install before the first backup: a WARN, not a hard state (still surfaced so it is not
    # silently ignored). We add it as a failure line so it reaches the operator, prefixed WARN.
    add_failure "backup: WARN backups dir $backups_dir does not exist yet (no backup has run -- expected only on a fresh install; if the box has been up >1 day the backup timer is not installed)"
    return
  fi

  # Newest snapshot dir by name (UTC-timestamp names sort chronologically), matching backup.sh's glob.
  newest="$(find "$backups_dir" -mindepth 1 -maxdepth 1 -type d -name '[0-9]*Z' 2>/dev/null | sort -r | head -n 1)"
  if [ -z "$newest" ]; then
    add_failure "backup: no snapshot dirs under $backups_dir (backup timer installed but no successful backup yet)"
    return
  fi

  # Age of the newest snapshot dir in hours, from its mtime. `find -mmin` is the portable-enough test:
  # a dir NOT modified within the last (BACKUP_MAX_H*60) minutes is too old.
  max_min=$((BACKUP_MAX_H * 60))
  if [ -z "$(find "$newest" -maxdepth 0 -mmin "-$max_min" 2>/dev/null)" ]; then
    add_failure "backup: newest snapshot $(basename "$newest") is older than ${BACKUP_MAX_H}h -- the nightly backup has not run recently"
  fi

  # RESTORABILITY, not just presence. A snapshot that has never been restored is a hypothesis: the
  # checks above prove a backup EXISTS and is FRESH, which is exactly the pair that reads as green
  # while the bytes are unrestorable. restore-drill.sh (ausmt-drill.timer) records its verdict here,
  # so a missing record means the drill is not installed and a stale one means it has stopped running.
  drill="$backups_dir/latest-drill.json"
  if [ ! -f "$drill" ]; then
    add_failure "backup: WARN no restore drill has ever recorded a verdict ($drill missing) -- 'backup fresh' is not 'backup restorable'; install ausmt-drill.timer (deploy/systemd) or run deploy/scripts/restore-drill.sh once"
  elif grep -q '"verdict"[[:space:]]*:[[:space:]]*"fail"' "$drill" 2>/dev/null; then
    add_failure "backup: the last restore drill FAILED ($drill) -- the newest snapshot did not restore; investigate before relying on it"
  elif ! grep -q '"verdict"[[:space:]]*:[[:space:]]*"pass"' "$drill" 2>/dev/null; then
    check_broken "the restore drill record $drill holds no readable verdict"
  else
    drill_max_min=$((DRILL_MAX_H * 60))
    if [ -z "$(find "$drill" -maxdepth 0 -mmin "-$drill_max_min" 2>/dev/null)" ]; then
      add_failure "backup: the last restore drill is older than ${DRILL_MAX_H}h -- restorability is no longer proven; check 'systemctl status ausmt-drill.timer'"
    fi
  fi
  # Reached only with every reading taken; a problem added above outranks it.
  check_ok
}

# --------------------------------------------------------------------------------------------------
# Checks c2, d2 and d3: the sync of the survey repository, the usage statistics job and the pull of the
#   front-door logs it counts. A host with no record of a good run yet gets one threshold of grace,
#   counted from the first pass that found it missing. The watch file that keeps that moment is never
#   moved, or a job that never succeeds would stay green.
# --------------------------------------------------------------------------------------------------
# judge_record <kind> <record> <watch file> <threshold min>: sets VERDICT to OK, to "GRACE <text>" or
# to one failure reason. Returns nonzero when the reader did not finish.
judge_record() {
  VERDICT="$(AUSMT_JR_MAX_MIN="$4" "$PY" - "$1" "$2" "$3" <<'PYEOF'
import datetime, json, os, sys

# NOTE: no apostrophes or backticks in this heredoc (it sits inside a $(...) substitution and the
# POSIX sh on macOS cannot parse them there).
kind, record, watch = sys.argv[1:4]
max_min = int(os.environ["AUSMT_JR_MAX_MIN"])
field = {"stats": "generated_at", "pull": "last_good_pull", "sync": "last_sync_ok"}[kind]
good = "good sync" if kind == "sync" else "good run"
FMT = "%Y-%m-%dT%H:%M:%SZ"
now = datetime.datetime.now(datetime.timezone.utc)

def done(text):
    print(text)
    raise SystemExit(0)

def recorded():
    # Passes that never synced write the status file too, so there the field is the record.
    if kind != "sync":
        return os.path.lexists(record)
    try:
        with open(record, encoding="utf-8") as fh:
            return json.load(fh).get(field) is not None
    except Exception as exc:
        done(f"{record} cannot be read ({type(exc).__name__}), so the age of the last good sync is unknown")

def read(path, field):
    # The document and its age in minutes. Anything that cannot be read is a failure reason.
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
        at = datetime.datetime.strptime(doc[field], FMT).replace(tzinfo=datetime.timezone.utc)
    except Exception as exc:
        done(f"{path} cannot be read ({type(exc).__name__}), so its age is unknown")
    age = (now - at).total_seconds() / 60.0
    if age < -5:
        done(f"{path} is stamped in the future ({doc[field]}), so its age is unknown")
    return doc, at, age

if not recorded():
    if not os.path.lexists(watch):
        tmp = f"{watch}.tmp.{os.getpid()}"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"first_missing": now.strftime(FMT)}, fh)
        os.chmod(tmp, 0o644)
        os.replace(tmp, watch)
    doc, at, age = read(watch, "first_missing")
    since = doc["first_missing"]
    if age <= max_min:
        done(f"GRACE no record of a {good} at {record} yet; it was first missed at {since}")
    never = "been recorded in" if kind == "sync" else "left a record at"
    done(f"no {good} has ever {never} {record}; it was first missed at {since}, "
         f"{int(age)} min ago (threshold {max_min} min)")

doc, at, age = read(record, field)
if age > max_min:
    done(f"the last {good} was at {doc[field]}, {int(age)} min ago (threshold {max_min} min)")
if kind == "stats":
    # A good write closes the day before it. One that closed less left days open, however new it is.
    closed = doc.get("last_folded_date")
    if isinstance(closed, str) and closed >= at.date().isoformat():
        done(f"{record} names {closed} as closed, a day that had not ended at {doc[field]}")
    if closed != (at.date() - datetime.timedelta(days=1)).isoformat():
        done(f"the write at {doc[field]} closed days only up to {closed}; the days after it are open")
    if closed in (doc.get("incomplete_days") or []):
        done(f"the write at {doc[field]} closed {closed} without all of its logs")
print("OK")
PYEOF
)"
}

# Turn VERDICT into the verdict of the check in progress: report_record <reader status> <hint>.
report_record() {
  if [ "$1" -ne 0 ] || [ -z "$VERDICT" ]; then
    check_broken "its reader gave no verdict (exit status $1)"
    return
  fi
  case "$VERDICT" in
    OK) check_ok ;;
    "GRACE "*) check_no_reading "${VERDICT#GRACE }" ;;
    *) add_failure "$CHECK: $VERDICT -- $2" ;;
  esac
}

check_survey_sync() {
  [ -d "$STATE_DIR" ] || { check_broken "no gateway/state directory to look for reconcile-status.json in"; return; }
  [ -n "$PY" ] || { check_broken "no working python3/python on PATH"; return; }
  judge_record sync "$STATE_DIR/reconcile-status.json" "$STATE_DIR/sync-watch.json" $((SYNC_MAX_H * 60))
  report_record $? "while the sync is stopped, newly published surveys are not served; see 'journalctl -u ausmt-reconcile.service' and deploy/README.md, 'When the survey sync stops'"
}

check_usage_stats() {
  [ -d "$STATE_DIR" ] || { check_broken "no gateway/state directory to look for stats.json in"; return; }
  [ -n "$PY" ] || { check_broken "no working python3/python on PATH"; return; }
  hint="see 'journalctl -u ausmt-stats.service' and deploy/README.md, 'When the statistics job fails'"
  if command -v systemctl >/dev/null 2>&1; then
    unit_state="$(systemctl is-failed ausmt-stats.service 2>/dev/null)"
    [ -n "$unit_state" ] || check_broken "systemctl gave no state for ausmt-stats.service"
    [ "$unit_state" != "failed" ] || add_failure "$CHECK: systemd reports ausmt-stats.service FAILED -- $hint"
  fi
  judge_record stats "${AUSMT_STATS_FILE:-$STATE_DIR/stats.json}" "$STATE_DIR/stats-watch.json" $((STATS_MAX_H * 60))
  report_record $? "$hint"
}

check_log_pull() {
  pull_record="${AUSMT_FRONTDOOR_LOG_DEST:-${AUSMT_DATA_DIR:-}/logs/caddy}/frontdoor-pull.json"
  if [ -z "${AUSMT_FRONTDOOR_LOG_REMOTE:-}" ]; then
    # A record with no setting is a pull that lost its configuration, not a host that never pulled.
    if [ -e "$pull_record" ]; then
      add_failure "$CHECK: AUSMT_FRONTDOOR_LOG_REMOTE is not set but $pull_record shows this host pulls front-door logs -- set it again in deploy/.env, or delete that file if the pull was retired"
    else
      check_no_reading "this host pulls no front-door logs (AUSMT_FRONTDOOR_LOG_REMOTE is not set)"
    fi
    return
  fi
  [ -d "$STATE_DIR" ] || { check_broken "no gateway/state directory to keep the watch file in"; return; }
  [ -n "$PY" ] || { check_broken "no working python3/python on PATH"; return; }
  judge_record pull "$pull_record" "$STATE_DIR/frontdoor-pull-watch.json" "$PULL_MAX_MIN"
  report_record $? "days stay open until a pull works; see 'journalctl -u ausmt-frontdoor-logs.service'"
}

# --------------------------------------------------------------------------------------------------
# Check e: PERSISTENT-PAUSE alarm.
#   The curator can pause auto-rebuild (pause.flag; reconcile auto-expires it after 6 h). A single
#   pause is fine. The threat is a SLOW RE-ARM — re-writing the flag once per expiry window keeps
#   auto-rebuild dead forever while every INDIVIDUAL flag stays "fresh" (a single-flag age check would
#   never fire). We defeat that by carrying a CONTINUOUS-SPAN first_seen forward from the previous
#   ops-status.json: as long as a pause.flag is present on each tick, first_seen persists across
#   re-arms, so cumulative = now - first_seen grows past the window and this fails LOUDLY.
#   A pause active/re-armed beyond PAUSE_MAX_H cumulative is a failure line AND an ops-floor amber fact.
# --------------------------------------------------------------------------------------------------
check_pause() {
  [ -d "$STATE_DIR" ] || { check_broken "no gateway/state directory to look for pause.flag in"; return; }
  pause_flag="$STATE_DIR/pause.flag"
  [ -f "$pause_flag" ] || { check_ok; return; }   # no pause => nothing to track (globals stay at defaults)
  # Key on the SAME freshness reconcile honours. An EXPIRED flag (mtime older than the expiry)
  # is IGNORED by reconcile: it is NOT freezing serving, so it must not alarm and must NOT extend the
  # cumulative span (leave the globals at their defaults => active=0 => the carried span resets).
  if [ -n "$(find "$pause_flag" -maxdepth 0 -mmin "+$PAUSE_EXPIRY_MIN" 2>/dev/null)" ]; then
    check_ok
    return
  fi
  OPS_PAUSE_ACTIVE=1
  # The ops fact still shows active without python, just not the persistence verdict.
  [ -n "$PY" ] || { check_broken "no working python3/python on PATH"; return; }
  # Compute: first_seen (carried from prev ops-status if it was already active, else now), the flag's
  # own paused_at, the cumulative hours, and the persistent verdict. Prints: first_seen|paused_at|hours|persistent
  line=$(AUSMT_PF="$pause_flag" AUSMT_PREV="${OPS_STATUS_FILE:-}" AUSMT_NOW="$(now_utc)" \
         AUSMT_MAX_H="$PAUSE_MAX_H" "$PY" - <<'PYEOF'
import datetime, json, os

def load(p):
    if not p or not os.path.isfile(p):
        return None
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None

def parse(ts):
    if not isinstance(ts, str) or not ts:
        return None
    try:
        return datetime.datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
    except Exception:
        return None

now_s = os.environ["AUSMT_NOW"]
now = parse(now_s)
flag = load(os.environ.get("AUSMT_PF"))
paused_at = flag.get("paused_at") if isinstance(flag, dict) else None

prev = load(os.environ.get("AUSMT_PREV")) or {}
prev_pause = prev.get("pause") if isinstance(prev.get("pause"), dict) else {}
# Carry the continuous-span first_seen: only if the previous tick ALSO saw an active pause.
if prev_pause.get("active") and prev_pause.get("first_seen"):
    first_seen = prev_pause.get("first_seen")
else:
    first_seen = paused_at or now_s        # a fresh span starts now (or at the flag's own stamp)

fs = parse(first_seen)
# An unreadable start time leaves persistent empty: no length, so no verdict.
hours = ""
persistent = ""
if fs is not None and now is not None:
    h = (now - fs).total_seconds() / 3600.0
    hours = f"{h:.1f}"
    persistent = 1 if h > float(os.environ["AUSMT_MAX_H"]) else 0
print(f"{first_seen}|{paused_at or ''}|{hours}|{persistent}")
PYEOF
)
  if [ -n "$line" ]; then
    OPS_PAUSE_FIRST_SEEN=$(printf '%s' "$line" | cut -d'|' -f1)
    OPS_PAUSE_PAUSED_AT=$(printf '%s' "$line" | cut -d'|' -f2)
    OPS_PAUSE_CUMULATIVE_H=$(printf '%s' "$line" | cut -d'|' -f3)
    OPS_PAUSE_PERSISTENT=$(printf '%s' "$line" | cut -d'|' -f4)
  fi
  if [ -z "$line" ]; then
    check_broken "the reader of the pause record gave no verdict"
  elif [ "$OPS_PAUSE_PERSISTENT" = "0" ]; then
    check_ok
  elif [ "$OPS_PAUSE_PERSISTENT" != "1" ]; then
    check_broken "the pause record holds no readable start time"
  else
    add_failure "pause: auto-rebuild has been PAUSED for ${OPS_PAUSE_CUMULATIVE_H}h cumulative (threshold ${PAUSE_MAX_H}h) -- serving may be frozen. Resume auto-rebuild from the serve screen, or investigate a re-armed pause (stolen session / XSS). first_seen=${OPS_PAUSE_FIRST_SEEN}"
  fi
}

# --------------------------------------------------------------------------------------------------
# Check f: PERSISTENT ROLLBACK-PIN alarm.
#   A "serve this build" rollback writes rollback.pin, which reconcile respects INDEFINITELY (no
#   expiry) — a curator who rolls back and forgets freezes the box on an old build silently. Give the
#   pin the SAME persistent-freeze visibility as a pause: carry a continuous first_seen forward while
#   the pin stands; a pin held past PIN_MAX_H cumulative is a failure line + an ops-floor fact.
# --------------------------------------------------------------------------------------------------
check_pin() {
  [ -d "$STATE_DIR" ] || { check_broken "no gateway/state directory to look for rollback.pin in"; return; }
  pin_file="$STATE_DIR/rollback.pin"
  [ -f "$pin_file" ] || { check_ok; return; }     # no pin => nothing to track
  OPS_PIN_ACTIVE=1
  [ -n "$PY" ] || { check_broken "no working python3/python on PATH"; return; }
  line=$(AUSMT_PIN="$pin_file" AUSMT_PREV="${OPS_STATUS_FILE:-}" AUSMT_NOW="$(now_utc)" \
         AUSMT_MAX_H="$PIN_MAX_H" "$PY" - <<'PYEOF'
import datetime, json, os

def load(p):
    if not p or not os.path.isfile(p):
        return None
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None

def parse(ts):
    if not isinstance(ts, str) or not ts:
        return None
    try:
        return datetime.datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
    except Exception:
        return None

now_s = os.environ["AUSMT_NOW"]
now = parse(now_s)
pin = load(os.environ.get("AUSMT_PIN"))
build = pin.get("pinned_build") if isinstance(pin, dict) else None
pinned_at = pin.get("pinned_at") if isinstance(pin, dict) else None

prev = load(os.environ.get("AUSMT_PREV")) or {}
prev_pin = prev.get("pin") if isinstance(prev.get("pin"), dict) else {}
if prev_pin.get("active") and prev_pin.get("first_seen"):
    first_seen = prev_pin.get("first_seen")
else:
    first_seen = pinned_at or now_s

fs = parse(first_seen)
# An unreadable start time leaves persistent empty: no length, so no verdict.
hours = ""
persistent = ""
if fs is not None and now is not None:
    h = (now - fs).total_seconds() / 3600.0
    hours = f"{h:.1f}"
    persistent = 1 if h > float(os.environ["AUSMT_MAX_H"]) else 0
print(f"{first_seen}|{build or ''}|{hours}|{persistent}")
PYEOF
)
  if [ -n "$line" ]; then
    OPS_PIN_FIRST_SEEN=$(printf '%s' "$line" | cut -d'|' -f1)
    OPS_PIN_BUILD=$(printf '%s' "$line" | cut -d'|' -f2)
    OPS_PIN_CUMULATIVE_H=$(printf '%s' "$line" | cut -d'|' -f3)
    OPS_PIN_PERSISTENT=$(printf '%s' "$line" | cut -d'|' -f4)
  fi
  if [ -z "$line" ]; then
    check_broken "the reader of the pin record gave no verdict"
  elif [ "$OPS_PIN_PERSISTENT" = "0" ]; then
    check_ok
  elif [ "$OPS_PIN_PERSISTENT" != "1" ]; then
    check_broken "the pin record holds no readable start time"
  else
    add_failure "pin: a rollback pin (serving builds/${OPS_PIN_BUILD:-?}) has stood for ${OPS_PIN_CUMULATIVE_H}h (threshold ${PIN_MAX_H}h) -- auto-rebuild is frozen on an old build. Force/Request a rebuild to move forward, or remove the pin. first_seen=${OPS_PIN_FIRST_SEEN}"
  fi
}

# --------------------------------------------------------------------------------------------------
# Write ops-status.json for the curator ops floor. SEPARATE from the ping:
# it runs every pass, INCLUDING when alerting is unconfigured, because the ops floor must reflect
# box state before (and independently of) the external dead-man monitor being wired. Atomic (mktemp +
# chmod 0644 + mv, the reconcile.sh posture) so the gateway container (uid 10002, group-shared state
# dir) never reads a half-written file and can always read a complete one. Best-effort: ANY failure
# here is a warning, never a change to the pass's exit code (the ping is the timer's real contract).
#
# The facts, over what the checks already gather (service health / disk / reconcile / backup):
#   * freshness: code checkout AND surveys-live, each local short HEAD vs its last-fetched tracking
#     ref (@{u}). NO fetch here (a network side effect in the alert timer is itself a failure mode,
#     and a fetch that cannot reach origin is exactly the reconcile sync-strip's job) — so this
#     reflects the last SUCCESSFUL fetch; behind => the card's row goes amber. (The two
#     signals are complementary — the sync strip catches "cannot reach origin", freshness catches
#     "reached it, but the checkout is behind".)
#   * reconcile sync state: action + a sync_failed STREAK (count + since), derived by carrying the
#     previous ops-status.json forward, so a 4-hour hidden sync_failed reads
#     as "failing for N ticks since T", not a silent single line.
#   * retained-build inventory: each site-data/builds/<ts> dir's build.json (id/engine/source) +
#     build_report.json (stations) + build_provenance.json `cache` block (the cache forensics:
#     salt_fp / write_errors / read_errors) + a serving marker (== current symlink target).
#   * log tail: the newest site-data/logs/*.build.log, last 60 lines, copied into the file (the
#     gateway has no site-data mount — this is how a shell-less curator reads build forensics).
#   * kernel: unreclaimable slab in MB and the ACPI interrupt rate per minute, each beside its
#     threshold, so the floor shows a series rather than only the moment a threshold is crossed.
# --------------------------------------------------------------------------------------------------
write_ops_status() {
  # _checks_ok=1 when every check reported OK (no failure lines); _installed=1 when a ping URL
  # is configured. Both are computed by the caller and passed in.
  _checks_ok="$1"; _installed="$2"

  if [ -z "$STATE_DIR" ] || [ ! -d "$STATE_DIR" ]; then
    printf '%s ops-status: state dir unavailable (%s) -- not writing ops-status.json\n' \
      "$(date -u +%H:%M:%SZ)" "${STATE_DIR:-<AUSMT_DATA_DIR unset>}" >&2
    return 0
  fi
  if [ -z "$PY" ]; then
    printf '%s ops-status: no python3/python -- not writing ops-status.json\n' "$(date -u +%H:%M:%SZ)" >&2
    return 0
  fi

  # ----- git freshness (NO fetch): local short HEAD vs last-fetched tracking ref, both repos -----
  _code_dir="${AUSMT_CODE_DIR:-}"
  _code_sha=""; _code_origin=""
  if [ -n "$_code_dir" ] && [ -e "$_code_dir/.git" ]; then
    _code_sha=$(git -C "$_code_dir" rev-parse --short HEAD 2>/dev/null || true)
    _code_origin=$(git -C "$_code_dir" rev-parse --short '@{u}' 2>/dev/null || true)
  fi
  _sl_dir="${DATA_DIR_ROOT:+$DATA_DIR_ROOT/surveys-live}"
  _sl_sha=""; _sl_origin=""
  if [ -n "$_sl_dir" ] && [ -e "$_sl_dir/.git" ]; then
    _sl_sha=$(git -C "$_sl_dir" rev-parse --short HEAD 2>/dev/null || true)
    _sl_origin=$(git -C "$_sl_dir" rev-parse --short '@{u}' 2>/dev/null || true)
  fi

  # ----- uptime (best-effort, box card) -----
  _uptime=""
  if command -v uptime >/dev/null 2>&1; then
    _uptime=$(uptime -p 2>/dev/null || true)
    [ -n "$_uptime" ] || _uptime=$(uptime 2>/dev/null | sed 's/^[[:space:]]*//' || true)
  fi

  # ----- systemd backup failure flag (reuse the check_backup signal) -----
  _backup_systemd_failed=0
  if command -v systemctl >/dev/null 2>&1; then
    [ "$(systemctl is-failed ausmt-backup.service 2>/dev/null || true)" = "failed" ] && _backup_systemd_failed=1
  fi

  _tmp=$(mktemp "$OPS_STATUS_FILE.tmp.XXXXXX" 2>/dev/null) || {
    printf '%s ops-status: cannot create tmp under %s -- not writing\n' "$(date -u +%H:%M:%SZ)" "$STATE_DIR" >&2
    return 0; }
  # 0644 so the gateway CONTAINER (uid 10002) can read it via the shared state dir (same rationale as
  # reconcile.sh's status writer — mktemp is 0600, the consumer is a different uid).
  chmod 0644 "$_tmp" 2>/dev/null || true

  AUSMT_OPS_NOW="$(now_utc)" \
  AUSMT_OPS_PERIOD_MIN="$TIMER_PERIOD_MIN" \
  AUSMT_OPS_PREV="$OPS_STATUS_FILE" \
  AUSMT_OPS_RECONCILE="${STATE_DIR}/reconcile-status.json" \
  AUSMT_OPS_BACKUPS_DIR="${AUSMT_BACKUP_DIR:-${DATA_DIR_ROOT:+$DATA_DIR_ROOT/backups}}" \
  AUSMT_OPS_BACKUP_MAX_H="$BACKUP_MAX_H" \
  AUSMT_OPS_BACKUP_SYSTEMD_FAILED="$_backup_systemd_failed" \
  AUSMT_OPS_ALERT_INSTALLED="$_installed" \
  AUSMT_OPS_CHECKS_OK="$_checks_ok" \
  AUSMT_OPS_DISK_PCT="$OPS_DISK_PCT" \
  AUSMT_OPS_DISK_MAX="$DISK_PCT_MAX" \
  AUSMT_OPS_PS_JSON="$OPS_PS_JSON" \
  AUSMT_OPS_UPTIME="$_uptime" \
  AUSMT_OPS_CLAMAV_DIR="${DATA_DIR_ROOT:+$DATA_DIR_ROOT/gateway/clamav}" \
  AUSMT_OPS_CODE_SHA="$_code_sha" AUSMT_OPS_CODE_ORIGIN="$_code_origin" \
  AUSMT_OPS_SL_SHA="$_sl_sha" AUSMT_OPS_SL_ORIGIN="$_sl_origin" \
  AUSMT_OPS_SITE_DATA="${SITE_DATA:-}" \
  AUSMT_OPS_PAUSE_ACTIVE="$OPS_PAUSE_ACTIVE" AUSMT_OPS_PAUSE_PAUSED_AT="$OPS_PAUSE_PAUSED_AT" \
  AUSMT_OPS_PAUSE_FIRST_SEEN="$OPS_PAUSE_FIRST_SEEN" AUSMT_OPS_PAUSE_CUMULATIVE_H="$OPS_PAUSE_CUMULATIVE_H" \
  AUSMT_OPS_PAUSE_PERSISTENT="$OPS_PAUSE_PERSISTENT" AUSMT_OPS_PAUSE_MAX_H="$PAUSE_MAX_H" \
  AUSMT_OPS_PIN_ACTIVE="$OPS_PIN_ACTIVE" AUSMT_OPS_PIN_BUILD="$OPS_PIN_BUILD" \
  AUSMT_OPS_PIN_FIRST_SEEN="$OPS_PIN_FIRST_SEEN" AUSMT_OPS_PIN_CUMULATIVE_H="$OPS_PIN_CUMULATIVE_H" \
  AUSMT_OPS_PIN_PERSISTENT="$OPS_PIN_PERSISTENT" AUSMT_OPS_PIN_MAX_H="$PIN_MAX_H" \
  AUSMT_OPS_STATE_DIR="${STATE_DIR:-}" \
  AUSMT_OPS_SUNRECLAIM_MB="$OPS_SUNRECLAIM_MB" AUSMT_OPS_SUNRECLAIM_MAX_MB="$SUNRECLAIM_MAX_MB" \
  AUSMT_OPS_ACPI_COUNT="$OPS_ACPI_COUNT" AUSMT_OPS_ACPI_PER_MIN="$OPS_ACPI_PER_MIN" \
  AUSMT_OPS_ACPI_MAX_PER_MIN="$SCI_PER_MIN_MAX" \
  "$PY" - > "$_tmp" <<'PYEOF'
import datetime, glob, json, os

def _b(name):
    return os.environ.get(name, "") == "1"

def _s(name):
    v = os.environ.get(name, "")
    return v if v else None

def _load(path):
    if not path or not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None

def _prefix_eq(a, b):
    # Both are `git rev-parse --short` outputs; tolerate a length mismatch either direction.
    if not a or not b:
        return None                      # cannot judge without both sides
    return a.startswith(b) or b.startswith(a)

now = os.environ["AUSMT_OPS_NOW"]
prev = _load(os.environ.get("AUSMT_OPS_PREV"))

# ---- reconcile + sync_failed streak (carried forward from the previous ops-status.json) ----
rec = _load(os.environ.get("AUSMT_OPS_RECONCILE")) or {}
action = rec.get("action")
last_run = rec.get("last_run")
sync_failed = (action == "sync_failed")
prev_rec = (prev or {}).get("reconcile") or {}
if sync_failed:
    if prev_rec.get("sync_failed"):
        streak = int(prev_rec.get("sync_failed_streak") or 0) + 1
        since = prev_rec.get("sync_failed_since") or last_run
    else:
        streak = 1
        since = last_run
else:
    streak, since = 0, None
reconcile = {"action": action, "last_run": last_run, "sync_failed": sync_failed,
             "sync_failed_streak": streak, "sync_failed_since": since,
             "build_id": rec.get("build_id"), "built": rec.get("built"), "head": rec.get("head")}

# ---- backups ----
backups_dir = os.environ.get("AUSMT_OPS_BACKUPS_DIR") or ""
snaps = []
if backups_dir and os.path.isdir(backups_dir):
    for name in sorted(os.listdir(backups_dir), reverse=True):
        d = os.path.join(backups_dir, name)
        if os.path.isdir(d) and name[:1].isdigit() and name.endswith("Z"):
            snaps.append((name, d))
_now_ts = datetime.datetime.now().timestamp()
def _age_h(path):
    try:
        return round((_now_ts - os.path.getmtime(path)) / 3600.0, 1)
    except OSError:
        return None
newest = snaps[0] if snaps else None
# The snapshot table: newest-first {name, age_hours}, capped (retention is ~14 on the box).
snap_list = [{"name": name, "age_hours": _age_h(d)} for name, d in snaps[:30]]
drill = _load(os.path.join(backups_dir, "latest-drill.json")) if backups_dir else None
backups = {"newest": newest[0] if newest else None,
           "age_hours": _age_h(newest[1]) if newest else None, "count": len(snaps),
           "snapshots": snap_list,
           "max_hours": int(os.environ.get("AUSMT_OPS_BACKUP_MAX_H") or 26),
           "systemd_failed": _b("AUSMT_OPS_BACKUP_SYSTEMD_FAILED"),
           "drill": drill}   # {"verdict":..,"at":..} if restore-drill writes one, else null

# ---- alerts (dead-man ping): installed + this run's self-check verdict ----
alerts = {"installed": _b("AUSMT_OPS_ALERT_INSTALLED"), "checks_ok": _b("AUSMT_OPS_CHECKS_OK")}

# ---- box: uptime / disk / services / clamav signature age ----
services = []
raw = os.environ.get("AUSMT_OPS_PS_JSON", "").strip()
records = []
if raw.startswith("["):
    try:
        records = json.loads(raw)
    except Exception:
        records = []
else:
    for line in raw.splitlines():
        line = line.strip()
        if line:
            try:
                records.append(json.loads(line))
            except Exception:
                pass
for r in records:
    if isinstance(r, dict):
        nm = r.get("Service") or r.get("Name")
        if nm:
            services.append({"name": nm, "state": (r.get("State") or "").lower(),
                             "health": (r.get("Health") or "").lower()})
services.sort(key=lambda s: s["name"])

clamav_age_days = None
cd = os.environ.get("AUSMT_OPS_CLAMAV_DIR") or ""
if cd and os.path.isdir(cd):
    newest_sig = None
    for pat in ("*.cvd", "*.cld"):
        for f in glob.glob(os.path.join(cd, pat)):
            try:
                m = os.path.getmtime(f)
            except OSError:
                continue
            if newest_sig is None or m > newest_sig:
                newest_sig = m
    if newest_sig is not None:
        clamav_age_days = round((datetime.datetime.now().timestamp() - newest_sig) / 86400.0, 1)

disk_pct = os.environ.get("AUSMT_OPS_DISK_PCT") or ""
box = {"uptime": _s("AUSMT_OPS_UPTIME"),
       "disk_pct": int(disk_pct) if disk_pct.isdigit() else None,
       "disk_max_pct": int(os.environ.get("AUSMT_OPS_DISK_MAX") or 85),
       "services": services, "clamav_sig_age_days": clamav_age_days}

# ---- freshness: BOTH repos, local short HEAD vs last-fetched tracking ref ----
def _fresh(sha_env, origin_env):
    sha = _s(sha_env); origin = _s(origin_env)
    eq = _prefix_eq(sha, origin)
    return {"sha": sha, "origin": origin,
            "behind": (eq is False), "comparable": (eq is not None)}
freshness = {"code": _fresh("AUSMT_OPS_CODE_SHA", "AUSMT_OPS_CODE_ORIGIN"),
             "surveys_live": _fresh("AUSMT_OPS_SL_SHA", "AUSMT_OPS_SL_ORIGIN")}

# ---- retained-build inventory + the cache forensics (build_provenance.json `cache`) ----
site_data = os.environ.get("AUSMT_OPS_SITE_DATA") or ""
builds = []
serving_dir = None
if site_data:
    cur = os.path.join(site_data, "current")
    try:
        serving_dir = os.path.basename(os.readlink(cur).rstrip("/")) if os.path.islink(cur) else \
            os.path.basename(os.path.realpath(cur).rstrip("/"))
    except OSError:
        serving_dir = None
    builds_root = os.path.join(site_data, "builds")
    if os.path.isdir(builds_root):
        for name in sorted(os.listdir(builds_root), reverse=True)[:10]:
            bdir = os.path.join(builds_root, name)
            if not os.path.isdir(bdir):
                continue
            bj = _load(os.path.join(bdir, "build.json")) or {}
            rep = _load(os.path.join(bdir, "build_report.json")) or {}
            prov = _load(os.path.join(bdir, "build_provenance.json")) or {}
            cache = prov.get("cache") if isinstance(prov.get("cache"), dict) else {}
            stations = None
            surveys = rep.get("surveys") if isinstance(rep.get("surveys"), dict) else None
            if surveys is not None:
                try:
                    stations = sum(int(s.get("stations_built") or 0) for s in surveys.values())
                except Exception:
                    stations = None
            _peak = rep.get("peak_rss_mib")
            builds.append({
                "dir": name,
                "build_id": bj.get("build_id"),
                "engine_commit": bj.get("engine_commit"),
                "source_commit": bj.get("source_commit"),
                "stations": stations,
                # the build's own memory high-water mark (build_report.json peak_rss_mib, MiB); null
                # for a pre-fix report. Lifted so the ops floor can show the trend build over build.
                "peak_rss_mib": _peak if isinstance(_peak, (int, float)) else None,
                "serving": (name == serving_dir),
                # Cache forensics live in build_provenance.json's top-level `cache` block - 
                # NOT in build.json/build_report.json (verified against build_portal.py). Render what
                # exists; absent keys (a non-incremental build) stay null.
                "cache": {"enabled": cache.get("enabled"), "mode": cache.get("mode"),
                          "salt_fp": cache.get("salt_fp"),
                          "write_errors": cache.get("write_errors"),
                          "read_errors": cache.get("read_errors"),
                          "hits": cache.get("hits"), "misses": cache.get("misses"),
                          "degenerate": cache.get("degenerate"), "reason": cache.get("reason")},
            })

# ---- log tail: newest build log (site-data/logs/*.build.log), last 60 lines ----
logs = {"build": None, "build_file": None}
if site_data:
    logdir = os.path.join(site_data, "logs")
    cands = sorted(glob.glob(os.path.join(logdir, "*.build.log")), reverse=True)
    if cands:
        try:
            with open(cands[0], encoding="utf-8", errors="replace") as fh:
                logs["build"] = "\n".join(fh.read().splitlines()[-60:])
            logs["build_file"] = os.path.basename(cands[0])
        except OSError:
            pass

# ---- pause state: active + the continuous-span persistence verdict ----
def _f(name):
    v = os.environ.get(name, "")
    return v if v else None
pause = {"active": os.environ.get("AUSMT_OPS_PAUSE_ACTIVE", "") == "1",
         "paused_at": _f("AUSMT_OPS_PAUSE_PAUSED_AT"),
         "first_seen": _f("AUSMT_OPS_PAUSE_FIRST_SEEN"),
         "cumulative_hours": (float(os.environ["AUSMT_OPS_PAUSE_CUMULATIVE_H"])
                              if os.environ.get("AUSMT_OPS_PAUSE_CUMULATIVE_H", "").replace(".", "", 1).isdigit()
                              else None),
         "persistent": os.environ.get("AUSMT_OPS_PAUSE_PERSISTENT", "") == "1",
         "max_hours": int(os.environ.get("AUSMT_OPS_PAUSE_MAX_H") or 24)}
# The rollback-pin persistent-freeze fact, parallel to pause.
pin = {"active": os.environ.get("AUSMT_OPS_PIN_ACTIVE", "") == "1",
       "pinned_build": _f("AUSMT_OPS_PIN_BUILD"),
       "first_seen": _f("AUSMT_OPS_PIN_FIRST_SEEN"),
       "cumulative_hours": (float(os.environ["AUSMT_OPS_PIN_CUMULATIVE_H"])
                            if os.environ.get("AUSMT_OPS_PIN_CUMULATIVE_H", "").replace(".", "", 1).isdigit()
                            else None),
       "persistent": os.environ.get("AUSMT_OPS_PIN_PERSISTENT", "") == "1",
       "max_hours": int(os.environ.get("AUSMT_OPS_PIN_MAX_H") or 24)}

# ---- pending privileged intents + the actions audit tail. Read-only
#      surfacing so the serve screen shows what is queued/in-flight and the recent action outcomes;
#      the gateway has no other view of the host actions agent's work. ----
state_dir = os.environ.get("AUSMT_OPS_STATE_DIR") or ""
intents = []
_KNOWN = ("update.request", "backup.request", "rollback.request", "restore.request")
if state_dir and os.path.isdir(state_dir):
    for _n in _KNOWN:
        if os.path.isfile(os.path.join(state_dir, _n)):
            intents.append(_n[:-len(".request")])   # "update"/"backup"/"rollback"/"restore"
audit_tail = []
if state_dir:
    _al = os.path.join(state_dir, "actions-audit.log")
    if os.path.isfile(_al):
        try:
            with open(_al, encoding="utf-8", errors="replace") as fh:
                audit_tail = [ln.rstrip("\n") for ln in fh.read().splitlines()][-40:]
        except OSError:
            pass
actions = {"pending": intents, "audit_tail": audit_tail}

# ---- kernel-side resources: unreclaimable slab and the firmware SCI rate. Both are readings no
#      user-space measure carries, and null means the host does not expose them (no procfs, or a
#      first pass with no earlier sample to take a rate against) rather than zero. ----
def _num(name):
    v = os.environ.get(name, "")
    return int(v) if v.isdigit() else None

kernel = {"sunreclaim_mb": _num("AUSMT_OPS_SUNRECLAIM_MB"),
          "sunreclaim_max_mb": int(os.environ.get("AUSMT_OPS_SUNRECLAIM_MAX_MB") or 2048),
          "acpi_interrupts": _num("AUSMT_OPS_ACPI_COUNT"),
          "acpi_per_min": _num("AUSMT_OPS_ACPI_PER_MIN"),
          "acpi_max_per_min": int(os.environ.get("AUSMT_OPS_ACPI_MAX_PER_MIN") or 600)}

doc = {"generated_at": now, "timer_period_min": int(os.environ.get("AUSMT_OPS_PERIOD_MIN") or 15),
       "reconcile": reconcile, "backups": backups, "alerts": alerts, "box": box,
       "freshness": freshness, "builds": builds, "logs": logs,
       "pause": pause, "pin": pin, "actions": actions, "kernel": kernel}
print(json.dumps(doc, indent=1))
PYEOF

  if [ -s "$_tmp" ]; then
    mv -f "$_tmp" "$OPS_STATUS_FILE" 2>/dev/null || { rm -f "$_tmp" 2>/dev/null || true; \
      printf '%s ops-status: mv into place failed\n' "$(date -u +%H:%M:%SZ)" >&2; }
  else
    rm -f "$_tmp" 2>/dev/null || true
    printf '%s ops-status: writer produced no output -- ops-status.json left unchanged\n' "$(date -u +%H:%M:%SZ)" >&2
  fi
}

# Send the fail ping with every failure line as the body, and write the same lines to the journal.
report_failures() {
  # Strip the leading blank line add_failure introduces.
  SUMMARY="$(printf '%s' "$FAILURES" | sed '/^$/d')"
  [ -n "$SUMMARY" ] || SUMMARY="$FAILURES"
  log "checks FAILED${AT_FAULT:+ (the alert itself could not judge: $AT_FAULT)} -- sending fail ping:"
  printf '%s\n' "$SUMMARY" >&2
  # shellcheck disable=SC2086 -- CURL_CMD may be a multi-word override (e.g. a test shim).
  $CURL_CMD -fsS -m 10 --retry 3 --data-raw "$SUMMARY" "$ALERT_URL/fail" >/dev/null || \
    printf 'alert: fail ping to %s/fail could not be delivered (curl error) -- the monitor'"'"'s absent-ping timeout is the backstop.\n' "$ALERT_URL" >&2
}

# A check can end the whole script (an unset variable, a shell arithmetic error). Name it on the way out.
on_exit() {
  exit_rc=$?
  trap - EXIT
  [ -n "$CHECK" ] || exit "$exit_rc"
  finish_check
  if [ -n "$ALERT_URL" ]; then report_failures; else printf '%s\n' "$FAILURES" >&2; fi
  exit 1
}
trap on_exit EXIT

# --------------------------------------------------------------------------------------------------
# Run every check (each appends to FAILURES; none of them exit — we want ALL failures in one alert).
# These run REGARDLESS of whether alerting is configured: their facts feed BOTH the ping (below) and
# the ops-status.json write (the curator ops floor is independent of the external dead-man monitor).
# --------------------------------------------------------------------------------------------------
run_check services check_services
run_check disk check_disk
run_check kernel-memory check_kernel_memory
run_check acpi check_acpi_storm
run_check reconcile check_reconcile
run_check survey-sync check_survey_sync
run_check backup check_backup
run_check usage-stats check_usage_stats
run_check log-pull check_log_pull
run_check pause check_pause
run_check pin check_pin
finish_check

# --------------------------------------------------------------------------------------------------
# Write the ops-status.json for the curator ops floor on EVERY pass, BEFORE the ping and
# BEFORE the not-configured short-circuit, so the floor reflects box state even on a box whose
# external monitor is not yet wired. Best-effort: it never changes the pass's exit code.
#   arg1 = checks_ok (1 when every check reported OK), arg2 = alert_installed (1 when a URL is set).
# --------------------------------------------------------------------------------------------------
if [ -z "$FAILURES" ]; then _checks_ok=1; else _checks_ok=0; fi
if [ -n "$ALERT_URL" ]; then _alert_installed=1; else _alert_installed=0; fi
write_ops_status "$_checks_ok" "$_alert_installed"

# --------------------------------------------------------------------------------------------------
# Not-configured short-circuit: if AUSMT_ALERT_URL is unset/empty, print ONE loud note and exit 0,
# or 1 with the failure lines in the journal when the alert itself could not judge a check.
# NEVER fake a ping, NEVER break the timer. This lets the units be installed before the operator has
# created the external check (the runbook order), without the timer flapping. (The ops-status.json
# write above already ran, so the curator floor is populated on an unconfigured box too.)
# --------------------------------------------------------------------------------------------------
if [ -z "$ALERT_URL" ]; then
  printf '%s alert: ALERTING NOT CONFIGURED -- AUSMT_ALERT_URL is unset/empty in the environment.\n' "$(date -u +%H:%M:%SZ)" >&2
  printf 'alert: create the external check + paste its ping URL into deploy/.env as AUSMT_ALERT_URL. See deploy/README.md "Alerting". No ping sent.\n' >&2
  [ -z "$AT_FAULT" ] || { log "checks FAILED (the alert itself could not judge: $AT_FAULT)"; printf '%s\n' "$FAILURES" >&2; exit 1; }
  exit 0
fi

if [ -z "$FAILURES" ]; then
  # ALL OK — send the success beat. -f fails on HTTP >= 400, -sS is quiet but shows errors, -m 10 caps
  # the whole request, --retry 3 rides out a transient blip. A failed success-ping is itself a fault
  # (the box could not reach the monitor) — exit nonzero so the journal shows it, but the monitor's
  # own absent-ping timeout is the ultimate backstop.
  log "all checks OK — sending success ping"
  # shellcheck disable=SC2086 -- CURL_CMD may be a multi-word override (e.g. a test shim `sh shim.sh`).
  if $CURL_CMD -fsS -m 10 --retry 3 "$ALERT_URL" >/dev/null; then
    exit 0
  else
    printf 'alert: success ping to the monitor FAILED (curl error) -- the box could not reach %s. The monitor'"'"'s absent-ping timeout will catch this.\n' "$ALERT_URL" >&2
    exit 1
  fi
fi

# ONE OR MORE FAILURES — send the fail ping with the summary as the body, and exit nonzero so the
# failure is visible in `journalctl -u ausmt-alert.service` too.
report_failures
exit 1
