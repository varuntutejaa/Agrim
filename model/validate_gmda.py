"""Compare Agrim's flow paths and drained areas with GMDA OneMap's natural flow direction.

Run from the repo root (after pipeline.fetch_gmda and pipeline.terrain_metrics):
    python -m model.validate_gmda

Reads data/external/gmda/ (gitignored raw GMDA files) and writes only derived
numbers to docs/VALIDATION_GMDA.md, with attribution.

Checks
  1. Per hotspot: nearest GMDA stream segment, its drain_area next to Agrim's
     drained area at the same spot, and whether the two flow directions agree
     (angle between GMDA's segment and Agrim's first ~300 m of flow path).
  2. Whole network: share of GMDA stream length that lies within 60 m of an
     Agrim flow line (>= 0.1 km2 drains through), and the reverse.
  3. Watersheds: does any Agrim hotspot-to-hotspot link cross a GMDA watershed?
  4. Which way GMDA's lines are drawn: for segments that join end to start,
     does drained area grow downstream? (Tells us whether geometry runs downstream.)

GMDA's layer looks derived from a DEM too (stream_id, in_flow, out_flow,
drain_area are the usual hydrology-tool fields), so agreement means two
models agree, not that either is ground truth.
"""
import json
import math
import re

import numpy as np
import rasterio
from rasterio.features import rasterize
from scipy.ndimage import distance_transform_edt
from shapely.geometry import Point, shape
from shapely.ops import transform as shp_transform
from shapely.strtree import STRtree

from pipeline import raster_grid as g
from pipeline.build_network import _lonlat_to_utm, load_hotspots
from pipeline.config import DATA_DIR, NETWORK_DIR, ROOT
from pipeline.terrain_metrics import TERRAIN_DIR, downstream_index, snap_max_acc, trace

GMDA = DATA_DIR / "external" / "gmda"
DOC = ROOT / "docs" / "VALIDATION_GMDA.md"
NEAR_M = 60
DIR_STEPS = 10           # ~300 m of Agrim flow path for the direction
AGREE_DEG = 45


def area_km2(s) -> float | None:
    m = re.match(r"\s*([0-9.]+)\s*sq\s*km", str(s or ""), re.I)
    return float(m.group(1)) if m else None


def bearing(dx, dy) -> float:
    return math.degrees(math.atan2(dx, dy)) % 360


def angle_diff(a, b) -> float:
    d = abs(a - b) % 360
    return min(d, 360 - d)


def main():
    flow_path = GMDA / "flood_survey_2_Natural_Flow_Direction.geojson"
    if not flow_path.exists():
        raise SystemExit("No GMDA flow layer: run python -m pipeline.fetch_gmda first.")
    fc = json.loads(flow_path.read_text())
    segs = []
    for f in fc["features"]:
        if not f.get("geometry"):
            continue
        ln = shp_transform(_lonlat_to_utm, shape(f["geometry"]))
        segs.append({"geom": ln, "area": area_km2(f["properties"].get("drain_area")),
                     "id": f["properties"].get("stream_id"), "in": f["properties"].get("in_flow"),
                     "out": f["properties"].get("out_flow")})
    tree = STRtree([s["geom"] for s in segs])

    # 4. Direction of digitising: where one segment's end meets another's start, does area grow?
    starts = {}
    for i, s in enumerate(segs):
        x, y = s["geom"].coords[0]
        starts.setdefault((round(x), round(y)), []).append(i)
    grow = shrink = 0
    for s in segs:
        x, y = s["geom"].coords[-1]
        for j in starts.get((round(x), round(y)), []):
            a, b = s["area"], segs[j]["area"]
            if a is not None and b is not None and segs[j] is not s:
                grow += b >= a
                shrink += b < a
    downstream_drawn = grow > shrink

    with rasterio.open(TERRAIN_DIR / "acc_km2.tif") as src:
        acc = src.read(1)
    fdir_path = TERRAIN_DIR / "fdir.tif"
    if not fdir_path.exists():
        raise SystemExit("data/dem/terrain/fdir.tif missing: re-run python -m pipeline.terrain_metrics")
    with rasterio.open(fdir_path) as src:
        fdir = src.read(1)
    down, _ = downstream_index(fdir)

    # 1. Per hotspot.
    rows = []
    for h in load_hotspots():
        pr, pc = g.lonlat_to_rowcol(float(h["lon"]), float(h["lat"]))
        r, c = snap_max_acc(pr, pc, acc)
        x, y = g.TRANSFORM * (c + 0.5, r + 0.5)
        p = Point(x, y)
        i = int(tree.nearest(p))
        s = segs[i]
        dist = s["geom"].distance(p)
        # GMDA direction: along the segment near the point.
        t = s["geom"].project(p)
        a, b = s["geom"].interpolate(max(t - 60, 0)), s["geom"].interpolate(min(t + 60, s["geom"].length))
        gb = bearing(b.x - a.x, b.y - a.y) if downstream_drawn else bearing(a.x - b.x, a.y - b.y)
        path = trace(down, r * g.WIDTH + c)[: DIR_STEPS + 1]
        pr2, pc2 = divmod(path[-1], g.WIDTH)
        x2, y2 = g.TRANSFORM * (pc2 + 0.5, pr2 + 0.5)
        ab = bearing(x2 - x, y2 - y) if len(path) > 1 else float("nan")
        diff = angle_diff(gb, ab) if not math.isnan(ab) else float("nan")
        rows.append({"name": h["name"], "dist_m": round(dist), "gmda_km2": s["area"],
                     "agrim_km2": round(float(acc[r, c]), 3), "angle": round(diff) if not math.isnan(diff) else None,
                     "agree": (diff <= AGREE_DEG) if not math.isnan(diff) and dist <= 150 else None})

    # 2. Network overlap, measured on the 30 m grid.
    agrim_lines = acc >= 0.1
    gm_mask = rasterize(((s["geom"], 1) for s in segs), out_shape=acc.shape, transform=g.TRANSFORM,
                        all_touched=True, dtype="uint8").astype(bool)
    d_to_agrim = distance_transform_edt(~agrim_lines) * 30
    d_to_gmda = distance_transform_edt(~gm_mask) * 30
    share_gmda_near_agrim = float((d_to_agrim[gm_mask] <= NEAR_M).mean())
    # Agrim flow lines inside the area GMDA covers (within 2 km of any GMDA line).
    covered = d_to_gmda <= 2000
    share_agrim_near_gmda = float((d_to_gmda[agrim_lines & covered] <= NEAR_M).mean())

    # 3. Watersheds vs Agrim links.
    ws = json.loads((GMDA / "flood_survey_2_Watershed_Gurugram.geojson").read_text())["features"]
    ws_geoms = [shp_transform(_lonlat_to_utm, shape(f["geometry"])) for f in ws if f.get("geometry")]
    net = json.loads((NETWORK_DIR / "network.json").read_text())
    nodes = {f["properties"]["id"]: f for f in net["nodes"]["features"]}

    def which_ws(lon, lat):
        p = Point(*_lonlat_to_utm(lon, lat))
        for k, wgeom in enumerate(ws_geoms):
            if wgeom.contains(p):
                return k
        return None
    link_rows = []
    for e in net["edges"]["features"]:
        pa = e["properties"]
        if pa.get("kind") != "hotspot":
            continue
        a, b = nodes.get(pa["from"]), nodes.get(pa["to"])
        if not a or not b:
            continue
        wa = which_ws(*a["geometry"]["coordinates"])
        wb = which_ws(*b["geometry"]["coordinates"])
        link_rows.append((a["properties"]["name"], b["properties"]["name"], wa, wb))

    # Write the doc.
    near = [r for r in rows if r["dist_m"] <= 150]
    agree = [r for r in near if r["agree"]]
    L = ["# Validation against GMDA OneMap\n",
         "Source: Gurugram Metropolitan Development Authority (GMDA) OneMap, service `flood_survey_2` "
         "(layers Natural_Flow_Direction, 4,701 stream segments; Watershed_Gurugram, 10 watersheds), "
         "https://onemapdepts.gmda.gov.in/server/rest/services/flood_survey_2/MapServer. Downloaded by "
         "`python -m pipeline.fetch_gmda`; raw files are kept out of the repository (licence not stated). "
         "Generated by `python -m model.validate_gmda`.\n",
         "**Read this first.** GMDA's stream layer carries the fields a DEM hydrology tool produces "
         "(stream_id, in_flow, out_flow, drain_area), so it is most likely a model of the terrain too, not a "
         "survey of real drains. Where Agrim and GMDA agree, two models agree; that is a consistency check, "
         "not proof that either is right.\n",
         f"How GMDA's lines are drawn: where one segment ends and another starts, drained area grows in "
         f"{grow} cases and shrinks in {shrink}, so the geometry runs "
         f"{'downstream' if downstream_drawn else 'upstream'}; directions below use that.\n",
         "## 1. Hotspot by hotspot\n",
         f"Nearest GMDA segment to Agrim's snapped point; direction compared over Agrim's first ~{DIR_STEPS * 30} m "
         f"of flow path (agree = within {AGREE_DEG}°, only where GMDA's segment is within 150 m).\n",
         "| Hotspot | Distance to GMDA line | GMDA drain_area | Agrim drained area | Direction difference | Agree? |",
         "|---|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: r["dist_m"]):
        ag = "-" if r["agree"] is None else ("yes" if r["agree"] else "no")
        L.append(f"| {r['name']} | {r['dist_m']} m | {r['gmda_km2'] if r['gmda_km2'] is not None else '-'} km² | "
                 f"{r['agrim_km2']} km² | {r['angle'] if r['angle'] is not None else '-'}° | {ag} |")
    ratio = [r["agrim_km2"] / r["gmda_km2"] for r in near if r["gmda_km2"]]
    L += ["",
          f"- {len(near)} of {len(rows)} hotspots have a GMDA line within 150 m; direction agrees for "
          f"{len(agree)} of those {len(near)}.",
          f"- Drained area, Agrim ÷ GMDA, at those spots: median {np.median(ratio):.2f} "
          f"(range {min(ratio):.2f} to {max(ratio):.2f})." if ratio else "- No drained areas to compare.",
          "",
          "## 2. The two networks as a whole\n",
          f"- {share_gmda_near_agrim:.0%} of GMDA's stream length lies within {NEAR_M} m of an Agrim flow line "
          f"(≥ 0.1 km² draining through).",
          f"- {share_agrim_near_gmda:.0%} of Agrim's flow-line length inside GMDA's coverage lies within {NEAR_M} m "
          f"of a GMDA line.",
          "",
          "## 3. Hotspot links and GMDA watersheds\n",
          "| From | To | GMDA watershed (from → to) | Same? |", "|---|---|---|---|"]
    for a, b, wa, wb in link_rows:
        same = "outside GMDA coverage" if wa is None or wb is None else ("yes" if wa == wb else "**no**")
        L.append(f"| {a} | {b} | {wa if wa is not None else '-'} → {wb if wb is not None else '-'} | {same} |")
    L += ["",
          "## Summary\n",
          "- Where they agree: see the 'yes' rows above; a link inside one GMDA watershed and a matching "
          "direction is two independent terrain models telling the same story.",
          "- Where they don't, the likely reasons: different elevation data and cell size; Agrim burns OpenStreetMap "
          "drains and culverts into the ground, GMDA's method isn't documented; pins can be up to 150 m off; "
          "and at junctions a 30 m grid can send water down either road.",
          "- What this cannot tell us: whether real drains carry the water this way. Only MCG/GMDA's surveyed storm-drain "
          "alignments, or field checks, can."]
    DOC.write_text("\n".join(L) + "\n")
    print(f"near {len(near)}/{len(rows)}, agree {len(agree)}; GMDA near Agrim {share_gmda_near_agrim:.0%}; "
          f"Agrim near GMDA {share_agrim_near_gmda:.0%}; downstream-drawn {downstream_drawn} ({grow}/{shrink}); links {len(link_rows)}")


if __name__ == "__main__":
    main()
