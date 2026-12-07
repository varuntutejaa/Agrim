"""Agrim API (FastAPI).

Run from the repo root:
    uvicorn api.main:app --reload --port 8000
Docs (auto-generated): http://localhost:8000/docs

Agrim has ONE risk system: the MCG flood-risk engine (flood_ml_engine/). Every risk shown anywhere
comes from it (api/risk.py), in one shape (api/engine_view.py):
  GET  /engine/live               live forecast: the engine's ERA5 model on ECMWF, GFS and ICON forecast rain,
                                  next 24 h and the 24 h after (api/engine_live.py); experimental
  GET  /engine/at?date=D          simulator: a historical storm replay on the IMERG satellite rain recorded then
  GET  /engine/hotspots           every MCG hotspot's static vulnerability (K-Means profile, drivers, causes)
  GET  /engine/health
  GET  /health                    is the server up, and when the live engine last ran

  Weather and context (no risk scoring): GET /weather (api/weather.py), GET /rain/imd?date=D (IMD rain-gauge
  rain for the simulator's day), GET /network/streams, /network/drains, /sensors/proposed (illustrative).

  Access (api/auth.py): the public endpoints need no login. The MCG desk endpoints need a staff sign-in
  (POST /auth/login) and a role that allows the action: live writes need 'ops:write' (officer, admin);
  drills (simulator replay) and desk reads need 'dashboard:view' (viewer, officer, admin).

  MCG desk (from the engine's levels and its operational actions):
  GET  /orders/{zone}             order sheet and crew SMS per zone ("all" for every zone); ?window=, ?sim_date=
  GET  /checklist, POST /checklist   SOP ticks per engine run;  POST /exercise/reset clears drill ticks
  GET  /alerts/public             High and Severe spots in plain English and Hindi ("roads to avoid")
  POST /alerts/draft              citizen SMS (EN + HI) and IVR script for each Severe spot
  POST /alerts/send               officer-approved send via the configured channel (console by default)
  GET  /alerts/log                what was sent, when, by whom (numbers masked)

  Route checks (api/routes.py), Agrim Sathi (api/sathi.py), field reports (api/field.py), community
  reports (api/community.py), staff sign-in (api/auth.py).
"""
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query
from pydantic import BaseModel, Field
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from api import data, db, ops, risk, scheduler


def _demo_account():
    """The public demo account on the sign-in page (api/auth.py). A server without an account
    database simply has no demo; nothing here stops the server from starting."""
    import logging
    from api import auth, field_store
    try:
        logging.getLogger("agrim").info("demo account: %s", auth.ensure_demo_account())
    except field_store.NotConfigured:
        pass
    except Exception as err:   # a database hiccup must not keep the public site down
        logging.getLogger("agrim").warning("demo account not checked: %s", type(err).__name__)


@asynccontextmanager
async def lifespan(_app):
    sched = scheduler.start()   # no-op unless SCHEDULER=on
    _demo_account()
    yield
    if sched:
        sched.shutdown(wait=False)
    db.close()


app = FastAPI(title="Agrim API", version="0.4.0", lifespan=lifespan,
              description="Waterlogging early warning for Gurugram's MCG hotspots, from the MCG flood-risk engine.")

# The React app runs on a different origin (Vite dev server / Vercel).
# Allowed: local dev, the public site, and this project's Vercel preview builds.
# CORS_ORIGINS (comma-separated) can add more without a code change.
PUBLIC_SITE = "https://agrim-two.vercel.app"
origins = {"http://localhost:5173", PUBLIC_SITE}
origins |= {o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()}
app.add_middleware(CORSMiddleware, allow_origins=sorted(origins),
                   allow_origin_regex=r"https://agrim-[a-z0-9]+-varuntutejaas-projects\.vercel\.app",
                   allow_methods=["*"], allow_headers=["*"])
# Map layers are mostly repeated coordinates; gzip cuts them ~5x (matters on phones).
app.add_middleware(GZipMiddleware, minimum_size=1000)

# Field Flood Reports (api/field.py): crew checks, desk review, photos.
from api.field import router as field_router  # noqa: E402
app.include_router(field_router)
from api import auth  # noqa: E402
app.include_router(auth.router)
from api import sathi  # noqa: E402
app.include_router(sathi.router)
from api import collection, community, engine, engine_live, routes, spot_detail, weather  # noqa: E402
app.include_router(collection.router)
app.include_router(community.router)
app.include_router(routes.router)
app.include_router(weather.router)
app.include_router(engine_live.router)
app.include_router(engine.router)     # the MCG flood-risk engine (flood_ml_engine/)
app.include_router(spot_detail.router)


@app.get("/health")
def health():
    from api import engine_live
    hit = engine_live._cache.get("live")
    body = hit["body"] if hit else None
    return {"ok": True, "engine_live_issued_at": body and body["issued_at"], "engine_live_available": body and body["available"],
            "forecast_fetched_at": body and body.get("fetched_at")}


def _network_or_404(name: str):
    data_ = data.network_file(name)
    if data_ is None:
        raise HTTPException(404, "Network not built yet. Run: python -m pipeline.build_network")
    return data_


@app.get("/network/streams")
def network_streams():
    return _network_or_404("streams")


@app.get("/network/drains")
def network_drains():
    return _network_or_404("drains")


@app.get("/rain/imd")
def rain_imd(date: str):
    """Simulator mode: IMD rain-gauge rain per 0.25 deg cell around Gurugram, for the 24 h windows
    from 08:30 IST on the day before, the day, and the two days after (weather information only)."""
    from pipeline import imd_rain
    try:
        return imd_rain.grid(date)
    except ValueError as e:
        raise HTTPException(422, str(e))


# --- MCG operations ---------------------------------------------------------------------

def _desk_guard(user: dict | None, live: bool = True) -> str:
    """Writes need the database and a signed-in staff member (api/auth.py). Live writes
    need the 'ops:write' permission (officer, admin); drills need only 'dashboard:view',
    so viewers and trainees can practise. Returns the username recorded as the officer."""
    if user and user.get("demo"):
        raise HTTPException(403, "The demo account is read-only.")
    if not db.configured():
        raise HTTPException(503, "Database not configured: add DATABASE_URL (Neon) to .env.")
    return auth.check(user, "ops:write" if live else "dashboard:view")["username"]


def _ops_call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except ops.OpsError as err:
        raise HTTPException(422, str(err))


SIM_DATE = r"^20\d\d-\d\d-\d\d$"


def _window(window: str) -> str:
    if window not in risk.WINDOWS:
        raise HTTPException(422, "window must be next_24h or day_2")
    return window


@app.get("/orders/{zone}")
def orders(zone: str, window: str = "next_24h", sim_date: str | None = Query(default=None, pattern=SIM_DATE),
           user: dict = Depends(auth.require("dashboard:view"))):
    """Orders from the engine: the live forecast, or (sim_date) a drill on the simulator's replay."""
    from api.orders import build_orders
    return build_orders(risk.view(sim_date), zone=zone, window=_window(window), exercise=bool(sim_date))


class CheckRequest(BaseModel):
    run_key: str
    zone: str
    hotspot_id: str = ""
    item: str
    done: bool
    officer: str = ""   # ignored: the signed-in username is recorded


@app.get("/checklist")
def get_checklist(run_key: str, user: dict = Depends(auth.require("dashboard:view"))):
    if user.get("demo") or not db.configured():
        return {"available": False, "ticks": []}
    return {"available": True, "ticks": ops.checklist(run_key)}


@app.post("/checklist")
def set_checklist(body: CheckRequest, user: dict | None = Depends(auth.optional_user)):
    officer = _desk_guard(user, live=body.run_key != ops.EXERCISE_RUN)
    return _ops_call(ops.set_check, body.run_key, body.zone, body.hotspot_id, body.item, body.done, officer)


@app.post("/exercise/reset")
def exercise_reset(user: dict | None = Depends(auth.optional_user)):
    _desk_guard(user, live=False)
    ops.reset_exercise()
    return {"ok": True}


# --- Citizen alerts -------------------------------------------------------------------------

class AlertRequest(BaseModel):
    window: str = Field("next_24h", pattern="^(next_24h|day_2)$")
    sim_date: str | None = Field(default=None, pattern=SIM_DATE)    # a drill on the simulator's replay


@app.get("/alerts/public")
def alerts_public(window: str = "next_24h", sim_date: str | None = Query(default=None, pattern=SIM_DATE)):
    from api.alerts import citizen_items, underpasses_near
    v = risk.view(sim_date)
    w = _window(window)
    return {"items": citizen_items(v, w, exercise=bool(sim_date)), "underpasses": underpasses_near(v, w),
            "mode": v.get("mode"), "available": v.get("available", False)}


@app.post("/alerts/draft")
def alerts_draft(req: AlertRequest, user: dict = Depends(auth.require("dashboard:view"))):
    from api import notify
    from api.alerts import alert_for, citizen_items
    exercise = bool(req.sim_date)
    items = [i for i in citizen_items(risk.view(req.sim_date), req.window, exercise) if i["level"] == "RED"]
    return {"exercise": exercise, "channel": "preview" if user.get("demo") else notify.channel(),
            "alerts": [alert_for(i, exercise) for i in items]}


class SendRequest(AlertRequest):
    officer: str = ""   # ignored: the signed-in username is recorded
    hotspot_ids: list[str] = Field(min_length=1, max_length=200)


@app.post("/alerts/send")
def alerts_send(req: SendRequest, user: dict | None = Depends(auth.optional_user)):
    """Re-creates the messages on the server (never sends text from the request) and sends them."""
    from api import notify
    from api.alerts import alert_for, citizen_items
    exercise = bool(req.sim_date)
    officer = _desk_guard(user, live=not exercise)
    chosen = set(req.hotspot_ids)
    alerts = [alert_for(i, exercise) for i in citizen_items(risk.view(req.sim_date), req.window, exercise)
              if i["level"] == "RED" and i["hotspot_id"] in chosen]
    if not alerts:
        raise HTTPException(422, "None of those spots is rated Severe right now; nothing sent.")
    records = []
    for a in alerts:
        for r in notify.send(f"{a['sms_hi']}\n{a['sms_en']}"):
            records.append({**r, "hotspot_id": a["hotspot_id"], "level": a["level"],
                            "sms_en": a["sms_en"], "sms_hi": a["sms_hi"]})
    ops.log_alerts(officer, exercise, records)
    return {"sent": len(alerts), "results": records}


@app.get("/alerts/log")
def alerts_log(limit: int = 50, user: dict = Depends(auth.require("dashboard:view"))):
    if user.get("demo") or not db.configured():
        return {"available": False, "alerts": []}
    return {"available": True, "alerts": ops.alert_log(min(limit, 200))}


@app.get("/sensors/proposed")
def sensors_proposed():
    """Proposed sensor sites. Illustrative: is_synthetic = true, not installed sensors."""
    from pipeline.config import SYNTHETIC_DIR
    path = SYNTHETIC_DIR / "proposed_sensors.geojson"
    if not path.exists():
        raise HTTPException(404, "Run: python -m pipeline.propose_sensors")
    return data._read_json_cached(path)
