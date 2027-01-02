"""Inventory-only transportation-point feasibility. No forecast or sensor data.

Usage: python research/transportation/nbi_candidates.py LA26.geojson MS26.geojson
The state downloads are intentionally not bundled. Output records source hashes,
state, route ID, location and nearest *existing* representative forecast point.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CANDIDATES = {
    "LA": (22, {
        "625230123900731": "Lake Pontchartrain Causeway (southbound)",
        "625230123900732": "Lake Pontchartrain Causeway (northbound)",
        "023600000020467": "I-10 Twin Span (eastbound)",
        "023600000020468": "I-10 Twin Span (westbound)",
        "024504501400001": "I-10 Bonnet Carré Spillway (eastbound)",
        "024504501400002": "I-10 Bonnet Carré Spillway (westbound)",
        "624804520100001": "I-55 US 51 elevated roadway",
        "624804520100002": "I-55 US 51 elevated roadway",
        "611704500900001": "I-10 Mississippi River, Baton Rouge",
        "023602830802441": "US 90 Business Crescent City Connection",
        "023602830802442": "US 90 Business Crescent City Connection",
        "035004500609931": "I-10 Atchafalaya, west floodway (upstream)",
        "035004500609932": "I-10 Atchafalaya, west floodway (upstream)",
    }),
    "MS": (28, {
        "11000100300654A": "I-10 near Pascagoula River, Jackson County",
        "11000100300654B": "I-10 near Pascagoula River, Jackson County",
        "210009002301900": "US 90 Bay St. Louis crossing",
        "21000900240494A": "US 90 Biloxi Bay crossing",
        "21000900240494B": "US 90 Biloxi Bay crossing",
    }),
}


def km(lat, lon, point):
    a, b = math.radians(lat), math.radians(point["lat"])
    dlon = math.radians(lon - point["lon"])
    h = math.sin((a-b)/2)**2 + math.cos(a)*math.cos(b)*math.sin(dlon/2)**2
    return 6371.0088 * 2 * math.asin(min(1, math.sqrt(h)))


def inventory(state, path, points):
    code, ids = CANDIDATES[state]
    path = Path(path)
    with path.open("rb") as raw:
        digest = hashlib.file_digest(raw, "sha256").hexdigest()
    records = json.loads(path.read_bytes())["features"]
    if not records or any(f["properties"]["StateCode_BL01"] != code for f in records):
        raise ValueError(f"{state}: empty inventory or wrong state code")
    rows = []
    seen = set()
    for f in records:
        p = f["properties"]
        ident = p["BridgeNo_BID01"]
        if ident not in ids:
            continue
        if ident in seen:
            raise ValueError(f"{state}: duplicate bridge {ident}")
        seen.add(ident)
        lat, lon = p["Latitude_BL05"], p["Longitude_BL06"]
        if not (-90 <= lat <= 90 and -180 <= lon <= 180) or f["geometry"]["coordinates"] != [lon, lat]:
            raise ValueError(f"{ident}: invalid or inconsistent coordinates")
        nearest = min(points, key=lambda x: km(lat, lon, x))
        carried = [dict(name=x.get("FeatureName_BF03"), route_id=x.get("LRSRouteID_BH06"))
                   for x in p["Features"] if x.get("FeatureLocation_BF02") == "C"]
        rows.append(dict(inventory_id=ident, candidate=ids[ident],
                         inventory_name=p["BridgeName_BID02"],
                         inventory_location=p["BridgeLocation_BL11"],
                         inventory_lat=lat, inventory_lon=lon, carried_features=carried,
                         nearest_representative_point=nearest["name"],
                         distance_km=round(km(lat,lon,nearest),1)))
    if seen != set(ids):
        raise ValueError(f"{state}: missing IDs: {sorted(set(ids)-seen)}")
    return dict(source=f"https://www.fhwa.dot.gov/bridge/nbi/2026/GeoJSON/{state}26.geojson",
                sha256=digest, inventory_count=len(records), candidates=rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("la")
    p.add_argument("ms")
    args = p.parse_args()
    points = json.loads((ROOT/"blackice/locations.json").read_text())
    print(json.dumps({state: inventory(state,path,points) for state,path in
                      (("LA",args.la),("MS",args.ms))},indent=2))


if __name__ == "__main__":
    main()
