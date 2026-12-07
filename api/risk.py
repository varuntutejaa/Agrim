"""Agrim's one source of risk information: the MCG flood-risk engine, for every part of the app.

The map, the hotspot card, the home page, route checks, Agrim Sathi, citizen alerts, the MCG desk's
orders and the field form all read the engine through here, so they always agree:

  view(sim_date)            the engine's result: the live forecast (api/engine_live.py), or in simulator
                            mode the replay of that day (api/engine.py); the same shape either way
                            (api/engine_view.py). Never raises: if the engine can't answer, there are no
                            assessments and every point counts as UNAVAILABLE (grey), never low risk.
  point_rows(v, window)     MCG map point id -> the engine's row for it
  points()                  MCG's waterlogging points on the map (web/public/layers/mcg_points.json)
  near(lat, lon, rows)      the nearest MCG points to a place, with their rows
  window_at(v, when)        which window ("next_24h" / "day_2") covers a moment, or None
"""
import json
import math
from datetime import datetime
from functools import lru_cache

from pipeline.config import ROOT

MCG_POINTS = ROOT / "web" / "public" / "layers" / "mcg_points.json"
WINDOWS = ("next_24h", "day_2")


def _empty(sim_date: str | None, why: str) -> dict:
    blank = {"start": None, "end": None, "counts": {}, "rain_max_mm": None, "hotspots": []}
    return {"mode": "replay" if sim_date else "forecast", "date": sim_date, "issued_at": None, "available": False,
            "stale": True, "unavailable_reason": why, "windows": {k: dict(blank) for k in WINDOWS}, "levels": {}, "actions": {}}


def view(sim_date: str | None = None) -> dict:
    """The engine's result for today (live forecast) or for the simulator's day (replay)."""
    try:
        if sim_date:
            from api import engine
            return engine.at(sim_date)
        from api import engine_live
        return engine_live.live()
    except ValueError as e:                              # a day the engine's record doesn't cover
        return _empty(sim_date, str(e))
    except Exception as e:                               # engine files or scikit-learn missing; never break a page
        return _empty(sim_date, f"The MCG risk engine isn't available ({type(e).__name__}).")


@lru_cache(maxsize=1)
def points() -> list[dict]:
    try:
        return json.loads(MCG_POINTS.read_text())["points"]
    except (OSError, ValueError, KeyError):
        return []


def point_rows(v: dict, window: str = "next_24h") -> dict[str, dict]:
    """MCG map point id -> the engine's row for that point in the window."""
    return {i: r for r in v["windows"][window]["hotspots"] for i in r["mcg_ids"]}


def km(a_lat: float, a_lon: float, b_lat: float, b_lon: float) -> float:
    return math.hypot((a_lat - b_lat) * 110.57, (a_lon - b_lon) * 111.32 * math.cos(math.radians(a_lat)))


def near(lat: float, lon: float, rows: dict[str, dict], radius_km: float = 1.0, k: int = 3) -> list[dict]:
    """The k nearest MCG points within radius_km, each {point, row (or None), km}."""
    hits = sorted(((km(lat, lon, p["lat"], p["lon"]), p) for p in points()), key=lambda x: x[0])
    return [{"point": p, "row": rows.get(p["id"]), "km": round(d, 2)} for d, p in hits if d <= radius_km][:k]


def window_at(v: dict, when: datetime) -> str | None:
    """The window that covers `when` (timezone-aware), or None (before the first or after the last)."""
    for k in WINDOWS:
        w = v["windows"][k]
        if w.get("start") and datetime.fromisoformat(w["start"]) <= when < datetime.fromisoformat(w["end"]):
            return k
    return None
