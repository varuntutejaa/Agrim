"""The simulator: run the same rules on rain the presenter chooses.

The website's simulator mode uses as_of(date): the site as it would have looked on a
past day (GET /forecast/at): the rules on the rain IMD's rain gauges recorded in the 24 h
from 08:30 IST that day, and the 24 h after as day 2 (data/model/imd_rain.json).

Two modes (both used by POST /simulate):
  storm   rain amount, heaviest hour and wet ground set by sliders; either
          even across the city or centred on a point (rain falls off with
          distance, so the map shows uneven rain)
  replay  a past monsoon day from the ECMWF record (data/model/replay_days.csv)

Results have the same shape as the live forecast, with one window
("next_24h"), and are always marked as an exercise, never a live warning.
Nothing here is stored or presented as real data.
"""
import csv
import json
import math
from datetime import date as _date, timedelta
from functools import lru_cache

from model import rules
from model.replay import REPLAY_DAYS_CSV, REPLAY_EVENTS_JSON
from model.run_forecast import flood_history, load_static, ml_summary, score_all
from pipeline.config import DATA_DIR, NETWORK_DIR
from pipeline.fetch_rain_forecast import build_grid

WINDOW = "next_24h"
EXERCISE_LABEL = "EXERCISE / अभ्यास"
EXERCISE_NOTE_EN = "Simulation for planning and training. Not a live flood warning."
EXERCISE_NOTE_HI = "यह अभ्यास है, वास्तविक बाढ़ चेतावनी नहीं।"

IMD_RAIN_JSON = DATA_DIR / "model" / "imd_rain.json"

LIMITS = {"rain_24h": (0, 300), "peak1h": (0, 150), "past_72h": (0, 400), "radius_km": (1, 30)}


@lru_cache(maxsize=1)
def _static():
    terrain, clim, hotspots = load_static()
    nodes = json.loads((NETWORK_DIR / "network.json").read_text())["nodes"]["features"]
    where = {f["properties"]["id"]: tuple(f["geometry"]["coordinates"]) for f in nodes}   # (lon, lat)
    grid = {p["point_id"]: (p["lon"], p["lat"]) for p in build_grid()}
    return terrain, clim, hotspots, where, grid


@lru_cache(maxsize=1)
def _replay_days() -> dict:
    out = {}
    with open(REPLAY_DAYS_CSV, newline="") as f:
        for r in csv.DictReader(f):
            out.setdefault(r["date"], {})[r["id"]] = {k: float(r[k]) for k in ("rain_24h", "peak1h", "past_72h")}
    return out


def replay_events() -> dict:
    return json.loads(REPLAY_EVENTS_JSON.read_text())


def replay_dates() -> list[str]:
    return sorted(_replay_days())


def _km(a, b) -> float:
    """Distance in km between two (lon, lat) points (flat-earth, fine at city scale)."""
    kx = 111.32 * math.cos(math.radians((a[1] + b[1]) / 2))
    return math.hypot((a[0] - b[0]) * kx, (a[1] - b[1]) * 110.57)


def _clamp(name, v) -> float:
    lo, hi = LIMITS[name]
    return float(min(max(v, lo), hi))


def _result(results, counts, meta) -> dict:
    return {
        "meta": {
            "is_simulation": True,
            "exercise_label": EXERCISE_LABEL,
            "note": EXERCISE_NOTE_EN,
            "note_hi": EXERCISE_NOTE_HI,
            "method": rules.SCORING,
            "calibrated": False,
            "counts": counts,
            "ml": ml_summary(),
            "is_synthetic": True,   # simulated rain is not an observation
            **meta,
        },
        "hotspots": results,
    }


@lru_cache(maxsize=1)
def _critical_nodes() -> dict:
    """Outfall id -> its feature (pipeline/critical_nodes.py)."""
    fc = json.loads((NETWORK_DIR / "critical_nodes.geojson").read_text())
    return {f["properties"]["id"]: f["properties"] for f in fc["features"]}


def _blocked(node_ids: list[str] | None) -> tuple[frozenset, list[dict]]:
    """Hotspots whose water must pass a blocked outfall, and a description for the result.

    A blocked drain makes water back up: the hotspots UPSTREAM of the
    blockage (the ones that drain through it) flood, not those downstream.
    """
    if not node_ids:
        return frozenset(), []
    nodes = _critical_nodes()
    unknown = [n for n in node_ids if n not in nodes]
    if unknown:
        raise ValueError(f"Unknown drain point(s): {unknown}")
    affected, info = set(), []
    for n in node_ids:
        p = nodes[n]
        affected |= set(p["hotspots"])
        info.append({"id": n, "label": p["label"], "hotspots": p["hotspots"]})
    return frozenset(affected), info


def run_storm(rain_24h: float, peak1h: float, past_72h: float,
              centre: tuple[float, float] | None = None, radius_km: float = 6.0,
              blocked: list[str] | None = None) -> dict:
    """Rain set by hand. `centre` = (lon, lat) for a local storm, None for even rain.
    `blocked`: outfall ids (critical_nodes) marked blocked."""
    blocked_ids, blocked_info = _blocked(blocked)
    terrain, clim, hotspots, where, grid = _static()
    rain_24h = _clamp("rain_24h", rain_24h)
    peak1h = min(_clamp("peak1h", peak1h), rain_24h)     # one hour can't exceed the day
    past_72h = _clamp("past_72h", past_72h)
    radius_km = _clamp("radius_km", radius_km)

    def factor(pt) -> float:
        if centre is None:
            return 1.0
        return math.exp(-0.5 * (_km(pt, centre) / radius_km) ** 2)

    def rain_for(hid, t, _w):
        f = factor(where[hid])
        up = [factor(grid[p]) for p in t["upstream_grid_points"] if p in grid] or [f]
        return {"rain_24h": round(rain_24h * f, 1), "peak1h": round(peak1h * f, 1),
                "upstream_rain_24h": round(rain_24h * sum(up) / len(up), 1),
                "rain_past_72h": past_72h, "rain_24h_by_model": {}, "wet_window": None}

    results, counts = score_all(rain_for, [WINDOW], terrain, clim, hotspots, flood_history(), blocked_ids)
    # How unusual the chosen rain is, against a typical hotspot's record (the median one).
    typical = sorted(clim.values(), key=lambda c: c["rain_24h_q0.99"])[len(clim) // 2]
    rarity = {"rain_24h": rules.how_often(rules.exceedance(rain_24h, typical, "rain_24h")),
              "peak1h": rules.how_often(rules.exceedance(peak1h, typical, "peak1h_24h"))}
    return _result(results, counts, {
        "mode": "storm",
        "rarity": rarity,
        "blocked": blocked_info,
        "params": {"rain_24h": rain_24h, "peak1h": peak1h, "past_72h": past_72h,
                   "centre": list(centre) if centre else None, "radius_km": radius_km},
    })


@lru_cache(maxsize=1)
def imd_table() -> dict:
    """IMD gauge rain around Gurugram (pipeline/imd_rain.py builds data/model/imd_rain.json)."""
    return json.loads(IMD_RAIN_JSON.read_text())


def imd_covered(day: str) -> str | None:
    """The source of IMD's figure for that rain day (final / realtime), or None if not covered."""
    return next((r["source"] for r in imd_table()["ranges"] if r["first"] <= day <= r["last"]), None)


def imd_rain(day: str) -> list:
    """Rain per cell (mm) for IMD rain day `day` (the 24 h ending 08:30 IST on it)."""
    t = imd_table()
    return t["days"].get(day) or [0.0] * len(t["cells"])


def imd_cell(lon: float, lat: float) -> int:
    """Index of the IMD 0.25 deg cell containing a point (the nearest cell centre)."""
    cells = imd_table()["cells"]
    return min(range(len(cells)), key=lambda i: (cells[i][0] - lat) ** 2 + (cells[i][1] - lon) ** 2)


def imd_window(start: str) -> dict:
    """Rain for the 24 h from 08:30 IST on `start`: IMD rain day start + 1, and the
    72 h before it (rain days start - 2 .. start)."""
    d = _date.fromisoformat(start)
    day = lambda k: (d + timedelta(days=k)).isoformat()
    past = [imd_rain(day(k)) for k in (-2, -1, 0)]
    return {"rain": imd_rain(day(1)), "past": [round(sum(v[i] or 0 for v in past), 1) for i in range(len(past[0]))],
            "days": [day(k) for k in (-2, -1, 0, 1)], "from": f"{start}T08:30:00+05:30", "to": f"{day(1)}T08:30:00+05:30"}


def _gauge_rain(win: dict, cell_of: dict):
    """Rain function for score_all from IMD gauge rain: daily totals, no heaviest hour."""
    def rain_for(hid, t, _w):
        c = cell_of[hid]
        ups = [win["rain"][cell_of[u]] or 0 for u in [hid, *t["upstream_ids"]] if u in cell_of]
        own = win["rain"][c] or 0
        return {"rain_24h": own, "peak1h": None,
                "upstream_rain_24h": round(sum(ups) / len(ups), 1) if ups else own,
                "rain_past_72h": win["past"][c], "rain_24h_by_model": {}, "wet_window": None}
    return rain_for


@lru_cache(maxsize=16)
def as_of(date: str) -> dict:
    """The forecast as the website shows it, on a past day, from IMD rain-gauge data:
    the rules on the rain that fell in the 24 h from 08:30 IST that day (next 24 h) and
    the 24 h after (day 2), each judged against IMD's own 2018-2025 monsoon record at
    that spot. Same shape as the live forecast."""
    d = _date.fromisoformat(date)
    days = [(d + timedelta(days=k)).isoformat() for k in range(-2, 3)]
    sources = {imd_covered(x) for x in days}
    if None in sources:
        r = imd_table()["ranges"]
        raise ValueError("IMD gauge rain covers " + " and ".join(f"{x['first']} to {x['last']}" for x in r)
                         + " (the simulator needs two days either side)")
    terrain, _, hotspots, where, _ = _static()
    cell_of = {hid: imd_cell(*where[hid]) for hid in where}
    clim = {hid: imd_table()["climatology"][c] for hid, c in cell_of.items()}
    history = flood_history()
    w0, w1 = imd_window(date), imd_window(days[3])
    r0, c0 = score_all(_gauge_rain(w0, cell_of), [WINDOW], terrain, clim, hotspots, history, frozenset(), ml=False)
    r1, c1 = score_all(_gauge_rain(w1, cell_of), [WINDOW], terrain, clim, hotspots, history, frozenset(), ml=False)
    second = {h["id"]: h for h in r1}
    out = []
    for h in r0:
        h = dict(h)
        if h.get("scored"):
            h["windows"] = {"next_24h": h["windows"][WINDOW], "day_2": second[h["id"]]["windows"][WINDOW]}
        out.append(h)
    provisional = any(s != "final" for s in sources)
    return {
        "meta": {
            "run_id": f"as-of-{date}", "generated_at": w0["from"], "forecast_fetched_at": w0["from"],
            "forecast_models": ["imd_gauge"],
            "windows": {"next_24h": {"start": w0["from"], "end": w0["to"]}, "day_2": {"start": w1["from"], "end": w1["to"]}},
            "counts": {"next_24h": c0[WINDOW], "day_2": c1[WINDOW]},
            "method": rules.SCORING, "calibrated": False, "ml": None,
            "is_simulation": True, "is_synthetic": False, "simulated_date": date,
            "rain_source": "imd_gauge", "provisional": provisional,
            "source": ("IMD 0.25° gridded daily rainfall from rain gauges"
                       + (" (realtime, provisional)" if provisional else "")
                       + ", run through Agrim's rules against IMD's 2018-2025 monsoon record"),
            "note": ("Simulator: Gurugram as it was on that day, with the rain IMD's gauges recorded in the "
                     "24 h from 08:30 and the 24 h after. A replay, not a forecast made in advance."),
        },
        "hotspots": out,
    }


def imd_grid(date: str) -> dict:
    """IMD gauge rain around Gurugram for the simulator's day: the 24 h windows from 08:30
    IST on date - 1, date, date + 1 and date + 2, per 0.25 deg cell (for the map and weather panels)."""
    d = _date.fromisoformat(date)
    starts = [(d + timedelta(days=k)).isoformat() for k in (-1, 0, 1, 2)]
    rain_days = [(d + timedelta(days=k)).isoformat() for k in (0, 1, 2, 3)]
    if any(imd_covered(x) is None for x in rain_days):
        raise ValueError("No IMD gauge rain on record for those days")
    t = imd_table()
    return {
        "date": date, "source": t["source"], "day": t["day"], "cells": t["cells"], "cell_deg": 0.25,
        "provisional": any(imd_covered(x) != "final" for x in rain_days),
        "windows": [{"from": f"{s}T08:30:00+05:30", "to": f"{r}T08:30:00+05:30", "imd_day": r, "mm": imd_rain(r)}
                    for s, r in zip(starts, rain_days)],
    }


def run_replay(date: str, blocked: list[str] | None = None) -> dict:
    """Replay a past monsoon day from the ECMWF record."""
    blocked_ids, blocked_info = _blocked(blocked)
    terrain, clim, hotspots, _, _ = _static()
    days = _replay_days()
    if date not in days:
        raise ValueError(f"No rain on record for {date} (monsoon days 2018–2026 with rain only)")
    day = days[date]

    def rain_for(hid, t, _w):
        own = day.get(hid, {"rain_24h": 0.0, "peak1h": 0.0, "past_72h": 0.0})
        # Upstream rain: average over this hotspot and the hotspots upstream of it.
        ups = [day[u]["rain_24h"] for u in [hid, *t["upstream_ids"]] if u in day]
        return {"rain_24h": own["rain_24h"], "peak1h": own["peak1h"],
                "upstream_rain_24h": round(sum(ups) / len(ups), 1) if ups else own["rain_24h"],
                "rain_past_72h": own["past_72h"], "rain_24h_by_model": {}, "wet_window": None}

    results, counts = score_all(rain_for, [WINDOW], terrain, clim, hotspots, flood_history(), blocked_ids)
    event = next((e for e in replay_events()["events"] if e["date"] == date), None)
    return _result(results, counts, {
        "mode": "replay",
        "params": {"date": date},
        "blocked": blocked_info,
        "event": event,
        "source": "ECMWF IFS record via Open-Meteo (model rain, not rain-gauge readings)",
    })
