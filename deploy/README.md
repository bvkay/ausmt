# AusMT deployment runbook

Run the AusMT portal (and, optionally, the submission gateway) with Docker Compose on **any**
Linux, macOS, or WSL box with Docker. The portal is a Caddy-served static site fed by an on-demand
engine job container; the optional gateway adds an upload → scan → validate → curate → publish
pipeline. Images are pulled from GHCR; the `rebuild-data` pipeline (build → verify → atomic swap)
lives in `deploy/Makefile`.

> **One checkout, one location.** Everything below refers to your single checkout of this repo as
> **`$AUSMT_CODE_DIR`** — its location is your choice (`~/ausmt-code`, `/srv/ausmt/code`, wherever).
> Pick one, set it in `deploy/.env`, and use it everywhere. Running compose/`make` from a *second*,
> stale checkout is the single most confusing failure mode (you edit one tree and deploy another).
> To confirm which checkout is live at any time:
> ```sh
> git -C "$AUSMT_CODE_DIR" log -1        # the commit this deploy is actually running
> ```
> `make preflight` reports this for you.

---

## 1. Any-PC quickstart (no Tailscale, no special hardware)

This brings the **portal** up on `http://127.0.0.1:8443` on a fresh machine. The gateway and the
Tailscale exposure are separate, optional steps (sections 3 and "Expose to your tailnet").

```sh
# 0. Prereqs: Docker Engine + Docker Compose v2  (`docker compose version` works).

# 1. Clone both repos. AUSMT_CODE_DIR is wherever YOU put this repo — remember the path.
git clone <ausmt-url>          ~/ausmt-code            # this repo (engine/ gateway/ deploy/)
git clone <ausmt-surveys-url>  /srv/ausmt/surveys-live # the survey data the engine reads
export AUSMT_CODE_DIR=~/ausmt-code
cd "$AUSMT_CODE_DIR/deploy"

# 2. Configure: copy the template and set the two always-required vars.
cp .env.example .env
#   edit .env:  AUSMT_DATA_DIR=/srv/ausmt   OWNER=<the GHCR namespace the images were pushed under>

# 3. Preflight: read-only check that everything is in place (see "First-run checklist" for the
#    one-time host setup it will tell you to do — dirs, ownership, etc.).
make preflight

# 4. Pull images. NOTE the profiles: a bare `docker compose pull` misses the engine + gateway
#    images. Pull EVERYTHING:
docker compose --profile jobs --profile gateway pull
#    (on compose v2.24+ the shorthand `docker compose --profile "*" pull` does the same.)

# 5. First data build — the portal serves site-data/current, which does not exist until one build
#    has run. `make` reads AUSMT_DATA_DIR from the shell:
export AUSMT_DATA_DIR=/srv/ausmt
make rebuild-data

# 6. Start the always-on portal and smoke-test.
docker compose -f compose.yaml up -d
make smoke
```

Open **http://127.0.0.1:8443** — the AusMT map. That's the whole portal deploy. Everything past
here (gateway, curator, Tailscale) is optional.

### First-run checklist (one-time host setup)

`make preflight` will flag each of these with the exact fix command; here they are in one place.
The **ownership split is by WHO WRITES each subtree** — this is real, not ceremony (the first live
deploy hit `PermissionError: /out/builds` until it was set):

```sh
# --- site-data: the ONLY container-written portal tree, owned by the engine user (uid 10001) ---
sudo mkdir -p "$AUSMT_DATA_DIR/site-data"
sudo chown -R 10001:10001 "$AUSMT_DATA_DIR/site-data"

# --- surveys-live: clone as YOURSELF, leave ownership alone (chowning it to 10001 breaks git pull;
#     it is mounted read-only into containers, and git's world-readable perms are all they need) ---
git clone <ausmt-surveys-url> "$AUSMT_DATA_DIR/surveys-live"

# --- .env: the two required vars (portal). Add the gateway block only if you run the gateway. ---
cp "$AUSMT_CODE_DIR/deploy/.env.example" "$AUSMT_CODE_DIR/deploy/.env"
#   set AUSMT_DATA_DIR and OWNER (see .env.example for every variable, grouped + commented)
```

**Gateway-only** one-time setup (skip unless you run the gateway — section 3):

```sh
# --- gateway tree: a NEW uid 10002, deliberately distinct from the engine's 10001 (a compromised
#     gateway must not touch published site-data even via a uid collision) ---
sudo mkdir -p "$AUSMT_DATA_DIR/gateway/incoming" "$AUSMT_DATA_DIR/gateway/quarantine" \
              "$AUSMT_DATA_DIR/gateway/jobs" "$AUSMT_DATA_DIR/gateway/state"
sudo chown -R 10002:10002 "$AUSMT_DATA_DIR/gateway"
# (gateway/clamav/ — the AV signature volume — is created by compose on first start; leave it
#  root-owned. Only the four dirs above are written by the 10002 services.)

# --- submit key (>= 16 chars) + curator keys, into deploy/.env ---
python3 -c "import secrets; print('AUSMT_SUBMIT_KEY=' + secrets.token_urlsafe(32))"
python3 -c "import secrets; print('curator1:' + secrets.token_urlsafe(32))"   # a curator name:key pair

# --- git-creds dir for the curator publish push (a deploy-key ssh dir, or a git credential file) ---
mkdir -p "$AUSMT_DATA_DIR/git-creds"   # populate with a deploy key / credential file, then:
#   set AUSMT_GIT_CREDS_DIR=$AUSMT_DATA_DIR/git-creds in deploy/.env
```

Then re-run `make preflight PROFILE=gateway` until it is all PASS (WARNs are advisory).

---

## 2. Data operations

### Self-hosted basemap (pmtiles)

The portal's map background can serve from the box itself instead of a hosted tile vendor: two
PMTiles files under `$AUSMT_DATA_DIR/basemap/` (`world.pmtiles`, the whole globe at low zoom;
`region.pmtiles`, Australia and surrounds at full detail), range-read in the browser by the
vendored protomaps-leaflet renderer. No tile server, no third party, no per-request egress of
visitor IPs; the files ride the reader's cache policy (daily `max-age`) and the `/basemap/*`
handle on both listeners.

Produce or refresh the files on the box (they extract server-side from the Protomaps daily
OpenStreetMap build; the CLI is version- and sha256-pinned by the script; expect roughly 100 MB
for the world file and 1-3 GB for the region):

```sh
AUSMT_DATA_DIR=/srv/ausmt sh scripts/fetch-basemap.sh
```

Then flip `basemap.provider` to `pmtiles` in `portal/portal.config.yaml`, regenerate `config.js`
(`python3 tools/gen_config.py` in `portal/`), and ship that as a normal portal change. Until the
flip, `carto` remains the served provider and the absent files are a non-event (the doctor's
`basemap` leg skips on carto and demands a 206 Range answer on pmtiles). **Rollback is flipping
the provider back** — the carto path stays in the portal for exactly that reason. Refresh cadence:
yearly is generous for a backdrop; the served filenames stay stable so a refresh is just re-running
the script.

### Rebuild the served data

```sh
export AUSMT_DATA_DIR=/srv/ausmt   # make reads this from the shell, not from .env
make rebuild-data
```

`rebuild-data` runs the C12 pipeline **entirely in-container as uid 10001**: build into a fresh
`builds/<timestamp>/` → `verify.py --data-dir` gate → atomic `current` swap (temp-symlink + `mv -T`,
a true rename so readers never see a missing/half `current`) → prune to the 5 newest builds. A
failed build or verify leaves `current` untouched and exits non-zero with the failed dir's path.
**Never hand-`ln` the `current` symlink from the host** — `site-data` belongs to the container user,
so a host-side swap gets `Permission denied` (exactly what the first real deploy hit after build +
verify had already passed).

`rebuild-data` takes the reconcile lock (`flock -n` on `$AUSMT_RECONCILE_LOCK`, default
`$AUSMT_DATA_DIR/reconcile.lock`, the file `reconcile.sh` locks) for the whole build, so a rebuild run
by hand and a reconcile tick never build at once. When the lock is held, by a reconcile pass or
another `rebuild-data`, it refuses at once with `rebuild-data: REFUSED` and the lock's path, and
starts nothing: wait for the other build to finish (`reconcile-status.json` shows a pass) and run it
again. A reconcile pass already holds the lock and tells the target so with
`AUSMT_RECONCILE_LOCK_HELD=1`; never set that in `.env`, or a manual rebuild skips the lock. Without
`flock(1)` the target builds unlocked with a warning, as `reconcile.sh` does.

`build-runner` runs under a **cgroup memory ceiling** (`mem_limit`, default `8g` of the box's
15 GB) and a process ceiling (`pids_limit: 512`). The engine fans MTH5 writes out to
`AUSMT_BUILD_WORKERS` worker processes, so the container's real footprint is roughly the worker
count times what any single process reports; the cap means a build that runs away is killed inside
its own cgroup while the portal, the gateway and clamd keep serving. Tune the ceiling with
`AUSMT_BUILD_MEM_LIMIT` in `deploy/.env` (any docker memory string; lower it on a smaller box).
A build killed at the cap exits non-zero with `current` untouched, exactly like any other failed
build; `build_report.json` records the peak the build reached (`peak_rss_mib` for the parent,
`peak_rss_child_max_mib` for the largest worker, and the `workers` count), so the trend is readable
build over build before a cap is ever hit.

The verify gate FAILS on a build that lost a station, and it reads both of `build_report.json`'s
ledgers for it: `source_parse_failures`, the files the reader refused outright, and
`stations_dropped`, every station the build did not publish whatever refused it (a convention gate, a
missing coordinate or period, an MTH5 read failure, or the reader). Each has its own reviewed in-repo
allow file, one `<survey slug>/<source file name>` per line with the reason above it, and the rules
are the same for both: a missing file allows nothing, a build whose surveys carry no such list
predates the field and FAILS, and `--allow-parse-failures` / `--allow-stations-dropped` point the
gates at another file. `engine/scripts/parse-failures-allowed.txt` is EMPTY, and
`engine/scripts/stations-dropped-allowed.txt` names the stations the sign-convention gate refuses,
whose fix belongs to the custodian's export. Adding a line to either is a curatorial decision that
gives up on a station; it is reviewed like any other change and is never a way past a red gate.

### Time-series hand-off routes: the table goes out BEFORE the data

`/go/ts/<survey>/<station>/<level>` 302s a reader to the file's one NCI THREDDS URL. The resolution is
`deploy/frontdoor/ts-routes.map`, generated from the per-survey verified-resource registers and
COMMITTED, and it lives on the **VPS** while the data lives on the **box**. Its membership is the
suppression: a route the table does not name produces no `Location` at all. So the publish order is
fixed - **table first, data second** - because a station that stops being open has to lose its route
before its record stops naming it, never after.

```sh
python deploy/scripts/gen_ts_routes.py --check   # in the repo, from the ausmt-surveys registers
# then: git pull + ./install-frontdoor.sh + ./doctor.sh on the VPS   (frontdoor/RUNBOOK.md step 6.3)
#       (after the Nectar cutover: the serve step of "Update to a new image tag" on ausmt-serve)
# then: make rebuild-data here          (its recipe passes --ts-index; without it the box would
#                                        publish no ts_access.json while the table kept resolving)
make doctor                                       # the ts-parity leg: table and served data agree
```

`make doctor`'s `ts-parity` leg is the drift alarm for the split: it compares the committed table with
the SERVED `/data/ts_access.json` and FAILs in either direction - a route the data does not publish, or
a published route that would 404.

### Sync the surveys checkout

```sh
make sync-surveys      # git pull --ff-only on $AUSMT_DATA_DIR/surveys-live
```

Fast-forward-only: it refuses (non-zero) rather than merging/rebasing if the local checkout has
diverged. Do this before `rebuild-data` when the surveys repo has moved.

### C18 incremental build cache

`rebuild-data` builds with `--incremental --cache-dir /out/cache --cache-mode rw` (the ONE place the
cache is on). A metadata-only edit reuses cached per-station products for every UNCHANGED station, so
only touched stations re-parse — a full ~8-min (national-scale ~30-min) rebuild drops to seconds for
a small change. Operator-relevant facts:

- **Content never changes, only speed.** Every cache entry embeds a sha256 verified on read (a
  corrupt/tampered entry is deleted, counted in `build_provenance.json`, recomputed from source). A
  stale entry cannot exist by construction (the key is the source EDI content sha + salts).
  `verify.py` still runs full and byte-re-hashes the served tree before the swap. A CI test pins the
  warm build byte-identical to the build that populated its cache. The parse and XML products are
  byte-identical to a fresh build. An MTH5 file is equal in content to a fresh write but not in
  bytes (HDF5 records a write clock), so its manifest SHA-256 holds across warm builds and moves
  after the cache is lost or a `--cache-mode refresh` build rewrites it.
- **Location.** `${AUSMT_DATA_DIR}/site-data/cache/` — a **sibling** of `builds/`, owned by uid
  10001. It survives the `builds/` prune and the `current` swap, and is **safe to lose entirely**
  (one slow rebuild rebuilds it). Do NOT move it under `builds/` or `surveys-live/`.
- **One cold rebuild after an engine update that changes product code (expected).** The cache salt
  is a content digest of the engine's product-producing code (`engine/extract`, `engine/ausmt_science`,
  `engine/schema`, `contract/columns.json`), not the git commit, plus the installed mt_metadata/mth5
  library stack (versions, and the fork pins' git commits). After you `pull` a NEW engine image
  whose product code or library pins changed, the FIRST `rebuild-data` runs full (cache miss on
  every station) and repopulates the cache; the next rebuild is fast again. An image built from a commit that touched only
  deploy scripts, docs or tests keys identically and stays warm. This is correct, not a fault. The
  engine commit still matters as an identity gate: a degenerate salt (unknown engine commit, a dirty
  checkout, or no digestable engine tree) disables the cache for that build: the log prints
  `note: C18 cache DISABLED …` and `build_provenance.json` records `cache.enabled:false` + the reason.
- **Force a full re-verified rebuild** that still repopulates the cache: run the engine with
  `--cache-mode refresh` (e.g. after an engine upgrade you want re-verified from scratch). Size is
  capped by `AUSMT_CACHE_MAX_MB` (default 16384), pruned oldest-first per successful build. The cache
  holds the MTH5 files too, hardlinked into each build, so a warm rebuild writes no MTH5 at all. A
  build whose prune evicted entries prints `C18 cache WARN: the size cap ... evicted N entries`; if it
  says any were used by that build, raise the cap, or every rebuild re-writes what was evicted.

### Update to a new image tag

```sh
# bump TAG in deploy/.env first if you pin to a release rather than "latest", then:
docker compose --profile jobs --profile gateway pull    # refresh ALL images (see troubleshooting)
docker compose -f compose.yaml up -d                    # recreate only what changed
make sync-surveys && make rebuild-data                  # if surveys moved / to serve the new engine
```

**After the Nectar cutover the pass starts on ausmt-serve.** The public edge and the portal image
the public sees then run on ausmt-serve, so the front-door step becomes the serve step, and it still
runs BEFORE the box pass: a route the table withdraws leaves the public edge before the data that
stops naming it is published (the time-series rule above). The serve step pulls the portal and
caddy images itself; `make up` alone would pull only a missing image. The one exception is a
release whose portal reads a field, or names a file, that the published data does not yet carry (a
file the build writes, such as the home card that the static portal pages name as their preview
image): its release note says so, and for that release the box pass runs first and the serve step
after the publish has landed, because an edge that withdraws a route early is harmless and a page
that asks for data that is not there yet is not. The rule is stated under "Deploy order" in
`docs/docs/developer/discoverability.md`.

```sh
# 1. on ausmt-serve: fast-forward, pull both images, restart the portal, reload the front door
sudo sh /srv/ausmt/code/deploy/nectar/provision-serve.sh && sudo ausmt-doctor-serve
# 2. on the box: the usual pass
cd "$AUSMT_CODE_DIR" && git pull --ff-only && cd deploy && export AUSMT_DATA_DIR=/srv/ausmt \
  && docker compose --profile jobs --profile gateway pull && docker compose -f compose.yaml up -d \
  && docker compose -f compose.yaml --profile gateway up -d && make sync-surveys && make rebuild-data \
  && make doctor && make doctor PROFILE=gateway
# 3. optional, on the box: send the new build now rather than at the next reconcile pass
make publish
```

For a release whose portal reads a field, or names a file, that the published data does not yet
carry, the same commands run in this order, with a check that the public name answers for the file
(here the home card) before the serve step:

```sh
# 1. on the box: the usual pass
cd "$AUSMT_CODE_DIR" && git pull --ff-only && cd deploy && export AUSMT_DATA_DIR=/srv/ausmt \
  && docker compose --profile jobs --profile gateway pull && docker compose -f compose.yaml up -d \
  && docker compose -f compose.yaml --profile gateway up -d && make sync-surveys && make rebuild-data \
  && make doctor && make doctor PROFILE=gateway
# 2. required, on the box: send the new build, because the serve step waits for it
make publish
# 3. from anywhere: the named file answers 200 on the public name; go no further until it does
curl -sS -o /dev/null -w '%{http_code}\n' -A ausmt-ops/1-manual https://ausmt.auscope.org.au/data/pages/og/home.png
# 4. on ausmt-serve: fast-forward, pull both images, restart the portal, reload the front door
sudo sh /srv/ausmt/code/deploy/nectar/provision-serve.sh && sudo ausmt-doctor-serve
```

The serve doctor prints the running portal image's RepoDigest; the box's is
`docker image inspect --format '{{index .RepoDigests 0}}' ghcr.io/<OWNER>/ausmt-portal:<TAG>`, and
the two match after a pass.

---

## 3. Gateway + curator (optional)

The submission gateway (contracts C10/C11) is an **optional profile** — the portal does not depend
on it. It adds upload → virus-scan → validate → preview → curator-review → commit+push, reachable
same-origin under `/gateway/*` (Caddy reverse-proxies it; no CSP/CORS change). Four services run
under the `gateway` profile: `gateway` (FastAPI), `clamd` (AV), `gw-runner` (the engine image
re-tasked as a no-network job runner), and the AV DB volume.

### Start / stop

```sh
docker compose -f compose.yaml --profile gateway up -d
```

A bare `docker compose up -d` (the portal) never starts these. `clamd` downloads its signature DB on
first start (give it a minute; until ready, uploads correctly hold at `RECEIVED`). Operator debug:
`curl 127.0.0.1:8444/gateway/healthz` (loopback); real traffic goes through Caddy at `/gateway/*`.

### The C13 upload button

When a gateway is running, the **Add Survey** page (`add-survey.html`) auto-detects it (a one-shot
same-origin `/gateway/healthz` probe) and shows a **Submit to AusMT** button that uploads the
validated package straight to `/gateway/submit` — no GitHub account needed. If the button is absent,
the gateway is not up/reachable (see troubleshooting). On a static-only deploy (no gateway) the page
hides it and the manual pull-request path stays the documented route. Testers authenticate with the
operator-issued `AUSMT_SUBMIT_KEY`, distributed **out-of-band, operator-to-tester** (it rides only
as the `X-AusMT-Submit-Key` header, never in the package or URL).

### Keys (submit + curator)

```sh
# submit key (>= 16 chars) — the BOOTSTRAP + CI upload key. Testers send it as X-AusMT-Submit-Key.
# The app REFUSES TO START if it is unset or < 16 chars (fail closed). Put it in deploy/.env as
# AUSMT_SUBMIT_KEY:
python3 -c "import secrets; print(secrets.token_urlsafe(32))"

# curator keys — comma-separated name:key pairs, each key >= 16 chars, into AUSMT_CURATOR_KEYS.
# Each authenticates a NAMED curator so every action is attributable. Until set, /gateway/curator/*
# returns 503 (the submit half works regardless).
python3 -c "import secrets; print('curator1:' + secrets.token_urlsafe(32))"
```

Both are real secrets — keep them out of git, never logged. A curator signs in once at
`/gateway/curator/` (POST their key); the server sets a `Secure; HttpOnly; SameSite=Strict` session
cookie (12 h). **Run the gateway single-worker** (the image's `python -m gateway` entrypoint already
does — do NOT add `--workers N`): the publish lock and crash reconciliation are in-process.

**Uploader keys are curator-managed in the UI.** Beyond the single bootstrap `AUSMT_SUBMIT_KEY`,
curators issue and revoke per-uploader submit keys from **Uploader keys** on the curator queue
(`/gateway/curator/uploaders`) — no shell needed, so this is the whole cockpit at a facility home
where the curator has no backend access. Each issued key (`ausmt_up_…`) is shown to the curator
**once** at creation and stored only as a sha256 hash; a lost key is revoked and re-created, never
retrieved. A submit is authorised by EITHER the env `AUSMT_SUBMIT_KEY` (bootstrap/CI, unchanged) OR
an active DB uploader key; a revoked or unknown key gets the same 401 as a wrong key. The gateway's
SQLite index now carries **schema v5**; an existing older DB is migrated in place on the next start
(the migration is guarded — a DB from a newer build is refused, not opened).

### Self-serve submission keys (email issuance)

Beyond the operator-issued keys above, contributors can **request a key themselves** so they are not
blocked on out-of-band contact. `POST /gateway/request-key` takes an email; the gateway mails back a
**self-serve** key. A self-serve key differs from an operator key in three enforced ways:

- **Bound to the requesting email** — it authorises a submit ONLY when the submitter email matches
  (case-insensitive). Operator keys are not bound.
- **Expires** (default 14 days) and carries a **submission allowance** (default 5). An expired or
  exhausted key is rejected with the same 401 as an invalid key. Operator keys never expire.
- Minted by the public endpoint (no curator action), stored hashed like every other key, and listed
  in the curator **Uploader keys** page (as `selfserve:<email>:…`) where a curator can revoke it.

The endpoint **always returns the same neutral `202`** — for a valid request, an unknown/invalid
email, a rate-limited request, or an unconfigured mailer alike — so it never reveals whether an
address exists or that a limit was hit. Daily rate limits (per-email, per-IP, global) are
**fail-closed and persisted in the gateway DB**, so bouncing the process does not reset them.

**This feature is inert until SMTP is configured.** Set the `AUSMT_SMTP_*` / `AUSMT_MAIL_FROM` block
in `deploy/.env` (see `.env.example`) — for AusMT this is a **VentraIP mailbox**, e.g.
`submissions@ausmt.au`:

```sh
# In deploy/.env — point at your VentraIP mailbox. Port 587 uses STARTTLS; 465 uses implicit TLS.
AUSMT_SMTP_HOST=mail.ausmt.au
AUSMT_SMTP_PORT=587
AUSMT_SMTP_USER=submissions@ausmt.au
AUSMT_SMTP_PASS=your-mailbox-password        # SECRET — dropped from the startup config dump, never logged
AUSMT_MAIL_FROM=submissions@ausmt.au
AUSMT_SUBMIT_PAGE_URL=https://ausmt.auscope.org.au/add-survey.html
```

The mailbox stays on the owner-controlled `ausmt.au` mail domain on purpose: mail is unrelated to the
web canonical name, and moving the mailbox would break delivery for no benefit. The submit-page URL,
by contrast, is a WEB link woven into the issued-key email, so it follows the canonical public name.

With `AUSMT_SMTP_HOST` or `AUSMT_MAIL_FROM` unset the endpoint still `202`s but mints nothing and
logs `issuance disabled`. The mail is plain text (the key, its expiry and allowance, the submit-page
link, and a one-line what-happens-next), sent stdlib `smtplib` only — no new dependency. A mail
failure is logged **without the key** and the endpoint still returns its `202`.

### Curator publish = commit + push only; the rebuild is automatic (C40) — or manual

`Approve` (and the C31 metadata editor) writes the package into `surveys-live` git history and
pushes — **that is all**. `PUBLISHED` means *committed to surveys-live main and pushed, NOT yet on
the live map*. The gateway never invokes the build, so it never needs a Docker socket (the C10 §0
no-socket invariant holds).

**The rebuild is now closed automatically by the C40 serve-reconcile timer** (see "Serve reconcile
(automatic rebuild)" below): once installed, it syncs `surveys-live` and rebuilds within ~15 min of a
publish, and a curator can pull it forward with the **Request rebuild** button on the queue page. The
serve-state panel on that page shows published HEAD vs served build, the last reconcile outcome, and
the per-survey build report — so a shell-less curator can see the whole state.

The manual path **remains valid** (for a box without the timer, or to force a rebuild now):

```sh
export AUSMT_DATA_DIR=/srv/ausmt
# (optional) make sync-surveys   # if the operator-side checkout differs from the gateway's
make rebuild-data
```

The approved survey is already in git history and the rebuild picks it up like any merged PR.

### surveys-live must be writable by uid 10002

The publish flow stages/commits/pushes into `surveys-live`, so the gateway mounts it **read-write**
(it was read-only to `build-runner`). But the C10 note keeps `surveys-live` owned by **your** user
(chowning it to a container uid breaks your `git pull`). Give uid 10002 write access one of two ways:

- **Shared group (recommended):**
  ```sh
  # 1. Group-own surveys-live by the gateway group, setgid so NEW files inherit that group:
  sudo chgrp -R 10002 "$AUSMT_DATA_DIR/surveys-live"
  sudo chmod -R g+rwXs "$AUSMT_DATA_DIR/surveys-live"
  # 2. THE PERMISSIONS TIME-BOMB (incident 2026-07-11 — do not skip this): tell git itself to create
  #    group-writable objects. The gateway publishes as uid 10002; without this, git's default 0444
  #    objects + 0755 object dirs are NOT group-writable, so YOU (in the shared group) progressively
  #    lose the ability to `git pull`/gc as the gateway writes new .git/objects dirs you cannot touch
  #    — the checkout then silently rots behind GitHub:
  git -C "$AUSMT_DATA_DIR/surveys-live" config core.sharedRepository group
  # 3. Make sure BOTH the gateway (uid 10002) and YOUR operator account are in group 10002 — the
  #    shared group only helps if both writers are members:
  getent group 10002 >/dev/null || sudo groupadd -g 10002 ausmtgw
  sudo usermod -aG "$(getent group 10002 | cut -d: -f1)" "$USER"    # then re-login (or `newgrp`)
  ```
  You still own the files and can `git pull`; the setgid bit keeps new files group-10002, and
  `core.sharedRepository=group` keeps every git-created object group-writable. **If you are already
  locked out** (a publish ran before step 2), re-apply the model to what git already wrote:
  `sudo chgrp -R 10002 "$AUSMT_DATA_DIR/surveys-live/.git" && sudo chmod -R g+rwX "$AUSMT_DATA_DIR/surveys-live/.git"`.
  `make preflight PROFILE=gateway` **checks this for you** and fails loudly (with the exact fix) if any
  `.git` entry has lost group-write — run it after the first publish to confirm the model held.
- **Dedicated gateway checkout:** give the gateway its own `surveys-live` owned by 10002, separate
  from your read-side checkout.

If uid 10002 cannot write, stage/commit fails → `PUBLISH_FAILED` (fail closed), never a partial
publish. The commit **author** is fixed in code (`AusMT Gateway <gateway@ausmt.local>`), never the
submitter.

### Curator publish credentials

The container's `git push` authenticates with **your own** credentials, mounted **read-only** — never
baked into the image or `.env`:

```sh
AUSMT_GIT_CREDS_DIR=/srv/ausmt/git-creds   # in deploy/.env; a deploy-key ssh dir (with known_hosts)
                                           # or a git credential file
```

Bind-mounted at `/srv/git-creds:ro`. Until set, compose validates against the committed
`git-creds.placeholder/` and any push fails → `PUBLISH_FAILED`. Do **not** put a token in `.env`.

### C31 curator metadata editor

The curator queue has an **Edit published metadata** link (`/gateway/curator/edit`): edit the
metadata subset of a published survey's `survey.yaml` (name/region/abstract/… — NOT the slug,
coordinates, or EDI-derived fields), preview the exact diff + a real validator verdict, and on
confirm commit+push through the **same fail-closed publish machinery** as an approve. Notes:

- **Committed ≠ served** — the edit lands in git history; the C40 reconcile timer serves it within a
  tick (or press **Request rebuild** / run `make rebuild-data` to serve it now — cheap for a
  metadata-only change).
- **The gw-runner does the parsing, not the gateway.** The gateway enqueues an edit job (a slug +
  form fields, never a path or PII); the gw-runner (engine image) claims it, round-trips the YAML
  with `ruamel.yaml` (preserving comments/unmodeled keys byte-for-byte), runs the validator, and
  writes the result. **The gw-runner must be up** for the editor to work; if it is down/busy, the
  edit page surfaces a retryable timeout (`AUSMT_EDIT_TIMEOUT_S`, default 120 s) — it never hangs.
- **Semver enforced:** a content change needs a semver-greater `version` bump + a release note; a
  no-op or non-greater version is refused.
- **No TOCTOU:** the confirm carries the sha256 of the previewed bytes; the gateway re-generates +
  re-hashes runner-side at commit, 409-ing on any mismatch.

### Serve reconcile (automatic rebuild) — C40

The **serve-reconcile agent** closes the "published ≠ served" gap so the shell-less curator never has
to run `make` by hand. A systemd timer runs `deploy/scripts/reconcile.sh` every ~15 min; each pass:

1. `git -C surveys-live pull --ff-only` (a fetch that fails or a diverged checkout: status
   `sync_failed`, **no** rebuild, exit 0. One failed fetch is a network blip; the alert turns red once
   the last good sync is 6 hours old, see [When the survey sync stops](#when-the-survey-sync-stops);
   never build from a state you cannot fast-forward to);
2. compares the served build's `source_commit` (from `site-data/current/build.json` — the build ROOT;
   the portal's `/data/build.json` URL maps to this same file because Caddy strips the `/data` prefix)
   against the `surveys-live` short HEAD;
3. on drift **or** a curator **Request rebuild** (a `rebuild.request` file), runs `make rebuild-data`
   (the already-atomic build → verify → swap), logging to `site-data/logs/<ts>.build.log`;
4. writes `gateway/state/reconcile-status.json` — the curator queue page's **serve-state panel**
   reads it (published HEAD vs served build, last outcome, the per-survey build report, a pending
   indicator, and the **Request rebuild** button).

**The hold (step 3 does not fire twice at the same HEAD).** Drift alone does not mean nothing has
been tried. Reconcile holds, instead of rebuilding, when a build at this same HEAD has already been
attempted in either of two shapes: the newest `site-data/builds/<ts>/` carries a `build.json` at HEAD
but was never swapped into `current` (the build finished and verify or the swap failed, which is also
what a hand-run `make rebuild-data` that fails verify leaves behind), or the last
`reconcile-status.json` recorded `action=failed` at this HEAD (the pass died before writing any
build). Without the hold each of those rebuilds and fails again every 15 min for as long as HEAD
stands still. The hold writes `action=failed` with a detail naming the build dir and the log to read,
and exits 1; `pause.flag` and `rollback.pin` are checked first and keep their own `paused`/`pinned`
status. To clear it: fix the cause, then press **Request rebuild** on the serve screen, or publish a
new commit (a HEAD change re-arms the normal path).

Because the hold overwrites the status document the failing build wrote at this same HEAD, it
**carries that record forward**: `log_file`, the `oom_kill` verdict and the build's own output stay
in the document under a `what the last pass at this head recorded` heading, below the hold's own
detail. So an out-of-memory kill keeps being named by the panel and by `alert.sh` on every held tick,
not only on the tick the build died. The hold names no cause it has not established: where it knows
only that the last pass failed here, it says exactly that and points at the build log.

The script itself never assumes systemd (on Gadi/NCI it becomes a cron/PBS job of the same script).

**Install (one-time):**

```sh
# 0. ONE-TIME OWNERSHIP PREP (the reconcile agent runs as the OPERATOR, but two of the dirs it
#    writes are container-owned — without this step the first pass fails with "Permission denied"
#    (the 2026-07-08 first install). The script also fails EARLY and loudly if this is missing.)
#    Guard first: if AUSMT_DATA_DIR is unset in THIS shell (it normally lives only in deploy/.env),
#    the paths below would silently resolve to the filesystem root and create /site-data there.
: "${AUSMT_DATA_DIR:?unset — export it first, or: set -a; . ./.env; set +a}"
#    a) the build-log dir (inside uid-10001-owned site-data; never served — outside current/):
sudo install -d -o "$USER" -g "$(id -gn)" "$AUSMT_DATA_DIR/site-data/logs"
#    b) group-write on the 10002-owned gateway state dir, so the operator can write
#       reconcile-status.json and consume rebuild.request while the gateway keeps ownership
#       (the same shared-group pattern the surveys-live publish setup uses, in the other direction):
getent group 10002 >/dev/null || sudo groupadd -g 10002 ausmtgw
sudo usermod -aG "$(getent group 10002 | cut -d: -f1)" "$USER"
sudo chmod g+rwX,g+s "$AUSMT_DATA_DIR/gateway/state"
#    c) READ access to the KERNEL journal, so a failed rebuild can be named by cause. When a build is
#       OOM-killed by the kernel (incident 2026-08-15: five nights in a row) the only record is
#       `journalctl -k`; the reconcile agent (this user) and `make doctor` (this user) both ask it, and
#       a user outside the systemd-journal group gets an EMPTY answer with exit 0, i.e. the kill is
#       invisible and the failure reads as a plain "rebuild FAILED". Both scripts detect and WARN on
#       that (never a silent PASS), but only the group makes the kill VISIBLE:
sudo usermod -aG systemd-journal "$USER"
#    then RE-LOGIN (or `newgrp`) so your interactive shell picks up the groups; the systemd unit
#    picks them up automatically at its next start.

# 1. Make sure deploy/.env has AUSMT_DATA_DIR and AUSMT_CODE_DIR set (the timer reads them via
#    EnvironmentFile — they are NOT taken from your shell profile). `make preflight PROFILE=gateway`
#    confirms both.
# 2. Copy the units and edit the placeholders:
sudo cp deploy/systemd/ausmt-reconcile.service /etc/systemd/system/
sudo cp deploy/systemd/ausmt-reconcile.timer   /etc/systemd/system/
sudo sed -i \
  -e 's#__DEPLOY_DIR__#/srv/ausmt/code/deploy#g' \
  -e 's#__ENV_FILE__#/srv/ausmt/code/deploy/.env#g' \
  /etc/systemd/system/ausmt-reconcile.service
sudo sed -i 's#^User=ausmt#User=YOUR_OPERATOR_USER#' /etc/systemd/system/ausmt-reconcile.service
#    (the operator uid that owns the checkout and runs `docker compose` — the same user you run
#     `make rebuild-data` as by hand; NOT root)
# 3. Enable + start:
sudo systemctl daemon-reload
sudo systemctl enable --now ausmt-reconcile.timer

# 4. Verify:
systemctl list-timers ausmt-reconcile.timer            # shows the next scheduled run
sudo systemctl start ausmt-reconcile.service           # run one pass now (test)
cat "$AUSMT_DATA_DIR/gateway/state/reconcile-status.json"   # should show action=noop|rebuilt|…
```

To preview what a pass **would** do without acting: `make reconcile ARGS=--dry-run` (or
`deploy/scripts/reconcile.sh --dry-run`). Exit codes: `0` on `noop`/`rebuilt`/`sync_failed` (the
timer must not flap), `1` on a genuine build `failed`, an `untracked_blocked` refusal, or a failed
publish to the serving replica (`publish` = `failed`; see "Nectar serving replica" below).

> **Note on the lock:** the script serialises overlapping ticks with `flock -n` on
> `$AUSMT_DATA_DIR/reconcile.lock` (a second concurrent run exits 0 silently). On a host without
> `flock(1)` it runs the pass without the lock (a stderr WARN) — the 15-min cadence + the atomic swap
> bound the worst case to a redundant build, never a corrupt one. `make rebuild-data` run by hand
> takes the same lock and refuses while a pass holds it ("Rebuild the served data" above).

### Gateway fail-closed behaviour (by design)

- **No/short submit key ⇒ no gateway.** The app refuses to start (`gateway/config.py`), before the
  port binds.
- **clamd unreachable ⇒ nothing advances.** Submissions hold at `RECEIVED`; a scan that cannot
  complete is never treated as clean (`gateway/clamd.py`: a connect error, a truncated reply, or any
  reply that is not a definite `OK`/`FOUND` raises `ScanError`, and the caller holds at `RECEIVED`).
  **Caveat — signature *staleness* is NOT enforced in code (verified):** `clamd.py` fails closed on an
  unreachable/unparseable daemon, but there is **no VERSION/DB-age check** anywhere in the gateway, so
  a clamd that is *reachable but serving stale signatures* WOULD scan and advance. In practice
  `freshclam` runs continuously inside the clamav image and the curator is a second human gate, so the
  exposure is thin — but the fail-closed guarantee is "unreachable ⇒ hold", not "stale ⇒ hold". (An
  age check on the signature DB surfaced in `/gateway/healthz` or `preflight` would close this; it is
  flagged for the maintainer, not a change in this deploy contract.)
- **Any parse/validation failure ⇒ `QUARANTINED`**, not published (a virus hit on the raw upload ⇒
  `REJECTED_AV`, zip deleted).
- **Directories are ground truth, the DB is the index.** Lose the sqlite state and the pipeline
  recovers by rescanning; the runner never writes the DB.
- **PII lives only in the sqlite DB** (`state/gateway.sqlite`) — never in packages, jobs, reports,
  the status page, or git. Back it up with **`deploy/backup.sh`** (a WAL-safe snapshot — see
  "Backups & restore"; do NOT raw-copy a live WAL DB).

### PII handling (curator UI + source EDIs)

The curator detail view renders the submitter block (name/email/orcid) **only** inside authenticated
curator HTML; the public `/gateway/status/*` page never shows submitter fields. The checklist's PII
sweep greps built product + package for emails: a hit on the **submitter's own email** is an
**absolute** block (409, no override — that address is private by promise); a hit on **only other**
addresses (e.g. a historical `>INFO` contact in a source EDI — part of the archived record) is a
blocking FAIL the curator may **acknowledge** per-action (recorded in the audit trail as a
`PII-ACK (<n> file(s): …)` prefix, file names only). A mixed hit stays absolute. See
`maintainer/C11b-PiiAcknowledge.md`.

### Preview sandbox

The detail view iframes the already-built `quarantine/<id>/reports/preview-data/` inside a
**null-origin sandbox** (`<iframe sandbox="allow-scripts">` **without** `allow-same-origin`), so a
portal-XSS in the (un-curated) preview cannot read the curator cookie, the parent DOM, or make
credentialed requests. Preview bytes are served under `/gateway/curator/preview/{id}/*` with strict
`Content-Security-Policy: default-src 'self'` + `nosniff` + an extension allow-list, path-contained
(a `..`/absolute/encoded escape 404s). There is no "open in a new tab" link (that would run submitter
JS in the curator origin). preview-data is already embargo-safe + PII-scrubbed by the build engine.

---

## 4. Troubleshooting (real incidents)

| Symptom | Likely cause | What to do |
|---|---|---|
| **Submission stuck at `SCANNED`, never reaches `VALIDATED`/`QUARANTINED`** | The **gw-runner is not running or crash-looping** — it is what claims jobs, extracts, validates, and previews. (Incident 2026-07-06: the runner was configured with `PYTHONPATH=/opt/gateway` and could not `import gateway`; the correct value is `/opt`, the parent of the bind-mounted `/opt/gateway` package.) | `docker compose -f compose.yaml --profile gateway ps` — is `gw-runner` up? `docker compose ... logs gw-runner` — a `ModuleNotFoundError: gateway` means the `PYTHONPATH`/mount is wrong, or `AUSMT_CODE_DIR` is unset/points at the wrong tree so `${AUSMT_CODE_DIR}/gateway` did not mount. Confirm `$AUSMT_CODE_DIR/gateway/runner/` exists. |
| **Build id shows `None-None` / null engine commit in `build.json`** | A **stale engine image** (built before `ARG GIT_SHA` was baked) or a stale/dirty code checkout: the cache's identity gate cannot resolve the engine commit, so caching self-disables and the build id is null. | `docker compose --profile jobs --profile gateway pull` a current image, confirm the live checkout (`git -C "$AUSMT_CODE_DIR" log -1`), then `make rebuild-data`. Verify `build_provenance.json` no longer says `cache.enabled:false`. |
| **`docker compose` errors: `required variable AUSMT_… is missing` / interpolation error** | A `${VAR:?}`-guarded variable is unset. After C33 only **`AUSMT_DATA_DIR`** and **`OWNER`** are hard-guarded (every service needs them); `AUSMT_SUBMIT_KEY`/`AUSMT_CODE_DIR` no longer block portal-only commands. | Set the named var in `deploy/.env` (see the grouped `.env.example`). `make preflight` lists exactly which required vars are missing for your profile. |
| **`docker compose pull` "worked" but the engine/gateway images are still old/missing** | `docker compose pull` only pulls services with **no profile** — i.e. just `portal`. `build-runner` (profile `jobs`) and the gateway services (profile `gateway`) are skipped. | Pull with the profiles: `docker compose --profile jobs --profile gateway pull` (or `docker compose --profile "*" pull` on compose v2.24+). `make preflight` flags any image missing locally. |
| **A CI sample / stray file appeared in `surveys-live` and got into a build** | A test/CI artifact (or a manual copy) left an untracked file in the read-side `surveys-live` checkout; the engine reads the whole tree. | Inspect before removing: `git -C "$AUSMT_DATA_DIR/surveys-live" clean -nd` (dry run) — review the list, then `git -C "$AUSMT_DATA_DIR/surveys-live" clean -fd` to remove untracked cruft. Re-run `make rebuild-data`. |
| **`git pull` on `surveys-live` fails `Permission denied` / `insufficient permission for adding an object`** (incident 2026-07-11) | The gateway published as uid 10002 and created `.git/objects` dirs **without group-write** because `core.sharedRepository=group` was never set — you (in the shared group) can no longer write them. The checkout then silently falls behind GitHub (the serve-state Freshness card / sync strip flags this). | Set the model and re-apply it to what git already wrote: `git -C "$AUSMT_DATA_DIR/surveys-live" config core.sharedRepository group && sudo chgrp -R 10002 "$AUSMT_DATA_DIR/surveys-live/.git" && sudo chmod -R g+rwX "$AUSMT_DATA_DIR/surveys-live/.git"`. Confirm with `make preflight PROFILE=gateway` (§3 "surveys-live must be writable by uid 10002"). |
| **Portal serves but pages are empty / `current` missing** | No build has run yet (or the last build failed before the swap). | `make rebuild-data`; on failure it prints the failed `builds/<ts>` dir to inspect. `current` is only swapped after a clean verify. |
| **Host-side `ln`/`mv` on `current` gives `Permission denied`** | `site-data` is owned by uid 10001; you are not that user. | Don't swap by hand — `make rebuild-data` does the swap in-container as 10001. |
| **The C13 "Submit to AusMT" button never appears on Add Survey** | The gateway is not up/reachable, so the `/gateway/healthz` probe fails and the UI stays in manual-PR mode. | Bring the gateway up (section 3); `curl 127.0.0.1:8444/gateway/healthz` on the box; check Caddy is proxying `/gateway/*`. |
| **Two checkouts / edits not taking effect** | You are running compose/`make` from a *different* checkout than the one you edited. | `git -C "$AUSMT_CODE_DIR" log -1` and compare to where you ran the command; standardise on the single `$AUSMT_CODE_DIR`. `make preflight` reports the live checkout + its origin freshness. |
| **Curator pressed "Request rebuild" but nothing happens** | The **C40 reconcile timer is not installed** (the button only writes `gateway/state/rebuild.request`; the host timer is what consumes it). | `systemctl list-timers ausmt-reconcile.timer` — if it is not listed, install it (§3 "Serve reconcile"). Confirm `gateway/state/rebuild.request` exists (the button wrote it) and will be picked up on the next tick, or run `sudo systemctl start ausmt-reconcile.service` to consume it now. |
| **Serve-state panel shows `sync_failed`** | `git pull --ff-only` on `surveys-live` failed. Either the fetch never worked (network, or a **lapsed access token**), or the checkout has **diverged**: it holds commits or edits that are not on origin, so it cannot fast-forward. The agent never builds from a state it cannot sync, and the unit still exits 0. | `journalctl -u ausmt-reconcile.service -n 40` shows what git said. A refused login or a failed fetch: see [When the survey sync stops](#when-the-survey-sync-stops). A divergence: inspect with `git -C "$AUSMT_DATA_DIR/surveys-live" status` and `git -C ... log --oneline origin/main..HEAD`, then push the local commits, or `git -C ... reset --hard origin/main` once you have confirmed that they are unwanted. The next tick syncs and rebuilds. |
| **Serve-state panel shows `failed`** (old data still serving) | The rebuild `build`/`verify` step failed; the atomic swap left the **previous** build serving (correct fail-closed behaviour). | Read the `log_tail` in the panel (or the full `site-data/logs/<ts>.build.log`, path in `reconcile-status.json`). Same causes as a manual `rebuild-data` failure (see the rows above — stale/dirty image, a bad survey package). Fix the cause; the next drift/button press/tick retries. The request file is already consumed, so it does **not** crash-loop. |
| **Serve-state panel shows `failed` and the detail says `KILLED BY THE KERNEL FOR RUNNING OUT OF MEMORY`** (incident 2026-08-15: five nightly builds in a row) | The kernel's out-of-memory killer terminated the engine build (`Out of memory: Killed process ... (python) ... anon-rss:13740244kB ... UID:10001` in `journalctl -k`); the box does not have enough free RAM for the corpus. The reconcile agent asks the kernel journal for its own build window and names this by cause; the previous build keeps serving. `make doctor` also FAILs on any kernel OOM kill in the last 24 h. | Read the kernel lines in the panel detail. Bridge: add swap (`fallocate -l 32G /swapfile && mkswap /swapfile && swapon /swapfile`) or RAM. Then look at `build_report.json` `peak_rss_mib` on the last good build (also on the serve screen's build inventory): the engine's memory is bounded per station, not per corpus (about 1 GiB at 1,400 stations), so a peak near the box's RAM at a normal corpus means the per-station bound has regressed; `engine/tests/test_build_memory.py` is the pin to run. If the panel detail (or `make doctor`) says instead that the **kernel journal could not be read** by the user, the kill is not ruled out, only invisible: run install step 0c (`sudo usermod -aG systemd-journal "$USER"`, re-login) so the next failure is named by cause. |
| **Reconcile exits 1 with `state dir not writable` / `cannot create log dir`** | The **one-time ownership prep (install step 0) is missing**: `site-data/` is uid-10001-owned and `gateway/state/` is 10002-owned, so the operator's reconcile pass cannot write its log dir or status file. The script fails early and loudly rather than half-running (the 2026-07-08 first-install symptom). | Run install step 0 (the `install -d` + shared-group commands), re-login (group membership), then `sudo systemctl start ausmt-reconcile.service` to re-run the pass. |
| **Reconcile holds with `failed` and a detail saying a build at this head never swapped in (or that the last pass already failed here)** | The **already-attempted hold**: a rebuild at the published HEAD either completed and never became `current` (verify or the swap failed, so `site-data/builds/<ts>/build.json` sits at HEAD while `current` still serves the older commit), or left `action=failed` at this HEAD in the last `reconcile-status.json` (an ordinary build/verify failure, a timeout, an out-of-memory kill and a terminated pass all look alike from here, so the hold names none of them and instead carries that pass's own record forward: `log_file`, `oom_kill` and its output, under a `what the last pass at this head recorded` heading). Head vs built still reads as drift, so without the hold the box burns one full rebuild every 15 min and fails the same way each time. | Read the build dir and the build log the detail names (`site-data/builds/<ts>/`, `site-data/logs/<ts>.build.log`) and fix the cause. Then clear the hold: press **Request rebuild** on the serve screen (an explicit request always gets a fresh attempt), or publish a new commit (a HEAD change re-arms it). `deploy/scripts/reconcile.sh --dry-run` prints the would-hold line without touching anything. |
| **Reconcile holds with `structural mismatch` (status `failed`, `built` null)** | The **loop guard** latched: a rebuild completed but `site-data/current/build.json` was *still* unreadable afterwards — a layout or permission mismatch is eating every rebuild, so the agent refuses to burn one build per tick forever. (Also latches after a failed *first* build on a fresh box — deliberate: a deterministic failure needs an operator, not a retry storm.) | Check `ls "$AUSMT_DATA_DIR/site-data/current/build.json"` exists and is readable, and read the last build log. After fixing, re-arm with the curator **Request rebuild** button (an explicit request always gets a fresh attempt) or the next real publish (HEAD change). |

---

## 5. Architecture / ownership appendix

### uid split (why two container users)

- `site-data/` — the ONLY container-written portal tree → **uid 10001** (the `ausmt` user in
  `engine.Dockerfile`); `build-runner` and the `rebuild-data` in-container swap run as 10001.
- `gateway/{incoming,quarantine,jobs,state}` — the gateway/runner tree → **uid 10002**, a NEW uid
  deliberately distinct from 10001 so a compromised gateway stack cannot touch published `site-data`
  even via a uid collision. `gateway` and `gw-runner` run as 10002.
- `surveys-live/` — owned by **your** user, mounted read-only into `build-runner`/`gw-runner` and
  read-write into `gateway` (for publish). Keep your ownership so `git pull` works; grant 10002 write
  via a shared group or a dedicated checkout (section 3).

### Loopback-only publish + the ufw/Docker interaction

`compose.yaml` publishes the portal on `127.0.0.1:8443:8080` (and the gateway debug port on
`127.0.0.1:8444:8000`) — **never** widen these to a bare `8443:8080` or `0.0.0.0:…`. Docker's
iptables manipulation for published ports **bypasses ufw** regardless of any ufw rule, so the
loopback bind is the actual security boundary, not a firewall rule. The port is simply never
reachable from off-box via Docker's networking. Public exposure is exclusively through
`tailscale serve` (see below), which runs inside the tailnet's own encrypted overlay and opens no
new inbound port on the host's public interface.

The portal volume mounts the **whole** `site-data` tree (not `site-data/current`): a bind mount
resolves a symlink once at container start, so mounting the symlink would pin the container to the
build that was current at boot and defeat the atomic swap. Mounting the parent and pointing Caddy at
`/srv/data/current` means the symlink is followed per-request, so a host-side swap takes effect with
no restart.

### Monitoring (compose healthchecks + the operator loop)

`compose.yaml` ships a `healthcheck:` per long-running service. Each probes an **independent
observable**, uses only a binary that actually exists in that image, and can genuinely fail:

| Service | Check | Fails (=> `unhealthy`) when |
|---|---|---|
| `portal` | BusyBox `wget --spider http://127.0.0.1:8080/` | Caddy is down, the Caddyfile stopped adapting, or the process wedged. Probes `/` (not `/data/catalogue.json`) so a fresh box with no build yet is still healthy — an empty portal is a data state, not a portal fault. |
| `gateway` | stdlib `urllib` GET `/gateway/healthz` (no curl/wget in `python:3.12-slim`) | uvicorn died, the app crashed on bad config, or the event loop wedged. **Liveness only** — it does NOT check clamd, the runner, or the queue. |
| `clamd` | INSTREAM `PING`→`PONG` on `:3310` | clamd is not listening, or is up but still loading its signature DB (the daemon PONGs only once it can actually scan). Generous `start_period` covers the slow first `freshclam` + DB load. |

The gateway's `depends_on: clamd` uses **`condition: service_healthy`**, so on `up` the gateway waits
until clamd can scan rather than fail-closing every submission to `RECEIVED` while clamd loads.

**Serve-reconcile timer (C40).** The reconcile agent is a host **systemd timer/service**, not a
compose service, so it is monitored with systemd, not a compose healthcheck:

| What | Check |
|---|---|
| Timer is scheduled | `systemctl list-timers ausmt-reconcile.timer` (shows the next/last run) |
| Last pass result | `systemctl status ausmt-reconcile.service`: a non-zero exit (a `failed` build) shows here; `sync_failed`/`noop`/`rebuilt` all exit 0 |
| The state the curator sees | `cat "$AUSMT_DATA_DIR/gateway/state/reconcile-status.json"`: `action`, `last_sync_ok` (the last time the survey repository was fetched, `null` if never recorded, `unknown` if the file before it could not be read), `head`, `built`, `build_id`, `log_file`, and (on a failure) `log_tail`; the curator queue page's serve-state panel renders the same file, without `last_sync_ok` |
| Build forensics | `site-data/logs/<ts>.build.log` (newest 20 kept), the full captured build output for the pass |

**`gw-runner` has NO healthcheck — deliberately, not an oversight.** When idle the runner writes
nothing observable (its only liveness signal is touching a per-job running-file mtime *while a job
runs*), and a `python -c "import gateway.runner"` probe would spawn a fresh interpreter and prove only
that the module imports — a check that passes even when the long-lived loop has silently died. That is
exactly the vacuous "healthcheck that cannot fail" this repo forbids. A dead/crash-looping runner is
instead caught by (a) `restart: unless-stopped` making it visibly restart-loop in `docker compose ps`,
and (b) the operator-facing symptom **"submissions stuck at `SCANNED`"** (the Troubleshooting row in
§4). A meaningful in-container check needs a **global runner-heartbeat file** — a small change in
`gateway/runner/` — which is flagged for the maintainer rather than faked here.

**What healthchecks do NOT give you:** compose healthchecks flag a *container* as unhealthy but do not
alert anyone or restart a merely-`unhealthy` (vs exited) container. That gap is closed by the
**Alerting** section below — an `ausmt-alert.timer` that runs the checks the "minimum operator loop"
describes (`docker compose ps` for `unhealthy`/restarting, a disk check, reconcile + backup
freshness, plus the two kernel-side legs no user-space measure can see) and pings an external
dead-man monitor that emails the curator. Install it; then the manual
loop is a backstop, not the only line of defence.

### The doctor names an unclassified file

`make doctor` on the box compares the files at the top of the current build, and directly in its
`products/`, with `deploy/served-files.txt`, which calls each one `operator` or `public`. A file it does
not hold is a FAIL:

```
FAIL build-files: not listed in <checkout>/deploy/served-files.txt, so PUBLIC whatever they hold: <name> (classify each one: ...)
```

The public listener refuses operator-only files by name, so an unlisted file is public from the next
publish. What to do:

1. Read the file and decide. It is `public` only when it holds nothing about a withheld station and no
   working detail of the build. If in doubt, call it `operator`.
2. Add its line to `deploy/served-files.txt`. For an `operator` file also add `/<name>` and `/<name>/*` to
   the `@operatorOnly` rule of the `:8081` block in `deploy/docker/caddy/Caddyfile`, and the name to
   `deploy/tests/test_operator_files.py`. This belongs in the same change that makes the build write the
   file. `test_operator_files.py` fails without it, but a pull request that changes only
   `engine/extract/build_portal.py` does not start the workflow that runs it, so run it yourself:
   `python -m pytest -q deploy/tests/test_operator_files.py` from the repository root.
3. For an `operator` file, deploy the new portal image on ausmt-serve first ("Update to a new image tag",
   above), then on the box. The rule needs no rebuild. Until then the file is served wherever a build that
   holds it is current.

`FAIL operator-files` is the other half: the public listener did not refuse a listed operator-only file.
The usual cause is a portal image older than the checkout, so pull it and recreate the container. The
serve doctor reports the same fault on its `wall` lines.

### Alerting

Compose healthchecks and the reconcile/backup timers all *detect* problems, but nothing on the box
**tells anyone** when one occurs — a `gw-runner` crash-loop ("submissions stuck at `SCANNED`", the
2026-07-06 incident), a full disk, a stalled reconcile, or a failed nightly backup can sit silent for
days. `deploy/scripts/alert.sh` (on `ausmt-alert.timer`, every 15 min) runs those checks and reports to
an **external dead-man monitor** (healthchecks.io or any equivalent), which routes the alert **email**.

**Why an external ping and not a box-sent email:** the box holds **no SMTP credentials and no recipient
config**, so changing *who* is alerted is a **dashboard change at the service** — no repo edit, no box
change, nothing to redeploy. And a fully **dead** box (power/network/kernel) can never send its own "I
am dead" email; the monitor detects that as an **absent ping** (the one failure a box-sent email can
never report). `alert.sh` covers "the box is up but a subsystem stalled"; the monitor's absent-ping
timeout covers "the box is gone".

**What it checks** (each threshold is an `AUSMT_ALERT_*` env var in `.env`; defaults shown):

| Check | Fails (=> fail ping) when |
|---|---|
| Service health | any of `portal`, `gateway`, `clamd`, `gw-runner` is not `running`, restart-looping, or (for the three with a healthcheck) `unhealthy`. `gw-runner` has **no** healthcheck by design, so it is caught by **state** — a `restarting` `gw-runner` is the "stuck at `SCANNED`" crash-loop. `build-runner` is **not** checked (it is a one-shot job, absent by design between builds). |
| Disk | the `$AUSMT_DATA_DIR` filesystem is over `AUSMT_ALERT_DISK_PCT`% used (**85**). |
| Serve reconcile | `gateway/state/reconcile-status.json` `last_run` is older than `AUSMT_ALERT_RECONCILE_MAX_MIN` min (**45**, three missed ticks), or `action` is `failed` or `untracked_blocked`, or `publish` is `failed`. (`sync_failed`/`noop`/`rebuilt` do **not** alert here; they are panel states, see §4.) |
| Survey sync | the last good sync of the survey repository (`last_sync_ok` in the same file) is older than `AUSMT_ALERT_SYNC_MAX_H` h (**6**), or the file or that time cannot be read. |
| Backup freshness | the newest `backups/<ts>/` snapshot is older than `AUSMT_ALERT_BACKUP_MAX_H` h (**26**), or `systemctl is-failed ausmt-backup.service` reports the unit failed, or the last restore drill record (`backups/latest-drill.json`) is older than `AUSMT_ALERT_DRILL_MAX_H` h (**192**, 8 days), or is missing, failed or holds no readable verdict. |
| Usage statistics | the last good statistics write (`generated_at` in `gateway/state/stats.json`) is older than `AUSMT_ALERT_STATS_MAX_H` h (**26**), or the newest write left a finished day open or closed it short, or `systemctl is-failed ausmt-stats.service` reports the unit failed, or the file cannot be read. |
| Front-door log pull | the last good pull (`logs/caddy/frontdoor-pull.json`) is older than `AUSMT_ALERT_PULL_MAX_MIN` min (**180**), or its record cannot be read. Checked only where `AUSMT_FRONTDOOR_LOG_REMOTE` is set; a record with no setting beside it also fails, because it means the setting was lost. |
| Kernel memory | `/proc/meminfo`'s `SUnreclaim` (unreclaimable kernel slab) is over `AUSMT_ALERT_SUNRECLAIM_MB` MB (**2048**). |
| ACPI storm | the `acpi` IRQ in `/proc/interrupts` is firing faster than `AUSMT_ALERT_SCI_PER_MIN` per minute (**600**), measured against the previous pass's sample. |

The two usage thresholds come from the timers. The fold starts within 30 minutes of 03:35 UTC each day,
so a healthy write is never older than 24 h 35 min. The pull starts within 5 minutes of each hour, so a
healthy pull is never older than 70 minutes: one missed pull does not alarm, three in a row always do.
The survey sync runs every 15 minutes but is recorded only when its pass ends, so a rebuild adds its own
length; raise `AUSMT_ALERT_SYNC_MAX_H` if two rebuilds in a row can take longer than 6 hours.
While no record exists at all, the alert allows one threshold of grace from the first pass that found it
missing (kept in `gateway/state/stats-watch.json`, `gateway/state/frontdoor-pull-watch.json` and
`gateway/state/sync-watch.json`), then goes red and stays red until a run succeeds. Later passes never
renew the grace. The usage statistics are expected on every box that runs the alert, so install
`ausmt-stats.timer` with it.

Both kernel legs record their reading in `ops-status.json` (`kernel.sunreclaim_mb`,
`kernel.acpi_per_min`) on **every** pass, so the curator floor shows a series rather than only the
moment a threshold is crossed. Where the host has no procfs, or the first pass has no earlier ACPI
sample to compare against, the reading is `null` and **nothing fails** - a check with no reading must
not manufacture an outage. `AUSMT_ALERT_MEMINFO` / `AUSMT_ALERT_INTERRUPTS` point the two readings at
a different file and exist for the tests; leave them unset on the box.

**Why these two are here at all.** Everything above measures *user space*: containers, processes,
bytes on disk. The kernel's own consumption appears in none of it. Unreclaimable slab is memory no
process owns, so `docker stats`, the build report's peak RSS and `free`'s "used" column can all read
calm while the kernel climbs past user space and the box stops scheduling. An ACPI event storm is the
same shape in CPU: a General Purpose Event the firmware never clears re-arms the System Control
Interrupt continuously and pins a core, with no process to attribute it to. Both take days to become
an outage, which is exactly long enough for a 15-minute timer to catch them.

`make doctor` carries the slab reading too (`kernel-memory: SUnreclaim is N MB`), off the same
`AUSMT_ALERT_MEMINFO` / `AUSMT_ALERT_SUNRECLAIM_MB` settings so the pre-deploy gate and the timer
cannot disagree. There it is a **WARN**, never a FAIL: a slab figure tells the operator to book a
reboot, it is not a reason to refuse a release.

**What to do when one of these fires**

| Fail line | Do this |
| --- | --- |
| `kernel-memory: SUnreclaim ... is N MB` | Capture the evidence *before* you clear it: `cat /proc/meminfo > /tmp/meminfo.txt` and `sudo cat /proc/slabinfo > /tmp/slabinfo.txt` (sort `slabinfo` by the third column to find the cache that is growing - `dentry`, `inode_cache` and networking caches are the usual suspects). Then **schedule a reboot** at the next quiet window: unreclaimable slab is not returned under pressure, so nothing short of a reboot gives it back, and a box left to reach RAM stops scheduling with no warning. Keep the two captures for the follow-up - they name the subsystem to fix. |
| `survey-sync: ...` | See [When the survey sync stops](#when-the-survey-sync-stops). |
| `usage-stats: ...` | See [When the statistics job fails](#when-the-statistics-job-fails). |
| `log-pull: ...` | Run `sudo systemctl start ausmt-frontdoor-logs.service` and read `journalctl -u ausmt-frontdoor-logs.service`: the tailnet, the ssh key or the ACL is the usual cause. `holds no access-frontdoor.json` means the path in `AUSMT_FRONTDOOR_LOG_REMOTE` is wrong or the front door does not write its log. Nothing is lost yet; the statistics job holds its days open (see [How long a day waits for its logs](#how-long-a-day-waits-for-its-logs)). |
| `acpi: the firmware SCI is storming at N interrupts/min` | Find the runaway event: `sudo grep . /sys/firmware/acpi/interrupts/gpe*` and look for the counter in the millions (everything else sits near zero). Mask it: `echo disable \| sudo tee /sys/firmware/acpi/interrupts/gpe6D` for whichever `gpe*` it is - the core comes back immediately. That masking does **not** survive a reboot, so re-apply it (or add it to a boot-time unit) and check for a firmware update, which is the real fix. |

**When the alert itself cannot judge.** A check counts as OK only when it runs to the end and reports
OK. One that stops part way, prints nothing or cannot read its input sends
`alert: the <check> check could not run: ...`. A threshold must be a plain whole number: 1 to 9 digits,
no sign, no leading zero, nothing after it. Any other value sends
`alert: <SETTING> is not a plain whole number, ...`, and the check runs against its default for that
pass so a real fault still shows. In both cases the run fails, and its journal line names the checks:
`checks FAILED (the alert itself could not judge: disk) -- sending fail ping:`. A kernel reading the
host does not have is not a fault: the journal says there is no verdict to give and the run carries on.
A `docker compose ps` that ends with an error and a `systemctl` that gives no state for the backup or
statistics unit are readings the alert could not take, so they fail as above.

Keep comments in `deploy/.env` on their own lines. systemd treats everything after the `=` as the
value, so `AUSMT_ALERT_DISK_PCT=85  # percent` is not a number.

All OK => one success beat to the ping URL. Any failure => a ping to `<url>/fail` with the failure
lines as the body, **and** a non-zero exit so `journalctl -u ausmt-alert.service` shows it too.

#### When the survey sync stops

The box fetches the survey repository every 15 minutes with the access token (or key) of the account that
runs `ausmt-reconcile.service`. When that token lapses, every fetch fails. No unit turns red, because one
failed fetch is a network blip, and the site keeps serving the last build. What you see:

- at once: the serve-state panel shows `sync_failed`, and surveys published since then are not served;
- after 6 hours without a good sync: the alert goes red with `survey-sync: the last good sync was at ...`
  and stays red until a sync works.

`no good sync has ever been recorded` means that no fetch has worked since the box began to record them, or
since the status file was lost. `cannot be read` or `is stamped in the future` means that the age is unknown:
check the clock (`timedatectl`) and the access to `gateway/state/`.

A failed sync does not clear the line of a **damaged** status file: it records `"last_sync_ok": "unknown"`,
and the alert stays red until a sync works. A **missing** status file is different. The alert is red with
`cannot be read (FileNotFoundError)`, and the next pass writes a new file even if its sync failed. That file
holds no good sync, so the alert can turn **green while the sync is still broken**. It goes red again 6 hours
after the alert first found a file with no good sync. That moment is kept in `gateway/state/sync-watch.json`
and never moves, so a box that already has an old one goes red at once. After a lost file or a restore, do
not trust the green: check that `last_sync_ok` holds a time (step 3).

1. Read what git said: `journalctl -u ausmt-reconcile.service -n 40 --no-pager`. `Authentication failed`,
   `could not read Username`, `Repository not found` or `Permission denied (publickey)` mean the token or
   key. `Could not resolve host` or a timeout means the network. `Not possible to fast-forward` means that
   the checkout diverged: see the `sync_failed` row in §4.
2. For a lapsed token, issue a new one at the Git host with read access to the survey repository, and note
   its expiry date somewhere you will see it. As the `User=` of the unit, find where the old one is kept:

   ```sh
   systemctl show -p User ausmt-reconcile.service
   git -C "$AUSMT_DATA_DIR/surveys-live" config --show-origin --get-all credential.helper
   git -C "$AUSMT_DATA_DIR/surveys-live" remote -v    # may print a token kept in the URL: do not share it
   ```

   Replace it there. The curator publish uses its own copy in `AUSMT_GIT_CREDS_DIR` (see
   [Curator publish credentials](#curator-publish-credentials)); if that is the same token, replace it
   there too, or approvals end in `PUBLISH_FAILED`.
3. Test it, then run a pass. The first command must not ask for a name or a password:

   ```sh
   GIT_TERMINAL_PROMPT=0 git -C "$AUSMT_DATA_DIR/surveys-live" fetch
   sudo systemctl start ausmt-reconcile.service      # syncs, and rebuilds if surveys are waiting
   grep last_sync_ok "$AUSMT_DATA_DIR/gateway/state/reconcile-status.json"
   ```

   The next alert pass is green. Nothing is lost: the first good sync brings every waiting survey.

**After an update from a version without this record** the status file holds no `last_sync_ok` until the
first reconcile pass ends. The alert stays green for that time, and goes red after 6 hours if no sync has
worked by then, so a token that had already lapsed shows on the day of the update.

#### Set up the external check (one-time)

1. At [healthchecks.io](https://healthchecks.io) (or an equivalent), create a **check** with **period
   15 min** and **grace 10 min** (matches the timer cadence — a beat always lands inside the window).
2. Set the check's **alert email** to the curator: **`ben@auscope.org.au`** today. **Changing who is
   alerted later is a dashboard-only edit** — never a repo or box change.
3. Copy the check's **ping URL** and paste it into `deploy/.env` as `AUSMT_ALERT_URL`:
   ```sh
   # deploy/.env  (gitignored — this URL is confidential-ish but grants NO box/data access;
   #               keep it in your password manager alongside the other .env secrets)
   AUSMT_ALERT_URL=https://hc-ping.com/your-check-uuid
   ```
   If you install the units **before** doing this, `alert.sh` just prints a loud "alerting NOT
   configured" note and exits 0, so the timer will not flap. It exits 1, with the failure lines in the
   journal, only when the alert itself could not judge a check.

#### Install the timer

Edit the `__PLACEHOLDER__` paths + `User=` in the `.service` (exactly like the backup/reconcile units —
systemd does not expand env vars in `ExecStart`/`WorkingDirectory`, so they are literal sed
placeholders), then install:

```sh
# In deploy/systemd/ausmt-alert.service, replace with YOUR absolute paths (the production box keeps the
# checkout under the operator's home, NOT /srv/ausmt/code — that path does not exist there):
#   __DEPLOY_DIR__ -> /home/<operator>/ausmt-code/deploy   __ENV_FILE__ -> /home/<operator>/ausmt-code/deploy/.env
# and set User= to the operator account (the same one that runs docker compose / backup.sh).
sudo cp deploy/systemd/ausmt-alert.{service,timer} /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now ausmt-alert.timer
systemctl list-timers ausmt-alert.timer          # confirm the next run
```

Cron equivalent (if you are not on systemd):
`*/15 * * * *  AUSMT_ALERT_URL=… AUSMT_DATA_DIR=/srv/ausmt AUSMT_CODE_DIR=/home/<operator>/ausmt-code /home/<operator>/ausmt-code/deploy/scripts/alert.sh`

#### Test it (both directions — do this, do not assume)

```sh
# 1. Success beat: run the pass now; the check should flip GREEN in the dashboard within a minute.
sudo systemctl start ausmt-alert.service
systemctl status ausmt-alert.service --no-pager     # expect exit 0, "all checks OK -- sending success ping"

# 2. Fail ping + EMAIL: stop a service, run the pass, confirm the dashboard goes RED and the curator
#    gets the email; then restore and re-beat green.
docker compose -f compose.yaml ps                    # note portal is up
docker compose -f compose.yaml stop portal
sudo systemctl start ausmt-alert.service             # expect a non-zero exit + a ping to <url>/fail
#    -> the dashboard shows the failure body ("service portal: ...") and emails ben@auscope.org.au
docker compose -f compose.yaml start portal
sudo systemctl start ausmt-alert.service             # back to green
```

A backup that has never been *tested* is a hypothesis — so is an alert path that has never *fired*.
Do step 2.

#### Troubleshooting

| Symptom | Cause → fix |
| --- | --- |
| `alert.sh`: "ALERTING NOT CONFIGURED … no ping sent" (exit 0, or 1 when the alert itself could not judge a check) | `AUSMT_ALERT_URL` is unset/empty in the unit's `EnvironmentFile`. Create the external check and paste its ping URL into `deploy/.env` (above). Deliberate: the timer runs harmlessly until you do. |
| Dashboard shows the check **red / late** but the box is fine | The box could not reach the monitor (tailnet/DNS/outbound HTTPS blocked), or the timer is not running. Check `systemctl list-timers ausmt-alert.timer`, run `sudo systemctl start ausmt-alert.service` and read `journalctl -u ausmt-alert.service` — a "success ping … FAILED (curl error)" line means outbound HTTPS to the monitor is blocked. |
| Fail ping fires but names `services: … python … cannot parse` | `AUSMT_CODE_DIR` is unset/wrong (so `deploy/compose.yaml` is not found) or no `python3`/`python` is on the operator's PATH. Set `AUSMT_CODE_DIR` in `.env`; install python3. |
| Fail ping says `alert: <SETTING> is not a plain whole number` | The value in `deploy/.env` carries a comment, a unit or a sign. Leave digits only and move any comment to its own line. The next pass picks it up. |
| Fail ping says `alert: the <check> check could not run` | The check stopped or could not read its input. Run `journalctl -u ausmt-alert.service` for the error above the fail line, then look at the file it names. |
| Constant fail pings for `gw-runner` | The runner really is crash-looping (`docker compose --profile gateway ps` shows it `restarting`) — this is the alert working. Fix the runner (§4 "stuck at `SCANNED`" row: usually `PYTHONPATH`/`AUSMT_CODE_DIR`). |
| Fail pings for a **stale backup/reconcile** right after install | Expected until the first backup + reconcile pass has run. The backup line is `WARN`-class while `backups/` does not exist yet; it becomes a hard fail once the timer should have produced a snapshot. |

### Backups & restore

The backup story has three parts: **on-box snapshots** (`deploy/backup.sh` on a nightly timer),
an **off-box pull** to the operator's Mac (`deploy/scripts/pull-backup.sh` via a launchd agent), and a
**tested restore** (`deploy/scripts/restore-drill.sh`). Install the first, wire up the second, then run
the third — **a backup that has never been restored is a hypothesis, not a backup** (Invariant 10).

#### What is backed up — and what is deliberately NOT

`backup.sh` snapshots **only** the genuinely irreplaceable bytes on the box into
`$AUSMT_DATA_DIR/backups/<utc-ts>/`:

- `gateway/state/gateway.sqlite` → the **only** PII home and the audit trail (submitter PII,
  uploader-key **hashes**, the audit history). The single file nothing else can reconstruct.
  **Snapshotted CONSISTENTLY, not raw-copied** (WAL warning below).
- `gateway/state/reconcile-status.json` and any **other non-secret** file in the state dir — small
  operational metadata with no other copy.

What it **never** copies, and why:

- **`deploy/.env` → NEVER.** The submit/curator secrets are held **out of band in the operator's
  password manager**. A backup that copied `.env` would put live secrets into a snapshot tree the Mac
  then pulls over the tailnet — exactly the leak this design prevents. A name filter in `backup.sh`
  refuses `.env`, `*.key`, `*.pem`, `id_*`, `*secret*`, … from the state dir too, belt-and-braces.
- **`surveys-live/` → NEVER here.** It is a git checkout; **its backup is GitHub**. A local copy adds
  nothing a `git clone` cannot give back.
- **`site-data/` and `cache/` → NEVER.** They are **regenerable** with `make rebuild-data`. Not
  irreplaceable, so not archived.

> **WHY the DB must never go into `ausmt-surveys` (or any git repo).** The sqlite DB is the **PII
> containment boundary**. **CI clones the surveys repo**, so anything committed there is effectively
> public, and a PII leak into public git history is permanent. The DB backup therefore lands in a plain
> directory under the data root and is pulled off-box by `pull-backup.sh` — **never git**. Do not point
> any backup at a repo destination.

> **WAL WARNING.** `gateway/db.py` opens the DB in **WAL mode** (`PRAGMA journal_mode=WAL`). A raw file
> copy of a *live* WAL database can miss committed transactions still in the `-wal` sidecar, silently
> producing a torn snapshot. `backup.sh` copies the DB **through SQLite's online backup API**
> (`sqlite3 <db> ".backup <dest>"`), which is transactionally consistent even against a live writer.
> A host **`sqlite3` is therefore required** whenever a gateway DB exists — it is the one WAL-safe
> copier. There is **no docker/Python fallback** (an earlier one was removed 2026-07-10: it could not
> open a live WAL DB through a read-only mount, and could not write the operator-owned staging dir as
> the container uid — it failed both ways on the first real run). If `sqlite3` is missing, `backup.sh`
> refuses loudly rather than raw-copy; install it (`sudo apt-get install -y sqlite3`).

Retention: the newest **14** snapshot directories are kept on the box; `backups/latest` is a symlink to
the newest.

#### Ownership prep (one-time) — read this first

`backup.sh` runs as the **operator**, not as root or the gateway container. The state dir is uid
**10002**-owned with the shared group **10002** set `g+rwX,g+s` (the same one-time prep the reconcile
runbook describes — "Serve reconcile" step 0). The operator (`g3-i7`) must be **in group 10002**:

- **group-read** lets the operator read `gateway.sqlite`;
- **group-write** lets SQLite create the `-shm`/`-wal` sidecars it needs to *open* a WAL DB — opening a
  WAL DB writes to its directory even for a read, so `g+rwX` is required, not just `g+r`.

If this prep is missing, `backup.sh` fails **loudly and early** ("state dir is not readable … ownership
prep is missing") instead of producing a broken snapshot. Fix it before enabling the timer.

> **Watch item — sidecar perms after a compose recreation.** The `-shm`/`-wal` sidecars are minted
> **fresh** by the gateway whenever the container is recreated (`docker compose up -d` after an image
> bump). Depending on the gateway umask, the new sidecars may **drop the group-write bit** the
> operator's group-membership read path needs — so a backup that ran fine by hand can start failing on
> the next nightly. `backup.sh` now **preflights** this and dies naming the file with the fix
> (`sudo chmod g+rw <files>`), but the durable answer is to **re-check the first nightly run after any
> compose recreation** (or fix the gateway umask so new sidecars keep `g+rw`).

#### Install the nightly timer

Two one-time prerequisites first (both are preflighted by `backup.sh`, which now fails loudly and
early if either is missing — do them BEFORE the first `systemctl start`):

```sh
# 1. A host sqlite3 — the ONLY WAL-safe copier; there is no fallback. Without it `backup.sh` refuses.
sudo apt-get install -y sqlite3        # (dnf install -y sqlite / apk add sqlite / brew install sqlite)

# 2. Pre-create the backups dir owned by the OPERATOR. The data root (e.g. /srv/ausmt) is root-owned,
#    so backup.sh cannot mkdir the backups dir itself — without this the run dies at PUBLISH time,
#    AFTER a successful snapshot. Create it once (substitute the operator account for $USER if you run
#    this as a different user):
sudo install -d -o "$USER" -g "$(id -gn)" -m 0750 "$AUSMT_DATA_DIR/backups"
```

The timer then runs `backup.sh` once a day. Edit the `__PLACEHOLDER__` paths + `User=` in the
`.service` (exactly like the reconcile unit — systemd does not expand env vars in
`ExecStart`/`WorkingDirectory`, so they are literal sed placeholders), then install:

```sh
# In deploy/systemd/ausmt-backup.service, replace with YOUR absolute paths (the production box keeps
# the checkout under the operator's home, NOT /srv/ausmt/code — that path does not exist there):
#   __DEPLOY_DIR__ -> /home/<operator>/ausmt-code/deploy   __ENV_FILE__ -> /home/<operator>/ausmt-code/deploy/.env
# and set User= to the operator account. .env must define AUSMT_DATA_DIR.
sudo cp deploy/systemd/ausmt-backup.{service,timer} /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now ausmt-backup.timer
systemctl list-timers ausmt-backup.timer     # confirm the next run
sudo systemctl start ausmt-backup.service     # take one backup NOW to test
ls -l "$AUSMT_DATA_DIR/backups/"               # confirm a <utc-ts>/ dir + latest symlink appeared
```

Cron equivalent (if you are not on systemd):
`20 3 * * *  AUSMT_DATA_DIR=/srv/ausmt /home/<operator>/ausmt-code/deploy/backup.sh`

> **Watch item — a silently-failing nightly backup is exactly the kind of stall nobody notices.** The
> **Alerting** section's `ausmt-alert.timer` watches this for you: it fail-pings the curator if the
> newest snapshot is older than `AUSMT_ALERT_BACKUP_MAX_H` (26 h) **or** `systemctl is-failed
> ausmt-backup.service` reports the unit failed. Install alerting too, so a backup that quietly stops
> running does not go unnoticed until you need a restore.

#### Mac pull setup (off-box copy over the tailnet)

`pull-backup.sh` resolves `backups/latest` on the box over ssh, then rsyncs (scp fallback) that
snapshot into a local dir, pruning to the newest 30. Nothing Mac-specific lives in the script — the
macOS side is only the launchd wrapper. Config is env/flags; **no hostname is baked into git**.

Test it by hand first (over the tailnet, with your SSH key already set up):

```sh
AUSMT_BACKUP_REMOTE=op@ausmt-box:/srv/ausmt/backups \
AUSMT_BACKUP_DEST=$HOME/ausmt-backups \
  deploy/scripts/pull-backup.sh
ls -l $HOME/ausmt-backups/                     # a <utc-ts>/ dir with gateway.sqlite should appear
```

Then install the launchd agent so it runs daily:

```sh
# Edit deploy/launchd/com.ausmt.backup-pull.plist and replace every __PLACEHOLDER__:
#   __PULL_SCRIPT__ __REMOTE__ __DEST__ __LOG__ __HOUR__ __MINUTE__
cp deploy/launchd/com.ausmt.backup-pull.plist ~/Library/LaunchAgents/
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.ausmt.backup-pull.plist
# (older macOS: launchctl load ~/Library/LaunchAgents/com.ausmt.backup-pull.plist)
launchctl kickstart -k gui/$(id -u)/com.ausmt.backup-pull   # run once now to verify
launchctl print gui/$(id -u)/com.ausmt.backup-pull | grep -E 'state|last exit'  # confirm it ran clean
tail ~/Library/Logs/ausmt-backup-pull.log      # (whatever __LOG__ you set)
```

#### Restore drill (run after the first backup, then weekly on a timer)

`restore-drill.sh` proves a snapshot is restorable **without touching production**: it copies the DB to
a scratch temp, runs `PRAGMA integrity_check`, asserts the schema-v2 `uploader_keys` table exists, and
prints the table list + uploader_keys count + newest submission timestamp for you to eyeball.

```sh
AUSMT_BACKUP_DIR=/srv/ausmt/backups deploy/scripts/restore-drill.sh          # drills `latest`
deploy/scripts/restore-drill.sh /srv/ausmt/backups/20260708T032000Z          # or a specific snapshot
```

**Failure criterion:** the drill **exits non-zero with a loud message** if the DB is missing, cannot be
read, fails `integrity_check` (corrupt/torn snapshot), or is missing the `uploader_keys` table (a pre-v2 DB a
restore would lose curator keys from). A zero exit + a sane eyeball report is the only "PASS". The drill
writes its verdict to `backups/latest-drill.json`, the only thing the alert reads. The record is about the
snapshot that `latest` names: a drill of any other snapshot prints its verdict and leaves the record
alone. The record goes to the backups folder that is configured (`AUSMT_BACKUP_DIR`, else
`AUSMT_DATA_DIR`) or that holds the snapshot, never to another folder that only has a link called
`latest`. Two runs exit non-zero and record nothing, because the snapshot was not judged: one stopped by a
signal (HUP, INT, QUIT or TERM), and one that cannot copy the DB into its scratch folder (`$TMPDIR`, else `/tmp`).

When the drill cannot write the record it says so. The exit status then depends on how you ran it:

- **With no argument** the drill answers for the box, so it exits non-zero, even when every check passed.
- **Given a snapshot** the drill answers for that snapshot, so it exits by the verdict of the checks
  alone. The workbench restore below runs it this way: a sound snapshot can be restored on a box where the
  backups folder cannot be written.

**How often:** weekly, from `ausmt-drill.timer`. The alert wants a pass less than 8 days old
(`AUSMT_ALERT_DRILL_MAX_H`, default 192 hours), so one drill run by hand quiets it for 8 days only.
Install the timer once the first backup exists:

```sh
# 1. Copy both units.
sudo cp deploy/systemd/ausmt-drill.{service,timer} /etc/systemd/system/
# 2. Replace the placeholders in BOTH files with YOUR absolute paths, and set User= to the operator
#    account that runs backup.sh. .env must define AUSMT_DATA_DIR.
sudo sed -i \
  -e 's#__DEPLOY_DIR__#/home/YOUR_OPERATOR_USER/ausmt-code/deploy#g' \
  -e 's#__ENV_FILE__#/home/YOUR_OPERATOR_USER/ausmt-code/deploy/.env#g' \
  /etc/systemd/system/ausmt-drill.service /etc/systemd/system/ausmt-drill.timer
sudo sed -i 's#^User=ausmt#User=YOUR_OPERATOR_USER#' /etc/systemd/system/ausmt-drill.service
sudo systemctl daemon-reload
# 3. Run one drill now and read its verdict. Go on only when the journal shows PASS.
sudo systemctl start ausmt-drill.service
journalctl -u ausmt-drill.service -n 40 --no-pager
# 4. Enable the TIMER only. Never enable the service: that would run a drill at every boot.
sudo systemctl enable --now ausmt-drill.timer
systemctl list-timers ausmt-drill.timer          # confirm the next run
```

#### Restore from the curator workbench

A curator can ask for a restore on the Serve state page. The actions agent
(`deploy/scripts/actions.sh`, run by `ausmt-actions.timer` as the operator) then:

1. stops the gateway and drills the chosen snapshot. A failed drill, or one that could not run, ends
   the restore with the live database untouched and the gateway started again;
2. moves the live database and its `-wal`/`-shm` sidecars into
   `gateway/state/replaced-db/<utc-ts>/`;
3. puts a copy of the snapshot in place, with the gateway's group and a group-writable mode. The copy
   belongs to the operator, so the gateway reads and writes it through its group. The agent takes the
   group from `deploy/docker/gateway.Dockerfile` and the mode from the umask in
   `deploy/docker/gateway-entrypoint.sh`: group 10002, mode `0664`;
4. starts a new gateway container and waits up to 180 seconds for its healthcheck to pass.

`gateway/state/actions-audit.log` records `ok` only if step 4 passes. Any other end is recorded as
`failed` or `refused`, with the reason. `drill FAILED` means the drill judged against the snapshot.
`drill could not run` means it ended without judging the snapshot, for example because the scratch
folder is full or missing, or the host has no `sqlite3`: put that right and ask for the restore again. Either way
`journalctl -u ausmt-actions.service` shows what the drill said. The operator must be in group 10002 (**Ownership prep** above),
and `docker compose up` must accept `--wait` and `--wait-timeout`.

After a failed health check the restored database stays in place. To return to the replaced one, take
`<utc-ts>` from the audit line and run:

```sh
cd "$AUSMT_CODE_DIR/deploy"
docker compose -f compose.yaml --profile gateway stop gateway
STATE="${AUSMT_DATA_DIR:?}/gateway/state"
ls -l "$STATE/replaced-db/<utc-ts>/"          # must list gateway.sqlite before you go on
rm -f "$STATE/gateway.sqlite" "$STATE/gateway.sqlite-wal" "$STATE/gateway.sqlite-shm"
mv "$STATE/replaced-db/<utc-ts>/"gateway.sqlite* "$STATE/"
docker compose -f compose.yaml --profile gateway up -d gateway
```

Nothing deletes the `replaced-db/` folders, and the backup does not copy them. Each holds submitter
personal data, so delete it once you are sure the restore is good.

#### Real RESTORE procedure (when you actually need it)

1. **Stop the gateway** so nothing writes the DB mid-restore:
   `docker compose -f compose.yaml --profile gateway down`.
2. **Pick a snapshot** (`/srv/ausmt/backups/latest/` or an older `<utc-ts>/`) and, if you are unsure it
   is good, **drill it first** (above).
3. **Restore the DB.** Delete any stale WAL sidecars so SQLite does not replay an old `-wal` over the
   restored file, then copy the snapshot's DB in:
   ```sh
   rm -f /srv/ausmt/gateway/state/gateway.sqlite-wal /srv/ausmt/gateway/state/gateway.sqlite-shm
   cp /srv/ausmt/backups/latest/gateway.sqlite /srv/ausmt/gateway/state/gateway.sqlite
   chown 10002:10002 /srv/ausmt/gateway/state/gateway.sqlite
   ```
4. **Restore `deploy/.env`** from your **password manager** (it is not, and must never be, in any
   backup). Restore `surveys-live/` by `git clone` if it was lost (GitHub is its backup).
5. **Rebuild the served products** — regenerable, not in the backup by design:
   `export AUSMT_DATA_DIR=/srv/ausmt; make rebuild-data`.
6. **Bring it back up** (`docker compose ... up -d`) and `make smoke`. Confirm the status of a known
   prior submission resolves — that proves the DB restore, not just the file copy.

Note the gateway's own recovery property still holds: **directories are ground truth, the DB is the
index** — lose only the sqlite state and the pipeline recovers by rescanning the on-disk trees
(README §3), so the DB backup mainly protects the **PII + audit history**, which rescanning cannot
reconstruct.

#### Troubleshooting

| Symptom | Cause → fix |
| --- | --- |
| `backup.sh`: "state dir is not readable … ownership prep is missing" | The operator is not in group 10002, or the state dir lacks `g+rX`. Run the one-time **ownership prep** above. |
| `backup.sh`: "host sqlite3 not found … refusing to raw-copy a live WAL DB" | No WAL-safe path. Install `sqlite3` on the host (`sudo apt-get install -y sqlite3`) — it is the ONLY WAL-safe copier and there is **no fallback**. Never work around this by raw-copying the DB. |
| `backup.sh`: "WAL sidecar(s) not writable … `sudo chmod g+rw`" | A `docker compose up -d` **recreation** minted fresh `-shm`/`-wal` sidecars that dropped the group-write bit the operator's read path needs. Run the printed `sudo chmod g+rw <files>` (or fix the gateway umask so new sidecars keep `g+rw`). **Re-check the first nightly run after any compose recreation.** |
| `backup.sh`: "backups dir does not exist and its parent is not writable … `sudo install -d`" | The backups dir was never pre-created and its parent (the data root) is root-owned, so `backup.sh` cannot create it. Run the printed `sudo install -d -o <operator> … -m 0750 <dir>` (the install-runbook prerequisite). |
| `pull-backup.sh`: "could not resolve 'latest' … remote unreachable" | The tailnet is down, SSH auth failed, or no backup has run yet (`backups/latest` missing). Check `tailscale status`, your SSH key, and `systemctl list-timers ausmt-backup.timer` on the box. |
| `restore-drill.sh`: "integrity_check did NOT return ok" | The snapshot is **corrupt** — it would not restore. Check `backup.sh` used the WAL-safe `.backup` (host `sqlite3` present?), then re-take and re-drill. Do not rely on that snapshot. |
| Audit log: `failed: gateway did not report healthy` after a workbench restore | The new container did not pass its healthcheck in time, or compose refused the command. Read `docker compose --profile gateway logs gateway` and `journalctl -u ausmt-actions.service`. The audit line names the folder that holds the replaced database; put it back as in "Restore from the curator workbench". |
| `restore-drill.sh`: "the uploader_keys table is MISSING (schema < v2)" | The DB predates curator-managed keys. Back up from a v2 gateway, or migrate first. |

---

### Usage analytics (C45)

AusMT records anonymous, aggregate usage — **downloads by survey / station / format**, **portal
visits**, and **downloads/visits by country** — for AuScope reporting and custodian conversations
("your survey was downloaded N times from M countries"). It is deliberately **not** ad-tech: no
cookies, no cross-site tracking, no per-user identity.

**How it works.** The portal container's Caddy writes a privacy-preserving access log (client IP
**masked at write time** — IPv4 → /24, IPv6 → /48 — so a full address never touches disk; the log
block ships in `deploy/docker/caddy/Caddyfile`). A daily host timer runs a stdlib-Python aggregator
(`deploy/scripts/aggregate_stats.py`) that folds each **complete** day of the log into a cumulative
`stats.json` in the gateway state dir, then the curator **Usage** page
(`/gateway/curator/analytics`) renders it. `stats.json` carries **aggregates only** — counts and a
daily series — **never an address (masked or not) and never a user-agent**.

> **What it cannot report.** Per-station / per-survey *page views* are **not** server-countable: the
> portal is a hash-routed SPA that loads the corpus once and renders every station/survey view
> client-side with zero per-navigation request. The Usage page reports **downloads** (a real server
> request) and **whole-portal visits** (one `catalogue.json` fetch per SPA boot) — honestly, not page
> views. Per-dataset views would need a first-party beacon, a separate future decision.

**Raw-log retention.** The access log is Caddy's own rolled file with a **~7-day retention**
(`roll_keep_for 168h` in the Caddyfile) — the tail exists only for debugging. The aggregator runs
daily and the raw lines are **not** the database: once a day is folded into `stats.json` its log is no
longer needed and is never read again. That is why a day closes only when its logs are there.

#### How long a day waits for its logs

A day closes when every input is present: the log dir, the box's own log, every log file that can hold
its lines (a damaged `.json.gz` archive counts as missing), the served `manifest.json` and, where
`AUSMT_FRONTDOOR_LOG_REMOTE` is set, the front-door log and a good pull that **began after the day ended**
(00:00 UTC). A pull is good only when the front door still offers its live `access-frontdoor.json`, which
it does on the quietest day; a pull that finds no such file fails. Otherwise the day stays open, the days
after it stay open too, and the first pass that has the logs counts them all in full.

| What is missing | What happens |
| --- | --- |
| One night's pull | The pass writes nothing and exits 1. The next pass, or one you start by hand after a good pull, closes the day. No figure changes. |
| An input, for days | Each day waits until the pass **six days after it**, then closes on the lines that did arrive. Its date goes into `incomplete_days` in `stats.json`, its figures stay short for good, and the journal says `SHORT`. One day closes per pass, except that all the days a week old or more close at once: the front door has deleted their rolls and the pulled copies are due to expire. While no log has been written for two days (a wrong clock, or a host just back) even those close one per pass. |
| Every pull for more than seven days (a host that was switched off) | The front door deleted rolls that nobody pulled. The next good pull records which days that touches, and the pass after it counts what is left of them, lists them in `incomplete_days` and exits 1 once. The later days are counted in full. |
| Any input, on a first run (no `stats.json` yet) | Every day stays open with no limit. Pulled copies still expire on time, so after a week the history starts later than the logs did. |
| Every log file (no log dir, an unmounted disk) | Days stay open with no limit: there is nothing to count, and waiting loses nothing. |
| The statistics file itself is damaged | Nothing closes and `stats.json` is left alone. After seven nights or more of this, logs that were never counted have been deleted for age: the first good pass lists the days that touches in `incomplete_days` and exits 1 once. See [When the statistics job fails](#when-the-statistics-job-fails). |

The limit is six days because the front door deletes its rolls after seven. When
`AUSMT_STATS_LOG_RETAIN_DAYS` is shorter than six, that number of days is the limit, so an open day never
keeps a pulled log copy past its stated retention.

A pass that counts nothing still lets pulled copies go for age. It first records how far back logs may be
gone, in `gateway/state/stats-aged-out.json`: the last day a week old, or as old as a shorter
`AUSMT_STATS_LOG_RETAIN_DAYS`. A day up to that date that is still open is listed in `incomplete_days` when
it closes, even if its logs turn out to be there. If the record cannot be written, no copy is removed. Do not
delete the file; one that cannot be read counts as a loss for every open day that is old enough.

`incomplete_days` lists what the job can tell. It cannot tell a front door that has stopped writing to its
live log from a quiet one, and after a pull with no earlier record it lists every open day more than a week
old, even one that lost nothing. The box's own log keeps five rolls: if it rolls more than five times
while a day is open, or the job does not run at all for more than a week (a stopped timer, an `aborted`
pass every night) while the web server does, the oldest lines go before they are counted and no day is
listed. A pull that dies after it copies a new
roll and before it replaces the live log leaves the same lines in two files; a fold that comes before the
next good pull may count them twice.

On a box with no recorded pull yet (the first night after an update, or a new curation host), run the
pull once by hand before the fold: `sudo systemctl start ausmt-frontdoor-logs.service`. Otherwise the
first fold may hold one day open and the alert may go red until the next pass. That first pull has no
earlier one to compare with, so any day still open from more than a week before it is listed as short.

While a day is open the Usage page shows the last closed day's figures, and marks itself stale after two
days. The alert is red the whole time.

The front-door copies the box pulls (`access-frontdoor-*`: the timestamped rolls in `.json` or
`.json.gz`, and any renamed retired-host copy) expire on the box on the same retention. After
`stats.json` has been written, the fold removes such a copy when it is a regular file whose
modification time is more than `AUSMT_STATS_LOG_RETAIN_DAYS` days before the run (default 7; 0
disables; an invalid value reads as 7) and is also before 00:00 UTC of the day after the fold
watermark, so a copy that may hold an uncounted line stays. A pass that closes nothing, or refuses a
damaged `stats.json`, goes by the age alone, so waiting never keeps a copy longer. A job that stops
earlier than that (no state dir, a full disk) removes nothing until it is repaired, and copies that hold
uncounted lines stay while a backlog waits for the first log in two days. The live
`access-frontdoor.json`, the box's own `access.json` and its rolls, symbolic links and directories are
never removed. The journal line reports `logs_expired=` and, when a removal failed,
`logs_expire_failed=`, with no file name, and the job exits 1. A non-zero failure count means the account
the fold runs as cannot remove files in the log dir; give it write access to that dir. A copy the serve host still
holds can be pulled again and expires at the next fold; its lines are not counted twice, because the
fold never re-reads a day behind its watermark.

**Rolled files stay plain JSON** (`roll_uncompressed`, set in both Caddyfiles). Caddy gzips a rolled
log by default, and both consumers key on the plain `.json` name: the fold globs `access*.json` and the
front-door pull filters on `access-frontdoor*.json`. A gzipped roll would therefore be read by neither,
and that is a lost day rather than a late one, because the fold advances its watermark past a day
whether or not it saw any lines for it. For the transition window (and for an archive recovered by
hand) the aggregator also reads `access*.json.gz`, and the front-door pull also includes that family.

#### What the fold records (funding detail)

Everything below is derived from what the fold already reads: the request **path**, the **masked**
network, and the response **size**. No beacon exists, no user-agent is inspected for reporting, and no
per-page view is countable (see the caveat above). There is exactly **one** thing the portal puts
*into* the log rather than the fold reading out of it, and it is the bulk-export label in the table
below: a query flag on file requests the portal was making anyway.

| Breakdown | How it is derived |
| --- | --- |
| Downloads **by survey**, count + volume | The manifest reverse map. A whole-survey bundle is credited to its own survey, so the figure is everything served for that survey however it was fetched. |
| **Files vs bundles, per survey** | The same manifest kind, counted per survey rather than only globally, so "was this survey pulled station by station or taken whole" is answerable for one named survey. Forward-only: a survey split on none of its downloads reads *"not measured"*, never `0 / 0`. |
| **Format** split (`edi` / `emtfxml` / `mth5` / the bundle zips) | The manifest row's `format`, counted cumulatively, per day and per month. |
| **Single-station file vs whole-survey bundle** | The manifest row's kind (`files[]` vs `bundles[]`). |
| **API requests** | Fetches of the four documented machine-readable entry points the portal's own JavaScript never fetches: `/data/products/manifest.json`, `/data/mtcat.json`, `/data/mtcat.schema.json` (the `$id` every validator resolves) and `/data/stations.geojson` (the vector layer a GIS opens from the URL). A **path class**. Four is a count of **documents, not URLs**: where a document is also served under `/data/products/`, that advertised mirror counts as the same entry point, so a reader who used the mirror is not lost. It is an **upper bound**: the mtcat link is in every page footer, so a human click lands here too. `/data/catalogue.json` stays the visit proxy and `/data/manifest.json` (the SPA's own boot fetch) is deliberately excluded. |
| **Client class** | The user-agent resolves to crawler, scripted or browser, read transiently and never stored. Crawlers are excluded from every figure. **Scripted** clients (curl, wget, python-requests, and anything sending no user-agent) are **counted**, and their share of downloads is reported: those are the clients the published API examples hand people, so classing them as robots hid scientific use. |
| **Bulk map exports** | `portal/src/exports.js` appends `sel=bulk` to each file request its **three selection exports** issue (the EDI, EMTF XML and MTH5 zips over a map selection), and nothing else in the portal does; the drawer's single-station downloads stay unlabelled, which is what makes an unlabelled fetch mean *single*. The flag says an archive was taken, not which format was in it: the bulk figure sums all three flows, and stats.json holds no cross-tab that would separate them. The by-format breakdown covers every download, labelled and unlabelled alike, so it is an independent total, not the split of the bulk figure. The fold reads the flag from the **raw** line, before the query strip that produces the attribution path, so a labelled and an unlabelled fetch of the same file still de-duplicate to one download (bulk if **any** of that day's requests for it carried the label). Reported as a file count plus an **event proxy**: distinct masked networks that took at least one labelled download that day, summed into the month. That is a floor, not a count of actions. When the fold upgrades a `stats.json` that predates the split it stamps `select_since` at the day after that file's watermark, so the Usage page names the day the split begins instead of describing it; a box whose first-ever fold already had the split records no stamp, because nothing predates it. |
| **Download counting** | A download counts **once per day per masked network per file**, and admits status 200 or 206. One save action can log two requests (the browser cancels on the download header, its download manager refetches) and a resumed transfer logs one request per range. Every request's **bytes still sum**, so the volume covers what was actually served. |
| **Release-tier bundles** | `/data/releases/<tag>/bundles/<file>` counts as a download and attributes to its survey by bundle filename against the live manifest. The frozen citable copy keeps its own row; the release metadata JSONs are not counted. |
| **Distinct networks** per day | The count of distinct masked networks (the /24 or /48 the edge already wrote) seen that day. The addresses live in memory for the one run that folds the day; only the integer is written. One network can be a whole institution, so read it as reach, not as people. |
| **Downloads by collection** | The `collection_id` the served `mtcat.json` gives a survey (AusLAMP and its siblings), joined on the bundle **slug** first and the survey title second. A collection total is the sum of its member surveys. Optional: no served `mtcat.json`, no collection dimension, no zero. |
| **Requests by country, split by class** | Beside the combined per-country request count, the same four-way breakdown the state table carries: downloads, visits, API requests and volume per country. Needs no state table (the country lookup is the fold's own). It lives at the **cumulative and monthly grains only**, like the state breakdown and for the same reason: a named country on a named day is the smaller cell. Forward-only, so a country counted before it existed reads *"not measured"*. |
| **Time-series hand-offs** | The front door's `/go/ts/<survey>/<station>/<level>` route answers **302** with the NCI THREDDS URL for that file, and that redirect is the only trace the request leaves here (it is terminal at the front door and never reaches the box). Counted as **requests, never completed transfers**: AusMT hands the reader off and never learns whether a byte moved, and the Usage page says so. The **bytes and the destination host come from the served `ts_access.json`**, joined on the route path, because the log can supply neither - a 302's `size` is the redirect body and its `Location` is not logged. The query is stripped before the join, exactly as the front door strips it before its own lookup. Admits 302 alone; a 404 on one of these paths is the route table refusing to resolve, which is how suppression works, and is not a hand-off. A route the served index no longer publishes counts in the family's **own** unattributed bucket with no bytes: that is table-versus-data drift, and it is why the deploy order puts the table out first. `by_survey` is keyed on the survey **slug**, the segment the published route carries. |
| **Monthly rollups** | Each calendar month is accumulated as its days fold, never recomputed from the daily tail. |

**Aggregate retention (separate from the raw log).** Daily rows are a rolling **184-day** window
(about six months; `AUSMT_STATS_DAILY_KEEP`, in days). Monthly rollup rows are kept **indefinitely**:
they are tiny pure-count records with no address, path or identity in them, and they are what makes year-over-year
funding reporting possible. Pruning a day never loses the month it belonged to.

**The daily aggregate archive.** Beside `stats.json`, the fold appends one JSON line per newly folded
day to `${AUSMT_DATA_DIR}/gateway/state/daily_archive.jsonl` (override with
`AUSMT_STATS_DAILY_ARCHIVE`). It is the durable day-grain record: the raw log rotates in a week and
the daily rows roll off after about six months, so without it any question finer than a month becomes
unanswerable, and unanswerable retroactively.

| Property | Value |
| --- | --- |
| Location | `${AUSMT_DATA_DIR}/gateway/state/daily_archive.jsonl`: the **gateway state dir**, deliberately outside `site-data/`, so nothing can serve it |
| Contents | Pure counts for one day: downloads, visits, API requests, distinct networks, bulk-export events, volume, unattributed, and the by-format / by-kind / by-client / by-select / by-survey (with its file/bundle split) / by-dataset / by-collection maps, plus the served build id when the tree carries one. Sparse at the row level: only touched datasets and surveys are written, while inside a written row the class splits (files/bundles, single/bulk) keep their zeros so each split sums to its row's downloads |
| Never | No country, no state, no address, no user-agent, and no per-network datum beyond the scalar count. **No geography below the monthly grain, retained or rendered** |
| Retention | Indefinite. Never pruned, never rewritten, append-only, one line per day, written after `stats.json` lands so a failed fold cannot duplicate a day |
| Mode | A file the fold creates is `0664`, so the state dir's group can keep appending. An existing file keeps its mode, and it must be writable by the account the fold runs as, or every append fails |
| Read by | **Nothing.** No gateway route, no render path, no export. A pin in `deploy/tests` fails the lane if a gateway source ever names it. The curator Usage page reads only one count-free date about it, `archive_through`, from `stats.json`, never the file |
| Backups | **Include it.** `backup.sh` copies every non-secret flat file in the state dir, so it rides along already, but verify it is in your snapshots, because it is the one file there whose loss is permanent: once the logs have rotated, nothing can rebuild it. The snapshot scheme keeps 14 copies, so the archive is duplicated into each; at roughly a hundred bytes per active dataset per day that stays trivial for years, but it is the one state file that only grows |

A write failure is warned about on stderr and does **not** break the fold: `stats.json` still lands,
the job exits 1 so that the alert shows it, and the journal line reports `archived_days=`, the number of day lines that actually landed in the
archive (0 on a failed append, with the path named on stderr), alongside `files_skipped=`, the number of log files the
glob matched but could not open, each one named on stderr. `files_skipped` is not cosmetic: on
2026-07-30 the box's `access.json` was `root:root 0600`, every open failed silently, and the fold ran
for days on the shipped front-door file alone while writing a complete-looking `stats.json`. Such a
file now holds the day open. The one exception is a file last written before the oldest open day: it
can hold no line of that day, so it is named and counted there and holds nothing.

**How far the archive reaches.** The fold records `archive_through` in `stats.json`: the last fold
watermark the archive is known to hold. It moves to the new watermark only when every newly folded
day landed in the file, or when a run had no day to append and the archive was already current. A
failed append leaves it where it was, so the curator Usage page warns that the permanent record
has fallen behind. The journal line carries the same date as `archive_through=` (`none` when it has
never been recorded). The archive is behind when that date is earlier than the `folded up to` date
beside it, usually with `archived_days=0` and a `could not append` note on stderr. The usual cause is
a file the fold account cannot write, for example one created by another account. Restore the fold
account's write access to the file (owner or group write) without rewriting its bytes; the next
nightly fold appends again and moves the date. Days folded while the archive was behind are not
backfilled.

**Export.** The Usage page header offers *Download CSV*: `analytics.csv` (one row per retained
month), `analytics-surveys.csv` (one row per month and survey, with volume and the file/bundle split)
and `analytics-countries.csv` (one row per month and country). All three are read-only,
session-gated, and generated from the same `stats.json` the page renders. When an Australian state
breakdown exists (below), `analytics.csv` also gains `au_requests` and one `state_*` column per state
seen; the `state_*` columns of every row sum to that row's `au_requests` exactly, so a report built
from the file cannot carry a silent Australian undercount.

**`analytics-countries.csv`.** Columns are `month, country, requests, downloads, visits, api,
download_bytes, geo_days`. `requests` is the combined figure (downloads + visits + API) the country
table renders and the one the `state_*` columns of `analytics.csv` reconcile against; the four
columns after it split those same requests and are **forward-only**, so a (month, country) folded
before they existed exports four **empty** cells rather than four zeroes. `geo_days` rides every row
because it is what makes the rest of the row readable: country counting is forward-only, so a month
can hold a full download figure beside one day's worth of countries. Read it against `active_days` in
`analytics.csv` before quoting a country figure for a month.

**Coverage columns in `analytics.csv`.** Four columns state coverage rather than counts:
`active_days` (days folded into the month), `days_without_detail` (how many of those predate the
detailed dimensions), `detail_days` (how many were folded under the current counting rules) and
`geo_days` (how many actually contributed a country). Read `geo_days` beside `active_days` before
quoting `au_requests`: country counting is forward-only, so a month can hold a full download figure
and one day's worth of countries. The `state_*` columns still reconcile to `au_requests` exactly in
that case, which makes the row look self-consistent while under-reporting the month. `geo_days` is
what makes that visible in the file itself rather than in prose beside it.

There are **two** forward-only starting points, not one, and `detail_days` marks the later of them:
the client split, the within-day download de-duplication, the country count for API requests, the
per-survey country counts and the monthly network peak all began well after the detailed dimensions
`days_without_detail` refers to. Where a month has no day folded under the current rules, its
`geo_days`, `networks_peak`, `downloads_browser` and `downloads_scripted` cells are **left empty**
rather than written as `0` (and so are the `countries`, `files` and `bundles` cells of
`analytics-surveys.csv`, and the four detail columns of `analytics-countries.csv`): every
spreadsheet and dataframe reads an empty cell as missing and a zero as measured, and this file is the
one a funding report is built from.

**Upgrading an existing box.** The aggregator reads an older `stats.json` tolerantly and upgrades it in
place on the next fold; there is no migration step and nothing to run by hand. Every existing total,
format count and dataset row carries forward; the new dimensions simply begin accruing. Monthly
rollups are seeded from the daily rows already present (downloads and visits only, marked as such),
and `detail_since` records the day the detailed breakdown actually begins so the page can say which
months carry partial detail rather than showing a partial figure as if it were complete. **No earlier
month is invented.**

#### Country resolution — the db-ip CSV (operator chore)

Country is resolved from the masked address with the **db-ip.com "IP to Country Lite"** dataset —
**CC-BY-4.0, no account, no licence key** — read directly by a stdlib bisect (no `maxminddb`, no
`geoipupdate`, no MaxMind EULA). **A missing or unreadable CSV is not fatal**: every country simply
resolves to `unknown` and the aggregator still completes.

```sh
# One-time: create the dir and drop the monthly CSV in (download from
#   https://db-ip.com/db/download/ip-to-country-lite  — the CSV edition, CC-BY-4.0).
# Attribution is REQUIRED by CC-BY: it is carried in docs/ (introduction/usage-analytics.md).
mkdir -p "$AUSMT_DATA_DIR/geoip"
mv ~/Downloads/dbip-country-lite-*.csv "$AUSMT_DATA_DIR/geoip/dbip-country-lite.csv"

# Monthly refresh: replace the same file. Stale data drifts slowly (countries rarely move), so a
# late refresh degrades gracefully rather than breaking anything. Override the path in .env with
# AUSMT_STATS_DBIP_CSV if you keep it elsewhere.
```

The CSV format is `start_ip,end_ip,country_code` per line (IPv4 and IPv6 ranges in one file) — exactly
what db-ip's Lite CSV ships. A small **fixture** CSV lives at
`deploy/tests/fixtures/dbip-country-lite.sample.csv` for the tests; **do not** use it in production.

#### Australian state resolution: the compact state table (optional operator chore)

The state card of the Usage page can also show **Australian visits by state**
(NSW / VIC / QLD / SA / WA / TAS / NT / ACT). This is **entirely optional**: with no state table in
place the fold is country-only, silently, and the card reads *"Not measured yet."*

**State, and deliberately not city.** The address behind these counts is masked at the edge to a /24
(IPv4) or /48 (IPv6) *before it is written*. A /24 does not place a request in a city reliably
(carrier and CGNAT pools routinely serve a whole state from one prefix), and in a research community
this small a city-level cell is quasi-identifying ("3 downloads from Hobart" names a group). State is
the finest grain that is both defensible from a /24 and non-identifying here. **Do not "improve" this
to cities.** The rationale is repeated in the aggregator, the prep script, the Usage page notes and
`docs/docs/introduction/usage-analytics.md` for exactly that reason.

The state table is **derived** from db-ip's larger **"IP to City Lite"** CSV (same CC-BY-4.0 terms, no
account, no licence key). The big city CSV is never kept: a prep script reads it once and writes a
small AU-only table (a few MB), and you delete the download.

```sh
# One-time, then monthly if you want the breakdown to stay current. Download the CSV edition of
#   https://db-ip.com/db/download/ip-to-city-lite   (CC-BY-4.0; .csv.gz is read directly).
mkdir -p "$AUSMT_DATA_DIR/geoip"
python3 deploy/scripts/prep_au_states.py ~/Downloads/dbip-city-lite-*.csv.gz \
  --out "$AUSMT_DATA_DIR/geoip/dbip-au-states.csv"
rm ~/Downloads/dbip-city-lite-*.csv.gz     # the source is not needed again

# Override the destination in .env with AUSMT_STATS_AU_STATES_CSV if you keep it elsewhere.
```

The script prints how many source rows it read, how many were Australian, and how big the emitted
table is. Unlike the daily aggregator it **fails loudly and non-zero** on a useless input (wrong
dataset, unreadable file) and writes nothing rather than leaving an empty table behind. An empty
table would degrade every Australian request to `unattributed` and look like a geolocation fault
instead of an operator one.

The emitted format is `start_ip,end_ip,state_code` per line, behind a comment header carrying the
db-ip attribution. **Staleness is acceptable**: networks change state rarely, so a late refresh
degrades gracefully. A small **fixture** table lives at `deploy/tests/fixtures/dbip-au-states.sample.csv`
for the tests; **do not** use it in production.

**Forward-only, like every other dimension here.** Days folded before the table was in place carry no
state data at all and are never backfilled (the raw logs are long gone). In `analytics.csv` that
residue has its own column (`state_not_counted`) rather than letting the state columns imply they
account for every Australian request. An AU prefix the table does not cover is counted in its own
`state_unattributed` column, never dropped, so the state columns always add up to `au_requests`
exactly. The Usage page shows visits by state, with one *"Not placed in a state"* row for both and an
Australia total equal to the Australian visits on the countries card.

#### Network types: the network-type table (monthly operator chore)

The network-type request label is looked up in a compact table at
`$AUSMT_DATA_DIR/geoip/nettype.csv`, built by `deploy/scripts/prep_nettype.py` from downloaded
sources. The script is stdlib only and makes no network call; you download the sources yourself, in a
scratch directory outside `$AUSMT_DATA_DIR`, and delete them afterwards. The table is never committed,
served or exported.

The default build is **hosting only**, from the X4BNet `lists_vpn` datacenter lists, which are
built in part from IPLocate.io data (CC BY-SA 4.0). Every row is then `hosting`, and every other
network reads unknown. The full build adds the iptoasn.com prefix table (PDDL) and a PeeringDB net
table, and is used only once the PeeringDB terms have been settled for this use.

**The publisher's repository states no licence for these lists.** Whether to use them is the owner's
decision. Until a table is built every network reads unknown, and the other labels work without it.
The lists are on the repository's default branch, `main`, at `output/datacenter/ipv4.txt` and
`output/datacenter/ipv6.txt`.

```sh
tmp=$(mktemp -d)
# Download into "$tmp", from the X4BNet lists_vpn repository on branch main:
#   output/datacenter/ipv4.txt and output/datacenter/ipv6.txt. Note the date of its last commit.
python3 deploy/scripts/prep_nettype.py \
  --x4bnet-v4 "$tmp/ipv4.txt" --x4bnet-v6 "$tmp/ipv6.txt" --x4bnet-date YYYY-MM-DD \
  --out "$AUSMT_DATA_DIR/geoip/nettype.csv"
rm -rf "$tmp"
```

For the full build, also download the iptoasn.com combined table (`.tsv` or `.tsv.gz`) and the
PeeringDB `net` table as JSON into `"$tmp"`, and add
`--asn-table "$tmp/ip2asn-combined.tsv.gz" --asn-date YYYY-MM-DD --peeringdb "$tmp/net.json"
--peeringdb-date YYYY-MM-DD`. The two go together; either alone is refused.

The script widens every range to /24 (IPv4) or /48 (IPv6), resolves overlaps (hosting first, then
education and research, access provider, other), and writes sorted, disjoint
`start_ip,end_ip,type` rows behind a header that names the build date, the oldest source date and
the sources, followed by the attribution lines. No AS number,
organisation name or domain from the sources is written. It **refuses and writes nothing** when an
input is unreadable, when the X4BNet IPv4 list holds fewer than 1000 valid CIDRs, when the PeeringDB
table holds fewer than 5000 net records (`--min-peeringdb-records` overrides), or when any input
sits inside the output's directory. Repeat the chore monthly
beside the db-ip refresh.

The fold opens the table only while labels are on (`AUSMT_STATS_NETTYPE_CSV` in `.env` overrides the
path). It judges the table by the `oldest_source` date in its header, never by the build date: older
than `AUSMT_STATS_NETTYPE_MAX_AGE_DAYS` (default 45) the table is `stale` and every request reads
unknown network; older than half that, it is still used and the journal says `nettype=aging`, which
is the prompt to refresh. A missing, unreadable or unheadered table also reads unknown, and a row
whose type is not one of the four is skipped. Each labelled month counts the days it had a usable
table (`nettype_days`) and the days that table was a full build (`nettype_full_days`).

#### Install the daily timer

```sh
# 1. Make sure deploy/.env has AUSMT_DATA_DIR (+ AUSMT_CODE_DIR) — the timer reads them via
#    EnvironmentFile, NOT your shell profile. The gateway state dir must already be group-writable to
#    the operator (the same ownership prep the reconcile/backup units need — see "Serve reconcile").
# 2. Copy the units and edit the placeholders (exactly like the alert/backup units):
sudo cp deploy/systemd/ausmt-stats.{service,timer} /etc/systemd/system/
# In deploy/systemd/ausmt-stats.service, replace with YOUR absolute paths:
#   __DEPLOY_DIR__ -> /home/<operator>/ausmt-code/deploy   __ENV_FILE__ -> /home/<operator>/ausmt-code/deploy/.env
# and set User= to the operator account (the same one that runs docker compose / backup.sh; NOT root).
sudo systemctl daemon-reload
sudo systemctl enable --now ausmt-stats.timer
systemctl list-timers ausmt-stats.timer          # confirm the next run (daily, 03:35 UTC + jitter)
sudo systemctl start ausmt-frontdoor-logs.service # only where front-door logs are pulled: a day needs a pull
sudo systemctl start ausmt-stats.service         # fold once NOW to test -> writes gateway/state/stats.json
```

#### When the statistics job fails

The job exits 1 whenever it could not close every finished day with all of its logs, or could not finish
its own work. systemd then marks `ausmt-stats.service` **failed**: `systemctl status ausmt-stats.service`
shows it, the alert sends `usage-stats: systemd reports ausmt-stats.service FAILED` within 15 minutes,
and both stay red until a pass succeeds. The timer still fires the next night. Read the reason first:

```sh
journalctl -u ausmt-stats.service -n 20 --no-pager
```

| The journal says | Do this |
| --- | --- |
| `HELD -- <day> and later days stay open: <reason>` | Fix what the reason names. A pull: `sudo systemctl start ausmt-frontdoor-logs.service`. A log file that cannot be read: give the account the job runs as read access to it; if it is a damaged `.json.gz`, put a whole copy in its place or move it out of the log dir. A missing dir: mount the disk. A manifest: check that `site-data/current` holds a build. Then `sudo systemctl start ausmt-stats.service`. Nothing is lost if this is done within six days. |
| `SHORT -- <days> closed without all of the logs` | Those days are final and their figures are short. Fix the cause as above so the next day is not lost too. If the reason is that no pull came for more than 7 days, or that the job could not count for so long, there is nothing left to fix: the next pass is green. `check the clock` means that no log was written in the two days before the pass: compare `timedatectl` with a clock you trust. |
| `REFUSED -- the statistics file cannot be used` | The history is damaged and was left alone. If the reason is a `last_folded_date` that has not ended, check the clock first (`timedatectl`): when the clock is wrong, correct it and run the job again. If the clock is right now but was ahead at an earlier pass, that pass closed days too far: restore the file as below. For any other damage restore it as below too, unless the reason is only that the file cannot be opened: then give the account the job runs as read access and run the job again. A repair after seven nights or more ends in one `SHORT` line and exit 1; that is expected. Do **not** delete it to make the job run: with no file at all the job starts a new history from zero. |
| `could not append ... to the daily archive` or `logs_expire_failed=` | `stats.json` is fine. Fix the write access described above; the next good pass clears the failure. |
| `aborted (...)` | An unexpected error, named in the brackets, often a full disk or a damaged table under `geoip/`. |

Once the cause is fixed, one good pass clears the failed state and the next alert pass is green.

**Restore a damaged history.** Take `stats.json` and `daily_archive.jsonl` from the **same** snapshot, so
the archive does not get a second line for a day that folds again. Keep the damaged files.

```sh
sudo systemctl stop ausmt-stats.timer
cd "$AUSMT_DATA_DIR/gateway/state"
for f in stats.json daily_archive.jsonl; do mv "$f" "$f.damaged"; done
SNAP="$AUSMT_DATA_DIR/backups/latest"            # or the newest snapshot whose stats.json is whole
python3 -m json.tool "$SNAP/stats.json" > /dev/null && echo "the snapshot reads"
cp -p "$SNAP/stats.json" "$SNAP/daily_archive.jsonl" .
sudo systemctl start ausmt-stats.service         # folds again every day whose raw log is still here
sudo systemctl start ausmt-stats.timer
```

The raw logs cover about seven days, so a snapshot from the last week costs nothing. Restore it within the
week: pulled copies still expire on time while the history is refused. After a longer wait, or with an older
snapshot, the days that were a week old at the last refused pass are counted from what is left and listed in
`incomplete_days`: the first pass says `SHORT` and exits 1, and the next one is green. This holds for the
same file made readable again too. The check of the file finds a cut-short file and a missing
part that every file holds. It cannot see that a whole day or month row, or an optional part such as the
request labels, is gone, so restore from a snapshot rather than repair the file by hand.

Then open **Curator → Operations → Usage**. Before the first fold it shows an honest empty state;
a `stats.json` older than ~2 aggregation periods (≈ 2 days) marks the header stale and the health line
warns (the timer is not running) rather than presenting old figures as live.

#### Request labels: the operator list and the switch

The fold can label each counted request. The operator label takes the site's own requests out of
every figure and counts them on a separate operator line, at month and cumulative grain only. The
code ships switched off: with `AUSMT_STATS_LABELS_FROM` unset the fold output is byte for byte the
unlabelled output, and the operator list is not opened.

A request on a labelled day is operator when the first of these holds:

1. it is in the box listener's own log, `access.json` or a Caddy roll of it
   (`access-<date>T<time>-<reason>.json`, `.log` or `.json.gz`, where the reason is the lowercase
   word Caddy writes for why it rolled, such as `size` or `time`, as in
   `access-2026-11-14T18-40-46.272-size.json`). That listener is published on loopback only, so
   curators browsing the box over the tailnet are operator. Front-door files start with
   `access-frontdoor`. A file of any other name, such as a hand-placed salvage archive, is read as
   front door and never as operator, and the journal counts such files as `other_files=N`;
2. its user-agent starts with `ausmt-ops/` (any case). The three doctors send
   `ausmt-ops/1-doctor-frontdoor`, `ausmt-ops/1-doctor-serve` and `ausmt-ops/1-doctor-box`, even with
   `AUSMT_DOCTOR_CURL` set, and `make smoke` sends `ausmt-ops/1-smoke`. Manual probes should send
   `curl -A ausmt-ops/1-manual`;
3. its masked address is loopback, private, link-local, shared address space (100.64.0.0/10) or
   unspecified;
4. its masked address is inside an entry of the operator list.

**Create the operator list** once, on the host that runs the fold. The directory and the file must
belong to the `User=` of `ausmt-stats.service` (`ausmt` below; check the unit), because the fold
cannot enter a 0700 directory owned by anyone else:

```sh
sudo install -d -m 0700 -o ausmt -g ausmt "$AUSMT_DATA_DIR/stats-private"
sudo install -m 0600 -o ausmt -g ausmt /dev/null "$AUSMT_DATA_DIR/stats-private/operator-networks.txt"
sudo -u ausmt "${EDITOR:-vi}" "$AUSMT_DATA_DIR/stats-private/operator-networks.txt"
```

Edit the file, as that account, to hold one CIDR per line for the static networks the operator
controls, with `#` comments and blank lines allowed. After the next fold, confirm the journal reads
`operator_list=loaded` (or `empty` for a comments-only file); `unreadable` means the fold account
cannot read the file or its directory, and requests from the listed networks are then counted as
public. An invented example:

```text
# operator static networks
192.0.2.0/24
2001:db8:1::/48
```

An IPv4 entry narrower than /24 is widened to its /24, and an IPv6 entry narrower than /48 to its
/48, because addresses are masked to that grain before they are logged; neighbours on the same /24
are therefore operator too. With no static networks, leave the file holding comments only: that is a
deliberate empty list. The file lives outside the gateway state dir that `backup.sh` snapshots and
outside every compose volume, so no container and no route can read it. It is still under
`$AUSMT_DATA_DIR`: if the host-level backup covers that whole directory, the list is in those backups,
so check that backup's include and exclude set before switching labels on, and either exclude
`stats-private` or keep the list in the backups knowingly. Never paste its contents into chat, git or a
ticket. `AUSMT_STATS_OPERATOR_NETWORKS` in `.env` overrides the path.

**Switch labels on** by adding `AUSMT_STATS_LABELS_FROM=YYYY-MM-01` to `deploy/.env` before that
month begins. A value that is not the first day of a month reads as off. The journal line of each
fold says which:

| Journal field | Meaning |
| --- | --- |
| `labels=off` | not set |
| `labels=off from=invalid` | set, but not a valid first-of-month date, so labels stay off; the value is not echoed |
| `labels=waiting from=<date>` | set, and no day of that month has been folded yet |
| `labels=on from=<date>` | labelled days are being folded |
| `operator_list=<state>` | `loaded`, `empty` (comments only), `partial` (a line was skipped), `absent` or `unreadable`; no entry or count is ever printed, so find a skipped line by reading the file on the host |
| `nettype=<state>` | the network-type table: `loaded`, `aging` (refresh it), `stale` (too old or no valid header, so unused), `absent` or `unreadable` |
| `nettype_rows=N` | valid rows read from the network-type table |
| `nettype_sources=<list>` | the sources its header names (`x4bnet`, or `x4bnet,iptoasn,peeringdb`), or `none` when it is unused |
| `other_files=N` | log files read that are neither box nor front-door names |
| `label_fallbacks=N` | requests whose labels failed and were counted as not operator |
| `prepass=<state>` | `ok`, `failed` (the client-class evidence was lost, so browser-like requests read unknown) or `none` (no labelled day in this fold) |
| `fold_seconds=N` | the fold's run time, printed whether or not labels are on; compare it with `TimeoutStartSec` before switching labels on |

With the list absent or unreadable the request is still counted unless rules 1 to 3 catch it, and the
month records that day as one without an operator list. `stats.json` gains `labels_since`, the first
labelled day folded, stamped once and never moved. Do not run the fold repeatedly to test the switch:
each run advances the fold watermark.

**Serve host.** The serve-host doctor runs from an installed copy, so after pulling the code there,
reinstall it as the provisioning script does, then run both doctors once and confirm they pass:

```sh
sudo install -o root -g root -m 0755 deploy/nectar/doctor-serve.sh /usr/local/bin/ausmt-doctor-serve
```

Until it is reinstalled, the installed copy keeps sending curl's own user-agent.

**Rollback.** Soft: remove `AUSMT_STATS_LABELS_FROM` from `deploy/.env`. Labelling stops at the next
fold, and the label figures already folded are kept. The page then still says that operator requests
are excluded from every figure since `labels_since`, which no longer holds for the days folded after
the rollback; the `label_days` column of `analytics.csv` states how many active days of each month are
labelled, and is the figure to read.

Full code revert: stop `ausmt-stats.timer`, revert the code, and start the timer again. Restore
nothing: the unlabelled fold drops `labels_since` and every label block from `stats.json` at its next
run and keeps every other figure. The daily and monthly figures from `labels_since` to the revert
still exclude operator requests, and the archive lines of those days keep their `labelled`,
`by_client_class` and `crawler_excluded` keys. Restoring `stats.json` from a snapshot taken before
the first labelled fold is a last resort only: it loses every figure folded since that snapshot, and
those days cannot be folded again once their raw logs have rotated away.

#### Troubleshooting

| Symptom | Cause → fix |
| --- | --- |
| Usage page shows "No usage figures yet" | The `ausmt-stats` timer has not produced a `stats.json`. Install + start it (above); check `journalctl -u ausmt-stats.service`. |
| Usage page header reads **stale** and the health line warns that no count has finished | The timer stopped, or the job is holding a day open or refusing the history. Check `systemctl list-timers ausmt-stats.timer`, then "When the statistics job fails" above. |
| `ausmt-stats.service` is **failed** | A day is open or closed short, or a write failed. See "When the statistics job fails" above. |
| Usage health line warns that the archive stops at a date | The daily archive append is failing, usually because the fold account cannot write the file. See "How far the archive reaches" above. |
| Usage health line warns that the archive date is not recorded | The `stats.json` on disk was written by a fold that did not yet record `archive_through`, or no fold since then has appended a day. Expected after an upgrade until the first nightly append; if it persists, read the fold journal (`journalctl -u ausmt-stats.service`) for the archive line. |
| Every country shows as `unknown` | The db-ip CSV is missing/unreadable at `$AUSMT_DATA_DIR/geoip/dbip-country-lite.csv` (or `AUSMT_STATS_DBIP_CSV`). Place/refresh it (above). Counts are still correct; only the country split degrades. |
| The state card reads **Not measured yet** | No state table at `$AUSMT_DATA_DIR/geoip/dbip-au-states.csv` (or `AUSMT_STATS_AU_STATES_CSV`), or none has been folded yet. Run `prep_au_states.py` (above); states appear after the next daily fold. It is deliberate: eight zeroes would read as "no traffic from Victoria" rather than "not measured". |
| Most Australian visits land in **Not placed in a state** | Either the state table is stale or was built from a partial CSV (re-run `prep_au_states.py` over a fresh db-ip City Lite download; `state_unattributed` in `analytics.csv` is then large), or the box folded days before the state table was installed (expected; `state_not_counted` is large, those days are never backfilled, and the row shrinks in relative terms as new days fold). The Australia total is unaffected. |
| `prep_au_states.py` exits non-zero with "no Australian (AU) state ranges" | The input was not db-ip's **IP to City Lite** CSV (the Country Lite CSV has no state column), or the download is truncated. Nothing was written; re-download and re-run. |
| Journal says `nettype=stale`, `absent` or `unreadable` | The network-type table is older than the maximum age, missing, or not a table `prep_nettype.py` wrote. Every labelled request reads unknown network until it is rebuilt (above); every count is unaffected. |
| `prep_nettype.py` exits non-zero | Read its message: a truncated download (too few X4BNet CIDRs or PeeringDB records), half of the iptoasn and PeeringDB pair, or a download kept in the output's directory. Nothing was written; fix the input and re-run. |
| Downloads counted but `unattributed` is high | The served `manifest.json` did not resolve those paths (a build/serve skew, or NCI-tier absolute URLs). Confirm `site-data/current/manifest.json` matches what is served. The licence sidecars beside each survey MTH5 (`bundles/*.LICENSE.txt`) are **not** counted, so they no longer inflate this figure. |
| Month table says "No months yet" | The box has not folded a day since the detailed aggregator was installed. Rollups begin at the next daily fold and fill in one month at a time; earlier months are deliberately **not** backfilled. |
| A month shows downloads but little or no volume | Some of its days were folded before per-month detail existed. The month table reads not measured for exactly those figures; the counts are complete, the breakdown covers only the later days. |
| Per-day "distinct networks" is blank for older days | Those days were folded before the reach proxy existed. It is absent, not zero, and is never backfilled (that would need raw logs which are long gone). |

---

## Expose to your tailnet (optional)

To reach the portal from other devices without a public port, front the loopback bind with
Tailscale:

```sh
tailscale serve --bg https / http://127.0.0.1:8443
tailscale serve status
```

Then hit `https://<this-node>.<tailnet>.ts.net/` from another tailnet device. This is the only
supported public-exposure path (see the loopback/ufw note above). Tailscale is **not** required for a
local or LAN-internal deploy.

---

## Public bridge redeploy (VPS front door + box reader listener)

The canonical public name (`ausmt.auscope.org.au`; owner ruling 2026-08-18) is served through the C47
public bridge: a VPS **front door** on the tailnet in front of the box's dedicated `:8081`
reader/public-subset listener. The retired name `ausmt.au` is kept, optionally, as a permanent (301)
redirect to the canonical name with path and query preserved (`AUSMT_LEGACY_REDIRECT_NAME` in the
front door's `.env`). The full go-live, verification, and rollback procedure is
**`deploy/frontdoor/RUNBOOK.md`**; design record and rationale are `maintainer/C47-PublicBridge.md`.
This section is the short **redeploy after a wall change** (for example, opening or closing a public
route, per the 2026-07-24 owner ruling that made the Add Survey contribution flow public while the
curator workbench stays walled).

**Both walls are independent allowlists of the same public subset.** The reader, `/data`, the Add
Survey page (`GET /add-survey.html`), and the four public gateway routes (`POST /gateway/submit`,
`POST /gateway/request-key`, `GET /gateway/healthz`, `GET /gateway/status/*`) are public; every other
`/gateway` path (the whole curator/admin workbench) is refused. Wall 1 is the front-door Caddyfile;
wall 2 is the box `:8081` listener behind the port-scoped tailnet ACL. When the subset changes you
redeploy **both** by hand (either order); a change to one wall alone is not enough.

Five files of a build are operator-only and are not public: the build report, both copies of the QC
report, the survey digests and the base ids. Wall 2 alone refuses them, by path, whatever build is
current: the front door passes `/data` through to it. The names are in `deploy/served-files.txt`.

**1. Box reader listener (`:8081`).** The wall lives in the portal image's Caddyfile, so a reload means
rebuild the portal image and recreate the container (the same operation as C47 RUNBOOK step 1):

```sh
cd "$AUSMT_CODE_DIR"
git pull                                   # or check out the release carrying the wall change
docker compose build portal                # bake the new :8081 Caddyfile into the portal image
docker compose up -d portal                # recreate the container on the new image
# confirm the subset from loopback (127.0.0.1:8445 -> container :8081):
curl -sS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8445/                          # 200 reader
curl -sS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8445/add-survey.html           # 200 (public)
curl -sS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8445/gateway/healthz           # 200 (public)
curl -sS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8445/gateway/curator/queue     # 404 (walled)
curl -sS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8445/data/build_report.json     # 404 (operator-only)
```

The `200`s on the public routes with a `404` on `/gateway/curator/*` are wall 2 proving itself: it
proxies only the four public gateway routes to the gateway container and refuses the workbench.

**2. VPS front door.** Re-apply with the documented install script, which renders the Caddyfile
(legacy redirect block in or out on the `.env` state) and validates the rendering against a real
Caddy (failing loudly on any slip) before it brings the one-service stack up:

```sh
# on the VPS, in the deploy/frontdoor/ subtree (its own .env already filled -- see RUNBOOK step 6):
cd deploy/frontdoor
git pull
./install-frontdoor.sh
# confirm from OUTSIDE (the public wall), with DNS + TLS already live:
curl -sS -o /dev/null -w '%{http_code}\n' https://ausmt.auscope.org.au/add-survey.html            # 200 (public)
curl -sS -o /dev/null -w '%{http_code}\n' https://ausmt.auscope.org.au/gateway/healthz            # 200 (public)
curl -sS -o /dev/null -w '%{http_code}\n' https://ausmt.auscope.org.au/gateway/submit             # 404 (GET is the wrong verb)
curl -sS -o /dev/null -w '%{http_code}\n' https://ausmt.auscope.org.au/gateway/curator/queue      # 404 (walled)
curl -sS -o /dev/null -w '%{http_code}\n' https://ausmt.auscope.org.au/data/build_report.json      # 404 (operator-only)
# legacy redirect (only when AUSMT_LEGACY_REDIRECT_NAME is set): permanent, path + query preserved
curl -sSI 'https://ausmt.au/data/mtcat.schema.json?v=1.2' | grep -iE '^(HTTP|location)'
#   expect: HTTP/2 301  and  location: https://ausmt.auscope.org.au/data/mtcat.schema.json?v=1.2
```

`install-frontdoor.sh` is idempotent and reversible; rollback (withdraw public exposure entirely) is
unchanged, in `deploy/frontdoor/RUNBOOK.md` section 10. The runtime pins for both walls live in
`deploy/tests/test_frontdoor_bridge.py` and run in CI (`gateway-ci.yml` installs Caddy).

---

## Nectar serving replica

The public site runs on Nectar as two roles (design record `maintainer/C48-NectarTopology.md`, with
what was executed in its "Executed" section; procedure `deploy/nectar/RUNBOOK-NECTAR.md`):

- **ausmt-serve** serves the public names and runs the front door and the portal container on one
  host, the front door proxying to the reader listener on `127.0.0.1:8445`. It holds the built tree
  at `/srv/ausmt` and nothing else: no gateway, no sqlite, no build cache, no git write credential, no
  curation timer. Until the volume amendment is granted the tree is a directory on its root disk
  bind-mounted there, at one kept build (`AUSMT_PUBLISH_KEEP=1` on the box).
- **the curation host** (the box today, ausmt-curate once curation is lifted) builds as before and
  **publishes** each served build to ausmt-serve over the tailnet. It serves no visitor.

**Addresses and DNS.** Each Nectar instance has a fixed public address for its life (a Classic
Provider launch; the project has no router and nothing floats). ausmt-serve is 203.101.226.53, and
both A records, `ausmt.auscope.org.au` (AuScope's cPanel zone, changed by AuScope's director on
request) and `ausmt.au` (VentraIP), point at it with a 300-second TTL since the cutover of
2026-10-14. ausmt-test, the earlier front door at 203.101.226.191, is the rollback (point both
records back) until it is deleted, which releases its address.

**The publish contract.** `scripts/publish.sh` on the curation host writes `builds/<ts>.sha256`
beside the build (the sorted `sha256sum` list of every file), rsyncs the build to the replica with a
relative `--link-dest` against the replica's current build (content-compared, so every byte-identical
file is hard-linked rather than stored again), sends the sidecar after it, then runs the replica's
`receive-build.sh <ts>`. The receiver refuses the build unless the files on disk are exactly the
listed files with exactly the listed hashes, swaps `current` by renaming a temporary symlink (as
`rebuild-data` does), writes `site-data/published.json` (`ts`, `build_id`, `source_commit`,
`received_at`, and `sender`: the address the receive arrived from, the first word of `SSH_CLIENT`,
else `SSH_CONNECTION`, else `local`) and prunes to the keep depth, never the current build and never
a directory whose sidecar has not arrived. The prune runs on every receive, the confirmation of a
build already served included, so a keep depth lowered on the sender takes effect at the next pass.
Receives run one at a time under `flock` on `site-data/.receive.lock`, and a
`current` whose build directory is gone names no build, so the sender sends it again. A build the
replica already serves is not sent again: the sender only asks the receiver to confirm it, which is a
no-op when `published.json` agrees and re-records it when a receive was cut off after its swap. The
local `current` is never touched. Both build prunes on the curation host (`rebuild-data` and reconcile's) take a pruned
build's sidecar with it.

**On the curation host (one-time).** `builds/` belongs to uid 10001, and the sidecar is written by the
operator, so grant the operator write on that one directory, then name the replica in `deploy/.env`:

```sh
sudo setfacl -m u:"$USER":rwx "$AUSMT_DATA_DIR/site-data/builds"
# deploy/.env
AUSMT_PUBLISH_TARGET=publish@ausmt-serve      # the replica's publish account (MagicDNS name)
# optional: AUSMT_PUBLISH_KEEP (default 5, 1 to 999)
# AUSMT_PUBLISH_DATA_DIR must stay at its default, /srv/ausmt: the replica's gate and receiver pin
# that root, because SSH carries no environment, and refuse any other
```

```sh
make publish ARGS=--dry-run          # resolve and check the served build, print what would be sent
make publish                         # send it now
make publish ARGS="--build <ts>"     # send a retained build; the next reconcile pass republishes current
```

With the target set, every reconcile pass that settles what the box serves (`rebuilt`, `noop`,
`paused`, `pinned`) publishes the served build before writing `reconcile-status.json`, which gains
`publish` (`ok`, `failed`, `skipped`) and `publish_detail` (the sender's own words, naming the step it
stopped at). A `noop` pass costs two ssh round trips (ask, confirm) and lets a replica that missed a publish catch up;
a `pinned` pass is how a curator rollback reaches the public site. A failed publish exits the pass 1
and `alert.sh` fail-pings on it; the box keeps serving its own build either way.

**On ausmt-serve.** `deploy/nectar/cloud-init-serve.yaml` (first boot) and
`deploy/nectar/provision-serve.sh` (idempotent, as root) build the host: the volume mounted by label,
the tree with the ownership above (`site-data` 10001:10001), the receiver at
`/usr/local/bin/receive-build.sh`, and two accounts reached only over Tailscale SSH whose login shells
are gates: `publish` (uid 10001, the uid that owns `site-data`; `deploy/nectar/publish-gate.sh` admits
the receiver and an rsync that receives into `site-data/builds`, and refuses every other command) and
`caddylog` (`deploy/nectar/caddylog-gate.sh`, the read-only pull of the masked front-door log the
stats fold reads). The gates confine command sessions; Tailscale SSH serves SFTP to both accounts
in-process, outside the gates, which owner ruling 2026-10-02 accepts for phase one (C48 D4 and D11,
question 2). `deploy/nectar/acl-policy.hujson` holds the tailnet policy entries to merge, and
`sudo ausmt-doctor-serve` is the serve role's one-screen doctor: provisioning installs
`deploy/nectar/doctor-serve.sh` at `/usr/local/bin/ausmt-doctor-serve`, outside the data volume, so
it runs when the volume is missing. Provisioning also orders Docker after the volume's mount and
after `tailscaled` (`/etc/systemd/system/docker.service.d/ausmt-serve.conf`), so a boot without the
volume leaves no edge at all rather than an empty site.

**The sender, checked on ausmt-serve.** `AUSMT_PUBLISH_SENDER` in ausmt-serve's `deploy/.env`
(optional, from `deploy/nectar/serve.env.example`) names the curation host's tailnet address
(`tailscale ip -4` there). When it is set, the serve doctor WARNs if `published.json` names another
sender: two hosts publishing to one replica would switch the public build every pass while each
reports `publish=ok`. It changes with the curation host at the lift (C48 D10).

**The public gateway routes.** The four public gateway routes of the Add Survey flow need a gateway,
and ausmt-serve runs none, so its front door sends them to the curation host's reader listener over
the tailnet (`AUSMT_GATEWAY_UPSTREAM`, set in ausmt-serve's `deploy/.env` and copied into
`deploy/frontdoor/.env` by provisioning), whose own wall 2 proxies exactly those four to its gateway.
Left empty, as on the box, the installer renders the reader upstream in its place and the front door
config is unchanged. `doctor-serve.sh` probes `GET /gateway/healthz` through the front door and WARNs
when the curation host does not answer; readers are unaffected (C48 D12).

---

## Appendix: the original EliteDesk deployment

The first production target was an HP EliteDesk on a tailnet, `AUSMT_DATA_DIR=/srv/ausmt`, exposed
via `tailscale serve`. Nothing above is EliteDesk-specific: the same steps run on any Docker host.
The EliteDesk-specific facts (its `/srv/ausmt` layout, its tailnet node name, its off-box backup
target) were the origin of the ownership split and loopback rationale documented above, and are
otherwise not required to run AusMT elsewhere.
