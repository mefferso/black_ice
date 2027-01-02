# Changelog

Selected release history; GitHub commits, PRs and scientific QA records are authoritative. Entries are not automatically a scientific validation statement.

## 2027-01-02 UTC — AWC obscured-sky (OVX) METAR cover code decoded

- `metar_thermal` now maps AWC's `OVX` cover code (vertical visibility in dense fog) to full cloud cover, like the existing `VV` entry. OVX was the only cover code in the AWC feed missing from the table, so every fog report decoded to cloud=None; when a station spent a full clock hour in fog (KPQL, 03:00–05:00Z on 2027-01-02), the antecedent hour had no usable thermal report, the surface state was censored, and Pascagoula published its first 6 forecast hours Unknown on both surfaces. Temperature, dew point and wind were present throughout. One-line decode fix plus a regression test using the actual KPQL fog reports.

## 2027-01-02 UTC — freeze-race readout (display only)

- The location panel gains a "Freeze race — wet pavement vs. freezing" readout for both surfaces: the first at/below-freezing sample (bracketed, already-frozen, or gap-censored), modeled water at that sample in dry/thin/substantial bands tied to the index scale, the end of the last tracked precipitation before the crossing, and the drying window between them. Surfaces that never cross report their minimum estimated pavement temperature. Pure derivation from published hourly rows in `site/freezerace.mjs`; no model, schema or publication change. Owner-requested for the post-frontal wet-road decision (rain ends, cold air arrives hours later).

## 2027-01-02 UTC — unresolved-moisture Unknown suppression fix (model 4.0-experimental.7)

- Zero glaze indexes are no longer suppressed by moisture/amount/phase uncertainty when modeled pavement is above 5 °C; the uncertainty remains recorded and latched for later cold hours. A missing precipitation amount with phase resolved to `none` no longer latches moisture uncertainty. Antecedent hours whose QPE amount is unavailable resolve phase to `none` when the selected station's complete METAR positively reports no precipitation (amount stays missing in coverage). NDFD null-weather placeholder hours adopt the unanimous resolved phase of their single QPF source interval, flagged as adopted.
- Motivation: the Jan. 2, 2027 09:15 UTC cycle published 2,216 of 4,320 surface-hours as Unknown — the systematically unpublished final antecedent QPE hour latched moisture uncertainty at all 30 points (first seven forecast hours suppressed), and NDFD placeholder weather latched it again inside the Jan. 3 rain blocks (23/30 points suppressed to the horizon at pavement 16–28 °C). A local same-start rebuild with the fix scored 4,152/4,320; remaining unknowns trace to genuine METAR thermal gaps. Schema unchanged; model version bump invalidates prior checkpoints for a clean replay.

## 2027-01-02 UTC — regional decision support and feasibility

- Simplified map and forecast wording; no repeated complete-coverage counts, concise regional and location status, optional diagnostics, with missing-state, snow, stale and expired indicators retained.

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
