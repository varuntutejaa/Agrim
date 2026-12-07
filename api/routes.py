"""Route check: the ways between two places, and the waterlogging risks on each.

GET /routes/check?from=<place>&to=<place>[&window=next_24h|day_2][&sim_date=YYYY-MM-DD]
                  (or from_lat/from_lon/to_lat/to_lon)

  places   found with Photon (OpenStreetMap search), anywhere in Gurugram district
  routes   OSRM on OpenStreetMap roads, up to 3 alternatives; times are typical road
           speeds, NOT live traffic, and include no waterlogging delay
  risks    within BUFFER_M of each route: MCG's waterlogging points that the MCG flood-risk engine
           rates Moderate (Yellow), High (Orange) or Severe (Red) for the chosen window: the live forecast,
           or the simulator's replay (api/risk.py). Points it can't assess are listed, not scored.
  reports  resident reports from the last 24 hours near the route: shown as observations, never scored
  advice   "recommended" = the lowest risk score + minutes x TIME_W (Severe 5, High 3, Moderate 1; so a
           detour is worth 15 min to miss a High-risk spot); every route keeps its own time, so people
           see what each one costs

Used by the map ("Show routes") and by Agrim Sathi. Limit: ROUTES_PER_IP per 10 minutes.
"""
import os
import re
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import requests
from fastapi import APIRouter, HTTPException, Query, Request
from pyproj import Transformer
from shapely.geometry import LineString, Point

from api import engine_view as view
from api import risk as risk_src
from pipeline.config import GURUGRAM_BBOX, USER_AGENT

PHOTON = "https://photon.komoot.io/api/"
OSRM = "https://router.project-osrm.org/route/v1/driving/"
BUFFER_M = 150
MAX_ROAD_SNAP_M = 250
WEIGHT = {"RED": 5, "ORANGE": 3, "YELLOW": 1}
TIME_W = 1 / 5             # each 5 extra minutes count like one Moderate spot (High = 15 min, Severe = 25 min)
SOURCE_NOTE = ("Routes and times: OSRM on OpenStreetMap roads (typical speeds, not live traffic); times include no "
               "waterlogging delay. Risks: the MCG flood-risk engine's level at MCG's waterlogging points within "
               f"{BUFFER_M} m of the route (relative severity, not a probability). Resident reports are shown, not scored.")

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
    radiuses = ";".join([str(MAX_ROAD_SNAP_M), *(["unlimited"] if via else []), str(MAX_ROAD_SNAP_M)])
    try:
        data = _get(url, {"alternatives": 3 if alternatives else "false", "overview": "full", "geometries": "geojson",
                          "radiuses": radiuses, "steps": "true"}, timeout=25)
    except requests.HTTPError as err:
        if err.response is None or err.response.status_code != 400:
            raise
        try:
            data = err.response.json()
        except ValueError:
            raise err
        if data.get("code") not in ("NoSegment", "NoRoute"):
            raise
    if data.get("code") == "NoSegment":
        raise RouteError("No drivable road near one of the pins. Adjust it to the road entrance and try again.")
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


def _when(row: dict) -> str:
    t = row.get("peak_at")
    return f", worst around {datetime.fromisoformat(t).strftime('%H:%M %a %d %b')}" if t else ""


def risk_points(v: dict, window: str = "next_24h") -> list[dict]:
    """MCG points the engine rates Moderate or worse in the window (scored), and those it can't assess (listed)."""
    rows = risk_src.point_rows(v, window)
    pts = []
    for p in risk_src.points():
        r = rows.get(p["id"])
        lvl = r["level"] if r else "UNAVAILABLE"
        if lvl in WEIGHT:
            pts.append({"kind": "engine", "level": lvl, "weight": WEIGHT[lvl], "name": p["name"], "lat": p["lat"], "lon": p["lon"],
                        "id": p["id"], "detail": f"MCG risk engine: {view.label(lvl)}{_when(r)}"})
        elif lvl == "UNAVAILABLE":
            pts.append({"kind": "unassessed", "level": lvl, "weight": 0, "name": p["name"], "lat": p["lat"], "lon": p["lon"],
                        "id": p["id"], "detail": "On MCG's list of waterlogging points; no risk assessment available"})
    return pts


def report_points(posts: list[dict]) -> list[dict]:
    return [{"kind": "resident", "name": p.get("place_name") or "Resident report", "lat": p["lat"], "lon": p["lon"],
             "detail": f"Resident report ({'verified by MCG staff' if p.get('verified') or p.get('review') == 'verified' else 'unverified'}), {p['created_at'][:16].replace('T', ' ')} UTC: {p['note'][:80]}"}
            for p in posts]


def assess(routes: list[dict], pts: list[dict], reports: list[dict] | None = None, buffer_m: int = BUFFER_M) -> list[dict]:
    projected = [(p, Point(_to_utm(p["lon"], p["lat"]))) for p in pts]
    near_reports = [(p, Point(_to_utm(p["lon"], p["lat"]))) for p in reports or []]
    for k, r in enumerate(routes):
        line = LineString([_to_utm(x, y) for x, y in r["geometry"]])
        near = [{**p, "distance_m": round(line.distance(pt))} for p, pt in projected if line.distance(pt) <= buffer_m]
        near.sort(key=lambda p: (-p["weight"], p["distance_m"]))
        r.update(id=k + 1, flagged=[p for p in near if p["weight"] > 0],
                 unassessed=[p for p in near if p["weight"] == 0],
                 reports=[{**p, "distance_m": round(line.distance(pt))} for p, pt in near_reports if line.distance(pt) <= buffer_m],
                 score=sum(p["weight"] for p in near),
                 counts={lvl: sum(1 for p in near if p["level"] == lvl) for lvl in ("RED", "ORANGE", "YELLOW", "UNAVAILABLE")})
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


SIM_DATE = re.compile(r"^20\d\d-\d\d-\d\d$")


def check(origin: dict, dest: dict, v: dict, posts: list[dict], window: str = "next_24h") -> dict:
    pts, reps = risk_points(v, window), report_points(posts)
    routes = assess(osrm(origin, dest), pts, reps)
    # One way only, and it passes flagged places: look for real detours around the worst one.
    if len(routes) < 3 and routes[0]["flagged"]:
        more = detours(origin, dest, min(routes, key=lambda r: r["eta_min"]))
        if more:
            routes = assess(_distinct([{k: x for k, x in r.items() if k in ("geometry", "distance_km", "eta_min", "summary", "detour")}
                                       for r in routes + more])[:3], pts, reps)
    w = v["windows"][window]
    return {"from": origin, "to": dest, "routes": routes, "window": window, "window_start": w.get("start"),
            "window_end": w.get("end"), "mode": v.get("mode"), "available": v.get("available", False),
            "forecast_time": v.get("issued_at") or v.get("date"), "note": SOURCE_NOTE}


def check_places(from_q: str, to_q: str, sim_date: str | None = None, window: str = "next_24h") -> dict:
    """Find both places, then check the routes. Raises RouteError with a plain message."""
    a, b = geocode(from_q), geocode(to_q)
    if not a or not b:
        missing = " and ".join(f'"{q}"' for q, x in ((from_q, a), (to_q, b)) if not x)
        raise RouteError(f"Couldn't find {missing} in Gurugram on the map.")
    return check(a, b, risk_src.view(sim_date), recent_posts(sim_date=sim_date), window)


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
                from_lat: float | None = Query(default=None, ge=-90, le=90),
                from_lon: float | None = Query(default=None, ge=-180, le=180),
                to_lat: float | None = Query(default=None, ge=-90, le=90),
                to_lon: float | None = Query(default=None, ge=-180, le=180), sim_date: str | None = None,
                window: str = "next_24h"):
    if not allowed(request.client.host if request.client else "-"):
        raise HTTPException(429, "Too many route checks just now. Please wait a few minutes.")
    if sim_date and not SIM_DATE.match(sim_date):
        raise HTTPException(422, "sim_date must look like 2026-08-23.")
    if window not in risk_src.WINDOWS:
        raise HTTPException(422, "window must be next_24h or day_2.")
    try:
        coordinates = (from_lat, from_lon, to_lat, to_lon)
        if any(value is not None for value in coordinates):
            if None in coordinates:
                raise HTTPException(422, "Give latitude and longitude for both route pins.")
            a = {"name": "Start", "label": "Start", "lat": from_lat, "lon": from_lon}
            b = {"name": "Destination", "label": "Destination", "lat": to_lat, "lon": to_lon}
            return check(a, b, risk_src.view(sim_date), recent_posts(sim_date=sim_date), window)
        if not (from_ and to):
            raise HTTPException(422, "Give two places: from and to.")
        return check_places(from_, to, sim_date, window)
    except RouteError as e:
        raise HTTPException(404, str(e))
    except requests.RequestException:
        raise HTTPException(503, "The routing or place-search service didn't answer. Please try again.")
