"""Build a flood-forecasting training dataset: one row per location per day.

    python build_dataset.py --locations locations.csv --labels incidents.csv \
        --from-year 2018 --to-year 2026 --out flood_dataset.csv

Columns (the 15 requested parameters, plus provenance columns):
  location_id, lat, lon, timestamp            row key; timestamp = forecast issue
                                              time, 08:00 IST on that day
  historical_flood_count                      accepted floods at this location
                                              BEFORE this day (no leakage)
  historical_max_depth_cm                     deepest reported flood BEFORE this
                                              day (blank if none reported)
  rain_last_1h/3h/6h/24h_mm                   observed rain before 08:00
  forecast_rain_next_24h/48h_mm               rain forecast issued around 08:00
  elevation_m                                 Copernicus DEM via Open-Meteo
  impervious_pct                              optional: ESA WorldCover built-up
                                              share within 250 m (needs a raster)
  flood_occurred                              1 = report says it flooded that day,
                                              0 = report says it stayed clear,
                                              blank = NO REPORT (unknown, not 0)

Honesty rules built in:
  * Locations come only from the file you pass. Nothing is generated.
  * flood_occurred is blank when there is no report. A missing report is not
    evidence of a dry day; decide how to treat blanks when you train.
  * Flood counts and depths only use reports dated before the row's day.
  * forecast_* columns come from Open-Meteo's archive of PAST forecasts. Where
    that archive has no data (older years), they are left blank and
    forecast_source says so. --observed-as-forecast fills them from observed
    rain instead and labels that clearly (a "perfect forecast" stand-in that
    overstates skill).

Data sources (free, cite them):
  Open-Meteo Historical Weather API (ECMWF IFS / ERA5)  observed rain
  Open-Meteo Historical Forecast API                     past forecasts
  Open-Meteo Elevation API (Copernicus DEM GLO-90)       elevation
  ESA WorldCover 10 m (optional raster)                  impervious share
"""
import argparse
import csv
import json
import math
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import requests

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
HIST_FC_URL = "https://historical-forecast-api.open-meteo.com/v1/forecast"
ELEV_URL = "https://api.open-meteo.com/v1/elevation"
TZ = "Asia/Kolkata"
ISSUE_HOUR = 8                      # forecast issue time, 08:00 IST
MONSOON = ("06-01", "09-30")
OBS_MODEL = "ecmwf_ifs"             # ~9 km; same family Agrim scores on
FC_MODEL = "ecmwf_ifs025"           # past ECMWF forecasts in the forecast archive
USER_AGENT = "Agrim-flood-dataset/0.1 (SustainX 2026)"

# Depth words in reports -> rough centimetres (a stated convention, not a measurement)
DEPTH_CM = {"ankle": 15, "ankle-deep": 15, "knee": 45, "knee-deep": 45,
            "waist": 90, "waist-deep": 90, "vehicles_stuck": 60, "submerged": 90}

CACHE = Path("cache")


# ---------------------------------------------------------------- fetching
def _get(url, params, tries=6):
    for i in range(tries):
        try:
            r = requests.get(url, params=params, headers={"User-Agent": USER_AGENT}, timeout=(20, 90))
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
            if i < tries - 1:
                print(f"    network hiccup ({type(e).__name__}); retrying in {15 * (i + 1)}s")
                time.sleep(15 * (i + 1))
                continue
            raise
        if r.status_code in (429, 500, 502, 503, 504) and i < tries - 1:
            time.sleep(15 * (i + 1))
            continue
        r.raise_for_status()
        return r.json()
    raise RuntimeError(f"out of retries: {url}")


def _cached(name, fn):
    CACHE.mkdir(exist_ok=True)
    p = CACHE / name
    if p.exists():
        return json.loads(p.read_text())
    data = fn()
    p.write_text(json.dumps(data))
    time.sleep(0.5)                 # be gentle with the free API
    return data


def hourly_series(url, model, lat, lon, start, end, tag):
    """Hourly precipitation (mm) as a pandas Series indexed by local time."""
    data = _cached(f"{tag}_{lat:.4f}_{lon:.4f}_{start}_{end}.json", lambda: _get(url, {
        "latitude": f"{lat:.4f}", "longitude": f"{lon:.4f}", "start_date": start, "end_date": end,
        "hourly": "precipitation", "models": model, "timezone": TZ}))
    h = data.get("hourly", {})
    key = next((k for k in h if k.startswith("precipitation")), None)
    if not key:
        return pd.Series(dtype=float)
    return pd.Series(h[key], index=pd.to_datetime(h["time"]), dtype=float)


NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
GURUGRAM_VIEWBOX = "76.90,28.55,77.15,28.33"   # lon_min,lat_max,lon_max,lat_min


def geocode_missing(locs):
    """Fill missing lat/lon from OpenStreetMap Nominatim (1 request/s, results cached).

    Every filled row is marked geocode_status=auto_unchecked: area names such as
    "Sector 14" land on the sector's centre, not on the flooded street, so check
    them on a map before trusting the dataset at street level.
    """
    for r in locs:
        if r.get("lat") and r.get("lon"):
            r.setdefault("geocode_status", "given")
            continue
        q = f"{r['name']}, Gurugram, Haryana, India"
        data = _cached(f"geo_{abs(hash(q))}.json", lambda: _get(NOMINATIM_URL, {
            "q": q, "format": "jsonv2", "limit": 1, "viewbox": GURUGRAM_VIEWBOX, "bounded": 1}))
        time.sleep(1.0)  # Nominatim usage policy: max 1 request per second
        if data:
            r["lat"], r["lon"] = data[0]["lat"], data[0]["lon"]
            r["geocode_status"] = "auto_unchecked"
            r["geocode_label"] = data[0].get("display_name", "")[:120]
        else:
            r["geocode_status"] = "not_found"
    return locs


def elevation(lat, lon):
    data = _cached(f"elev_{lat:.4f}_{lon:.4f}.json",
                   lambda: _get(ELEV_URL, {"latitude": f"{lat:.4f}", "longitude": f"{lon:.4f}"}))
    v = data.get("elevation", [None])
    return v[0] if isinstance(v, list) else v


def impervious_share(lat, lon, raster_path, radius_m=250):
    """Share of ESA WorldCover 'built-up' (class 50) pixels within radius_m."""
    if not raster_path:
        return None
    import numpy as np
    import rasterio
    from rasterio.windows import from_bounds
    dlat = radius_m / 110540
    dlon = radius_m / (111320 * math.cos(math.radians(lat)))
    with rasterio.open(raster_path) as src:
        win = from_bounds(lon - dlon, lat - dlat, lon + dlon, lat + dlat, src.transform)
        a = src.read(1, window=win)
    if a.size == 0:
        return None
    return round(100 * float(np.mean(a == 50)), 1)


# ---------------------------------------------------------------- labels
def load_labels(paths, min_strength="medium"):
    """{location_id: [(date, flooded_bool, depth_cm_or_None), ...]} from checked reports.

    `paths`: one label file or several (news + field). Accepts flood_labels.csv /
    field_labels.csv (location_id, depth_cm, strength) or Agrim's data/incidents.csv
    (hotspot_id, depth_estimate). Rows weaker than min_strength are skipped
    ("field_verified" counts as strong).

    One label per (location, date). Field-verified labels (crew checks approved
    by an officer) take priority over news on the same day and place; within
    the same priority a "yes" beats a "no" and the deeper report wins.
    """
    rank = {"weak": 0, "medium": 1, "strong": 2, "field_verified": 2}
    if not paths:
        return {}
    if isinstance(paths, (str, Path)):
        paths = [paths]
    best = {}
    for path in paths:
        with open(path, newline="") as f:
            for r in csv.DictReader(f):
                if r.get("flooded") not in ("yes", "no"):
                    continue
                strength = r.get("strength") or "strong"
                if rank.get(strength, 2) < rank[min_strength]:
                    continue
                loc = r.get("location_id") or r.get("hotspot_id")
                d = date.fromisoformat(r["date"])
                depth = None
                if r.get("depth_cm"):
                    depth = float(r["depth_cm"])
                else:
                    txt = (r.get("depth_estimate") or "").lower()
                    if "general" not in txt:
                        for k, cm in DEPTH_CM.items():
                            if k in txt:
                                depth = max(depth or 0, cm)
                flooded = r["flooded"] == "yes"
                priority = 1 if strength == "field_verified" else 0
                key = (loc, d)
                score = (priority, flooded, depth or 0)
                if key not in best or score > best[key][0]:
                    best[key] = (score, (d, flooded, depth))
    out = {}
    for (loc, _), (_, label) in best.items():
        out.setdefault(loc, []).append(label)
    return out


# ---------------------------------------------------------------- features
def window_sum(s, end_ts, hours):
    """Sum of hourly rain in the `hours` hours ending at end_ts (exclusive)."""
    if s.empty:
        return None
    w = s[(s.index >= end_ts - timedelta(hours=hours)) & (s.index < end_ts)]
    if len(w) < hours or w.isna().any():
        return None
    return round(float(w.sum()), 2)


def forward_sum(s, start_ts, hours):
    if s.empty:
        return None
    w = s[(s.index >= start_ts) & (s.index < start_ts + timedelta(hours=hours))]
    if len(w) < hours or w.isna().any():
        return None
    return round(float(w.sum()), 2)


def build(args):
    with open(args.locations, newline="") as f:
        locs = [r for r in csv.DictReader(f)]
    if args.geocode:
        locs = geocode_missing(locs)
        geo_out = Path(args.out).with_name("locations_geocoded.csv")
        with open(geo_out, "w", newline="") as g:
            keys = list(dict.fromkeys(k for r in locs for k in r))
            wr = csv.DictWriter(g, fieldnames=keys)
            wr.writeheader()
            wr.writerows(locs)
        print(f"coordinates written to {geo_out} (check every 'auto_unchecked' row on a map)")
    usable = [r for r in locs if r.get("lat") and r.get("lon")]
    skipped = [r["location_id"] for r in locs if not (r.get("lat") and r.get("lon"))]
    labels = load_labels(args.labels, args.min_strength)

    cols = ["location_id", "lat", "lon", "timestamp", "historical_flood_count", "historical_max_depth_cm",
            "rain_last_1h_mm", "rain_last_3h_mm", "rain_last_6h_mm", "rain_last_24h_mm",
            "forecast_rain_next_24h_mm", "forecast_rain_next_48h_mm", "elevation_m", "impervious_pct",
            "flood_occurred", "label_source", "forecast_source", "obs_source"]
    n_rows = n_pos = n_neg = 0
    with open(args.out, "w", newline="") as out:
        w = csv.writer(out)
        w.writerow(cols)
        for loc in usable:
            lid, lat, lon = loc["location_id"], float(loc["lat"]), float(loc["lon"])
            elev = elevation(lat, lon)
            imp = impervious_share(lat, lon, args.worldcover)
            hist = sorted(labels.get(lid, []))
            for year in range(args.from_year, args.to_year + 1):
                # fetch a few days either side so windows at season edges are complete
                start = (date.fromisoformat(f"{year}-{MONSOON[0]}") - timedelta(days=2)).isoformat()
                end = (date.fromisoformat(f"{year}-{MONSOON[1]}") + timedelta(days=3)).isoformat()
                obs = hourly_series(ARCHIVE_URL, OBS_MODEL, lat, lon, start, end, f"obs_{OBS_MODEL}")
                try:
                    fc = hourly_series(HIST_FC_URL, FC_MODEL, lat, lon, start, end, f"fc_{FC_MODEL}")
                except requests.HTTPError:
                    fc = pd.Series(dtype=float)
                d = date.fromisoformat(f"{year}-{MONSOON[0]}")
                last = date.fromisoformat(f"{year}-{MONSOON[1]}")
                while d <= last:
                    t = pd.Timestamp(datetime(d.year, d.month, d.day, ISSUE_HOUR))
                    before = [h for h in hist if h[0] < d]
                    count = sum(1 for h in before if h[1])
                    depths = [h[2] for h in before if h[1] and h[2] is not None]
                    today = [h for h in hist if h[0] == d]
                    if any(h[1] for h in today):
                        target, lsrc = 1, "report:flooded"
                    elif today:
                        target, lsrc = 0, "report:stayed_clear"
                    else:
                        target, lsrc = "", "no_report"
                    f24, f48 = forward_sum(fc, t, 24), forward_sum(fc, t, 48)
                    fsrc = f"open-meteo historical forecast ({FC_MODEL})"
                    if f24 is None and args.observed_as_forecast:
                        f24, f48 = forward_sum(obs, t, 24), forward_sum(obs, t, 48)
                        fsrc = "OBSERVED rain used as forecast (perfect-forecast stand-in)"
                    elif f24 is None:
                        fsrc = "missing: no archived forecast for this date"
                    w.writerow([lid, lat, lon, t.strftime("%Y-%m-%dT%H:%M+05:30"), count,
                                max(depths) if depths else "",
                                window_sum(obs, t, 1), window_sum(obs, t, 3), window_sum(obs, t, 6),
                                window_sum(obs, t, 24), f24, f48, elev, imp if imp is not None else "",
                                target, lsrc, fsrc, f"open-meteo archive ({OBS_MODEL})"])
                    n_rows += 1
                    n_pos += target == 1
                    n_neg += target == 0
                    d += timedelta(days=1)
            print(f"  {lid}: done")
    print(f"\n{n_rows} rows for {len(usable)} locations -> {args.out}")
    print(f"labels: {n_pos} flooded, {n_neg} stayed clear, {n_rows - n_pos - n_neg} unknown (blank)")
    if skipped:
        print(f"skipped (no coordinates): {', '.join(skipped)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--locations", default="locations.csv")
    ap.add_argument("--labels", nargs="+", help="label files: flood_labels.csv (news), field_labels.csv (crew checks, take priority), or Agrim data/incidents.csv")
    ap.add_argument("--from-year", type=int, default=2018)
    ap.add_argument("--to-year", type=int, default=2026)
    ap.add_argument("--worldcover", help="optional ESA WorldCover GeoTIFF covering Gurugram")
    ap.add_argument("--observed-as-forecast", action="store_true",
                    help="fill missing forecasts with observed rain (clearly labelled)")
    ap.add_argument("--geocode", action="store_true",
                    help="fill missing coordinates from OpenStreetMap (marked auto_unchecked)")
    ap.add_argument("--min-strength", choices=["weak", "medium", "strong"], default="medium",
                    help="weakest label strength to use from flood_labels.csv")
    ap.add_argument("--out", default="flood_dataset.csv")
    build(ap.parse_args())
