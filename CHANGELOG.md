# Changelog

Selected release history; GitHub commits, PRs and scientific QA records are authoritative. Entries are not automatically a scientific validation statement.

## 2027-01-02 UTC — regional decision support and feasibility

- Display all water-equivalent depths to one decimal inch (QPF/QPE, liquid film, frozen water, and SWE), with trace distinction and missingness preserved. Surface-water chart ticks use distinct tenths; plotted values and model calculations remain unrounded.

- Default 24-hour overview, compact regional status, minimum estimated surface temperature layer, regional timing matrix and aligned location charts, with missing rows, unresolved states, snow and boundary censoring explicitly distinguished.
- Census interstate geographic references and optional FHWA bridge inventory labels; no new modeled locations or areal/route safety claims.
- Separately reproducible research-only HRRR radiation, hourly QPF timing, initialization, moisture-state and retention feasibility. No promotion or calibrated skill assertion. Existing model, forcing, locations, schema, archive and six-hour cadence unchanged.

## 2027-01-01 UTC — Phase 1 experimental release

- [PR #46](https://github.com/mefferso/black_ice/pull/46) merged at `d3aacac` after Dom accepted `46757b6`. Includes publication recovery guards, current-hour navigation, thermal-gap provenance and censoring, METAR phase/amount handling, checkpoint/cache integrity, and publication and browser validation.
- The [operational record](docs/phase-1-experimental-release.md) records fresh live Pages verification, the matching as-issued archive, and scheduled read-only cadence reports. Independent pre-release acceptance is complete. Cadence and recovery monitoring remain open under #34 and #14.

## 2026-12-31 — project organization
- Added phased roadmap, audit, developer instructions, decision log, validation protocol, handoff, and issue/phase tracking (#14–#38).
- No production code or science changes.

## 2026-12-31 — UI refinements
- [PR #13](https://github.com/mefferso/black_ice/pull/13) merged at `112a8eb`; smaller masthead, taller responsive map, display units inches including trace, retained essential freshness.

## 2026-12-30 — experimental v4
- [PR #1](https://github.com/mefferso/black_ice/pull/1) and QA #2–#10; source coverage, phase/mass accounting, timing, snow status and validation safeguards. See [QA record](docs/qa-remediation.md).
- [PR #11](https://github.com/mefferso/black_ice/pull/11) mechanism display; [PR #12](https://github.com/mefferso/black_ice/pull/12) precipitation-derived scope and status banner removal.
- Experimental status; direct pavement validation and operational skill evaluation pending.
