# AusMT developer runbook

Orientation for anyone working on this repository. Facts below were verified 2026-07-29, except where a row's Notes say otherwise.
If a count or command here disagrees with reality, fix this file in the same pull request.

## What this system is

Offline **engine** builds survey packages (EDI + `survey.yaml`, from the separate
`ausmt-surveys` repo) into static JSON/XML products; a static **portal** serves them; a
**gateway** takes community submissions through upload → ClamAV scan → validate → curator
review → publish (a git commit+push to `ausmt-surveys`); **deploy** runs the three as Docker
Compose services. Engine and portal share one **positional column contract**
(`contract/columns.json` → generated `_contract.py` / `contract.js`) — never reorder columns;
follow `docs/docs/developer/extending.md` recipes exactly.

## Running the test suites

Any Python 3.12 env with the pinned requirements works. The maintainer's known-good env is the
`ausmt` conda env, so the commands below are written for it; drop the `conda run -n ausmt`
prefix if your interpreter is already the right one.

Counts below are per-suite collection figures: **1811** across the four in-repo suites, plus **118**
in the surveys repository gate. All four in-repo rows were re-measured on 2026-08-08, which retires
the "engine and gateway are known low" note this table carried since 2026-07-29; engine and gateway
moved again on 2026-08-09 when the EDI `>INFO` pre-flight added 57 engine and 11 gateway tests. That
measurement was NOT taken in the `ausmt` conda env: it used a clean venv on macOS / CPython 3.12.7 built from
`engine/environments/requirements-mtmetadata-lock.txt` plus each suite's dev requirements. Treat the
Collected figures as authoritative and the pass/skip/fail splits as env-dependent, because a box
with a different set of host tools skips (and fails) a different number of tests. The surveys-gate
118 is unchanged and was not re-measured, since it lives in another repository.

| Suite | cwd | Command | Collected | Notes |
|-------|-----|---------|-----------|-------|
| engine | `engine/` | `conda run -n ausmt python -m pytest -q tests` | 640 | 634 pass, 6 skip. Re-measured 2026-08-09. Several minutes (about 7 on a dev laptop); needs mt_metadata/mth5 (pinned in `engine/environments/`) |
| gateway | **repo root** | `conda run -n ausmt python -m pytest -q gateway/tests` | 759 | 737 pass, 22 skip. Re-measured 2026-08-09 on a stack-less env, where all 22 skips read "real engine stack / sample survey / validator not present"; with the engine stack installed the same collection runs 0 skip. Under a minute; deps in `gateway/requirements-dev.txt`; cwd must be repo root so `gateway` imports. `test_publish_real_git.py::test_real_git_rollback_restores_state_then_next_publish_succeeds` is KNOWN FLAKY (1 failure in 4 full-suite runs, 0 in 8 runs of the file alone): `settle_publish` in `tests/conftest.py` gives a real-git publish only 500 ms and then falls through silently, so a loaded box can assert on a state that has not settled |
| deploy | **repo root** | `conda run -n ausmt python -m pytest -q deploy/tests` | 247 | Re-measured 2026-08-08. Shell, compose and Caddy config gates. Some tests shell out to host tools and skip or FAIL when those are absent or behave differently: `caddy validate`, `flock(1)`, and the `alert.sh` group (12 of these failed on the 2026-08-08 macOS box and fail identically on `main`). A red deploy row on a dev laptop is not by itself a regression signal; diff the failing set against `main` before believing it |
| portal | `portal/` | `conda run -n ausmt python -m pytest -q tests` | 165 | 165 pass. Re-measured 2026-08-08. jsdom drivers need node + `npm ci` in `portal/` (see `portal-ci.yml`) |
| surveys gate | `../ausmt-surveys/` | `conda run -n ausmt python -m pytest -q tests` | 118 | validates the validator + contribute tooling |

CI runs gateway and deploy together from the repo root
(`python -m pytest -q -rs gateway/tests deploy/tests`, `gateway-ci.yml`), so run them that way
when you are reproducing a CI failure.

Both CI engine runs use `pytest -n 4` (pytest-xdist, in `engine/requirements-dev.txt`): the full
suite inside the shipped image (`deploy-images.yml` engine-full-tests) and the host lane
(`build-products.yml`, which since 2026-08-18 runs a 12-file product/equivalence/schema subset on
pull requests and the full suite on a push to main and on dispatch; the subset is enumerated in that
workflow).
Add `-n 4` when reproducing a CI failure; drop it to rule parallelism in or out.

Lint, exactly as CI runs it:

```
cd engine && ruff check --config pyproject.toml . ../contract ../portal/tools
ruff check --config engine/pyproject.toml gateway/          # from the repo root
ruff check --config engine/pyproject.toml deploy/ tools/    # from the repo root
```

`guards.yml` runs on every pull request, whatever it touches. Besides the `deploy/ tools/` lint above,
it runs these, each from the repo root:

```
python tools/size_ratchet.py                                # the size check
python -m unittest discover -s tools/tests                  # the size check's own tests
git ls-files '*.sh' | xargs -n 1 dash -n                    # the syntax of every shell script
mkdocs build --strict -f docs/mkdocs.yml -d /tmp/docs-site  # needs docs/requirements.txt
```

The size check holds functions to 100 lines of code and files to 1,500 (test files have no file
limit). Items already over a limit are listed in `tools/size-baseline.txt` at their recorded length
and may only shrink. When one shrinks, moves or goes away the check fails until you run
`python tools/size_ratchet.py --update` and commit the baseline. `--update` never raises a number,
and it lists a new item only in place of one at least as long that is no longer in the tree (a rename
or a move): cutting a listed item makes no room for another. To let an item grow, edit its number in
the baseline by hand. A raised number is a decision, and the diff of the pull request shows it to the
reviewer. `python tools/size_ratchet.py --help` states what counts as a line and what the check does
not hold.

Generated-file drift guards: `python contract/generate.py --check` and
`python portal/tools/gen_config.py --check`.

Quick engine smoke without any data: `python -m extract.build_portal --surveys <empty-dir>
--allow-empty --no-validate --out /tmp/out` (from `engine/`).

The documentation build in `guards.yml` proves that the pages build without a warning; it does not
publish them. Read the Docs publishes the site from its own build (`.readthedocs.yaml`).

## CI repo variables (deploy-images.yml)

The `deploy-images` workflow's **curator-e2e** and **gateway-e2e** jobs need the separate
`ausmt-surveys` repo (for the validator) to reach the `VALIDATED` state and prove the publish flow.
Two GitHub repo settings supply it:

| Name | Kind | Purpose |
|------|------|---------|
| `AUSMT_SURVEYS_URL` | repo **variable** | clone URL of the `ausmt-surveys` repo (the validator source) |
| `AUSMT_SURVEYS_TOKEN` | repo **secret** | scoped token for cloning it when private (injected into the https URL; never logged) |

**On a push to main these are required.** curator-e2e is the ONLY end-to-end proof of
submission → curation → commit-to-surveys-live, and the build job publishes `:latest` before it runs;
if the variable is unset the job **fails** (guard step in `deploy-images.yml`) rather than skipping
silently and leaving a hollow green. On **pull-request** runs the jobs still skip cleanly when the
variable is unset (a fork PR has no access to the private surveys repo), recording on the job summary
exactly which acceptance halves were skipped. Set both under repo **Settings → Secrets and variables →
Actions** (variable on the *Variables* tab, token on the *Secrets* tab).

Separately, the **anon-pull-check** job (push-only) asserts the three published GHCR images are
anonymously pullable; it **fails until the owner flips each package to Public** (Package settings →
Change visibility → Public) — that failure is the intended regression guard against the private-package
403, not a misconfiguration to suppress.

## Running the portal locally

```
cd portal && python -m http.server 8000     # then open http://localhost:8000/
```

Must be HTTP, not `file://`. The committed `portal/data/*.json` sample makes the map work
immediately; download tiles (EDI/XML/bundles) need one engine build first
(`python -m extract.build_portal --surveys ... --out portal/data` — see `engine/README.md`).

## Which doc owns which subsystem

| Topic | Authoritative doc |
|-------|-------------------|
| Deploying / operating (Docker, box runbook, incidents) | `deploy/README.md` |
| Positional data contract | `docs/docs/developer/data-files.md` |
| "How do I add/change X" recipes | `docs/docs/developer/extending.md` |
| System map | `docs/docs/developer/architecture.md` |
| `survey.yaml` fields, credit model, identifiers, coordinate access | `docs/docs/reference/survey-yaml.md` |
| Why a model is shaped the way it is | `docs/docs/rationale/` |
| Design records (ADRs + C-series) | `maintainer/README.md` |

The **C-series** files (`maintainer/C<NN>-*.md`) are numbered implementation contracts. Each
freezes the security and design decisions for one subsystem before it was built, and the index in
`maintainer/README.md` says which record covers what. Read the relevant one before changing
behaviour it froze.

## Pitfalls

1. **Positional contract**: adding a catalogue column touches engine emit + `contract/columns.json`
   + portal consumption *together*, or the UI silently corrupts (`extending.md` recipe 3).
2. **`python -m extract.build_portal` resolves via the installed package.** The editable and
   in-image installs expose both `ausmt_science` and `extract`, so the module runs from any
   working directory. If it raises `ModuleNotFoundError`, refresh the editable install:
   `pip install -e engine --no-deps`.
3. **Fail-closed behaviour is deliberate.** Gateway states, validator resolution, embargo
   gates, coordinate-access policies and licence allow-lists refuse rather than guess. Before
   weakening a refusal, read the design record that froze it (a `maintainer/C*.md` file or
   `deploy/README.md`).
4. **Development on Windows, CI on Linux.** Sort any glob whose order you rely on, keep to
   the CI Python version's syntax, and pass `encoding="utf-8"` on file I/O.
5. **Automation never pushes.** Merges and releases are performed by the maintainer.
