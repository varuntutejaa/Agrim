"""Build the hotspot training table: an hourly dataset kept for future model work. Nothing in
Agrim reads it: risk comes only from the MCG risk engine (flood_ml_engine), which is not retrained.

One row per hotspot and hour, with the 20 columns of the training-table spec
(hotspot_id ... flood_reported). Every value comes from a public source or is
computed from one. Nothing is typed in by hand, and a value that can't be
found stays blank.

Run from the repo root:
    python -m pipeline.training_table          # writes data/training_table.json

Hotspots
  data/mcg_hotspots.csv: MCG's monsoon list of waterlogging hotspots ("Waterlogging
  Hotspot Identification and Point of Contacts"), with the GPS exactly as printed.
  Only place, ward, zone, landmark and cause are kept; the contact names and phone
  numbers are left out. Broken GPS is fixed only with clear evidence, by
  pipeline/fix_mcg_gps.py into data/mcg_gps_fixes.csv (the printed value is kept
  beside it): a one-character typo fix backed by another row of the list or by
  OpenStreetMap, or an approximate OpenStreetMap location for the place name.
  An entry still without usable GPS is left off the map and listed in meta.skipped.

Time steps in the file
  latest       the 24 hours up to the hour the file is built. Rain and soil
               moisture: ECMWF IFS through the Open-Meteo forecast API (recent
               hours are model values, not gauge readings). flood_reported is
               blank: nobody has reported on these hours yet.
  report days  every date with an accepted report in data/incidents.csv, all
               24 hours, from the Open-Meteo historical archive (ECMWF IFS, the
               model the dataset in dataset_build/ uses).

Labels
  The accepted reports name Agrim's own hotspots (data/hotspots.csv), not MCG's
  points. A report counts for an MCG point when the Agrim hotspot it names lies
  within LINK_M metres of it. flood_reported: 1 = such a report on that date;
  0 = a reported hotspot is that close but there was no report that day (not
  proof it stayed dry); blank = no reported hotspot within LINK_M (no report covers
  the place) or the hours are too recent. Reports carry a date, not an hour, so a
  report day's label applies to all 24 hours.
"""
import argparse
import csv
import hashlib
import json
import math
import re
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import rasterio
import requests
import shapely
from pyproj import Transformer
from rasterio.windows import Window
from shapely.geometry import Point, shape
from shapely.strtree import STRtree

from pipeline.config import BUILTUP_TIF, DATA_DIR, DEM_BBOX, DEM_TIF, NETWORK_DIR, ROOT, UTM_CRS, WATERWAYS_GEOJSON

IST = ZoneInfo("Asia/Kolkata")
OUT = DATA_DIR / "training_table.json"       # a dataset for the model; not shown on the map
HOTSPOT_LIST = DATA_DIR / "mcg_hotspots.csv"
GPS_FIXES = DATA_DIR / "mcg_gps_fixes.csv"
CACHE = DATA_DIR / "cache" / "training_table"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
MODEL = "ecmwf_ifs"
HOURLY = "precipitation,soil_moisture_0_to_7cm"
CHUNK = 50                  # locations per Open-Meteo request (keeps under the per-minute limit)

REL_ELEV_RADIUS_M = 500     # relative elevation: point minus the mean within this radius
IMPERVIOUS_RADIUS_M = 250   # built-up share: mean within this radius (as in dataset_build)
UNDERPASS_NEAR_M = 100      # is_underpass: an OSM underpass within this distance
LINK_M = 300                # a report for an Agrim hotspot counts for MCG points this close
WARD_NEAR_KM = 5            # GPS check: within this of another point in the same ward ...
ZONE_NEAR_KM = 3            # ... or within this of any other point in the same zone

# The spec, in order. "why" is the spec's own reason for each column.
COLUMNS = [
    ("hotspot_id", "string", "", "MCG list serial (MCG-<no.>; a, b, c when one entry gives several GPS points; MCG-X<n> for unnumbered lines)", "Identifies each location across time steps"),
    ("hotspot_name", "string", "", "MCG monsoon waterlogging hotspot list", "Keeps outputs readable on the dashboard"),
    ("latitude", "float", "°", "GPS as printed in the MCG list; a few broken entries corrected or placed approximately (see the row's GPS check)", "Joins spatial rasters and maps points"),
    ("longitude", "float", "°", "GPS as printed in the MCG list; a few broken entries corrected or placed approximately (see the row's GPS check)", "Joins spatial rasters and maps points"),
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
    ("is_underpass", "int", "0/1", f"1 if an OSM underpass (tunnel=yes or below ground) lies within {UNDERPASS_NEAR_M} m, or the MCG name says underpass", "Underpasses pool water fast when pumps lag"),
    ("hist_report_count", "int", "", f"Dates before this day with an accepted report (data/incidents.csv) for an Agrim hotspot within {LINK_M} m. Blank = no reported hotspot that close", "Encodes chronic historical vulnerability"),
    ("flood_reported", "int", "0/1", f"1 = an accepted report names an Agrim hotspot within {LINK_M} m on this date. 0 = covered, but no report that day (not proof it stayed dry). Blank = no reported hotspot within {LINK_M} m, or not known yet", "Training label from real records only"),
]


# ---------------------------------------------------------------- hotspots

def _km(a, b):
    """Great-circle distance in km between (lat, lon) pairs."""
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def parse_gps(text: str):
    """All (lat, lon) pairs in the GPS text, in order; None if it can't be read."""
    nums = [float(x) for x in re.findall(r"\d+\.\d+", text or "")]
    if not nums or len(nums) % 2:
        return None
    return [(nums[k], nums[k + 1]) for k in range(0, len(nums), 2)]


def load_fixes(path=GPS_FIXES) -> dict:
    """{id: fix row} from data/mcg_gps_fixes.csv (empty if it hasn't been made)."""
    if not Path(path).exists():
        return {}
    return {r["id"]: r for r in csv.DictReader(Path(path).open())}


def read_list(path=HOTSPOT_LIST, apply_fixes=True, fixes_path=GPS_FIXES):
    """Every point in the MCG list (one per GPS pair), plus entries that have no usable GPS.
    With apply_fixes, broken GPS is replaced by data/mcg_gps_fixes.csv where it has a fix."""
    fixes = load_fixes(fixes_path) if apply_fixes else {}
    points, skipped, unnumbered = [], [], 0
    rows = list(csv.DictReader(Path(path).open()))
    # A serial shared by several lines (merged cells in the source, e.g. 117, 124): MCG-117a, MCG-117b ...
    per_serial: dict[str, int] = {}
    for r in rows:
        if r["sr_no"].strip():
            per_serial[r["sr_no"].strip()] = per_serial.get(r["sr_no"].strip(), 0) + 1
    seen: dict[str, int] = {}
    for r in rows:
        sr = r["sr_no"].strip()
        if not sr:
            unnumbered += 1
        if sr and per_serial[sr] > 1:
            seen[sr] = seen.get(sr, 0) + 1
            base = f"MCG-{int(sr):03d}{'abcdefgh'[seen[sr] - 1]}"
        else:
            base = f"MCG-{int(sr):03d}" if sr else f"MCG-X{unnumbered}"
        name = r["hotspot_name"].strip()
        fix = fixes.get(base)
        if fix and fix["status"] == "merged":
            continue                                   # its GPS now sits on the numbered entry
        common = {"ward": r["ward"].strip() or None, "zone": r["zone"].strip() or None, "landmark": r["landmark"].strip(),
                  "cause": r["cause"].strip(), "source_gps": r["gps_text"].strip(), "note": r["note"].strip(),
                  "gps_status": "as printed", "gps_note": ""}
        if fix and fix["status"] in ("corrected", "approximate"):
            points.append({**common, "id": base, "name": name, "lat": float(fix["lat"]), "lon": float(fix["lon"]),
                           "gps_status": fix["status"], "gps_note": fix["evidence"]})
            continue
        if not r["gps_text"].strip():
            skipped.append({"id": base, "name": name or "(no name)", "gps": "", "why": r["note"].strip() or "no GPS in the source"})
            continue
        pairs = parse_gps(r["gps_text"])
        if pairs is None:
            skipped.append({"id": base, "name": name, "gps": r["gps_text"], "why": "GPS can't be read"})
            continue
        for k, (lat, lon) in enumerate(pairs):
            pid = base + ("abcdefgh"[k] if len(pairs) > 1 else "")
            points.append({**common, "id": pid, "name": name + (f" (point {k + 1} of {len(pairs)})" if len(pairs) > 1 else ""),
                           "lat": lat, "lon": lon})
    return points, skipped


def check_points(points):
    """Keep points whose printed GPS is plausible; the rest go to skipped with the reason."""
    s, w, n, e = DEM_BBOX
    inside, skipped = [], []
    for p in points:
        if s <= p["lat"] <= n and w <= p["lon"] <= e:
            inside.append(p)
        else:
            skipped.append({"id": p["id"], "name": p["name"], "gps": p["source_gps"],
                            "why": "outside the study area (likely a typo in the source)"})
    keep = []
    for p in inside:
        # Unnumbered lines have no ward to compare with; fixed GPS was checked when it was fixed.
        if p["ward"] is None or p.get("gps_status", "as printed") != "as printed":
            keep.append(p)
            continue
        here = (p["lat"], p["lon"])
        same_ward = [_km(here, (q["lat"], q["lon"])) for q in inside if q is not p and q["ward"] == p["ward"]]
        same_zone = [_km(here, (q["lat"], q["lon"])) for q in inside if q is not p and q["zone"] == p["zone"]]
        if (same_ward and min(same_ward) <= WARD_NEAR_KM) or (same_zone and min(same_zone) <= ZONE_NEAR_KM):
            keep.append(p)
        else:
            near = min(same_zone) if same_zone else float("nan")
            skipped.append({"id": p["id"], "name": p["name"], "gps": p["source_gps"],
                            "why": f"{near:.0f} km from the nearest other point of zone {p['zone']} (likely a typo in the source)"})
    return keep, skipped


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
            rel = z - np.nanmean(w[mask_rel]) if np.isfinite(z) else np.nan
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
    project = lambda xy: np.column_stack(tf.transform(xy[:, 0], xy[:, 1]))  # noqa: E731
    return [shapely.transform(shape(ft["geometry"]), project)
            for ft in fc["features"] if not keep or keep(ft["properties"])]


UNDERPASS_WORDS = re.compile(r"under\s*pass", re.I)


def network_features(points, names):
    """Distance to the nearest OSM waterway, and whether the place is an underpass."""
    tf = to_utm()
    keep = {"drain", "canal", "ditch", "stream", "river"}
    water = _lines_utm(WATERWAYS_GEOJSON, lambda p: p.get("waterway") in keep)
    under = _lines_utm(NETWORK_DIR / "osm_underpasses.geojson")
    wt, ut = STRtree(water), STRtree(under)
    out = []
    for (lon, lat), name in zip(points, names):
        p = Point(*tf.transform(lon, lat))
        near_u = under[ut.nearest(p)] if under else None
        out.append({
            "dist_to_drain_m": round(p.distance(water[wt.nearest(p)])),
            "is_underpass": int(bool(UNDERPASS_WORDS.search(name)) or (near_u is not None and p.distance(near_u) <= UNDERPASS_NEAR_M)),
        })
    return out


# ---------------------------------------------------------------- weather (hourly)

def _get(url, params, cache_name=None):
    path = CACHE / cache_name if cache_name else None
    if path and path.exists():
        return json.loads(path.read_text())
    for attempt in range(4):
        r = requests.get(url, params=params, timeout=90)
        if r.status_code == 429 and attempt < 3:      # per-minute limit: wait and retry
            time.sleep(65)
            continue
        r.raise_for_status()
        break
    data = r.json()
    if path:
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))
    time.sleep(2)
    return data


def fetch_hourly(url, pts, start: date | None, end: date | None, extra=None, tag=None):
    """Hourly rain and soil moisture, grouped by model cell (nearby points share a 9 km cell).

    Returns ({cell: {"time", "precipitation", "soil"}}, {point_id: cell}).
    """
    cells, cell_of = {}, {}
    for k in range(0, len(pts), CHUNK):
        part = pts[k:k + CHUNK]
        params = {
            "latitude": ",".join(f"{p['lat']:.6f}" for p in part),
            "longitude": ",".join(f"{p['lon']:.6f}" for p in part),
            "hourly": HOURLY, "models": MODEL, "timezone": "Asia/Kolkata",
            **({"start_date": start.isoformat(), "end_date": end.isoformat()} if start else {}),
            **(extra or {}),
        }
        key = hashlib.sha1(json.dumps(params, sort_keys=True).encode()).hexdigest()[:12]
        data = _get(url, params, f"{tag}_{key}.json" if tag else None)
        if isinstance(data, dict):
            data = [data]
        for p, d in zip(part, data):
            cell = f"{d['latitude']:.4f},{d['longitude']:.4f}"
            hr = d["hourly"]
            cells.setdefault(cell, {"time": hr["time"], "precipitation": hr["precipitation"], "soil": hr["soil_moisture_0_to_7cm"]})
            cell_of[p["id"]] = cell
    return cells, cell_of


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


# ---------------------------------------------------------------- labels

def load_reports():
    return [{"date": r["date"], "id": r["hotspot_id"], "flooded": r["flooded"].strip().lower()}
            for r in csv.DictReader((DATA_DIR / "incidents.csv").open())]


def agrim_pins():
    return {r["id"]: (float(r["lat"]), float(r["lon"]))
            for r in csv.DictReader((DATA_DIR / "hotspots.csv").open()) if r["lat"] and r["lon"]}


def link_reports(points, pins, link_m=LINK_M):
    """For each MCG point, the Agrim hotspots (with a pin) within link_m metres."""
    return {p["id"]: sorted(h for h, ll in pins.items() if _km((p["lat"], p["lon"]), ll) * 1000 <= link_m) for p in points}


def labels_for(day_iso, points, links, yes_by_hotspot):
    """flood_reported and hist_report_count for every point on one report day."""
    flood, hist = {}, {}
    for p in points:
        near = links[p["id"]]
        if not near:
            flood[p["id"]] = hist[p["id"]] = None          # no report covers this place
            continue
        dates = set().union(*(yes_by_hotspot.get(h, set()) for h in near))
        flood[p["id"]] = int(day_iso in dates)
        hist[p["id"]] = sum(1 for d in dates if d < day_iso)
    return flood, hist


# ---------------------------------------------------------------- build

def day_hours(d: date):
    return [f"{d.isoformat()}T{h:02d}:00" for h in range(24)]


def wettest_hour(cells):
    """Index of the hour with the highest average 3-hour rain over the cells (where the map starts)."""
    best, best_v = 0, -1.0
    for k in range(24):
        vals = [c["rain_3h_mm"][k] for c in cells.values() if c["rain_3h_mm"][k] is not None]
        v = sum(vals) / len(vals) if vals else -1.0
        if v > best_v:
            best, best_v = k, v
    return best


def build(now: datetime | None = None, list_path=HOTSPOT_LIST):
    now = (now or datetime.now(IST)).astimezone(IST)
    listed, skipped = read_list(list_path)
    points, bad = check_points(listed)
    skipped += bad
    pts = [(p["lon"], p["lat"]) for p in points]
    ground = ground_features(pts)
    net = network_features(pts, [p["name"] for p in points])

    reports = load_reports()
    yes = [r for r in reports if r["flooded"] == "yes"]
    yes_by_hotspot: dict[str, set] = {}
    for r in yes:
        yes_by_hotspot.setdefault(r["id"], set()).add(r["date"])
    links = link_reports(points, agrim_pins())
    report_days = sorted({r["date"] for r in reports})

    steps = []
    end = now.replace(minute=0, second=0, microsecond=0)
    hours = [(end - timedelta(hours=23 - k)).strftime("%Y-%m-%dT%H:00") for k in range(24)]
    series, cell_of = fetch_hourly(FORECAST_URL, points, None, None, extra={"past_days": 3, "forecast_days": 1})
    cells = {c: dynamic_rows(s, hours) for c, s in series.items()}
    _, hist_now = labels_for("9999-12-31", points, links, yes_by_hotspot)
    steps.append({"key": "latest", "kind": "latest", "date": end.date().isoformat(), "hours": hours, "start_hour": 23,
                  "source": "ECMWF IFS via the Open-Meteo forecast API (recent hours are model values, not gauge readings)",
                  "reports": 0, "flood_reported": {p["id"]: None for p in points}, "hist_report_count": hist_now,
                  "cells": cells, "cell_of": cell_of})
    for day_iso in reversed(report_days):
        d = date.fromisoformat(day_iso)
        series, cell_of = fetch_hourly(ARCHIVE_URL, points, d - timedelta(days=2), d, tag=f"archive_{day_iso}")
        cells = {c: dynamic_rows(s, day_hours(d)) for c, s in series.items()}
        flood, hist = labels_for(day_iso, points, links, yes_by_hotspot)
        steps.append({"key": day_iso, "kind": "report_day", "date": day_iso, "hours": day_hours(d), "start_hour": wettest_hour(cells),
                      "source": "ECMWF IFS via the Open-Meteo historical archive",
                      "reports": sum(1 for r in yes if r["date"] == day_iso),
                      "points_labelled_1": sum(1 for v in flood.values() if v == 1),
                      "flood_reported": flood, "hist_report_count": hist, "cells": cells, "cell_of": cell_of})

    return {
        "meta": {
            "built_at": now.isoformat(timespec="minutes"),
            "hotspot_source": "MCG, Monsoon Preparedness: Waterlogging Hotspot Identification and Point of Contacts "
                              "(contact names and phone numbers left out)",
            "rows_per_step": len(points), "hours_per_step": 24, "link_m": LINK_M,
            "points_covered_by_reports": sum(1 for v in links.values() if v),
            "label_rule": f"flood_reported: 1 = an accepted report names an Agrim hotspot within {LINK_M} m on that date; "
                          f"0 = covered, but no report that day, which is not proof it stayed dry; "
                          f"blank = no reported hotspot within {LINK_M} m, or not known yet.",
            "timestamp_rule": "Rain at hour t is the sum of the hours ending at t. Reports carry a date, not an hour, "
                              "so a report day's label applies to all its hours.",
            "check_rule": f"An entry is shown if its printed GPS is inside the study area and within {WARD_NEAR_KM} km of "
                          f"another point of its ward or {ZONE_NEAR_KM} km of another point of its zone.",
            "skipped": skipped,
            "sources": [
                "MCG monsoon waterlogging hotspot list (place, ward, zone, landmark, cause, GPS)",
                "Open-Meteo (ECMWF IFS) forecast API and historical archive, CC BY 4.0",
                "Copernicus DEM GLO-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the EU and ESA",
                "ESA WorldCover 10 m 2021 v200, CC BY 4.0",
                "OpenStreetMap waterways and underpasses © OpenStreetMap contributors, ODbL 1.0",
                "Accepted flood reports: data/incidents.csv (reviewed by the team)",
            ],
        },
        "columns": [{"key": k, "type": t, "unit": u, "source": s, "why": w} for k, t, u, s, w in COLUMNS],
        "hotspots": [{"hotspot_id": p["id"], "hotspot_name": p["name"], "latitude": p["lat"], "longitude": p["lon"],
                      "ward": p["ward"], "zone": p["zone"], "landmark": p["landmark"], "cause": p["cause"],
                      "source_gps": p["source_gps"], "note": p["note"], "linked_agrim_hotspots": links[p["id"]],
                      "gps_status": p["gps_status"], "gps_note": p["gps_note"],
                      **g, **n} for p, g, n in zip(points, ground, net)],
        "steps": steps,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=str(OUT))
    out = Path(ap.parse_args().out)
    table = build()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(table, separators=(",", ":"), ensure_ascii=False))
    m = table["meta"]
    n = sum(len(s["hours"]) for s in table["steps"]) * m["rows_per_step"]
    print(f"Wrote {out.relative_to(ROOT)}: {m['rows_per_step']} MCG points x {len(table['steps'])} time steps x 24 h "
          f"= {n} rows ({out.stat().st_size // 1024} KB)")
    print(f"  points within {m['link_m']} m of a reported Agrim hotspot: {m['points_covered_by_reports']}")
    for s in table["steps"]:
        print(f"  {s['key']:>10}  model cells: {len(s['cells']):>2}  reports: {s['reports']}  "
              f"points labelled 1: {s.get('points_labelled_1', '-')}  start: {s['hours'][s['start_hour']]}")
    print(f"  left out ({len(m['skipped'])}):")
    for x in m["skipped"]:
        print(f"    {x['id']:<9} {x['name'][:48]:<48} {x['gps'][:28]:<28} {x['why']}")


if __name__ == "__main__":
    main()
