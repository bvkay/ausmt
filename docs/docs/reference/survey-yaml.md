# survey.yaml reference

`survey.yaml` is the survey-level metadata document inside a survey package. Every package contains
exactly one, and it is the single source of survey metadata for the whole system: the validator checks
it, the engine reads it to build the portal's data files and the MTCAT discovery document, and the
portal renders it. No survey metadata is hard-coded anywhere else.

## Normative artifact

| | |
|---|---|
| Normative artifact | the survey validator, `validate_survey.py`, in the survey repository's `_validation/` directory |
| Public copy | [`gateway/tests/fixtures/vendored_validation/validate_survey.py`](https://github.com/bvkay/ausmt/blob/main/gateway/tests/fixtures/vendored_validation/validate_survey.py), pinned and kept in step |
| Worked examples | `ausmt-surveys/_template/survey.yaml` and `ausmt-surveys/_example/` |
| Document version | declared per document in `schema_version` |
| Enforced at | submission, and again at the publication gate with `--strict` |

There is no JSON Schema artifact for `survey.yaml`. The validator is the definition. Where this page and
the validator disagree, the validator is right.

## Outcomes

The validator returns one of three outcomes per package.

| Outcome | Meaning |
|---|---|
| `PASS` | every required check is satisfied |
| `WARNING` | the package is valid, but something should be looked at |
| `FAIL` | publication is blocked until it is corrected |

`--strict`, which the publication gate uses, escalates every warning to a failure. Field entries below
state the obligation as the validator applies it: `mandatory` means a missing or placeholder value is a
`FAIL`, `recommended` means its absence is a `WARNING` or a poorer published record, `optional` means
absence is silent.

## Document structure

| Key | Obligation | Type | Section |
|---|---|---|---|
| `schema_version` | recommended | string | [1 Identity](#1-identity) |
| `slug` | mandatory | string | [1 Identity](#1-identity) |
| `name` | mandatory (the display title) | string | [1 Identity](#1-identity) |
| `project_name` | recommended (the formal title; falls back to `name`) | string | [1 Identity](#1-identity) |
| `version` | recommended | string | [1 Identity](#1-identity) |
| `country` | mandatory | string | [1 Identity](#1-identity) |
| `region` | optional | string | [1 Identity](#1-identity) |
| `organisation` | mandatory | mapping or string | [2 Organisation](#2-organisation) |
| `creators` | optional | list of mapping | [3 Credit](#3-credit-creators-and-contributors) |
| `contributors` | optional | list of mapping | [3 Credit](#3-credit-creators-and-contributors) |
| `abstract` | recommended | string | [4 Description and extent](#4-description-and-extent) |
| `geographic_extent` | recommended | mapping | [4 Description and extent](#4-description-and-extent) |
| `data_types` (or `data_type`) | recommended | list or string | [4 Description and extent](#4-description-and-extent) |
| `channels_recorded` | optional | list of string | [4 Description and extent](#4-description-and-extent) |
| `station_channels` | optional | mapping | [4 Description and extent](#4-description-and-extent) |
| `identifiers` | optional | mapping | [5 Identifiers](#5-identifiers) |
| `related_identifiers` | optional | list of mapping | [6 Identifiers by data level](#6-identifiers-by-data-level) |
| `funding` | optional | list of mapping | [7 Funding and publications](#7-funding-and-publications) |
| `publications` | optional | list | [7 Funding and publications](#7-funding-and-publications) |
| `license` | mandatory | string | [8 Licence and access](#8-licence-and-access) |
| `access` | mandatory | mapping | [8 Licence and access](#8-licence-and-access) |
| `attribution` | optional | mapping | [9 Attribution](#9-attribution) |
| `time_series` | optional | mapping | [10 Time series and distribution](#10-time-series-and-distribution) |
| `nci_base` | optional | string | [10 Time series and distribution](#10-time-series-and-distribution) |
| `processing` | recommended | mapping | [11 Processing and instruments](#11-processing-and-instruments) |
| `instruments` | optional | list of mapping | [11 Processing and instruments](#11-processing-and-instruments) |
| `collection` | optional | mapping | [12 Collection membership](#12-collection-membership) |
| `release_notes` | recommended | list of mapping | [13 Release notes](#13-release-notes) |
| `coordinate_resolution` | optional | mapping | [14 Coordinate resolution](#14-coordinate-resolution) |
| `care` | optional | mapping | [15 CARE](#15-care) |
| `station_ids` | optional | mapping | [16 Station identifiers](#16-station-identifiers) |
| `organisations` | optional | list of mapping | [17 Organisations and roles](#17-organisations-and-roles) |
| `citation` | optional | mapping | [18 Citation](#18-citation) |
| `acknowledgements` | optional | list of mapping | [19 Acknowledgements](#19-acknowledgements) |
| `identity_classification` | optional | mapping | [20 Identity and designation](#20-identity-and-designation) |
| `dates` | optional | mapping | [21 Dates](#21-dates) |

A key the validator does not model warns as unknown but is carried through the curator editor's
round-trip verbatim, so hand-edited YAML is never silently dropped.

## Worked document

```yaml
schema_version: "0.2"                 # "0.2" or "0.3" (0.3 adds the attribution block)

slug: my-survey-2026                  # REQUIRED, must equal the folder name
project_name: "Survey Name (Org)"     # the formal title (citation); falls back to name
name: "Survey Name"                   # REQUIRED: the display title every reader surface prints
version: "1.0.0"                      # survey-package semver, not the schema version
country: Australia                    # REQUIRED
region: "South Australia"             # optional, a finer geographic facet than country

organisation:                         # REQUIRED (.name). A bare string also works.
  name: "University of Example"
  ror: null

creators:                             # optional, ORDERED: who the citation names, in author order
  - name: "Family, Given"
    name_type: person
    orcid: null

contributors:                         # optional, repeatable: who did what
  - name: "Family, Given"
    name_type: person
    role: ProjectLeader
    orcid: null

abstract: >
  Free text describing the survey.

geographic_extent: { west: 0.0, east: 0.0, south: 0.0, north: 0.0, datum: WGS84 }

data_types: [BBMT]                    # all that apply: AMT | BBMT | LPMT | GDS
channels_recorded: [Ex, Ey, Bx, By, Bz]  # optional; omitting it masks nothing. A declaration the
                                      # build acts on: no Bz masks the tipper, and neither Ex nor
                                      # Ey masks the impedance, survey-wide

identifiers:
  survey_pid: null
  instrument_pid: null
  project_raid: null

related_identifiers:
  - identifier: "10.25914/…"
    identifier_type: DOI
    identifies: raw_packed
    custodian: "NCI"

funding:
  - organisation: "Funding body"
    organisation_ror: null
    grant_id: null
    grant_title: null
    funding_doi: null

license: "CC-BY-4.0"                  # REQUIRED
access:                               # REQUIRED (.level)
  level: open
  embargo_until: null
  contact: null
  coordinates: exact
  coordinate_overrides: {}

attribution:                          # optional, schema 0.3 only
  custodian: "Custodian of record"
  custodian_ror: null
  statement: null
  changes_made: true
  changes_summary: null
  declared_by: null
  declared_date: null

time_series:
  levels_available: []

nci_base: null

publications: []

processing:
  software: "BIRRP / Aurora / EMTF / LEMI MT / Phoenix EMpower"
  version: null
  remote_reference: "unknown"
  notes: null

instruments:
  - manufacturer: "Phoenix"
    model: "MTU-5C"

collection:
  id: auslamp
  title: AusLAMP
  type: programme
  status: completed
  start_year: 2013
  last_updated: "2026-01-01"
  description: >-
    One paragraph shown on the collection card and page.

release_notes:
  - { version: "1.0.0", date: "2026-01-01", note: "Initial AusMT publication." }

coordinate_resolution:
  dms_sign: info
  basis: "INFO decimal matches field GPS; HEAD latitude is floored DMS"

care:
  traditional_owner_acknowledgement: null
  land_access: { permission_obtained: unknown, agreement_type: null }
  restrictions_requested: false
```

---

## 1 Identity

### 1.1 schema_version

| | |
|---|---|
| Definition | Which AusMT survey schema this document is written to. |
| Obligation | recommended |
| Occurrence | 0-1 |
| Type | string |
| Allowed values | `"0.2"` the structured form; `"0.3"` adds the [attribution](#9-attribution) block |
| Example | `"0.2"` |
| Note | Any other value warns. Use `"0.2"` unless you set an attribution block, and bump to `"0.3"` when you fill any of its keys. Setting attribution while declaring `"0.2"` warns. |

### 1.2 slug

| | |
|---|---|
| Definition | The survey's permanent identifier and the root of every station id. |
| Obligation | mandatory |
| Occurrence | 1 |
| Type | string |
| Format | `^[a-z0-9]+(-[a-z0-9]+)*$`, and it must equal the package folder name |
| Example | `my-survey-2026` |
| Note | It becomes `au.<slug>.<station>` in every id, URL, export and product path. A mismatch with the folder name, or a character outside the set, is a `FAIL`: either would fork the survey's identity downstream. |

### 1.3 project_name and name

| | |
|---|---|
| Definition | The survey's two titles. `name` is the display title: the key `surveys.json` and the catalogue are indexed by, and the string every reader surface prints (the portal's survey tree, survey cards and recently-added strip, the survey page's heading, crumb and link-preview card, the `/surveys` hub card and a collection's member list). `project_name` is the formal title, carried by the survey-metadata document's `title` and by the citation. |
| Obligation | `name` mandatory: the validator fails a package without it, and `project_name` does not stand in for it. `project_name` recommended: absent, the formal title falls back to `name`. Carry both. |
| Occurrence | 1 each |
| Type | string |
| Example | `name: "Survey Name"`, `project_name: "Survey Name (Org)"` |
| Note | One display title on every reader surface, `name` (Owner decision 2026-10-14), so keep it short: it is what a reader scans in a list. Where `name` is absent the display title falls back to the package folder name, not to `project_name`; where `project_name` is absent the formal title falls back to `name`. `mtcat.json`'s survey `title` is `name`. |

### 1.4 version

| | |
|---|---|
| Definition | Semantic version of the survey package. |
| Obligation | recommended |
| Occurrence | 0-1 |
| Type | string |
| Format | `MAJOR.MINOR.PATCH` |
| Example | `"1.0.0"` |
| Note | Not the schema version. A missing or badly shaped value warns. The gateway enforces a monotonic bump on every published edit; the meaning of each level is in [Versioning and releases](../data-model/versioning.md). |

### 1.5 country

| | |
|---|---|
| Definition | Country the survey was acquired in. |
| Obligation | mandatory |
| Occurrence | 1 |
| Type | string |
| Example | `Australia` |
| Note | Drives the Country, Organisation, Survey discovery hierarchy. |

### 1.6 region

| | |
|---|---|
| Definition | A finer geographic facet than country. |
| Obligation | optional |
| Occurrence | 0-1 |
| Type | string |
| Example | `"South Australia"` |
| Note | Falls back to `country`, then to `"?"`, in the catalogue's region column. |

---

## 2 Organisation

### 2.1 organisation.name

| | |
|---|---|
| Definition | Custodian organisation of the survey. |
| Obligation | mandatory |
| Occurrence | 1 |
| Type | string |
| Example | `"University of Example"` |
| Note | A bare string in place of the mapping is accepted and read as the name. |

### 2.2 organisation.ror

| | |
|---|---|
| Definition | ROR identifier of the custodian organisation. |
| Obligation | optional |
| Occurrence | 0-1 |
| Type | string or null |
| Example | `https://ror.org/00892tw58` |
| Note | Format-checked as a warning only. No registry lookup is performed. |

---

## 3 Credit: creators and contributors

Two lists carry credit, and they answer different questions. The reasoning is in
[Why the credit model has two lists](../rationale/credit-model.md).

### 3.1 creators

| | |
|---|---|
| Definition | Who the citation names, in author order. |
| Obligation | optional |
| Occurrence | 0-n |
| Type | list of mapping |
| Example | `- name: "Family, Given"` with `name_type: person` |
| Note | An ordered editorial list. The order is the author order used by the APA, BibTeX and RIS exports and by the attribution line written into the canonical EMTF XML. Omit the block and the citation falls back to an organisation-and-year synthesis, which is the right answer for most state-survey data. |

### 3.2 contributors

| | |
|---|---|
| Definition | Who did what, one row per role played. |
| Obligation | optional |
| Occurrence | 0-n |
| Type | list of mapping |
| Example | `- name: "Geological Survey of Example"` with `name_type: organisation` and `role: Distributor` |
| Note | Repeatable and unordered. The same party can appear in several rows. This is where the release chain is recorded: a state survey that released the data is a `Distributor`, a mining company that paid for it is a `Sponsor`, a company that held it through an embargo is a `RightsHolder`, and a field contractor is usually an organisation acting as `DataCollector`. |

### 3.3 The shared row shape

| Key | Applies to | Obligation | Type | Allowed values |
|---|---|---|---|---|
| `name` | both | recommended | string | free text, the name as it should be shown |
| `name_type` | both | recommended | string | `person`, `organisation` |
| `role` | contributors | recommended | string | the eight roles below |
| `orcid` | people | optional | string | ORCID iD, format and checksum checked as a warning |
| `ror` | organisations | optional | string | ROR identifier, format-checked as a warning |

The role vocabulary is the DataCite `contributorType` subset ratified for Australian release chains, in
the order the curator editor presents it:

`ProjectLeader`, `ProjectMember`, `DataCollector`, `ContactPerson`, `DataCurator`, `Sponsor`,
`RightsHolder`, `Distributor`.

The validator is fail-closed on the values and warns on the structure. An out-of-vocabulary `name_type`
or `role` is a `FAIL`, because getting one wrong publishes a false statement about who did what. A
missing `name`, `name_type` or `role`, a row that is not a mapping, and an unknown key inside a row all
warn, and `--strict` turns each of those into a failure at the publication gate.

`HostingInstitution` is a ninth DataCite type. It is appended by the export for the hosting portal and is
not a value a survey declares for itself.

---

## 4 Description and extent

### 4.1 abstract

| | |
|---|---|
| Definition | One short paragraph describing the survey. |
| Obligation | recommended |
| Occurrence | 0-1 |
| Type | string |

### 4.2 geographic_extent

| | |
|---|---|
| Definition | The curator-declared footprint of the survey. |
| Obligation | recommended |
| Occurrence | 0-1 |
| Type | mapping with members `west`, `east`, `south`, `north` (number) and `datum` (string) |
| Example | `{ west: 128.9, east: 133.6, south: -27.1, north: -25.8, datum: WGS84 }` |
| Note | This is where a survey's published position comes from when its station coordinates are withheld. A survey with withheld coordinates and no declared extent shows no position at all. |

### 4.3 data_types

| | |
|---|---|
| Definition | Every acquisition band present in the survey. |
| Obligation | recommended |
| Occurrence | 0-1 |
| Type | list of string |
| Allowed values | `AMT`, `BBMT`, `LPMT`, `GDS` |
| Example | `[BBMT]` |
| Note | `data_type`, a single string, is the accepted alias. The per-station band served in the catalogue and in MTCAT is derived from the transfer function itself, not from this declaration. |

### 4.4 channels_recorded

| | |
|---|---|
| Definition | Which channels the survey actually recorded. |
| Obligation | optional |
| Occurrence | 0-1 |
| Type | list of string |
| Allowed values | `Ex`, `Ey`, `Bx`, `By`, `Bz`; the `mt_metadata` spellings `ex`, `ey`, `hx`, `hy`, `hz` are the same declaration, and case is ignored |
| Default | absent means no survey-wide mask, which is how the whole undeclared corpus builds |
| Example | `[Bx, By, Bz]` |

Unlike every other field on this page, this one is not a description. It is an assertion the build
acts on, and it is the only value in `survey.yaml` that withholds served science.

A declaration carrying no vertical coil masks any file-borne tipper across every station in the
survey: in the catalogue, in the curves, and in the EMTF XML and MTH5 renditions the build serves,
which carry the impedance without the tipper. Those renditions name no vertical magnetic channel
at any station of the survey, whether or not its file holds a tipper. The station record says so
in `canonical_conditioning`. In an MTH5 file the transfer function array keeps the
library's three fixed output rows; the vertical one is all zero, which the library reads as no
tipper (`has_tipper` is false). A station left with no impedance either gets no EMTF XML and no
MTH5. A declaration carrying neither horizontal electric channel masks the impedance and
everything derived from it: the apparent resistivity, the phase, the phase tensor, the propagated
errors, the quality score, the sign-convention verdict, and the EMTF XML and MTH5 renditions the
build writes. This is the intended behaviour for a GDS survey whose impedance was fabricated by a
converter for a modelling package that demanded one. Applied to a survey that did measure an
electric field, it is a silent loss: nothing looks broken, and the derived products simply never
appear.

The source files are never modified. A masked survey still serves its EDIs byte for byte, so
whatever the files carry remains available to anyone who downloads them, a masked tipper block
included: the EDI is the custodian's file, and the EMTF XML and MTH5 are AusMT's renditions of it.

Both masks are applied to EDIs only. A survey submitted as MTH5, or as EMTF XML, does not inherit
its own declaration today, so the declaration protects nothing there.

Omitting the field is always safe, and most of the corpus omits it. Declare it when it says
something true that the files alone do not.

| Situation | Outcome |
|---|---|
| absent | silent; no mask, and the served components alone say what the survey recorded |
| present but not a list, or an empty list | `FAIL`; the build drops both shapes, so the declared mask would silently not apply |
| a name outside the vocabulary | `WARNING`; the name is named. The masks cannot see it, though its presence still arms them, so it changes nothing the build serves |
| no `Bz`, and the EDIs carry a non-zero tipper | `WARNING`; the count is named. The tipper is masked survey-wide |
| no `Ex` and no `Ey`, and the EDIs carry an impedance that is not a recognised fabrication | `WARNING`; the count and the files are named |
| no `Ex` and no `Ey`, and every impedance is a recognised fabrication | silent; this is the legacy GDS norm |

The validator recognises three fabricated impedances and warns on none of them: the twelve constants
the 2002 GDS converter wrote for WinGLink, any impedance that does not vary across period at all,
and a synthetic ramp that renders one flat apparent resistivity at every period. An absent or
all-zero impedance, and an all-zero tipper, are absent data rather than masked data and are equally
silent. Everything else counts, including a genuine single-period impedance.

One published survey warns today. `kalkaroo-2022` declares `[Ex, Ey, Bx, By]` while 174 of its 216
files carry a tipper, which the package documents as a processing artifact it intends to discard.
That is the warning working, not a defect: `--strict` is the publication gate, so a deliberate mask
over real data is expected to need a curator's eye every time.

---

### 4.5 station_channels

| | |
|---|---|
| Definition | Which channels a NAMED station recorded, where that differs from the rest of the survey. |
| Obligation | optional |
| Occurrence | 0-1 |
| Type | mapping of published station id to list of string |
| Allowed values | the same channel names as `channels_recorded`; keys are published ids (the `station_ids` map value or the file's DATAID) |
| Default | absent means no per-station mask |
| Example | `{STL002A: [Ex, Ey, Bx, By], STL003A: [Ex, Ey, Bx, By]}` |

The per-station form of the same assertion, for a survey that measured the vertical field or the
electric field at most sites but not all: a Phoenix set whose recorder wrote an HZ channel from no
coil at some sites carries a numerical-noise tipper in exactly those files, and a survey-wide
declaration cannot say which. A station's declared set is read exactly as the survey-wide one is: no
vertical coil withholds its tipper and its vertical channel, from the served EMTF XML and MTH5
renditions as well as the catalogue and the curves, and neither horizontal electric channel
withholds its impedance and everything
derived from it. Only the named stations are touched; the survey-wide declaration, when
both are present, still applies to every station. The build report counts the stations whose
tipper or impedance was masked and names the first eight, and reports any key that matches nothing
the survey publishes, which masks nothing and is reported rather than ignored. A declared station
whose file holds no tipper has nothing masked and is not counted; its station record carries the
note.

## 5 Identifiers

`identifiers` holds the persistent identifiers AusMT records about the survey itself. Identifiers that
point at records AusMT does not own belong in [related_identifiers](#6-identifiers-by-data-level).

### 5.1 identifiers.survey_pid

| | |
|---|---|
| Definition | AuScope Instrument Registry survey handle. |
| Obligation | optional |
| Occurrence | 0-1 |
| Type | string or null |

### 5.2 identifiers.instrument_pid

| | |
|---|---|
| Definition | The one survey-level or platform-level persistent identifier for the instrument system. |
| Obligation | optional |
| Occurrence | 0-1 |
| Type | string or null |
| Format | an `https://` URL or a bare handle or DOI |
| Example | `https://instruments.auscope.org.au/system/LEMI-423-007` |
| Note | The portal renders it as a link in the survey drawer through the same URL-shape guard as the other PID links, so a malformed value renders inert. Format-checked as a warning only, with no registry lookup, matching the ROR and RAiD checks. |

### 5.3 identifiers.project_raid

| | |
|---|---|
| Definition | RAiD (Research Activity Identifier) for the project. |
| Obligation | optional |
| Occurrence | 0-1 |
| Type | string or null |
| Example | `https://raid.org/10.12345/AB1234` |

---

## 6 Identifiers by data level

`related_identifiers[]` is the one place dataset-level DOIs, handles and URLs are recorded. Each row is a
typed pointer to a record AusMT does not own. The reasoning is in
[Why identifiers carry a data level](../rationale/identifiers-by-level.md).

### 6.1 related_identifiers[].identifier

| | |
|---|---|
| Definition | The identifier itself. |
| Obligation | recommended |
| Occurrence | 0-1 |
| Type | string |
| Example | `"10.25914/bzd5-n780"` |
| Note | A row without an identifier, or without an in-vocabulary `relation`, does not count as a typed provenance claim. An unrecognised key anywhere in the row warns. |

### 6.2 related_identifiers[].identifier_type

| | |
|---|---|
| Definition | What kind of identifier the row carries. |
| Obligation | recommended |
| Occurrence | 0-1 |
| Type | string |
| Allowed values | `DOI`, `Handle`, `URL`, `RAiD` |
| Example | `DOI` |
| Note | Fail-closed. A state-survey landing page with no DOI belongs here as a `URL` row with `identifies: entire`. |

### 6.3 related_identifiers[].identifies

| | |
|---|---|
| Definition | What the identifier points at, using the NCI Table 1 data-level terms. |
| Obligation | recommended |
| Occurrence | 0-1 |
| Type | string |
| Allowed values | see the table below |
| Example | `raw_packed` |
| Note | Fail-closed. Absence means the level was not stated, not that no level applies. |

| `identifies` | What it means | Derived relation |
|---|---|---|
| `collection` | the parent record, for example an NCI parent collection | `IsPartOf` |
| `raw_packed` | raw or packed time series | `IsDerivedFrom` |
| `level0` | edited time series | `IsDerivedFrom` |
| `level1` | transformed time series | `IsDerivedFrom` |
| `level2` | derived frequency-domain processed data, EDI and transfer functions | `IsVariantFormOf` |
| `level3` | models | `IsSourceOf` |
| `entire` | one record covering all levels, such as a GA eCAT record or a state landing page | `IsVariantFormOf` |

### 6.4 related_identifiers[].relation

| | |
|---|---|
| Definition | The DataCite relation type, read as "this survey *relation* that record". |
| Obligation | optional |
| Occurrence | 0-1 |
| Type | string |
| Default | derived from `identifies` per the table above |
| Note | Curators state the level and the relation follows. A hand-edited file may still set the relation explicitly; when both are present and disagree, the validator warns and the explicit value stands. |

### 6.5 related_identifiers[].custodian

| | |
|---|---|
| Definition | Who holds the identified record. |
| Obligation | recommended |
| Occurrence | 0-1 |
| Type | string |
| Example | `"NCI"` |
| Note | Free text, because the custodian may be any archive. |

### 6.6 Acquisition keys

When the identifier is an upstream dataset AusMT obtained rather than merely relates to, the row may
also carry these.

| Key | Type | Definition |
|---|---|---|
| `title` | string | title of the upstream dataset as obtained |
| `licence` | string | licence the dataset was obtained under. Note the spelling |
| `retrieved` | string | when it was obtained, at whatever precision is known |
| `statement` | string | attribution wording the source custodian prescribes |
| `profile` | string | which custodian attribution profile applies when composing the notice |

---

## 7 Funding and publications

### 7.1 funding[]

| | |
|---|---|
| Definition | Who funded the survey. |
| Obligation | optional |
| Occurrence | 0-n |
| Type | list of mapping with members `organisation`, `organisation_ror`, `grant_id`, `grant_title`, `funding_doi` |
| Note | `funders` is the accepted flat alias. |

### 7.2 publications[]

| | |
|---|---|
| Definition | Publications that use or describe the survey. |
| Obligation | optional |
| Occurrence | 0-n |
| Type | list of mapping with members `author`, `year`, `title`, `journal`, `doi` |
| Note | A bare DOI string per entry is also accepted. |

---

## 8 Licence and access

### 8.1 license

| | |
|---|---|
| Definition | The licence the survey data is released under. |
| Obligation | mandatory |
| Occurrence | 1 |
| Type | string |
| Allowed values | a recognised AusMT licence id, from the allow-list and its aliases |
| Example | `"CC-BY-4.0"` |
| Note | A missing licence is a `FAIL`. A `TBD` placeholder warns, and an unrecognised id warns; `--strict` turns either into a failure at the publication gate. Only a licence on the redistributable list lets AusMT serve the bytes; a recognised but non-redistributable licence publishes the survey as metadata with the download routed to the source archive. |

### 8.2 access.level

| | |
|---|---|
| Definition | Whether AusMT distributes this survey's bytes. |
| Obligation | mandatory |
| Occurrence | 1 |
| Type | string |
| Allowed values | `open`, `metadata_only`, `embargoed` |
| Example | `open` |
| Note | Out of enum is a `FAIL`. Only `open` distributes data; anything else warns at validation and withholds at build. An `embargoed` survey withholds its transfer functions and everything derived from them, but not its occupation record: each station's public record still states when it was occupied and the serial numbers and PIDs of its data logger and magnetic sensors, from [`run-metadata.csv`](#113-run-metadatacsv-the-curated-acquisition-sheet). Leave those columns blank, or choose `metadata_only`, if occupation dates must not be public. A `metadata_only` survey publishes no run. |

### 8.3 access.embargo_until

| | |
|---|---|
| Definition | The date the declared embargo lapses. |
| Obligation | optional |
| Occurrence | 0-1 |
| Type | string or null |
| Format | `YYYY-MM-DD` |
| Note | A malformed date is a `FAIL`. A date in the past under `level: embargoed` warns and changes nothing: the survey stays withheld until a curator sets the level to `open`. An embargo is never lifted automatically. |

### 8.4 access.contact

| | |
|---|---|
| Definition | Who to approach about access to a withheld survey. |
| Obligation | optional |
| Occurrence | 0-1 |
| Type | string or null |

### 8.5 access.coordinates

| | |
|---|---|
| Definition | The survey-level policy for how station coordinates are served. |
| Obligation | optional |
| Occurrence | 0-1 |
| Type | string |
| Allowed values | `exact` serves the true position; `generalised` rounds latitude and longitude to 0.1 degrees, roughly 11 km; `withheld` serves no position |
| Default | `exact` when the key is absent |
| Note | Out of enum is a `FAIL` at validation and fails the build: a silent fallback would serve the exact position the curator asked to protect. The key must sit inside the `access:` block; a top-level `coordinates:` key is read by nothing and the validator `FAIL`s it for the same reason, so a mis-placed withholding intent can never pass silently. A withheld station keeps its catalogue row and its response curves still serve; it simply has no coordinate, and the survey's position then comes from `geographic_extent`. A station whose coordinates are not exact is also excluded from byte distribution, because an EDI header carries the true position. The reasoning is in [Why coordinates have an access policy](../rationale/coordinate-access.md). |

### 8.6 access.coordinate_overrides

| | |
|---|---|
| Definition | Per-station coordinate policy, overriding the survey default. |
| Obligation | optional |
| Occurrence | 0-1 |
| Type | mapping of station id to policy |
| Allowed values | values from the `access.coordinates` vocabulary |
| Example | `{ SA045: withheld }` |
| Note | The key is the physical station id, so an override covers every processing variant of that site. The engine validates the keys against the real parsed station ids before it emits any of the survey's bytes, and an id that matches nothing fails the survey build. |

---

## 9 Attribution

The `attribution` block records the rights of this AusMT release and is a schema 0.3 field. Its keys are
a frozen allow-list; an unknown key warns.

| Key | Obligation | Type | Definition |
|---|---|---|---|
| `custodian` | recommended | string | rights holder of record, which may differ from `organisation.name` |
| `custodian_ror` | optional | string | ROR identifier of that custodian |
| `statement` | optional | string | verbatim wording where the custodian prescribes one |
| `changes_made` | recommended | boolean | the CC-BY 4.0 section 3(a) flag |
| `changes_summary` | optional | string | plain-language summary of what changed |
| `declared_by` | optional | string | who recorded the declaration |
| `declared_date` | optional | string | ISO date the declaration was recorded |

Setting any of these while `schema_version` is `"0.2"` warns. Some custodian profiles make `statement`
mandatory: a source that mandates exact wording fails without it.

---

## 10 Time series and distribution

### 10.1 time_series.levels_available

| | |
|---|---|
| Definition | Which time-series data levels exist for this survey, upstream. |
| Obligation | optional |
| Occurrence | 0-1 |
| Type | list of string |
| Allowed values | `raw_packed`, `level0`, `level1` |
| Example | `[raw_packed, level0]` |
| Note | Pointers only. AusMT never hosts time series. This is a SURVEY-scope curator declaration of what exists upstream, and it is what the portal prints as a station's "exists upstream" sub-text. It is NOT the availability answer: whether a particular station's file can be fetched today comes from the verified-resource register ([10.3](#103-ts-indexyaml-the-verified-resource-register)), which is station-scope and crawl-verified. Where the two disagree the register wins the station row, and the curator census raises the gap as a warning: a file verified under a level this list does not declare is a `levels_available` omission, not a portal fault. |

### 10.2 nci_base

| | |
|---|---|
| Definition | One NCI THREDDS fileServer directory that the survey's transfer-function files already sit flat under. |
| Obligation | optional |
| Occurrence | 0-1 |
| Type | string or null |
| Format | an absolute `http` or `https` URL to a directory |
| Note | Set it and the survey's downloads point at NCI instead of AusMT-served bytes. A value that is not an absolute http URL is a `FAIL`, and the engine drops it defensively as well, because a mistyped scheme or host would publish broken or unsafe download links. |

### 10.3 `ts-index.yaml`, the verified-resource register

A SEPARATE FILE beside `survey.yaml`, not a block inside it, for the same reason `run-ids.yaml` is:
it is a machine-maintained record with one row per file, and a hundred of them inside a curated
document would drown the curation. Its single top-level key is `ts_index:`, mapping the PUBLISHED
station id to that station's rows, one per product level:

```yaml
ts_index:
  SA104:
    - level: level1_mth5                        # raw_packed | level0 | level1_mth5 | level1_netcdf | level2
      url_path: "AusLAMP_SA/level_1/SA104.h5"   # the archive's own path, VERBATIM
      filename: "SA104.h5"
      bytes: 4110000
      data_size: "4.110 Mbytes"                 # what the archive itself states
      modified: "2019-11-04T02:17:55Z"
      verified: "2026-08-23"                    # the day the file was read
      match_method: rule:sa-pad                 # exact | rule:<name> | curator
      review: verified                          # verified | pending | retired
```

Written by an out-of-band crawler (`_tools/crawl_ts_index.py` in the surveys repository), read by the
build as a plain file, and documented in full in that repository's README. What matters on this side:

| Rule | Why it is that way |
|---|---|
| `url_path` is stored verbatim and never rebuilt | An archive path does not follow from a station id. One survey's files sit under a state segment that appears nowhere in the identifier, so a joined path would be a guess. |
| `review` is the publication gate, and only `verified` publishes | A row the naming rules could not prove is `match_method: curator`, `review: pending`: stored, counted in the census, raised as a curator warning and published nowhere. Attaching the wrong file to a station is a silent scientific error, so a best guess is worse than an omission. |
| A row is never silently deleted | A file that has genuinely ceased to exist is withdrawn by setting `review: retired` with `retired` and `retired_reason`, and the row stays as evidence. A single outage is not retirement and never flips a published claim. |
| `verified` is a CRAWL date, not a build date | The build makes no network call, so it verifies nothing and must not say it did. That date is what the published fieldnote names: `verified against NCI THREDDS on <date>`. |
| Two rows for one (station, level) FAIL | That pair names one file, and a second row leaves nothing able to choose between them. |
| One `url_path` on two stations FAILs | The mirror rule: a shared path hands one station's bytes out under another's name, the exact failure the register exists to prevent. |
| A `bytes` value that is not a positive integer FAILs at validation | The engine refuses the whole register over one such row at build time, and the figure is published beside the file, so a wrong value is both a lost survey and a wrong claim. |
| A station id outside the survey's id authority FAILs | Same rule the run-id register follows: a register naming a station the survey does not publish is a mismatch to fix, not a row to carry. The authority is the `station_ids` map values plus each unmapped EDI's `DATAID`, both of which the validator reads; only when some EDI yields neither does the check degrade to a reviewer warning. |
| `bytes` is the archive's four-significant-digit figure converted | `data_size` keeps the archive's own words beside it, so the pair states the precision rather than implying a content-length nothing measured. |

The build reads the registers only when `--ts-index` names their root, and a row whose station id is
not in the corpus stops the build rather than being skipped. What a verified row becomes is documented
at [Per-station products](station-products.md#time-series-rows): a `kind: time_series` resource on the
station record, the catalogue's `has_time_series` flag, and a hand-off route at the front door. Level 2
is stored but never projected: the archive's `level_2` tree holds transfer functions rather than time
series.

---

## 11 Processing and instruments

### 11.1 processing

| | |
|---|---|
| Definition | Technical provenance of the transfer functions. |
| Obligation | recommended |
| Occurrence | 0-1 |
| Type | mapping |
| Note | `provenance: { processing_software }` is the accepted flat alias for `processing: { software }`. |

| Key | Type | Allowed values | Definition |
|---|---|---|---|
| `software` | string | free text | the processing code, for example `BIRRP`, `Aurora`, `EMTF`, `LEMI MT`, `Phoenix EMpower` |
| `version` | string | free text | version of that code |
| `remote_reference` | string | `yes`, `no`, `unknown` | whether remote reference processing was used |
| `notes` | string | free text | anything else worth recording |

### 11.2 instruments[]

| | |
|---|---|
| Definition | The instrument systems used. |
| Obligation | optional |
| Occurrence | 0-n |
| Type | list of mapping with members `manufacturer` and `model` |
| Example | `- manufacturer: "Phoenix"` with `model: "MTU-5C"` |

`processing` is survey-wide: no key here records processing per station, and no key versions a station's
transfer function. A reprocessing is a MAJOR bump of the package, as
[Versioning and releases](../data-model/versioning.md#reprocessed-transfer-functions) sets out. What a
station's own source file states about its processing is read into its
[station product](station-products.md#19-processing).

### 11.3 `run-metadata.csv`, the curated acquisition sheet

A SEPARATE FILE beside `survey.yaml`, optional, with one row per published station. It carries the
acquisition facts the custodian's field records hold (times, logger, sensors and their PIDs), which
the build publishes as the station's [`runs`](station-products.md#116-runs). It is written by the
surveys repository's distillation tools from the field sheets, never by hand from a raw sheet: field
sheets carry crew names and free-text notes, and no column below can hold either.

The build reads it as a WHITELIST. Only the columns in the table are read. Any other column is
ignored, never published, and named in a curation note in `build_report.json`, so a file written for
a later contract still builds and loses only the columns this engine does not know. Every column
except `station_id` is optional, and a blank or `-` cell asserts nothing.

| Column | Publishes as | Rule |
|---|---|---|
| `station_id` | the row's station | The published station id, byte for byte; nothing is matched fuzzily. A repeated id refuses the whole file, and a row naming no published station is reported by name. |
| `start`, `end` | `time_period.start`, `time_period.end` | A full RFC 3339 date-time: the `T` separator and an offset, such as `2024-03-09T23:14:51+00:00` or `2024-03-09T23:14:51Z`. A date alone, a space separator or a time with no offset goes absent with a curation note, and an `end` at or before its `start` is dropped with one. |
| `time_basis` | `time_period.time_basis` | `utc` or `corrected -8 h from a local clock`; blank means `utc`. Any other value withholds the window, with a note, and the EDI header's window is not used in its place. |
| `sample_rate_hz` | `sample_rate_hz` | A positive number. |
| `dipole_length_ex_m`, `dipole_length_ey_m` | `ex`, `ey` `dipole_length_m` | A positive number. |
| `azimuth_ex_deg`, `azimuth_ey_deg` | `ex`, `ey` `measurement_azimuth_deg` | A number. |
| `logger_manufacturer`, `logger_model`, `logger_serial`, `logger_pid` | `data_logger` | |
| `sensor_manufacturer`, `sensor_model` | every coil `sensor` | Induction coils only. Shared by the three axes. |
| `sensor_bx_serial`, `sensor_bx_pid` | `hx` `sensor` | The Bx coil. |
| `sensor_by_serial`, `sensor_by_pid` | `hy` `sensor` | The By coil. |
| `sensor_bz_serial`, `sensor_bz_pid` | `hz` `sensor` | The Bz coil. `hz` gains a coil only from one of these two cells, never from the shared manufacturer and model alone. |
| `magnetometer_manufacturer`, `magnetometer_model`, `magnetometer_serial`, `magnetometer_pid` | `hx`, `hy`, `hz` `sensor` | One three-axis unit, such as a fluxgate. It is the sensor of every axis that names no coil. |

A `*_pid` cell is a DOI, with or without the `https://doi.org/` resolver prefix; it is published as an
`identifiers` row with scheme `DOI`, and a value that is not a DOI is not published.

| Rule | Why it is that way |
|---|---|
| The sheet never supplies a run id | Ids come from `run-ids.yaml` alone, assigned once and never regenerated. A station with sheet facts but no stored id publishes no `runs`, and the gap is reported. |
| The sheet is applied before the station's `>INFO` facts | It is the curated record. The header fills whatever the sheet leaves unsaid, and a sample rate or dipole length the two state differently is reported with both values. |
| A coil wins over the magnetometer on its own axis | An axis naming both cannot carry two sensors. The coil is published there and the build writes a curation note. |
| Every published time is UTC | A local clock is corrected when the sheet is written, and `time_basis` states the correction. The build never shifts a time itself, and a row whose clock offset is not known carries no time. |
| One run per station | No source yet describes two acquisitions at one station in a form the build can separate, so a sheet row is one run. |
| An embargoed survey publishes when and with what, and no more | An embargo withholds the transfer functions and everything derived from them; when a station was occupied and by which instruments is neither. Its withheld station record therefore carries a [closed `runs`](station-products.md#118-the-withheld-record) read from this sheet alone and never from the withheld file: the run id, `start`, `end` and `time_basis`, the logger, and the sensor of each magnetic channel, each with its PIDs. `sample_rate_hz`, the dipole lengths, the azimuths and the electric channels stay withheld. |
| A `metadata_only` survey publishes no `runs` | Its withheld station record carries none, whatever the sheet holds. |

### 11.4 `other-processing.yaml`, sets of other processing

A SEPARATE FILE beside `survey.yaml`, optional. It describes the sets of other processing a package
carries under `transfer_functions/other_processing/<set id>/edi/`: a custodian's files of a solution
other than the published one, offered as one EDI zip per set on the survey page and in the manifest's
[`other_processing`](../interoperability/api-reference.md#other-processing-of-a-survey) list. It is a
side file rather than a `survey.yaml` block so that editing a set's note does not rebuild the
survey's published stations.

```yaml
other_processing:
  - id: cgg-2018
    label: CGG processing, 2018
    processed_by: CGG
    attribution: >-
      Named by the folder in the custodian's release. The files name no processor.
    files_written: "2018-03"
    software: not stated
    source:
      record: SARIG mesac26852
      item: the download item
      folder: CGG-Final_EDI_Files
    note: >-
      The curator's note, shown on the survey page and in the zip's README.txt.
    formats: [edi]
    stations:
      "1.edi": RD18-001
```

The file is one mapping with the single key `other_processing`, a non-empty list. Every key shown is
required except `source.item`, and an unknown key at any level fails. Every text field is a string
as YAML reads it and says something: a field of spaces is a missing field. `label`, `processed_by`,
`software`, `files_written` and the `source` fields are one line each, with no control character and
no line or paragraph separator (Unicode categories Cc, Zl and Zp); `attribution` and `note` may run
over several lines and carry nothing else of those. No text field and no file name may hold a lone
surrogate (category Cs, written in YAML as an escape such as `\uD800`), which no text file can
hold. A link in place of `other-processing.yaml` is refused, as a link under a set folder is.

| Key | Rule |
|---|---|
| `id` | `^[a-z0-9]+(-[a-z0-9]+)*$`, at most 40 characters, unique in the file, and never with `processing` as one of its hyphen-separated words, so `<slug>-processing-<id>` splits one way only (`reprocessing-2019` is fine). It names the set's folder and its zip. A survey `slug` keeps the same word rule, whether or not the package carries a set: the validator fails such a slug and the build drops the survey. |
| `label` | The display name, one line, at most 80 characters. |
| `processed_by`, `attribution` | Who processed the set, and the evidence for that statement. |
| `files_written` | Quoted text: `"YYYY"`, `"YYYY-MM"`, `"YYYY-MM-DD"`, or `"not stated"`. Unquoted, YAML reads `2018` as a number and `2018-03-20` as a date, and the set is refused; an unquoted date no calendar holds (`2018-02-30`) stops YAML reading the file, so every set in it is refused. |
| `software` | Free text, or the literal `not stated`. |
| `source.record`, `source.item`, `source.folder` | Where the files came from: the record, the download item, and the folder inside the download, with POSIX separators. `source.item` says something or is left out. |
| `note` | The curator's note, plain text. |
| `formats` | `[edi]`. Only EDI is built for a set; any other format is refused. |
| `stations` | Bare file name in the set's `edi/` folder, on one line with no control character, to the PUBLISHED station id, by the rule below. One file per station. Each value is a publishable id (letters, digits, `.`, `_` and `-` only, at most 96 characters, no `..`, no leading `.` or `-`), quoted text where YAML would read it as a number or a date (`"101"`), with no space around it. A row names the published id, never the label as written in the file. |

The published station id of a published file is one rule for both gates and for every file, whether
the engine reader can read it or not, so a file the build drops counts under the id it would publish:

1. its `station_ids` map value, where the package declares one;
2. else the id made from its `DATAID` label, read as the build's parse reads it: the first line
   that starts with `DATAID` (leading space and letter case ignored) and is followed by `=` and a
   value, with white space of any kind allowed either side of the `=`. The value is the rest of
   the line it starts on, with outer white space and surrounding double quotes dropped. From that
   label take the station of a Phoenix remote-reference label `P=<station> R=<remote> (H)`, else
   the label itself. Then drop white space at its ends, replace each character outside
   `[A-Za-z0-9._-]` with `-`, collapse every `..` to `-`, and drop leading dots and hyphens
   (`EX 01` is published as `EX-01` and `"222 "` as `222`); an id left empty by this rule is
   published as `x`;
3. else, for a file with no such label, its file stem under the same character rule. A parsed
   file in which the engine reader finds a station name where this reading finds no label is
   published under the reader's name; the validator knows such a file by its stem alone, so a set
   row cannot name it.

White space of any kind includes a line break, so a `DATAID` line with no visible value after its
`=` is read on into the next line. The validator fails a file, published or in a set, whose
`>HEAD` block holds such a line (the engine reader refuses most of them), so a package that
passes the validator serves no station named from its header that way.

| Rule | Why it is that way |
|---|---|
| `stations` is the only join | A custodian's set can reuse a published file name for another station, and the label inside a set file is the custodian's. A file name or a label never joins a set file to a station. |
| `transfer_functions/other_processing/` holds one folder per declared set, a set's folder exactly `edi/`, and `edi/` exactly the files `stations` names | No placeholder file (`.gitkeep` included), no link and no further folder anywhere under it, and with no side file the folder is absent or empty. A stray file is bytes the build would not describe; a symlink is bytes from outside the package. |
| The engine refuses a set that breaks these rules | The surveys repository's validator gates the file, and the engine still refuses such a set, reporting why in `build_report.json`, because it never trusts that the gate ran. |
| A file the engine reader cannot read fails its set | No zip is written for the set. The file is reported under its full path inside the package, which a published file's name cannot collide with. |
| A key given twice in one mapping, or a merge key (`<<`), refuses the whole file | A YAML reader keeps the last value of a repeated key without a word, so a file listed twice in `stations` would join to whichever line came last; a merge key is a second way to state a key that is already there. |
| A `stations` value the survey does not publish refuses the set | An id that is no station of the survey, served or not, is a wrong join rather than a withheld station, so no zip is written and the reason names each such value and its file. |
| A row whose published station this build does not serve is left out | The set rides the survey's own licence, access and coordinate gates; the row is reported and the zip holds the rest. A survey whose EDI zip is not served offers no set. |
| A set with no served station is not offered | When every station a set maps is withheld or dropped in this build, no zip and no manifest row is written, and `build_report.json` and a survey warning say why. That is a state of the build, not a fault of the package, so withholding a station never stops a deploy. |
| A set refused or missing stops the swap | `scripts/verify.py` fails a build in which a served survey declares a set that has no manifest row and is not a set with no served station, naming the set and the reason. It passes a set not offered only from its `build_report.json` row (`bundle` and `refused` both null), and only while no station that row leaves out has a served EDI file row in the manifest; with `--surveys`, also only while no station the package's own `stations` map names is served, and a set a served survey declares with neither a manifest row nor a `build_report.json` row fails whatever its stations. |

Some rules are applied by the surveys repository's validator alone, and the engine does not repeat
them: each set file lies within 10 m of its mapped station with no other published station more than
1 m nearer; `files_written` is a date from 1950 to today (the engine checks only that it is a
calendar date); a set file's name ends in lower-case `.edi` (the engine also takes `.EDI`);
`source.folder` is a relative path with `/` separators and no `.`, `..` or empty segment (the
engine refuses only a backslash or a leading `/`); and each set file has a `>FREQ` block and no
`DATAID` line without a visible value in its `>HEAD` block. The two gates are held to one rule:
the validator passes nothing the engine refuses, because an engine refusal stops the deploy at
verify. The validator does not run the engine reader, so a file the reader refuses for any other
reason is found only by building the package, and it refuses its set: build a package before it
is merged. The validator's README (`ausmt-surveys/README.md`, section "Other processing") is the
authority on what a package must satisfy.

---

## 12 Collection membership

`collection` declares programme membership, which MTCAT and `collections.json` roll up. Grouping is an
exact match on `id`, so every member survey must spell it identically. Naming rules are in
[Collection IDs](../developer/collection-ids.md).

| Key | Obligation | Type | Allowed values |
|---|---|---|---|
| `id` | required for the block to take effect | string | lowercase, hyphen separated. Anything else warns |
| `title` | recommended | string | free text |
| `type` | recommended | string | `programme`, `release`, `institutional`, `compilation`, `other` |
| `status` | recommended | string | `active`, `completed`, `archived`. Anything else warns and is served as null |
| `start_year` | optional | integer | |
| `last_updated` | optional | string | ISO date |
| `description` | optional | string | one paragraph, shown on the collection card and page |
| `prose` | optional | map of string arrays | long-form page copy, one array of paragraphs per section. See below |

`description` stays ONE flat paragraph. It is the discovery text: the hero lede, the hub card blurb,
the `<meta>` and `og:description` link preview, the schema.org record and the MTCAT catalogue all take
their single-line summary from it. Long-form copy belongs in `prose`.

### 12.1 collection.prose

`prose` carries the collection page's long-form copy as a map of paragraph arrays, one array per
section of the page. Every recognised key is optional.

| Key | Renders |
|---|---|
| `about` | the About section, replacing the flat `description` there |
| `data` | the Data available intro, replacing the engine's own sentence |
| `members_before` | Member surveys, before the generated survey cards |
| `members_after` | Member surveys, after the generated survey cards |
| `organisations` | Participating organisations, before the generated organisation list |

```yaml
collection:
  id: australia-legacy-gds
  description: "One flat paragraph. This is the discovery text."
  prose:
    about:
      - "The first paragraph of the About section."
      - "# Preservation and reprocessing"
      - "The first paragraph under that subheading."
    members_before:
      - "Each survey remains an independent AusMT record."
    members_after:
      - "Where appropriate, surveys may be identified as:"
      - "Reprocessed: transfer functions newly estimated from surviving time-series data."
```

Rules:

- Each entry is ONE paragraph and renders as its own `<p>`. Paragraph breaks come from the array, not
  from blank lines inside a string.
- An entry beginning `# ` (hash, space) is that section's subheading and renders as an `<h3>`. This is
  the only structural convention; there is no inline formatting, and it is recognised only at the start
  of a paragraph. Such an entry MUST be quoted, since a YAML scalar cannot begin with `#`.
- Everything is escaped. Author-supplied angle brackets, ampersands and quotes render as text, never as
  markup.
- Prose WRAPS generated content, it never replaces it. The survey cards, the availability rows and the
  organisation list are rolled up from the member records and are always emitted.
- OMIT a key you have nothing to say in. Never write an empty one: the roll-up takes each
  programme-level field from the first member that declares it, and an empty value counts as declared,
  so it would block every later member from supplying the real prose.
- Like every other programme-level field, `prose` must be identical across all member surveys.

---

## 13 Release notes

### 13.1 release_notes[]

| | |
|---|---|
| Definition | One entry per published version of the package. |
| Obligation | recommended |
| Occurrence | 0-n |
| Type | list of mapping with members `version`, `date`, `note` |
| Example | `- { version: "1.0.0", date: "2026-01-01", note: "Initial AusMT publication." }` |
| Note | An entry that is not shaped `{version, date, note}`, or that carries no `version`, warns. The portal renders the list in the survey drawer, and the latest entry's date feeds the recently-added feed. The gateway requires a note with every version bump it publishes. |

---

## 14 Coordinate resolution

### 14.1 coordinate_resolution

| | |
|---|---|
| Definition | Which coordinate source is ground truth when an EDI's `HEAD` and `INFO` blocks disagree. |
| Obligation | optional |
| Occurrence | 0-1 |
| Type | mapping with members `dms_sign` and `basis` |
| Allowed values | `dms_sign` is `info` or `head` |
| Example | `{ dms_sign: info, basis: "INFO decimal matches field GPS; HEAD latitude is floored DMS" }` |
| Note | Some processing tools write a corrupted DMS coordinate into the EDI `HEAD` block while the correct decimal value survives in `INFO`. It is a sign or floor bug, and it is common for negative latitudes. The build flags such stations `dms_sign_ambiguous` and keeps the EDI-standard `HEAD` value. Declaring `dms_sign: info` substitutes the `INFO` coordinate and records the resolution with its `basis`. With no declaration the coordinate stays at `HEAD` and stays flagged for review. This is a data-quality correction, not an access control; [access.coordinates](#85-accesscoordinates) is the access control. |

---

## 15 CARE

`care` records governance facts only, never sensitive detail.

| Key | Obligation | Type | Definition |
|---|---|---|---|
| `traditional_owner_acknowledgement` | optional | string | acknowledgement text where one applies |
| `land_access.permission_obtained` | optional | string | `yes`, `no`, `unknown` |
| `land_access.agreement_type` | optional | string | the kind of agreement, where one exists |
| `restrictions_requested` | optional | boolean | whether the custodian has asked for restrictions |

No automated check blocks publication on CARE grounds. A curator reviews the block; see
[Submission](../operations/submission.md#care-considerations).

---

## 16 Station identifiers

By default the station identifier AusMT publishes is the EDI `DATAID`. That is right for data AusMT
or its partners collected, where the field numbering is the identifier everyone already uses. It is
wrong for a third-party release whose contractor numbering is not usable as a public identifier, and
AusMT serves third-party files byte for byte, so the identifier cannot be corrected by editing the
EDI. `station_ids` declares the identifier to publish instead, per source file.

### 16.1 station_ids

| | |
|---|---|
| Definition | The station identifier AusMT publishes for a given source file, overriding that file's `DATAID`. |
| Obligation | optional |
| Occurrence | 0-1 |
| Type | mapping with members `source` and `map` |
| Allowed values | `source` is `filename`; `map` is a mapping of source file name to published identifier |
| Default | absent means the `DATAID` is authoritative for every station, which is how the whole existing corpus builds |
| Example | see below |

```yaml
station_ids:
  source: filename                    # only `filename` is defined today
  map:
    "92.edi": "RD18-092"
    "92_S1.edi": "RD18-092-S1"
    "49R stage 1.edi": "RD18-049-S1"  # quote any name with a space or a bracket
```

Rules, all of which fail the survey rather than guessing:

| Situation | Outcome |
|---|---|
| a key naming a file the package does not contain | `FAIL`; the survey is dropped and the key is named |
| two keys mapping to the same identifier | `FAIL`; both keys are named |
| a key carrying a path separator or `..` | `FAIL` |
| an identifier outside `A-Z a-z 0-9 . _ -`, or starting with `.` or `-` | `FAIL`; AusMT will not publish a mangled form of an identifier you declared |
| an identifier longer than 96 characters | `FAIL`; the identifier becomes a directory name in the served tree |
| a key written with nothing after the colon | `FAIL`; the key is named. It declares neither an identifier nor any provenance, so it cannot be told apart from a typo |
| a file in `transfer_functions/edi/` with no entry | not an error; that station keeps its `DATAID` |

A partial map is therefore legal, and the override applies before same-identifier records are
disambiguated. That ordering is the point of the feature. In the GSSA and BHP Roxby Downs 2018
delivery the contractor reused 56 station numbers across two acquisition stages, the furthest
colliding pair 58.5 km apart. Without the override those pairs would publish as processing variants
of one station, `92.v1` and `92.s1`, which says two processings of one site and is false. With it,
each file carries its own identifier and no variant tag is created.

There is no way to spell "keep this file's `DATAID`" inside the map. Leaving the file out of the map
is how you say that, and a partial map is legal, so a key with an empty value is always a
half-finished edit.

The block is read only by PyYAML. AusMT carries a small stdlib parser as a fallback for environments
without it, and that parser cannot read every legal YAML mapping key, so it would see part of a map
and nothing would look wrong. Rather than build from a map it may have read only half of, both the
build and the package validator drop a survey that declares `station_ids` when PyYAML is missing, and
say so. Installing PyYAML is the fix.

The source file is never modified. Its own `DATAID` is kept as the station's `site_name`, so the
identifier the custodian's file carries stays recoverable from the catalogue. Where that `DATAID`
itself differed from the station name recorded inside the file, the `DATAID` is what `site_name`
carries: it is the identifier the custodian's published file presents, and only one of the two can be
kept. The internal name is not retained.

### 16.2 station_ids.map[].source provenance

A map entry may be a mapping rather than a bare identifier, carrying the custodian's own record
detail for that file alongside the optional `id`.

```yaml
station_ids:
  source: filename
  map:
    "84.edi": "RD18-084"                # identifier only
    "84R.edi":                          # identifier and provenance
      id: "RD18-084-S1-b"
      source_record_id: "2781110A"      # the custodian's own opaque record handle
      acquisition_stage: "1"            # free text, the delivery's own stage label
```

| Key | Obligation | Type | Definition |
|---|---|---|---|
| `id` | optional | string | the identifier to publish; absent means keep the `DATAID` |
| `source_record_id` | optional | string | the custodian's own record handle for these bytes, opaque to AusMT |
| `acquisition_stage` | optional | string | free-text label for the acquisition stage or campaign |

`original_filename` is not a declarable key. It is the map key, so AusMT derives it and the two can
never disagree. An unknown key inside the mapping is a `FAIL`, and a mapping that declares neither an
`id` nor any provenance is a `FAIL`.

In the station's own record this arrives as
[`provenance.source`](station-products.md#1111-provenancesource), which is where its members are
defined.

The provenance travels only in AusMT's own records: the station's `station.json`, the build report,
and, for the two derived products, the fields measured to survive their round trips. In the MTH5 that
is the station comments; in the EMTF XML it is the Site Name marker `ausmt_src_file:`, which carries
the original filename beside the existing `ausmt_src_id:` marker. Nothing is written into the source
EDI, which is served byte for byte.

That last point is a checked guarantee rather than a policy statement. Every build re-hashes what it
actually placed in the served tree and compares it with the file supplied, per station, and records
the result in `build_report.json` under `source_integrity`. If a served copy is not identical, the
file is removed, the station gets no download row and serves no bytes, and the build report and the
build log both name it.

---

## 17 Organisations and roles

`organisations[]` is the full role statement for a survey: who published it, who holds it, who
collected it, who serves it elsewhere, who owns the rights. The scalar `organisation` block above
keeps its own meaning, the primary custodial responsibility that drives discovery, and it is not
replaced by this list.

Most surveys need only the scalar block. The list earns its place where the parties genuinely differ,
which in Australian MT is common: a contractor collects, a state survey holds and releases, a national
agency publishes.

### 17.1 organisations[]

| | |
|---|---|
| Obligation | optional |
| Type | list of mapping |
| Row keys | `name` (required), `ror`, `roles` (list, required, at least one token), `primary_custodian` (boolean) |
| Roles | `publisher`, `custodian`, `distributor`, `data_collector`, `rights_holder`, `hosting_institution` |

A row with no `roles` is warned by the validator and dropped from the published survey-metadata.json rather than served; the contribution form drops such a row before packaging.

```yaml
organisations:
  - name: "Geological Survey of South Australia"
    ror: https://ror.org/04y8k6r48
    roles:
      - custodian
    primary_custodian: true
  - name: "Geoscience Australia"
    roles:
      - publisher
      - distributor
```

`roles` is a fail-closed vocabulary: an unrecognised role blocks validation, because a wrong role
publishes a false claim about who holds or released the data.

**A publisher is never inferred.** Structured citation generation that needs a publisher fails closed
when no row is marked one, rather than assuming the custodian also published. If a body published the
release, say so.

`primary_custodian: true` may appear on at most one row, and only on a row whose roles include
`custodian`: the flag selects among custodial rows. It is the deterministic source of the
`organisation` that MTCAT projects, which is why it is an explicit curated choice rather than "the
first element of the array". Absence means "not the primary custodian"; the key is never written
`false`.

`ror` is omitted when unknown, never written as `null`. An absent ROR says "not recorded"; a null one
would read as a claim that there is none.

The Add Survey page seeds the first row from the organisation you name in the essentials, as the
custodian, under an `INFERRED-REVIEW` comment. That comment is a YAML comment: no parser sees it and
nothing is served from it. The curator editor surfaces it as a "needs review" chip, and saving the
section clears it. See
[survey-metadata.md 13 organisations[]](survey-metadata.md#13-organisations) for how the block is
projected into the published record.

## 18 Citation

`citation` is preference and guidance over the survey's identifiers. It is never a second
bibliographic record: title, year, version and authors already live in their own fields.

### 18.1 citation.preferred_text and citation.text_source

| | |
|---|---|
| Obligation | optional |
| Type | string; `text_source` is `source_provided` or `ausmt_generated` |

```yaml
citation:
  preferred_text: "GSSA (2016). AusLAMP South Australia. [Data set]."
  text_source: source_provided
```

`preferred_text` is the wording a source or custodian supplied, reproduced **verbatim**. It is never
rewritten, normalised or reconstructed from the other fields. A dataset with no persistent identifier
is still citable by this text alone.

`text_source` says where the wording came from and is fail-closed. It belongs to `preferred_text` and
is meaningless without it, so a survey that carries one carries both. A contributor's wording is
always `source_provided`; `ausmt_generated` describes wording AusMT composed.

### 18.2 citation.preferred_identifier

| | |
|---|---|
| Obligation | optional |
| Type | mapping `{scheme, identifier}`, both required when present |

```yaml
citation:
  preferred_identifier:
    scheme: DOI
    identifier: 10.25914/abc
```

The identifier the published citation should quote. Both halves are required: a half-declared
identifier cannot anchor the invariant, so the validator refuses one.

**It must equal an identifier this survey designates.** The designation home is
[`identity_classification`](#20-identity-and-designation): `represents[]` under Case A,
`own_identifiers[]` under Case B. A `preferred_identifier` that matches no designated pair is a
validation FAILURE, not a warning, because MTCAT's `doi`, the primary identifier and the preferred
citation identifier are one chain that must never disagree.

This is why the Add Survey page never writes it. A contributor pastes the identifier their dataset
already has, and it is recorded as a `related_identifiers[]` row with a comment saying what they meant
by it. Turning that into a designation is a curator act, made in the editor beside
`identity_classification` so both halves of the chain are set together.

### 18.3 citation.additional[]

| | |
|---|---|
| Obligation | optional |
| Type | list of mapping `{identifier?, preferred_text?, reason}` |

Further citations a user of the data should give: a derived product, the repository copy, a required
source credit, a companion release. `reason` is required on every row, which is what keeps the layer
readable rather than an opaque pile of identifiers. The curator editor has no widget for these rows
yet; it carries them through every save untouched and offers the section's raw-JSON box for editing.

## 19 Acknowledgements

### 19.1 acknowledgements[]

| | |
|---|---|
| Obligation | optional |
| Type | list of mapping |
| Row keys | `text` (required), `type`, `source` |
| Types | `required_source`, `custodian`, `community`, `traditional_owners`, `field_support`, `infrastructure`, `access_provider` |

```yaml
acknowledgements:
  - text: "Data supplied by the Geological Survey of South Australia."
    type: custodian
    source: "GSSA licence deed"
```

Wording AusMT is required to reproduce. It is preserved **verbatim** and is permanently distinct from
citation: an acknowledgement never substitutes for citing the dataset, and citing the dataset never
discharges an acknowledgement.

`text` is the row. A textless row says nothing and fails validation. `type` is a candidate vocabulary
still being validated against real holdings, so an unrecognised type warns rather than blocks; `source`
is free text naming who requires the wording.

The CARE `traditional_owner_acknowledgement` field ([15 CARE](#15-care)) stays where it is. The two
homes coexist for now; a survey may use either or both.

## 20 Identity and designation

### 20.1 identity_classification

| | |
|---|---|
| Obligation | optional |
| Type | mapping `{case, represents[]` or `own_identifiers[]}` |
| Cases | `case_a`, `case_b` |

```yaml
identity_classification:
  case: case_a
  represents:
    - scheme: DOI
      identifier: 10.25914/abc
```

Every survey record is one of two things, and the record has to say which.

**Case A** means this record is the *same* dataset or release as one already published elsewhere:
AusMT is serving a copy, not minting a new release. The identifiers it is the same as go in
`represents[]`, and each of them must also appear as a `related_identifiers[]` row, exactly, scheme
for `identifier_type` and identifier for identifier.

**Case B** means this is a *distinct* AusMT-published release, whose own identifiers go in
`own_identifiers[]`.

`case` is fail-closed. A designation list, when present, is non-empty, and each row is a complete
`{scheme, identifier}` pair. The list that does not belong to the declared case must be absent.

This block is what [`citation.preferred_identifier`](#182-citationpreferred_identifier) is checked
against, and what the published record's `identifiers[]` is projected from. It is curator-written: the
Add Survey page never touches it.

## 21 Dates

### 21.1 dates

| | |
|---|---|
| Obligation | optional |
| Type | mapping |
| Keys | `start`, `end`, `issued` |

```yaml
dates: { start: 2015-06-01, end: 2016-02-14, issued: 2016-05-01 }
```

`start` and `end` are the acquisition window and accept a bare year or an ISO date.

`issued` is different in kind: it is the date the dataset or release was **published**, and it is a
full ISO calendar date. A bare year is refused, and it is never inferred from the acquisition window,
because "when the data were collected" and "when the data were released" are different facts and a
guess at the second is a false claim. When the publication date is unknown, leave `issued` absent.

---

## Retired keys

These keys are not offered by the curator metadata editor. Each raises a deprecation warning when it
carries a real value. Nine are listed below. Four are still read as fallbacks, so an un-migrated
package publishes as before: `identifiers.dataset_doi`, `time_series.collection_pid`,
`instruments[].pid` and `sources[]`. The other five, `lead_investigator`,
`principal_investigators`, `identifiers.related_publication`, `identifiers.related_publication_doi`
and `identifiers.project`, are read by nothing; the migration scripts delete them, though the curator
editor round-trips them verbatim until they run. Migration scripts live in `ausmt-surveys/_tools/`.

`lead_investigator` and `principal_investigators` were the last two the engine still read, into a
back-compat `investigators` facet that no interface rendered. That reader is gone: the migration seeds
`creators[]`/`contributors[]` from them and deletes them, the Add Survey page no longer writes them,
and the curator editor no longer models them. A package that still carries either is simply carrying
an unmodelled key, byte-preserved and read by nothing.

| Retired key | Replaced by | Migration |
|---|---|---|
| `lead_investigator` | a `contributors[]` row with `role: ProjectLeader`; deleted by the migration, read by nothing | `migrate_credit.py` |
| `principal_investigators` | `creators[]`; deleted by the migration, read by nothing | `migrate_credit.py` |
| `identifiers.dataset_doi` | a `related_identifiers[]` row | `migrate_identifiers.py` |
| `time_series.collection_pid` | a `related_identifiers[]` row; NCI-custodian rows gain `identifies: raw_packed` | `migrate_identifiers.py` moves the value; `migrate_identifies.py` infers the level for NCI rows and lists any other custodian for curator fill-in |
| `identifiers.related_publication_doi` | `publications[]` | `migrate_identifiers.py` |
| `identifiers.related_publication` | nothing; free text, dropped by the script | `migrate_identifiers.py` |
| `identifiers.project` | nothing; read by nothing | `migrate_identifiers.py` |
| `instruments[].pid` | `identifiers.instrument_pid`, or a typed `related_identifiers[]` row | no script; a curator moves the value by hand |
| `sources[]` | a `related_identifiers[]` row with `identifies: entire` plus the [acquisition keys](#66-acquisition-keys) | `migrate_identifies.py` |

A value the curator editor does not model is carried through its round-trip verbatim, so hand-edited
YAML is never silently dropped.

## Flat key aliases

Both the validator and the engine read these flat spellings, so a package that uses them needs no
migration. New packages use the structured form.

| Structured | Flat |
|---|---|
| `organisation: { name, ror }` | `organisation: "Name"` |
| `data_types: [ … ]` | `data_type: …` |
| `funding: [ … ]` | `funders: [ … ]` |
| `processing: { software }` | `provenance: { processing_software }` |

## Relationship to the survey package

`survey.yaml` describes the package as a whole; it is the package's primary metadata record.
Station-level information (coordinates, deployment dates, sensor orientations) comes from the
transfer-function files themselves, and curated acquisition facts from the package's
[`run-metadata.csv`](#113-run-metadatacsv-the-curated-acquisition-sheet). See [Survey package](../data-model/survey-package.md).
