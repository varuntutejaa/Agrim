"""The MCG flood-risk engine (flood_ml_engine/): Agrim's one risk system. This module is its simulator side.

The engine scores MCG's listed waterlogging hotspots (155; 131 with verified coordinates) from rain and
soil moisture, with an Isolation Forest for unusual rain, times each hotspot's static vulnerability
(terrain, land cover and the causes MCG documented; K-Means profiles). Warning levels GREEN / YELLOW /
ORANGE / RED from its hazard x vulnerability matrix, with MCG actions. Scores are relative severity,
NOT probabilities of waterlogging (flood_ml_engine/INTEGRATION.md).

Simulator mode replays the engine's IMERG model on the satellite rain recorded then (Jun-Sep 2023-2026):
a historical storm replay, not a forecast that was available at the time. Live forecasts use the
engine's ERA5 model (api/engine_live.py). Both give the same result shape (api/engine_view.py).
  GET /engine/hotspots        static vulnerability of every listed hotspot (live and simulator)
  GET /engine/at?date=D       simulator mode: every hotspot in the 24 h from 08:30 IST on D (next_24h)
                              and on D + 1 (day_2), the windows the site uses
  GET /engine/health          engine status
Each engine hotspot is joined to the map's MCG points (web/public/layers/mcg_points.json): by
place and name, else by MCG serial number ("mcg_ids").

The engine loads on first use (about 2 s, ~80 MB with the stored weather), not at start-up.
"""
import difflib
import json
import math
import re
import sys
import threading
from datetime import date as _date, timedelta
from functools import lru_cache

from fastapi import APIRouter, HTTPException

from api import engine_view as view
from pipeline.config import ROOT

ENGINE_ROOT = ROOT / "flood_ml_engine"
MCG_POINTS = ROOT / "web" / "public" / "layers" / "mcg_points.json"
DISCLAIMER = ("Relative severity from documented assumptions (MCG flood-risk engine, IMERG satellite rain); "
              "not a probability of waterlogging and not validated against flood outcomes.")

_lock = threading.Lock()
_replay_lock = threading.Lock()
router = APIRouter(prefix="/engine")


# ---- loading ---------------------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _engine():
    with _lock:
        src = str(ENGINE_ROOT / "src")
        if src not in sys.path:
            sys.path.insert(0, src)
        from flood_engine import FloodRiskEngine
        return FloodRiskEngine("imerg", root=ENGINE_ROOT)


@lru_cache(maxsize=1)
def _features():
    """The stored IMERG + soil features, read once."""
    f = _engine().stored_features()
    _exact_percentiles(_engine(), f)
    return f


def _exact_percentiles(e, f):
    """Replays match the engine's pipeline exactly (flood_ml_engine/results/, which its evaluation used).
    The engine's runtime maps Isolation Forest scores to percentiles through 1,001 saved quantiles, so
    a hazard near a band edge (e.g. 24.99 vs 25.00) can land in the next band. The pipeline used the
    share of all 2023-25 training scores below each score, rounded to 5 places; rebuild that reference
    from the same model and stored features (114k rows, under a second, about 1 MB)."""
    import numpy as np

    def inputs(df):
        X = df[e.features].astype(float).copy()
        for c in e.log1p:
            X[c] = np.log1p(X[c].clip(lower=0))
        return X

    ok = f[e.features].notna().all(axis=1)
    train = ok & f.timestamp_utc.dt.year.isin(e.cfg["train_years"])
    ref = np.sort(-e.model.score_samples(inputs(f[train])))

    def percentile(feats):
        good = feats[e.features].notna().all(axis=1).to_numpy()
        pct = np.full(len(feats), np.nan)
        if good.any():
            raw = -e.model.score_samples(inputs(feats.loc[good]))
            pct[good] = np.round(np.searchsorted(ref, raw, side="left") / len(ref), 5)
        return pct

    e.anomaly_percentile = percentile


def _norm(s: str) -> str:
    s = re.sub(r"\(.*?\)", " ", str(s).lower())
    s = s.replace("sec ", "sector ").replace("sec-", "sector ")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def _km(a_lat, a_lon, b_lat, b_lon) -> float:
    return math.hypot((a_lat - b_lat) * 110.57, (a_lon - b_lon) * 111.32 * math.cos(math.radians(a_lat)))


@lru_cache(maxsize=1)
def mcg_links() -> dict[int, list[str]]:
    """Engine hotspot_id -> the map's MCG point ids. A point takes the engine hotspot at the same
    place (50 m) with a matching name; failing that, the one with its MCG serial number."""
    v = _engine().vuln
    rows = [(int(r.hotspot_id), _norm(r.hotspot_name_clean), r.latitude, r.longitude,
             r.vulnerability_status != "not_scored_unverified_coordinates") for r in v.itertuples()]
    by_id = {r[0]: r for r in rows}
    links: dict[int, list[str]] = {}
    for p in json.loads(MCG_POINTS.read_text())["points"]:
        name = _norm(p["name"])
        m = re.match(r"MCG-(\d+)", p["id"])
        serial = int(m.group(1)) if m else None
        close = [r for r in rows if r[2] == r[2] and _km(p["lat"], p["lon"], r[2], r[3]) <= 0.05
                 and difflib.SequenceMatcher(None, name, r[1]).ratio() >= 0.6]
        if close:
            # Best name; then its own serial (MCG keeps some duplicate entries, e.g. 125/141); then scored.
            hid = max(close, key=lambda r: (round(difflib.SequenceMatcher(None, name, r[1]).ratio(), 2),
                                            r[0] == serial, r[4]))[0]
        else:
            hid = serial if serial in by_id else None
        if hid is not None:
            links.setdefault(hid, []).append(p["id"])
    return links


# ---- results ---------------------------------------------------------------------------------------

def _num(x):
    return view.num(x)


@lru_cache(maxsize=1)
def bases() -> dict[int, dict]:
    """Every listed hotspot: id, name, the map's MCG point ids and its static vulnerability (both modes)."""
    links = mcg_links()
    return {int(r.hotspot_id): {"hotspot_id": int(r.hotspot_id), "name": r.hotspot_name_clean,
                                "mcg_ids": links.get(int(r.hotspot_id), []), "static": view.static_info(r)}
            for r in _engine().vuln.itertuples()}


def hotspots() -> dict:
    """Static vulnerability of every listed hotspot."""
    out = [{"hotspot_id": b["hotspot_id"], "name": b["name"], "mcg_ids": b["mcg_ids"],
            **{k: b["static"][k] for k in ("ward", "zone", "V", "tier", "rank", "status", "profile", "profile_text", "top_driver", "cause")}}
           for b in bases().values()]
    return {"hotspots": out, "scored": sum(1 for h in out if h["V"] is not None), "disclaimer": DISCLAIMER}


def _ist(ts) -> str:
    return ts.tz_convert("Asia/Kolkata").isoformat()


def replay_window_frames(start: str):
    """The IMERG inputs and unrounded hourly results behind a replay window."""
    # A cold server can receive map and point requests together. Load the stored
    # features and build the reference percentiles once before scoring either.
    with _replay_lock:
        return _replay_window_frames(start)


@lru_cache(maxsize=4)
def _replay_window_frames(start: str):
    import pandas as pd
    e, f = _engine(), _features()
    t0 = pd.Timestamp(f"{start}T03:00:00Z")
    rows = f[(f.prediction_time_utc >= t0) & (f.prediction_time_utc < t0 + pd.Timedelta(hours=24))].reset_index(drop=True)
    if rows.empty:
        raise ValueError(f"The engine's stored satellite rain doesn't cover {start} (Jun-Sep 2023-2026 only)")
    hz = e.hazard(rows)
    return rows, hz, e.risk(hz)


def window(start: str) -> dict:
    """The peak warning over the 24 h from 08:30 IST, with rain, reasons and advice."""
    e = _engine()
    rows, hz, hourly = replay_window_frames(start)
    order = {k: i for i, k in enumerate(e.risk_cfg["warning_levels"] + ["UNAVAILABLE"])}
    hourly = hourly.assign(_lvl=hourly.warning_level.map(order))    # same peak rule as the engine's replay()
    peak = hourly.sort_values(["hotspot_id", "_lvl", "risk_score"]).groupby("hotspot_id").tail(1).set_index("hotspot_id")
    onset = hourly[hourly.warning_level.isin(["YELLOW", "ORANGE", "RED"])].groupby("hotspot_id").prediction_time_utc.min()
    comp = hz.set_index(["weather_grid_id", "prediction_time_utc"])
    rain = {}
    for unit, g in rows.groupby("weather_grid_id"):
        r1 = g.rain_1h_mm
        i = r1.idxmax() if r1.notna().any() and r1.max() > 0 else None
        rain[unit] = {"min_mm": _num(r1.sum(min_count=1)), "max_mm": _num(r1.sum(min_count=1)),
                      "peak_1h_mm": _num(r1.max()), "peak_hour": _ist(g.timestamp_utc[i]) if i is not None else None,
                      "basis": "recorded", "source": "IMERG satellite rain"}
    out = []
    for hid, b in bases().items():
        if hid not in peak.index:
            out.append(view.unavailable_row(b, b["static"]["status"] if b["static"]["V"] is None else "no_weather"))
            continue
        p = peak.loc[hid]
        flags = [x for x in str(p.uncertainty_flags).split(";") if x]
        if p.warning_level not in view.LEVELS:
            out.append(view.unavailable_row(b, "no_weather", flags))
            continue
        c = comp.loc[(p.weather_grid_id, p.prediction_time_utc)]
        cd = {k: c[k] for k in ("c_intensity", "c_accumulation", "c_anomaly_wet", "c_wetness", "rain_3h_mm", "rain_24h_mm", "soil_moisture")}
        cd["anomaly_pct"] = c["anomaly_pct_vs_2023_25"]
        # Every input the engine's anomaly model reads, at the hour that set the level (as stored, rounded for display).
        model_inputs = {k: _num(c[k]) if k != "soil_moisture" else view.num(c[k], 3) for k in e.features}
        out.append(view.assessed_row(
            b, p.warning_level, onset_at=_ist(onset[hid]) if hid in onset.index else None, peak_at=_ist(p.prediction_time_utc),
            rain=rain.get(p.weather_grid_id), comp=cd, basis="recorded", flags=flags,
            risk={"hazard": _num(p.hazard_index), "hazard_band": p.hazard_band, "risk": _num(p.risk_score),
                  "risk_lo": _num(p.risk_score_lo), "risk_hi": _num(p.risk_score_hi), "level_upper": p.warning_level_upper,
                  "peak_hour": _ist(p.prediction_time_utc)},
            extra={"model_inputs": model_inputs}))
    out = view.order_rows(out)
    end = (_date.fromisoformat(start) + timedelta(days=1)).isoformat()
    return {"start": f"{start}T08:30:00+05:30", "end": f"{end}T08:30:00+05:30", "counts": view.counts(out),
            "provisional": any("weather_qc:imerg_provisional" in h["details"]["flags"] for h in out),
            "rain_max_mm": max((h["rain"]["max_mm"] for h in out if h["rain"] and h["rain"]["max_mm"] is not None), default=None),
            "hotspots": out}


@lru_cache(maxsize=32)
def at(date: str) -> dict:
    """Simulator mode: a historical storm replay of the two windows the site shows for that day."""
    d = _date.fromisoformat(date)
    nxt = (d + timedelta(days=1)).isoformat()
    e = _engine()
    actions = e.risk_cfg["operational_actions"]
    floor = float(e.risk_cfg["vuln_floor"])
    return {
        "mode": "replay", "date": date, "issued_at": None, "available": True, "stale": False,
        "source": "IMERG V07 satellite rain (NASA), recorded, with ERA5-Land soil moisture",
        "engine_model": "IMERG model: satellite rain + soil moisture, Isolation Forest anomaly, x static vulnerability",
        "windows": {"next_24h": window(date), "day_2": window(nxt)},
        "hotspots_total": len(bases()), "assessable": sum(1 for b in bases().values() if b["static"]["V"] is not None),
        "levels": view.level_meta(actions), "actions": actions, "vuln_floor": floor,
        "formula": f"risk = hazard x ({floor:g} + {1 - floor:g} x V/100)",
        "caveats": ["A replay of rain recorded afterwards by satellite, not a forecast anyone had at the time, and not today's forecast.",
                    "Risk levels are relative severity from rain and each spot's vulnerability, not probabilities of waterlogging."],
        "disclaimer": DISCLAIMER,
    }


# ---- routes ----------------------------------------------------------------------------------------

def _or_503(fn, *a):
    try:
        return fn(*a)
    except ValueError as e:
        raise HTTPException(422, str(e))
    except (ImportError, OSError) as e:                 # engine files or scikit-learn missing on this server
        raise HTTPException(503, f"The MCG risk engine isn't available on this server ({type(e).__name__}).")


@router.get("/health")
def health():
    e = _or_503(_engine)
    return {"status": "ok", "source": e.source, "hotspots": int(len(e.vuln)), "scored": int(e._hot.hotspot_id.nunique()),
            "linked_to_map": sum(len(v) for v in mcg_links().values()), "disclaimer": DISCLAIMER}


@router.get("/hotspots")
def engine_hotspots():
    return _or_503(hotspots)


@router.get("/at")
def engine_at(date: str):
    if not re.fullmatch(r"20\d\d-\d\d-\d\d", date):
        raise HTTPException(422, "date must be YYYY-MM-DD")
    return _or_503(at, date)
