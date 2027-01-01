# Independent validation protocol — proposed, not yet executed

Owner/Dom to review and freeze protocol before scoring or fitting. This supplements [validation.md](validation.md), [pavement-observations.md](pavement-observations.md), [qa-remediation.md](qa-remediation.md). Tasks #20–#22; re-check live issue state.

## A. Data and truth
- Identify all stations, sensor depth/view, surface material and bridge-vs-road metadata, location, units, timestamps/QC, treatment/plowing/traffic (where available), condition-code definitions and redistribution rights.
- Seek Louisiana DOTD, Mississippi DOT, MADIS and authorized Synoptic observations; verify availability before relying on them. IEM Iowa archive is out-of-region development/benchmark evidence, not Gulf Coast validation. USCRN/GOES land skin and NWP soil fields are indirect proxies only.
- Select multiple independent winter events AND non-events: cold dry, freezing rain/drizzle, post-rain freeze, radiational cooling, snowmelt/refreeze, warm wet, mixed-phase and missing-data cases. Sample all 30 representative points only where spatially defensible match; document mismatches.
- Use untreated/known treatment subsets where feasible; stratify treated and ambiguous sensor states, never interpret Chemical Wet as definite ice. Do not use sporadic road closure/LSR/Storm Events as absence-of-ice labels. Preserve reported Jackson County impact as positive qualitative evidence, not collocated ground truth.
- Record datasets, license, station IDs, quality flags, actual dates, exclusion rules, forcing issue/valid times and file hashes. Retain raw or authorized reproducible references; do not commit restricted records or keys.

## B. Separate study types and splits
1. Observation-forced hindcast (final MRMS and observed met) verifies surface model, not lead-time predictive skill.
2. As-issued forecast verification uses exact archived forecasts or inputs available at issuance; never final MRMS/observations after issuance as forecast predictors.
3. Split by event and station, preventing overlapping windows/site leakage. Establish development and independent holdout before choosing parameter values or thresholds. Freeze baseline, metrics, case labels and run IDs before seeing holdout outcomes. Retain separate regional transfer test where possible.
4. Cold start/initialization tests with identical valid times, forcing and warm-up duration; report spin-up and missingness effects separately.
5. Compare changes individually via paired matched sample; quantify sample size, uncertainty and limitations (e.g. event-cluster bootstrap). Avoid treating correlated hourly points as independent. Predefine meaningful improvement based on forecast utility and feasible sample size; do not invent skill targets today.

## C. Baselines (specify exact thresholds/window before scoring)
A air ≤ 32°F; B coincident precipitation plus freezing air; C antecedent precipitation plus freezing air (predeclare 24h window and precipitation threshold; reconcile prior 24h vs coincident baselines); D estimated pavement with antecedent precipitation; E frozen v4 implementation; F candidate enhanced forcing. RoadSurf/METRo independent challengers if feasible and licensing/inputs appropriate. Use equivalent coverage, forcing, time and surface type when comparisons permit. Report complete-case comparison and availability separately.

## D. Metrics and diagnostics
- Road/bridge temperature MAE, RMSE, mean bias; day/night, lead bins, temperature near freezing, surface type and case grouping. Compare freezing/thaw crossing timing, onset, end, duration and censored intervals.
- For verified icing labels: POD, FAR, CSI, contingency counts, observation coverage and negative cases. Report false clear/unknown distinctly; missing hours not zeros. Stratify mechanism, lead, source quality, untreated/treated and station/event; minimum positive sample counts and intervals.
- Sensitivity of radiative flux, wind, film retention/drying, substrate temperature, thermal coefficients, precipitation timing and phase uncertainty. Conditional scenario ranges distinct from calibrated probability. If probability ever proposed, require reliability, Brier skill and independent calibration/holdout.
- Publish uncertainty, data gaps/representativeness, reproducibility and feasibility limits. If there is not sufficient truth/skill evidence, say so and defer tuning or production promotion.

## E. Independent review gate
Codex documents protocol/data and results; Dom independently checks provenance, matching, code and reproducibility, reproduces cases on frozen versions, tests assumptions and records verdict. Michael accepts/defers based on meaningful operational benefits. No coefficient or product-scope changes from this document alone.
