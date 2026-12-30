# Scientific method

Black Ice v4 estimates untreated representative surfaces. Its heat and water budgets are simplified research implementations motivated by METRo and RoadSurf. Both describe road-surface energy and mass balances and the role of subsurface heat storage. The coefficients in this repository are provisional and configurable in `blackice/model.py`. They were selected for physically interpretable ranges and synthetic sensitivity checks. Local observations are required to fit and verify them. [METRo](https://doi.org/10.1175/1520-0450%282001%29040%3C2026%3AMANMFR%3E2.0.CO%3B2) · [RoadSurf 1.1](https://doi.org/10.5194/gmd-17-4837-2024)

## Temperature estimates

The model updates an areal heat budget in five-minute substeps with hourly forcing. Heat fluxes in W/m² include absorbed shortwave, net longwave, wind-dependent sensible heat exchange, conduction to a substrate reservoir for roads, and the latent heat of evaporation, deposition and phase change. The bridge exchanges sensible heat with air through the deck underside and has no ground reservoir. No fixed bridge temperature offset is applied. The air temperature is the cold-start temperature of both pavement and substrate. A missing required thermal field interrupts the model and restarts the thermal spin-up counter.

The shortwave approximation uses location, UTC solar geometry, cloud fraction and albedo. The longwave term uses a Brutsaert-style clear-sky emissivity estimate with a cloud adjustment. It has no direct radiation measurement, bridge-specific underside radiation, shadow, local topography or downwelling radiation correction. Sensitive cases near freezing should be reviewed alongside other guidance. [NOAA solar equations](https://gml.noaa.gov/grad/solcalc/solareqns.PDF) · [Brutsaert 1975](https://doi.org/10.1029/WR011i005p00742)

| Parameter | Experimental value | Role |
|---|---:|---|
| Areal heat capacity | Road 240,000 and bridge 180,000 J m⁻² K⁻¹ | Controls thermal lag |
| Road substrate heat capacity and coupling | 1,200,000 J m⁻² K⁻¹ and 9 W m⁻² K⁻¹ | Represents effective ground storage |
| Air exchange | 5 + 4 × wind speed in m/s, W m⁻² K⁻¹ | Bridge adds 55% for underside sensible exchange |
| Pavement emissivity and albedo | 0.95 and 0.16 | Snow above 1 mm SWE uses an albedo of 0.60 |
| Maximum modeled liquid film and glaze | 0.8 and 5 mm | Bounds drainage/retained film and glaze reservoir |
| Spin-up and warm reset | 12 valid thermal hours and 8 warm dry hours | Unresolved moisture can clear after sufficient modeled dry conditions above 5 °C |

## Water and phase accounting

The vapor budget uses the air vapor pressure and saturation at the modeled surface, with saturation over ice for cold surfaces. A bulk transfer coefficient derived from sensible heat exchange drives evaporation, condensation, deposition and sublimation. The liquid film, snow water equivalent and glaze reservoirs track mass in mm water equivalent. A 0 °C phase boundary and the latent heat of fusion limit hourly melting and refreezing. Reservoirs can persist through extended cold. The model omits salt, traffic, plowing, runoff from surrounding terrain, snow compaction and precipitation temperature.

- **Residual moisture refreezing** transfers stored liquid film to ice, including liquid from melted snow or existing ice.
- **Active icing** credits classified freezing rain or freezing drizzle when liquid freezes during that time step. For freezing fog the model credits vapor deposition when present. Droplet collection has no observationally supported rate here. A cold hour with freezing weather and unresolved accretion is Unknown.
- **Frost or vapor deposition** credits net deposition at sufficiently cold surfaces. Estimates depend strongly on humidity, modeled surface temperature and cloud cover.

MRMS provides gauge-adjusted precipitation mass, not observed wet pavement. METAR gives local air forcing and phase proxies. NDFD QPF totals are apportioned over their documented intervals and combined with NDFD weather type. Mixed or absent phase remains unresolved. NDFD ice and snow accumulations are retained as contextual fields, and a disagreement between hourly phase and nonzero ice guidance is flagged. PoP is included as context and never enters the moisture budget. During the live cycle, observations are replayed from a saved checkpoint 22 hours back so preliminary products can be replaced. Forecast state is kept out of the observation checkpoint. Unknown precipitation or a missing thermodynamic hour marks moisture history uncertain.

## Risk and time semantics

The index is the rounded glaze mass divided by a 0.30 mm reference and multiplied by 100, capped at 100. That reference and category cutoffs are heuristic. Impact, safety, probability and friction require separate evidence. Minimal is 0, Low is 1–34, Moderate is 35–64, and High is 65–100. Unknown is serialized as `null`. A positive signal can retain an index in incomplete data with Low confidence and flags. A zero signal with unresolved wetness, substantial modeled snow, or missing inputs becomes Unknown. Snow or packed-snow road hazards require independent assessment.

Each UTC timestamp denotes the start of an hour and states summarize the end of that hour. Display times are formatted in America/Chicago, including CST or CDT. A risk window begins at the first Moderate or High hour, peaks at the first maximum, and ends at the first subsequent evaluable hour below Moderate. A window crossing the beginning, forecast boundary or an unknown hour is explicitly incomplete. Phase and QPF timing are often less precise than an hour.

## Machine-readable publication

`forecast.json` includes schema version, model version, configuration signature, generation time, units, and source metadata. Each of the 30 location objects has original coordinates, grid URL, NDFD issue timestamp, 22 hours of antecedent station/QPE/time provenance and 72 UTC hourly forecast rows. The hourly rows include time, normalized meteorology, NDFD context fields and per-surface index, estimated temperature, moisture, glaze, snow, dominant mechanism, confidence and explanatory flags. `episodes.bridge` and `episodes.road` provide separate elevated-risk windows. State and QPE point caches are short-lived workflow artifacts. Original gridded files are fetched transiently.
