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
Nothing is filled in: a missing hour stays missing. A model with no usable hour in a window, or rated low risk
with hours missing, gives no assessment for it; a hotspot no model can assess is UNAVAILABLE (grey).
Every result carries the flag weather_qc:forecast. Experimental: not validated against flooding.
The result has the same shape as the simulator's replay (api/engine_view.py).

Open-Meteo refuses Render's shared address at times (HTTP 429), so the scheduled GitHub job
(.github/workflows/forecast.yml) also saves the raw forecast to the database; when the server
can't fetch, it scores that copy. Forecast data older than FRESH_MAX is not used: every hotspot is
then UNAVAILABLE (grey), never shown as low risk.

  GET /engine/live                    scored at most once an hour, kept for the hour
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
from api import engine_view as view
from api import engine as imerg_engine
from api.weather import HOSTS
from pipeline.config import ROOT, USER_AGENT

MODELS = ("ecmwf_ifs", "gfs_seamless", "icon_seamless")
MODEL_NAMES = {"ecmwf_ifs": "ECMWF IFS", "gfs_seamless": "GFS", "icon_seamless": "ICON"}
SOIL_MODEL = "ecmwf_ifs"
SOIL_VAR = "soil_moisture_0_to_7cm"
CALIBRATION = ROOT / "data" / "model" / "engine_live_calibration.json"
HISTORY_H = 168
WINDOW_H = 24                                           # hours in each window (next 24 h, 24-48 h)
RETRY_S = 600                                           # after a failed fetch, wait before asking Open-Meteo again
STORE_KEY = "engine_live_inputs"
FRESH_MAX = pd.Timedelta(hours=14)                      # the scheduled job saves a copy every 12 h, plus slack
ORDER = view.LEVELS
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


def _utcnow() -> datetime:
    """The time now, when a forecast is fetched (the tests set it)."""
    return datetime.now(timezone.utc)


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


def from_store(issued: pd.Timestamp) -> dict | None:
    """The scheduled job's copy, if it is fresh enough: {inputs, source, fetched}."""
    try:
        s = stored()
    except Exception:                                   # the database being unreachable must not break the page
        return None
    if not s:
        return None
    fetched = pd.Timestamp(s["fetched_at"])
    if not (pd.Timedelta(0) <= issued - fetched.floor("h") <= FRESH_MAX):
        return None
    when = fetched.tz_convert("Asia/Kolkata").strftime("%d %b %H:%M")
    return {"inputs": parse(s["data"]), "fetched": fetched,
            "source": f"Open-Meteo forecast API ({s['host']}), fetched {when} IST by Agrim's scheduled job"}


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


def _ist(ts) -> str:
    return pd.Timestamp(ts).tz_convert("Asia/Kolkata").isoformat()


def score(inputs: dict[str, pd.DataFrame], issued: pd.Timestamp, *,
          traces: dict[str, dict[str, pd.DataFrame]] | None = None) -> dict:
    """Every listed hotspot in the next 24 h and the 24 h after, from each model's forecast; the level
    shown is the one most models reach (api/engine_view.py shape)."""
    e = _engine()
    bases = imerg_engine.bases()
    wins = {"next_24h": (issued + pd.Timedelta(hours=1), issued + pd.Timedelta(hours=25)),
            "day_2": (issued + pd.Timedelta(hours=25), issued + pd.Timedelta(hours=49))}
    per_model, inputs_meta = {}, {}
    for m, hourly in inputs.items():
        before = hourly[hourly.timestamp_utc < issued]
        x = apply_calibration(hourly, m)
        feats = e.build_features(x)
        feats["data_flag"] = "forecast"
        need = feats[(feats.prediction_time_utc >= wins["next_24h"][0]) & (feats.prediction_time_utc < wins["day_2"][1])]
        hz = e.hazard(need.reset_index(drop=True))
        risk = e.risk(hz)
        if traces is not None:
            traces[m] = {"raw": hourly, "calibrated": x, "features": hz, "risk": risk}
        # The forecast's own (uncalibrated) rain, for the amounts shown to people.
        raw = e.build_features(hourly).set_index(["weather_grid_id", "prediction_time_utc"])
        above = risk[risk.warning_level.isin(["YELLOW", "ORANGE", "RED"])]
        rain = {}
        for k, (t0, t1) in wins.items():
            w = raw[(raw.index.get_level_values(1) >= t0) & (raw.index.get_level_values(1) < t1)][e.rain_col]
            rain[k] = {}
            for cell, g in w.groupby(level=0):
                ok = g.dropna()
                wet = len(ok) and ok.max() > 0
                rain[k][cell] = {"total": float(ok.sum()) if len(ok) else None, "peak": float(ok.max()) if len(ok) else None,
                                 "peak_hour": _ist(ok.idxmax()[1] - pd.Timedelta(hours=1)) if wet else None}
        per_model[m] = {
            "peak": {k: _peak(risk, *t) for k, t in wins.items()},
            "onset": {k: above[(above.prediction_time_utc >= t0) & (above.prediction_time_utc < t1)].groupby("hotspot_id").prediction_time_utc.min()
                      for k, (t0, t1) in wins.items()},
            "hz": hz.set_index(["weather_grid_id", "prediction_time_utc"]), "raw": raw, "rain": rain,
        }
        inputs_meta[m] = {
            "history_hours": int(before.groupby("weather_grid_id").rain_1h_mm.apply(lambda s: s.notna().sum()).min()),
            "forecast_hours": int(hourly[hourly.timestamp_utc >= issued].groupby("weather_grid_id").rain_1h_mm.apply(lambda s: s.notna().sum()).min()),
        }
    scored = set(int(h) for h in e._hot.hotspot_id.unique())
    windows = {}
    for k, (t0, t1) in wins.items():
        rows = []
        for hid, b in bases.items():
            if hid not in scored:
                rows.append(view.unavailable_row(b, b["static"]["status"] if b["static"]["V"] is None else "not_linked"))
                continue
            by = {}
            for m in inputs:
                p = per_model[m]["peak"][k]
                if hid in p.index:
                    r = p.loc[hid]
                    by[m] = {"level": r.warning_level, "risk": round(float(r.risk_score), 1), "hazard": round(float(r.hazard_index), 1),
                             "peak_at": _ist(r.prediction_time_utc), "hours": int(r.hours_ok)}
                    if r.warning_level == "GREEN" and int(r.hours_ok) < WINDOW_H:
                        # Low risk on part of the window says nothing about the missing hours: no assessment.
                        by[m] = {"level": "UNAVAILABLE", "hours": int(r.hours_ok)}
                else:
                    by[m] = {"level": "UNAVAILABLE"}
            levels = [v["level"] for v in by.values() if v["level"] in ORDER]
            lv = _consensus(levels)
            if lv == "UNAVAILABLE":
                rows.append(view.unavailable_row(b, "no_weather", ["weather_qc:forecast"], {"models": by}))
                continue
            # The model that sets the level (at the consensus level, the highest risk): its peak hour and reasons.
            mr = max((m for m in by if by[m]["level"] == lv), key=lambda m: by[m]["risk"])
            rep = per_model[mr]["peak"][k].loc[hid]
            key = (rep.weather_grid_id, rep.prediction_time_utc)
            c = per_model[mr]["hz"].loc[key]
            rw = per_model[mr]["raw"].loc[key]
            comp = {"c_intensity": c["c_intensity"], "c_accumulation": c["c_accumulation"], "c_anomaly_wet": c["c_anomaly_wet"],
                    "c_wetness": c["c_wetness"], "anomaly_pct": c["anomaly_pct_vs_2023_25"], "soil_moisture": c["soil_moisture"],
                    "rain_3h_mm": rw["rain_3h_mm"], "rain_24h_mm": rw["rain_24h_mm"]}
            cell_rain = [per_model[m]["rain"][k].get(rep.weather_grid_id) for m in inputs]
            totals = [x["total"] for x in cell_rain if x and x["total"] is not None]
            wettest = max((x for x in cell_rain if x and x["peak"] is not None), key=lambda x: x["peak"], default=None)
            rain = {"min_mm": view.num(min(totals)) if totals else None, "max_mm": view.num(max(totals)) if totals else None,
                    "peak_1h_mm": view.num(wettest["peak"]) if wettest else None, "peak_hour": wettest["peak_hour"] if wettest else None,
                    "basis": "forecast", "source": "ECMWF, GFS and ICON forecasts (Open-Meteo), uncalibrated"}
            flags = sorted({f for f in str(rep.uncertainty_flags).split(";") if f})
            if len(levels) < len(inputs):
                flags.append("some_models_unavailable")
            if any(0 < v.get("hours", 0) < 24 for v in by.values()):
                flags.append("hours_missing")                      # scored on the hours that have all inputs
            if max(ORDER.index(l) for l in levels) - min(ORDER.index(l) for l in levels) >= 2:
                flags.append("models_disagree")
            onset = per_model[mr]["onset"][k]
            rows.append(view.assessed_row(
                b, lv, onset_at=_ist(onset[hid]) if hid in onset.index else None, peak_at=_ist(rep.prediction_time_utc),
                rain=rain, comp=comp, basis="forecast", flags=flags,
                risk={"hazard": view.num(rep.hazard_index), "hazard_band": rep.hazard_band, "risk": view.num(rep.risk_score),
                      "risk_lo": view.num(rep.risk_score_lo), "risk_hi": view.num(rep.risk_score_hi),
                      "level_upper": rep.warning_level_upper, "level_max": ORDER[max(ORDER.index(l) for l in levels)],
                      "peak_hour": _ist(rep.prediction_time_utc), "set_by": MODEL_NAMES[mr]},
                extra={"models": by}))
        rows = view.order_rows(rows)
        windows[k] = {"start": _ist(t0), "end": _ist(t1), "counts": view.counts(rows),
                      "rain_max_mm": max((r["rain"]["max_mm"] for r in rows if r["rain"] and r["rain"]["max_mm"] is not None), default=None),
                      "hotspots": rows}
    return {"windows": windows, "inputs": inputs_meta}


def caveats(issued: pd.Timestamp, cal: dict | None) -> list[str]:
    c = ["Experimental: forecast rain, not observed rain. The engine was fitted on ERA5-Land reanalysis (Jun-Sep 2023-25); "
         "it has not been validated on forecast input or against enough observed flooding.",
         "The 168 h before now come from the same forecast models' recent runs, not from gauges or satellites.",
         "Soil moisture: ECMWF IFS 0-7 cm for every model run (GFS and ICON give other soil layers).",
         "Each weather model is scored separately; the level shown is the one most of them reach. Agreement between "
         "models is not a statistical confidence.",
         "Risk levels are relative severity, not probabilities of waterlogging."]
    c.append(f"Inputs quantile-mapped to the engine's ERA5 inputs (fit on Jun-Sep {cal['fit_years'][0]}-{cal['fit_years'][-1]} "
             "archived forecasts)." if cal else "Inputs NOT calibrated: data/model/engine_live_calibration.json is missing.")
    if issued.tz_convert("Asia/Kolkata").month not in (6, 7, 8, 9):
        c.append("Outside the June-September monsoon the engine was built for; its thresholds come from monsoon months.")
    return c


def inputs_for(issued: pd.Timestamp) -> dict | None:
    """Forecast inputs fresh enough to score at `issued`: {inputs, source, fetched}. Fetches at most once an
    hour (and not again for RETRY_S after a failure); falls back to the scheduled job's database copy."""
    have = _cache.get("inputs")
    fresh = have and issued - have["fetched"].floor("h") < pd.Timedelta(hours=1)
    if not fresh and time.time() - _cache.get("fail_at", 0) > RETRY_S:
        try:
            data, host = fetch_raw()
            have = _cache["inputs"] = {"inputs": parse(data), "fetched": pd.Timestamp(_utcnow()),
                                       "source": f"Open-Meteo forecast API ({host})"}
        except RuntimeError:
            _cache["fail_at"] = time.time()
            got = from_store(issued)
            if got and (not have or got["fetched"] > have["fetched"]):
                have = _cache["inputs"] = got
    if have and pd.Timedelta(0) <= issued - have["fetched"].floor("h") <= FRESH_MAX:
        return have
    return None


def _envelope(issued: pd.Timestamp, available: bool, windows: dict, extra: dict) -> dict:
    e = _engine()
    actions = e.risk_cfg["operational_actions"]
    floor = float(e.risk_cfg["vuln_floor"])
    cal = calibration()
    bases = imerg_engine.bases()
    return {
        "mode": "forecast", "issued_at": _ist(issued), "date": issued.tz_convert("Asia/Kolkata").date().isoformat(),
        "available": available, "stale": not available, **extra,
        "models": {m: MODEL_NAMES[m] for m in MODELS},
        "engine_model": "ERA5 model: hourly rain + 0-7 cm soil moisture, Isolation Forest anomaly, x static vulnerability",
        "calibration": None if not cal else {"fit_years": cal["fit_years"], "built_at": cal["built_at"]},
        "windows": windows, "hotspots_total": len(bases), "assessable": sum(1 for b in bases.values() if b["static"]["V"] is not None),
        "levels": view.level_meta(actions), "actions": actions, "vuln_floor": floor,
        "formula": f"risk = hazard x ({floor:g} + {1 - floor:g} x V/100)",
        "caveats": caveats(issued, cal), "disclaimer": DISCLAIMER,
    }


def unavailable(issued: pd.Timestamp, why: str = "no_forecast") -> dict:
    """No usable forecast: every hotspot grey (UNAVAILABLE), never shown as low risk."""
    windows = {}
    for k, h in (("next_24h", 1), ("day_2", 25)):
        rows = [view.unavailable_row(b, why) for b in imerg_engine.bases().values()]
        windows[k] = {"start": _ist(issued + pd.Timedelta(hours=h)), "end": _ist(issued + pd.Timedelta(hours=h + 24)),
                      "counts": view.counts(rows), "rain_max_mm": None, "hotspots": rows}
    return _envelope(issued, False, windows, {"source": None, "fetched_at": None, "data_age_hours": None,
                                              "unavailable_reason": "No forecast newer than "
                                              f"{int(FRESH_MAX.total_seconds() // 3600)} h could be loaded."})


def live_snapshot(now: datetime | None = None) -> dict:
    """Return the forecast and its supporting frames from the same cache entry."""
    now = now or datetime.now(timezone.utc)
    issued = pd.Timestamp(now).tz_convert("UTC").floor("h")
    with _lock:
        hit = _cache.get("live")
        if hit and hit["issued"] == issued and time.time() < hit["until"]:
            return hit
        got = inputs_for(issued)
        traces = {}
        if got is None:
            body, until = unavailable(issued), time.time() + RETRY_S
        else:
            res = score(got["inputs"], issued, traces=traces)
            age = (issued - got["fetched"].floor("h")).total_seconds() / 3600
            body = _envelope(issued, True, res["windows"], {
                "source": got["source"], "fetched_at": _ist(got["fetched"].floor("s")), "data_age_hours": round(age, 1),
                "inputs": res["inputs"]})
            until = float("inf")
        snapshot = _cache["live"] = {"issued": issued, "until": until, "body": body, "traces": traces}
        return snapshot


def live(now: datetime | None = None) -> dict:
    return live_snapshot(now)["body"]


def rain_now(now: datetime | None = None, hours: int = 3) -> dict | None:
    """The heaviest hourly rain any model forecasts at any of the 5 cells in the `hours` before and after
    now (uncalibrated), from the inputs already loaded; None when there are none."""
    now = pd.Timestamp(now or datetime.now(timezone.utc)).tz_convert("UTC")
    with _lock:
        got = inputs_for(now.floor("h"))
    if not got:
        return None
    best = None
    for m, df in got["inputs"].items():
        w = df[(df.timestamp_utc >= now - pd.Timedelta(hours=hours)) & (df.timestamp_utc <= now + pd.Timedelta(hours=hours))]
        w = w[w.rain_1h_mm.notna()]
        if len(w):
            r = w.loc[w.rain_1h_mm.idxmax()]
            if best is None or r.rain_1h_mm > best["mm"]:
                best = {"mm": round(float(r.rain_1h_mm), 1), "at": _ist(r.timestamp_utc), "model": MODEL_NAMES[m], "cell": r.weather_grid_id}
    return {"max_mm_per_h": best["mm"] if best else None, "at_time": best["at"] if best else None,
            "model": best["model"] if best else None, "fetched_at": _ist(got["fetched"].floor("s")), "source": got["source"]}


def rain_at(lat: float, lon: float, now: datetime | None = None) -> dict:
    """ECMWF's forecast rain at the nearest of the engine's 5 cells, the last 1 h and 3 h (a model estimate,
    not a gauge), from the inputs already loaded."""
    now = pd.Timestamp(now or datetime.now(timezone.utc)).tz_convert("UTC")
    with _lock:
        got = inputs_for(now.floor("h"))
    if not got or SOIL_MODEL not in got["inputs"]:
        return {"last_1h_mm": None, "last_3h_mm": None, "label": "model estimate (no forecast loaded)"}
    c = min(cells(), key=lambda c: (c["lat"] - lat) ** 2 + ((c["lon"] - lon) * np.cos(np.radians(lat))) ** 2)
    df = got["inputs"][SOIL_MODEL]
    s = df[df.weather_grid_id == c["id"]].set_index("timestamp_utc").rain_1h_mm
    t = now.floor("h")
    last = lambda h: s[(s.index >= t - pd.Timedelta(hours=h)) & (s.index < t)].dropna()   # noqa: E731
    one, three = last(1), last(3)
    return {"last_1h_mm": round(float(one.sum()), 1) if len(one) else None,
            "last_3h_mm": round(float(three.sum()), 1) if len(three) else None, "grid_point": c["id"],
            "label": "model estimate (ECMWF IFS forecast, 0.1 deg cell), not a rain gauge"}


@router.get("/live")
def engine_live():
    try:
        return live()
    except (ImportError, OSError) as e:
        raise HTTPException(503, f"The MCG risk engine isn't available on this server ({type(e).__name__}).")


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
