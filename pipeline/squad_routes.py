"""Road routes from each pump-squad base to each hotspot, for the Map's simulator mode.

Run from the repo root (after pipeline.fetch_osm_extended, which saves data/osm/roads.geojson):
    python -m pipeline.squad_routes

How: the OpenStreetMap road network (motorways down to service roads) becomes a
graph; each base and each hotspot snaps to the nearest road point; Dijkstra
gives the shortest road path from every base to every hotspot.

Stated simplifications (shown in the app):
  - one-way rules, turn restrictions and road closures are not applied;
  - travel time assumes an average of SPEED_KMH in monsoon traffic;
  - the bases are ILLUSTRATIVE (data/synthetic/squad_bases.geojson): public
    buildings standing in for MCG's real pump depots, which aren't published.

Writes web/public/layers/squad_routes.json (small, static; the site picks the
routes for the hotspots a simulated storm puts at highest risk).
"""
import csv
import json
import math

import networkx as nx
import numpy as np
from scipy.spatial import cKDTree
from shapely.geometry import LineString

from pipeline.build_network import _lonlat_to_utm
from pipeline.config import DATA_DIR, HOTSPOTS_CSV, OSM_DIR, ROOT
from pipeline import raster_grid as g

BASES = DATA_DIR / "synthetic" / "squad_bases.geojson"
ROADS = OSM_DIR / "roads.geojson"
OUT = ROOT / "web" / "public" / "layers" / "squad_routes.json"
SPEED_KMH = 20
SIMPLIFY_M = 8


def build_graph():
    fc = json.loads(ROADS.read_text())
    G = nx.Graph()
    xy = {}
    for f in fc["features"]:
        pts = [(round(x, 6), round(y, 6)) for x, y in f["geometry"]["coordinates"]]
        for a, b in zip(pts, pts[1:]):
            if a == b:
                continue
            for p in (a, b):
                if p not in xy:
                    xy[p] = _lonlat_to_utm(*p)
            (x1, y1), (x2, y2) = xy[a], xy[b]
            d = math.hypot(x2 - x1, y2 - y1)
            if not G.has_edge(a, b) or G[a][b]["m"] > d:
                G.add_edge(a, b, m=d)
    main = max(nx.connected_components(G), key=len)
    G = G.subgraph(main).copy()
    nodes = list(G.nodes)
    tree = cKDTree(np.array([xy[n] for n in nodes]))
    return G, nodes, tree, xy


def snap(lon, lat, nodes, tree):
    d, i = tree.query(_lonlat_to_utm(lon, lat))
    return nodes[int(i)], float(d)


def main():
    G, nodes, tree, xy = build_graph()
    bases = [{"id": f["properties"]["id"], "name": f["properties"]["name"], "osm": f["properties"].get("osm", ""),
              "lon": f["geometry"]["coordinates"][0], "lat": f["geometry"]["coordinates"][1]}
             for f in json.loads(BASES.read_text())["features"]]
    with HOTSPOTS_CSV.open(newline="") as f:
        hotspots = [h for h in csv.DictReader(f) if h["lat"] and h["lon"]]
    targets = {h["id"]: snap(float(h["lon"]), float(h["lat"]), nodes, tree) for h in hotspots}
    routes = {}
    for b in bases:
        src, src_d = snap(b["lon"], b["lat"], nodes, tree)
        b["snap_m"] = round(src_d)
        dist, paths = nx.single_source_dijkstra(G, src, weight="m")
        routes[b["id"]] = {}
        for hid, (node, snap_d) in targets.items():
            if node not in paths:
                continue
            path = paths[node]
            line = LineString([xy[p] for p in path]) if len(path) > 1 else LineString([xy[path[0]], xy[path[0]]])
            simple = line.simplify(SIMPLIFY_M)
            coords = [[round(c, 5) for c in g.utm_to_lonlat(x, y)] for x, y in simple.coords]
            km = (dist[node] + src_d + snap_d) / 1000
            routes[b["id"]][hid] = {"km": round(km, 2), "min": round(km / SPEED_KMH * 60), "coords": coords}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "meta": {"speed_kmh": SPEED_KMH, "illustrative_bases": True,
                 "note": (f"Shortest road path on OpenStreetMap roads; one-way rules and closures not applied; "
                          f"time at an assumed {SPEED_KMH} km/h average in monsoon traffic. Bases are illustrative "
                          f"stand-ins for MCG's pump depots, which aren't published."),
                 "roads": "© OpenStreetMap contributors, ODbL", "graph_nodes": G.number_of_nodes()},
        "bases": bases, "routes": routes}, separators=(",", ":")))
    n = sum(len(v) for v in routes.values())
    print(f"{len(bases)} bases x {len(targets)} hotspots: {n} routes -> {OUT} ({OUT.stat().st_size / 1024:.0f} KB); "
          f"graph {G.number_of_nodes():,} nodes")
    for b in bases:
        km = [r["km"] for r in routes[b["id"]].values()]
        print(f"  {b['id']} {b['name']:<28} snapped {b['snap_m']} m; routes {min(km):.1f}-{max(km):.1f} km")


if __name__ == "__main__":
    main()
