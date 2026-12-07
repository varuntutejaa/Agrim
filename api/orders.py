"""SMS-style orders for MCG zones from the MCG flood-risk engine, written so crews can act without explanation.

For every hotspot the engine rates Moderate (Yellow), High (Orange) or Severe (Red) in the window, the
engine's own operational action for that level (flood_ml_engine/config/risk_engine_config.json), with
SOP deadlines counted back from the first hour the spot reaches Moderate or worse ("onset"):
  T-12 h  High / Severe: pump and crew in place, inlets cleared;  Moderate: pump and crew availability confirmed
  T-3 h   Severe: pumps running at the spot
  T+24 h  report back: flooded? how deep? how long? (the field report form)
A simulator replay (exercise) has history for times, so it is drilled as if the rain began 24 h after
the orders were issued: a standard T-24 drill.

Two outputs: one order sheet per zone, and one short SMS (<= 160 characters) per spot for its crew.
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from api import engine_view as view
from pipeline.config import TIMEZONE

IST = ZoneInfo(TIMEZONE)
UNASSIGNED = "Unassigned"
EXERCISE_LEAD_H = 24
ACT_LEVELS = ("RED", "ORANGE", "YELLOW")
WORD = {"RED": "SEVERE", "ORANGE": "HIGH", "YELLOW": "MODERATE"}


def zone_of(r: dict) -> str:
    return str(r["zone"]) if r.get("zone") is not None else UNASSIGNED


def _t(dt: datetime) -> str:
    """'1 am Mon 9 Nov'."""
    return dt.strftime("%-I %p %a %-d %b").replace("AM", "am").replace("PM", "pm")


def _short(dt: datetime) -> str:
    """'01:00 Mon' for SMS."""
    return dt.strftime("%H:%M %a")


def _onset(r: dict, window_start: datetime, issued: datetime, exercise: bool) -> datetime:
    if exercise:
        return issued.replace(minute=0) + timedelta(hours=EXERCISE_LEAD_H)
    t = r.get("onset_at") or r.get("peak_at")
    return datetime.fromisoformat(t).astimezone(IST) if t else window_start


def _by(t: datetime, issued: datetime, sms: bool = False) -> str:
    return "NOW" if t <= issued else (_short(t) if sms else _t(t))


def build_orders(v: dict, zone: str = "all", window: str = "next_24h", exercise: bool = False) -> dict:
    issued = datetime.now(IST).replace(second=0, microsecond=0)
    w = v["windows"][window]
    window_start = datetime.fromisoformat(w["start"]).astimezone(IST) if w.get("start") else issued
    rows = w["hotspots"]
    assessed = [r for r in rows if r["level"] != "UNAVAILABLE"]
    in_zone = [r for r in rows if zone == "all" or zone_of(r) == zone]
    acts = view.level_meta(v.get("actions") or {})

    items, sms = [], []
    for r in in_zone:
        if r["level"] not in ACT_LEVELS:
            continue
        onset = _onset(r, window_start, issued, exercise)
        t12, t3, t24 = onset - timedelta(hours=12), onset - timedelta(hours=3), onset + timedelta(hours=24)
        items.append({"hotspot_id": str(r["hotspot_id"]), "name": r["name"], "zone": zone_of(r), "ward": r.get("ward"),
                      "level": r["level"], "onset": onset.isoformat(), "t12": t12.isoformat(), "t3": t3.isoformat(),
                      "t24": t24.isoformat(), "peak_at": r.get("peak_at"), "action": acts[r["level"]]["action"]})
        tag = "EXERCISE " if exercise else ""
        if r["level"] == "RED":
            text = (f"{tag}AGRIM SEVERE {r['name']}: pump+crew on site, inlets clear by {_by(t12, issued, True)}; "
                    f"pumps running {_short(t3)}. Risk from {_short(onset)}.")
        elif r["level"] == "ORANGE":
            text = (f"{tag}AGRIM HIGH {r['name']}: pre-position pump+crew, clear inlets by {_by(t12, issued, True)}. "
                    f"Risk from {_short(onset)}.")
        else:
            text = f"{tag}AGRIM MODERATE {r['name']}: confirm pump+crew, check inlets by {_by(t12, issued, True)}."
        sms.append({"hotspot_id": str(r["hotspot_id"]), "level": r["level"], "text": text[:160]})

    zone_label = "all zones" if zone == "all" else f"zone {zone}" if zone != UNASSIGNED else "hotspots without a zone"
    lines = [f"{'[EXERCISE: simulator replay] ' if exercise else ''}AGRIM ORDERS (MCG flood-risk engine), {zone_label}. "
             f"Issued {_t(issued)}."]
    by_level = {lvl: [i for i in items if i["level"] == lvl] for lvl in ACT_LEVELS}
    if not v.get("available", False):
        lines.append(f"NO RISK ASSESSMENT right now ({v.get('unavailable_reason') or 'the risk engine has no result'}). "
                     "This is not an all-clear: check the listed spots as usual.")
    elif not items:
        lines.append(f"No rain-driven action needed. All {sum(1 for r in in_zone if r['level'] == 'GREEN')} assessed "
                     "spots here are low risk." if in_zone else "No spots in this zone.")
    heads = {"RED": "SEVERE (Red)", "ORANGE": "HIGH (Orange)", "YELLOW": "MODERATE (Yellow)"}
    for lvl in ACT_LEVELS:
        group = by_level[lvl]
        if not group:
            continue
        lines.append(f"\n{heads[lvl]}, {len(group)} spot{'s' if len(group) != 1 else ''}. {acts[lvl]['action']}")
        for n, i in enumerate(group, 1):
            t12, t3 = datetime.fromisoformat(i["t12"]), datetime.fromisoformat(i["t3"])
            if lvl == "RED":
                lines.append(f"{n}. {i['name']}: pump and crew in place by {_by(t12, issued)}; pumps running by {_by(t3, issued)}.")
            elif lvl == "ORANGE":
                lines.append(f"{n}. {i['name']}: pump and crew pre-positioned, inlets cleared by {_by(t12, issued)}.")
            else:
                lines.append(f"{n}. {i['name']}: confirm pump and crew, check inlets by {_by(t12, issued)}.")
    if items:
        last = max(datetime.fromisoformat(i["t24"]) for i in items)
        lines.append(f"\nAfter the rain, a field report for each spot (flooded? depth? hours?) by {_t(last)}.")
    unassessed = sum(1 for r in in_zone if r["level"] == "UNAVAILABLE")
    if unassessed:
        lines.append(f"{unassessed} listed spot{'s' if unassessed != 1 else ''} here can't be assessed by the engine "
                     "(location not verified or no data): check them as usual.")

    return {
        "zone": zone, "window": window, "exercise": exercise, "issued_at": issued.isoformat(), "available": v.get("available", False),
        "counts": view.counts(in_zone), "text": "\n".join(lines), "items": items, "sms": sms,
        "zones": sorted({zone_of(r) for r in assessed}, key=lambda z: (z == UNASSIGNED, z)),
    }
