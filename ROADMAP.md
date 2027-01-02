# Black Ice — development roadmap

**Status as of 2027-01-02 UTC:** Phase 0 merged; Phase 1 experimental release deployed; operational monitoring continues. This is the canonical priority and dependency index, not an instruction to implement everything at once. [Open issues](https://github.com/mefferso/black_ice/issues) record live status; inspect them before assigning work. Update this document when scope or phase decisions change, and update [handoff](docs/handoff.md) at every meaningful transition.

**Objective:** Improve reliable, scientifically defensible, operationally useful timing guidance for precipitation-derived bridge/road icing across WFO LIX. The product is experimental, not a calibrated probability, traction or safety forecast.

## Phase 0 — UI refinements (completed)
- [x] [PR #13](https://github.com/mefferso/black_ice/pull/13), merged at `112a8eb`: compact title, taller map, inch-based display, trace formatting, freshness next to valid time.
- Existing v4 work and QA are in [method](docs/method.md), [QA remediation](docs/qa-remediation.md), [validation](docs/validation.md). Prior closed issues #2–#10 remain historical; new residual phase bug is separately tracked.

## Phases and work items

### Phase 1 — Operational and scientific integrity · [tracker #34](https://github.com/mefferso/black_ice/issues/34)
**Experimental release deployed.** Dom accepted the final candidate and the owner authorized deployment. The [operational release record](docs/phase-1-experimental-release.md) covers live Pages verification, archive integrity and the read-only cadence report. Tracker #34 and issue #14 remain open for six-hour cadence and live recovery evidence. Owner changed the target Jan. 2 from hourly publication to every six hours; external scheduler/shadow #59 and draft PR #60 are paused (do not merge or close #60). Target 00:23/06:23/12:23/18:23 UTC, >7h stale warning, ≥8h recovery under existing guards, merged in [PR #62](https://github.com/mefferso/black_ice/pull/62) at e13e755 and verified live on Jan. 2. Sustained reliability remains unverified.

| ID | Issue | Work item |
| --- | --- | --- |
| P1-01 | [#14](https://github.com/mefferso/black_ice/issues/14) | Six-hour publication, watchdog and stale-cycle handling |
| P1-02 | [#15](https://github.com/mefferso/black_ice/issues/15) | Reconstruct or censor state across missing thermal forcing |
| P1-03 | [#16](https://github.com/mefferso/black_ice/issues/16) | Honor unresolved hydrometeors throughout hourly METAR QPE window |
| P1-04 | [#17](https://github.com/mefferso/black_ice/issues/17) | Distinguish zero-QPF ambiguity from genuinely missing moisture evidence |
| P1-05 | [#18](https://github.com/mefferso/black_ice/issues/18) | Harden checkpoint, MRMS cache and source fallback integrity |
| P1-06 | [#19](https://github.com/mefferso/black_ice/issues/19) | Strengthen publication schema, CI and monitoring |

Pre-release acceptance and initial production verification are complete. Subsequent successful publication intervals and live recovery remain under observation.

### Phase 2 — Independent scientific validation · [tracker #35](https://github.com/mefferso/black_ice/issues/35)
**Owner authorized Phase 2 research.** The #21 protocol was independently accepted at `b0a6e3e`; Dom independently accepted the development-only cohort at `b397249` in #55; it freezes weather-nominated development partitions and documents a small Iowa temperature cohort. The owner authorized consolidating #54 (including #53) and #55. Prioritize metadata and archive availability inquiries for the documented LADOTD pilot before further sampling. Issue #20 remains open for Gulf Coast observations, historical mounting/cadence, QC, treatment and permissions. The current samples are descriptive only, with no scored model comparisons or verified binary icing truth. Phase 1 operational monitoring continues separately. #22 remains blocked pending eligible observations, review and owner direction.

| ID | Issue | Work item |
| --- | --- | --- |
| P2-01 | [#20](https://github.com/mefferso/black_ice/issues/20) | Acquire verified roadway and bridge RWIS observations |
| P2-02 | [#21](https://github.com/mefferso/black_ice/issues/21) | Build multi-event validation protocol and reproducible datasets |
| P2-03 | [#22](https://github.com/mefferso/black_ice/issues/22) | Benchmark simple baselines and established road models |

Gate: Verified observation access (or explicit local limitations), preregistered protocol, baseline and independent holdout results or documented feasibility stop; no unsupported validation claims.

### Phase 3 — Enhanced meteorological forcing · [tracker #36](https://github.com/mefferso/black_ice/issues/36)
**Owner authorized focused research-only feasibility work on Jan. 2; production promotion remains blocked by the Phase 2 validation gate.** Preserve the NDFD backbone and existing production model; document source clocks, bounded diagnostics and synthetic sensitivities without interpreting them as skill.

| ID | Issue | Work item |
| --- | --- | --- |
| P3-01 | [#23](https://github.com/mefferso/black_ice/issues/23) | Evaluate HRRR radiative fluxes as parallel forcing |
| P3-02 | [#24](https://github.com/mefferso/black_ice/issues/24) | Evaluate higher-resolution precipitation timing and phase |
| P3-03 | [#25](https://github.com/mefferso/black_ice/issues/25) | Extend continuous observation history and initialize substrate realistically |
| P3-04 | [#26](https://github.com/mefferso/black_ice/issues/26) | Assess spatial forcing and representative surface classes |

Gate: Compare changes individually against frozen baseline and held-out observations, establish availability, preserve fallback, promote only improvements.

### Phase 4 — Operational forecast interface · [tracker #37](https://github.com/mefferso/black_ice/issues/37)
**#27 is deployed in [PR #62](https://github.com/mefferso/black_ice/pull/62) (e13e755).** #57 and #58 passed targeted independent acceptance and production verification. The owner subsequently authorized the Jan. 2 fresh-review improvements and publication: #28/#29 operational display changes and #30 inventory-only transportation research. #20 and #21 remain open; #22 and production forcing changes remain blocked. UI work does not change model physics, forcing, forecast locations or published schema. New sites require representativeness and sensor evidence.

| ID | Issue | Work item |
| --- | --- | --- |
| P4-01 | [#27](https://github.com/mefferso/black_ice/issues/27) | Add regional forecast-period map modes and actionable time navigation |
| P4-02 | [#28](https://github.com/mefferso/black_ice/issues/28) | Add regional bridge/road icing timeline |
| P4-03 | [#29](https://github.com/mefferso/black_ice/issues/29) | Improve location charts, details and plain-language mechanism labels |
| P4-04 | [#30](https://github.com/mefferso/black_ice/issues/30) | Evaluate transportation-specific forecast points |

Gate: Demonstrate useful timing/overview with representative data, unknowns and provenance preserved, desktop/mobile accessibility and independent QA.

### Phase 5 — Advanced scientific capabilities · [tracker #38](https://github.com/mefferso/black_ice/issues/38)
**Deferred pending previous gate and owner direction.**

| ID | Issue | Work item |
| --- | --- | --- |
| P5-01 | [#31](https://github.com/mefferso/black_ice/issues/31) | Quantify meteorological and surface uncertainty with sensitivity/ensemble guidance |
| P5-02 | [#32](https://github.com/mefferso/black_ice/issues/32) | Research post-snow refreezing and localized runoff |
| P5-03 | [#33](https://github.com/mefferso/black_ice/issues/33) | Evaluate direct pavement observation assimilation and calibrated icing outcomes |

Gate: Research feasibility and controlled comparison, no new probability/severity claims without calibration; review dissemination scope and independent skill.

## Execution and ordering
- Prioritize P1-01, P1-02, P1-03; then P1-04 through P1-06. Small independent PRs are acceptable. Review current GitHub state before work; do not duplicate active efforts.
- P2-01 can begin feasibility/inventory in parallel with Phase 1 only with owner authorization; a data access request must not block Phase 1 bug fixes. P2-02 defines datasets/protocol; P2-03 benchmarks after protocol and usable observations.
- Phase 3 research relies on the frozen Phase 2 baseline, and each challenger must separately justify promotion. P3-04 and P2-01 inform P4-04.
- UI design can be discussed early, but changes to the production UI beyond Phase 0 are Phase 4 unless owner explicitly reorders. Phase 5 follows deterministic validation; research may end in a documented rejection.
- Established constraints: [AGENTS.md](AGENTS.md), [decisions](docs/decisions.md), [validation protocol](docs/validation-protocol.md). Audit: [retrospective](docs/retrospective-audit.md).
- No dates, scientific performance thresholds, coefficient changes, vendor subscriptions or access commitments have been inferred from this roadmap.

## Phase closure (all phases)
1. Codex submits focused PR(s) referencing individual issue IDs; document reproductions, tests, comparisons and limitations.
2. Dom independently checks relevant acceptance criteria, repeats tests, and records pass/fail and any residual uncertainty on PR/issue.
3. Resolve blockers or explicitly defer/reject with reason, impact and dependency implications; no silent deletion.
4. Michael accepts the phase gate and authorizes advancement. Merge/deploy when expressly authorized; confirm live production if applicable.
5. Update tracker checkboxes, issue state, handoff, methods/changelog/decisions as appropriate. Issue close is not automatically scientific validation; distinguish code correctness, retrospective skill and prospective operational performance.
