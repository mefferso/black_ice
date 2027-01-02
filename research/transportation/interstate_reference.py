"""Build deterministic cartographic guide from the public Census TIGERweb query.

Input is the GeoJSON from the source URL in interstate-reference-receipt.json.
Output JS data is solely cartographic context, not road weather/route guidance.
"""
import hashlib
import json
import math
from pathlib import Path
import sys

SOURCE = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/Transportation/MapServer/0/query?where=1%3D1&geometry=-92%2C29%2C-88.2%2C31.6&geometryType=esriGeometryEnvelope&inSR=4326&spatialRel=esriSpatialRelIntersects&outFields=BASENAME&returnGeometry=true&outSR=4326&f=geojson&geometryPrecision=4"
ROUTES = {"10", "12", "55", "59", "110", "310", "510", "610"}


def distance_to_segment(p, a, b):
    dx, dy = b[0]-a[0], b[1]-a[1]
    t = 0 if dx == dy == 0 else min(1,max(0,((p[0]-a[0])*dx+(p[1]-a[1])*dy)/(dx*dx+dy*dy)))
    return math.hypot(p[0]-a[0]-t*dx, p[1]-a[1]-t*dy)


def simplify(line, epsilon=.0015):
    """Douglas-Peucker with endpoints, ~150 m angular tolerance for overview use."""
    if len(line) < 3:
        return line
    distances = [distance_to_segment(p,line[0],line[-1]) for p in line[1:-1]]
    k = max(range(len(distances)),key=distances.__getitem__)
    if distances[k] <= epsilon:
        return [line[0],line[-1]]
    return simplify(line[:k+2],epsilon)[:-1]+simplify(line[k+1:],epsilon)


def extract(raw):
    d=json.loads(raw)
    if d.get("type") != "FeatureCollection" or d.get("exceededTransferLimit") or not d.get("features"):
        raise ValueError("Incomplete or invalid TIGER response")
    by_route={}
    for feature in d["features"]:
        name=feature["properties"]["BASENAME"]
        if name not in ROUTES:
            raise ValueError(f"Unexpected road {name}")
        geom=feature["geometry"]
        lines=[geom["coordinates"]] if geom["type"]=="LineString" else geom["coordinates"] if geom["type"]=="MultiLineString" else None
        if not lines:
            raise ValueError("Unexpected geometry")
        for line in lines:
            if len(line)<2 or any(not (-93<x<-87 and 28<y<33) for x,y in line):
                raise ValueError("Unexpected extent or coordinates")
            by_route.setdefault(name,[]).append(simplify(line))
    if set(by_route)!=ROUTES:
        raise ValueError("Expected route missing")
    return by_route


if __name__=="__main__":
    raw=Path(sys.argv[1]).read_bytes()
    data=extract(raw)
    print("// Generated from Census TIGERweb January 2026; geographic context only.")
    print("export const interstateLines = "+json.dumps(data,separators=(",",":"))+";")
    print(f"Source SHA256 {hashlib.sha256(raw).hexdigest()}",file=sys.stderr)
