"""More from OpenStreetMap (Overpass): drains incl. culverts, water bodies,
underpasses, flyovers, highway service lanes, and the road network.

Run from the repo root:
    python -m pipeline.fetch_osm_extended

Writes (derived, committed; © OpenStreetMap contributors, ODbL):
  data/network/osm_waterways.geojson     drain, canal, ditch, stream, river + culverts
  data/network/osm_waterbodies.geojson   natural=water, landuse=reservoir/basin
  data/network/osm_underpasses.geojson   roads in a tunnel or below ground level (tunnel=yes / layer<0)
  data/network/osm_flyovers.geojson      roads on a bridge or above ground level (bridge=yes / layer>0)
  data/network/osm_service_lanes.geojson highway service lanes (see SERVICE LANES below)
and data/osm/roads.geojson (raw road network for masking, gitignored).

SERVICE LANES. OSM has no single tag for "the lane beside a highway" (NH-48,
Golf Course Road). Rule used here, stated plainly:
  a road named "... service road / service lane", or
  a highway=service road (no service=* subtype such as parking aisle), at
  least 100 m long, with at least 70% of its length within 40 m of a motorway
  or trunk road, i.e. it runs alongside the highway rather than meeting it.
It is a heuristic; it will miss some lanes and include some frontage roads.
"""
import json
import time

import requests
from shapely.geometry import LineString, Polygon, mapping
from shapely.ops import polygonize, unary_union
from shapely.ops import transform as shp_transform
from shapely.strtree import STRtree

from pipeline.raster_grid import _to_utm

from pipeline.config import BBOX, DATA_DIR, DEM_BBOX, NETWORK_DIR, OSM_DIR
from pipeline.provenance import GENERIC_UA, clear, failed, record

MIRRORS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
           "https://overpass.private.coffee/api/interpreter"]
LICENCE = "ODbL 1.0"
ATTRIBUTION = "© OpenStreetMap contributors"
ROADS = "motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street|service|motorway_link|trunk_link|primary_link|secondary_link|tertiary_link"
SERVICE_NEAR_M = 40          # alongside = within 40 m of the highway ...
SERVICE_ALONG_SHARE = 0.7    # ... for at least 70% of the service road's length
SERVICE_MIN_M = 100


def bbox_str(b):
    s, w, n, e = b
    return f"{s},{w},{n},{e}"


def overpass(query: str) -> dict:
    last = None
    for attempt in range(3):
        for url in MIRRORS:
            try:
                r = requests.post(url, data={"data": query}, headers={"User-Agent": GENERIC_UA}, timeout=300)
                if r.status_code == 200 and r.headers.get("content-type", "").startswith("application/json"):
                    return r.json()
                last = f"{url}: HTTP {r.status_code}"
            except requests.RequestException as e:
                last = f"{url}: {type(e).__name__}"
        time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"Overpass failed ({last})")


def line(way) -> LineString | None:
    pts = [(p["lon"], p["lat"]) for p in way.get("geometry", []) if p]
    return LineString(pts) if len(pts) >= 2 else None


def fc(features, meta=None) -> str:
    return json.dumps({"type": "FeatureCollection", "meta": {"attribution": ATTRIBUTION, "licence": LICENCE,
                                                             "is_synthetic": False, **(meta or {})},
                       "features": features})


def feat(geom, props) -> dict:
    return {"type": "Feature", "geometry": mapping(geom), "properties": props}


def layer_below(tags) -> bool:
    try:
        return int(tags.get("layer", "0")) < 0
    except ValueError:
        return False


def layer_above(tags) -> bool:
    try:
        return int(tags.get("layer", "0")) > 0
    except ValueError:
        return False


def main():
    dem, city = bbox_str(DEM_BBOX), bbox_str(BBOX)
    NETWORK_DIR.mkdir(parents=True, exist_ok=True)
    OSM_DIR.mkdir(parents=True, exist_ok=True)
    counts, outputs = {}, []

    # 1) Waterways, with culverts (tunnel=culvert, or the old waterway=culvert).
    q = (f'[out:json][timeout:240];('
         f'way["waterway"~"^(drain|canal|ditch|stream|river|culvert)$"]({dem});'
         f'way["waterway"]["tunnel"="culvert"]({dem}););out geom tags;')
    try:
        els = overpass(q)["elements"]
        fs = []
        for w in els:
            t, ln = w.get("tags", {}), line(w)
            if ln is None:
                continue
            culvert = t.get("tunnel") == "culvert" or t.get("waterway") == "culvert"
            fs.append(feat(ln, {"osm_id": w["id"], "waterway": t.get("waterway"), "name": t.get("name", ""),
                                "culvert": culvert, "covered": bool(t.get("tunnel") or t.get("covered") == "yes"),
                                "width": t.get("width", "")}))
        (NETWORK_DIR / "osm_waterways.geojson").write_text(fc(fs))
        kinds = {}
        for f in fs:
            k = "culvert" if f["properties"]["culvert"] else f["properties"]["waterway"]
            kinds[k] = kinds.get(k, 0) + 1
        counts["waterways"] = {"ways": len(fs), **kinds,
                               "with_width_tag": sum(1 for f in fs if f["properties"]["width"])}
        outputs.append("data/network/osm_waterways.geojson")
        clear("osm_waterways")
    except Exception as e:  # noqa: BLE001
        failed("osm_waterways", url=MIRRORS[0], reason=str(e))
        print("waterways failed:", e)

    # 2) Water bodies (ways and multipolygon relations).
    q = (f'[out:json][timeout:240];('
         f'way["natural"="water"]({dem});relation["natural"="water"]({dem});'
         f'way["landuse"~"^(reservoir|basin)$"]({dem});relation["landuse"~"^(reservoir|basin)$"]({dem}););out geom tags;')
    try:
        els = overpass(q)["elements"]
        fs = []
        for el in els:
            t = el.get("tags", {})
            if el["type"] == "way":
                pts = [(p["lon"], p["lat"]) for p in el.get("geometry", []) if p]
                if len(pts) < 4 or pts[0] != pts[-1]:
                    continue
                geom = Polygon(pts)
            else:
                outers = [line(m) for m in el.get("members", []) if m.get("role") == "outer" and m.get("geometry")]
                polys = list(polygonize(unary_union([o for o in outers if o is not None])))
                if not polys:
                    continue
                geom = unary_union(polys)
            if not geom.is_valid:
                geom = geom.buffer(0)
            fs.append(feat(geom, {"osm_id": el["id"], "kind": t.get("water") or t.get("landuse") or t.get("natural"),
                                  "name": t.get("name", "")}))
        (NETWORK_DIR / "osm_waterbodies.geojson").write_text(fc(fs))
        counts["waterbodies"] = len(fs)
        outputs.append("data/network/osm_waterbodies.geojson")
        clear("osm_waterbodies")
    except Exception as e:  # noqa: BLE001
        failed("osm_waterbodies", url=MIRRORS[0], reason=str(e))
        print("water bodies failed:", e)

    # 3) Roads (city box): underpasses, flyovers, service lanes, and the network for masking.
    q = f'[out:json][timeout:300];way["highway"~"^({ROADS})$"]({city});out geom tags;'
    try:
        els = overpass(q)["elements"]
        roads, under, over, trunk_lines, service_cands, named_service = [], [], [], [], [], []
        for w in els:
            t, ln = w.get("tags", {}), line(w)
            if ln is None:
                continue
            hw = t.get("highway", "")
            props = {"osm_id": w["id"], "highway": hw, "name": t.get("name", ""), "ref": t.get("ref", "")}
            roads.append(feat(ln, props))
            if t.get("tunnel") in ("yes", "building_passage") or layer_below(t):
                under.append(feat(ln, {**props, "tunnel": t.get("tunnel", ""), "layer": t.get("layer", "")}))
            if t.get("bridge") not in (None, "no") or layer_above(t):
                over.append(feat(ln, {**props, "bridge": t.get("bridge", ""), "layer": t.get("layer", "")}))
            if hw in ("motorway", "trunk"):
                trunk_lines.append(ln)
            name = (t.get("name", "") + " " + t.get("name:en", "")).lower()
            if "service road" in name or "service lane" in name:
                named_service.append(feat(ln, {**props, "why": "named service road/lane"}))
            elif hw == "service" and "service" not in t:
                service_cands.append((ln, props))
        # A plain service road counts as a highway service lane if it runs alongside a motorway/trunk.
        # Measured in metres on the UTM grid.
        to_m = lambda geom: shp_transform(lambda x, y: _to_utm.transform(x, y), geom)  # noqa: E731
        corridor = unary_union([to_m(t).buffer(SERVICE_NEAR_M) for t in trunk_lines]) if trunk_lines else None
        tree = STRtree([corridor]) if corridor is not None else None
        near = []
        for ln, props in service_cands:
            lm = to_m(ln)
            if tree is None or lm.length < SERVICE_MIN_M or not len(tree.query(lm)):
                continue
            share = lm.intersection(corridor).length / lm.length
            if share >= SERVICE_ALONG_SHARE:
                near.append(feat(ln, {**props, "why": f"service road alongside a motorway/trunk ({share:.0%} within {SERVICE_NEAR_M} m)",
                                      "length_m": round(lm.length)}))
        service = named_service + near
        (OSM_DIR / "roads.geojson").write_text(fc(roads))
        (NETWORK_DIR / "osm_underpasses.geojson").write_text(fc(under, {"rule": "highway with tunnel=yes/building_passage or layer<0"}))
        (NETWORK_DIR / "osm_flyovers.geojson").write_text(fc(over, {"rule": "highway with bridge=* (not no) or layer>0"}))
        (NETWORK_DIR / "osm_service_lanes.geojson").write_text(fc(service, {"rule": "named service road/lane, or highway=service (no subtype) >= 100 m with >= 70% of its length within 40 m of a motorway/trunk"}))
        counts.update({"roads": len(roads), "underpass_ways": len(under), "flyover_ways": len(over),
                       "service_lane_ways": len(service), "service_named": len(named_service), "service_near_trunk": len(near)})
        outputs += ["data/network/osm_underpasses.geojson", "data/network/osm_flyovers.geojson",
                    "data/network/osm_service_lanes.geojson", "data/osm/roads.geojson (gitignored)"]
        clear("osm_roads")
    except Exception as e:  # noqa: BLE001
        failed("osm_roads", url=MIRRORS[0], reason=str(e))
        print("roads failed:", e)

    if outputs:
        record("osm_extended", url="https://overpass-api.de/api/interpreter (and mirrors)", licence=LICENCE,
               attribution=ATTRIBUTION, outputs=outputs, counts=counts,
               notes=f"Waterways and water bodies over the terrain box {DEM_BBOX}; roads over the city box {BBOX}.")
    print(json.dumps(counts, indent=1))


if __name__ == "__main__":
    main()
