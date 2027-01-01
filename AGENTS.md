# AGENTS.md — Black Ice

## Mission and scope
Experimental precipitation-derived road and bridge icing timing guidance for WFO LIX. Treat Michael Efferson as project owner; Codex implements, Dom independently reviews. Do not claim official NWS operational status or calibrated hazard probability.

## Read before acting
1. Inspect current `main`, open PRs/issues, branch state and relevant code; never blindly trust summaries.
2. Read [ROADMAP.md](ROADMAP.md), [docs/handoff.md](docs/handoff.md), [docs/decisions.md](docs/decisions.md), [docs/method.md](docs/method.md) and issue acceptance criteria. For science work read [validation protocol](docs/validation-protocol.md), [data inventory](docs/data-sources.md) and prior QA.
3. Identify scope, dependencies, owner-authorized phase and any ongoing parallel work. Do not implement later phases without explicit owner direction. Record new concerns as issues, not stealth scope expansion.

## Scientific invariants
- Keep internal SI units, Celsius, m/s, mm water-equivalent and UTC; display US customary units and America/Chicago with correct CST/CDT and valid interval semantics. Preserve schema unless approved migration.
- Precipitation only: exclude positive atmospheric vapor mass (frost, dew and freezing fog deposition), including indirect contributions after melt/refreeze. Vapor loss from precipitation may remain. Snow, rain, freezing rain/drizzle and post-rain/snowmelt refreeze within scope; snow/compacted snow traction unassessed unless separately validated.
- Never equate zero/unknown precipitation with a dry road; preserve missingness, input provenance and phase ambiguity; no assigning unresolved totals to a reservoir. No false certainty from old checkpoints or stale forecasts. Retain mass/energy accounting and state-time semantics.
- Road/bridge outputs separate; current coefficients and 0–100 mass index provisional, not traction, probability, or severity calibrated. No undocumented tuning.
- Retain NDFD as official forecast backbone unless Michael changes direction; experimental alternative forcing explicitly identify its source, issuance and validity; do not use future observations in as-issued skill.
- Preserve exact archived publications, legacy fixtures, last valid publication on failure, and explicit regional/local degradation. Do not silently mix cycles.
- Verify APIs, licenses/redistribution, data access, time/units and QC; credentials never committed. Local data access not assumed. No unauthorized outbound requests to agencies or paid services.

## Implementation and review rules
- One focused issue or coherent dependency cluster per PR. Reference issue and reproduction; do not rewrite working components unnecessarily.
- Add tests for defects, edge cases and no-regression. Run `python -m unittest discover -s tests -v`, `node --test tests/*.test.mjs`, `node --check site/app.mjs`; use supported Python/Node versions. Use appropriate browser/production tests for UI and deploy, plus matched scientific tests when relevant.
- Report actual result, commit/PR, data coverage, test commands, independent review and residual risks. Never invent test/deployment/validation or claim CI alone establishes physical skill.
- Research: predeclare baseline, data partition and metrics; freeze holdout before tuning. Negative or inconclusive results are legitimate completion outcomes. Production science promotion requires evidence and independent review, not complexity.
- Dom independently reproduces findings and tests; report code pass, scientific validation status and release readiness separately. No merging/production deployment unless authorized. Update issue/phase tracker, roadmap when needed, handoff, changelog, decision/method records and links.
- Keep working interface compact: title only in masthead; preserve essential freshness/coverage information where relevant, not bulky status banner. Inches on all exposed water depths with trace amounts distinguished, forecasts not visually conflated with observations.

## Continuation
A new session should review the repo and [ROADMAP.md](ROADMAP.md), then work on the next owner-authorized open issue. Do not assume the entire roadmap is approved for implementation in a single session.
