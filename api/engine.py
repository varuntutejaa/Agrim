"""The MCG flood-risk engine (flood_ml_engine/), served to the website.

The engine scores MCG's listed waterlogging hotspots (155; 131 with verified coordinates) from
IMERG satellite rain (NASA, half-hourly, ~10 km) and ERA5-Land soil moisture, with an Isolation
Forest for unusual rain, times each hotspot's static vulnerability (terrain, land cover and the
causes MCG documented). Warning levels GREEN / YELLOW / ORANGE / RED, with MCG actions.
Scores are relative severity, NOT probabilities of waterlogging (flood_ml_engine/INTEGRATION.md).

It needs IMERG history, so it replays the stored record (Jun-Sep 2023-2026, IST); it has no
live feed yet. Here it is used for:
  GET /engine/hotspots        static vulnerability of every listed hotspot (live and simulator)
  GET /engine/at?date=D       simulator mode: peak warning per hotspot in the 24 h from 08:30 IST
                              on D (next_24h) and on D + 1 (day_2), the windows the site uses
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

from pipeline.config import ROOT

ENGINE_ROOT = ROOT / "flood_ml_engine"
MCG_POINTS = ROOT / "web" / "public" / "layers" / "mcg_points.json"
DISCLAIMER = ("Relative severity from documented assumptions (MCG flood-risk engine, IMERG satellite rain); "
              "not a probability of waterlogging and not validated against flood outcomes.")
LEVELS = ["GREEN", "YELLOW", "ORANGE", "RED"]

_lock = threading.Lock()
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
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(float(x), 1)


def hotspots() -> dict:
    """Static vulnerability of every listed hotspot."""
    v, links = _engine().vuln, mcg_links()
    out = []
    for r in v.itertuples():
        out.append({
            "hotspot_id": int(r.hotspot_id), "name": r.hotspot_name_clean, "mcg_ids": links.get(int(r.hotspot_id), []),
            "ward": None if r.ward != r.ward else int(r.ward), "zone": None if r.zone != r.zone else int(r.zone),
            "V": _num(r.static_vulnerability_index), "tier": r.relative_vulnerability_tier if r.relative_vulnerability_tier == r.relative_vulnerability_tier else None,
            "rank": None if r.vulnerability_rank != r.vulnerability_rank else int(r.vulnerability_rank),
            "status": r.vulnerability_status, "cluster": r.cluster_name if r.cluster_name == r.cluster_name else None,
            "top_driver": r.top_driver if r.top_driver == r.top_driver else None,
            "cause": r.cause_category if r.cause_category == r.cause_category else None,
        })
    return {"hotspots": out, "scored": sum(1 for h in out if h["V"] is not None), "disclaimer": DISCLAIMER}


def window(start: str) -> dict:
    """Peak warning per hotspot over the 24 h from 08:30 IST on `start` (03:00 UTC)."""
    import pandas as pd
    e, f = _engine(), _features()
    t0 = pd.Timestamp(f"{start}T03:00:00Z")
    rows = f[(f.prediction_time_utc >= t0) & (f.prediction_time_utc < t0 + pd.Timedelta(hours=24))]
    if rows.empty:
        raise ValueError(f"The engine's stored satellite rain doesn't cover {start} (Jun-Sep 2023-2026 only)")
    hourly = e.risk(e.hazard(rows.reset_index(drop=True)))
    order = {k: i for i, k in enumerate(e.risk_cfg["warning_levels"] + ["UNAVAILABLE"])}
    hourly["_lvl"] = hourly.warning_level.map(order)                # same peak rule as the engine's replay()
    peak = (hourly.sort_values(["hotspot_id", "_lvl", "risk_score"]).groupby("hotspot_id").tail(1)
            .sort_values("risk_score", ascending=False))
    links = mcg_links()
    out = [{
        "hotspot_id": int(r.hotspot_id), "name": r.hotspot_name_clean, "mcg_ids": links.get(int(r.hotspot_id), []),
        "level": r.warning_level, "level_upper": r.warning_level_upper,
        "hazard": _num(r.hazard_index), "hazard_band": r.hazard_band, "V": _num(r.V),
        "risk": _num(r.risk_score), "risk_lo": _num(r.risk_score_lo), "risk_hi": _num(r.risk_score_hi),
        "peak_at": r.prediction_time_utc.tz_convert("Asia/Kolkata").isoformat(),
        "flags": [x for x in str(r.uncertainty_flags).split(";") if x],
    } for r in peak.itertuples()]
    counts = {k: sum(1 for h in out if h["level"] == k) for k in LEVELS + ["UNAVAILABLE"]}
    end = (_date.fromisoformat(start) + timedelta(days=1)).isoformat()
    return {"start": f"{start}T08:30:00+05:30", "end": f"{end}T08:30:00+05:30", "counts": counts,
            "provisional": any("weather_qc:imerg_provisional" in h["flags"] for h in out), "hotspots": out}


@lru_cache(maxsize=32)
def at(date: str) -> dict:
    """Simulator mode: the two windows the site shows for that day."""
    d = _date.fromisoformat(date)
    nxt = (d + timedelta(days=1)).isoformat()
    unscored = _engine().unscored_hotspots()
    links = mcg_links()
    return {
        "date": date, "source": "imerg", "windows": {"next_24h": window(date), "day_2": window(nxt)},
        "not_assessable": [{"hotspot_id": int(r.hotspot_id), "name": r.hotspot_name_clean,
                            "mcg_ids": links.get(int(r.hotspot_id), []), "reason": r.vulnerability_status}
                           for r in unscored.itertuples()],
        "method": "IMERG V07 satellite rain + ERA5-Land soil moisture, Isolation Forest anomaly, x static vulnerability",
        "actions": _engine().risk_cfg["operational_actions"],      # what MCG should do at each level
        "vuln_floor": float(_engine().risk_cfg["vuln_floor"]),     # risk = hazard x (floor + (1 - floor) x V/100)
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
