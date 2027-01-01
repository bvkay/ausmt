# Build lifecycle and invariants

What one build run does, how it reports failure, and the invariants operational changes must preserve.

## The build, step by step

The production invocation, from `deploy/Makefile`:

```text
python -m extract.build_portal --surveys <dir> --out <data> --products <dir> --bundle-edi --survey-h5 --station-h5 --workers auto
```

`--bundle-edi` gates the entire served-download surface, per-survey EDI copies and manifest rows
included; `--survey-h5` enables the per-survey MTH5 bundles and `--station-h5` the per-station MTH5
files. The engine image ships without the portal config, so these flags, not `portal.config.yaml`, are
the production enables.

`--workers N|auto` parallelises the MTH5 writes (the dominant build cost: ~68% of a cold build)
across worker processes; `auto` means `min(6, cpus)`. Only the MTH5 writes fan out. Parsing, EMTF
XML, every build-cache read and write and all manifest bookkeeping stay in the main process,
and the engine's `test_build_parallel` pins a parallel build's products as indistinguishable from a
serial build's. The default without the flag is 1, the serial build; `deploy/Makefile`'s
`rebuild-data` passes `auto` (override with `AUSMT_BUILD_WORKERS` in the deploy `.env`).

`--ts-index <dir>` names a root of per-survey time-series registers (`<package>/ts-index.yaml`,
written out of band by the `ausmt-surveys` crawler; point it at the `--surveys` root to read each
package's own file). The build reads them as FILES and never contacts the archive, so a build stays
reproducible from its inputs. Rows are validated against the same closed vocabularies the survey
validator applies, and a row naming a station the package does not publish aborts the build: the
register is the only record of which remote file belongs to which station, so an unmatched row would
publish a download route under an identifier nothing assigned. Without the flag no register is read
and the output is byte-identical to a build from before the flag existed.

1. Parse arguments; create the output directories; resolve the survey validator (`AUSMT_VALIDATOR_PATH`
   or the documented search path). An unresolvable validator aborts the build. The validator is
   `AUSMT_VALIDATOR_PATH` when set (a directory holding `validate_survey.py`, or the file itself;
   unresolvable is a hard error, never a fall-through), else the first
   `ausmt-surveys/_validation/validate_survey.py` under `engine/extract/` or one of its five nearest
   parent directories, and the log line `survey validator: ...` names the one chosen; the container
   pins `/srv/surveys/_validation`, and a host build must pin the variable to the validator of the
   surveys checkout it builds, because the walk adopts whatever `ausmt-surveys` clone sits above the
   engine and a stale one skips packages the current validator accepts.
2. Discover survey packages: one folder per survey containing `survey.yaml` and
   `transfer_functions/edi|emtfxml|mth5/`. Folders prefixed `_` are skipped; a package that fails
   validation is skipped and reported.
3. Record provenance: git commit, versions, extractor, dimensionality parameters.
4. Extract: mt_metadata parses each input once into a canonical record and component dict. Standard
   and Phoenix SPECTRA EDI dialects are read natively; EMTF XML and MTH5 input go through the same
   component dict. Where a station is supplied as both an EDI and an EMTF XML the EDI wins;
   `build_report.json` records the source per station. The same pass reads the `>INFO` block for
   acquisition facts: mt_metadata recovers none of them, and the custodians wrote them six different
   ways, so `extract/_runfacts.py` carries one extractor per dialect (the AusMT header enrichment's
   dotted `run.*` keys, MTpy `fieldnotes.*`, the LEMIMT `SITE` and `Instrument` lines, Phoenix
   EMpower's record JSON, Phoenix MTU field sheets and compact JSON, and the Geotools survey header,
   which states no acquisition fact at all). Every value carries an extraction-confidence class, and
   an uncertain parse emits nothing: a missing field beats a confidently wrong number. Three facts
   the corpus carries are declined rather than extracted, and the LEMIMT `SITE` line's `S-<rate>Hz`
   band is one of them: it records the merging of downsampled EDI files, not the rate the station was
   acquired at. A survey's curated acquisition sheet,
   [`run-metadata.csv`](../reference/survey-yaml.md#113-run-metadatacsv-the-curated-acquisition-sheet),
   is merged over these facts by `extract/_runsheet.py`: the sheet is applied first and the `>INFO`
   block fills whatever it leaves unsaid.
5. Derive: TF rows, science diagnostics, catalogue rows; coordinate QC and declared coordinate
   resolutions applied; station-id variants disambiguated.
6. QC: duplicate `ausmt_id` values fail the build (exit 2); other findings go to `qc_report.json`.
7. Emit: the JSON product set, per-station products, canonical EMTF XML, bundles, the SHA-256 manifest
   and the digest sidecar that verify reads (operator-only, [refused on the public site](data-files.md#which-files-the-public-site-serves)). After a served
   survey's own bundles, `extract/_other_processing.py` builds that survey's sets of other processing,
   one EDI zip each, from `other-processing.yaml` and the set folders: the only code that reads them
   (see [Other processing](../data-model/survey-package.md#other-processing)). A set is written only
   beside the survey's own EDI zip, every set file is read with the engine reader, a set row whose
   published station the build did not serve is left out, a set left with no row is not offered,
   and a row naming no station the survey publishes refuses its set. With
   `--sitemap-base`, the same step also writes the tier-3 entity pages, their link-preview cards and
   `sitemap.xml`; every sitemap URL is reconciled against a page this build actually wrote, and a
   mismatch fails the build. See [Discoverability](discoverability.md) for the page kinds, the
   structured data each carries, the sitemap's membership rule and the card families.
8. Verify (`scripts/verify.py`, run separately by the deployment Makefile): schema checks, the
   curve-file gate (every catalogued survey has its `tf/<slug>.json` with one row per catalogue row,
   and `manifest.json` `curves[]` matches the bytes; see [Portal data files](data-files.md)), the
   MTH5 format gate (no dataset, attribute or committed datatype in any served MTH5 is newer than
   the HDF5 1.10 file format, read from each file by `extract/_h5compat.py`, so a build host on a
   newer HDF5 than its readers cannot publish a file they cannot read in full), the
   other-processing gate (every `other_processing` row's size, SHA-256 and zip layout, no url shared
   with `files` or `bundles`, and no set a served survey declares without a row, except a set not
   offered because none of its stations was served, which passes only from a `build_report.json`
   row that no served station contradicts), plus the
   cache-independent consistency check of served XML against current survey.yaml, read off the digest
   sidecar.

With `--incremental --cache-dir`, unchanged stations are served from the build cache, keyed on the EDI
bytes, a content digest of the engine's product-producing code (`engine/extract`, `engine/ausmt_science`,
`engine/schema` and the column contract), the installed library stack (every distribution in the
requirement closure of mt_metadata and mth5, by version and, for the git-pinned forks, by commit) and
the `survey.yaml` digest. For the parse and XML products it can only affect build speed, never output
bytes; for the MTH5 files it can also change which of several equal-content writes is served (see
below). The engine git commit is not part of the key: an engine image
whose product code is unchanged keeps the cache warm. A degenerate salt (an unknown engine commit, a
dirty checkout, or no digestable engine tree) disables it. Raw/bulk mode (`--raw` with `--collections` and `--seed-meta`, for regenerating a seed from
loose EDI folders) is excluded from caching; see [How to extend](extending.md#bulk-and-seed-mode).

The cache holds four kinds of entry: the parse rows (`parse`), the served EMTF XML (`xml`), the
per-station MTH5 `h5/<slug>/<station>.h5` (`station_h5`) and the survey MTH5
`bundles/<slug>-tf.h5` (`survey_h5`). An MTH5 hit is placed in the build tree by hardlink to the
cached file (a byte copy where the filesystem refuses a link, counted as a `link_fallback`), and
neither the MTH5 write nor its round-trip gate runs for it; a miss writes and gates exactly as
without a cache and stores the file only if the gate passed. The station key binds the source
file's bytes and name, the final station id, its declared source provenance, the slug, label and
`survey.yaml` digest, the survey metadata fields the MTH5 carries, and the h5py and HDF5 versions
on top of the installed library stack every key carries; the survey key is the sorted set of its
member station keys with the survey digest, so any member edit moves the bundle too. Two MTH5
writes of the same inputs are not byte-identical (HDF5 records a write clock and internal
addresses), so a cached MTH5 is equal to a fresh write in content, not in bytes, and a warm build serves the bytes of the build that populated
the entry: its manifest SHA-256 holds across warm builds and moves when the file is written again.

Nothing ever writes into an existing MTH5 file: a build writes a new file, and the cache stores or
replaces an entry by renaming a new file into place. That is why one inode can safely be shared by
the cache and every retained build, and why a pruned entry never changes a served tree. Every cache
read re-hashes the file against the entry's checksum before it is placed; a mismatch deletes the
entry, counts it as `corrupt` and rebuilds the file.

`build_provenance.json`'s `cache` block carries the corpus totals (`hits`, `misses`, `writes`,
`corrupt`: the parse and XML entries, as the `C18 cache [...]` line prints them) and a `kinds`
block with `hits`, `misses`, `writes`, `corrupt`, `link_fallbacks` and `evicted` for each of the
four kinds, final after the end-of-build prune, which the build also prints to stderr as one
`C18 cache kind <kind>: ...` line per kind. The size cap is `AUSMT_CACHE_MAX_MB` (default 16384).
When the prune evicts entries to meet it the build prints `C18 cache WARN: the size cap ...
evicted N entries, M of them used by this build`; entries this build used are misses for the next
one, so a repeating warning with M above zero means the cap is too small for the corpus. The prune
only touches cache entries (files named by their key inside the two-character shard directories),
so a file kept beside them in the cache root, such as `pid_status.json`, is never aged or evicted;
it also removes a temporary a killed build left in a shard once that temporary is a day old. An
MTH5 miss is stored only if its source EDIs still hash to what the key was derived from, so an
EDI edited while the build ran is served by that build but never cached under its old bytes.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | success, or an empty build with `--allow-empty` |
| 2 | duplicate `ausmt_id`; or an empty build without `--allow-empty`; or an argument error |
| nonzero via `sys.exit(message)` | the required mt_metadata/mth5 stack is absent, or MTH5 input was requested without `mth5` |

An empty build fails by design: a green run that produced nothing would make every other green check
meaningless.

## Invariants

- **Parity.** The component dict feeds the same mathematics whether the transfer function came from an
  EDI, an EMTF XML or an MTH5 file; any difference between input formats is parsing or storage
  round-trip, never science (`tests/test_canonical_parity.py`, `tests/test_emtfxml_input.py`).
- **Traceability.** Every published value traces to a source file (`r[10]`), a content hash (`r[14]`),
  a unique identifier (`r[12]`) and `build_provenance.json`.
- **Build/render decoupling.** The portal renders whatever product set its `data_base_url` serves. The
  committed `portal/data/` files are the empty template; real data comes from a build output directory
  (in deployment `site-data/current`, swapped atomically after verification).
- **Package resolution.** `extract` and `ausmt_science` are installed packages; module resolution does
  not depend on the working directory, though the runner still passes an explicit `AUSMT_ENGINE_DIR`.

The portal loads its scripts in fixed order, fetches the required products (catalogue, tf, sci,
surveys) and the optional ones (provenance, collections, build), joins them by array index into the
station table, and renders; all exports are client-side. Submissions flow through the gateway, not
through direct pull requests ([Submission](../operations/submission.md)); published packages enter
`ausmt-surveys`, and the next build serves them.

## The build report

`build_report.json` is the structured per-survey record of what a build produced: stations built and
stations dropped (each with the gate's reason), the survey-scoped warnings, EMTF-XML emission failures,
per-file product-emission failures, the EMTF XMLs the EDI-wins precedence rule skipped, the per-station
identity rewrites, the ingest source of each station (`edi`, `emtfxml` or `mth5`), the served-bytes
integrity result for copied EDIs, the parse-only fallbacks, the canonical-conditioning, frame and
presence notes aggregated by distinct note, the build-cache counters, per-survey wall time, and the
build's peak RSS. Its identity fields
come from the helpers that write `build.json`, so the two cannot disagree about which commits produced
a build.

The memory record is three fields, not one, because no single kernel counter is what the box needed.
`peak_rss_mib` is the parent process's high-water mark (`getrusage(RUSAGE_SELF)`), which cannot see an
MTH5 worker process at all. `peak_rss_child_max_mib` is the largest **single** worker
(`getrusage(RUSAGE_CHILDREN)`, a maximum over waited-for descendants, never a sum), read after the pool
has been joined because the counter reports nothing for a child still running; it is `null` on a serial
build. `workers` is the effective worker count the build ran with, so the box-level footprint reads as
`peak_rss_mib + workers x peak_rss_child_max_mib`. The build prints the same three numbers on one
stderr line (`build peak RSS: parent … MiB, largest worker … MiB, N workers`), and the deployed build
container is capped against them (`mem_limit`, `deploy/README.md`).

`presence` is the report of the presence rule. mt_metadata instantiates a complete run for every
transfer function it reads, whether or not the file states one, so a parse routinely carries a run id
synthesised as `<station>a`, a 0 Hz rate, a 1980 epoch window, an unnamed data logger, a 0-ohm contact
resistance and a pair of `rr*` remote-reference channels. None of those is a source assertion and none
is ever published as one; the rows record, per survey and per distinct note, which of them that
survey's parses carried, so a value the emitter drops is visible to a curator rather than silently
absent. The rows are logged as `[presence] NOTICE` lines from the same aggregation that writes them.

`run_extraction` is the other half of the same provenance question, keyed by station id: not what was
a library default, but which `>INFO` dialect asserted each real acquisition value and how confidently
it was read. Every extractor classifies its output as `formal_edi_field`, `structured_dialect`,
`pattern_extracted`, `curator_supplied` or `inferred`, and `station.json` publishes the value alone,
so this is where the class is kept. It is the difference between a logger a structured dialect stated
and one pattern-matched out of a LEMIMT free-text line. Stations whose `>INFO` asserted nothing are
omitted.

It is not public. The public listener answers `/data/build_report.json` with the 404 of a missing file,
because it is working detail of the build rather than published data. The curator workbench reads it
over the private listener, `scripts/verify.py` and the alert script read it from disk, and the doctors
ask only that the public listener refuses it. It carries no stability promise and is not a contract. Its schema is `engine/schema/build_report.schema.json` (JSON Schema draft-07, `$id`
`https://ausmt.org/schema/build-report-1.0.schema.json`); the build validates the document in its
self-check and the verify step re-checks its presence, its schema and a station-count cross-check
against the download manifest. Every survey entry is a closed object; `totals` is
`{surveys, stations_built, warnings}`.

Three things it states that nothing else does. `ingest_sources` is the only record of which stations
the EDI-wins rule resolved to EDI and which came from EMTF XML; an `emtfxml` station's served EDI is
generated, so the digest of the file the custodian supplied matches neither of its manifest rows.
`source_integrity` is the evidence that a copied custodian EDI landed byte for byte: a mismatch removes
the served file, drops its manifest row and raises a counted warning. `source_parse_fallbacks` lists
the files read through a normalised temporary copy (the mt_metadata 1.0.9 `>INFO` JSON defect, and a
`DATAID` outside the reader's station-name charset); the copy is never served or hashed, and the
custodian's bytes are what is served. `source_section_selections` is written only where it fires: it
names, per station, which `>=MTSECT` section of a multi-section source file the published transfer
function came from and how many sections went unread, because an EPI-KIT file carries an averaged
solution of record and then the per-frequency realisations that produced it. The MTH5 writers and the
reference parse of their round-trip gate read each source through the same reader, so an MTH5 holds
the same parse as the catalogue row and the EMTF XML, conditioning included.

`source_parse_failures` is a GATE, not a note. It lists the files the reader refused outright, and
`scripts/verify.py` FAILS on any entry not named in the curator's allow file
(`engine/scripts/parse-failures-allowed.txt`, one `<survey slug>/<file name>` per line, each with
its reason). It is EMPTY: the one entry it ever carried was `capricorn-2010/CP3B21.edi`, whose
`>=DEFINEMEAS` reference latitude repeats its sign character, and the pre-read conditioning now
collapses that run on a temporary copy so the station publishes.
The build itself still exits 0 on a refused file, so one malformed legacy file costs its own station
and never the whole corpus; the verifier is what stops a build that lost a station reaching a swap.

`other_processing` is written only for a served survey that declares a set of other processing or
carries a set folder: one row per set, with the bundle it published, or `null` and the reason it was
not built (`refused`). A set NOT OFFERED, because every station its map names is withheld or dropped
in this build, has `bundle` and `refused` both `null`, `stations` 0 and every row in `left_out`.
`failures` are the set files the engine reader could not read and `left_out`
the rows whose station this build did not serve, each keyed by the file's full path inside the package
(`<slug>/transfer_functions/other_processing/<id>/edi/<file>`), so a set file can never be mistaken
for the published file of the same name. A set's files are never stations and never appear in
`stations_dropped` or `source_parse_failures`. The build writes ONE counted survey warning per set
that is refused, has rows left out, or is not offered, however many rows it leaves out (the row
above lists them), and `scripts/verify.py` FAILS on a declared set with no manifest row, naming the
set and the reason. A set not offered is a state of the build, not a fault of the package, so
withholding a station never stops a deploy: verify passes it only from its report row (`bundle`
and `refused` both `null`), and only while no station that row leaves out has a served EDI file row
in the manifest; with `--surveys`, also only while no station the package's own `stations` map
names is served, and a set a served survey declares with neither a manifest row nor a report row
fails whatever its stations. Its PASS line counts the sets published and the sets not offered.

## The build log and its folds

The build log is a summary, not a per-station transcript. Several notice families describe something
survey-level, or something whose whole membership belongs in a ledger, and printing them once per
station made a corpus build roughly ten thousand lines of near-identical text. Each of those families
now prints at most one line per survey, and the membership the line no longer spells out is
machine-readable in `build_report.json` (or, for the coordinate flags, in `qc_report.json`, which
already carries every row). Nothing an operator can act on is lost by the fold; the line is a pointer
to the ledger.

- Conditioning, frame and presence notices aggregate by DISTINCT note text: one `[xml] / [frame] /
  [presence] NOTICE` line per note per survey, with the station count. A note whose text interpolates
  a per-station value would be a distinct string for every station and could never fold, so the
  identity-rewrite notes state the CLASS of rewrite only. Which station was written under which
  EMTF-XML `Site.id`, and from which custodian file, is `station_id_rewrites`. A station gets a row
  there for any of the three identity notes, because a station published under an id the `Site.id`
  pattern rejects can carry only the preserved-source-id note, and its rewrite is as real as the
  others.
- `[xml] WARN` and `[h5] WARN` fold per survey per (producer, exception class, message head) to one
  line with the count and one example file. `product_failures` carries every file, keyed by producer,
  with the producer path each fault was first seen in (`station product` or `survey bundle`). Both
  MTH5 tiers re-read the same source files, so a fault both hit is one row and one line, whether the
  bundles were written serially or drained from the worker pool. One such fault is a transfer function
  id longer than the 30 bytes mth5's summary table keeps: mth5 finds a transfer function by that
  value, so the station is recorded here and skipped rather than written where no reader could find
  it.
- `PRECEDENCE` folds to one line per survey naming the count and up to eight ids;
  `precedence_skipped` lists every superseded EMTF XML.
- The placeholder-tipper `NOTICE` folds the same way; its ledger is the existing `tipper_masked` list.
- The QC coordinate-flag notices fold per survey per flag, with the count and up to five examples.
  The near-duplicate-location notices do NOT fold: each names a distinct pair a curator must look at.

The ledger is where a fold puts what the line stops spelling out, so a library caller that runs an
ingest pass without a report has nowhere for it to land: `process_edis` and `process_emtfxml` then
print the folded line themselves rather than drop the fact. The tier-3 collection MTH5 writer is the
one emitter that still prints one line per failing file, because a collection spans surveys and has
no per-survey report entry to fold into; that tier is capped at a few hundred stations by
`collection_h5_allowed`, so its line count is bounded by construction.

The count lines (`C18 survey ...`, `C18 cache [...]`, `C18 cache kind ...`, `built N stations`, the
`QC:` summary) are unchanged, and so is every gate that stops or withholds: a `WITHHOLD`, a `GATE FAIL`, a `SKIP` and a
duplicate-id `ERROR` still name their own file or station.

Two export shapes look like frame mixing and are not drops. A rotation block that reads 0 only at periods whose transfer function is the EMPTY sentinel is one frame: exporters write 0 where they have no estimate, so the gate reads rotation angles only at periods that carry data (the Delamerian shape, 8 or 41 degrees on every estimate). A spectra ROTSPEC exactly a half-turn from the coil azimuths (ROTSPEC=180 with HX written 360, the Bollards Lagoon shape) leaves the impedance unchanged, so the station serves in the azimuth frame with the tipper sign ambiguity noted.

`stations_dropped` is the ledger every drop lands in, whatever refused it: a convention gate, a
missing coordinate or period, or the reader. Each row carries the source `file` beside the `station`
and the `reason`, because the only action a drop row can lead to is opening that file and `station`
is the id the build settled on, which for a third-party release is neither the file's name nor
usually a substring of it. `file` is not a required property: `scripts/verify.py --data-dir`
validates a report that is already on disk, and during a rollback that report is one an older engine
wrote without it.

It is a GATE too, on the same terms as its narrower sibling and against a second allow file,
`engine/scripts/stations-dropped-allowed.txt`. Entries are keyed on `<survey slug>/<source file
name>`, with the station the build wrote and the reason on comment lines above; a missing allow file
is an EMPTY list rather than a pass, a survey carrying no `stations_dropped` list at all predates the
field and FAILS, and `--allow-stations-dropped` points the gate at another file exactly as
`--allow-parse-failures` does. The file is seeded from the corpus as it stands, so a rebuild does not
go red on a pre-existing condition: capricorn-2010's five sign-convention refusals, and
`roxby-downs-2018/188_S__2.edi`, named ahead of that package's merge. The key is the FILE because the
row's `station` is settled BEFORE any `station_ids` override applies, so the Roxby row reads `188`
where the package would have published `RD18-188e`. The two gates are independent, and a file the
reader refused writes a row in both ledgers, so giving up on such a file means naming it in both allow
files: two deliberate acts for one lost station.

An `xml_failures` entry means different things by source. An `edi`-sourced station falls back to its
custodian EDI and loses only its XML download; an `emtfxml`-sourced station has no custodian file
behind it and serves nothing, and the build removes the two unverified files. Every such entry is also
counted into `warnings`, so a green build cannot hide it.
