# Frozen Phase 2 development temperature cohort

Registry v2 was frozen at `93cb08515ee2072f68cb24f5e5a097aeff80ae91` before the new Iowa RWIS event-window extracts were retrieved. It pins the accepted protocol commit `b0a6e3edf33b61bb44f36a9196dbdd046fee8e57` and protocol SHA-256 `eaffc70d8b83940bbe85b7bebb74f079ecef0eae1beba468807b7395d2fe8f95`. The freeze names only development sites and weather-nominated windows, has no holdout sites/events, freezes exclusions and aliases, and records provisional minimum 22-hour pre-event plus 72-hour post-event guards; these are not verified final model/outcome dependency bounds. The Jan 8–12 2024 NCEI reports are grouped because their guard intervals overlap. A future holdout needs a new reviewed registry version before any holdout pavement retrieval.

## Weather nominations and matching source retrievals

NOAA NCEI Storm Events 2024 details (`d2024_c20261119`, SHA-256 `c8cd847ae2e0feaf6966b531e2d221cc0649f76393953ca3ba2d1443ff7a1cfb`) nominated three distinct weather-event clusters: central Iowa winter complex Jan 8–12 (Story, Linn, Sac county records; event IDs 1156321, 1159508, 1155840, 1155854, 1152865), Ames-area near-freezing snow Mar 22 (Tama/Marshall event IDs 1169016/1169017), and Linn County ice storm Dec 14 (event ID 1229161). The same-window Ames airport KAMW METAR archive independently reports rain/unknown precipitation and snow near 0–2 °C on Mar 22. These are weather nominations, never pavement labels.

The NCEI weather evidence and local KAMW request URLs, hashes and interpretation are frozen in `registry.json`. A fourth candidate is the cold/dry Ames weather regime on Jan 21 2025: 80 KAMW reports from −19 to −23 °C during 00–06 UTC, with no precipitation codes. This is a meteorological regime only. Neither absence of precipitation reports nor an IEM condition string establishes an ice-free surface.

The registry assigns development candidates RAMI4 (Story/Ames), RCII4 (Linn/Cedar Rapids), and ERYI4 (Sac/Early); RAMI4 is also nominated for the Mar 22 event based on local KAMW weather corroboration. All are explicitly out-of-region development sites. MADIS ITD/ITDE7 is excluded from pooled counts because no physical cross-provider identity was verified. Current Iowa DOT names are metadata leads only; historical mounting continuity is unproven.

## Reproducible small retrieval

The post-freeze exports are summarized in `retrieval-summary.json`. The raw CSVs stay local because bulk redistribution terms are unresolved. Re-fetch the exact URLs and hash-check the four files with:

```sh
curl -L 'https://mesonet.agron.iastate.edu/cgi-bin/request/rwis.py?network=IA_RWIS&src=atmos&stations=RAMI4%2CRCII4%2CERYI4&sts=2024-01-08T00%3A00Z&ets=2024-01-16T03%3A00Z&tz=UTC&what=txt&delim=comma&gis=true' -o /tmp/blackice-jan2024.csv
curl -L 'https://mesonet.agron.iastate.edu/cgi-bin/request/rwis.py?network=IA_RWIS&src=atmos&stations=RAMI4&sts=2024-03-21T10%3A00Z&ets=2024-03-25T20%3A00Z&tz=UTC&what=txt&delim=comma&gis=true' -o /tmp/blackice-mar2024.csv
curl -L 'https://mesonet.agron.iastate.edu/cgi-bin/request/rwis.py?network=IA_RWIS&src=atmos&stations=RCII4&sts=2024-12-13T10%3A00Z&ets=2024-12-18T01%3A00Z&tz=UTC&what=txt&delim=comma&gis=true' -o /tmp/blackice-dec2024.csv
curl -L 'https://mesonet.agron.iastate.edu/cgi-bin/request/rwis.py?network=IA_RWIS&src=atmos&stations=RAMI4%2CRCII4%2CERYI4&sts=2025-01-21T00%3A00&ets=2025-01-21T06%3A00&tz=UTC&what=txt&delim=comma&gis=true' -o /tmp/blackice-cold-dry.csv
python research/phase2/cohort/summarize_iem_cohort.py /tmp/blackice-jan2024.csv /tmp/blackice-mar2024.csv /tmp/blackice-dec2024.csv /tmp/blackice-cold-dry.csv
```

The final argument is Dom's existing Jan 21 2025 six-hour IEM export (SHA-256 `b471cb00f6e15301502ab2073513d369067525b2570b7cbc2753ee479e0d21f2`), previously retained in the earlier workspace and freshly re-fetched with the identical raw hash on 2027-01-01. That source file contains 35 rows each from RAMI4, RCII4 and ERYI4; registry v2 nominates only RAMI4 for the cold/dry pair, and the other two are explicitly listed as excluded pilot context. The script rejects changed exports and duplicate station/time rows. It reports raw numeric channel-temperature fields, blank/non-numeric categories and observed report-time gaps. It does not summarize condition strings as icing labels, perform QC acceptance, interpolate gaps or score model output.

## Source receipt reconciliation after Dom's targeted review

Dom's [targeted review of 85ca485](https://github.com/mefferso/black_ice/pull/55#issuecomment-8273184793) reproduced the descriptive totals but obtained different raw January 2024 bytes. On 2027-01-01, Codex re-fetched **all four** original IEM exports with their exact pinned SHA-256 hashes, including January `157499075a6cb2ac78e729aa337363afe8c6c648414f415aa7d1f2ba9898d124`, and reproduced `retrieval-summary.json` byte-for-byte using the original strict script. The original hash is recoverable; neither it nor the original summary has been replaced. The original raw files are not committed.

Two distinct alternative January source receipts are retained in [jan2024-export-variants.json](jan2024-export-variants.json):
- Dom's `cf2091693feca144bcbe4ccb690d3dfbf95ca2fc88166a36d673c0f1224bf107`: same descriptive counts and gaps per his independent review; those exact raw bytes were not available to Codex during the remediation. Dom subsequently recovered his exact variant and independently confirmed the sorted raw-record hash, as documented below.
- Codex's `780ece3e28425ed27a44aac6dfeafe456048e8398f5c237f8e98bce5d69fe199`: fresh response from the same URL, independently compared with the recovered original. Both contain 315,111 bytes, 2,336 unique identical station-time keys, identical header and exact data-line byte multiset. Ten row positions differ, with zero field value changes (including temperature, condition, and metadata strings). The complete descriptive summary matches apart from raw SHA-256. This directly demonstrates one actual order-only variant.

**Final independent PASS:** [Dom's review of b397249](https://github.com/mefferso/black_ice/pull/55#issuecomment-8274908867) recovered his exact alternate (315,111 bytes, 2,336 unique station-times). The SHA-256 of the header followed by sorted raw record lines was `0f6052d85134dbef97d9facf2e23a2074c9cd007100a5880d93a44fd91f8cc53`, identical to both recorded sorted digests. This independently supports byte-identical header and data-line multiset across all three variants, with serialization/order differences only; Dom did not have the original raw bytes in that session for a direct pairwise comparison. The strict original raw hash remains required. Dom reproduced all descriptive summaries and passed 70 Python tests, 16 Node tests, app syntax and diff checks. This is acceptance of development-only feasibility, not skill validation.

For approved local copies of either response, run the separate comparison diagnostic (the standard cohort summarizer still rejects any non-original hash):

```sh
python research/phase2/cohort/compare_iem_jan2024.py original.csv alternate.csv --alternate-sha256 780ece3e28425ed27a44aac6dfeafe456048e8398f5c237f8e98bce5d69fe199
```

Use Dom's raw hash instead if that exact file is recovered. A sorted-line digest is recorded for comparison, not substituted for the original source hash. A synthetic test confirms identical descriptive summaries can conceal a changed temperature, so aggregate equality alone never proves field-level equivalence. NCEI 2024 and March KAMW weather-source hashes also re-matched; the January 2025 weather endpoint returned HTTP 429 again, so the original weather receipt remains independently unrefreshed.

## Pilot coverage and limits

| Frozen candidate window (UTC) | RWIS records in window | Direct nonmissing sensor temperature values | Notes |
| --- | ---: | ---: | --- |
| Jan 8 22Z–Jan 13 03Z, 2024; RAMI4/RCII4/ERYI4 | 1,250 | 2,778 | RAMI4 channels 0–2: 666/666 each; ERYI4 channels 0–1: 230/303 each; RCII4 channel 3: 281/281, channel 1: 39/281, other channels missing. |
| Mar 22 08–20Z, 2024; RAMI4 | 87 | 261 | Channels 0–2 each have 87 numeric temperature reports. |
| Dec 14 08Z–Dec 15 01Z, 2024; RCII4 | 115 | 115 | Channel 3 has 115 values; the other sampled channels have no values in the candidate window. |
| Jan 21 00–06Z, 2025; RAMI4 cold/dry weather candidate | 35 | 96 | Channels 0–2 each have 32 values and 3 blank rows; this is the previously exposed pilot, not a new independent event. |

Three weather-event clusters and one cold/dry weather regime have small direct pavement-temperature extracts at three candidate sites. This is a reproducible development data receipt, not an eligible skill dataset: no actual forecast observations were paired, no model or baseline was scored, and no holdout data was accessed. In the guard extracts, observed gaps are 5–30 min (median 10) on RAMI4 in January, 5–70 min (median 10) on RAMI4 in March, 5–60 min (median 10) on RCII4 channel 3 in December, and 5–220 min (median 20) on ERYI4 channels 0–1 in January; sparse RCII4 channel 1 spans 5–285 min. The Jan 2025 pilot spans 5–75 min. These are empirical observation gaps, not source-confirmed nominal cadences. Counts therefore are not completeness percentages.

No surface-condition string is promoted to icing truth. RAMI4/RCII4/ERYI4 IEM exports have no per-value QC flags in these extracts. Present-day Iowa DOT sensor names do not establish historical road/deck mounting. ERYI4 IDs are ambiguous. RCII4 channel 1 has sparse, constant 32 °F values in the January guard and is not treated as evidence of a working sensor. Chemical Wet observations and treatment history do not establish untreated conditions. Treatment is unknown at every site. MADIS/IEM aliases remain unresolved. The bulk right to redistribute raw records remains unverified; only hashes and count summaries are committed.

## Feasibility determination

Three weather-event clusters and one cold/dry regime were nominated and frozen; temperature observations were retrieved at three sites, with five new site-event pairs (three in January, one in March, one in December) plus one previously exposed cold/dry site-regime pair, six total. **Zero measurement channels currently meet all prerequisites for formal temperature matching** because nominal cadence and historical mounting are unresolved and source QC is unassessed. For the descriptive all-pavement temperature stratum, the raw samples remain useful for pipeline and missingness review; they do not establish road/deck-specific temperature skill. **Zero channels meet the accepted binary icing-truth requirements** because source-specific condition validation, QC and treatment eligibility are absent. Thus the temperature cohort is feasible only as a descriptive data cohort at the documented limit. Scored temperature, crossing, POD, FAR, CSI, onset/dissipation and forecast skill remain unavailable.

Missing categories: separate freezing-drizzle, post-rain freeze, radiational-cooling, snowmelt/refreeze and warm-wet weather windows have not been established. The December ice-storm nomination is weather evidence only. No historically verified road or deck class, source-QC-accepted stratum, treated/untreated stratum, or verified positive/negative icing frame exists. The provisional guards must be re-evaluated against actual initialization, forecast issuance and outcome dependencies before any future partition or holdout access.

Issue #20 remains open for Gulf Coast observations, historical mounting, cadence, QC and permission evidence. Issue #21 remains open for dataset eligibility and independent review. #22 remains blocked. This PR is stacked on #54; #54 contains the earlier #53 documentation, so reviewers should evaluate only this PR's incremental changes over the #54 branch. Merge remains separately authorized.
