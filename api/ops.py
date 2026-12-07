"""MCG operations: the SOP checklist and the log of citizen alerts.

The desk works from the MCG flood-risk engine's levels (api/risk.py): orders, alerts and the
checklist all follow them. Officers record what was done; they do not change the engine's levels.

Checklist
  The SOP steps, ticked per engine run (run_key: the live forecast's issue time, or "exercise" for a
  simulator replay): T-24 h list issued (per zone), T-12 h inlets cleared and pump in place,
  T-3 h pump running (per hotspot).

Alerts log
  One row per citizen alert per recipient (recipient masked), with the level and both texts.
"""
from datetime import date, datetime
from zoneinfo import ZoneInfo

from api import db
from pipeline.config import TIMEZONE

IST = ZoneInfo(TIMEZONE)
CHECK_ITEMS = ("list_issued", "gullies_cleared", "pump_moved", "pump_tested")
EXERCISE_RUN = "exercise"


def now() -> datetime:
    return datetime.now(IST)


def _clean(text: str | None, limit: int) -> str:
    """Strip control characters and trim to `limit` characters."""
    return " ".join((text or "").replace("\x00", "").split())[:limit]


class OpsError(ValueError):
    """Bad input from the form; shown to the officer as is."""


# --- Checklist ---------------------------------------------------------------------

def set_check(run_key: str, zone: str, hotspot_id: str, item: str, done: bool, officer: str) -> dict:
    officer = _clean(officer, 80)
    if len(officer) < 2:
        raise OpsError("Enter your name (at least 2 characters).")
    if item not in CHECK_ITEMS:
        raise OpsError("Unknown checklist item.")
    with db.connect() as conn:
        row = conn.execute(db.q(
            """INSERT INTO {checklist} (run_key, zone, hotspot_id, item, done, officer)
               VALUES (%s, %s, %s, %s, %s, %s)
               ON CONFLICT (run_key, zone, hotspot_id, item)
               DO UPDATE SET done = EXCLUDED.done, officer = EXCLUDED.officer, updated_at = now()
               RETURNING *"""),
            (_clean(run_key, 40), _clean(zone, 40), _clean(hotspot_id, 20), item, done, officer),
        ).fetchone()
    return _jsonable(row)


def checklist(run_key: str) -> list[dict]:
    with db.connect() as conn:
        found = conn.execute(db.q("SELECT * FROM {checklist} WHERE run_key = %s"), (run_key,)).fetchall()
    return [_jsonable(r) for r in found]


def reset_exercise() -> None:
    """Clear exercise ticks, to start a fresh drill."""
    with db.connect() as conn:
        conn.execute(db.q("DELETE FROM {checklist} WHERE run_key = %s"), (EXERCISE_RUN,))


def _jsonable(row: dict) -> dict:
    out = {}
    for k, v in row.items():
        if isinstance(v, datetime):
            out[k] = v.astimezone(IST).isoformat(timespec="seconds")
        elif isinstance(v, date):
            out[k] = v.isoformat()
        else:
            out[k] = v
    return out


# --- Alerts log ------------------------------------------------------------------------

def log_alerts(officer: str, is_exercise: bool, records: list[dict]) -> None:
    """Store one row per alert per recipient (recipient already masked)."""
    with db.connect() as conn:
        for r in records:
            conn.execute(db.q(
                """INSERT INTO {alerts_log} (officer, hotspot_id, level, is_exercise, channel, recipient, status,
                                             detail, sms_en, sms_hi)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"""),
                (officer, r["hotspot_id"], r["level"], is_exercise, r["channel"], r["to"], r["status"],
                 r.get("detail"), r["sms_en"], r["sms_hi"]))


def alert_log(limit: int = 50) -> list[dict]:
    with db.connect() as conn:
        found = conn.execute(db.q("SELECT * FROM {alerts_log} ORDER BY created_at DESC LIMIT %s"), (limit,)).fetchall()
    return [_jsonable(r) for r in found]
