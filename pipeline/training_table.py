"""Build the hotspot training table that the Map page shows.

One row per hotspot and hour, with the 20 columns of the training-table spec
(hotspot_id ... flood_reported). Every value comes from a public source or is
computed from one. Nothing is typed in by hand, and a value that can't be
found stays blank.

Run from the repo root:
    python -m pipeline.training_table          # writes web/public/layers/training_table.json

Time steps in the file
  latest       the 24 hours up to the hour the file is built. Rain and soil
               moisture: ECMWF IFS through the Open-Meteo forecast API (recent
               hours are model values, not gauge readings). flood_reported is
               blank: nobody has reported on these hours yet.
  report days  every date with an accepted report in data/incidents.csv, all
               24 hours. Rain and soil moisture: ECMWF IFS through the
               Open-Meteo historical archive (the same model the training
               dataset in dataset_build/ uses). flood_reported = 1 where an
               accepted report names that hotspot on that date, else 0.
               0 means "no report found", NOT "stayed dry". Reports give a date,
               not an hour, so the label covers the whole day.

Hotspots without coordinates (not found when geocoding) are left out and
listed in meta.skipped.
"""
import argparse
import csv
import json
import math
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import rasterio
import requests
from pyproj import Transformer
from rasterio.windows import Window
import shapely
from shapely.geometry import Point, shape
from shapely.strtree import STRtree

from pipeline.config import BUILTUP_TIF, DATA_DIR, DEM_TIF, NETWORK_DIR, ROOT, UTM_CRS, WATERWAYS_GEOJSON

IST = ZoneInfo("Asia/Kolkata")
OUT = ROOT / "web" / "public" / "layers" / "training_table.json"
CACHE = DATA_DIR / "cache" / "training_table"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
MODEL = "ecmwf_ifs"
HOURLY = "precipitation,soil_moisture_0_to_7cm"

REL_ELEV_RADIUS_M = 500     # relative elevation: point minus the mean within this radius
IMPERVIOUS_RADIUS_M = 250   # built-up share: mean within this radius (as in dataset_build)
UNDERPASS_NEAR_M = 100      # is_underpass: an OSM underpass within this distance

# The spec, in order. "why" is the spec's own reason for each column.
COLUMNS = [
    ("hotspot_id", "string", "", "Agrim hotspot list (data/hotspots.csv)", "Identifies each location across time steps"),
    ("hotspot_name", "string", "", "Agrim hotspot list (data/hotspots.csv)", "Keeps outputs readable on the dashboard"),
    ("latitude", "float", "°", "Geocoded from the name (data/hotspots.csv); not checked on the ground", "Joins spatial rasters and maps points"),
    ("longitude", "float", "°", "Geocoded from the name (data/hotspots.csv); not checked on the ground", "Joins spatial rasters and maps points"),
    ("timestamp", "datetime", "IST", "Hourly, aligned with the weather data", "Enforces chronological train/test splits (no leakage)"),
    ("rain_1h_mm", "float", "mm", "ECMWF IFS via Open-Meteo: rain in the hour ending at the timestamp", "Captures short high-intensity cloudburst spikes"),
    ("rain_3h_mm", "float", "mm", "Sum of the 3 hours ending at the timestamp (same source)", "Captures rapid drainage overload"),
    ("rain_6h_mm", "float", "mm", "Sum of the 6 hours ending at the timestamp (same source)", "Tracks medium-duration storm accumulation"),
    ("rain_24h_mm", "float", "mm", "Sum of the 24 hours ending at the timestamp (same source)", "Measures antecedent soil and basin saturation"),
    ("rain_48h_mm", "float", "mm", "Sum of the 48 hours ending at the timestamp (same source)", "Captures multi-day monsoon build-up"),
    ("burst_ratio", "float", "", "Computed: rain_1h_mm / (rain_6h_mm + 0.00001)", "Separates sharp flash bursts from steady rain"),
    ("soil_moisture_0_7cm", "float", "m³/m³", "ECMWF IFS via Open-Meteo: soil water in the top 7 cm at the timestamp", "Shows ground saturation before runoff starts"),
    ("elevation_m", "float", "m", "Copernicus DEM GLO-30, the 30 m cell at the point (a surface model: it can see roofs)", "Ground height above sea level"),
    ("relative_elevation_m", "float", "m", f"elevation_m minus the mean Copernicus height within {REL_ELEV_RADIUS_M} m; below 0 = lower than around it", "Flags low-lying bowls and underpass dips"),
    ("slope_deg", "float", "°", "Copernicus DEM GLO-30, Horn's 3x3 slope at the point's 30 m cell", "Natural runoff or pooling tendency"),
    ("impervious_pct", "float", "%", f"ESA WorldCover 10 m built-up share within {IMPERVIOUS_RADIUS_M} m", "More paved ground, more surface runoff"),
    ("dist_to_drain_m", "float", "m", "Distance to the nearest mapped OSM waterway (drain, canal, ditch, stream, river)", "Proximity to drainage corridors"),
    ("is_underpass", "int", "0/1", f"1 if an OSM underpass (tunnel=yes or below ground) lies within {UNDERPASS_NEAR_M} m", "Underpasses pool water fast when pumps lag"),
    ("hist_report_count", "int", "", "Accepted reports for this hotspot dated before this day (data/incidents.csv)", "Encodes chronic historical vulnerability"),
    ("flood_reported", "int", "0/1", "1 = an accepted report names this hotspot on this date. 0 = no report found (not proof it stayed dry). Blank = not known yet", "Training label from real records only"),
]


# ---------------------------------------------------------------- ground (static)

def to_utm():
    return Transformer.from_crs("EPSG:4326", UTM_CRS, always_xy=True)


def _read_window(ds, x, y, radius_cells):
    row, col = ds.index(x, y)
    win = Window(col - radius_cells, row - radius_cells, 2 * radius_cells + 1, 2 * radius_cells + 1)
    a = ds.read(1, window=win, boundless=True, fill_value=np.nan).astype("float64")
    if ds.nodata is not None:
        a[a == ds.nodata] = np.nan
    return a


def disk(radius_cells, res_m, radius_m):
    yy, xx = np.mgrid[-radius_cells:radius_cells + 1, -radius_cells:radius_cells + 1]
    return (xx * res_m) ** 2 + (yy * res_m) ** 2 <= radius_m ** 2


def ground_features(points):
    """elevation, relative elevation, slope, built-up share for each (lon, lat)."""
    tf = to_utm()
    out = []
    with rasterio.open(DEM_TIF) as dem, rasterio.open(BUILTUP_TIF) as bu:
        res = abs(dem.res[0])
        r_rel = int(math.ceil(REL_ELEV_RADIUS_M / res))
        mask_rel = disk(r_rel, res, REL_ELEV_RADIUS_M)
        bres = abs(bu.res[0])
        r_bu = int(math.ceil(IMPERVIOUS_RADIUS_M / bres))
        mask_bu = disk(r_bu, bres, IMPERVIOUS_RADIUS_M)
        for lon, lat in points:
            x, y = tf.transform(lon, lat)
            w = _read_window(dem, x, y, r_rel)
            z = w[r_rel, r_rel]
            ring = w[mask_rel]
            rel = z - np.nanmean(ring) if np.isfinite(z) else np.nan
            a, b, c = w[r_rel - 1, r_rel - 1:r_rel + 2]
            d, _, f = w[r_rel, r_rel - 1:r_rel + 2]
            g, h, i = w[r_rel + 1, r_rel - 1:r_rel + 2]
            dzdx = ((c + 2 * f + i) - (a + 2 * d + g)) / (8 * res)
            dzdy = ((g + 2 * h + i) - (a + 2 * b + c)) / (8 * res)
            slope = math.degrees(math.atan(math.hypot(dzdx, dzdy)))
            bw = _read_window(bu, x, y, r_bu)
            share = np.nanmean(bw[mask_bu])
            scale = 100.0 if np.nanmax(bw) <= 1.0 + 1e-9 else 1.0   # fraction 0-1 or already percent
            out.append({
                "elevation_m": _r(z, 1), "relative_elevation_m": _r(rel, 1), "slope_deg": _r(slope, 1),
                "impervious_pct": _r(share * scale, 1),
            })
    return out


def _lines_utm(path, keep=None):
    tf = to_utm()
    fc = json.loads(Path(path).read_text())
    geoms = []
    for ft in fc["features"]:
        if keep and not keep(ft["properties"]):
            continue
        geoms.append(shapely.transform(shape(ft["geometry"]), lambda xy: np.column_stack(tf.transform(xy[:, 0], xy[:, 1]))))
    return geoms


def network_features(points):
    """Distance to the nearest OSM waterway, and whether an OSM underpass is close."""
    tf = to_utm()
    keep = {"drain", "canal", "ditch", "stream", "river"}
    water = _lines_utm(WATERWAYS_GEOJSON, lambda p: p.get("waterway") in keep)
    under = _lines_utm(NETWORK_DIR / "osm_underpasses.geojson")
    wt, ut = STRtree(water), STRtree(under)
    out = []
    for lon, lat in points:
        p = Point(*tf.transform(lon, lat))
        nearest_w = water[wt.nearest(p)]
        nearest_u = under[ut.nearest(p)] if under else None
        out.append({
            "dist_to_drain_m": round(p.distance(nearest_w)),
            "is_underpass": int(nearest_u is not None and p.distance(nearest_u) <= UNDERPASS_NEAR_M),
        })
    return out


# ---------------------------------------------------------------- weather (hourly)

def _get(url, params, cache_name=None):
    path = CACHE / cache_name if cache_name else None
    if path and path.exists():
        return json.loads(path.read_text())
    r = requests.get(url, params=params, timeout=60)
    r.raise_for_status()
    data = r.json()
    if path:
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))
    return data


def fetch_hourly(url, hotspots, start: date, end: date, extra=None, cache_name=None):
    """{hotspot_id: {"time": [...], "precipitation": [...], "soil": [...]}} in IST hours."""
    params = {
        "latitude": ",".join(f"{h['lat']:.6f}" for h in hotspots),
        "longitude": ",".join(f"{h['lon']:.6f}" for h in hotspots),
        "hourly": HOURLY, "models": MODEL, "timezone": "Asia/Kolkata",
        **({"start_date": start.isoformat(), "end_date": end.isoformat()} if start else {}),
        **(extra or {}),
    }
    data = _get(url, params, cache_name)
    if isinstance(data, dict):
        data = [data]
    out = {}
    for h, d in zip(hotspots, data):
        hr = d["hourly"]
        out[h["id"]] = {"time": hr["time"], "precipitation": hr["precipitation"], "soil": hr["soil_moisture_0_to_7cm"]}
    return out


def rolling(vals, end_idx, n):
    """Sum of the n hours ending at end_idx; None if any hour is missing or before the series."""
    if end_idx - n + 1 < 0:
        return None
    window = vals[end_idx - n + 1:end_idx + 1]
    if any(v is None for v in window):
        return None
    return sum(window)


def dynamic_rows(series, hour_times):
    """Rain sums, burst ratio and soil moisture for each wanted hour."""
    idx = {t: k for k, t in enumerate(series["time"])}
    p, soil = series["precipitation"], series["soil"]
    cols = {k: [] for k in ("rain_1h_mm", "rain_3h_mm", "rain_6h_mm", "rain_24h_mm", "rain_48h_mm", "burst_ratio", "soil_moisture_0_7cm")}
    for t in hour_times:
        k = idx.get(t)
        r = {n: (rolling(p, k, n) if k is not None else None) for n in (1, 3, 6, 24, 48)}
        cols["rain_1h_mm"].append(_r(r[1], 1))
        cols["rain_3h_mm"].append(_r(r[3], 1))
        cols["rain_6h_mm"].append(_r(r[6], 1))
        cols["rain_24h_mm"].append(_r(r[24], 1))
        cols["rain_48h_mm"].append(_r(r[48], 1))
        cols["burst_ratio"].append(_r(r[1] / (r[6] + 1e-5), 3) if r[1] is not None and r[6] is not None else None)
        cols["soil_moisture_0_7cm"].append(_r(soil[k], 3) if k is not None and soil[k] is not None else None)
    return cols


def _r(v, nd):
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return round(f, nd) if math.isfinite(f) else None


# ---------------------------------------------------------------- build

def load_hotspots():
    rows = list(csv.DictReader((DATA_DIR / "hotspots.csv").open()))
    have, skipped = [], []
    for r in rows:
        if r["lat"] and r["lon"]:
            have.append({"id": r["id"], "name": r["name"], "lat": float(r["lat"]), "lon": float(r["lon"]),
                         "geocode": r.get("geocode_source") or r.get("geocode_status") or ""})
        else:
            skipped.append({"id": r["id"], "name": r["name"], "why": "no coordinates (not found when geocoding)"})
    return have, skipped


def load_reports():
    out = []
    for r in csv.DictReader((DATA_DIR / "incidents.csv").open()):
        out.append({"date": r["date"], "id": r["hotspot_id"], "flooded": r["flooded"].strip().lower()})
    return out


def day_hours(d: date):
    return [f"{d.isoformat()}T{h:02d}:00" for h in range(24)]


def wettest_hour(dyn, ids):
    """Index of the hour with the highest city-average 3-hour rain (where the map starts)."""
    best, best_v = 0, -1.0
    for k in range(24):
        vals = [dyn[i]["rain_3h_mm"][k] for i in ids if dyn[i]["rain_3h_mm"][k] is not None]
        v = sum(vals) / len(vals) if vals else -1.0
        if v > best_v:
            best, best_v = k, v
    return best


def build(now: datetime | None = None):
    now = (now or datetime.now(IST)).astimezone(IST)
    hotspots, skipped = load_hotspots()
    ids = [h["id"] for h in hotspots]
    pts = [(h["lon"], h["lat"]) for h in hotspots]
    ground = ground_features(pts)
    net = network_features(pts)
    static = {h["id"]: {**g, **n} for h, g, n in zip(hotspots, ground, net)}

    reports = load_reports()
    yes = {(r["date"], r["id"]) for r in reports if r["flooded"] == "yes"}
    no = {(r["date"], r["id"]) for r in reports if r["flooded"] == "no"}
    report_days = sorted({r["date"] for r in reports})

    def hist_before(day_iso):
        return {i: sum(1 for (d, j) in yes if j == i and d < day_iso) for i in ids}

    steps = []
    # Latest 24 hours (forecast API, past hours).
    end = now.replace(minute=0, second=0, microsecond=0)
    hours = [(end - timedelta(hours=23 - k)).strftime("%Y-%m-%dT%H:00") for k in range(24)]
    series = fetch_hourly(FORECAST_URL, hotspots, None, None, extra={"past_days": 3, "forecast_days": 1})
    dyn = {i: dynamic_rows(series[i], hours) for i in ids}
    steps.append({"key": "latest", "kind": "latest", "date": end.date().isoformat(), "hours": hours, "start_hour": 23,
                  "source": "ECMWF IFS via the Open-Meteo forecast API (recent hours are model values, not gauge readings)",
                  "reports": 0, "flood_reported": {i: None for i in ids},
                  "hist_report_count": hist_before("9999-12-31"), "dynamic": dyn})
    # Each report day (historical archive), newest first.
    for day_iso in reversed(report_days):
        d = date.fromisoformat(day_iso)
        series = fetch_hourly(ARCHIVE_URL, hotspots, d - timedelta(days=2), d, cache_name=f"archive_{day_iso}.json")
        hours = day_hours(d)
        dyn = {i: dynamic_rows(series[i], hours) for i in ids}
        label = {i: (1 if (day_iso, i) in yes else 0) for i in ids}
        for i in ids:
            if (day_iso, i) in no:
                label[i] = 0
        steps.append({"key": day_iso, "kind": "report_day", "date": day_iso, "hours": hours, "start_hour": wettest_hour(dyn, ids),
                      "source": "ECMWF IFS via the Open-Meteo historical archive",
                      "reports": sum(1 for i in ids if (day_iso, i) in yes),
                      "reports_off_map": sum(1 for (dd, j) in yes if dd == day_iso and j not in ids),
                      "flood_reported": label, "hist_report_count": hist_before(day_iso), "dynamic": dyn})

    return {
        "meta": {
            "built_at": now.isoformat(timespec="minutes"),
            "rows_per_step": len(hotspots), "hours_per_step": 24,
            "label_rule": "flood_reported: 1 = an accepted report names the hotspot on that date; "
                          "0 = no report found, which is not proof it stayed dry; blank = not known yet.",
            "timestamp_rule": "Rain at hour t is the sum of the hours ending at t. Reports carry a date, not an hour, "
                              "so a report day's label applies to all its hours.",
            "skipped": skipped,
            "sources": [
                "Open-Meteo (ECMWF IFS) forecast API and historical archive, CC BY 4.0",
                "Copernicus DEM GLO-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the EU and ESA",
                "ESA WorldCover 10 m 2021 v200, CC BY 4.0",
                "OpenStreetMap waterways and underpasses © OpenStreetMap contributors, ODbL 1.0",
                "Accepted flood reports: data/incidents.csv (44 rows, reviewed by the team)",
            ],
        },
        "columns": [{"key": k, "type": t, "unit": u, "source": s, "why": w} for k, t, u, s, w in COLUMNS],
        "hotspots": [{"hotspot_id": h["id"], "hotspot_name": h["name"], "latitude": h["lat"], "longitude": h["lon"],
                      **static[h["id"]]} for h in hotspots],
        "steps": steps,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=str(OUT))
    out = Path(ap.parse_args().out)
    table = build()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(table, separators=(",", ":"), ensure_ascii=False))
    n = sum(len(s["hours"]) for s in table["steps"]) * table["meta"]["rows_per_step"]
    print(f"Wrote {out.relative_to(ROOT)}: {table['meta']['rows_per_step']} hotspots x {len(table['steps'])} time steps "
          f"x 24 h = {n} rows ({out.stat().st_size // 1024} KB)")
    for s in table["steps"]:
        print(f"  {s['key']:>10}  reports on map: {s['reports']}  start hour: {s['hours'][s['start_hour']]}")
    if table["meta"]["skipped"]:
        print("  left out:", ", ".join(f"{x['id']} {x['name']}" for x in table["meta"]["skipped"]))


if __name__ == "__main__":
    main()
