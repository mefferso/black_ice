# Transportation-point feasibility (issue #30)

**Inventory only, 2027-01-02 UTC.** No forecast location or physics was modified. The 30 existing representative town points are not measurements of specific decks, and the closest town is not automatically meteorologically representative of a bridge.

## Verified public inventory

The [FHWA 2026 National Bridge Inventory](https://www.fhwa.dot.gov/bridge/nbi/nbi_data_2026.cfm) provides state-submitted bridge identities, coordinates, carried features and transportation metadata. Both Louisiana and Mississippi GeoJSON downloads were independently retrieved, decoded, and verified against their state codes (22 and 28) and advertised counts (12,647 and 16,672). The catalog page has duplicate MA/MS link targets in its HTML; the actual Mississippi data were verified by state code rather than inferred from the label. The 18 selected structure records, inventory coordinate anchors, carried route IDs, nearest existing representative forecast point and file hashes are in [the receipt](nbi_candidates_2026.json). The original downloads (approximately 230 MB uncompressed) are not committed.

Reproduce from the official links, then compare hashes and state/record counts:

```sh
curl -fL --compressed https://www.fhwa.dot.gov/bridge/nbi/2026/GeoJSON/LA26.geojson -o LA26.geojson
curl -fL --compressed https://www.fhwa.dot.gov/bridge/nbi/2026/GeoJSON/MS26.geojson -o MS26.geojson
python research/transportation/nbi_candidates.py LA26.geojson MS26.geojson
```

NBI coordinates are inventory anchors, **not necessarily midspan or a pavement sensor location**. Opposite-direction approaches can be widely separated. The extraction deliberately preserves both records rather than averaging them or declaring one representative. The NBI is not a road-condition source, a sensor inventory, or proof of historical mount, exposure, maintenance/treatment or pavement truth.

## Candidate priorities

|Priority|Corridor|Actual inventory evidence and reason|
|---|---|---|
|1|I-10 Bonnet Carré / I-55 US 51 elevated approaches|Separate inventory records; closest current forecast towns 5–25 km from recorded anchors. Existing documented DOTD pilot near I-10/US 51/I-55 makes this the first metadata inquiry (see [pavement observations](../../docs/pavement-observations.md)).|
|2|Causeway and Twin Span|Distinct directional anchors; Causeway's north-end anchor is 31.6 km from the closest existing representative town. Twin Span anchors are 7–15 km from Slidell. Long overwater segments may encounter different air temperature, wind and lake influences than adjacent towns.|
|3|I-10 Pascagoula River and US 90 Bay St. Louis/Biloxi Bay|Verified carried routes and structure IDs; anchors 1–25 km from current nearest representative locations. Evaluate exposed decks vs approach roads and marine grid-cell representativeness.|
|4|Baton Rouge Mississippi crossing, Crescent City Connection|Inventory anchors close to existing city points (1–3 km); proximity alone does not establish deck thermal representativeness.|
|Upstream context|I-10 Atchafalaya floodway|Inventory anchors 47–54 km from nearest current points. These are upstream context, not automatically inside the LIX CWA.|

Louisiana DOTD's [January 2026 Traffic Engineering Manual](https://dotd.la.gov/media/nskoqasp/traffic-engineering-manual-jan2026.pdf) explicitly lists elevated roadways including I-55 Pass Manchac, I-10 Bonnet Carré and Twin Span. The [DOTD Twin Span release](https://wwwapps.dotd.la.gov/administration/announcements/announcement.aspx?key=2973) describes the high-rise navigational segment, illustrating why a single deck coefficient and one location cannot represent all exposures.

## Decision

The structural inventory is sufficient to nominate real corridors, **not** to expand production forecast locations or apply new bridge-specific parameters. Before expansion, confirm actual deck/approach sample coordinates and sensor/maintenance metadata; select grid cells using road geometry, water fraction/elevation and representativeness; verify source retrieval, coverage, as-issued archive compatibility, and event-based validation. Keep #30 open until those gates are satisfied. No agency contact, observations, calibration, scoring, or holdout retrieval occurred.

## Reference-only map context

The map also uses a compact, locally shipped interstate reference overlay from [Census TIGERweb Primary Roads Interstates, 5M-scale, January 2026](https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/Transportation/MapServer/0). The selected envelope returned 82 features across eight interstate routes. The [receipt](interstate-reference-receipt.json) pins the request, hash and processing parameters; `interstate_reference.py` reproduces the 10 KB module with a 0.0015° generalized line tolerance (overview use only). The optional bridge reference labels are anchored to the verified NBI inventory coordinates and deliberately look different from forecast markers. No new forecast sites were created. Neither route line nor bridge label conveys icing status, observed conditions, route safety or exact deck coverage.
