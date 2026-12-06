"""Live weather for a point, fetched by the server: the fallback for the map's weather panels.

The browser asks Open-Meteo directly first. Some networks can't reach Open-Meteo's
forecast server (api.open-meteo.com, IPv4 only) from the browser, so when that fails the
page asks this route, which fetches the same forecast server-side. Open-Meteo serves the
same /v1/forecast answer from its historical-forecast host too (which also has IPv6), so
both are tried. Same parameters and answer as
Open-Meteo's /v1/forecast, cached for 10 minutes per ~1 km, around Gurugram only.

    GET /weather/point?lat=28.46&lon=77.03

Limit: WEATHER_PER_IP per 10 minutes (default 60).
"""
import os
import time
from collections import OrderedDict, defaultdict, deque

import requests
from fastapi import APIRouter, HTTPException, Query, Request

from pipeline.config import USER_AGENT

HOSTS = ("https://api.open-meteo.com/v1/forecast", "https://historical-forecast-api.open-meteo.com/v1/forecast")
AREA = (28.0, 76.4, 28.8, 77.5)        # south, west, north, east: the district with a wide margin
TTL_S = 600
PARAMS = {
    "timezone": "Asia/Kolkata", "forecast_days": "3",
    "current": "temperature_2m,apparent_temperature,relative_humidity_2m,precipitation,weather_code,wind_speed_10m",
    "hourly": "temperature_2m,precipitation_probability,precipitation,weather_code",
    "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max",
}

_cache: OrderedDict = OrderedDict()     # (lat, lon) rounded -> (fetched at, answer)
_rate: dict[str, deque] = defaultdict(deque)

router = APIRouter(prefix="/weather")


def _allowed(ip: str) -> bool:
    q, now = _rate[ip], time.monotonic()
    while q and now - q[0] > 600:
        q.popleft()
    if len(q) >= int(os.getenv("WEATHER_PER_IP", "60")):
        return False
    q.append(now)
    return True


def forecast(lat: float, lon: float) -> dict:
    key = (round(lat, 2), round(lon, 2))
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < TTL_S:
        return hit[1]
    params = {"latitude": f"{key[0]:.2f}", "longitude": f"{key[1]:.2f}", **PARAMS}
    for i, url in enumerate(HOSTS):
        try:
            r = requests.get(url, params=params, headers={"User-Agent": USER_AGENT}, timeout=(5, 15))
            r.raise_for_status()
            data = r.json()
            break
        except requests.RequestException:
            if i == len(HOSTS) - 1:
                raise
    _cache[key] = (time.monotonic(), data)
    while len(_cache) > 500:
        _cache.popitem(last=False)
    return data


@router.get("/point")
def point(request: Request, lat: float = Query(...), lon: float = Query(...)):
    s, w, n, e = AREA
    if not (s <= lat <= n and w <= lon <= e):
        raise HTTPException(422, "Only places in and around Gurugram")
    if not _allowed(request.client.host if request.client else "?"):
        raise HTTPException(429, "Too many weather requests; try again in a few minutes.")
    try:
        return forecast(lat, lon)
    except requests.RequestException:
        raise HTTPException(502, "Open-Meteo didn't answer; try again shortly.")
