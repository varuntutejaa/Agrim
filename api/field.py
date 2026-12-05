"""Field Flood Reports: MCG crews check their spots and every check becomes a dataset row.

A report reaches the training data only after an officer approves it, and
demo reports (is_demo) never do (pipeline/export_field_reports.py).

Endpoints
  GET  /field/rain-status            is it raining in Gurugram (last 3 h / next 3 h > 2 mm/h)?
  GET  /field/context?lat=&lon=      nearest known spot, distance, model rain, Agrim's level there
  GET  /field/locations              the places a crew can choose (plus approved new places)
  POST /field-reports                a crew's check (demo checks are always accepted)
  GET  /field-reports?status=pending the desk's review list
  POST /field-reports/{id}/review    approve / reject (reason required to reject)
  GET  /field-photos/{token}         a stored photo (the unguessable token is the only key)

Access (api/auth.py): sending a report needs a staff sign-in; a real (non-demo)
report needs the 'field:submit' permission (crew, officer, admin), and the signed-in
username is stored as reporter_id. Reading reports needs 'field:read'; approving or
rejecting a real report needs 'field:review' (demo reports: any dashboard role). Reporter ids only, never
names or phone numbers. EXIF is stripped from every stored photo; capture time
and GPS (read on the phone before stripping) are kept as separate fields.
Face and number-plate blurring is NOT done yet (follow-up).
"""
import base64
import binascii
import csv
import io
import json
import math
import os
import re
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, field_validator, model_validator

from api import auth, field_store
from pipeline.config import DATA_DIR, RAIN_DIR, TIMEZONE

IST = ZoneInfo(TIMEZONE)
LOCATIONS_CSV = DATA_DIR / "field" / "locations.csv"
FORECAST_CSV = RAIN_DIR / "forecast" / "latest.csv"
RISK_JSON = DATA_DIR / "forecast" / "latest_risk.json"

DEPTH_CM = {"ankle": 15, "knee": 45, "waist": 90, "vehicles_stuck": 60}    # by convention
NEAR_M = 300
PHOTO_MAX_PX = 1600
PHOTO_MAX_BYTES = 8 * 1024 * 1024
PHOTO_OLD_H = 2
REGION = (28.15, 76.6, 28.75, 77.45)       # south, west, north, east: all of Gurugram district and surroundings
LEVEL_WORD = {"red": "Red", "amber": "Amber", "green": "Green"}
DEPTH_WORD = {"ankle": "ankle-deep", "knee": "knee-deep", "waist": "waist-deep", "vehicles_stuck": "vehicles stuck"}


def rain_threshold() -> float:
    return float(os.getenv("FIELD_RAIN_MMH", "2"))


def rain_window_h() -> int:
    return int(os.getenv("FIELD_RAIN_WINDOW_H", "3"))


# ---- places ------------------------------------------------------------------------------
def haversine_m(a_lat, a_lon, b_lat, b_lon) -> float:
    r = 6_371_000
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dp, dl = p2 - p1, math.radians(b_lon - a_lon)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def locations() -> list[dict]:
    out = []
    if LOCATIONS_CSV.exists():
        with LOCATIONS_CSV.open(newline="") as f:
            for r in csv.DictReader(f):
                out.append({"location_id": r["location_id"], "name": r["name"], "lat": float(r["lat"]),
                            "lon": float(r["lon"]), "source": r.get("source", ""), "pin": r.get("geocode_status", "")})
    try:
        for p in field_store.store().places():
            out.append({"location_id": p["location_id"], "name": p["name"], "lat": float(p["lat"]), "lon": float(p["lon"]),
                        "source": "added from a field report", "pin": "field GPS"})
    except field_store.NotConfigured:
        pass
    return out


def nearest(lat: float, lon: float) -> tuple[dict | None, float | None]:
    best, best_d = None, None
    for loc in locations():
        d = haversine_m(lat, lon, loc["lat"], loc["lon"])
        if best_d is None or d < best_d:
            best, best_d = loc, d
    return best, best_d


# ---- forecast: rain and Agrim's level ---------------------------------------------------------
_fc: dict = {}


def _forecast():
    """Hourly rain per grid point and model, from the latest forecast fetch (cached by file time)."""
    import pandas as pd
    if not FORECAST_CSV.exists():
        return None
    mt = FORECAST_CSV.stat().st_mtime
    if _fc.get("mtime") != mt:
        df = pd.read_csv(FORECAST_CSV, parse_dates=["time"])
        _fc.update(mtime=mt, df=df)
    return _fc["df"]


def _now_ist(now: datetime | None = None) -> datetime:
    return (now or datetime.now(IST)).astimezone(IST).replace(tzinfo=None)


def rain_status(now: datetime | None = None) -> dict:
    """rain_active if any point, any model, shows more than the threshold in the last or next few hours."""
    df = _forecast()
    thr, win = rain_threshold(), rain_window_h()
    base = {"rain_active": False, "threshold_mm_per_h": thr, "window_h": win, "max_mm_per_h": None,
            "source": "Open-Meteo forecast (ECMWF, GFS, ICON), hourly, latest fetch"}
    if df is None:
        return {**base, "note": "no forecast on this server yet"}
    t = _now_ist(now)
    w = df[(df["time"] >= t - timedelta(hours=win)) & (df["time"] <= t + timedelta(hours=win))]
    if w.empty or w["precip_mm"].isna().all():
        return {**base, "note": "the latest forecast doesn't cover these hours"}
    top = w.loc[w["precip_mm"].idxmax()]
    mx = float(top["precip_mm"])
    return {**base, "rain_active": mx > thr, "max_mm_per_h": round(mx, 1), "at_point": top["point_id"],
            "at_time": top["time"].isoformat(), "model": top["model"]}


def rain_at(lat: float, lon: float, now: datetime | None = None) -> dict:
    """Model rain at the nearest grid point: last 1 h and last 3 h (ECMWF; a model estimate, not a gauge)."""
    df = _forecast()
    if df is None:
        return {"last_1h_mm": None, "last_3h_mm": None, "label": "model estimate (no forecast loaded)"}
    e = df[df["model"] == "ecmwf_ifs"]
    pts = e.drop_duplicates("point_id")[["point_id", "lat", "lon"]]
    i = ((pts["lat"] - lat) ** 2 + ((pts["lon"] - lon) * math.cos(math.radians(lat))) ** 2).idxmin()
    pid = pts.loc[i, "point_id"]
    s = e[e["point_id"] == pid].set_index("time")["precip_mm"]
    t = _now_ist(now).replace(minute=0, second=0, microsecond=0)
    last = lambda h: s[(s.index > t - timedelta(hours=h)) & (s.index <= t)]  # noqa: E731
    one, three = last(1), last(3)
    return {"last_1h_mm": round(float(one.sum()), 1) if len(one) else None,
            "last_3h_mm": round(float(three.sum()), 1) if len(three) else None,
            "grid_point": pid, "label": "model estimate (ECMWF, about 9 km cells), not a rain gauge"}


def alert_level(location_id: str | None) -> str | None:
    """Agrim's level for the next 24 h at this spot, if it is a scored hotspot."""
    if not location_id or not RISK_JSON.exists():
        return None
    try:
        risk = json.loads(RISK_JSON.read_text())
    except (OSError, ValueError):
        return None
    for h in risk.get("hotspots", []):
        if h["id"] == location_id and h.get("scored"):
            return h["windows"]["next_24h"]["level"]
    return None


# ---- the report -----------------------------------------------------------------------------
PHONE = re.compile(r"\d{7,}")


class FieldReportIn(BaseModel):
    client_id: str = Field(pattern=r"^[A-Za-z0-9-]{8,64}$")    # the phone's id for this report (safe resends)
    observed_at: datetime
    trigger: Literal["rain_banner", "daily_check", "manual"]
    location_id: str | None = None
    new_place_name: str | None = Field(default=None, max_length=120)
    lat: float | None = None
    lon: float | None = None
    gps_accuracy_m: float | None = Field(default=None, ge=0, le=10_000)
    pin_lat: float | None = None             # the exact spot, pinned on the satellite map
    pin_lon: float | None = None
    distance_reason: str | None = Field(default=None, max_length=200)
    water: bool
    depth_class: Literal["ankle", "knee", "waist", "vehicles_stuck"] | None = None
    duration_class: Literal["lt1h", "1to3h", "gt3h", "unknown"] | None = None
    drains_blocked: Literal["yes", "no", "cant_see"]
    passable: Literal["yes", "slow", "no"]
    note: str | None = Field(default=None, max_length=500)
    photo_b64: str | None = None
    photo_taken_at: datetime | None = None
    photo_lat: float | None = None
    photo_lon: float | None = None
    reporter_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{1,31}$")
    zone: str | None = Field(default=None, max_length=24)
    is_demo: bool = False
    lang: Literal["en", "hi"] = "en"

    @field_validator("reporter_id")
    @classmethod
    def no_phone_numbers(cls, v):
        if PHONE.search(v):
            raise ValueError("reporter_id looks like a phone number: use your crew id, not a number or a name")
        return v

    @field_validator("note")
    @classmethod
    def no_phone_in_note(cls, v):
        if v and PHONE.search(re.sub(r"[\s-]", "", v)):
            raise ValueError("please don't put phone numbers in the note")
        return v.strip() if v else v

    @model_validator(mode="after")
    def consistent(self):
        if self.observed_at.tzinfo is None:
            raise ValueError("observed_at needs a time zone")
        now = datetime.now(IST)
        if self.observed_at > now + timedelta(minutes=10):
            raise ValueError("observed_at is in the future")
        if self.observed_at < now - timedelta(days=14):
            raise ValueError("observed_at is more than 14 days old")
        if (self.lat is None) != (self.lon is None):
            raise ValueError("send both lat and lon, or neither")
        if self.lat is not None and not (REGION[0] <= self.lat <= REGION[2] and REGION[1] <= self.lon <= REGION[3]):
            raise ValueError("the GPS position is outside Gurugram")
        if (self.pin_lat is None) != (self.pin_lon is None):
            raise ValueError("send both pin_lat and pin_lon, or neither")
        if self.pin_lat is not None and not (REGION[0] <= self.pin_lat <= REGION[2] and REGION[1] <= self.pin_lon <= REGION[3]):
            raise ValueError("the pinned spot is outside Gurugram")
        if bool(self.location_id) == bool(self.new_place_name):
            raise ValueError("choose a known spot or name a new place (one of the two)")
        if self.new_place_name and self.lat is None and self.pin_lat is None:
            raise ValueError("a new place needs a position: use GPS or drop a pin")
        if self.water:
            if not self.depth_class:
                raise ValueError("water = yes needs a depth")
            if not self.duration_class:
                raise ValueError("water = yes needs how long it has been there")
            if not self.photo_b64:
                raise ValueError("water = yes needs a photo")
        elif self.depth_class:
            raise ValueError("depth only applies when there is water")
        return self


def process_photo(b64: str) -> bytes:
    """Decode, re-encode as JPEG at most 1600 px, without EXIF (rotation applied first)."""
    from PIL import Image, ImageOps, UnidentifiedImageError
    try:
        raw = base64.b64decode(b64.split(",", 1)[-1], validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(422, "photo is not valid base64")
    if len(raw) > PHOTO_MAX_BYTES:
        raise HTTPException(413, "photo is too large (max 8 MB)")
    try:
        im = Image.open(io.BytesIO(raw))
        im.load()
    except (UnidentifiedImageError, OSError):
        raise HTTPException(422, "photo could not be read as an image")
    im = ImageOps.exif_transpose(im)
    if im.mode not in ("RGB", "L"):
        im = im.convert("RGB")
    im.thumbnail((PHOTO_MAX_PX, PHOTO_MAX_PX))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=82, optimize=True)        # no exif= argument: nothing from the original is kept
    return out.getvalue()


_rate: dict[str, deque] = defaultdict(deque)


def _rate_ok(reporter_id: str) -> bool:
    limit = int(os.getenv("FIELD_RATE_PER_HOUR", "30"))
    q, now = _rate[reporter_id], time.monotonic()
    while q and now - q[0] > 3600:
        q.popleft()
    if len(q) >= limit:
        return False
    q.append(now)
    return True


def forecast_vs_reality(rep: dict) -> str:
    said = LEVEL_WORD.get(rep.get("alert_level") or "", None)
    crew = DEPTH_WORD.get(rep.get("depth_class") or "", "water on the road") if rep.get("water") else "no water"
    return f"Agrim said {said}, crew says {crew}" if said else f"Not a scored spot; crew says {crew}"


def submit(body: FieldReportIn, user: dict | None) -> dict:
    """Check, enrich and store one crew report. Returns {report, warnings, created}.
    The signed-in username is the reporter id, whatever the form sent."""
    if user is None:
        raise HTTPException(401, "Sign in to send field reports.")
    if not body.is_demo:
        auth.check(user, "field:submit")
    body = body.model_copy(update={"reporter_id": user["username"]})
    if not _rate_ok(body.reporter_id):
        raise HTTPException(429, "Too many reports from this crew id in the last hour.")
    warnings = []
    loc = None
    if body.location_id:
        loc = next((x for x in locations() if x["location_id"] == body.location_id), None)
        if loc is None:
            raise HTTPException(422, f"unknown location_id {body.location_id}")
    distance = None
    if loc and body.lat is not None:
        distance = round(haversine_m(body.lat, body.lon, loc["lat"], loc["lon"]))
        if distance > NEAR_M:
            if not (body.distance_reason and len(body.distance_reason.strip()) >= 3):
                raise HTTPException(422, f"You are {distance} m from {loc['name']}: give a reason, or choose the nearer spot.")
            warnings.append("far_from_spot")
    if body.photo_taken_at and body.photo_taken_at < body.observed_at - timedelta(hours=PHOTO_OLD_H):
        warnings.append("photo_older_than_2h")
    photo_url = photo_sha = None
    if body.photo_b64:
        try:
            st = field_store.store()
        except field_store.NotConfigured as e:
            raise HTTPException(503, str(e))
        tok, photo_sha = st.put_photo(process_photo(body.photo_b64))
        photo_url = f"/field-photos/{tok}"
    plat, plon = ((body.pin_lat, body.pin_lon) if body.pin_lat is not None else (body.lat, body.lon) if body.lat is not None
                  else ((loc["lat"], loc["lon"]) if loc else (None, None)))
    rain = rain_at(plat, plon) if plat is not None else {"last_1h_mm": None, "last_3h_mm": None}
    rec = {
        "client_id": body.client_id, "observed_at": body.observed_at.isoformat(), "trigger": body.trigger,
        "location_id": body.location_id, "new_place_name": body.new_place_name, "lat": body.lat, "lon": body.lon,
        "gps_accuracy_m": body.gps_accuracy_m, "pin_lat": body.pin_lat, "pin_lon": body.pin_lon,
        "distance_to_spot_m": distance, "distance_reason": body.distance_reason,
        "water": body.water, "depth_class": body.depth_class,
        "depth_cm": DEPTH_CM.get(body.depth_class) if body.water else 0,
        "duration_class": body.duration_class, "drains_blocked": body.drains_blocked, "passable": body.passable,
        "note": body.note, "photo_url": photo_url, "photo_sha256": photo_sha,
        "photo_taken_at": body.photo_taken_at.isoformat() if body.photo_taken_at else None,
        "photo_lat": body.photo_lat, "photo_lon": body.photo_lon,
        "model_rain_1h_mm": rain["last_1h_mm"], "model_rain_3h_mm": rain["last_3h_mm"],
        "alert_level": alert_level(body.location_id), "reporter_id": body.reporter_id, "zone": body.zone,
        "is_demo": body.is_demo, "lang": body.lang,
    }
    try:
        rep, created = field_store.store().add_report(rec)
    except field_store.NotConfigured as e:
        raise HTTPException(503, str(e))
    return {"report": {**rep, "forecast_vs_reality": forecast_vs_reality(rep)}, "warnings": warnings, "created": created}


class ReviewIn(BaseModel):
    decision: Literal["approve", "reject"]
    reviewer: str = Field(default="", max_length=60)   # the route records the signed-in username
    note: str | None = Field(default=None, max_length=300)
    add_location: bool = False              # approving a new place: also add it to the places list

    @model_validator(mode="after")
    def reason_to_reject(self):
        if self.decision == "reject" and not (self.note and len(self.note.strip()) >= 3):
            raise ValueError("a reason is required to reject")
        return self


def review(report_id: str, body: ReviewIn) -> dict:
    st = field_store.store()
    rep = st.get(report_id)
    if rep is None:
        raise HTTPException(404, "no such report")
    if rep["status"] != "pending":
        raise HTTPException(409, f"already {rep['status']}")
    out = st.review(report_id, body.decision, body.reviewer.strip(), (body.note or "").strip() or None)
    added = None
    plat, plon = (rep["pin_lat"], rep["pin_lon"]) if rep.get("pin_lat") is not None else (rep["lat"], rep["lon"])
    if body.decision == "approve" and body.add_location and rep["new_place_name"] and plat is not None:
        slug = re.sub(r"[^A-Z0-9]+", "-", rep["new_place_name"].upper()).strip("-")[:24]
        added = f"F-{slug}-{report_id[:4]}"
        st.add_place(added, rep["new_place_name"], plat, plon, report_id, body.reviewer.strip())
        st.set_location(report_id, added)
        out = st.get(report_id)
    return {"report": {**out, "forecast_vs_reality": forecast_vs_reality(out)}, "added_location": added}


# ---- routes -----------------------------------------------------------------------------------
router = APIRouter()


def _store_or_503():
    try:
        return field_store.store()
    except field_store.NotConfigured as e:
        raise HTTPException(503, str(e))


@router.get("/field/rain-status")
def get_rain_status():
    return rain_status()


@router.get("/field/locations")
def get_locations():
    return {"locations": [{**x, "alert_level": alert_level(x["location_id"])} for x in locations()]}


@router.get("/field/context")
def get_context(lat: float, lon: float):
    loc, d = nearest(lat, lon)
    return {"nearest": ({**loc, "distance_m": round(d), "alert_level": alert_level(loc["location_id"])} if loc else None),
            "rain": rain_at(lat, lon), "rain_status": rain_status(), "near_m": NEAR_M}


@router.post("/field-reports")
def post_report(body: FieldReportIn, user: dict | None = Depends(auth.optional_user)):
    return submit(body, user)


@router.get("/field-reports")
def get_reports(status: Literal["pending", "approved", "rejected"] | None = None, include_demo: bool = True,
                user: dict = Depends(auth.require("field:read"))):
    st = _store_or_503()
    rows = st.list_reports(status=status, include_demo=include_demo)
    return {"reports": [{**r, "forecast_vs_reality": forecast_vs_reality(r)} for r in rows], "counts": st.count()}


@router.post("/field-reports/{report_id}/review")
def post_review(report_id: str, body: ReviewIn, user: dict | None = Depends(auth.optional_user)):
    st = _store_or_503()
    rep = st.get(report_id)
    auth.check(user, "dashboard:view" if (rep and rep["is_demo"]) else "field:review")
    return review(report_id, body.model_copy(update={"reviewer": user["username"]}))


@router.get("/field-photos/{token}")
def get_photo(token: str):
    data = _store_or_503().get_photo(token)
    if data is None:
        raise HTTPException(404, "no such photo")
    return Response(content=data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})
