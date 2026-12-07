"""Write the underpass points the API reads into web/public/layers/ (a small, static file).

Run from the repo root (after fetch_osm_extended):
    python -m pipeline.web_layers

Writes (geography only; no risk scores)
  underpasses.geojson      one point per underpass (OSM tunnel/below-ground roads, merged within 80 m),
                           read by api/alerts.py to list underpasses near a Severe spot
GMDA layers are deliberately NOT copied: their licence isn't stated, so they
are used for validation only and never served.
"""
import json

from shapely.geometry import shape

from pipeline.build_network import _lonlat_to_utm
from pipeline.config import NETWORK_DIR, ROOT

WEB = ROOT / "web" / "public" / "layers"
MERGE_M = 80


def main():
    WEB.mkdir(parents=True, exist_ok=True)

    up = json.loads((NETWORK_DIR / "osm_underpasses.geojson").read_text())
    pts = []
    for f in up["features"]:
        ln = shape(f["geometry"])
        mid = ln.interpolate(0.5, normalized=True)
        x, y = _lonlat_to_utm(mid.x, mid.y)
        name = f["properties"].get("name", "")
        for p in pts:
            if (p["x"] - x) ** 2 + (p["y"] - y) ** 2 <= MERGE_M ** 2:
                p["name"] = p["name"] or name
                break
        else:
            pts.append({"x": x, "y": y, "lon": mid.x, "lat": mid.y, "name": name})
    (WEB / "underpasses.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(p["lon"], 5), round(p["lat"], 5)]},
         "properties": {"name": p["name"]}} for p in pts]}))
    print(f"web layers: {len(pts)} underpasses -> {WEB}")


if __name__ == "__main__":
    main()
