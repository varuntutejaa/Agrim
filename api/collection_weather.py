"""Weather evidence for the field register, independent of live/replay serving."""
import argparse
import logging
import math
import os
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo

import pandas as pd
import requests

from api import engine, engine_live
from api.collection_store import now, store, utc

ROOT = engine.ENGINE_ROOT / "data"
RAIN_HOURS = (1, 3, 6, 24, 48, 168)
STATIC = {
    "elevation_m": "Elevation (m)", "slope_deg": "Slope (°)", "relative_elev_m": "Relative elevation (m)",
    "builtup_pct_250m": "Built-up area (%)", "vegetation_pct_250m": "Vegetation (%)",
    "waterlogging_cause_clean": "Documented waterlogging causes", "static_vulnerability_index": "Static vulnerability",
    "relative_vulnerability_tier": "Vulnerability tier", "cluster_id": "K-means cluster",
}
SOURCES = {
    "imerg": "NASA GPM IMERG V07 satellite estimates",
    "era5": "Copernicus ERA5-Land reanalysis",
    "era5_atmosphere": "Copernicus ERA5 reanalysis via Open-Meteo (0.25°)",
}


def scalar(value):
    if pd.isna(value):
        return None
    if hasattr(value, "item"):
        return value.item()
    return value


@lru_cache(maxsize=1)
def catalog():
    rows = pd.read_csv(ROOT / "hotspots/hotspot_vulnerability.csv")
    return {int(r.hotspot_id): {
        "hotspot_id": int(r.hotspot_id), "name": r.hotspot_name_clean, "ward": scalar(r.ward), "zone": scalar(r.zone),
        "lat": scalar(r.latitude), "lon": scalar(r.longitude), "coordinate_status": scalar(r.geo_coord_status),
        "map_ids": engine.mcg_links().get(int(r.hotspot_id), []),
        "static": {key: scalar(getattr(r, key)) for key in STATIC},
        "terrain_source": scalar(r.geo_feature_source), "cause_source": "MCG municipal hotspot register",
        "model_source": "Agrim MCG static vulnerability model and K-means profiles",
    } for r in rows.itertuples()}


@lru_cache(maxsize=2)
def grid(source):
    name, column = ("imerg_hotspot_cell_mapping", "imerg_cell_id") if source == "imerg" else ("era5_hotspot_grid_mapping", "weather_grid_id")
    frame = pd.read_csv(ROOT / "mappings" / f"{name}.csv")
    lat, lon = ("cell_lat", "cell_lon") if source == "imerg" else ("grid_lat", "grid_lon")
    links = dict(zip(frame.hotspot_id, frame[column]))
    cells = [(str(getattr(r, column)), getattr(r, lat), getattr(r, lon)) for r in frame.drop_duplicates(column).itertuples()]
    return links, cells


@lru_cache(maxsize=2)
def builtin(source):
    if source == "imerg":
        frame = pd.read_csv(ROOT / "weather/imerg/imerg_hourly_cell.csv.gz", parse_dates=["hour"])
        return frame.rename(columns={"imerg_cell_id": "cell", "rain_1h_mm": "rainfall_mm", "max_30min_rate_mm_h": "peak_rate"})
    frame = pd.read_csv(ROOT / "weather/era5/weather_grid_hourly_clean.csv.gz",
                        usecols=["timestamp_utc", "weather_grid_id", "rainfall_mm", "soil_moisture"], parse_dates=["timestamp_utc"])
    return frame.rename(columns={"weather_grid_id": "cell", "timestamp_utc": "hour"})


def status_record(r, source):
    if source == "imerg":
        return {"rainfall_mm": scalar(r.rainfall_mm), "soil_moisture": None, "peak_rate": scalar(r.peak_rate),
                "quality": "provisional" if r.provisional else "permanent", "fetched_at": None}
    return {"rainfall_mm": scalar(r.rainfall_mm), "soil_moisture": scalar(r.soil_moisture), "peak_rate": None,
            "quality": "bundled_archive", "fetched_at": None}


def weather_window(db, valid):
    start = valid - timedelta(hours=max(RAIN_HOURS))
    rows = {}
    for source in ("imerg", "era5"):
        f = builtin(source)
        for r in f[f.hour.between(start, valid)].itertuples():
            rows[source, r.cell, utc(r.hour)] = status_record(r, source)
    for row in db.weather(utc(start), utc(valid)):
        key = row["source"], row["cell"], row["hour"]
        old = rows.get(key, {})
        if old and old["quality"] == "permanent" and row["quality"] != "permanent":
            continue
        rows[key] = {**old, **{name: value for name, value in row.items() if value is not None}}
    return rows


def gauge_rain(entry, valid):
    from pipeline import imd_rain

    end = valid.astimezone(ZoneInfo("Asia/Kolkata")).replace(hour=8, minute=30, second=0, microsecond=0)
    if end > valid:
        end -= timedelta(days=1)
    day = end.date().isoformat()
    source = "IMD gridded gauge rainfall (0.25°)"
    result = {"source": source, "mm": None, "start": utc(end - timedelta(days=1)), "end": utc(end), "quality": None}
    if entry["coordinate_status"] != "usable" or imd_rain.covered(day) is None:
        return result
    table = imd_rain.table()
    # The committed IMD format omits only confirmed zero-only days within covered ranges.
    cell = min(range(len(table["cells"])), key=lambda i: (table["cells"][i][0] - entry["lat"]) ** 2
               + (table["cells"][i][1] - entry["lon"]) ** 2)
    return {**result, "mm": imd_rain.rain(day)[cell], "quality": imd_rain.covered(day)}


def summary(rows, source, hotspot_id, valid):
    cell = grid(source)[0].get(hotspot_id)
    by_hour = [rows.get((source, cell, utc(valid - timedelta(hours=i))), {}) for i in range(1, max(RAIN_HOURS) + 1)]
    soil = rows.get((source, cell, utc(valid)), {})
    totals = {}
    for hours in RAIN_HOURS:
        readings = [row.get("rainfall_mm") for row in by_hour[:hours]]
        totals[f"rain_{hours}h_mm"] = round(sum(readings), 6) if all(r is not None for r in readings) else None
    quality = sorted({r["quality"] for r in [*by_hour, soil] if r})
    retrieved = max((r["fetched_at"] for r in [*by_hour, soil] if r.get("fetched_at")), default=None)
    status = "unmapped" if cell is None else "awaiting"
    if all(v is not None for v in totals.values()):
        status = "available"
    elif any(by_hour) or soil:
        status = "partial"
    return {"source": SOURCES[source], "cell": cell, "status": status,
            "valid_at": utc(valid), "rain": totals, "soil_moisture": soil.get("soil_moisture"),
            "peak_30min_rate_mm_h": by_hour[0].get("peak_rate"), "fetched_at": retrieved, "quality": quality}


def floor_hour(observed):
    return observed.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)


def iso_feature(timestamp):
    return utc(pd.Timestamp(timestamp).to_pydatetime())


def _indexed(frame, key, columns):
    return {str(getattr(row, key)): [scalar(getattr(row, name)) for name in columns] for row in frame.itertuples()}


def archive_saved_forecast(db):
    previous = engine_live.stored()
    if previous is None:
        raise ValueError("No saved forecast run is available to archive.")
    retrieved = datetime.fromisoformat(previous["fetched_at"])
    issued = pd.Timestamp(floor_hour(retrieved))
    traces = {}
    result = engine_live.score(engine_live.parse(previous["data"]), issued, traces=traces)
    run = {"issued_at": utc(retrieved), "upstream_issued_at": None, "source": f"Open-Meteo ({previous['host']})",
           "forecasts": {}, "windows": {}}
    feature_columns = list(engine_live._engine().features) + ["anomaly_pct_vs_2023_25", "hazard_index", "hazard_band"]
    risk_columns = ["risk_score", "warning_level", "warning_level_upper"]
    raw_columns = ["rain_1h_mm", "soil_moisture"]
    run.update(feature_columns=feature_columns, risk_columns=risk_columns, raw_columns=raw_columns)
    for key, window in result["windows"].items():
        run["windows"][key] = {"start": iso_feature(window["start"]), "end": iso_feature(window["end"]),
                               "levels": {str(h["hotspot_id"]): h["level"] for h in window["hotspots"]}}
    for name, trace in traces.items():
        for key, group in trace["features"].groupby("prediction_time_utc"):
            if key.to_pydatetime() <= retrieved:
                continue
            raw = trace["raw"]
            rain = raw[raw.timestamp_utc == key - pd.Timedelta(hours=1)][["weather_grid_id", "rain_1h_mm"]]
            soil = raw[raw.timestamp_utc == key][["weather_grid_id", "soil_moisture"]]
            raw_at = rain.merge(soil, on="weather_grid_id", how="outer")
            scores = trace["risk"][trace["risk"].prediction_time_utc == key]
            run["forecasts"].setdefault(iso_feature(key), {})[name] = {
                "features": _indexed(group, "weather_grid_id", feature_columns),
                "risk": _indexed(scores, "hotspot_id", risk_columns),
                "raw": _indexed(raw_at, "weather_grid_id", raw_columns),
            }
    if not run["forecasts"]:
        raise ValueError("The saved forecast contains no future valid hours.")
    # Keep the requested weather series at hourly resolution, in addition to the scored hours.
    run["input_hours"] = {name: {
        iso_feature(key): _indexed(group, "weather_grid_id", raw_columns)
        for key, group in trace["raw"].groupby("timestamp_utc")
    } for name, trace in traces.items()}
    db.put_forecast(run["issued_at"], min(run["forecasts"]), max(run["forecasts"]), run)
    return len(run["forecasts"])


def forecast_for(run, hotspot_id, valid, reveal):
    key = utc(valid)
    if not run or key not in run["forecasts"]:
        return None
    cell = grid("era5")[0].get(hotspot_id)
    models = {}
    for name, values in run["forecasts"][key].items():
        features = dict(zip(run["feature_columns"], values["features"].get(cell, [])))
        raw = dict(zip(run["raw_columns"], values["raw"].get(cell, [])))
        risk = dict(zip(run["risk_columns"], values["risk"].get(str(hotspot_id), [])))
        models[name] = {"name": engine_live.MODEL_NAMES.get(name, name), "forecast_rain_1h_mm": raw.get("rain_1h_mm"),
                        "forecast_soil_moisture": raw.get("soil_moisture")}
        if reveal:
            models[name].update(features, **risk)
    warning = next((w["levels"].get(str(hotspot_id)) for w in run["windows"].values() if w["start"] <= key < w["end"]), None)
    return {"source": run["source"], "issued_at": run["issued_at"], "upstream_issued_at": run["upstream_issued_at"],
            "valid_at": key, "previous_warning": warning if reveal else None, "models": models}


def context(db, observed, cutoff=None, reveal=False, include_archive=True):
    valid = floor_hour(observed)
    # At a non-hourly inspection, the forecast being evaluated covers the hour underway.
    forecast_valid = valid if observed == valid else valid + timedelta(hours=1)
    # No run collected after the hour began or after a reported onset may become a feature.
    boundary = forecast_valid - timedelta(hours=1)
    eligible = min(boundary, cutoff) if cutoff else boundary
    run = db.forecast(utc(eligible), utc(forecast_valid)) if include_archive else None
    return valid, weather_window(db, valid), forecast_valid, run, reveal


def retrospective(hotspot_id, valid, rows):
    from api.spot_detail import cell_link

    cell = grid("imerg")[0].get(hotspot_id)
    sample = rows.get(("imerg", cell, utc(valid - timedelta(hours=1))))
    if sample is None:
        return None
    covered = builtin("imerg").hour
    if not covered.iloc[0] <= valid <= covered.iloc[-1] + timedelta(hours=1):
        return None
    link = cell_link(hotspot_id, replay=True)
    if not link:
        return None
    day = (valid - timedelta(hours=3)).date().isoformat()
    try:
        _, hazard, risk = engine.replay_window_frames(day)
    except ValueError:
        return None
    hz = hazard[(hazard.weather_grid_id == link["id"]) & (hazard.prediction_time_utc == valid)]
    score = risk[(risk.hotspot_id == hotspot_id) & (risk.prediction_time_utc == valid)]
    if hz.empty or score.empty:
        return None
    return {"source": "Agrim historical IMERG replay", "valid_at": utc(valid),
            "anomaly_pct_vs_2023_25": scalar(hz.iloc[0].anomaly_pct_vs_2023_25),
            "hazard_index": scalar(hz.iloc[0].hazard_index), "risk_score": scalar(score.iloc[0].risk_score),
            "calculated_band": scalar(score.iloc[0].warning_level)}


def collect(hotspot_id, ctx, include_replay=True):
    valid, rows, forecast_valid, run, reveal = ctx
    entry = catalog()[hotspot_id]
    return {
        "hotspot": entry, "valid_at": utc(valid), "gauge": gauge_rain(entry, valid),
        "weather": {src: summary(rows, src, hotspot_id, valid) for src in SOURCES},
        "advance_forecast": forecast_for(run, hotspot_id, forecast_valid, reveal),
        "retrospective_score": retrospective(hotspot_id, valid, rows) if reveal and include_replay else None,
    }


def fetch_era5(db, start, end):
    cells = grid("era5")[1]
    params = {
        "latitude": ",".join(str(r[1]) for r in cells), "longitude": ",".join(str(r[2]) for r in cells),
        "start_date": start.isoformat(), "end_date": (end + timedelta(days=1)).isoformat(),
        "timezone": "UTC",
    }
    fetched = now()
    rows = []
    for model, variable, source in (("era5_land", "soil_moisture_0_to_7cm", "era5"), ("era5", "precipitation", "era5_atmosphere")):
        try:
            response = requests.get("https://archive-api.open-meteo.com/v1/archive", params={**params, "models": model, "hourly": variable},
                                    timeout=(10, 50))
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, list) or len(data) != len(cells):
                raise ValueError("Unexpected reanalysis cell count.")
            for (cell, _, _), location in zip(cells, data):
                hourly = location["hourly"]
                times = pd.to_datetime(hourly["time"], utc=True).to_pydatetime()
                for when, value in zip(times, hourly[variable]):
                    # Precipitation is stamped at the end of the accumulation hour, soil at the sample instant.
                    is_rain = variable == "precipitation"
                    if is_rain:
                        when -= timedelta(hours=1)
                    if start <= when.date() <= end and value is not None and math.isfinite(value) and value >= 0:
                        rows.append((source, cell, utc(when), fetched, value if is_rain else None,
                                     None if is_rain else value, None, "reanalysis"))
        except (requests.RequestException, KeyError, ValueError) as error:
            logging.warning("%s remains pending (%s)", model, type(error).__name__)
    db.put_weather(rows)
    return len(rows)


def aggregate_imerg(features):
    half_hours = {}
    for feature in features:
        values = feature["properties"]
        rate = values.get("precipitation")
        if rate is None or not math.isfinite(rate) or rate < 0:
            continue
        when = datetime.fromtimestamp(values["time_ms"] / 1000, timezone.utc)
        key = values["cell"], floor_hour(when)
        by_minute = half_hours.setdefault(key, {})
        quality = values.get("quality") or "unknown"
        if when.minute not in by_minute or quality == "permanent":
            by_minute[when.minute] = rate, quality
    fetched = now()
    return [("imerg", cell, utc(hour), fetched, (a[0] + b[0]) / 2, None, max(a[0], b[0]),
             "permanent" if a[1] == b[1] == "permanent" else "provisional")
            for (cell, hour), values in half_hours.items() if set(values) == {0, 30}
            for a, b in [(values[0], values[30])]]


def fetch_imerg(db, start, end):
    secret = os.getenv("AGRIM_EE_SERVICE_ACCOUNT_JSON")
    if not secret:
        return None
    import json
    import ee
    credentials = ee.ServiceAccountCredentials(None, key_data=secret)
    ee.Initialize(credentials, project=os.getenv("AGRIM_EE_PROJECT") or json.loads(secret)["project_id"])
    points = ee.FeatureCollection([ee.Feature(ee.Geometry.Point([lon, lat]), {"cell": cell})
                                   for cell, lat, lon in grid("imerg")[1]])
    images = ee.ImageCollection("NASA/GPM_L3/IMERG_V07").filterDate(start.isoformat(), (end + timedelta(days=1)).isoformat())
    def sample(image):
        band = image.select("precipitation")
        return band.reduceRegions(collection=points, reducer=ee.Reducer.first().setOutputs(["precipitation"]), crs=band.projection()).map(
            lambda feature: feature.set({"time_ms": image.get("system:time_start"), "quality": image.get("status")}).setGeometry(None))
    features = images.map(sample).flatten().getInfo()["features"]
    rows = aggregate_imerg(features)
    db.put_weather(rows)
    return len(rows)


def backfill(db, today):
    # Recent source lags are retried daily. Older inspection dates rotate through the queue.
    days = db.backfill_days(limit=2)
    ranges = [(today - timedelta(days=12), today - timedelta(days=1))]
    ranges.extend((date.fromisoformat(day) - timedelta(days=7), date.fromisoformat(day)) for day in days
                  if date.fromisoformat(day) < today - timedelta(days=5))
    for start, end in ranges:
        try:
            # ERA5-Land has publication latency. The daily lookback captures it when delivered.
            through = min(end, today - timedelta(days=6))
            if start <= through:
                print(f"ERA5-Land {start}–{through}: {fetch_era5(db, start, through)} hourly rows")
        except (requests.RequestException, KeyError, ValueError) as error:
            logging.warning("ERA5-Land remains pending (%s)", type(error).__name__)
        try:
            count = fetch_imerg(db, start, end)
            print(f"IMERG {start}–{end}: {count if count is not None else 'Earth Engine credentials are absent'}")
        except Exception as error:
            logging.warning("IMERG remains pending (%s)", type(error).__name__)
    for day in days:
        db.mark_checked(day)


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("task", choices=("forecast", "backfill"))
    args = cli.parse_args()
    if args.task == "forecast":
        print(f"Archived {archive_saved_forecast(store())} scored forecast hours")
    else:
        backfill(store(), datetime.now(timezone.utc).date())


if __name__ == "__main__":
    main()
