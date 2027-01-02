# Black Ice — current handoff
Updated 2027-01-01 UTC for the owner-authorized UI-only Phase 4 #27 work.

Repo: https://github.com/mefferso/black_ice — experimental 30-point 72h NWS LIX bridge/road icing model, Python backend (NDFD, MRMS, AWC METAR), vanilla JS/Leaflet GitHub Pages, hourly Actions and as-issued archive. Production: https://mefferso.github.io/black_ice/.

**First action in fresh session:** Inspect current main, branches, open PRs/issues, workflow logs and roadmap before changing code. This snapshot can become stale.

## Completed / verified
- v4 QA issues #2–#10 closed historically; docs/qa-remediation.md records previous work. #12 precipitation-only scope, #13 UI updates merged at `112a8eb3feafef8d6364cd284b56379707ef13ae` (verified merge, not a new browser test).
- Retrospective at 0d79017: 37 Python + 13 JS tests independently passed, additional controlled reproductions, recent workflow coverage 4162/4320; no local pavement skill validation. See retrospective-audit.md.
- Organizational work: 20 individual issues #14–#33, phase tracker issues #34–#38, canonical ROADMAP.md, developer rules, decision log, validation protocol and this handoff. No production code changed or forecast deploy requested as part of organization.

## Next eligible work
Complete Dom's independent review of the focused #27 regional forecast-period map PR. The owner authorized UI-only Phase 4 #27 while Phase 2 observation acquisition is paused. Do not merge or deploy without separate authorization; do not begin #28–#30. Keep #20 and #21 open and #22 blocked. Phase 1 cadence monitoring continues separately under #14/#34 and the [operational record](phase-1-experimental-release.md).

## Critical constraints / pitfalls
Precipitation-only including no positive vapor contribution via later refreeze; use SI internally, inches/Fahrenheit on UI, UTC computation, Central display; separate roads/bridges, unknown vs zero, no calibrated severity or traction claim; preserve legacy, checkpoint observation-only, mass/energy closure, full QPE provenance and as-issued archives. No shortcut around verified data sourcing or actual operational freshness. Phase 0 already merged; don't recreate it. No local RWIS coverage or skill claimed. The audit did not independently rerun NOAA live forcing/new replay. Read AGENTS.md, ROADMAP.md, method, decisions and validation protocol.

## Open and uncertain
Live stale recovery, scheduled cadence and pavement skill remain unverified. Phase 2 research is authorized; Phase 3 and later remain deferred.

## Initial combined candidate at 3404688
Review the phase-1-review branch and focused PRs #40–#45. The combined branch includes integration checks for earlier trace reports, zero-QPF completeness, preliminary-to-final MRMS replacement and archive failure.

- Python 3.12 unittest discovery passed 46 tests. Node regression suite passed 16 tests, and app syntax validation passed.
- Chromium smoke passed at 1440×900 and 390×844 using controlled data and simulated outages.
- A checkpoint-free replay of the issued 2026-12-31 22:44:02 UTC forecast used the same 30 locations and already-processed forcing for baseline ed0b837 and the candidate. Both retained degraded readiness and 30 locations with thermal coverage. Scored surface-hours changed from 4,162 to 4,166 out of 4,320. This isolates the model and publication path, and neither verifies newly acquired source data nor validates physical skill.
- Review watchdog trigger/backoff, coverage effects of long thermal gaps, trace and phase ambiguity, cache transitions, and archive safety. Live recovery and ongoing cadence remain release checks. No Phase 2 validation was undertaken.

## Phase 1 remediation history
See the review record in [PR #46](https://github.com/mefferso/black_ice/pull/46). Dom failed the release gate at 3404688. Codex executed the source-verified Python counterexamples and reproduced the browser refresh and automatic-hour defects on that revision. See [Phase 1 QA remediation](phase-1-qa-remediation.md) for the fixes and test evidence. Dom subsequently accepted the final candidate before deployment.

### Round 2 targeted re-review

Dom verified all six original fixes at d17fdb5. He identified further acceptance failures in #49, #47 and #50. Their reproductions, targeted corrections and comparable archived-cycle results are in [the remediation record](phase-1-qa-remediation.md#second-remediation-after-independent-review-at-d17fdb5). Dom subsequently accepted the targeted fixes at 46757b6, and the owner authorized experimental deployment.

## Phase 1 experimental release

Dom's final code acceptance and owner-authorized deployment are complete. The [operational record](phase-1-experimental-release.md) lists the exact forecast and archive hashes, live coverage, production checks and the cadence report schedule. Continue monitoring under tracker #34 and issue #14. A fresh watchdog check passed without dispatch; future scheduled delivery, live recovery and forecast skill remain unverified. At the time of this Phase 1 release record, Phase 2 remained deferred; the owner subsequently authorized Phase 2 research.

## Phase 2.1 source investigation

The owner authorized Phase 2 research under tracker #35. Issue #20 is in progress. The current source-access recheck and its blockers are recorded in [pavement observation feasibility](pavement-observations.md#phase-21-access-check). Dom independently retrieved the Iowa and MADIS samples and current Iowa sensor metadata. Gulf Coast observations and historical mounting continuity remain outstanding. Phase 1 cadence monitoring continues separately. Phase 3 remains deferred.

## Phase 2.2 protocol and pilot

Issue #20 remains open for Gulf Coast coverage and historical sensor mounting. Dom independently verified the Iowa sample and MADIS archive; the full evidence and original URLs are in the observation feasibility record. Issue #21's event/site partition, provenance/deduplication, truth, treatment, QC, metrics and issuance protocol was accepted by Dom at `b0a6e3e`. The one-row MADIS pilot and its archive hash remain in `research/phase2`. The earlier Iowa endpoint timeout/503 was superseded by successful retrieval of the exact hash-verified sample. Protocol acceptance does not establish truth or forecast skill. #22 and Phase 3 remain deferred.

## Dataset feasibility follow-up
The accepted b0a6e3e protocol is preserved. Registry v2 froze at `93cb085` before new RWIS event-window retrieval, using NOAA NCEI event episodes and local Ames ASOS weather to nominate three separate Iowa event clusters plus one cold/dry weather regime. Three sites have small direct pavement-temperature extracts. This advances the dataset beyond the earlier unverified NWS event URL, which remains rejected; the prior URL was never used as event evidence.

The cohort has 1,452 RWIS rows and 3,154 raw nonmissing sensor-temperature reports across the three event windows, plus the already exposed Jan 2025 pilot. `research/phase2/cohort/retrieval-summary.json` pins source URLs and hashes, observed gaps, and missing counts; raw data remains local under unresolved bulk redistribution terms. Historical mounting, nominal cadence, per-value QC and treatment remain unresolved, so zero channels qualify for formal temperature matching and zero qualify for binary icing truth. No model forecast was paired or scored, and no holdout was accessed. This is a descriptive temperature-data feasibility result, not forecast validation. #20 and #21 remain open; #22 remains blocked. PR #55 is stacked on #54, which already contains #53.

### Targeted dataset QA and receipt reconciliation

Dom gave a conditional pass at `85ca485` for development-only inventory. He reproduced the counts but reported a second January 2024 raw hash. Codex freshly recovered all four original pinned exports, reproduced the committed summary byte-for-byte, and preserved Dom's distinct hash as a separate receipt; his exact alternate bytes are unavailable in this session. A third observed January response was independently shown to differ only in row ordering (10 positions, no changed CSV field values; identical byte-line multiset). The strict original hash gate is unchanged. See [receipt reconciliation](../research/phase2/cohort/README.md#source-receipt-reconciliation-after-doms-targeted-review) and the [machine-readable comparison](../research/phase2/cohort/jan2024-export-variants.json). The five new site-event pairs plus one exposed cold/dry pair total six. The underlying protocol, registry and eligibility judgment remain unchanged.

[Final independent PASS for b397249](https://github.com/mefferso/black_ice/pull/55#issuecomment-8274908867): Dom recovered his exact alternate and independently calculated sorted header/record-line SHA-256 `0f6052d85134dbef97d9facf2e23a2074c9cd007100a5880d93a44fd91f8cc53`, matching both prior variants. He independently passed 70 Python and 16 Node tests, syntax and diff checks. The strict original hash remains pinned; no code, registry, eligibility or protocol change. Owner authorized ancestry-preserving consolidation of #54 (includes #53) then #55; check live PR/merge status rather than relying on this snapshot.

Next: prioritize the LADOTD I-10/US 51/I-55 pilot documented in the July 2024 Northshore ITS architecture, then MDOT and Iowa metadata as needed. First ask for inventory, historical as-built configuration, road/deck mounts, sensor types, cadence, QC/condition semantics, station history, retention/export access, treatment records and permitted reuse; determine if pavement observations exist for Jan 2025 without acquiring new outcome values before registry/dependency review. See [local leads](pavement-observations.md#regional-data-leads-after-independent-review). Owner-reviewed inquiry only; no agency outreach authorized by the merge instruction. #20/#21 remain open, #22 blocked; no holdout retrieval, benchmarking, tuning or production forecast changes.

## Phase 4 #27 — regional forecast-period map
Owner-authorized UI-only work adds 24-, 48- and 72-hour regional views using existing published hourly data. The selected period starts at the current valid forecast interval and has an explicit Central Time start/end. A period is incomplete when its full requested horizon is not available; no expired interval is reused as future guidance. Markers distinguish positive modeled signals, fully known periods without a signal, unknown conditions and incomplete coverage. Road and bridge remain independently selectable. Details report earliest onset, multiple episodes, persistence/end censoring, minimum estimated pavement temperature and snow hazards as unassessed. The mass index is not represented as probability, severity or traction. Hourly navigation, current-hour map, manual time selection, map view/position and existing schema remain unchanged.

Focused tests cover positive, dry, missing and mixed coverage, multiple episodes, stale/expired horizons, censored endings and DST boundaries. Chromium checks cover desktop (1440×900) and mobile (390×844), map position preservation and independent surfaces. Python, Node and existing browser regression suites passed locally. The code remains in a review branch; no merge or deployment is authorized. #28–#30 are not started.

### #56 targeted review remediation — 2027-01-02 UTC

Dom failed the initial draft at `660478d` on #57 and #58. Both defects were reproduced by new failing Node tests before editing. The period summary now retains the exact positive boundary endpoint as carry-in, separately from in-period sample counts; a following zero brackets ending, an unknown censors ending, and an earlier completed episode stays excluded. Unknown boundary state is reported separately. Hourly and period timing, markers and mechanism labels now derive from the same precipitation-only display classification, including unknown censoring around disallowed vapor/frost values. Snow-only concerns are clickable, positive counts are labeled samples, and period browser regressions are included in the normal browser job. No backend, schema, model coefficients or publication schedule changed.

Local Python and Node suites and syntax/diff checks passed; the Chromium binary was absent locally and its download was blocked, so the expanded browser tests require the PR CI and independent reproduction. No merge or deploy authorized. Keep #27/#57/#58 open pending Dom's exact-commit review; #20/#21 open and #22 blocked.
