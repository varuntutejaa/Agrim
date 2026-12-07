"""Citizen alerts from the MCG flood-risk engine, in plain English and Hindi, and a mock voice-call script.

  citizen_items(v, window)     the High (Orange) and Severe (Red) spots in the window, Severe first, with
                               when (the engine's onset and peak hours) and what to do (the level's advice)
  alert_for(item)              SMS text (Hindi and English) and an IVR script for a Severe (Red) spot
  underpasses_near(v, window)  mapped underpasses (OpenStreetMap) within 1.5 km of a Severe spot

`v` is the engine's result (api/risk.py view()). Messages say "Agrim pilot" and never claim to be from
MCG; exercise messages (the simulator's replay) are marked EXERCISE / अभ्यास. Risk levels are relative
severity, not probabilities, so the texts never give a chance of flooding.
"""
import json
from datetime import datetime
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from api import engine_view as view
from api import risk as risk_src
from pipeline.config import ROOT, TIMEZONE

IST = ZoneInfo(TIMEZONE)
# Every mapped underpass: OpenStreetMap tunnel and below-ground roads, one point each (pipeline/web_layers.py).
UNDERPASSES = ROOT / "web" / "public" / "layers" / "underpasses.geojson"
UNDERPASS_NEAR_KM = 1.5
ALERT_LEVELS = ("RED", "ORANGE")
SMS_TIP = {"RED": ("Avoid it during and after heavy rain; never drive through water you can't see the bottom of.",
                   "भारी बारिश के दौरान और बाद में इससे बचें; जिस पानी की गहराई न दिखे उसमें गाड़ी न चलाएँ।"),
           "ORANGE": ("Avoid it around that time if you can, or allow extra time.",
                      "हो सके तो उस समय इससे बचें, या ज़्यादा समय लेकर चलें।")}
PART_HI = ((5, "सुबह"), (12, "दोपहर"), (16, "शाम"), (20, "रात"))


def _clock(dt: datetime) -> str:
    return dt.strftime("%-I %p").lower()


def _part_hi(dt: datetime) -> str:
    part = "रात"
    for h, name in PART_HI:
        if dt.hour >= h:
            part = name
    return part


def _day(dt: datetime, now: datetime, exercise: bool) -> tuple[str, str]:
    off = (dt.date() - now.date()).days
    if exercise or off not in (0, 1):
        return dt.strftime("%a %-d %b"), dt.strftime("%-d/%-m")
    return ("today", "आज") if off == 0 else ("tomorrow", "कल")


def when_phrase(row: dict, now: datetime, exercise: bool = False) -> tuple[str, str]:
    """('from 1 pm today, worst around 7 pm today', ...) from the engine's onset and peak hours."""
    if not row.get("peak_at"):
        return "in these 24 hours", "इन 24 घंटों में"
    pk = datetime.fromisoformat(row["peak_at"]).astimezone(IST)
    on = datetime.fromisoformat(row["onset_at"]).astimezone(IST) if row.get("onset_at") else pk
    pe, ph = _day(pk, now, exercise)
    if on >= pk:
        return f"around {_clock(pk)} {pe}", f"{ph} {_part_hi(pk)} {pk.strftime('%-I')} बजे के आसपास"
    oe, oh = _day(on, now, exercise)
    return (f"from {_clock(on)} {oe}, worst around {_clock(pk)} {pe}",
            f"{oh} {_part_hi(on)} {on.strftime('%-I')} बजे से, सबसे ज़्यादा {ph} {_part_hi(pk)} {pk.strftime('%-I')} बजे")


def citizen_items(v: dict, window: str = "next_24h", exercise: bool = False) -> list[dict]:
    """High and Severe spots with when and what to do, in both languages, Severe first."""
    now = datetime.now(IST)
    pts = {p["id"]: p for p in risk_src.points()}
    items = []
    for r in v["windows"][window]["hotspots"]:
        if r["level"] not in ALERT_LEVELS:
            continue
        when_en, when_hi = when_phrase(r, now, exercise)
        where = next((pts[i] for i in r["mcg_ids"] if i in pts), None)
        items.append({"hotspot_id": str(r["hotspot_id"]), "name": r["name"], "level": r["level"],
                      "label_en": view.label(r["level"]), "label_hi": view.label(r["level"], "hi"),
                      "when_en": when_en, "when_hi": when_hi, "advice_en": view.advice(r["level"]),
                      "advice_hi": view.advice(r["level"], "hi"), "ward": r.get("ward"), "zone": r.get("zone"),
                      "mcg_ids": r["mcg_ids"], "lat": where["lat"] if where else None, "lon": where["lon"] if where else None})
    items.sort(key=lambda i: i["level"] != "RED")
    return items


def alert_for(item: dict, exercise: bool = False) -> dict:
    """SMS text in English and Hindi, plus a mock IVR script (TwiML-style XML, no call is placed)."""
    tag_en, tag_hi = ("EXERCISE: ", "अभ्यास: ") if exercise else ("", "")
    tip_en, tip_hi = SMS_TIP.get(item["level"], SMS_TIP["ORANGE"])
    en = f"{tag_en}Agrim pilot: {item['label_en']} of waterlogging at {item['name']}, {item['when_en']}. {tip_en}"
    hi = f"{tag_hi}Agrim पायलट: {item['name']} पर जलभराव का {item['label_hi']}, {item['when_hi']}। {tip_hi}"
    ivr = ("<Response>"
           f'<Say language="hi-IN">{escape(hi)}</Say><Pause length="1"/>'
           f'<Say language="en-IN">{escape(en)}</Say><Pause length="1"/>'
           f'<Say language="hi-IN">{escape(hi)}</Say>'
           "</Response>")
    clear = all_clear_for(item["name"], exercise)
    return {"hotspot_id": item["hotspot_id"], "name": item["name"], "level": item["level"],
            "sms_en": en, "sms_hi": hi, "ivr": ivr, "all_clear_en": clear["sms_en"], "all_clear_hi": clear["sms_hi"]}


def all_clear_for(name: str, exercise: bool = False) -> dict:
    """The all-clear, Hindi then English. An officer sends it after the rain, once the
    spot has been checked; until then the warning stands. Never sent automatically."""
    tag_en, tag_hi = ("EXERCISE: ", "अभ्यास: ") if exercise else ("", "")
    return {"sms_hi": f"{tag_hi}Agrim पायलट: {name} पर जलभराव का खतरा टल गया है और जगह की जाँच हो चुकी है। सावधानी से चलें।",
            "sms_en": f"{tag_en}Agrim pilot: All clear at {name}. The waterlogging risk has passed and the spot has been checked. Drive with care."}


def underpasses_near(v: dict, window: str = "next_24h") -> list[dict]:
    """Mapped underpasses (OpenStreetMap) within UNDERPASS_NEAR_KM of a spot the engine rates Severe.

    The engine doesn't score underpasses; this only says which ones are near a Severe spot,
    so drivers can check before going through."""
    pts = {p["id"]: p for p in risk_src.points()}
    red = [(r["name"], pts[i]) for r in v["windows"][window]["hotspots"] if r["level"] == "RED"
           for i in r["mcg_ids"][:1] if i in pts]
    if not red or not UNDERPASSES.exists():
        return []
    best: dict[str, dict] = {}
    for f in json.loads(UNDERPASSES.read_text())["features"]:
        lon, lat = f["geometry"]["coordinates"]
        name, d = min(((n, risk_src.km(lat, lon, p["lat"], p["lon"])) for n, p in red), key=lambda x: x[1])
        if d > UNDERPASS_NEAR_KM:
            continue
        label = (f["properties"].get("name") or "").strip() or f"Unnamed underpass near {name}"
        if label not in best or d < best[label]["km"]:
            best[label] = {"name": label, "near": name, "km": round(d, 1), "source": "OpenStreetMap"}
    return sorted(best.values(), key=lambda u: u["km"])
