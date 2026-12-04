"""Copy the map layers the website draws into web/public/layers/ (small, static files).

Run from the repo root (after fetch_osm_extended, fetch_gsw and model.x_factor):
    python -m pipeline.web_layers

Writes
  x_factor_hotspots.json   per hotspot: X-factor, city percentile, top 3 reasons
  drains.geojson           OpenStreetMap drains, ditches, streams, rivers and culverts (not canals)
  lost_water.geojson       JRC water bodies of 1984 built over by 2021
  underpasses.geojson      one point per underpass (OSM tunnel/below-ground roads, merged within 80 m)
GMDA layers are deliberately NOT copied: their licence isn't stated, so they
are used for validation only and never served.
"""
import csv
import json

from shapely.geometry import shape, mapping
from shapely.ops import transform as shp_transform

from pipeline.build_network import _lonlat_to_utm
from pipeline.config import NETWORK_DIR, ROOT
from pipeline import raster_grid as g

WEB = ROOT / "web" / "public" / "layers"
MERGE_M = 80


def rounded(geom, nd=5):
    def r(c):
        return [r(x) for x in c] if isinstance(c[0], (list, tuple)) else [round(c[0], nd), round(c[1], nd)]
    m = mapping(geom)
    return {"type": m["type"], "coordinates": r(m["coordinates"])}


def main():
    WEB.mkdir(parents=True, exist_ok=True)

    rows = list(csv.DictReader((NETWORK_DIR / "x_factor_hotspots.csv").open()))
    meta = json.loads((NETWORK_DIR / "x_factor_meta.json").read_text())
    (WEB / "x_factor_hotspots.json").write_text(json.dumps({
        "ground_model": meta["ground_model"],
        "note": "Ground-based proneness from terrain, drains and land use; weights are starting values, not fitted.",
        "hotspots": {r["id"]: {"x": float(r["x_factor"]),
                               "pct": float(r["city_percentile"]) if r["city_percentile"] else None,
                               "top3": [t for t in r["top3"].split("; ") if t]} for r in rows},
    }, ensure_ascii=False))

    ww = json.loads((NETWORK_DIR / "osm_waterways.geojson").read_text())
    drains = [{"type": "Feature", "geometry": rounded(shape(f["geometry"])),
               "properties": {"culvert": bool(f["properties"].get("culvert"))}}
              for f in ww["features"] if f["properties"].get("waterway") != "canal" or f["properties"].get("culvert")]
    (WEB / "drains.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": drains}))

    lost = json.loads((NETWORK_DIR / "lost_water.geojson").read_text())
    (WEB / "lost_water.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": rounded(shape(f["geometry"])), "properties": {}} for f in lost["features"]]}))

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
    print(f"web layers: {len(rows)} hotspots, {len(drains)} drains, {len(lost['features'])} lost water bodies, "
          f"{len(pts)} underpasses -> {WEB}")


if __name__ == "__main__":
    main()
