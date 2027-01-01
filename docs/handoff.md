# Black Ice — current handoff
Updated 2027-01-01 UTC after the Phase 1 experimental release.

Repo: https://github.com/mefferso/black_ice — experimental 30-point 72h NWS LIX bridge/road icing model, Python backend (NDFD, MRMS, AWC METAR), vanilla JS/Leaflet GitHub Pages, hourly Actions and as-issued archive. Production: https://mefferso.github.io/black_ice/.

**First action in fresh session:** Inspect current main, branches, open PRs/issues, workflow logs and roadmap before changing code. This snapshot can become stale.

## Completed / verified
- v4 QA issues #2–#10 closed historically; docs/qa-remediation.md records previous work. #12 precipitation-only scope, #13 UI updates merged at `112a8eb3feafef8d6364cd284b56379707ef13ae` (verified merge, not a new browser test).
- Retrospective at 0d79017: 37 Python + 13 JS tests independently passed, additional controlled reproductions, recent workflow coverage 4162/4320; no local pavement skill validation. See retrospective-audit.md.
- Organizational work: 20 individual issues #14–#33, phase tracker issues #34–#38, canonical ROADMAP.md, developer rules, decision log, validation protocol and this handoff. No production code changed or forecast deploy requested as part of organization.

## Next eligible work
Monitor the Phase 1 experimental release using the [operational record](phase-1-experimental-release.md). The separate [publication watchdog](publication-watchdog.md) and cadence reports support the open operational checks.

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

Issue #20 remains open for Gulf Coast coverage and historical sensor mounting. Dom independently verified the Iowa sample and MADIS archive; the full evidence and original URLs are in the observation feasibility record. Issue #21 proposes event/site separation, provenance and deduplication, treatment and QC handling, metrics and issuance constraints in the validation protocol. A reproducible one-row MADIS pilot and its archive hash are in research/phase2. The Iowa endpoint returned 503 during this session; Dom's verified six-hour sample is retained as evidence. This is a proposed protocol awaiting independent review, not a frozen holdout or a skill assessment. #22 and Phase 3 remain deferred.

## Dataset feasibility follow-up
The accepted b0a6e3e protocol is preserved. research/phase2/cohort records a pre-retrieval development registry and a reproduced Iowa export matching Dom's hash. Historical mounting/cadence/QC and independent event evidence are insufficient to populate an eligible multi-event cohort. The proposed NWS event URL returned 404 and no new event pavement outcomes were retrieved. This is a documented feasibility stop. #20 and #21 stay open; holdout retrieval and #22 remain blocked. The new draft is stacked on #54, which already contains #53.
