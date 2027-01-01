# Black Ice — current handoff
Updated 2026-12-31 CST, organizational setup.

Repo: https://github.com/mefferso/black_ice — experimental 30-point 72h NWS LIX bridge/road icing model, Python backend (NDFD, MRMS, AWC METAR), vanilla JS/Leaflet GitHub Pages, hourly Actions and as-issued archive. Production: https://mefferso.github.io/black_ice/.

**First action in fresh session:** Inspect current main, branches, open PRs/issues, workflow logs and roadmap before changing code. This snapshot can become stale.

## Completed / verified
- v4 QA issues #2–#10 closed historically; docs/qa-remediation.md records previous work. #12 precipitation-only scope, #13 UI updates merged at `112a8eb3feafef8d6364cd284b56379707ef13ae` (verified merge, not a new browser test).
- Retrospective at 0d79017: 37 Python + 13 JS tests independently passed, additional controlled reproductions, recent workflow coverage 4162/4320; no local pavement skill validation. See retrospective-audit.md.
- Organizational work: 20 individual issues #14–#33, phase tracker issues #34–#38, canonical ROADMAP.md, developer rules, decision log, validation protocol and this handoff. No production code changed or forecast deploy requested as part of organization.

## Next eligible work
Phase 1 is owner-authorized. #14 implements forecast freshness selection and a separately scheduled [publication watchdog](publication-watchdog.md), pending independent review. Continue #15–#19 in roadmap order. The Phase 1 gate remains open.

## Critical constraints / pitfalls
Precipitation-only including no positive vapor contribution via later refreeze; use SI internally, inches/Fahrenheit on UI, UTC computation, Central display; separate roads/bridges, unknown vs zero, no calibrated severity or traction claim; preserve legacy, checkpoint observation-only, mass/energy closure, full QPE provenance and as-issued archives. No shortcut around verified data sourcing or actual operational freshness. Phase 0 already merged; don't recreate it. No local RWIS coverage or skill claimed. The audit did not independently rerun NOAA live forcing/new replay. Read AGENTS.md, ROADMAP.md, method, decisions and validation protocol.

## Open and uncertain
Phase 1 has a combined draft candidate pending targeted independent re-review. Phases 2–5 are deferred. Future validation access and ability to calibrate locally uncertain; schedule reliability needs monitoring. GitHub is master record; optional Drive only if necessary for shareable datasets or private materials. Do not assume access/rights.

Issue #16 preserves unresolved METAR phase evidence across the hourly accumulation window. Controlled observations cover both report orders for PL, UP and PWINO. Independent QA is pending.

Issue #17 separates zero-QPF phase uncertainty from missing amounts. Controlled comparisons cover known zero with missing phase and contradictory freezing precipitation. Independent review of false-clear risk and coverage is pending.

Issue #18 checks checkpoint compatibility and MRMS cache integrity and displays actual antecedent precipitation sources. Independent QA is pending.

Issue #19 adds stricter schema-2 publication validation, structured health events, and Chromium smoke coverage in CI. The Phase 1 implementation PRs are #40–#45. Dom's independent review and post-authorization operational verification remain open.
## Phase 1 thermal work
Issue #15 covers isolated thermal interpolation and censoring after an unresolved gap. Controlled warm, cold and mixed gap cases exercise the difference between complete forcing and censored results. Independent QA and representative coverage checks are pending.
Phases 2–5 are deferred.

## Initial combined candidate at 3404688
Review the phase-1-review branch and focused PRs #40–#45. The combined branch includes integration checks for earlier trace reports, zero-QPF completeness, preliminary-to-final MRMS replacement and archive failure.

- Python 3.12 unittest discovery passed 46 tests. Node regression suite passed 16 tests, and app syntax validation passed.
- Chromium smoke passed at 1440×900 and 390×844 using controlled data and simulated outages.
- A checkpoint-free replay of the issued 2026-12-31 22:44:02 UTC forecast used the same 30 locations and already-processed forcing for baseline ed0b837 and the candidate. Both retained degraded readiness and 30 locations with thermal coverage. Scored surface-hours changed from 4,162 to 4,166 out of 4,320. This isolates the model and publication path, and neither verifies newly acquired source data nor validates physical skill.
- Review watchdog trigger/backoff, coverage effects of long thermal gaps, trace and phase ambiguity, cache transitions, and archive safety. Live recovery and ongoing cadence remain release checks. No Phase 2 validation was undertaken.

## Phase 1 remediation for Dom
Use the head of [draft PR #46](https://github.com/mefferso/black_ice/pull/46). Dom failed the release gate at 3404688. Codex executed the source-verified Python counterexamples and reproduced the browser refresh and automatic-hour defects on that revision. See [Phase 1 QA remediation](phase-1-qa-remediation.md) for the fixes and test evidence. Independent re-review and live operational verification remain pending.

### Round 2 targeted re-review

Dom verified all six original fixes at d17fdb5. He identified further acceptance failures in #49, #47 and #50. Their reproductions, targeted corrections and comparable archived-cycle results are in [the remediation record](phase-1-qa-remediation.md#second-remediation-after-independent-review-at-d17fdb5). Review the head of draft PR #46. The experimental release gate remains open until Dom’s targeted verdict and owner authorization.
