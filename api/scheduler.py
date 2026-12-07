"""Background refresh of the MCG risk engine's live forecast (APScheduler).

  - Every hour at :05 IST: score the engine on the latest forecast (api/engine_live.py live()), so the
    first visitor and Agrim Sathi never wait for Open-Meteo. It fetches at most once an hour, and when
    Open-Meteo refuses this server it scores the copy the scheduled GitHub job saved to the database.
  - On startup: the same, once, in the background.

Turned on with SCHEDULER=on in .env (leave off during local development, because
uvicorn --reload would start a second copy on every code change).
"""
import logging
import os

from apscheduler.schedulers.background import BackgroundScheduler

from pipeline.config import TIMEZONE

log = logging.getLogger("agrim.scheduler")


def refresh(reason: str = "") -> dict | None:
    """Run the live engine now (cached for the hour); never raises."""
    try:
        from api import engine_live
        body = engine_live.live()
        log.info("Engine refresh (%s): issued %s, available %s", reason, body["issued_at"], body["available"])
        return body
    except Exception:  # keep the scheduler alive; the page shows grey (no assessment) instead
        log.exception("Engine refresh failed (%s)", reason)
        return None


def start() -> BackgroundScheduler | None:
    if os.getenv("SCHEDULER", "off").lower() != "on":
        return None
    sched = BackgroundScheduler(timezone=TIMEZONE)
    sched.add_job(refresh, "cron", minute=5, kwargs={"reason": "hourly"}, id="hourly_engine")
    sched.add_job(refresh, kwargs={"reason": "startup"}, id="startup_engine")
    sched.start()
    log.info("Scheduler on: the MCG risk engine refreshes at :05 every hour")
    return sched
