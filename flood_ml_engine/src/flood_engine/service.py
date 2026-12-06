"""
flood_engine.service: framework-agnostic request handlers (plain dicts in, JSON-safe dicts out).
Wrap these in any web framework; src/api_example.py shows FastAPI.
"""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np
import pandas as pd

from .inference import FloodRiskEngine, DEFAULT_ROOT

DISCLAIMER = "Relative severity scores from documented assumptions; not probabilities of waterlogging."


def _clean(records):
    """NaN/inf -> None so the output is valid JSON."""
    out = []
    for r in records:
        out.append({k: (None if isinstance(v, float) and (math.isnan(v) or math.isinf(v)) else
                        (v.isoformat() if isinstance(v, pd.Timestamp) else
                         (v.item() if isinstance(v, np.generic) else v))) for k, v in r.items()})
    return out


@lru_cache(maxsize=2)
def engine(source: str = "imerg") -> FloodRiskEngine:
    return FloodRiskEngine(source)


def health() -> dict:
    e = engine()
    return {"status": "ok", "source": e.source, "if_features": e.features, "thresholds": e.T,
            "hotspots_scored": int(e._hot.hotspot_id.nunique()), "hotspots_not_assessable": int(len(e.unscored_hotspots())),
            "disclaimer": DISCLAIMER}


def list_hotspots() -> dict:
    v = engine().vuln
    cols = ["hotspot_id", "hotspot_name_clean", "ward", "zone", "latitude", "longitude", "static_vulnerability_index",
            "relative_vulnerability_tier", "vulnerability_status", "cluster_name", "top_driver", "needs_review"]
    return {"hotspots": _clean(v[cols].to_dict("records")), "disclaimer": DISCLAIMER}


def get_hotspot(hotspot_id: int) -> dict:
    v = engine().vuln
    row = v[v.hotspot_id == hotspot_id]
    if row.empty:
        raise KeyError(f"hotspot {hotspot_id} not found")
    rk = pd.read_csv(DEFAULT_ROOT / "results/risk_imerg/hotspot_risk_rankings.csv")
    r = rk[rk.hotspot_id == hotspot_id]
    return {"hotspot": _clean(row.to_dict("records"))[0],
            "historical_ranking": _clean(r.to_dict("records"))[0] if len(r) else None, "disclaimer": DISCLAIMER}


def rankings(limit: int = 155) -> dict:
    rk = pd.read_csv(DEFAULT_ROOT / "results/risk_imerg/hotspot_risk_rankings.csv").head(limit)
    return {"basis": "mean IMERG-based risk over Jun-Sep 2023-2026 hours", "rankings": _clean(rk.to_dict("records")),
            "disclaimer": DISCLAIMER}


def score(payload: dict) -> dict:
    """Score current risk from hourly inputs.
    payload = {
      "rain_by_cell": [{"imerg_cell_id": "I_615.50_2570.50", "timestamp_utc": "...", "rain_1h_mm": 1.2,
                        "max_30min_rate_mm_h": 3.1}, ...],      # >= 168 consecutive hours per cell
      "soil_by_cell": [{"era5_cell_id": "G_615.50_2570.50", "timestamp_utc": "...", "soil_moisture": 0.31}, ...],
      "prediction_time_utc": "..." (optional; default = last available hour + 1 h),
      "data_flag": "forecast" (optional label carried into uncertainty_flags)
    }"""
    e = engine("imerg")
    rain, soil = pd.DataFrame(payload["rain_by_cell"]), pd.DataFrame(payload["soil_by_cell"])
    feats = e.build_features(e.unit_hourly(rain, soil))
    t = pd.Timestamp(payload["prediction_time_utc"]).tz_convert("UTC") if payload.get("prediction_time_utc") else feats.prediction_time_utc.max()
    now = feats[feats.prediction_time_utc == t].reset_index(drop=True)
    if now.empty:
        raise ValueError(f"no complete input ending at {t}")
    if payload.get("data_flag"):
        now["data_flag"] = payload["data_flag"]
    hz = e.hazard(now)
    rk = e.risk(hz).sort_values("risk_score", ascending=False)
    return {"prediction_time_utc": t.isoformat(),
            "units": _clean(hz[["weather_grid_id", "rain_3h_mm", "rain_24h_mm", "soil_moisture", "anomaly_pct_vs_2023_25",
                                "hazard_index", "hazard_band"]].to_dict("records")),
            "hotspots": _clean(rk.to_dict("records")),
            "not_assessable": _clean(e.unscored_hotspots().to_dict("records")), "disclaimer": DISCLAIMER}


def replay(date_ist: str, source: str = "imerg") -> dict:
    hourly, peak = engine(source).replay(date_ist)
    return {"date_ist": date_ist, "source": source,
            "warning_counts": peak.warning_level.value_counts().to_dict(),
            "peak_by_hotspot": _clean(peak.to_dict("records")), "disclaimer": DISCLAIMER}
