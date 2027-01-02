# Scientific method

Black Ice v4 estimates untreated representative surfaces. Its heat and water budgets are simplified research implementations motivated by METRo and RoadSurf. Both describe road-surface energy and mass balances and the role of subsurface heat storage. The coefficients in this repository are provisional and configurable in `blackice/model.py`. They were selected for physically interpretable ranges and synthetic sensitivity checks. Local observations are required to fit and verify them. [METRo](https://doi.org/10.1175/1520-0450%282001%29040%3C2026%3AMANMFR%3E2.0.CO%3B2) · [RoadSurf 1.1](https://doi.org/10.5194/gmd-17-4837-2024)

## Temperature estimates

The model updates an areal heat budget in five-minute substeps with hourly forcing. Heat fluxes in W/m² include absorbed shortwave, net longwave, wind-dependent sensible heat exchange, conduction to a substrate reservoir for roads, and the latent heat of evaporation/sublimation of retained precipitation and phase change. The bridge exchanges sensible heat with air through the deck underside and has no ground reservoir. Separate heat budgets allow a bridge to cool or warm more quickly than a ground-coupled road under the same weather. The air temperature is the cold-start temperature of both pavement and substrate. A missing required thermal field interrupts the model and restarts the thermal spin-up counter.

The shortwave approximation uses location, UTC solar geometry, cloud fraction and albedo. The longwave term uses a Brutsaert-style clear-sky emissivity estimate with a cloud adjustment. It has no direct radiation measurement, bridge-specific underside radiation, shadow, local topography or downwelling radiation correction. Sensitive cases near freezing should be reviewed alongside other guidance. [NOAA solar equations](https://gml.noaa.gov/grad/solcalc/solareqns.PDF) · [Brutsaert 1975](https://doi.org/10.1029/WR011i005p00742)

| Parameter | Experimental value | Role |
|---|---:|---|
| Areal heat capacity | Road 240,000 and bridge 180,000 J m⁻² K⁻¹ | Controls thermal lag |
| Road substrate heat capacity and coupling | 1,200,000 J m⁻² K⁻¹ and 9 W m⁻² K⁻¹ | Represents effective ground storage |
| Air exchange | 5 + 4 × wind speed in m/s, W m⁻² K⁻¹ | Bridge adds 55% for underside sensible exchange |
| Pavement emissivity and albedo | 0.95 and 0.16 | Snow above 1 mm SWE uses an albedo of 0.60 |
| Maximum retained liquid film | 0.8 mm | Liquid above this depth is accounted as runoff. Frozen water remains in the model until melt or sublimation. |
| Spin-up and warm reset | 12 valid thermal hours and 8 warm dry hours | Unresolved moisture can clear after sufficient modeled dry conditions above 5 °C |

## Water and phase accounting

The vapor budget uses the air vapor pressure and saturation at the modeled surface, with saturation over ice for cold surfaces. A bulk transfer coefficient derived from sensible heat exchange limits evaporation and sublimation of stored precipitation. Positive vapor transfer is explicitly excluded from both water and heat budgets: dew, frost deposition, and freezing-fog vapor accretion do not seed any ice reservoirs, even indirectly after thaw and refreeze. This deliberate precipitation-only research scope is not a complete road surface energy balance. The liquid film, snow water equivalent and glaze reservoirs track mass in mm water equivalent. A 0 °C phase boundary and the latent heat of fusion limit hourly melting and refreezing. Reservoirs can persist through extended cold. The model omits salt, traffic, plowing, runoff from surrounding terrain, snow compaction and precipitation temperature.

- **Residual moisture refreezing** transfers stored liquid film to ice, including liquid from melted snow or existing ice.
- **Active icing** credits classified freezing rain or freezing drizzle when liquid freezes during that time step. Freezing fog droplet collection and vapor accretion are outside scope; a cold hour with unassessed freezing fog or unresolved freezing precipitation is Unknown rather than a fabricated icing signal.

MRMS provides gauge-adjusted precipitation mass, not observed wet pavement. METAR gives local air forcing and phase proxies. NDFD QPF totals are apportioned over their documented intervals and combined with NDFD weather type. Mixed or absent phase remains unresolved. For positive MRMS QPE, same-station METAR/SPECI evidence in the hourly accumulation window (start exclusive, end inclusive) can rule out a single known phase. A competing phase leaves the hourly amount unallocated and records the report times. Unsupported NDFD weather types also prevent phase assignment. The actual transition time is unresolved. Known totals with unresolved phase are recorded separately from water that enters the reservoirs. AWC reports are fetched in small station groups, checked against raw thermodynamics and selected for usable thermal fields before proximity and report age. NDFD ice and snow accumulations are retained as contextual fields, and a disagreement between hourly phase and nonzero ice guidance is flagged. PoP is included as context and never enters the moisture budget. During the live cycle, observations are replayed from a saved checkpoint 22 hours back so preliminary products can be replaced. Forecast state is kept out of the observation checkpoint. Unknown precipitation or a missing thermodynamic hour marks moisture history uncertain.

## Glaze index and time semantics

The glaze-ice index is the rounded glaze mass divided by a 0.30 mm reference and multiplied by 100, capped at 100. The reference and cutoffs are heuristic. Minimal is 0, Low is 1–34, Moderate is 35–64, and High is 65–100. Unknown is serialized as `null`. A positive signal can retain an index in incomplete data with Low confidence and flags. A zero signal with unresolved wetness, modeled snow above the provisional display threshold, or missing inputs becomes Unknown. A separate snow indicator at 0.1 mm modeled SWE or more means snow and compacted-snow roadway hazard remains unassessed at any glaze index. The SWE indicator is a visibility threshold, with no traction calibration.

UTC `interval_start` denotes the start of hourly forcing and `state_time` denotes the state at interval end. Display dates and times include CST or CDT at both ends. Positive glaze samples define possible icing windows, including brief or low-index signals. An onset bracket requires a zero sample immediately before a positive sample. Glaze may already be present if the first sample is positive or the first positive sample follows missing data. A peak is the first maximum and its contiguous plateau. A dissipation bracket requires a subsequent zero sample. An unknown sample or the end of the horizon leaves dissipation unresolved. These are sample intervals with hourly and input uncertainty, and should be interpreted as guidance for timing.

The map identifies **active precipitation icing or residual liquid refreezing**, plus no modeled signal, unknown, and a separate unassessed snow indicator. It displays hourly QPF, dewpoint, known antecedent QPE and forecast QPF with missing amounts counted separately. Zero tracked precipitation is not proof of a dry road. The research index uses only the new precipitation-derived reservoirs and its timing is derived from those values; earlier as-issued vapor-inclusive forecasts remain unchanged in the archive. The model version and checkpoint signature changed so every point replays the existing 22-hour observation window from a clean uncertain initial state rather than importing frost-contaminated liquid, ice, or thermal history. The machine-readable `icing_scope: "precipitation_only"` identifies compatible output. The header shows only a compact cycle time and essential stale/coverage status, with details available in the location information. Neither the research index nor modeled frozen water is calibrated to traction or severity.

## Coverage and publication

Each point reports forecast thermal, precipitation and scored hours by 24-hour window for both surfaces. Antecedent summaries include usable and suspect thermal counts, consecutive usable hours immediately before the forecast, precipitation completeness and freshest usable observation. The publication includes station-level METAR coverage, NDFD issuance and field interval provenance, MRMS product/URL and availability flags.

- **Coverage review available** means each point and forecast window has at least 18 of 24 thermal, precipitation and scored hours on both surfaces, the antecedent and source checks pass, and regional near-term coverage passes. The 75% threshold tolerates isolated missing samples while exposing meaningful gaps over a day.
- **Degraded** means one or more point, window, source, or spin-up criteria failed. A 12-hour antecedent requirement uses the model's existing thermal spin-up minimum. Consecutive thermals and usable precipitation are counted separately.
- **Abstain** applies when fewer than 15 of 30 locations have at least 12 scored hours out of the first 24 on either surface. Partial local estimates remain visible with explicit regional abstention. Unknown values remain unknown. Failure to acquire any valid NDFD issuance rejects the update and retains the prior publication.

These are conservative display and availability rules for experimental review, not thresholds derived from observed impacts. The surface budget includes initial and final storage, allocated and unresolved precipitation, signed vapor transfer, liquid runoff, external heat, phase-change energy and numerical closure residuals. The energy accounting uses the existing model terms; precipitation enthalpy, treatment and snow compaction are still omitted.

## Machine-readable publication

Schema 2 of `forecast.json` includes model and configuration versions, generation time, units, forecast readiness, source provenance and station-hour coverage. Each of the 30 points includes original coordinates, NDFD URL and issuance time, 22 hours of antecedent evidence and 72 interval/start-end forecast rows. Per-surface output carries the glaze index, temperature, liquid/snow/ice estimates, dominant mechanism, confidence reasons, snow status and budget. Per-surface `episodes` records onset status, first/last positive sample, peak interval and ending status. NDFD fields retain input interval start/end, native value and apportioned fraction for accumulated quantities. State and QPE caches remain short-lived workflow artifacts.

## As-issued archive

After Pages confirms deployment, the archive job extracts the same `forecast.json` from the Pages artifact. The compressed cycle bundle includes those exact bytes and a manifest with generation and deployment times, valid-time bounds, model/configuration versions, commit, workflow run and SHA-256 digest. The forecast preserves the input intervals, NDFD issue times, MRMS/METAR provenance and coverage and uncertainty for each point and surface.

Each cycle is stored as a write-once GitHub Actions artifact for up to 90 days, subject to repository retention. The job also appends that bundle to one GitHub Release draft per UTC month and publishes a completed month as a prerelease when a later month is ingested. Curated monthly releases avoid growing the source Git history and keep each release under GitHub's 1,000-asset limit at the intended six-hour publication cadence (hourly forecast intervals are unchanged). The workflow rejects replacement of an archived cycle with a different digest. Repository-level immutable releases, when enabled by an administrator, additionally lock the published monthly assets. Pending reviews, failed deployments and local reconstructions never enter this production collection.

For issue #16, a positive hourly accumulation remains unallocated if any report from the selected station inside the accumulation window shows unsupported hydrometeors or PWINO, or if supported phases compete. This applies to MRMS and eligible METAR one-hour fallback amounts. Phase evidence identifies the reports with unresolved phase.

### Zero and unresolved precipitation evidence (#17)

| Amount evidence | Phase or weather evidence | Model treatment |
| --- | --- | --- |
| Zero | No precipitation identified or phase unavailable | No new water and no added moisture uncertainty from phase alone |
| Zero | Supported precipitation indicated, or NDFD ice/snow amount positive | Conflicting amount is unavailable; no allocation |
| Missing or trace without measurable amount | Any phase | No allocation; moisture remains uncertain |
| Positive | Resolved supported phase | Allocate to the indicated reservoir |
| Positive | Mixed, missing or unsupported phase | Retain the amount as unresolved and unallocated |

Freezing fog remains outside precipitation accretion scope and retains the unresolved accretion treatment in near-freezing conditions. A zero input does not independently establish a dry surface or clear antecedent moisture uncertainty.

For #18, checkpoint compatibility includes location configuration and the source preprocessing revision. Incompatible or malformed data is skipped. Final MRMS cache entries carry hour, geometry, product and source URL, and are reusable only with a complete validated point set. Preliminary and partial data remain usable for their valid points for the current cycle. Location details identify MRMS and METAR evidence by their actual sources.

### Publication checks (#19)

The schema-2 validator rejects nonfinite and out-of-range forcing and surface values, inconsistent precipitation phase and confidence, and missing scored state values. Publication, Pages deployment and forecast archive events record health independently. Exact-byte archive tests and tests for retained publication on acquisition failure remain release checks. CI runs the app in Chromium at desktop and mobile sizes against controlled forecast data and source failure.
### Warm-surface scoring, METAR phase resolution and NDFD placeholder weather

Three evidence rules (model 4.0-experimental.7) keep unresolved moisture from suppressing zero glaze indexes in hours where it cannot be ice, without fabricating amounts or assigning unresolved totals to a reservoir:

- **Warm-surface gate.** `antecedent_moisture`, `precipitation_amount` and `precipitation_phase` uncertainty suppress a zero index only when the modeled pavement is at or below `moisture_gate_pavement_c` (5 °C, the warm-dry reset threshold). Above the gate the uncertainty codes, flags and Low confidence are still published and the moisture state remains latched for later cold hours; only the suppression of that hour's zero is removed, because unresolved water on a warm surface would be liquid, not glaze.
- **METAR phase-only resolution.** When an antecedent hour's QPE amount is unavailable but the selected station's complete report positively reports no precipitation (no present-weather kinds, no trace, no accumulation group, no freezing fog), the hour's phase resolves to `none`. The amount stays missing and is still counted missing in coverage; a missing amount with phase `none` does not latch moisture uncertainty, while a missing amount with any other or unresolved phase still does.
- **NDFD placeholder weather.** NDFD weather grids contain long placeholder intervals with a null weather value interleaved with resolved weather inside one QPF source interval. When every weather-resolved hour sharing an hour's single QPF interval agrees on one phase (rain, snow or active), a placeholder hour adopts that phase, flagged as adopted; disagreement, unsupported codes and freezing fog leave the phase unresolved. This matches the existing uniform apportionment of the QPF amount across its interval.

The January 2, 2027 09:15 UTC cycle motivated these rules: the final antecedent QPE hour is systematically unpublished at run time (amount missing at all 30 points), which latched moisture uncertainty at the end of a dry antecedent and suppressed the first seven forecast hours everywhere, and null-weather placeholder hours inside the January 3 QPF blocks latched the same uncertainty for the remaining horizon at 23 of 30 points despite known rain and pavement at 16–28 °C. Scored surface-hours in a same-start local rebuild rose from 2,104 of 4,320 (as published) to 4,152 of 4,320; the remaining unknowns trace to genuine METAR thermal gaps. This is a display/evidence correction, not a validation result.

### Thermal forcing gaps

For issue #15, a single hour bracketed by complete hours in one forcing series uses linear interpolation for missing thermal variables, with provenance in the surface flags. Source values and precipitation inputs remain as received. Observations and forecast hours are processed separately. Across a longer or unbracketed gap the model retains historical reservoirs for conditional, mass-balanced computation and suppresses surface depths and icing classifications. Publication resumes after the existing warm-dry moisture reset and thermal spin-up criteria have both been met. This conservative rule can reduce scored coverage during prolonged cold. Conditional budget closure cannot establish whether historical ice persisted.

### Phase 1 independent QA follow-up

Routine METAR P groups are report-relative. The source records the previous routine report and report end and evaluates same-station bodies and timestamped precipitation remarks within the accumulation. A clean offset fallback is disclosed as an hourly proxy. Partial SPECI amounts and amounts overlapping represented MRMS or earlier fallback intervals are excluded from QPF. Eligible routine amounts with unidentifiable bounds or competing phase remain unresolved. MRMS retains its own UTC accumulation axis.

Isolated thermal interpolation publishes effective terms and source brackets alongside raw forcing. The modeled state carries the latest interpolation lineage and reports conditional confidence while it persists. That lineage clears after the configured spin-up duration has elapsed following interpolation and the warm-dry reset condition is met. Observation checkpoints contain only observation-driven state. The new checkpoint revision requires explicit reservoirs, physically bounded temperatures and coherent counters before reuse.

New publications carry initial and final energy terms for independent closure checks. The validator checks scored budgets, allows for rounded depth precision in the glaze index and recomputes episodes from hourly rows. Earlier schema-2 archive assets retain their original bytes.
