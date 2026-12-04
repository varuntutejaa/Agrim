"""X-factor: how prone a place is to waterlogging from its ground alone (0-100).

Run from the repo root (after pipeline.terrain_metrics):
    python -m model.x_factor

X-factor = sum of components, each scaled 0-1, times its weight, plus two flags:

  relative depth     20  how far below its surroundings (mean of 250 m, 500 m, 1 km)
  sink depth         15  how deep water ponds before it can flow out
  catchment (log)    15  how much land drains through it
  wetness (TWI)      10  much water arriving, flat ground: water lingers
  height above drain 10  low = floods first (inverted)
  network position   10  listed hotspots draining through it, and a flat path out of the city
  concrete upstream  10  built-up share of the land draining to it
  lost water body     5  a 1984 pond or lake, built over by 2021, within 100 m
  few mapped drains   5  less than 2 km of mapped drain within 500 m
  + underpass within 100 m: +15;  highway service lane within 50 m: +5;  capped at 100

SCALING. A component is scaled against the rest of the city, not against
flood reports: 0 = as low as the bottom 5% of city cells, 1 = as high as
the top 5% (direction flipped where lower is worse). Nothing here is fitted
to floods.

GRID. 100 m cells over the city box. Each cell takes the strongest 30 m value
inside it for features that sit on a line or in a pit (catchment, wetness,
sink, height above drain, network, lost water, flags) and the mean for area
features (relative depth, concrete upstream, drain density). Cells with no
mapped road and little built-up land (< 20%) are masked, so empty fields
don't top the list.

Writes
  data/network/x_factor_hotspots.csv     every listed hotspot, all components
  data/network/x_factor_candidates.csv   20 high-X places NOT on our list (model output)
  data/dem/terrain/x_factor_grid.tif     the 100 m grid (gitignored, regenerated)
  web/public/layers/x_factor.png + .json map overlay for the website
  docs/img/x_factor_map.png              map for the deck
"""
import csv
import json
import math

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.transform import from_origin
from rasterio.warp import reproject
from scipy.ndimage import distance_transform_edt
from shapely.geometry import shape

from pipeline import raster_grid as g
from pipeline.build_network import _lonlat_to_utm, load_hotspots, shp_transform
from pipeline.config import BBOX, BUILTUP_TIF, DATA_DIR, LANDCOVER_DIR, NETWORK_DIR, OSM_DIR, ROOT
from pipeline.terrain_metrics import SNAP_M, TERRAIN_DIR, snap_max_acc

# Starting values, to be fitted by backtest once there are enough checked flood
# and no-flood records. They are the team's judgement, not findings.
WEIGHTS = {
    "relative_depth": 20, "sink_depth": 15, "catchment": 15, "wetness": 10, "height_above_drain": 10,
    "network_position": 10, "concrete_upstream": 10, "lost_water": 5, "few_drains": 5,
}
FLAGS = {"underpass_100m": 15, "service_lane_50m": 5}
GRID_M = 100
P_LO, P_HI = 5, 95
MASK_BUILT = 0.2
DRAINS_ENOUGH_KM = 2.0
LOST_NEAR_M, UNDERPASS_NEAR_M, SERVICE_NEAR_M = 100, 100, 50
N_CANDIDATES, CANDIDATE_SPACING_M = 20, 500

OUT_HOTSPOTS = NETWORK_DIR / "x_factor_hotspots.csv"
OUT_CANDIDATES = NETWORK_DIR / "x_factor_candidates.csv"
OUT_GRID = TERRAIN_DIR / "x_factor_grid.tif"
WEB_DIR = ROOT / "web" / "public" / "layers"
DECK_PNG = ROOT / "docs" / "img" / "x_factor_map.png"

# Plain words for each component (for the hotspot card and the tables).
def _km2(v: float) -> str:
    return f"{v:.1f} km²" if v >= 1 else f"{v * 100:.0f} hectares" if v >= 0.01 else f"{v * 1e4:,.0f} m²"


def words(name: str, raw: dict) -> str:
    return {
        "relative_depth": f"{abs(raw['rel_depth_m']):.1f} m {'below' if raw['rel_depth_m'] < 0 else 'above'} its surroundings",
        "sink_depth": f"water can pond {raw['sink_depth_m']:.1f} m deep",
        "catchment": f"{_km2(raw['catchment_km2'])} drains here",
        "wetness": f"wetness index {raw['twi']:.0f} (water arrives, ground is flat)",
        "height_above_drain": ("on a drain line" if raw["hand_m"] < 0.1
                               else f"{raw['hand_m']:.1f} m above the nearest drain line"),
        "network_position": f"{raw['hotspots_through']} listed hotspot(s) drain through it; path out falls {raw['exit_gradient_m_per_km']:.2f} m per km",
        "concrete_upstream": f"{raw['builtup_catch']:.0%} of the land draining here is built up",
        "lost_water": "a pond or lake from 1984 was built over nearby",
        "few_drains": f"{raw['drain_km_500m']:.1f} km of mapped drain within 500 m",
        "underpass_100m": "underpass within 100 m",
        "service_lane_50m": "highway service lane within 50 m",
    }[name]


def read(name: str) -> np.ndarray:
    with rasterio.open(TERRAIN_DIR / f"{name}.tif") as src:
        return src.read(1).astype(np.float32)


def lines_raster(path, key=None) -> np.ndarray:
    if not path.exists():
        return np.zeros((g.HEIGHT, g.WIDTH), bool)
    fc = json.loads(path.read_text())
    geoms = [shp_transform(_lonlat_to_utm, shape(f["geometry"])) for f in fc["features"] if key is None or key(f)]
    if not geoms:
        return np.zeros((g.HEIGHT, g.WIDTH), bool)
    return rasterize(((x, 1) for x in geoms), out_shape=(g.HEIGHT, g.WIDTH), transform=g.TRANSFORM,
                     all_touched=True, dtype="uint8").astype(bool)


def dist_m(mask: np.ndarray) -> np.ndarray:
    return (distance_transform_edt(~mask) * 30).astype(np.float32) if mask.any() else np.full(mask.shape, 1e9, np.float32)


def grid100():
    south, west, north, east = BBOX
    xs, ys = zip(*(_lonlat_to_utm(lon, lat) for lon in (west, east) for lat in (south, north)))
    x0 = math.floor(min(xs) / GRID_M) * GRID_M
    y1 = math.ceil(max(ys) / GRID_M) * GRID_M
    w = math.ceil((max(xs) - x0) / GRID_M)
    h = math.ceil((y1 - min(ys)) / GRID_M)
    return from_origin(x0, y1, GRID_M, GRID_M), w, h


def to100(arr, how, tr, w, h):
    out = np.zeros((h, w), np.float32)
    reproject(arr.astype(np.float32), out, src_transform=g.TRANSFORM, src_crs=g.CRS, dst_transform=tr,
              dst_crs=g.CRS, resampling=how)
    return out


def main():
    raw = {
        "rel_depth_m": (read("rel_depth_250") + read("rel_depth_500") + read("rel_depth_1000")) / 3,
        "sink_depth_m": read("sink_depth"),
        "catchment_km2": read("acc_km2"),
        "twi": read("twi"),
        "hand_m": read("hand"),
        "hotspots_through": read("hotspots_through"),
        "builtup_catch": read("builtup_catch"),
        "drain_km_500m": read("drain_km_500"),
    }
    exit_km, exit_drop = read("exit_km"), read("exit_drop_m")
    raw["exit_gradient_m_per_km"] = np.where(exit_km > 0.5, exit_drop / np.maximum(exit_km, 0.5), 5.0).astype(np.float32)
    with rasterio.open(BUILTUP_TIF) as src:
        built = src.read(1)
    with rasterio.open(LANDCOVER_DIR / "gsw_transitions_utm30.tif") as src:
        trans = src.read(1)
    lost = np.isin(trans, (3, 6)) & (built >= 0.5)
    roads = lines_raster(OSM_DIR / "roads.geojson")
    under = lines_raster(NETWORK_DIR / "osm_underpasses.geojson")
    service = lines_raster(NETWORK_DIR / "osm_service_lanes.geojson")
    d_lost, d_under, d_service = dist_m(lost), dist_m(under), dist_m(service)
    mask30 = roads | (built >= MASK_BUILT)

    # The city window of the 30 m grid, for the percentile scaling.
    tr, gw, gh = grid100()
    x0, y1 = tr.c, tr.f
    c0, r0 = ~g.TRANSFORM * (x0, y1)
    c1, r1 = ~g.TRANSFORM * (x0 + gw * GRID_M, y1 - gh * GRID_M)
    city = np.zeros_like(mask30)
    city[int(r0):int(r1), int(c0):int(c1)] = True
    sample = city & mask30

    def scaled(v, flip=False, log=False):
        x = np.log10(np.maximum(v, 1e-4)) if log else v
        lo, hi = np.percentile(x[sample], [P_LO, P_HI])
        s = np.clip((x - lo) / (hi - lo), 0, 1) if hi > lo else np.zeros_like(x)
        return (1 - s if flip else s).astype(np.float32), (float(lo), float(hi))

    comps, ranges = {}, {}
    comps["relative_depth"], ranges["relative_depth"] = scaled(raw["rel_depth_m"], flip=True)
    comps["sink_depth"], ranges["sink_depth"] = scaled(raw["sink_depth_m"])
    comps["catchment"], ranges["catchment"] = scaled(raw["catchment_km2"], log=True)
    comps["wetness"], ranges["wetness"] = scaled(raw["twi"])
    comps["height_above_drain"], ranges["height_above_drain"] = scaled(raw["hand_m"], flip=True)
    up, ranges["network_upstream"] = scaled(raw["hotspots_through"])
    flat, ranges["network_exit_gradient"] = scaled(raw["exit_gradient_m_per_km"], flip=True)
    comps["network_position"] = 0.5 * up + 0.5 * flat
    comps["concrete_upstream"], ranges["concrete_upstream"] = scaled(raw["builtup_catch"])
    comps["lost_water"] = (d_lost <= LOST_NEAR_M).astype(np.float32)
    comps["few_drains"] = np.clip(1 - raw["drain_km_500m"] / DRAINS_ENOUGH_KM, 0, 1).astype(np.float32)
    flags = {"underpass_100m": (d_under <= UNDERPASS_NEAR_M).astype(np.float32),
             "service_lane_50m": (d_service <= SERVICE_NEAR_M).astype(np.float32)}

    def total(c, f, cap=True):
        x = sum(WEIGHTS[k] * c[k] for k in WEIGHTS) + sum(FLAGS[k] * f[k] for k in FLAGS)
        return np.minimum(x, 100) if cap else x

    # ---- 100 m grid -------------------------------------------------------------
    MAXED = {"sink_depth", "catchment", "wetness", "height_above_drain", "network_position", "lost_water"}
    c100 = {k: to100(v, Resampling.max if k in MAXED else Resampling.average, tr, gw, gh) for k, v in comps.items()}
    f100 = {k: to100(v, Resampling.max, tr, gw, gh) for k, v in flags.items()}
    m100 = to100(mask30.astype(np.float32), Resampling.max, tr, gw, gh) > 0
    x30 = np.where(mask30, total(comps, flags, cap=False), np.nan).astype(np.float32)   # for wording only
    x100 = np.where(m100, total(c100, f100), np.nan).astype(np.float32)
    # Uncapped total: only to order places that all reach the cap of 100.
    u100 = np.where(m100, total(c100, f100, cap=False), np.nan).astype(np.float32)
    OUT_GRID.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(OUT_GRID, "w", driver="GTiff", width=gw, height=gh, count=1, dtype="float32", crs=g.CRS,
                       transform=tr, nodata=np.nan, compress="deflate") as dst:
        dst.write(x100, 1)
    valid = x100[np.isfinite(x100)]

    def pct_of(v):
        return round(float((valid < v).mean() * 100), 1)

    # ---- hotspots ---------------------------------------------------------------
    hotspots = load_hotspots()
    acc = raw["catchment_km2"]
    rows = []
    for h in hotspots:
        pr, pc = g.lonlat_to_rowcol(float(h["lon"]), float(h["lat"]))
        r, c = snap_max_acc(pr, pc, acc)
        comp = {k: float(v[r, c]) for k, v in comps.items()}
        flg = {k: float(v[pr, pc]) for k, v in flags.items()}      # flags at the reported spot
        x = float(min(100, sum(WEIGHTS[k] * comp[k] for k in WEIGHTS) + sum(FLAGS[k] * flg[k] for k in FLAGS)))
        rv = {k: float(v[r, c]) for k, v in raw.items()}
        rv["hotspots_through"] = int(rv["hotspots_through"])
        pts = {k: WEIGHTS[k] * comp[k] for k in WEIGHTS} | {k: FLAGS[k] * flg[k] for k in FLAGS}
        top = sorted((k for k in pts if pts[k] > 0), key=lambda k: -pts[k])[:3]
        # Grid cell containing the snapped point, for comparison with the city.
        ux, uy = g.TRANSFORM * (c + 0.5, r + 0.5)
        gc, gr = ~tr * (ux, uy)
        cell_x = float(x100[int(gr), int(gc)]) if 0 <= int(gr) < gh and 0 <= int(gc) < gw else float("nan")
        rows.append({
            "id": h["id"], "name": h["name"], "x_factor": round(x, 1),
            "grid_cell_x": round(cell_x, 1) if math.isfinite(cell_x) else "",
            "city_percentile": pct_of(cell_x) if math.isfinite(cell_x) else "",
            "top3": "; ".join(words(k, rv) for k in top),
            **{f"pts_{k}": round(v, 1) for k, v in pts.items()},
            **{f"raw_{k}": round(v, 3) if isinstance(v, float) else v for k, v in rv.items()},
            "snap_dist_m": round(30 * math.hypot(r - pr, c - pc)),
        })
    rows.sort(key=lambda r: -r["x_factor"])
    with OUT_HOTSPOTS.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    # ---- possible unlisted hotspots (model output) ------------------------------
    hot_xy = [_lonlat_to_utm(float(h["lon"]), float(h["lat"])) for h in hotspots]
    road_names = []
    rp = OSM_DIR / "roads.geojson"
    if rp.exists():
        for f in json.loads(rp.read_text())["features"]:
            if f["properties"].get("name"):
                road_names.append((shp_transform(_lonlat_to_utm, shape(f["geometry"])), f["properties"]["name"]))
    from shapely.strtree import STRtree
    from shapely.geometry import Point
    tree = STRtree([gm for gm, _ in road_names]) if road_names else None
    order = np.argsort(-np.nan_to_num(u100, nan=-1).ravel())
    picked = []
    for idx in order:
        if len(picked) >= N_CANDIDATES:
            break
        rr, cc = divmod(int(idx), gw)
        if not np.isfinite(x100[rr, cc]):
            break
        ux, uy = tr * (cc + 0.5, rr + 0.5)
        if any(math.hypot(ux - hx, uy - hy) < CANDIDATE_SPACING_M for hx, hy in hot_xy):
            continue
        if any(math.hypot(ux - p["_x"], uy - p["_y"]) < CANDIDATE_SPACING_M for p in picked):
            continue
        lon, lat = g.utm_to_lonlat(ux, uy)
        near = ""
        if tree is not None:
            i = tree.nearest(Point(ux, uy))
            gm, nm = road_names[int(i)]
            if gm.distance(Point(ux, uy)) <= 150:
                near = nm
        # Words from the strongest 30 m cell inside this 100 m cell (the one that drives the score).
        cx0, cy1 = tr * (cc, rr)
        a0, b0 = ~g.TRANSFORM * (cx0, cy1)
        a1, b1 = ~g.TRANSFORM * (cx0 + GRID_M, cy1 - GRID_M)
        r0_, r1_, c0_, c1_ = int(b0), max(int(math.ceil(b1)), int(b0) + 1), int(a0), max(int(math.ceil(a1)), int(a0) + 1)
        win = x30[r0_:r1_, c0_:c1_]
        dr, dc = np.unravel_index(int(np.nanargmax(win)), win.shape) if np.isfinite(win).any() else (0, 0)
        r30, c30 = r0_ + int(dr), c0_ + int(dc)
        rv = {k: float(v[r30, c30]) for k, v in raw.items()}
        rv["hotspots_through"] = int(rv["hotspots_through"])
        pts = {k: round(WEIGHTS[k] * float(c100[k][rr, cc]), 1) for k in WEIGHTS} | \
              {k: round(FLAGS[k] * float(f100[k][rr, cc]), 1) for k in FLAGS}
        top = sorted((k for k in pts if pts[k] > 0), key=lambda k: -pts[k])[:3]
        picked.append({"_x": ux, "_y": uy, "rank": len(picked) + 1, "x_factor": round(float(x100[rr, cc]), 1),
                       "uncapped": round(float(u100[rr, cc]), 1),
                       "lat": round(lat, 5), "lon": round(lon, 5), "nearest_named_road_150m": near,
                       "top3": "; ".join(words(k, rv) for k in top),
                       **{f"pts_{k}": v for k, v in pts.items()},
                       "note": "Model output from ground data only; not a reported flood spot"})
    with OUT_CANDIDATES.open("w", newline="") as f:
        fields = [k for k in picked[0] if not k.startswith("_")] if picked else ["rank"]
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(picked)

    # ---- web overlay and deck map -------------------------------------------------
    write_overlay(x100, tr, gw, gh)
    write_deck_png(x100, tr, gw, gh, rows, picked)

    meta = {"weights": WEIGHTS, "flags": FLAGS, "scaling_percentiles": [P_LO, P_HI],
            "scaling_ranges": {k: [round(a, 3), round(b, 3)] for k, (a, b) in ranges.items()},
            "grid_m": GRID_M, "cells": int(np.isfinite(x100).sum()),
            "city_x_percentiles": {p: round(float(np.percentile(valid, p)), 1) for p in (10, 25, 50, 75, 90, 95, 99)}}
    ground = json.loads((TERRAIN_DIR / "meta.json").read_text())["ground_model"]
    meta["ground_model"] = ground
    (NETWORK_DIR / "x_factor_meta.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(meta["city_x_percentiles"]))
    print(f"Ground model: {ground}")
    for r in rows[:10]:
        print(f"  {r['x_factor']:5.1f}  (city pct {r['city_percentile']})  {r['name'][:30]:<30} {r['top3']}")


def corners_lonlat(tr, gw, gh):
    pts = [(0, 0), (gw, 0), (gw, gh), (0, gh)]
    return [list(map(lambda v: round(v, 6), g.utm_to_lonlat(*(tr * p)))) for p in pts]


# The map shows only the city's top quarter, so it doesn't paint "everywhere is risky":
# pale at the 75th percentile of city cells, deep red at the 99th.
DRAW_FROM_PCT, DEEP_AT_PCT = 75, 99


def colour(x: np.ndarray, lo: float, hi: float) -> np.ndarray:
    """X from `lo` (pale yellow) to `hi` (deep red); cells below `lo` and masked cells clear."""
    t = np.clip((np.nan_to_num(x, nan=0) - lo) / max(hi - lo, 1e-6), 0, 1)
    stops = np.array([[255, 237, 160], [254, 178, 76], [240, 59, 32], [165, 0, 38]], float)
    pos = t * (len(stops) - 1)
    i = np.minimum(pos.astype(int), len(stops) - 2)
    f = (pos - i)[..., None]
    rgb = stops[i] * (1 - f) + stops[i + 1] * f
    alpha = np.where(np.isfinite(x) & (np.nan_to_num(x) >= lo), 110 + 120 * t, 0)
    return np.dstack([rgb, alpha]).astype(np.uint8)


def write_overlay(x100, tr, gw, gh):
    from PIL import Image
    WEB_DIR.mkdir(parents=True, exist_ok=True)
    valid = x100[np.isfinite(x100)]
    lo, hi = (float(np.percentile(valid, p)) for p in (DRAW_FROM_PCT, DEEP_AT_PCT))
    Image.fromarray(colour(x100, lo, hi), "RGBA").save(WEB_DIR / "x_factor.png", optimize=True)
    (WEB_DIR / "x_factor.json").write_text(json.dumps({
        "coordinates": corners_lonlat(tr, gw, gh), "grid_m": GRID_M, "draw_from": round(lo, 1), "deep_at": round(hi, 1),
        "scale": f"Only the city's top quarter is drawn: pale = 75th percentile (X {lo:.0f}), deep red = 99th (X {hi:.0f})"}) + "\n")


def write_deck_png(x100, tr, gw, gh, rows, picked):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap
    DECK_PNG.parent.mkdir(parents=True, exist_ok=True)
    cmap = LinearSegmentedColormap.from_list("x", ["#ffeda0", "#feb24c", "#f03b20", "#a50026"])
    ext = (tr.c, tr.c + gw * GRID_M, tr.f - gh * GRID_M, tr.f)
    fig, ax = plt.subplots(figsize=(9, 9), dpi=150)
    ax.set_facecolor("#f4f6f8")
    valid = x100[np.isfinite(x100)]
    lo, hi = (float(np.percentile(valid, q)) for q in (DRAW_FROM_PCT, DEEP_AT_PCT))
    im = ax.imshow(np.where(x100 >= lo, x100, np.nan), extent=ext, cmap=cmap, vmin=lo, vmax=hi, interpolation="nearest")
    roads_path = OSM_DIR / "roads.geojson"
    if roads_path.exists():   # main roads for orientation
        for f in json.loads(roads_path.read_text())["features"]:
            if f["properties"].get("highway") in ("motorway", "trunk", "primary"):
                xs, ys = zip(*(_lonlat_to_utm(x, y) for x, y in f["geometry"]["coordinates"]))
                ax.plot(xs, ys, color="#9aa3af", lw=0.6, zorder=1)
    ax.set_xlim(ext[0], ext[1]); ax.set_ylim(ext[2], ext[3])
    hs = load_hotspots()
    xy = [_lonlat_to_utm(float(h["lon"]), float(h["lat"])) for h in hs]
    ax.scatter([p[0] for p in xy], [p[1] for p in xy], s=28, facecolor="#0b3d91", edgecolor="white", lw=1, zorder=3,
               label="Listed hotspots (19)")
    ax.scatter([p["_x"] for p in picked], [p["_y"] for p in picked], s=60, facecolor="none", edgecolor="#000",
               lw=1.4, zorder=3, label="High X-factor, not on our list (model output)")
    ax.set_xticks([]); ax.set_yticks([])
    ax.set_title("Agrim X-factor: ground-based waterlogging proneness, Gurugram (100 m cells)", fontsize=11)
    cb = fig.colorbar(im, ax=ax, shrink=0.6, pad=0.02)
    cb.set_label(f"X-factor; only the city's top quarter drawn (X >= {lo:.0f})")
    ax.legend(loc="upper left", fontsize=8, frameon=True)
    fig.text(0.5, 0.01, "Model output, not reported floods. Ground model and weights: docs/X_FACTOR.md.\n"
             "Data: Copernicus DEM / FABDEM, ESA WorldCover, JRC Global Surface Water, © OpenStreetMap contributors.",
             ha="center", va="bottom", fontsize=7)
    fig.tight_layout(rect=(0, 0.045, 1, 1))
    fig.savefig(DECK_PNG)
    plt.close(fig)


if __name__ == "__main__":
    main()
