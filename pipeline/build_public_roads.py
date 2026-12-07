"""Public through-roads for route checks: data/network/public_roads.geojson.

Route checks (api/routes.py) send detours only along these roads, so a suggested route never cuts
through a gated society's internal lanes. Source: OpenStreetMap (ODbL), the city's roads as fetched
by pipeline/fetch_osm_extended.py into data/osm/roads.geojson. Kept: the OSM road classes for public
through-roads (motorway, trunk, primary, secondary, tertiary and their link roads). Left out:
residential, living_street, service and unclassified, which in OSM include the private internal roads
of housing societies and campuses. Nothing is added or moved; coordinates are rounded to 5 decimals
(about 1 m).

    python -m pipeline.build_public_roads
"""
import json
from datetime import datetime, timezone

from pipeline.config import DATA_DIR

SRC = DATA_DIR / "osm" / "roads.geojson"
OUT = DATA_DIR / "network" / "public_roads.geojson"
PUBLIC = {"motorway", "trunk", "primary", "secondary", "tertiary",
          "motorway_link", "trunk_link", "primary_link", "secondary_link", "tertiary_link"}


def main():
    src = json.loads(SRC.read_text())
    feats = []
    for f in src["features"]:
        p = f["properties"]
        if p.get("highway") not in PUBLIC or f["geometry"]["type"] != "LineString":
            continue
        coords = [[round(x, 5), round(y, 5)] for x, y in f["geometry"]["coordinates"]]
        feats.append({"type": "Feature", "properties": {"osm_id": p.get("osm_id"), "highway": p["highway"], "name": p.get("name", "")},
                      "geometry": {"type": "LineString", "coordinates": coords}})
    fetched = datetime.fromtimestamp(SRC.stat().st_mtime, timezone.utc).date().isoformat()
    OUT.write_text(json.dumps({
        "type": "FeatureCollection",
        "meta": {"source": "OpenStreetMap contributors (ODbL), via Overpass (pipeline/fetch_osm_extended.py)",
                 "fetched": fetched, "classes": sorted(PUBLIC),
                 "note": "Public through-roads only; residential, service and unclassified roads are left out."},
        "features": feats}, separators=(",", ":")))
    print(f"{OUT.relative_to(DATA_DIR.parent)}: {len(feats)} roads of {len(src['features'])} (OSM fetched {fetched}), "
          f"{OUT.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
