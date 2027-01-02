# Scientific and project decisions

Living record. Amend with date, rationale, code/PR, evidence and owner approval when a decision changes; do not silently overwrite historical decisions.

| ID | Decision | Rationale / status |
| --- | --- | --- |
| D01 | Precipitation-derived icing only; frost/dew/freezing-fog vapor gains excluded, including indirect liquid-to-ice contributions. | Owner explicitly requested exclusion; #12 and current scope. Keep evaporation/sublimation losses from stored precipitation. No implication that frost cannot be slippery. |
| D02 | NDFD primary forecast backbone; MRMS antecedent QPE, METAR thermodynamics and phase proxies. | Existing architecture; preserve forecaster influence. Alternate forcing needs matched research validation before promotion. |
| D03 | Separate representative road and bridge physics with heat/water budget and 5-min substeps; no unsupported bridge-specific coefficients. | Current method; parameters provisional. |
| D04 | Water reservoirs persist across cycles; forecasts never feed observation state. Missing forcing must remain explicit and unresolved precip not fabricated. | #2–#10 QA and v4 method; new missing-state gap defect P1-02 and residual phase defect P1-03. |
| D05 | Internally SI/UTC; US customary display incl °F/inches; valid end-of-hour labels Central Time. | #5 semantics, #13 UI. Do not change numerical units merely to change display. |
| D06 | Mechanism map rather than calibrated risk percentage; 0–100 mass index diagnostic only; snow unassessed marker separate. | #9, #11–#12; neither modeled ice mass nor index represents measured traction or risk probability. |
| D07 | Publish a single validated dataset atomically and archive exact as-issued bytes with manifest; retain last valid publication on failures; expose coverage and staleness succinctly. | Existing pipeline; #8 and #13. Improvement P1-01/P1-06. |
| D08 | Holdout and development datasets separate; no fitting to Jan 2025 Jackson County report alone or claims that controlled tests establish skill. | Historical replay misses the reported patch; physical ground truth lacking. |
| D09 | Keep lightweight Python + vanilla JS/Leaflet, GitHub Pages, no unnecessary frameworks/databases. | Audit found good foundation; extend only where warranted by reliability/evidence. |
| D10 | Phased development with independent Dom review, owner phase gates, and tracked findings. | 2026-12-31 organizational decision; 20 issue IDs / five phase trackers. GitHub authoritative; Drive optional for shared raw data or non-public materials, subject to access/rights. |
| D11 | Treat pavement sensor/field data as direct truth only with sensor type/metadata/QC and suitable treatment context; land/soil/skin temperature proxies not direct road observations. | P2 and prior data-source feasibility work. |
| D12 | Prioritize reliability, validated surface temperature, and onset/dissipation skill ahead of more physics or visual complexity. | Retrospective recommendation. |
| D13 | Six-hour publication target, >7h stale warning, ≥8h recovery, existing 45min cooldown and hourly watchdog check. | Owner Jan. 2 directive; no hourly forecast publication requirement. #59/#60 paused; no external cloud infrastructure. Hourly valid-time/model axis and archive unchanged. Merged and verified in #62; sustained reliability not yet established. |
| D14 | Jan. 2 fresh review: separate thermal estimates from unresolved icing state; prioritize concise period/timing and location displays. | Owner-authorized UI enhancement and research-only forcing/transportation feasibility. No new production forecast physics, sites or calibrated risk claims without matched validation. |

Open research decisions (not approved production changes): watchdog implementation/provider, gap-duration thresholds, zero-QPF evidence rules, temporal allocation method, radiation model selection, initialization length, new surface classes, new forecast points, and any calibrated risk/ensemble output.

- Phase 1 review candidate keeps schema 2 and stamps checkpoint compatibility with geometry and source preprocessing. Recovery after unresolved thermal gaps is censored until the existing thermal spin-up and warm-dry reset requirements are both met. This is an evidence policy pending independent QA. The watchdog uses the existing GitHub platform, with independent scheduler tradeoffs documented in [publication-watchdog.md](publication-watchdog.md).
