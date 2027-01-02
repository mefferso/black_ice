# Experimental forcing and surface-state feasibility (research only)

Baseline: `e13e7556c263662bf15d7b09dc4a59ef003db17f`. This is a development-only feasibility spike, not Phase 2 scoring, a skill assessment, calibration, or an approved production forcing change. Keep the official NDFD forcing, 72-hour scope, model coefficients, published schema and production archives unchanged. Issues #23–#26, #31 and #32 are research dependencies; verified Gulf Coast pavement observations, sensor metadata and treatment remain blocked. No holdout truth or measurements were accessed.

## 1. Timing and precipitation phase

The live Jan 2 08:16 UTC forecast contained 2,160 point-hours. All QPF source records used six-hour NDFD accumulation intervals with 1/6 weights. This is not hourly precipitation timing, regardless of the five-minute thermal integration. Six identical positive hourly fractions can begin wetting too soon, force residual moisture after actual rain stops, or strand water on the cold side of a frontal transition.

The research-only helper `research/forcing_feasibility/feasibility.py` demonstrates a conservative candidate:

- Use one complete original official six-hour total, not a six-hour portion inferred from a longer or truncated source record. Require all six exact UTC CAM one-hour liquid-equivalent amounts on one native grid, location, source and cycle; check units and nonnegative finite values, original initialization, source reference and known source availability no later than experimental issuance. Record retrieved time, native interval, GRIB byte/checksum and grid identity too when integrating actual data. Original NDFD issue and validity must be retained. Both source totals stay visible; the experimental amount alone is allocated as `QPF_NDFD * CAM_hour / sum(CAM_hour)`.
- Rational arithmetic in the test helper preserves the original decimal total exactly. In an operational adapter, retain that exact allocation or reconcile final roundoff and assert closure; missing hourly CAM values, overlapping or duplicate intervals, mixed cycles, unverified/late availability, and CAM/NDFD dry-vs-wet conflict veto the candidate. Do not spread the remaining hours or invent water. A partially elapsed six-hour bin is not a complete forecast bin: do not reconcile its earlier hours with future observations or double-count already replayed water.
- Native categorical CRAIN/CFRZR/CICEP/CSNOW are instantaneous; they are not measured fractions or evidence of within-hour phase. A positive reallocated CAM-timed hour with no official phase, a contradictory official none, multiple CAM categories, incompatible CAM/NDFD phase or uncertain category stays unallocated by mechanism. Keep the official forcing unchanged and use category comparison only as a veto in this first feasibility design. Unknown/trace amounts are not zeros. Handle freezing drizzle separately because categorical freezing rain may not resolve drizzle.
- NDFD currently maps ice pellets/sleet to the snow reservoir (`blackice/sources.py`), while METAR PL is unsupported in the observation parser. Treat pellets as unresolved for this research candidate unless phase-specific physics is established; don't simply erase snowfall or claim conservative snow-mass classification improves skill. This is a genuine source-consistency question, not a calibrated hazard upgrade.

Use same-cycle exact hourly WxAnalysis APCP windows; do not sum overlapping run totals. Follow its documented precipitation QC, interval and source-product contracts. Ordinary native fields may be withheld for unresolved additivity. No use of another cycle just to fill holes. A future multi-cycle comparison must use common UTC endpoints and explicitly keep each member's own issue, availability and spatial lineage.

## 2. Downward radiation (HRRR)

The frozen model uses empirical solar/cloud shortwave and Brutsaert-style longwave from temperature/dewpoint and cloud fraction. Downward SW/LW are candidates for direct forcing in a standalone research variant; use coincident native HRRR land cells, matching source time and units (W m⁻²). Do not use upward flux or NWP ground skin temperature as pavement flux. Use the code's pavement albedo and emissivity and separately retain outgoing longwave calculated from the surface's own temperature. Instantaneous hourly fluxes should be interpolated between bracketing snapshots and not reported as an exact observed hourly mean. Do not bridge missing snapshots or use a later issued cycle in antecedent as-issued forcing; use explicitly qualified fallback or withhold challenger beyond coverage. HRRR 18-h/48-h horizon is shorter than product's 72 h, so retain NDFD beyond coverage and identify the boundary, with no silent blend.

Illustrative (not modeled or observed) energy scale: 50 W m⁻² for three hours = 540,000 J m⁻². With current capacities (180,000 bridge, 240,000 road J m⁻² K⁻¹), that is 3°C and 2.25°C before feedbacks; at 334 kJ kg⁻¹ latent heat of fusion, equivalent energy for 1.617 mm ice melting/freezing. Actual heat storage and flux adjustment make these not temperature-error estimates. Do not infer forecast improvement from a difference in flux.

Source feasibility uses the project's [WxAnalysis](https://github.com/mefferso/WxAnalysis) for numerical data. [NOAA HRRR surface inventory](https://www.nco.ncep.noaa.gov/pmb/products/hrrr/hrrr.t00z.wrfsfcf00.grib2.shtml) and [public archive](https://registry.opendata.aws/noaa-hrrr-pds/) describe the raw source. A real-road modeling comparison is supported by [METRo](https://journals.ametsoc.org/view/journals/apme/40/11/1520-0450_2001_040_2026_manmfr_2.0.co_2.xml) and [RoadSurf 1.1](https://gmd.copernicus.org/articles/17/4837/2024/), neither of which makes this simplified implementation validated.

## 3. Initialization, moisture bounds and warm recovery

The road reservoir's C/k = 1,200,000 / 9 ≈ 37.04 hours is a nominal thermal timescale with fixed surface boundary temperature, not the lag of the full coupled system. After 12 h an initial substrate perturbation retains ~72% in that simple limit; after 22 h ~55%; after 72 h ~14%. A 12-hour spin-up threshold alone cannot establish deep temperature. The 22-hour rolling observation replay and persistent observation-only checkpoints are valuable; don't replace them with forecast outputs.

Research a matched 22/48/72-hour continuous history using available METAR archives, MRMS Pass1/2 and a strictly time-qualified HRRR land-cell soil temperature proxy; compare the same valid times and distinguish checkpoint reuse, cold start and gaps. IEM/ISD archive access does not prove contemporaneous as-issued availability. HRRR soil depth and surface class must be preserved, not relabeled pavement, nor casually substituted as a site-specific substrate value. Do not fit initial conditions using later pavement truth.

The current model's 8 warm dry hours above 5°C rule is a conditional model reset. In the Jan 2 08:16 forecast, 1,514 of 4,320 surface-hours were Unknown only due to moisture history even though all computed surface temperatures were above 6.4°C. Warm modeled temperatures strongly disfavor persistence of glaze under current assumptions, but do not reconstruct unresolved frozen-water state or rule out all real roadway ice. Explain thermal confidence separately from unknown antecedent wetness. Exclude unresolved thermal gaps from this narrower statement.

A future recovery challenger should track the total water-equivalent upper bound from the latest eligible known state plus every subsequent precipitation upper bound. Positive vapor gains excluded. Known drainage, evaporation and sublimation can only reduce that broad bound; do not subtract uncertain removal. The 0.8 mm cap bounds retained liquid alone, **not** initial frozen-water storage. A missing precipitation amount, unknown initial frozen reservoir, treatment, or unverified state has no justified finite bound; retain unknown. Once a trajectory has a defensible finite mass bound, sample dry/wet/ice partition and substrate scenarios across plausible exposure. These scenarios are conditional sensitivity, not mathematically complete bounds (nonlinear albedo, phase feedback and drainage matter). Do not convert agreement across a handful of scenarios to a false-clear declaration, a reset rule, or calibrated probabilities. Keep current censoring and require prospective confirmation before recommending changed recovery.

## 4. Retention sensitivity and timing counterexamples

Run from repo root:

```sh
python -m unittest research.forcing_feasibility.test_feasibility
python -m research.forcing_feasibility.feasibility
```

The latter runs the frozen model with fully synthetic liquid input, imposed temperature transition (+3 to −3°C then +4°C), same six-hour 3 mm total, same point/exposure, and three timing scenarios plus illustrative 0.2/0.8/1.6 mm caps. No coefficients are tuned and no weather case or truth is scored. The hypothetical liquid phase is imposed to isolate timing and retention, not an inference about actual falling precipitation at subfreezing air temperatures. Onset/end use hourly end samples with displayed ice >=0.002 mm (approximately first nonzero rounded index, not validated physical traction). Counts do not assert ice within every minute.

| Surface / cap | Early 3 mm | Uniform 0.5 mm/h | Late 3 mm |
|---|---|---|---|
| Bridge / 0.8 mm | peak 0.650 mm, positive h4–13 | 2.017, h4–14 | 2.859, h6–14 |
| Road / 0.8 mm | 0.540, h5–13 | 1.610, h5–14 | 1.814, h6–14 |
| Road / 0.2 mm | no positive | 1.023, h5–13 | 1.223, h6–13 |
| Road / 1.6 mm | 1.259, h5–13 | 2.330, h5–14 | 2.537, h6–14 |

The exact same official total can give different modeled onset, glaze mass and persistence. Small cap change removes all positive output in the early-rain road example; no one of these scenarios represents observed roads. Keep duration ranges and sensitivity clearly conditional. Wet film cap, bridge underside ventilation and road material/exposure must eventually be grounded in local metadata; ice and slush mechanical removal and deicing chemical effects are excluded. The mass index saturation at 0.30 mm cannot distinguish the listed larger peaks. No traction severity implication.

## 5. Promotion criteria

Keep all candidate work out of the live forecast. Use an owner-approved separate development comparison with as-issued forcing lineage, exact common valid intervals, and documented local truth eligibility under the existing validation protocol. Study timing, radiation, initialization and retention independently, before interactions; state availability and match coverage separately. Demonstrate numerical closure and report sensitivity, not operational benefit from synthetic cases. Verify low-cost NOAA coverage, source clocks, temporal resolution, land-cell representation, and missingness before running a prospective research shadow. No phase or model promotion, no calibration, and no holdout release solely because the research prototype runs.

## 6. Actual fresh public NOAA WxAnalysis source receipt

Fetched Jan 2, 2027 UTC using the clean WxAnalysis checkout `d443406b78dc058b7be5e0b32c247be1be1b2f80` and its pinned hashed requirements. This was a deliberate **single-cycle source feasibility probe**, not a meteorological forecast investigation or evaluation across the four normally recommended latest eligible cycles. Model did not need a credential or paid data service; raw NOAA range transfer was ~29.78 MB combined. The two complete manifests, selected point CSV hashes, source object ETags, inventory hashes, retrieval timestamps, native grid ID, accumulation intervals and actual study-point rows are summarized in the [retrieval receipt](../research/forcing_feasibility/actual-hrrr-receipt.json). The full raw downloads remain local and are reproducible from the referenced public source objects; no source archive commitment is assumed.

Example reproduction (after installing WxAnalysis per its current instructions; use its checkout above for exact config/version):

```sh
wxanalysis --models hrrr --exact hrrr=2027-01-02T00:00Z --leads 1,2,3,4,5,6 \
  --package synoptic --parameters downward_shortwave_flux,downward_longwave_flux,qpf,precip_type_rain,precip_type_freezing_rain,precip_type_ice_pellets,precip_type_snow,land_mask \
  --domain=-91.5,29.5,-89.5,31.0 --point STUDY,30.4,-90.1,10 --download-mib 180 --output runtime/forcing-feasibility-hrrr
wxanalysis --models hrrr --exact hrrr=2027-01-02T00:00Z --leads 18 \
  --package synoptic --parameters downward_shortwave_flux,downward_longwave_flux,soil_temperature_30cm,soil_temperature_100cm,temperature_2m,land_mask \
  --domain=-91.5,29.5,-89.5,31.0 --point STUDY,30.4,-90.1,10 --download-mib 100 --output runtime/forcing-feasibility-hrrr-day
```

The exact run used the repository's `--config` directory and Python module entry point instead of installed CLI. Grid-point STUDY is the nearest native land cell at 30.386661°N, 90.094910°W, ~1.56 km from requested study coordinate, not an instrumented pavement location. Its HRRR 00Z run yielded the following values (actual point QC pass, all times UTC):

| Valid end | Exact previous-hour APCP (kg m⁻² = mm water equivalent) | Downward SW (W/m²) | Downward LW (W/m²) |
|---|---:|---:|---:|
| 01Z | 0 | 0 | 330.4 |
| 02Z | 0 | 0 | 329.7 |
| 03Z | 0 | 0 | 327.9 |
| 04Z | 0 | 0 | 324.7 |
| 05Z | 0 | 0 | 323.1 |
| 06Z | 0 | 0 | 321.5 |
| 18Z | not requested | 569.4 | 337.5 |

At 18Z, T2 = 292.7568 K, soil 30 cm = 286.61 K, soil 100 cm = 286.54 K, illustrating that model soil and air are not interchangeable even in a relatively warm case. The study's all-four instantaneous categorical fields were zero at all 01–06Z samples. The source provides both exact 1-hour and longer APCP windows; 54 exact-hour point rows spanning 9 sampled points were QC-pass and all were zero. Initial direct surface-index request for F004 timed out, but the subsequent WxAnalysis pressure-product range run F001–006 completed, with all 6 products complete and 477 point rows (19,780,174 bytes selected). The independent 18Z run completed 54 point rows (9,998,531 bytes selected). The six-hour run's precipitation-grid QC also marked some cells insufficient-evidence/no-value; do not extrapolate clean point samples to every cell. Retrieval clock is actual current access, not proof that archived forecast was available at a specific earlier experimental issuance. **No positive wet case or matching as-issued NDFD bin was decoded for this probe, so actual nonzero redistribution and forecast-phase improvement remain unestablished**; the synthetic exact-conservation and front-transition demonstrations only show mechanics. RRFS, longer multi-day antecedent archive continuity and multi-cycle coverage/latency remain to be evaluated.
