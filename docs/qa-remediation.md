# Scientific QA remediation

The comparison target is the audited PR #1 commit `ce650c0bc130930716320f4e94e693fbe2642340`. Each issue below was reproduced before changes. The remediated product remains experimental and is ready for independent scientific verification.

| Issue | Reproduction at audited commit | Remediation and evidence |
|---|---|---|
| [#2](https://github.com/mefferso/black_ice/issues/2) | Aggregate AWC response hit 400 rows; the simultaneous KBTR/KHUM/KMCB queries returned 24/13/24 versus 16/6/17 in the original combined response. | Requests use groups of four; full responses split into smaller groups with a bounded request tree. A capped singleton and failed requests are reported. Duplicate station/epoch reports prefer corrections. Per-station and per-point hourly coverage and freshest usable times are explicit. A repeated live cross-check recovered 582 distinct reports versus 400 combined; the three named stations matched their simultaneous single-station results (24/13/24). |
| [#3](https://github.com/mefferso/black_ice/issues/3) | Synthetic COR-like observation retained impossible 0 °C air/6 °C dew point despite `11/03` and `T01060028`; unusable nearest report could mask an alternative. | Reject contradictions, prefer coherent precision remarks, allow only bounded regional fallback, retain QC notes, age, distance and station switching. Tests cover the correction and a nearby station with missing wind. |
| [#4](https://github.com/mefferso/black_ice/issues/4) | `FZRA SN`, `FZRA PL`, and `FZFG -SN` were all active; `UP` and combined snow/rain tokens could be dry. | Tokenize weather groups and separate fog from precipitation mass. Treat unknown/mixed/trace amounts explicitly. The Baton Rouge and downtown New Orleans replay results below demonstrate the change with observed weather. |
| [#5](https://github.com/mefferso/black_ice/issues/5) | `[0, null, 80, null, 60, 0]` exposed two false exact onsets; the state after 13–14Z appeared as the 13Z state. | Show the forcing interval and end-of-hour state, bracket crossings when supported, and censor onset or ending across gaps. Test repeated CST/CDT hour and check timing presentation at desktop and mobile widths. |
| [#6](https://github.com/mefferso/black_ice/issues/6) | In the audit's synthetic accretion/thaw case the 5 mm store cap removed mass. | Store all glaze mass while capping only the index. The regression retains over 7 mm after accretion and over 1 mm after five warm hours. Rain, runoff and snowmelt fixtures close the numerical mass and energy budgets. |
| [#7](https://github.com/mefferso/black_ice/issues/7) | Two identical half-hour totals yielded a fictitious complete hour and doubled QPF; a grid dated 59 minutes ahead was accepted. | Deduplicate exact intervals and require full, non-overlapping coverage. Preserve source bounds and accumulated fractions. Reject issuances more than five minutes ahead, a bounded tolerance for clock skew, and retain the existing 12-hour maximum age. |
| [#8](https://github.com/mefferso/black_ice/issues/8) | A publication with only one scored surface-hour passed the original regional gate without a readiness notice. | Show regional abstention in all-Unknown and one-scored fixtures; distinguish degraded coastal/antecedent coverage from total NDFD outage. An outage retains the prior publication. Unknown precipitation, physical limits and thermal spin-up remain separate diagnostic causes. |
| [#9](https://github.com/mefferso/black_ice/issues/9) | Baton Rouge at 12–13Z Jan 21 had Low bridge glaze (8) and 4.112 mm SWE during the documented regional snow impacts. | Preserve index 8 and add a distinct snow marker, summary and selected-location status, including on mobile. Snow hazard is explicitly unassessed. [DOTD closure notice](https://wwwapps.dotd.la.gov/administration/announcements/announcement.aspx?key=37526) |

## January 20–24, 2025 retrospective

Reconstruction spans 120 UTC hours, from January 20 00Z to January 25 00Z. It uses archived IEM METAR and final MRMS Pass2. Both versions ingest the same archived reports and QPE through their respective parsing, phase and model logic. The original Apps Script calculation is executed unchanged in a JS harness. Observed METAR weather is mapped to its weather-summary wet flag and PoP is unavailable for this observation-forced comparison. Its legacy numeric output keeps its original scale and terminal behavior, including zero on missing temperature. For Dom's simple wet/freezing reference, the available audit describes a comparator without an exact implementation. The reconstruction uses coincident positive observed QPE as a wetness proxy with air ≤0 °C. Missing air, amount or unresolved phase yields Unknown. It is intentionally a binary reference and does not model bridges, residual wetness, phase change or drying.

| Point | Usable thermal hours | Legacy score ≥35 | Wet/freezing true / unknown | Audited v4 bridge / road ≥35 | Corrected bridge / road ≥35 | Corrected bridge / road unknown |
|---|---:|---:|---:|---:|---:|---:|
| Gulfport | 120 | 29 | 10 / 3 | 62 / 66 | 37 / 35 | 59 / 69 |
| Pascagoula | 120 | 14 | 3 / 15 | 19 / 19 | 19 / 19 | 90 / 51 |
| Baton Rouge | 120 | 20 | 10 / 1 | 51 / 66 | 32 / 36 | 43 / 40 |
| Hammond | 120 | 36 | 8 / 1 | 26 / 34 | 26 / 34 | 48 / 53 |
| Downtown New Orleans | 98 | 14 | 4 / 38 | 27 / 29 | 0 / 28 | 84 / 84 |

Counts summarize output differences at a common numeric cutoff and cannot establish equivalent severity or forecast skill. Downtown New Orleans is the legacy `KMSY` town point, forced by KNEW in this reconstruction. Pascagoula is the `MS_JACK` point with KPQL observations. All are point proxies for the broader road network.

- **Baton Rouge** — At 15–16Z and 16–17Z January 21, 6.0 mm total QPE accompanied `+SN FZFG`. The audited bridge classified both hours as active accumulation and reached 4.527 mm glaze by 17Z. The corrected bridge had 0.024 mm glaze and 12.768 mm modeled SWE at 17Z. At 12–13Z the exact Low 8 and snow case remains intact, with a separate snow warning in the interface.
- **Downtown New Orleans** — At 14–15Z, `SN FZFG` with 1.7 mm QPE is allocated to snow. By the end of 18–19Z, following freezing fog without resolved precipitation phase, the corrected bridge had 0.080 mm glaze and the 3.6 mm QPE for that hour remained unallocated. The audited bridge reached 5.0 mm glaze. Neither measured roadway SWE nor glaze is available to validate either amount.
- **Pascagoula** — At 19–20Z January 23, both corrected surfaces remained Unknown. The legacy and wet/freezing comparators indicated no signal, while Storm Events documents a crash attributed to an ice patch in southern Jackson County at 19:08Z. The case remains a missed elevated signal. The point, airport, crash and potential road treatment differ in space and exposure. [NCEI Event 1242817](https://www.ncdc.noaa.gov/stormevents/eventdetails.jsp?id=1242817)

The complete suite includes cold-dry, radiational cooling, freezing rain and fog, post-rain freezing, snowmelt and refreezing, plus the audit's data and display fixtures. Run `python -m tools.replay_january` with the repository dependencies and Node.js. The tool materializes the audited code from Git and writes provenance and all comparisons to `runtime/replay/results.json`. This is observation-forced verification of behavior with final data. Forecast skill, lead-time errors and impact calibration require multi-event evaluation against pavement measurements and archived forecasts as issued. No coefficients were fitted to this storm.

## Issue #10 and matched 96-hour replay

Dom's conditional verification recorded no positive-QPE hours with two known precipitation phases in the five-site audit. Several hours had earlier snow and a later report without a resolvable phase. The earlier snow report alone was insufficient to allocate those totals. The defect was reproduced with a synthetic 3 mm total and two KBTR reports, at 09:15Z and 09:53Z. In the prior version, the last report controlled the entire total, which produced 2.965 mm of glaze if freezing rain came last and 0.011 mm if snow came last. [Issue #10](https://github.com/mefferso/black_ice/issues/10)

The fix considers reports from the selected station within the MRMS accumulation window, including SPECI, and retains the measured hourly amount as unresolved when the known phases compete. The report nearest the end still supplies the thermal estimate. The actual phase report times and source window are available in the forecast provenance. Hail, ice crystals, freezing spray, and unrecognized NDFD types now prevent assignment to a supported precipitation phase. Fog, haze, and other observations without falling precipitation can coexist with a resolved phase, and freezing fog remains independent of precipitation mass.

The local matched rerun used Jan 20 00Z to Jan 24 00Z and reproduced the audit's qualitative result. Final bridge and road model outputs were unchanged from the pre-fix build for all 480 site-hours. The quantitative figures below are from the local rerun.

| Point | Usable thermal hours | Legacy score ≥35 | Wet/freezing true / unknown | Audited v4 bridge / road ≥35 | Final bridge / road ≥35 | Final bridge / road unknown |
|---|---:|---:|---:|---:|---:|---:|
| Gulfport | 96 | 25 | 10 / 3 | 49 / 51 | 22 / 20 | 50 / 61 |
| Pascagoula | 96 | 14 | 3 / 15 | 16 / 19 | 16 / 19 | 76 / 36 |
| Baton Rouge | 96 | 20 | 10 / 1 | 50 / 51 | 20 / 21 | 34 / 31 |
| Hammond | 96 | 31 | 8 / 1 | 23 / 20 | 23 / 20 | 35 / 43 |
| Downtown New Orleans | 74 | 14 | 4 / 38 | 27 / 29 | 0 / 28 | 63 / 63 |

The first table includes 24 extra hours, through Jan 25 00Z. Compare counts only over matched windows and the same treatment of missing data. The local binary comparator requires positive same-hour QPE, a resolved precipitation phase and air ≤0 °C. Legacy scores come from its observed-weather flag with PoP unavailable. Neither scores past ice like the surface model, so their totals measure different forecast behaviors. [Reproduction tool](../tools/replay_january.py)
