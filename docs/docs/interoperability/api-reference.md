# AusMT data reference

This page lists the documents AusMT publishes as contracts and as a download surface, says how to key
into them, and shows worked patterns for getting bytes out. [How AusMT serves data](api-overview.md)
covers the architecture behind it, [Tool integration](tool-integration.md) covers reading the artifacts
from MT software, and the [Reference section](../reference/index.md) documents the contracts field by
field.

Counts and sizes quoted here describe the live corpus on 2026-08-21, 27 surveys and 2,625 stations,
and move with the corpus. The shapes and the rules do not.

---

## Base URL and conventions

All data lives under one prefix:

```text
/data/
```

Paths on this page are relative to the portal root, so `/data/mtcat.json` means
`<portal root>/data/mtcat.json`. The examples take that root from a `BASE` variable; set it to the
deployment you are reading from.

Paths inside the documents are relative to the data prefix, not to the document that carries them. A
manifest row whose `url` is `edi/vulcan-2022/Vulcan_A1.edi` resolves to
`/data/edi/vulcan-2022/Vulcan_A1.edi`. Join, do not template.

The manifest's `base_url` field is the escape hatch for a deployment that publishes artifacts
somewhere else. It is `""` on the live site, which means portal-relative. If it is set, join `url`
onto it instead. Rows also carry a `tier`, which is `repo` for every row in the live corpus; a `nci`
row would carry an absolute URL to a THREDDS file server and needs no joining at all. Handle both by
checking whether the `url` already starts with a scheme.

Two identifiers key almost everything:

| Identifier | Form | Example | Where it appears |
|---|---|---|---|
| survey slug | lowercase, hyphenated | `vulcan-2022` | `mtcat.json` as `survey_id`, the manifest as `bundles[].slug`, bundle filenames, product paths |
| `ausmt_id` | `au.<slug>.<station>[.<variant>]` | `au.vulcan-2022.A1` | `mtcat.json` as `station_id`, every manifest `files[]` row, `station.json` as `ausmt_id`, every GeoJSON feature |

---

## The documents

Sizes are rounded, and are there to tell you what is cheap to fetch and what is not.

| URL | Bytes | What it is |
|---|---|---|
| `/data/mtcat.json` | 511 kB | The discovery document and the contract to harvest. Portal identity, surveys, stations, collections. Start here. |
| `/data/mtcat.schema.json` | 21 kB | The JSON Schema the document above validates against; the same bytes sit at `/data/schemas/mtcat/2.0/mtcat.schema.json`. |
| `/data/products/<slug>/survey-metadata.json` | a few kB each | The per-survey metadata record, a contract: the full credit, funding, subject, identifier, citation and rights detail of one dataset/release. One per catalogued survey, embargoed ones included. |
| `/data/ausmt-survey-metadata.schema.json` | 13 kB | The JSON Schema survey-metadata.json validates against; the same bytes sit at `/data/schemas/ausmt-survey-metadata/0.1/ausmt-survey-metadata.schema.json`. |
| `/data/products/<slug>/<station>/station.json` | a few kB each | The per-station record, a contract: identity, location, band, diagnostics, distribution state, provenance, the acquisitions the source describes (`runs`) and the addressable renditions of the station (`resources`), which include the time series held at NCI. One per station, withheld ones included. |
| `/data/ausmt-station.schema.json` | 17 kB | The JSON Schema station.json validates against; the same bytes sit at `/data/schemas/ausmt-station/0.1/ausmt-station.schema.json`. |
| `/data/manifest.json` | 2.5 MB | The download index: every fetchable artifact with its size and SHA-256. |
| `/data/stations.geojson` | 773 kB | Every station that has a position, as a GeoJSON point layer. A GIS export; open it in a GIS. |
| `/data/feed.xml` | 4.2 kB | Atom feed of surveys, newest first. |
| `/data/releases/releases.json` | `404` today | The index of citable release snapshots; none has been cut yet. |

Other documents are served under `/data/` because the portal's own pages need them. They are
portal-internal, carry no contract and no stability promise, and are documented only in the Developer
section; a consumer that reads one is reading an implementation detail that can change with any
build. The three contracts above, `mtcat.json`, `survey-metadata.json` and `station.json`, each with
its schema, plus the download surface, are the whole public surface.

### `mtcat.json`

MTCAT is the document to harvest. It is small, schema-versioned and designed to be read by a catalogue
that is not AusMT. Four top-level keys carry the payload, and nothing else is emitted at the top level:

```json
{
  "portal": { "portal_id": "ausmt", "portal_name": "...", "schema": "mtcat",
              "version": "2.0", "schema_url": "mtcat.schema.json",
              "metadata_license": "CC0-1.0", "generated_at": "2026-08-21T04:12:19Z" },
  "surveys":     [ ... ],
  "stations":    [ ... ],
  "collections": [ ... ]
}
```

Read the schema version off `portal.version` rather than assuming one. This page describes 2.0, which
is what the merged engine writes. 2.0 is a MAJOR version: the 1.x document served `null` for every
undeclared optional key, served `formats: []` for a withheld survey, carried `surveys[].sources[]` and
`surveys[].changes`, and carried the library versions `mt_metadata_version` and `mth5_version` at the
top level. All four are gone. A deployment whose data build predates the change still serves a `1.2`
document with those shapes, so branch on `portal.version` if you read more than one deployment. The
library versions are no longer published in the catalogue.

The 2.0 rule is absence: an optional key the producer cannot honestly state is omitted, never `null`
and never an empty array or object. The one defined null is a station's paired `latitude`/`longitude`,
meaning the position is not published. `collections` is present only when at least one collection
exists. Test for key presence, not for `null`. `additionalProperties` stays true on every record object,
so a consumer written against one minor version reads a later one without changes.

`portal.schema_url` is served next to the document, so a harvester can validate without resolving
anything off-site; the schema's immutable `$id` is `/data/schemas/mtcat/2.0/mtcat.schema.json`, the
copy to cache by. `portal.metadata_license` is `CC0-1.0` and covers the catalogue metadata only; a
survey's data licence is the separate `license` field on its own record and varies by survey.

Survey records are identified by `survey_id` (the survey's slug). Required on every record are `survey_id`,
`title`, `organisation` and `country`. These facets are derived from the document's own `stations[]`,
from the build's download manifest and from explicit run metadata, so a harvester can size and filter a
survey without walking the station list:

| Field | Derived from | Note |
|---|---|---|
| `n_stations` | `stations[]` | `stations[]` stays authoritative if the two ever disagree. |
| `data_types` | `stations[].data_type` | A map of band to station count, in the order BBMT, LPMT, AMT, GDS; omitted for a survey with no stations. |
| `period_min_s`, `period_max_s` | per-station period ranges | Omitted when no station reports a range. |
| `n_stations_tipper` | per-station component lists | Compare against `n_stations` to read tipper coverage. |
| `sample_rates_hz` | explicit run metadata | Distinct acquisition rates in Hz, sorted ascending; omitted when no run declares one. Never inferred from instrument type or period coverage. |
| `formats` | the download manifest | The formats distributed for this survey; omitted when none is. |
| `year_start`, `year_end` | the survey's declared dates | Passed through, never inferred from file timestamps. |
| `coordinates_state` | the declared coordinate policy | `exact`, `generalised` or `withheld`; omitted when the survey declares no policy. A `withheld` state forbids `bbox` and `centroid`. |

`formats` is not curated. It is read off the manifest the same build has just written, so an embargoed
or metadata-only survey OMITS the key: its holdings and their formats are known, they are simply not
distributed, and an empty list would have said "no formats known". Absence is "no distribution
statement", never "unknown holdings".

Two curated fields join the facets in 2.0: `description`, a discovery blurb (the survey's explicit
discovery text, else its abstract when within 1200 characters, never truncated by the engine), and
`subjects[]`, rows of `{code, scheme, label?, uri?}` passed through verbatim from curation. The relation
vocabulary on `related_identifiers[]` is ten values, `References`, `IsIdenticalTo`, `HasMetadata`
and `IsDocumentedBy` having joined the 1.x six; a HasMetadata row may carry a `scheme` naming the
metadata family at the target, and an IsDocumentedBy row points at a record documenting the
activity behind the dataset (a project record, not the data bytes).

Station records are flat and small: `station_id` (the `ausmt_id`), `survey_id`, `latitude`, `longitude`
and `data_type`. `data_type` is one of `AMT`, `BBMT`, `LPMT`, `GDS` or `unknown`, derived from the
station's shortest period and which transfer functions are present. The survey does not declare it.
Latitude and longitude are nullable, paired, because a custodian can withhold a position. The schema
also carries `stations[].has_time_series` (the constant `true`, present only where the catalogue has
verified that a time-series resource for that station EXISTS in an external archive) and its survey
count `n_stations_time_series_verified`. Both are TRUE-OR-ABSENT: `false` is never emitted and a
missing key asserts nothing, so never read absence as verified non-existence.

The flag is an EXISTENCE claim, not an access one, and the difference is load-bearing if you build on
it. It follows the verified-resource register for every station, embargoed ones included, because an
embargo is a statement about who may fetch the file and not about whether it was recorded; an outage
at the archive never moves it either. So a station can carry `has_time_series` while publishing no
route to it at all. The route detail is a separate assertion, and it lives on the station record
(below), where the access gate has already been applied.

Every field, including the credit and provenance blocks and the access fields, is documented field by
field in the [MTCAT schema reference](../reference/mtcat-schema.md), which also explains how to read a
served record. The normative artifact is the schema itself.

### `stations.geojson`

An RFC 7946 `FeatureCollection` of `Point` features, one per station that has a position, in WGS84
(GeoJSON's only coordinate reference system, so there is nothing to set). It exists so you can put the
corpus on a map without first writing a script against the positional catalogue.

In QGIS: **Layer > Add Layer > Add Vector Layer**, set Source Type to **Protocol: HTTP(S)**, and paste
the URL:

```text
<portal root>/data/stations.geojson
```

The same URL works anywhere that reads GeoJSON over HTTP, and with `ogr2ogr` for a local conversion:

```bash
BASE=${AUSMT_BASE:?the portal root you are reading from}
ogr2ogr -f GPKG stations.gpkg "/vsicurl/$BASE/data/stations.geojson"
```

The document is a `FeatureCollection` whose members are `type` and `features`; a build with no
positioned stations emits `{"type": "FeatureCollection", "features": []}`. Each feature is
`{"type": "Feature", "geometry": {"type": "Point", "coordinates": [longitude, latitude]}, "properties": {...}}`,
and the geometry is never null. The properties are seven flat members, chosen to be joinable and to
keep the file small:

| Property | Type | Definition |
|---|---|---|
| `ausmt_id` | string | the station identifier, the join key to the download manifest and to `station.json` |
| `station` | string | station id within its survey |
| `survey` | string | survey display name |
| `survey_id` | string or null | survey slug, the join key to `mtcat.json` |
| `data_type` | string or null | band classification, for example `BBMT` |
| `period_min_s` | number or null | shortest period in the transfer function, seconds |
| `period_max_s` | number or null | longest period, seconds |

Properties are flat and few because a GIS attribute table cannot render nesting. Licence and credit are
deliberately not repeated per feature: they are survey-level facts, and `mtcat.json` owns them. Join on
`ausmt_id` or `survey_id` for anything else.

Two membership rules, and they are the same rules the catalogue follows:

- a station whose position the custodian withholds is absent, rather than present with a null
  geometry. A null-geometry feature parses but nothing draws it, so it would be an invisible row. The
  station itself is not hidden: it keeps its `mtcat.json` entry (with paired null coordinates) and its
  `station.json`, whose `coordinate_policy` reads `withheld`;
- a station whose position is generalised is here, at the same 0.1° cell the catalogue serves, so a
  point can sit up to about 5 km from the true site. Nothing is rounded twice.

An embargoed survey's stations are on this layer. An embargo withholds bytes, never discovery, and
this document carries no bytes.

### `feed.xml`

A minimal Atom 1.0 feed at `/data/feed.xml`, not at the site root. One entry per dated survey, newest
first, 27 entries in the current corpus:

```xml
<entry>
  <id>tag:ausmt:vulcan-2022</id>
  <title>Vulcan 2022</title>
  <updated>2026-07-27T00:00:00Z</updated>
</entry>
```

| Element | Obligation | Definition |
|---|---|---|
| `entry/id` | mandatory | `tag:ausmt:<slug>`, so the entry id carries the survey slug |
| `entry/title` | mandatory | the survey display name |
| `entry/updated` | mandatory | the survey's date, as an ISO 8601 timestamp |
| `entry/link` | optional | emitted only when the build is given a site base URL |

The entry id carries the slug, so resolve the survey from there; entries carry no `<link>` element,
because the production invocation supplies no site base URL. A survey's date is the latest of its
release-note dates and its rights declaration date, falling back to 31 December of its last acquisition
year; a survey with no date at all is omitted rather than given an invented one. The feed's own
`updated` is the newest entry date, not the build time, so two builds of the same surveys produce a
byte-identical feed.

---

## Download inventory: manifest.json

`/data/manifest.json` is the index of every downloadable artifact: what exists for a station or a
survey, in which format, where it is served, and with what size and SHA-256. It is the download index,
not a metadata contract. What it promises is the row shape: every row of `files[]` and of `bundles[]`
carries `url`, `size`, `sha256`, `format`, `tier` and `license`, and the build validates the document
against `engine/schema/manifest.schema.json` (JSON Schema draft-07, `$id`
`https://ausmt.org/schema/manifest-1.0.schema.json`) before publishing it. The portal's own download
resolver reads the same document. Where this page and the schema disagree, the schema is right.

The schema defines six top-level keys: `generated_count` (integer, `len(files) + len(bundles)`, a
cheap sanity check after parsing), `base_url` (optional string, `""` meaning portal-relative), `files`
(one row per downloadable file per station), `bundles` (one row per pre-built per-survey download),
`curves` and `other_processing`. `curves` is not a download list: it names the portal's own per-survey
display files, one per catalogued survey with its size and digest so a build can be checked, and it
covers embargoed surveys, whose files carry the same emptied curves the portal shows.
`other_processing` lists the downloads of a survey that are not its published processing (see
[Other processing of a survey](#other-processing-of-a-survey)). `generated_count` counts neither,
and the rules below are about `files` and `bundles`.
The document root is open, and the build adds two keys beside them: `mth5_version` and
`mt_metadata_version` (each a string, or `null` when the library was not importable in the build
environment, as in an EDI-only build), the versions of the `mth5` and `mt_metadata` libraries the served
MTH5 files and bundles were written with. A consumer of a `<slug>-tf.h5` reads the exact library
version from the same index that carries its size and digest. An empty deployment emits
`{ "generated_count": 0, "base_url": "", "mth5_version": ..., "mt_metadata_version": ..., "files": [],
"bundles": [] }`. Rows are closed (`additionalProperties: false`), so an unrecognised key in a row is a
validation failure rather than a local extension.

| Key | In | Type | Meaning |
|---|---|---|---|
| `url` | both | string or null | where the artifact is served. A `repo` row is a portal-relative path joined onto `base_url`; an `nci` row is an absolute THREDDS file-server URL; `null` only when an `nci` survey has no resolvable base. A served filename is not derivable from the station id, so read the path rather than templating one. |
| `size` | both | integer | bytes of the served artifact |
| `sha256` | both | string, 64 hex | SHA-256 of the bytes the server hands you |
| `format` | both | string | `edi`, `emtfxml` or `mth5` in `files[]`; `edi-zip`, `xml-zip` or `mth5` in `bundles[]`. `mth5` in `files[]` is one station's transfer function; in `bundles[]` it is the whole survey's. |
| `tier` | both | string | `repo` or `nci` |
| `license` | both | string | the survey's licence as declared. A row exists only for a redistributably licensed survey, so it is always a redistributable one. A `LICENSE.txt` carrying it rides inside each zip; the MTH5 bundle carries it as `release_license` on `Experiment/Surveys/<slug>`. |
| `canon_license` | both, optional | string | the de-aliased licence id; group and compare on this, not on `license` |
| `custodian` | both, optional | string or null | custodian of record, falling back to the survey's organisation |
| `survey` | both | string | the survey's display name, not the slug |
| `ausmt_id` | `files[]` | string | `au.<slug>.<station>[.<variant>]`, the join key to `mtcat.json` `stations[].station_id` and to `station.json`. To filter by slug, test for the prefix `au.<slug>.` |
| `station` | `files[]` | string | station id within the survey |
| `slug` | `bundles[]` | string | the survey slug, the key used in bundle filenames; group bundles per survey on this |
| `n_stations` | `bundles[]` | integer | stations inside the bundle |

Four rules govern how to read it.

URLs are portal-relative by default. The served forms are `edi/<slug>/<file>.edi`,
`xml/<slug>/<station>.xml`, `h5/<slug>/<station>.h5`, `bundles/<slug>-edi.zip`, `bundles/<slug>-xml.zip`
and `bundles/<slug>-tf.h5`. The portal joins each url onto its configured data base, so moving a tier
to NCI is a manifest change with no consumer edits. Handle both tiers by checking whether the `url`
already starts with a scheme.

Integrity across builds. Every digest is of the served bytes. A served EDI, a served EMTF XML and the
two per-survey zips over them are byte-reproducible across builds given a fixed zlib and, for a
written file, a fixed mt_metadata: the writer stamps its own name and version into the EDI's HEAD
block, so a toolchain bump moves the digest of every generated EDI without any change to the transfer
function, and a copied custodian EDI is unaffected. Two clock-dependent fields would otherwise carry a
build clock, an EMTF-XML-sourced station's EDI `FILEDATE` and every served EMTF XML's `CreateTime`, and
the build stamps both from the creation date the source document declares, as mt_metadata reads it:
for an EDI source, the `INFO` block's declared creation time where it has one and its `FILEDATE`
otherwise; for an EMTF-XML source, that document's own `CreateTime`; and where the source declares no
date at all, the null instant `1980-01-01T00:00:00+00:00`. A station whose EDI this build generates
therefore agrees with its EMTF XML about when the transfer function they render was created, both
renditions being stamped from that one declared date. A copied custodian EDI is served as its
custodian wrote it and keeps that file's own `FILEDATE`. Within
those pins the SHA-256 is a stable cross-build invariant. The transfer-function MTH5 embeds timestamps
and UUIDs and is not byte-reproducible: its SHA-256 is a per-build download-integrity hash, not a
cross-build invariant.

The manifest lists only what AusMT serves. Only redistributably licensed surveys with an open access
level appear. A non-served station has no row and the portal routes it to the source archive; an
embargoed survey has no rows at all, so there is no access error to handle and no request to make. The
manifest is also the only statement of which formats a station has.

The MTH5 products are flag-gated. The deployment's `flags:` configuration enables them:
`survey_h5_enabled` produces the per-survey transfer-function MTH5 bundle and `station_h5_enabled` the
per-station MTH5 files, and both ship enabled; the collection-level producer and its portal tile ship
disabled. The EDI, the EMTF XML, the EDI zip and the EMTF-XML zip are unconditional for a served
survey. The manifest is authoritative for what a build produced, whatever its configuration says.

The schema id carries the version. A minor update may add optional keys; an incompatible change bumps
the major version and ships as a separate schema file, mirroring the MTCAT policy.

### Time-series routes: ts_access.json

The manifest indexes what AusMT serves. The raw and level-1 time series are held at NCI, so they are
not in it. `/data/ts_access.json` (and its twin at `/data/products/ts_access.json`, byte-identical) is
the route detail for those hand-offs, and it makes the same kind of promise the manifest does: not its
content, its row shape.

```json
{"au.example-2021.S07": {"raw_packed": {"bytes": 9868836788, "url_path": "my80/.../S07 [REMOTE].zip"},
                         "level1_mth5": {"bytes": 20360000, "url_path": "my80/.../S07.h5"}}}
```

Three keys deep: an `ausmt_id`, a level token, then a row. Every row carries `url_path` (string, the
archive's own path relative to the NCI THREDDS fileServer root
`https://thredds.nci.org.au/thredds/fileServer/`, verbatim and unencoded), and carries `bytes` (a
positive integer, the archive's own size) wherever the register states the file's size. Every row the
current build publishes carries both. Where a register entry records no size the key is absent rather
than zero, so a missing `bytes` reads as "size not asserted" and never as an empty file. The tokens
this build can publish today are `raw_packed`, `level0`, `level1_mth5` and `level1_netcdf`, which is a
snapshot of the current vocabulary rather than a closed set: read it with the additive rule below.
`level2` never appears, because that tree holds transfer functions rather than time series.

Evolution is additive only. New level tokens and new per-level keys may appear; `url_path` will not
leave a row, and neither key will change meaning or type. Absence is the negative answer, not an
unknown one: a station or a level that is not in the document has no verified open route, and every key
in the document is an `ausmt_id` the same build published in `mtcat.json`. The file is written only
when at least one station has such a route, so a deployment with none serves no document at all rather
than an empty one.

### Per-survey hand-off documents: `pages/fetch/<slug>.json`

For every survey with at least one routed time-series row, the build writes
`/data/pages/fetch/<slug>.json`: the hand-off document the survey page's "Build a download script"
cards fetch, in exactly the shape the portal's Select and download flow writes for a selection
(`handoff.json` in the metadata pack), without the `generated` stamp.

```json
{"note": "AusMT hosts none of these files and fetches none of them. ...",
 "scope": {"stations": 3, "levels": "all"},
 "time_series_collection": {"name": "NCI-AuScope Magnetotelluric Collection",
                            "doi": "10.25914/mtjg-jp22", "landing": "https://doi.org/10.25914/mtjg-jp22"},
 "stations": [
   {"ausmt_id": "au.example-survey.EXAMPLE01", "station": "EXAMPLE01", "survey": "Example Survey",
    "slug": "example-survey", "survey_version": "1.0.0",
    "levels": [
      {"level": "raw_packed",
       "url": "<site base>/go/ts/example-survey/EXAMPLE01/raw_packed",
       "bytes": 9868836788, "filename": "EXAMPLE01 [REMOTE].zip",
       "archive_url_comment": "https://thredds.nci.org.au/thredds/fileServer/my80/.../EXAMPLE01%20%5BREMOTE%5D.zip"}]}]}
```

The served document carries each `url` absolute on the site base (the placeholder above stands for
it). `scope.stations` counts every station the survey serves; `stations` carries only those with a
routed row, each with its levels in the vocabulary's order. Each `url` is the AusMT route the front
door answers with a 302 to the archive, which is the string to fetch; `archive_url_comment` is the
archive's own address, for reference. `bytes` is `null` where the register states no size, and
`filename` is the archive's own basename. A survey with no routed row has no document, so a 404
here means the same as an absent `ts_access.json` entry. The document is pinned from both sides
against `contract/fetch_handoff.json`.

---

## Fetching data today

These are the patterns for the current build, as opposed to the frozen snapshots described under
[the releases tier](#the-releases-tier). There is no key to obtain and no quota to stay under, and every
response carries `Access-Control-Allow-Origin: *`, so a browser application can fetch it cross-origin.

Every example sets `BASE` to the portal root it reads from, and joins the site-relative paths onto it.

The portal's own About page carries a short quickstart. This is the long version.

Everything below fetches bytes AusMT serves. The station's raw and processed TIME SERIES are not
among them: they live at NCI, and a station record points at them rather than carrying them. See
[Time-series rows point off-site](#time-series-rows-point-off-site-and-are-the-only-rows-that-do).

### Whole-survey bundles

One request per survey, keyed by the survey slug (`vulcan-2022` and the like). Each published survey is
packaged three ways:

```text
/data/bundles/<slug>-edi.zip     every served station of that survey as EDI
/data/bundles/<slug>-xml.zip     the same stations as EMTF XML
/data/bundles/<slug>-tf.h5       the survey's transfer functions as MTH5
```

```bash
BASE=${AUSMT_BASE:?the portal root you are reading from}
curl -O "$BASE/data/bundles/vulcan-2022-edi.zip"
```

A `LICENSE.txt` rides inside each zip, carrying that survey's licence and its required attribution.
The MTH5 bundle is a single HDF5 file, so its licence is an attribute instead:
`Experiment/Surveys/<slug>` carries `release_license`, alongside `project_lead.author`, the ORCID and
the funding source.

To find a slug, read `/data/mtcat.json`. Its survey records carry the slug under `survey_id`, and the
manifest's `bundles[]` rows carry it under `slug`.

### Other processing of a survey

Some surveys also offer another processing of some of their stations: the custodian's files of a
solution other than the one AusMT publishes, offered so a user can compare the two and decide. Each
such set is one zip, EDI only:

```text
/data/bundles/<slug>-processing-<id>-edi.zip
```

The map, the curves, the station pages and every other download show the published processing. A set
is never a survey or a station: it has no catalogue row, no station record, no EMTF XML and no MTH5,
and it is listed in the manifest's top-level `other_processing` list rather than in `files` or
`bundles`. One row per set. A row carries the keys of a `bundles` row with the same meanings, plus
the set's own `id` and `label`, so code that reads a bundle row reads a set row:

| Key | Type | Meaning |
|---|---|---|
| `survey` | string | the survey's display name, as in its `bundles` rows |
| `slug` | string | the survey slug |
| `id` | string | the set id, from the survey package's `other-processing.yaml` |
| `label` | string | the set's display name |
| `format` | string | `edi-zip`: a zip of EDI files, as in a `bundles` row |
| `url` | string | `bundles/<slug>-processing-<id>-edi.zip`, joined onto `base_url` |
| `size` | integer | bytes of the zip |
| `sha256` | string, 64 hex | SHA-256 of the zip |
| `tier` | string | always `repo`: a set is served from the build's own `bundles/` |
| `license` | string | the survey's licence, as its `survey.yaml` states it |
| `canon_license` | string | the canonical id of that licence |
| `custodian` | string or null | the custodian of record |
| `n_stations` | integer | EDI files in the zip, one per published station |

A survey's sets are described for a reader in the Other processing section of its survey page,
`/surveys/<slug>#other-processing` ([what the section states](../developer/discoverability.md#the-pages-tier)),
which the portal's survey drawer links to; the set bundles are not in that page's JSON-LD
`distribution`.

No `other_processing` url is ever also a `files` or `bundles` url. A set is offered only for a survey
whose own EDI zip is served, and holds only stations whose EDI that build served; a set none of
whose stations that build served is not offered and has no row. The zip is
byte-reproducible on the same terms as the survey EDI zip. Every member sits under one top-level folder,
`<slug>-processing-<id>/`, so two zips unpacked together cannot overwrite each other:

| Member | What it is |
|---|---|
| `LICENSE.txt` | the survey's licence and attribution, the same text the survey's own zips carry |
| `README.txt` | what the set is, who processed it and on what evidence, when the files were written, the software, the source record, item and folder, the curator's note, what the files do and do not state, and the survey's licence and its citation as the survey page prints it |
| `FILES.csv` | one row per EDI, columns below |
| `<station id>.edi` | the custodian's file, byte for byte, named by the published station id it belongs to |

`FILES.csv` columns, in this order:

| Column | Meaning |
|---|---|
| `station_id` | the published station id |
| `file` | the member's name in this zip |
| `source_path` | `<folder>/<original file name>` inside the source download |
| `sha256`, `bytes` | of the file, identical to the member |
| `label_in_file` | the file's `DATAID` label, read as the build reads a station's label (the `survey.yaml` reference, section 11.4), surrounding double quotes dropped, blank where it finds none. It is the custodian's label and not a join key: in a custodian's set it can equal another station's file name. Join on `station_id`. |
| `declared_rotation_deg` | the `ZROT` the file declares; blank where it declares none or more than one value |
| `periods` | periods the engine reader reads from the file |
| `removed_xy`, `removed_yx` | per mode, the periods where the file's apparent-resistivity or phase block carries the file's `EMPTY` value while that mode's impedance is a number: points the processor marked as removed that the impedance still carries. Blank where the file declares no `EMPTY` value. |
| `latitude`, `longitude`, `elevation_m`, `start`, `end` | the published station's position, elevation and occupation window, exactly as the survey serves them; blank where the survey states none. A set file's own header fields may be placeholders. |

25 of the 27 live surveys have bundles, three each, which is the 75 rows in the manifest's `bundles`
list. The two that do not are the embargoed ones.

### Per-station fetch through the manifest

Fetch `/data/manifest.json` once, filter its `files` rows by `format` (`edi`, `emtfxml` or
`mth5`) and by `survey`, then fetch `/data/` joined to each row's `url` and check the bytes against that
row's `sha256`.

Go through the manifest rather than building paths yourself. A served filename is not derivable from the
station id, so the manifest is the only correct way to locate one station's file. In the current corpus,
station A1 of `vulcan-2022` is served as `edi/vulcan-2022/Vulcan_A1.edi`.

A served station has up to three rows, one per distributed format:

```text
/data/edi/<slug>/<file>.edi     the station's transfer function as EDI
/data/xml/<slug>/<station>.xml  the same station as canonical EMTF XML
/data/h5/<slug>/<station>.h5    the same station as a transfer-function MTH5
```

The EDI is the custodian's own file for a station submitted as EDI, and one mt_metadata generated from
the same transfer function for a station submitted only as EMTF XML. The station's `station.json` says
which: its `provenance.input_sha256` is the digest of the file the custodian supplied, and it equals the
manifest `edi` row's `sha256` exactly when the served EDI is that file. [EDI is the citable
artifact](tool-integration.md#edi-is-the-citable-artifact) says what that means for a digest check. The
manifest is also the only statement of which of the three a station has: in the live corpus 246
stations of one survey have an EDI and an EMTF XML but no per-station MTH5.

`mth5` is the one token that means two different things depending on which list it came from. A
`files[]` row with `format: "mth5"` is ONE station; a `bundles[]` row with the same token is the whole
survey in one file. Filter on the list first, then the format, or a per-survey bundle will arrive where
a per-station file was expected. Both are transfer functions only, never time series.

The per-station MTH5 is the format to take when a tool wants one station with its metadata attached and
the survey bundle would be an oversized fetch. It is also the largest of the three per-station files by
some margin, because HDF5 pays its structural cost once per file rather than once per survey. Take the
survey bundle when you want the whole survey.

```bash
BASE=${AUSMT_BASE:?the portal root you are reading from}
curl -s "$BASE/data/manifest.json" \
  | jq -r '.files[] | select(.survey=="Vulcan 2022" and .format=="edi") | "\(.url) \(.sha256)"' \
  | while read -r url sha; do
      curl -s -O "$BASE/data/$url"
      echo "$sha  $(basename "$url")" | shasum -a 256 -c -
    done
```

The same loop in Python, standard library only:

```python
import hashlib, json, os, urllib.request
BASE = os.environ["AUSMT_BASE"]             # the portal root you are reading from
man = json.load(urllib.request.urlopen(f"{BASE}/data/manifest.json"))
for r in man["files"]:
    if r["survey"] != "Vulcan 2022" or r["format"] != "edi": continue
    body = urllib.request.urlopen(f"{BASE}/data/{r['url']}").read()
    assert hashlib.sha256(body).hexdigest() == r["sha256"], r["url"]
    open(r["url"].split("/")[-1], "wb").write(body)
```

The `files` filter above matches on the survey DISPLAY name, which is what a manifest row carries,
not the slug. `au.<slug>.` as a prefix test on `ausmt_id` works too and is less fragile.

An embargoed survey has no rows in the manifest at all. Its bytes are withheld by construction, so
there is nothing to request and no access error to handle, while its catalogue record stays public.

### Bounding-box fetch

`/data/mtcat.json` carries every station as a flat record in `stations[]`: `station_id` (the
`ausmt_id`), `survey_id`, `latitude`, `longitude` and `data_type`. Filter those records to the box, join
to the download manifest on `ausmt_id` (the one identifier a station record and a manifest row both
carry), then fetch each matched row's `url` under `/data/` and check its `sha256`.

```python
import hashlib, json, os, pathlib, urllib.request
BASE = os.environ["AUSMT_BASE"]             # the portal root you are reading from
W, S, E, N = 133.0, -30.0, 135.0, -28.0     # west, south, east, north
cat = json.load(urllib.request.urlopen(f"{BASE}/data/mtcat.json"))
ids = {st["station_id"] for st in cat["stations"]
       if st["latitude"] is not None and st["longitude"] is not None
       and S <= st["latitude"] <= N and W <= st["longitude"] <= E}
man = json.load(urllib.request.urlopen(f"{BASE}/data/manifest.json"))
for row in man["files"]:
    if row["ausmt_id"] not in ids or row["format"] != "edi": continue
    body = urllib.request.urlopen(f"{BASE}/data/{row['url']}").read()
    assert hashlib.sha256(body).hexdigest() == row["sha256"], row["url"]
    out = pathlib.Path(row["url"])          # mirror the manifest path, do not flatten it
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(body)
```

Two coordinate caveats apply to any box filter.

A station whose position its custodian withholds carries `null` in `latitude` and `longitude`, always
as a pair, so the example tests both for null before comparing and those stations are excluded rather
than compared. A null is not a position, and no box contains one. Do not leave that to the language.
JavaScript reads `null` as `0` in a numeric comparison, which silently treats a withheld station as if
it sat at 0°, 0° instead of dropping it.

A station whose position is generalised at the custodian's request is served rounded to a 0.1° cell,
roughly 11 km, so a box edge is approximate. A generalised station can land on the wrong side of it by
up to 0.05°. The survey record's `coordinates_state` says whether a survey's positions are `exact`,
`generalised` or `withheld` (a mixture reads `generalised`) and is omitted when the survey declares no
policy; each station's `station.json` carries `coordinate_policy` when its own position is not exact,
and omits the key when it is.

One practical note. A box crosses surveys, and two surveys can hold a station with the same filename, so
write files out under the manifest's `url` path rather than flattening them to a basename or you will
lose one of the pair.

---

## Per-station products

Each station has a small product directory:

```text
/data/products/<slug>/<station>/station.json
/data/products/<slug>/<station>/dimensionality.json
```

`station.json` is the per-station record and a public contract. It carries identity, location, band and
period range, the derived diagnostics, the processing strings read from the source file, the
distribution state, the coordinate QC verdict, any canonical conditioning notes, and a `provenance`
block naming the input file and its SHA-256. It is documented field by field in
[Per-station products](../reference/station-products.md); its schema is served at
`/data/ausmt-station.schema.json` and, under the `$id` the schema states for itself, at
`/data/schemas/ausmt-station/0.1/ausmt-station.schema.json`. Version 0.1 is a draft, so the bytes at
that route can widen; fetch the schema rather than validate against a cached copy.

Two blocks describe the station rather than the record. `runs` is the acquisition: the run ids, the
window, the nominal rate, the logger and the channels the source metadata states. It is ABSENT on most
stations, and absence means run metadata was not asserted, never that no run occurred. `resources` is
the addressable things that represent this station or contain it: the served renditions and the
archives containing them, each with the `path` the download manifest records for the same bytes, and
the station's recorded time series held at NCI. A served resource references its path and never
restates a hash, so `manifest.json` stays the checksum authority. Both are documented in
[Per-station products](../reference/station-products.md#116-runs).

The phase-tensor screening result (`classification`, `skew_beta_median_deg`, `pct_periods_3d`,
`method`) is a member set of `station.json`'s `diagnostics`, carrying the `note` that says "screening
diagnostic, not an interpretation product". Treat it as a filter and not as a finding.

`dimensionality.json` is served alongside `station.json` and is not a contract: it states the same
screening result, and it is kept because removing a served file is a deprecation with its own notice.
One request to `station.json` answers both; do not build on the sidecar's shape.

The two files are gated differently, and the difference matters if you loop over stations:

| | Open survey | Withheld survey |
|---|---|---|
| `station.json` | Full record | `200`, with `"withheld": true`, an `access` block, and no derived science and no `resources`; `runs` only on an embargoed survey's record, reduced to when the station was occupied and by which logger and magnetic sensors |
| `dimensionality.json` | Full record | `404`, never written |

So `station.json` always resolves and is worth requesting for any station; `dimensionality.json` should
only be requested when the survey's `access` is `open`. Check `mtcat.json` first, and do not treat that
`404` as a transport error.

There is no index of product directories. Directory listing is off. Build the paths from the
`survey_id` and the station part of the `station_id` in `mtcat.json`, which is safe here because the
product path uses the station id verbatim, unlike an artifact filename.

### Time-series rows point off-site, and are the only rows that do

A `resources` row with `kind: time_series` describes the station's recording in the NCI THREDDS
archive. AusMT stores none of those bytes, proxies none and repackages none, so the row carries no
`path`, no checksum and no `manifest.json` entry. What it carries instead:

| Member | What it is |
|---|---|
| `access_url` | The absolute, percent-encoded download route, always under `https://thredds.nci.org.au/thredds/fileServer/`. Fetch it directly; it is a public URL. |
| `repository` | `NCI`, the controlled token naming who holds the bytes. |
| `processing_level` / `packaging` / `format` | Which product this is: `raw` + `packed_archive` + `zip` for the custodian's packed recording, `level0` or `level1` + `mth5` or `netcdf` for the derived products. |
| `bytes` | The archive's own stated size. Read it as an estimate, not a content-length: THREDDS states sizes to four significant digits, so above a few kilobytes this is that figure converted, and the byte you get is the byte the server sends. Measured across every published row (2026-08-24), the estimate ran LOW rather than high in every case, by at most 0.1%. |
| `note` | `verified against NCI THREDDS on <date>`, the day an out-of-band crawl read the file. The build makes no network call, so it verifies nothing and says nothing of the kind. |

One row per product level, and a level with nothing verified produces NO row rather than a row with an
empty route. A row appears only where the register marks the match `verified`, so a match a curator has
not yet ruled on publishes nothing; the archive's `level_2` tree holds transfer functions rather than
time series and is excluded from this kind entirely.

`has_time_series` in `mtcat.json` and these rows answer DIFFERENT questions and will disagree by
design: the flag says a recording exists, the rows say AusMT can point you at one. A withheld or
position-generalised station carries the flag and no row. Read the flag for discovery and the row for
fetching, and never derive one from the other.

The portal also offers `/go/ts/<survey>/<station>/<level>`, a redirect that answers `302` with the same
`access_url`. It exists so the hand-off can be counted at the front door, and it resolves only for
stations whose rows are published. It is a portal route rather than part of this contract: build on
`access_url`, which is the address itself.

---

## Selecting a format

Three transfer-function formats are distributed, and which ones exist for a survey is stated, never
implied.

`mth5` is the one token that appears at both granularities, so read the list it came from rather than
the token alone: a `files[]` row is one station's transfer function, a `bundles[]` row is the whole
survey's.

| Format token | Where it appears | Granularity |
|---|---|---|
| `edi` | manifest `files[].format` | per station |
| `emtfxml` | manifest `files[].format` | per station |
| `mth5` | manifest `files[].format` | per station |
| `edi-zip` | manifest `bundles[].format` | per survey |
| `xml-zip` | manifest `bundles[].format` | per survey |
| `mth5` | manifest `bundles[].format` | per survey |

The manifest is the answer that always works, because it is the thing the formats are derived from:

```python
import collections, json, os, urllib.request
BASE = os.environ["AUSMT_BASE"]             # the portal root you are reading from
man = json.load(urllib.request.urlopen(f"{BASE}/data/manifest.json"))
per_station = collections.Counter(r["format"] for r in man["files"])
per_survey = collections.Counter(b["format"] for b in man["bundles"])
print(per_station, per_survey)
```

That prints `Counter({'edi': 2389, 'emtfxml': 2389, 'mth5': 2143})` and
`Counter({'edi-zip': 25, 'xml-zip': 25, 'mth5': 25})` against the current corpus. To ask the same
question per survey, group `bundles` by `slug`.

MTCAT carries a shortcut. Each survey record has a `formats` list derived from that same manifest during
the same build, so a harvester can filter without fetching 2.5 MB:

```python
import json, os, urllib.request
BASE = os.environ["AUSMT_BASE"]
cat = json.load(urllib.request.urlopen(f"{BASE}/data/mtcat.json"))
for s in cat["surveys"]:
    if "xml-zip" in s.get("formats", []):
        print(s["survey_id"])
```

The key is present only when at least one format is distributed. An embargoed or metadata-only survey
OMITS it: its holdings and their formats are known, they are simply not served, and MTCAT 2.0 has no
empty-array state to say so with. A producer with no manifest to derive from omits it too. So absence
means "no distribution statement", never "nothing exists", and the example above reads a missing key
as an empty list only because it is selecting surveys to download from.

---

## Watching for new or changed data

Two documents answer two different questions.

`feed.xml` answers "has a survey been added or updated?". It is an Atom feed, so an existing feed
reader handles it, and the entry id carries the slug you would then fetch.

`mtcat.json` answers "is what I hold still current?". Its `portal.generated_at` is the build timestamp,
and it changes on any rebuild, including one that only changed a survey's metadata:

```bash
curl -s "$BASE/data/mtcat.json" | jq -r .portal.generated_at
```

A polling client should not download the document to find that out. Every response carries an `ETag`,
so send a conditional request and an unchanged document costs a `304` instead of 511 kB:

```python
import json, os, urllib.request
BASE = os.environ["AUSMT_BASE"]                 # the portal root you are reading from
known_etag = None                               # persist this between polls; None on the first one
req = urllib.request.Request(f"{BASE}/data/mtcat.json")
if known_etag:                                  # from the previous poll
    req.add_header("If-None-Match", known_etag)
try:
    resp = urllib.request.urlopen(req)
    known_etag = resp.headers.get("ETag")
    generated_at = json.load(resp)["portal"]["generated_at"]
except urllib.error.HTTPError as e:
    if e.code != 304: raise                     # 304 means nothing changed
```

A `HEAD` request returns the same `ETag` without the body, if all you want is the comparison. Poll the
catalogue, not any other document: the small build-identity file the portal footer reads is
portal-internal and carries no stability promise.

Poll gently. The site is one small server, the data changes on the order of days, and there is no
rate limiter to protect it from a tight loop.

---

## The releases tier

The documents above describe the current build, and the current build moves. Build directories are
pruned and the pointer to the current build is swapped every rebuild, so neither is a citable target.

The release tier is the citable one. It freezes one build's catalogue surface (`mtcat.json`,
`surveys.json`, `manifest.json`) plus every per-survey bundle into `/data/releases/<tag>/`, writes a
`release.json` provenance document beside them, and updates a newest-first index at
`/data/releases/releases.json`.

```text
/data/releases/releases.json          the index: tag, cut time, doi, build_id, counts, path
/data/releases/<tag>/release.json     that release's own record, including per-file size + sha256
/data/releases/<tag>/datacite.json    a DataCite record, prepared but not submitted
/data/releases/<tag>/mtcat.json       the frozen catalogue surface
/data/releases/<tag>/bundles/         the frozen artifacts
```

Every copied bundle is re-hashed from the bytes that landed in the release directory and checked
against the manifest's own SHA-256 claim. Any mismatch fails the cut and leaves no release behind. An
existing tag is never overwritten.

No release has been cut yet. `/data/releases/releases.json` returns `404`, and the portal's
Releases page says "No releases cut yet" and names the document it looked for.

A consumer should copy that distinction. A `404` or an empty `releases[]` means none is published. Any
other error means this request could not find out, which is a different fact and usually an operator's
problem.

The tooling mints nothing. It prepares a DataCite record that can be submitted as it stands, with the
minted DOI stamped back into the release that already exists. Until then a release's `doi` is `null`,
and a consumer renders that as plain text rather than as a link.

The documents are specified in the [Releases tier reference](../reference/releases.md), and the policy
is in [Versioning and releases](../data-model/versioning.md).

---

## What the portal does that this page does not

The browser portal builds custom downloads from an arbitrary station selection, zips them client-side
and writes a citation pack (`CITATIONS.txt`, `citations.bib`, `citations.ris`) into the archive. That
work happens in the browser, from the same documents listed above, and there is no server endpoint
behind it. If you want the same result from a script, select from `mtcat.json`, fetch through the
manifest, and take the citation from the survey's `/data/products/<slug>/survey-metadata.json`: its
`citation` block names the identifier to cite (`preferred_identifier`) or carries the custodian's own
wording (`preferred_text`), and its `creators[]` (in citation order), `title`, `dates.issued` and
`organisations[]` (the publisher role) are the citation's parts. The block is specified in
[Survey metadata](../reference/survey-metadata.md#the-citation-block). Where a survey carries no
citation block yet, AusMT has made no assertion about its preferred citation.
