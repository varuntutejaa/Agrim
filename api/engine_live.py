"""The MCG flood-risk engine on live weather forecasts: the next 24 h and the 24 h after.

The engine's IMERG model (simulator) needs half-hourly satellite rain rates, which no forecast
gives, so live scoring uses the engine's other model, fitted on ERA5-Land reanalysis: hourly rain
and 0-7 cm soil moisture at 5 cells of 0.1 deg (flood_ml_engine/config/hazard_model_era5_config.json).

Inputs (Open-Meteo forecast API, no key), at the 5 cell centres:
  * hourly rain from three models, scored separately: ECMWF IFS, GFS, ICON. Their spread is the
    uncertainty shown with every result. Open-Meteo's hourly rain is the sum over the PRECEDING
    hour; the engine wants rain in [H, H+1) at timestamp H, so it is shifted back 1 h.
  * 168 h of history before the first forecast hour, from the same model (past_days=8): the
    model's own recent runs, not observations (no live gauge or satellite feed here).
  * soil moisture 0-7 cm from ECMWF IFS for every run (the layer ERA5-Land uses; GFS and ICON give
    other layers). It is the state at the hour, like ERA5-Land.
  * calibration: each model's rain and ECMWF's soil moisture are quantile-mapped to the engine's
    ERA5 inputs (data/model/engine_live_calibration.json, scripts/engine_live_calibration.py).
Nothing is filled in: a missing hour stays missing, and a window with no usable hour is UNAVAILABLE.
Every result carries the flag weather_qc:forecast. Not validated against flooding.

Open-Meteo refuses Render's shared address at times (HTTP 429), so the scheduled GitHub job
(.github/workflows/forecast.yml) also saves the raw forecast to the database; when the server
can't fetch, it scores that copy (at most 23 h old, so it still covers the next 48 h).

  GET /engine/live                    computed at most once an hour, kept for the hour
  python -m api.engine_live push      fetch the forecast and save it to the database
  python -m api.engine_live status
"""
import argparse
import gzip
import json
import threading
import time
from datetime import datetime, timezone
from functools import lru_cache

import numpy as np
import pandas as pd
import requests
from fastapi import APIRouter, HTTPException

from api import db
from api import engine as imerg_engine
from api.weather import HOSTS
from pipeline.config import ROOT, USER_AGENT

MODELS = ("ecmwf_ifs", "gfs_seamless", "icon_seamless")
MODEL_NAMES = {"ecmwf_ifs": "ECMWF IFS", "gfs_seamless": "GFS", "icon_seamless": "ICON"}
SOIL_MODEL = "ecmwf_ifs"
SOIL_VAR = "soil_moisture_0_to_7cm"
CALIBRATION = ROOT / "data" / "model" / "engine_live_calibration.json"
HISTORY_H = 168
TTL_S = 3600
STALE_OK_S = 6 * 3600
STORE_KEY = "engine_live_inputs"
STORE_MAX_AGE = pd.Timedelta(hours=23)                  # fetched with 4 forecast days: still covers 48 h ahead
ORDER = ["GREEN", "YELLOW", "ORANGE", "RED"]
DISCLAIMER = ("Relative severity from forecast rain (MCG flood-risk engine, ERA5 model); not a probability of "
              "waterlogging. The engine was fitted on reanalysis, not forecasts, and has not been validated "
              "against flooding on forecast input.")

router = APIRouter(prefix="/engine")
_lock = threading.Lock()
_cache: dict = {}


@lru_cache(maxsize=1)
def _engine():
    imerg_engine._engine()                                   # puts flood_ml_engine/src on the path
    from flood_engine import FloodRiskEngine
    return FloodRiskEngine("era5", root=imerg_engine.ENGINE_ROOT)


def cells() -> list[dict]:
    m = pd.read_csv(imerg_engine.ENGINE_ROOT / "data" / "mappings" / "era5_hotspot_grid_mapping.csv")
    g = m.groupby("weather_grid_id")[["grid_lat", "grid_lon"]].first().reset_index()
    return [{"id": r.weather_grid_id, "lat": round(float(r.grid_lat), 2), "lon": round(float(r.grid_lon), 2)} for r in g.itertuples()]


def to_engine_hours(df: pd.DataFrame) -> pd.DataFrame:
    """Open-Meteo hourly rows (weather_grid_id, time, precip[, soil]) -> the engine's hourly input:
    timestamp_utc H, rain_1h_mm = rain in [H, H+1) (Open-Meteo's value stamped H+1), soil at H."""
    rain = df[["weather_grid_id", "time", "precip"]].rename(columns={"precip": "rain_1h_mm"})
    rain = rain.assign(timestamp_utc=rain.time - pd.Timedelta(hours=1)).drop(columns="time")
    if "soil" in df:
        soil = df[["weather_grid_id", "time", "soil"]].rename(columns={"time": "timestamp_utc", "soil": "soil_moisture"})
        rain = rain.merge(soil, on=["weather_grid_id", "timestamp_utc"], how="outer")
    return rain.sort_values(["weather_grid_id", "timestamp_utc"]).reset_index(drop=True)


# ---- calibration -----------------------------------------------------------------------------------

@lru_cache(maxsize=1)
def calibration() -> dict | None:
    return json.loads(CALIBRATION.read_text()) if CALIBRATION.exists() else None


def _qmap(x, m: dict, rain: bool) -> np.ndarray:
    x = np.asarray(x, float)
    src, ref = np.asarray(m["src"], float), np.asarray(m["ref"], float)
    u, inv = np.unique(src, return_inverse=True)              # tied source quantiles (many dry hours)
    r = np.bincount(inv, weights=ref) / np.bincount(inv)
    y = np.interp(x, u, r)
    hi, lo = x > u[-1], x < u[0]
    if rain:                                                   # beyond the fitted range: scale, keep dry hours dry
        y[hi] = x[hi] * (r[-1] / u[-1]) if u[-1] > 0 else x[hi]
        y[x <= 0] = 0.0
    else:
        y[hi] = x[hi] - u[-1] + r[-1]
        y[lo] = x[lo] - u[0] + r[0]
    return np.where(np.isnan(x), np.nan, y)


def apply_calibration(df: pd.DataFrame, model: str) -> pd.DataFrame:
    cal = calibration()
    if not cal:
        return df
    out = df.copy()
    if model in cal["rain"]:
        out["rain_1h_mm"] = _qmap(out.rain_1h_mm, cal["rain"][model], rain=True)
    if cal.get("soil") and "soil_moisture" in out:
        out["soil_moisture"] = _qmap(out.soil_moisture, cal["soil"], rain=False)
    return out


# ---- forecast --------------------------------------------------------------------------------------

def fetch_raw() -> tuple[list, str]:
    """Open-Meteo's answer for the 5 cells (one item per cell), trying each host in turn."""
    cs = cells()
    params = {"latitude": ",".join(str(c["lat"]) for c in cs), "longitude": ",".join(str(c["lon"]) for c in cs),
              "hourly": f"precipitation,{SOIL_VAR}", "models": ",".join(MODELS),
              "past_days": 8, "forecast_days": 4, "timezone": "UTC"}
    err = None
    for url in HOSTS:
        try:
            r = requests.get(url, params=params, headers={"User-Agent": USER_AGENT}, timeout=(5, 30))
            r.raise_for_status()
            data = r.json()
            if not isinstance(data, list) or len(data) != len(cs):
                raise ValueError("unexpected answer")
            return data, url.split("/")[2]
        except (requests.RequestException, ValueError) as e:
            err = e
    raise RuntimeError(f"Open-Meteo didn't answer ({type(err).__name__})")


def parse(data: list) -> dict[str, pd.DataFrame]:
    """{model: engine hourly input} from Open-Meteo's answer."""
    out = {}
    for m in MODELS:
        rows = []
        for c, d in zip(cells(), data):
            h = d["hourly"]
            rows.append(pd.DataFrame({
                "weather_grid_id": c["id"], "time": pd.to_datetime(h["time"], utc=True),
                "precip": pd.to_numeric(pd.Series(h.get(f"precipitation_{m}")), errors="coerce"),
                "soil": pd.to_numeric(pd.Series(h.get(f"{SOIL_VAR}_{SOIL_MODEL}")), errors="coerce")}))
        out[m] = to_engine_hours(pd.concat(rows, ignore_index=True))
    return out


def fetch_forecast() -> tuple[dict[str, pd.DataFrame], str]:
    data, host = fetch_raw()
    return parse(data), f"Open-Meteo forecast API ({host})"


# ---- the database copy (written by the scheduled job) ----------------------------------------------

def push() -> bool:
    """Fetch the forecast and save it, unless the database already has a newer copy."""
    data, host = fetch_raw()
    fetched = datetime.now(timezone.utc)
    body = gzip.compress(json.dumps({"fetched_at": fetched.isoformat(), "host": host, "data": data}).encode())
    with db.connect() as conn:
        row = conn.execute(db.q(
            """INSERT INTO {snapshots} (key, generated_at, body) VALUES (%s, %s, %s)
               ON CONFLICT (key) DO UPDATE SET generated_at = EXCLUDED.generated_at, body = EXCLUDED.body, updated_at = now()
               WHERE {snapshots}.generated_at < EXCLUDED.generated_at
               RETURNING key"""), (STORE_KEY, fetched, body)).fetchone()
    return row is not None


def stored() -> dict | None:
    """The saved forecast: {fetched_at, host, data}, or None."""
    if not db.configured():
        return None
    with db.connect() as conn:
        row = conn.execute(db.q("SELECT body FROM {snapshots} WHERE key = %s"), (STORE_KEY,)).fetchone()
    return json.loads(gzip.decompress(row["body"]).decode()) if row else None


def from_store(issued: pd.Timestamp) -> tuple[dict[str, pd.DataFrame], str] | None:
    try:
        s = stored()
    except Exception:                                   # the database being unreachable must not break the page
        return None
    if not s:
        return None
    fetched = pd.Timestamp(s["fetched_at"])
    if not (pd.Timedelta(0) <= issued - fetched.floor("h") <= STORE_MAX_AGE):
        return None
    when = fetched.tz_convert("Asia/Kolkata").strftime("%d %b %H:%M")
    return parse(s["data"]), f"Open-Meteo forecast API ({s['host']}), fetched {when} IST by Agrim's scheduled job"


def _peak(hourly: pd.DataFrame, t0, t1) -> pd.DataFrame:
    """Worst level, then highest risk, per hotspot over prediction times [t0, t1); unavailable hours skipped."""
    w = hourly[(hourly.prediction_time_utc >= t0) & (hourly.prediction_time_utc < t1)]
    ok = w[w.warning_level.isin(ORDER)].assign(_l=lambda d: d.warning_level.map({k: i for i, k in enumerate(ORDER)}))
    peak = ok.sort_values(["hotspot_id", "_l", "risk_score"]).groupby("hotspot_id").tail(1).set_index("hotspot_id")
    n_ok = ok.groupby("hotspot_id").size()
    return peak.assign(hours_ok=n_ok)


def _consensus(levels: list[str]) -> str:
    """The highest level that more than half of the models reach (3 models: the middle one)."""
    if not levels:
        return "UNAVAILABLE"
    idx = sorted(ORDER.index(l) for l in levels)
    return ORDER[idx[(len(idx) - 1) // 2] if len(idx) % 2 else idx[len(idx) // 2 - 1]]


def score(inputs: dict[str, pd.DataFrame], issued: pd.Timestamp) -> dict:
    e = _engine()
    links = imerg_engine.mcg_links()
    names = e.vuln.set_index("hotspot_id").hotspot_name_clean
    wins = {"next_24h": (issued + pd.Timedelta(hours=1), issued + pd.Timedelta(hours=25)),
            "day_2": (issued + pd.Timedelta(hours=25), issued + pd.Timedelta(hours=49))}
    per_model, inputs_meta = {}, {}
    for m, hourly in inputs.items():
        before = hourly[hourly.timestamp_utc < issued]
        x = apply_calibration(hourly, m)
        feats = e.build_features(x)
        feats["data_flag"] = "forecast"
        need = feats[(feats.prediction_time_utc >= wins["next_24h"][0]) & (feats.prediction_time_utc < wins["day_2"][1])]
        risk = e.risk(e.hazard(need.reset_index(drop=True)))
        per_model[m] = {k: _peak(risk, *t) for k, t in wins.items()}
        inputs_meta[m] = {
            "history_hours": int(before.groupby("weather_grid_id").rain_1h_mm.apply(lambda s: s.notna().sum()).min()),
            "forecast_hours": int(hourly[hourly.timestamp_utc >= issued].groupby("weather_grid_id").rain_1h_mm.apply(lambda s: s.notna().sum()).min()),
            "rain_next_24h_max_mm": round(float(x[(x.timestamp_utc >= issued) & (x.timestamp_utc < issued + pd.Timedelta(hours=24))]
                                                .groupby("weather_grid_id").rain_1h_mm.sum(min_count=1).max()), 1),
        }
    windows = {}
    for k, (t0, t1) in wins.items():
        rows = []
        for hid in sorted(e._hot.hotspot_id.unique()):
            by = {}
            for m in inputs:
                p = per_model[m][k]
                if hid in p.index:
                    r = p.loc[hid]
                    by[m] = {"level": r.warning_level, "risk": round(float(r.risk_score), 1), "hazard": round(float(r.hazard_index), 1),
                             "peak_at": r.prediction_time_utc.tz_convert("Asia/Kolkata").isoformat(), "hours": int(r.hours_ok)}
                else:
                    by[m] = {"level": "UNAVAILABLE"}
            levels = [v["level"] for v in by.values() if v["level"] in ORDER]
            lv = _consensus(levels)
            first = next((per_model[m][k].loc[hid] for m in inputs if hid in per_model[m][k].index), None)
            flags = sorted({f for f in (str(first.uncertainty_flags).split(";") if first is not None else []) if f})
            if len(levels) < len(inputs):
                flags.append("some_models_unavailable")
            if any(0 < v.get("hours", 0) < 24 for v in by.values()):
                flags.append("hours_missing")                      # scored on the hours that have all inputs
            if levels and max(ORDER.index(l) for l in levels) - min(ORDER.index(l) for l in levels) >= 2:
                flags.append("models_disagree")
            rows.append({"hotspot_id": int(hid), "name": names.get(hid), "mcg_ids": links.get(int(hid), []), "level": lv,
                         "level_max": ORDER[max(ORDER.index(l) for l in levels)] if levels else "UNAVAILABLE",
                         "V": round(float(first.V), 1) if first is not None else None, "models": by, "flags": flags})
        windows[k] = {"start": t0.tz_convert("Asia/Kolkata").isoformat(), "end": t1.tz_convert("Asia/Kolkata").isoformat(),
                      "counts": {l: sum(1 for r in rows if r["level"] == l) for l in ORDER + ["UNAVAILABLE"]}, "hotspots": rows}
    return {"windows": windows, "inputs": inputs_meta}


def caveats(issued: pd.Timestamp, cal: dict | None) -> list[str]:
    c = ["Forecast rain, not observed rain. The engine was fitted on ERA5-Land reanalysis (Jun-Sep 2023-25); "
         "it has not been validated on forecast input or against flooding.",
         "The 168 h before now come from the same forecast models' recent runs, not from gauges or satellites.",
         "Soil moisture: ECMWF IFS 0-7 cm for every model run (GFS and ICON give other soil layers).",
         "Each model is scored separately; the colour is the level most models reach, and every model's level is listed."]
    c.append(f"Inputs quantile-mapped to the engine's ERA5 inputs (fit on Jun-Sep {cal['fit_years'][0]}-{cal['fit_years'][-1]} "
             "archived forecasts)." if cal else "Inputs NOT calibrated: data/model/engine_live_calibration.json is missing.")
    if issued.tz_convert("Asia/Kolkata").month not in (6, 7, 8, 9):
        c.append("Outside the June-September monsoon the engine was built for; its thresholds come from monsoon months.")
    return c


def live(now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    issued = pd.Timestamp(now).tz_convert("UTC").floor("h")
    with _lock:
        hit = _cache.get("live")
        if hit and hit["issued"] == issued:
            return hit["body"]
        try:
            try:
                inputs, source = fetch_forecast()
            except RuntimeError:
                got = from_store(issued)                        # Open-Meteo refused: the scheduled job's copy
                if got is None:
                    raise
                inputs, source = got
            body = score(inputs, issued)
        except Exception as e:                                  # serve the last result for a while, marked stale
            if hit and time.time() - hit["at"] < STALE_OK_S:
                return {**hit["body"], "stale": True, "stale_reason": f"{type(e).__name__}: forecast refresh failed"}
            raise
        cal = calibration()
        body = {
            "issued_at": issued.tz_convert("Asia/Kolkata").isoformat(), "kind": "forecast", "stale": False,
            "source": source, "models": {m: MODEL_NAMES[m] for m in MODELS},
            "engine_model": "ERA5 model (hourly rain + 0-7 cm soil moisture), flood_ml_engine",
            "calibration": None if not cal else {"fit_years": cal["fit_years"], "built_at": cal["built_at"]},
            **body,
            "not_assessable": [{"hotspot_id": int(r.hotspot_id), "name": r.hotspot_name_clean, "reason": r.vulnerability_status,
                                "mcg_ids": imerg_engine.mcg_links().get(int(r.hotspot_id), [])}
                               for r in _engine().unscored_hotspots().itertuples()],
            "actions": _engine().risk_cfg["operational_actions"], "vuln_floor": float(_engine().risk_cfg["vuln_floor"]),
            "caveats": caveats(issued, cal), "disclaimer": DISCLAIMER,
        }
        _cache["live"] = {"issued": issued, "at": time.time(), "body": body}
        return body


@router.get("/live")
def engine_live():
    try:
        return live()
    except (ImportError, OSError) as e:
        raise HTTPException(503, f"The MCG risk engine isn't available on this server ({type(e).__name__}).")
    except RuntimeError as e:
        raise HTTPException(502, str(e))


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("action", choices=["push", "status"])
    act = a.parse_args().action
    if act == "push":
        print("Saved to the database." if push() else "Not saved (the database copy is newer).")
    else:
        s = stored()
        print(json.dumps({"fetched_at": s["fetched_at"], "host": s["host"]} if s else None))


if __name__ == "__main__":
    main()
