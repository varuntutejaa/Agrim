"""Route check: the ways between two places, and the waterlogging risks on each.

GET /routes/check?from=<place>&to=<place>   (or from_lat/from_lon/to_lat/to_lon)

  places   found with Photon (OpenStreetMap search), anywhere in Gurugram district
  routes   OSRM on OpenStreetMap roads, up to 3 alternatives; times are typical road
           speeds, NOT live traffic, and include no waterlogging delay
  risks    within BUFFER_M of each route: Agrim's Red/Amber places (latest forecast),
           MCG's known waterlogging points, and resident reports from the last 24 hours
  advice   "recommended" = the lowest risk score + minutes x TIME_W (Red 5, Amber 3, resident report 3,
           MCG known point 1; so a detour is worth 15 min to miss an Amber place, 5 min to miss
           a known point); every route keeps its own time, so people see what each one costs

Used by the map ("Show routes") and by Agrim Sathi. Limit: ROUTES_PER_IP per 10 minutes.
"""
import json
import os
import re
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import requests
from fastapi import APIRouter, HTTPException, Query, Request
from pyproj import Transformer
from shapely.geometry import LineString, Point

from pipeline.config import GURUGRAM_BBOX, ROOT, USER_AGENT

PHOTON = "https://photon.komoot.io/api/"
OSRM = "https://router.project-osrm.org/route/v1/driving/"
MCG_POINTS = ROOT / "web" / "public" / "layers" / "mcg_points.json"
BUFFER_M = 150
WEIGHT = {"red": 5, "amber": 3, "resident": 3, "mcg": 1}
TIME_W = 1 / 5             # each 5 extra minutes count like one known MCG point (Amber = 15 min, Red = 25 min)
SOURCE_NOTE = ("Routes and times: OSRM on OpenStreetMap roads (typical speeds, not live traffic); times include no "
               "waterlogging delay. Risks: Agrim's latest forecast, MCG's list of waterlogging points and resident "
               f"reports from the last 24 h, within {BUFFER_M} m of the route.")

_to_utm = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True).transform
_to_wgs = Transformer.from_crs("EPSG:32643", "EPSG:4326", always_xy=True).transform
DETOUR_M = 1200            # a detour passes this far to the side of the worst flagged place
DETOUR_MAX = 1.6           # ... and may take at most this many times as long


class RouteError(Exception):
    pass


def _get(url, params=None, timeout=20):
    r = requests.get(url, params=params, headers={"User-Agent": USER_AGENT}, timeout=timeout)
    r.raise_for_status()
    return r.json()


def geocode(q: str) -> dict | None:
    """The best Photon match inside Gurugram district: {name, label, lat, lon}."""
    s, w, n, e = GURUGRAM_BBOX
    data = _get(PHOTON, {"q": q, "limit": 8, "lang": "en", "bbox": f"{w},{s},{e},{n}", "lat": 28.4595, "lon": 77.0266})
    want = q.split(",")[0].strip().lower()
    best, best_score = None, None
    for rank, f in enumerate(data.get("features", [])):
        lon, lat = f["geometry"]["coordinates"]
        if not (s <= lat <= n and w <= lon <= e):
            continue
        p = f.get("properties", {})
        name = (p.get("name") or p.get("street") or "").strip()
        nl = name.lower()
        # Prefer the place itself (a junction, road or locality named exactly so) over a shop or a mosque near it.
        score = (3 if nl == want else 2 if nl.startswith(want) else 1 if want in nl else 0)
        score += 1 if p.get("osm_key") in ("place", "highway", "junction", "boundary") else 0
        score -= rank * 0.01
        if best_score is None or score > best_score:
            label = ", ".join(x for x in (name or q, p.get("district") or p.get("locality"), p.get("city")) if x)
            best, best_score = {"name": name or q, "label": label, "lat": lat, "lon": lon}, score
    return best


def osrm(a: dict, b: dict, via: tuple[float, float] | None = None, alternatives: bool = True) -> list[dict]:
    stops = [(a["lon"], a["lat"]), *([via] if via else []), (b["lon"], b["lat"])]
    url = OSRM + ";".join(f"{x:.6f},{y:.6f}" for x, y in stops)
    data = _get(url, {"alternatives": 3 if alternatives else "false", "overview": "full", "geometries": "geojson",
                      "steps": "true"}, timeout=25)
    if data.get("code") != "Ok" or not data.get("routes"):
        raise RouteError("No road route found between those places.")
    out, lines = [], []
    for r in data["routes"][:3]:
        line = LineString([_to_utm(x, y) for x, y in r["geometry"]["coordinates"]])
        if any(line.hausdorff_distance(o) < 150 for o in lines):
            continue                                       # the same road as a route already listed
        lines.append(line)
        summary = ", ".join(x for x in (leg.get("summary", "") for leg in r.get("legs", [])) if x)
        out.append({"geometry": r["geometry"]["coordinates"], "distance_km": round(r["distance"] / 1000, 1),
                    "eta_min": max(1, round(r["duration"] / 60)), "summary": summary or "unnamed roads"})
    return out


ENGINE_WEIGHT = {"RED": 5, "ORANGE": 3, "YELLOW": 1.5, "GREEN": 1}


def engine_levels(sim_date: str | None) -> dict[str, str]:
    """Simulator only: MCG point id -> the MCG risk engine's level for the next 24 h (api/engine.py).
    Empty when the engine can't answer: the points then count as plain list entries."""
    if not sim_date:
        return {}
    try:
        from api import engine
        rows = engine.at(sim_date)["windows"]["next_24h"]["hotspots"]
        return {i: r["level"] for r in rows for i in r["mcg_ids"]}
    except Exception:
        return {}


def risk_points(forecast: dict | None, posts: list[dict]) -> list[dict]:
    """Every place that counts against a route: kind, name, lat, lon (and level/time)."""
    pts = []
    if forecast:
        try:
            from api import data
            coords = {f["properties"]["id"]: f["geometry"]["coordinates"] for f in data.hotspots_geojson()["features"]}
        except Exception:
            coords = {}
        for h in forecast.get("hotspots", []):
            lvl = h.get("windows", {}).get("next_24h", {}).get("level") if h.get("scored") else None
            if lvl in ("red", "amber") and h["id"] in coords:
                lon, lat = coords[h["id"]]
                pts.append({"kind": lvl, "name": h["name"], "lat": lat, "lon": lon,
                            "detail": f"Agrim forecast: {'High' if lvl == 'red' else 'Medium'} chance of waterlogging (next 24 h)"})
    engine = engine_levels((forecast or {}).get("meta", {}).get("simulated_date"))
    try:
        for p in json.loads(MCG_POINTS.read_text())["points"]:
            lvl = engine.get(p["id"])
            pts.append({"kind": "mcg", "name": p["name"], "lat": p["lat"], "lon": p["lon"],
                        **({"weight": ENGINE_WEIGHT[lvl]} if lvl in ENGINE_WEIGHT else {}),
                        "detail": f"On MCG's list of waterlogging points" + (f" ({p['cause']})" if p.get("cause") else "")
                                  + (f"; MCG risk engine: {lvl.title()} (next 24 h)" if lvl in ENGINE_WEIGHT else "")})
    except (OSError, ValueError, KeyError):
        pass
    for p in posts:
        pts.append({"kind": "resident", "name": p.get("place_name") or "Resident report", "lat": p["lat"], "lon": p["lon"],
                    "detail": f"Resident report, {p['created_at'][:16].replace('T', ' ')} UTC: {p['note'][:80]}"})
    return pts


def assess(routes: list[dict], pts: list[dict], buffer_m: int = BUFFER_M) -> list[dict]:
    projected = [(p, Point(_to_utm(p["lon"], p["lat"]))) for p in pts]
    for k, r in enumerate(routes):
        line = LineString([_to_utm(x, y) for x, y in r["geometry"]])
        near = []
        for p, pt in projected:
            d = line.distance(pt)
            if d <= buffer_m:
                near.append({**p, "distance_m": round(d)})
        near.sort(key=lambda p: (-p.get("weight", WEIGHT[p["kind"]]), p["distance_m"]))
        r.update(id=k + 1, flagged=near, score=sum(p.get("weight", WEIGHT[p["kind"]]) for p in near),
                 counts={kind: sum(1 for p in near if p["kind"] == kind) for kind in WEIGHT})
    best = min(routes, key=lambda r: (r["score"] + r["eta_min"] * TIME_W, r["eta_min"]))
    for r in routes:
        r["recommended"] = r is best
    return routes


def detours(a: dict, b: dict, base: dict) -> list[dict]:
    """Real road routes that go around the worst flagged place of `base`, one on each side."""
    if not base["flagged"]:
        return []
    worst = base["flagged"][0]
    line = LineString([_to_utm(x, y) for x, y in base["geometry"]])
    wp = Point(_to_utm(worst["lon"], worst["lat"]))
    d = line.project(wp)
    p1, p2 = line.interpolate(max(0.0, d - 100)), line.interpolate(min(line.length, d + 100))
    dx, dy = p2.x - p1.x, p2.y - p1.y
    norm = (dx * dx + dy * dy) ** 0.5 or 1.0
    out = []
    for sign in (1, -1):
        via = _to_wgs(wp.x - sign * dy / norm * DETOUR_M, wp.y + sign * dx / norm * DETOUR_M)
        try:
            r = osrm(a, b, via=via, alternatives=False)[0]
        except (RouteError, requests.RequestException):
            continue
        if r["eta_min"] <= base["eta_min"] * DETOUR_MAX:
            r["detour"] = True
            out.append(r)
    return out


def _distinct(routes: list[dict]) -> list[dict]:
    kept, lines = [], []
    for r in routes:
        line = LineString([_to_utm(x, y) for x, y in r["geometry"]])
        if all(line.hausdorff_distance(o) >= 150 for o in lines):
            kept.append(r)
            lines.append(line)
    return kept


def recent_posts(hours: int = 24, sim_date: str | None = None) -> list[dict]:
    """Residents' reports from the `hours` before now, or before the end of the simulator's day."""
    try:
        from api import community
        until = (datetime.fromisoformat(f"{sim_date}T23:59:59+05:30").astimezone(timezone.utc) if sim_date
                 else datetime.now(timezone.utc))
        since = (until - timedelta(hours=hours)).isoformat(timespec="seconds")
        return [p for p in community.store().posts(since, 200, include_hidden=False)
                if p["created_at"] <= until.isoformat(timespec="seconds")]
    except Exception:
        return []


def forecast_for(sim_date: str | None) -> dict | None:
    """The live forecast, or in simulator mode the one for that day (model/simulate.py as_of)."""
    try:
        if sim_date:
            from model import simulate as sim
            return sim.as_of(sim_date)
        from api import scheduler
        return scheduler.ensure_forecast()
    except Exception:
        return None


SIM_DATE = re.compile(r"^20\d\d-\d\d-\d\d$")


def check(origin: dict, dest: dict, forecast: dict | None, posts: list[dict]) -> dict:
    pts = risk_points(forecast, posts)
    routes = assess(osrm(origin, dest), pts)
    # One way only, and it passes flagged places: look for real detours around the worst one.
    if len(routes) < 3 and routes[0]["flagged"]:
        more = detours(origin, dest, min(routes, key=lambda r: r["eta_min"]))
        if more:
            routes = assess(_distinct([{k: v for k, v in r.items() if k in ("geometry", "distance_km", "eta_min", "summary", "detour")}
                                       for r in routes + more])[:3], pts)
    gen = (forecast or {}).get("meta", {}).get("generated_at")
    return {"from": origin, "to": dest, "routes": routes, "forecast_time": gen, "note": SOURCE_NOTE}


def check_places(from_q: str, to_q: str, sim_date: str | None = None) -> dict:
    """Find both places, then check the routes. Raises RouteError with a plain message."""
    a, b = geocode(from_q), geocode(to_q)
    if not a or not b:
        missing = " and ".join(f'"{q}"' for q, x in ((from_q, a), (to_q, b)) if not x)
        raise RouteError(f"Couldn't find {missing} in Gurugram on the map.")
    return check(a, b, forecast_for(sim_date), recent_posts(sim_date=sim_date))


# ---- limits and route -----------------------------------------------------------------------------

_rate: dict[str, deque] = defaultdict(deque)


def allowed(ip: str) -> bool:
    q, now = _rate[ip], time.monotonic()
    while q and now - q[0] > 600:
        q.popleft()
    if len(q) >= int(os.getenv("ROUTES_PER_IP", "30")):
        return False
    q.append(now)
    return True


router = APIRouter(prefix="/routes")


@router.get("/check")
def route_check(request: Request, from_: str | None = Query(default=None, alias="from"), to: str | None = None,
                from_lat: float | None = None, from_lon: float | None = None,
                to_lat: float | None = None, to_lon: float | None = None, sim_date: str | None = None):
    if not allowed(request.client.host if request.client else "-"):
        raise HTTPException(429, "Too many route checks just now. Please wait a few minutes.")
    if sim_date and not SIM_DATE.match(sim_date):
        raise HTTPException(422, "sim_date must look like 2026-08-23.")
    try:
        if None not in (from_lat, from_lon, to_lat, to_lon):
            a = {"name": "Start", "label": "Start", "lat": from_lat, "lon": from_lon}
            b = {"name": "Destination", "label": "Destination", "lat": to_lat, "lon": to_lon}
            return check(a, b, forecast_for(sim_date), recent_posts(sim_date=sim_date))
        if not (from_ and to):
            raise HTTPException(422, "Give two places: from and to.")
        return check_places(from_, to, sim_date)
    except RouteError as e:
        raise HTTPException(404, str(e))
    except requests.RequestException:
        raise HTTPException(503, "The routing or place-search service didn't answer. Please try again.")
