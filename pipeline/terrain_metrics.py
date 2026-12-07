"""Terrain metrics for every 30 m cell and every hotspot (geography only, not a risk score).

Run from the repo root (after fetch_fabdem, fetch_landcover, fetch_gsw, fetch_osm_extended):
    python -m pipeline.terrain_metrics

Ground model: FABDEM (buildings and trees removed) if data/dem/fabdem_utm30.tif
exists; otherwise the Copernicus surface model with a simple building correction
(in mostly built-up cells, the lowest value within 150 m, i.e. the street
between buildings). The method used is written into the output.

Per 30 m cell (data/dem/terrain/*.tif, gitignored):
  rel_depth_250/500/1000  height minus the mean height of the surrounding
                          250 m / 500 m / 1 km square (negative = a dip)
  sink_depth              how deep water would pond before it can flow out
                          (depression-filled ground minus ground), m
  acc_km2                 area draining through the cell (D8, OSM drains and
                          culverts burned 5 m into the ground), km2
  hand                    height above the nearest drainage line, m
  slope                   tan(slope) at the cell; slope_up = mean over its upstream area
  twi                     topographic wetness index ln(a / tan b), a = drained
                          area per metre of contour, tan b floored at 0.001
  drain_km_500            km of mapped drain within the surrounding 500 m square
  builtup_catch           built-up share of the cell's upstream area
  exit_km, exit_drop_m    flow distance to where the water leaves the box, and
                          the fall in height along it
  hotspots_through        how many listed hotspots drain through the cell

Per hotspot (data/network/terrain_hotspots.csv, committed): the same values at
the hotspot, after snapping it to the highest-flow cell within 100 m (the
snap distance is recorded).
"""
import csv
import json
import math

import numpy as np
import rasterio
from rasterio.features import rasterize
from scipy.ndimage import minimum_filter, uniform_filter
from shapely.geometry import shape

from pipeline import raster_grid as g
from pipeline.build_network import DIRMAP, STEP, _lonlat_to_utm, as_raster, load_hotspots, route, shp_transform
from pipeline.config import BUILTUP_TIF, DEM_DIR, DEM_TIF, NETWORK_DIR

FABDEM_TIF = DEM_DIR / "fabdem_utm30.tif"
TERRAIN_DIR = DEM_DIR / "terrain"
HOTSPOTS_OUT = NETWORK_DIR / "terrain_hotspots.csv"
WATERWAYS = NETWORK_DIR / "osm_waterways.geojson"
NETWORK_JSON = NETWORK_DIR / "network.json"

BURN_DEPTH_M = 5.0
BURN_KINDS = {"drain", "ditch", "stream", "river"}   # plus culverts; not irrigation canals (raised on embankments)
CHANNEL_KM2 = 0.5          # "drainage line" for HAND: >= 0.5 km2 drains through, or a mapped drain
SNAP_M = 100
REL_SCALES_M = (250, 500, 1000)
DRAIN_WINDOW_M = 500
TANB_FLOOR = 0.001
BUILT_CORRECTION_MIN = 0.5  # fallback only: cells at least this built up take the lowest height
BUILT_CORRECTION_M = 60     # within +/- 60 m (a 150 m square), then a light 3x3 smoothing


def write(name: str, arr: np.ndarray, dtype="float32"):
    TERRAIN_DIR.mkdir(parents=True, exist_ok=True)
    with rasterio.open(TERRAIN_DIR / f"{name}.tif", "w", **g.profile(dtype, nodata=None)) as dst:
        dst.write(arr.astype(dtype), 1)


def ground_model(builtup: np.ndarray) -> tuple[np.ndarray, str]:
    if FABDEM_TIF.exists():
        with rasterio.open(FABDEM_TIF) as src:
            return src.read(1).astype(np.float32), "FABDEM V1-2 (buildings and forests removed)"
    with rasterio.open(DEM_TIF) as src:
        dem = src.read(1).astype(np.float32)
    k = BUILT_CORRECTION_M // 30 * 2 + 1
    low = uniform_filter(minimum_filter(dem, size=k, mode="nearest"), size=3, mode="nearest")
    corrected = np.where(builtup >= BUILT_CORRECTION_MIN, low, dem).astype(np.float32)
    return corrected, (f"Copernicus GLO-30 with a building correction: cells >= {BUILT_CORRECTION_MIN:.0%} built up "
                       f"take the lowest height within +/-{BUILT_CORRECTION_M} m, lightly smoothed (FABDEM unavailable)")


def drain_lines():
    fc = json.loads(WATERWAYS.read_text())
    burn, all_drains = [], []
    for f in fc["features"]:
        p = f["properties"]
        ln = shp_transform(_lonlat_to_utm, shape(f["geometry"]))
        if p["waterway"] != "canal" or p.get("culvert"):
            all_drains.append(ln)
        if p["waterway"] in BURN_KINDS or p.get("culvert"):
            burn.append(ln)
    return burn, all_drains


def raster_of(lines) -> np.ndarray:
    if not lines:
        return np.zeros((g.HEIGHT, g.WIDTH), bool)
    return rasterize(((ln, 1) for ln in lines), out_shape=(g.HEIGHT, g.WIDTH), transform=g.TRANSFORM,
                     all_touched=True, dtype="uint8").astype(bool)


def downstream_index(fdir: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Flat index of each cell's downstream neighbour (-1 = leaves the box / no outflow), and step length in m."""
    H, W = fdir.shape
    rows, cols = np.indices((H, W))
    down = np.full(H * W, -1, np.int64)
    step = np.zeros(H * W, np.float32)
    for code, (dr, dc) in STEP.items():
        m = fdir == code
        r2, c2 = rows[m] + dr, cols[m] + dc
        ok = (r2 >= 0) & (r2 < H) & (c2 >= 0) & (c2 < W)
        idx = np.flatnonzero(m.ravel())
        down[idx[ok]] = r2[ok] * W + c2[ok]
        step[idx] = 30 * (math.sqrt(2) if dr and dc else 1)
    return down, step


def to_exit(acc: np.ndarray, down: np.ndarray, step: np.ndarray, dem: np.ndarray):
    """Flow distance (km) and fall (m) from each cell to where its water leaves the box.

    Cells are visited from most to least upstream area: a cell's downstream
    neighbour always drains more, so it is already done when the cell is reached.
    """
    order = np.argsort(-acc.ravel(), kind="stable").tolist()
    d, st = down.tolist(), step.tolist()
    dist = [0.0] * len(d)
    exit_z = dem.ravel().astype(float).tolist()
    for i in order:
        j = d[i]
        if j >= 0:
            dist[i] = st[i] + dist[j]
            exit_z[i] = exit_z[j]
    dist_km = np.array(dist, np.float32).reshape(acc.shape) / 1000
    drop = dem - np.array(exit_z, np.float32).reshape(acc.shape)
    return dist_km, drop


def trace(down: np.ndarray, start: int, max_steps=40000) -> list[int]:
    path, i = [start], start
    for _ in range(max_steps):
        i = int(down[i])
        if i < 0:
            break
        path.append(i)
    return path


def snap_max_acc(row, col, acc):
    r = SNAP_M // 30
    best, br, bc = -1.0, row, col
    for dr in range(-r, r + 1):
        for dc in range(-r, r + 1):
            if dr * dr + dc * dc > r * r:
                continue
            rr, cc = row + dr, col + dc
            if 0 <= rr < g.HEIGHT and 0 <= cc < g.WIDTH and acc[rr, cc] > best:
                best, br, bc = float(acc[rr, cc]), rr, cc
    return br, bc


def main():
    from pysheds.grid import Grid  # slow import

    with rasterio.open(BUILTUP_TIF) as src:
        builtup = src.read(1).astype(np.float32)
    dem, dem_source = ground_model(builtup)
    print(f"Ground model: {dem_source}", flush=True)

    burn_lines, all_drains = drain_lines()
    burn_mask = raster_of(burn_lines)
    drain_mask = raster_of(all_drains)
    TERRAIN_DIR.mkdir(parents=True, exist_ok=True)
    ground_path, burned_path = TERRAIN_DIR / "ground.tif", TERRAIN_DIR / "ground_burned.tif"
    write("ground", dem)
    write("ground_burned", np.where(burn_mask, dem - BURN_DEPTH_M, dem))

    print("Routing flow (a minute or two) ...", flush=True)
    grid, fdir_r, acc_r = route(burned_path)
    fdir = np.asarray(fdir_r)
    acc = np.asarray(acc_r).astype(np.float64)
    acc_km2 = (acc * g.CELL_AREA_KM2).astype(np.float32)

    # Sink depth on the unburned ground: how deep water ponds before it can leave.
    ground_r = grid.read_raster(str(ground_path))
    ground64 = as_raster(np.asarray(ground_r, dtype=np.float64), ground_r)
    filled = np.asarray(grid.fill_depressions(grid.fill_pits(ground64)))
    sink = np.clip(filled - dem, 0, None).astype(np.float32)

    rel = {s: dem - uniform_filter(dem, size=s // 30 * 2 + 1, mode="nearest") for s in REL_SCALES_M}

    gy, gx = np.gradient(dem.astype(np.float64), 30.0)
    tanb = np.hypot(gx, gy)
    slope_up = np.asarray(grid.accumulation(fdir_r, weights=as_raster(tanb, fdir_r), dirmap=DIRMAP)) / acc
    builtup_catch = np.asarray(grid.accumulation(fdir_r, weights=as_raster(builtup.astype(np.float64), fdir_r),
                                                 dirmap=DIRMAP)) / acc
    twi = np.log((acc * 30.0) / np.maximum(tanb, TANB_FLOOR)).astype(np.float32)

    channels = (acc_km2 >= CHANNEL_KM2) | burn_mask
    # Negative in a dip (lower than the drain it empties into); the dip itself is measured by sink depth.
    hand = np.clip(np.asarray(grid.compute_hand(fdir_r, ground_r, as_raster(channels, fdir_r), dirmap=DIRMAP)),
                   0, None).astype(np.float32)

    k = DRAIN_WINDOW_M // 30 * 2 + 1
    drain_km = (uniform_filter(drain_mask.astype(np.float32), size=k, mode="constant") * k * k * 0.03).astype(np.float32)

    down, step = downstream_index(fdir)
    exit_km, exit_drop = to_exit(acc, down, step, dem)

    # Hotspots: snap, trace downstream, and count how many drain through each cell.
    hotspots = load_hotspots()
    network = {f["properties"]["id"]: f["properties"] for f in json.loads(NETWORK_JSON.read_text())["nodes"]["features"]}
    through = np.zeros(g.HEIGHT * g.WIDTH, np.int16)
    rows = []
    for h in hotspots:
        r0, c0 = g.lonlat_to_rowcol(float(h["lon"]), float(h["lat"]))
        r, c = snap_max_acc(r0, c0, acc_km2)
        path = trace(down, r * g.WIDTH + c)
        through[np.array(path)] += 1
        node = network.get(h["id"], {})
        rows.append({
            "id": h["id"], "name": h["name"],
            "snap_dist_m": round(30 * math.hypot(r - r0, c - c0)),
            "ground_m": round(float(dem[r, c]), 1),
            **{f"rel_depth_{s}m": round(float(rel[s][r, c]), 2) for s in REL_SCALES_M},
            "sink_depth_m": round(float(sink[r, c]), 2),
            "catchment_km2": round(float(acc_km2[r, c]), 3),
            "hand_m": round(float(hand[r, c]), 2),
            "slope_pct": round(100 * float(tanb[r, c]), 2),
            "slope_up_pct": round(100 * float(slope_up[r, c]), 2),
            "twi": round(float(twi[r, c]), 2),
            "drain_km_500m": round(float(drain_km[r, c]), 2),
            "builtup_catchment": round(float(builtup_catch[r, c]), 3),
            "exit_km": round(float(exit_km[r, c]), 2),
            "exit_drop_m": round(float(exit_drop[r, c]), 1),
            "n_upstream_hotspots": int(node.get("n_upstream", 0)),
        })
    through = through.reshape(g.HEIGHT, g.WIDTH)

    for name, arr in {"rel_depth_250": rel[250], "rel_depth_500": rel[500], "rel_depth_1000": rel[1000],
                      "sink_depth": sink, "acc_km2": acc_km2, "hand": hand, "slope": tanb, "slope_up": slope_up,
                      "twi": twi, "drain_km_500": drain_km, "builtup_catch": builtup_catch,
                      "exit_km": exit_km, "exit_drop_m": exit_drop}.items():
        write(name, arr)
    write("hotspots_through", through, "int16")
    write("fdir", fdir, "int16")
    write("drain_mask", drain_mask, "uint8")

    with HOTSPOTS_OUT.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    (TERRAIN_DIR / "meta.json").write_text(json.dumps({"ground_model": dem_source, "burn_depth_m": BURN_DEPTH_M,
                                                       "channel_km2": CHANNEL_KM2, "snap_m": SNAP_M}, indent=1))
    print(f"Wrote {len(rows)} hotspots to {HOTSPOTS_OUT} and rasters to {TERRAIN_DIR}")
    zero = [r["name"] for r in rows if r["catchment_km2"] < 0.01]
    print(f"Hotspots with < 0.01 km2 draining through them after snapping: {len(zero)} {zero}")


if __name__ == "__main__":
    main()
