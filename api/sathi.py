"""Agrim Sathi: a chat helper for the public ("which roads should I avoid?").

POST /sathi/chat   {messages: [{role, content}], lang, sim_date?}  ->  {reply, forecast_time, model, trip}
GET  /sathi/status ->  {available, model}

The answer is written by a language model on Groq (GROQ_API_KEY from .env; the key
never leaves the server). The model is told to answer only from a data sheet built
here for each question, and every risk on it comes from the MCG flood-risk engine
(api/risk.py), the one risk system Agrim has:
  - the engine's levels for the next 24 h and the 24 h after: the live forecast, or in
    simulator mode the historical replay of that day; Severe and High spots with their
    times, rain and reasons, and the Moderate ones by name;
  - the places the question names (found on the map) with the nearest MCG points and their
    levels, and which window the question's time ("tomorrow", "9 pm") falls in;
  - routes for a trip, scored on the engine's levels (api/routes.py);
  - mapped underpasses near a Severe spot (OpenStreetMap);
  - whether it is raining in Gurugram now (the live engine's forecast data);
  - MCG's monsoon list of waterlogging-prone points whose names match the question.

Privacy: questions go to Groq to write the answer. Nothing typed is stored or logged
here, and the page asks people not to type names or phone numbers.
Limits: SATHI_PER_IP questions per address per 10 minutes, SATHI_RPM in all per minute.
"""
import json
import os
import re
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

import requests
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from pipeline.config import ROOT

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = "openai/gpt-oss-120b"
IST = ZoneInfo("Asia/Kolkata")
MCG_POINTS = ROOT / "web" / "public" / "layers" / "mcg_points.json"
HISTORY_TURNS = 6           # earlier messages sent along with the new question
MAX_MCG = 8                 # MCG points put on the data sheet per question
MAX_PLACES = 2              # places in a question looked up on the map

RULES = """You are Agrim Sathi, the help assistant of Agrim, a waterlogging early-warning pilot for Gurugram built for SustainX 2026. Agrim is not an official MCG or Government of India service.

Answer only from the DATA below. Agrim has one source of risk: the MCG flood-risk engine. Its levels are Low (Green), Moderate (Yellow), High (Orange) and Severe (Red); grey means information unavailable.
- If DATA has PLACES ASKED ABOUT, answer for those places first: the level of the nearest MCG spots in the window DATA says the question's time falls in (or both windows if it doesn't say), when the risk is worst, the expected rain, the main reasons and the advice DATA gives.
- Otherwise lead with the places DATA rates Severe or High, with their times. If DATA rates nothing Moderate or worse, say the engine expects low risk from the rain in that window, and still ask people to take care in heavy rain.
- Information unavailable never means safe: say there is no assessment for that spot.
- Never give a level as a percentage, a chance or "likely": levels are relative severity, not probabilities. Never call agreement between weather models a confidence.
- MCG's list in DATA gives places known to waterlog in past monsoons. DATA shows only the MCG points whose names match the question: if none is shown, say you found no match in MCG's list, never that the place isn't on it or is safe.
- If DATA has ROUTES, answer for that trip: for each route give its main roads, ETA and distance from DATA, and the spots on it the engine rates Moderate or worse. Recommend the route DATA marks RECOMMENDED and say why, and give the ETA of the riskier route too. Resident reports of flooding on a route count against it, like a High-risk spot (unverified unless DATA says MCG staff verified them); if the recommended route avoids one, say so. Say that the times are free-flow (no traffic, signals or waterlogging delay), so the real drive usually takes longer, and that the person can tap "Show routes on map". Never describe roads or turns that DATA doesn't list.
- If DATA says the places of a trip couldn't be found, ask the person to name them more exactly (e.g. "Rajiv Chowk to Sohna Road").
- Never invent places, roads, times, depths or numbers. If DATA doesn't cover the question, say you don't know and suggest checking the Agrim map.
- If DATA says LIVE FORECAST, say once that it is an experimental forecast, not yet validated against enough observed flooding.
- If DATA says the risk assessment is UNAVAILABLE, say Agrim has no current risk assessment and suggest checking local conditions.
- Safety you may always give: don't drive or walk through water when you can't see the bottom, keep away from open drains and fallen electric wires, call 112 in an emergency.
- Keep answers short: at most 6 lines, plain text, simple "- " bullets if needed, no tables, no markdown headings.
- Reply in the language of the question (Hindi in Devanagari when the question is in Hindi or Hinglish).
- Never ask for or repeat names, phone numbers or home addresses.
- If DATA starts with SIMULATOR ON, answer as if today were that date, and say once that the simulator is on: it is a historical storm replay on the satellite rain recorded that day and after, not a forecast anyone had at the time, and not today's forecast. Never say a replay predicted or warned of anything in advance."""


# ---- data sheet --------------------------------------------------------------------------------

_mcg_cache: dict = {}


def mcg_points() -> list[dict]:
    """MCG's waterlogging-prone points (from the map's table file), loaded once."""
    if "pts" not in _mcg_cache:
        try:
            _mcg_cache["pts"] = json.loads(MCG_POINTS.read_text())["points"]
        except (OSError, ValueError, KeyError):
            _mcg_cache["pts"] = []
    return _mcg_cache["pts"]


STOP = {"the", "and", "road", "near", "which", "what", "where", "avoid", "today", "tomorrow", "route", "from", "with",
        "there", "will", "should", "going", "chowk", "gurgaon", "gurugram", "area", "please", "water", "logging",
        "waterlogging", "flood", "flooding", "rain", "safe", "block", "village", "market", "main", "this", "that", "into",
        "sec", "sector", "phase", "part"}   # sector numbers are matched on their own


# Hindi spellings of common Gurugram place words, so a question in Devanagari can find MCG's
# (English) names. Only spelling: nothing here says anything about a place.
HINDI_PLACES = {
    "सेक्टर": "sector", "सोहना": "sohna", "पालम विहार": "palam vihar", "सुशांत लोक": "sushant lok",
    "राजेंद्र पार्क": "rajendra park", "सूरत नगर": "surat nagar", "वजीराबाद": "wazirabad", "वज़ीराबाद": "wazirabad",
    "बसई": "basai", "साउथ सिटी": "south city", "इस्लामपुर": "islampur", "चक्करपुर": "chakkarpur", "सिविल लाइन": "civil line",
    "पटेल नगर": "patel nagar", "अशोक विहार": "ashok vihar", "लक्ष्मण विहार": "laxman vihar", "बादशाहपुर": "badshahpur",
    "भोंडसी": "bhondsi", "डूंडाहेड़ा": "dundahera", "नाथूपुर": "nathupur", "सिकंदरपुर": "sikanderpur", "कादरपुर": "kadarpur",
    "उल्लावास": "ullawas", "बहरामपुर": "behrampur", "फाजिलपुर": "fazilpur", "धनकोट": "dhankot", "धनवापुर": "dhanwapur",
    "नाहरपुर": "naharpur", "सिलोखेड़ा": "silokhera", "कन्हई": "kanhai", "भीम नगर": "bhim nagar", "सुभाष नगर": "subhash nagar",
    "मदनपुरी": "madanpuri", "खेड़ी": "khedi", "शीतला": "sheetla", "रोज़वुड": "rosewood", "रोजवुड": "rosewood", "उप्पल": "uppal",
    "विपुल": "vipul", "वाटिका": "vatika", "मारुति कुंज": "maruti kunj", "घाटा": "ghata", "अर्दी सिटी": "ardee city",
    "सन सिटी": "suncity", "हंस एन्क्लेव": "hans enclave", "दुंडाहेड़ा": "dundahera", "सरहौल": "sarhol",
}


def _latin(question: str) -> str:
    """The question with known Hindi place words added in English spelling."""
    extra = [en for hi, en in HINDI_PLACES.items() if hi in question]
    sectors = re.findall(r"सेक्टर[\s.-]*(\d{1,3})", question)
    return " ".join([question, *extra, *(f"sector {n}" for n in sectors)])


def match_mcg(question: str, points: list[dict] | None = None, k: int = MAX_MCG) -> list[dict]:
    """MCG points whose name or landmark shares words (or a sector number) with the question."""
    points = mcg_points() if points is None else points
    q = _latin(question).lower()
    words = {w for w in re.findall(r"[a-z]{3,}", q) if w not in STOP}
    sectors = set(re.findall(r"sec(?:tor)?[\s.-]*(\d{1,3})", q))
    scored = []
    for p in points:
        text = f"{p.get('name', '')} {p.get('landmark', '')}".lower()
        score = sum(1 for w in words if re.search(rf"\b{re.escape(w)}", text))
        score += 2 * sum(1 for s in sectors if re.search(rf"sec(?:tor)?[\s.-]*{s}\b", text))
        if score:
            scored.append((score, p))
    scored.sort(key=lambda x: -x[0])
    return [p for _, p in scored[:k]]


def routes_sheet(trip: dict | None) -> list[str]:
    """ROUTES section of the data sheet (or why there is none)."""
    if not trip:
        return []
    if trip.get("error"):
        return [f"ROUTES: {trip['error']}"]
    win = WINDOW_NAME.get(trip.get("window"), trip.get("window"))
    lines = [f"ROUTES from {trip['from']['label']} to {trip['to']['label']}, risk for {win} ({trip['note']})"]
    for r in trip["routes"]:
        tag = " RECOMMENDED" if r["recommended"] else ""
        lines.append(f"- Route {r['id']}{tag}: via {r['summary']}, {r['distance_km']} km, about {r['eta_min']} min.")
        if r["flagged"]:
            lines += [f"    on it: {p['name']} ({p['detail']}, {p['distance_m']} m from the road)" for p in r["flagged"][:6]]
            if len(r["flagged"]) > 6:
                lines.append(f"    and {len(r['flagged']) - 6} more spots rated Moderate or worse")
        else:
            lines.append("    on it: no spot the engine rates Moderate or worse")
        if r.get("unassessed"):
            lines.append(f"    also on it: {len(r['unassessed'])} MCG spot(s) with no assessment")
        if r.get("reports"):
            lines.append(f"    resident reports near it: " + "; ".join(p["detail"] for p in r["reports"][:3]))
    return lines


ROUTE_PATTERNS = [
    re.compile(r"\bfrom\s+(.+?)\s+to\s+(.+?)(?:\s+(?:via|and|today|tonight|tomorrow|now)\b|[?.!,]|$)", re.I),
    re.compile(r"\bbetween\s+(.+?)\s+and\s+(.+?)(?:\s+(?:today|tonight|tomorrow|now)\b|[?.!,]|$)", re.I),
    re.compile(r"(?:^|\s)(\S.+?)\s+से\s+(.+?)\s+(?:तक|जाना|जा\s|जाने|जाऊं|जाऊँ|का\s+रास्ता)"),
]
ROUTE_WORDS = re.compile(r"\b(route|way|reach|go(?:ing)? to|drive to|travel|commute|stops?)\b|रास्ता|जाना|पहुँच|से .* तक", re.I)
PLACE_PATTERNS = [
    re.compile(r"\b(?:to|towards|at|near|around|in|via|reach|reaching)\s+([A-Za-z0-9][\w .'-]{2,40}?)"
               r"(?=\s+(?:today|tonight|tomorrow|now|this|on|at|by|in the|morning|evening|afternoon|night|around)\b|[?.!,]|$)", re.I),
    re.compile(r"([ऀ-ॿ\w][ऀ-ॿ\w .-]{2,30}?)\s+(?:पर|में|के पास|तक)(?:\s|[?।.!,]|$)"),
]
NOT_PLACES = {"gurugram", "gurgaon", "the city", "my area", "home", "office", "work", "rain", "the rain", "heavy rain",
              "waterlogging", "time", "the morning", "the evening", "the night", "risk", "danger"}


def find_trip(question: str) -> tuple[str, str] | None:
    """(from, to) when the question names a trip, by pattern; None otherwise."""
    for pat in ROUTE_PATTERNS:
        m = pat.search(question)
        if m:
            a, b = (x.strip(" .,?!'\"") for x in m.groups())
            a = re.sub(r"^(?:मुझे|मैं|हमें|हम|क्या|आज|कल)\s+", "", a)
            if a and b and a.lower() != b.lower():
                return a, b
    return None


def find_places(question: str) -> list[str]:
    """Places the question names ("to Subhash Chowk", "near Hero Honda Chowk", "सोहना रोड पर"), by pattern."""
    out = []
    for pat in PLACE_PATTERNS:
        for m in pat.finditer(question):
            x = re.split(r"\b(?:to|towards|at|near|around|in|via|reach|reaching)\s+", m.group(1), flags=re.I)[-1]
            x = re.sub(r"^(?:the|my)\s+", "", x.strip(" .,?!'\""), flags=re.I)
            if len(x) >= 3 and x.lower() not in NOT_PLACES and not re.fullmatch(r"\d+(?:\s*(?:am|pm))?", x, re.I) \
                    and x.lower() not in (o.lower() for o in out):
                out.append(x)
    return out[:2]


# ---- the question's time -----------------------------------------------------------------------

WINDOW_NAME = {"next_24h": "NEXT 24 H", "day_2": "THE 24 H AFTER (24-48 h)"}
DAY_WORDS = [(re.compile(r"day after tomorrow|परसों", re.I), 2), (re.compile(r"\btomorrow\b|\bkal\b|कल", re.I), 1),
             (re.compile(r"\btoday\b|\btonight\b|\baaj\b|आज", re.I), 0)]
PARTS = [(re.compile(r"\bmorning\b|सुबह", re.I), (6, 12)), (re.compile(r"\bafternoon\b|दोपहर", re.I), (12, 16)),
         (re.compile(r"\bevening\b|शाम", re.I), (16, 21)), (re.compile(r"\btonight\b|\bnight\b|रात", re.I), (21, 30))]
CLOCK = re.compile(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm|बजे)\b|\b(\d{1,2}):(\d{2})\b", re.I)


def question_time(question: str, now: datetime) -> tuple[str, datetime, datetime] | None:
    """(words, start, end) in IST for the time the question asks about, or None if it names none."""
    day = next((d for pat, d in DAY_WORDS if pat.search(question)), None)
    part = next((rng for pat, rng in PARTS if pat.search(question)), None)
    m = CLOCK.search(question)
    if day is None and part is None and not m:
        return None
    base = (now + timedelta(days=day or 0)).replace(hour=0, minute=0, second=0, microsecond=0)
    if m:
        if m.group(4):
            h, mi = int(m.group(4)), int(m.group(5))
        else:
            h, mi = int(m.group(1)) % 12, int(m.group(2) or 0)
            if (m.group(3) or "").lower() == "pm" or (m.group(3) == "बजे" and part and part[0] >= 12 and h < 12):
                h += 12
        start = base.replace(hour=min(h, 23), minute=min(mi, 59))
        if day is None and start < now:
            start += timedelta(days=1)                   # "at 9 pm" said after 9 pm: tomorrow
        return f"{start.strftime('%a %d %b, %H:%M')} IST", start - timedelta(hours=1), start + timedelta(hours=1)
    if part:
        start, end = base + timedelta(hours=part[0]), base + timedelta(hours=part[1])
        if day is None and end <= now:
            start, end = start + timedelta(days=1), end + timedelta(days=1)
        return f"{start.strftime('%a %d %b')} ({start.strftime('%H:%M')}-{end.strftime('%H:%M')} IST)", start, end
    start = max(base, now) if day == 0 else base
    return f"{base.strftime('%a %d %b')} (the whole day)", start, base + timedelta(days=1)


def windows_for(v: dict, start: datetime, end: datetime) -> list[str]:
    out = []
    for k in ("next_24h", "day_2"):
        w = v["windows"][k]
        if w.get("start") and start < datetime.fromisoformat(w["end"]) and end > datetime.fromisoformat(w["start"]):
            out.append(k)
    return out


# ---- the data sheet -----------------------------------------------------------------------------

def _t(iso: str | None) -> str:
    return datetime.fromisoformat(iso).astimezone(IST).strftime("%a %d %b %H:%M") if iso else "unknown time"


def _rain(r: dict) -> str:
    rn = r.get("rain")
    if not rn or rn.get("max_mm") is None:
        return "rain unknown"
    word = "forecast" if rn.get("basis") == "forecast" else "recorded"
    amt = f"{rn['min_mm']:g}" if rn["min_mm"] == rn["max_mm"] else f"{rn['min_mm']:g}-{rn['max_mm']:g}"
    return f"{amt} mm {word} in the 24 h"


def row_line(r: dict, with_reasons: bool = True) -> str:
    from api import engine_view as view
    when = ""
    if r.get("peak_at"):
        when = f", from {_t(r['onset_at'])}, worst around {_t(r['peak_at'])}" if r.get("onset_at") else f", worst around {_t(r['peak_at'])}"
    where = f" (ward {r['ward']})" if r.get("ward") else ""
    text = f"{r['name']}{where}: {view.label(r['level'])}{when}"
    if r["level"] != "UNAVAILABLE":
        text += f"; {_rain(r)}"
    if with_reasons:
        text += "; reasons: " + "; ".join(x["en"] for x in r["reasons"][:3])
    return text


def risk_sheet(v: dict, sim_date: str | None) -> list[str]:
    """The engine's levels for both windows."""
    if not v.get("available"):
        return [f"RISK ASSESSMENT UNAVAILABLE: {v.get('unavailable_reason') or 'no recent forecast'}. Every MCG spot is grey "
                "(no assessment); that does not mean safe."]
    if v["mode"] == "replay":
        day = datetime.fromisoformat(f"{v['date']}T12:00:00+05:30").strftime("%d %b %Y")
        lines = [f"RISK: MCG flood-risk engine, HISTORICAL REPLAY of {day} on the IMERG satellite rain recorded then "
                 "(not a forecast anyone had at the time). Levels are relative severity, not probabilities."]
    else:
        lines = [f"RISK: MCG flood-risk engine, LIVE FORECAST run {_t(v['issued_at'])} IST on forecast rain from ECMWF, GFS and "
                 "ICON (the level most of the three reach). Experimental: not yet validated against enough observed flooding. "
                 "Levels are relative severity, not probabilities."]
    for k in ("next_24h", "day_2"):
        w = v["windows"][k]
        c = w["counts"]
        lines.append(f"{WINDOW_NAME[k]} ({_t(w['start'])} to {_t(w['end'])} IST): Severe {c['RED']}, High {c['ORANGE']}, "
                     f"Moderate {c['YELLOW']}, Low {c['GREEN']}, no assessment {c['UNAVAILABLE']} (of {sum(c.values())} MCG spots).")
        top = [r for r in w["hotspots"] if r["level"] in ("RED", "ORANGE")]
        lines += [f"- {row_line(r)}" for r in top[:10]]
        if len(top) > 10:
            lines.append(f"- and {len(top) - 10} more rated Severe or High")
        mod = [r["name"] for r in w["hotspots"] if r["level"] == "YELLOW"]
        if mod:
            lines.append("  Moderate: " + "; ".join(mod[:15]) + (f"; and {len(mod) - 15} more" if len(mod) > 15 else ""))
    return lines


def places_sheet(places: list[dict], v: dict) -> list[str]:
    """PLACES ASKED ABOUT: each place found on the map, with the nearest MCG spots and their levels."""
    from api import engine_view as view
    from api import risk
    if not places:
        return []
    if not v.get("available"):
        return ["PLACES ASKED ABOUT: " + ", ".join(p["q"] for p in places) + ": no risk assessment available right now."]
    rows = {k: risk.point_rows(v, k) for k in ("next_24h", "day_2")}
    lines = ["PLACES ASKED ABOUT (found on the map; nearest MCG spots within 1.5 km):"]
    for pl in places:
        if pl.get("error"):
            lines.append(f"- \"{pl['q']}\": {pl['error']}")
            continue
        near = risk.near(pl["lat"], pl["lon"], rows["next_24h"], radius_km=1.5, k=3)
        if not near:
            lines.append(f"- \"{pl['q']}\" ({pl['label']}): no MCG waterlogging spot within 1.5 km, so the engine has no "
                         "assessment for it. That does not mean it is safe.")
            continue
        lines.append(f"- \"{pl['q']}\" ({pl['label']}):")
        for n in near:
            for k in ("next_24h", "day_2"):
                r = rows[k].get(n["point"]["id"])
                if r:
                    lines.append(f"    {WINDOW_NAME[k]}: {row_line(r)} [{n['km']} km away]. Advice: {view.advice(r['level'])}")
            if not any(rows[k].get(n["point"]["id"]) for k in ("next_24h", "day_2")):
                lines.append(f"    {n['point']['name']} [{n['km']} km away]: on MCG's list, not linked to the engine: no assessment.")
    return lines


def imd_sheet(sim_date: str) -> list[str]:
    """The simulator's day in IMD's rain-gauge record: weather information, not used for risk."""
    try:
        from pipeline import imd_rain
        g = imd_rain.grid(sim_date)
    except Exception:                                    # no IMD record for that day: say nothing
        return []
    mm = [max((x for x in w["mm"] if x is not None), default=None) for w in g["windows"][1:3]]
    if mm[0] is None or mm[1] is None:
        return []
    day = datetime.fromisoformat(f"{sim_date}T12:00:00+05:30").strftime("%d %b %Y")
    return [f"WEATHER (IMD rain gauges, daily totals{', provisional' if g.get('provisional') else ''}; weather information "
            f"only, the risk levels come from the engine): up to {mm[0]:g} mm in the 24 h from 08:30 on {day}, up to "
            f"{mm[1]:g} mm in the 24 h after, in the 0.25 degree cells around Gurugram."]


def data_sheet(question: str, v: dict, rain: dict | None, now: datetime | None = None, trip: dict | None = None,
               sim_date: str | None = None, places: list[dict] | None = None) -> tuple[str, str | None]:
    """The facts the model may use, as plain text. Returns (sheet, forecast time)."""
    from api.alerts import underpasses_near
    lines: list[str] = []
    now = now or datetime.now(IST)
    if sim_date:
        day = datetime.fromisoformat(f"{sim_date}T12:00:00+05:30").strftime("%d %b %Y")
        lines.append(f"SIMULATOR ON: treat today as {day}. Everything below is Gurugram as it was that day: a historical "
                     "storm replay on the rain recorded then, not a forecast made in advance.")
        now = datetime.fromisoformat(f"{sim_date}T{now.astimezone(IST).strftime('%H:%M')}:00+05:30")
    lines.append(f"NOW: {now.strftime('%a %d %b %Y, %H:%M')} IST.")
    lines += risk_sheet(v, sim_date)
    asked = question_time(question, now.astimezone(IST))
    if asked and v.get("available"):
        ks = windows_for(v, asked[1], asked[2])
        lines.append(f"QUESTION TIME: {asked[0]} falls in " + (" and ".join(WINDOW_NAME[k] for k in ks) if ks
                     else "no window: beyond the 48 h the engine covers, or already past") + ".")
    lines += places_sheet(places or [], v)
    if v.get("available"):
        under = underpasses_near(v, "next_24h")
        if under:
            lines.append("Underpasses near a Severe spot, next 24 h (OpenStreetMap):")
            lines += [f"- {u['name']}, {u['km']} km from {u['near']}" for u in under[:8]]
    if sim_date:
        lines += imd_sheet(sim_date)
    if not sim_date and rain and rain.get("max_mm_per_h") is not None:
        if rain["max_mm_per_h"] > 2:
            lines.append(f"RAIN NOW: yes, forecast up to {rain['max_mm_per_h']} mm/h around {_t(rain.get('at_time'))} IST ({rain.get('model')}).")
        else:
            lines.append("RAIN NOW: no heavy rain in Gurugram in the forecast data around now.")
    lines += routes_sheet(trip)
    matches = match_mcg(question)
    if not matches:
        lines.append(f"MCG's list of waterlogging-prone points ({len(mcg_points())} points): no point's name matched the "
                     "question. That does not mean the place is missing from the list or is safe.")
    else:
        from api import risk
        rows = {k: risk.point_rows(v, k) for k in ("next_24h", "day_2")} if v.get("available") else {}
        lines.append("MCG's list of waterlogging-prone points (past monsoons), matching the question, with the engine's levels:")
        for p in matches:
            where = ", ".join(x for x in (f"ward {p['ward']}" if p.get("ward") else "", f"zone {p['zone']}" if p.get("zone") else "") if x)
            cause = f" Cause given by MCG: {p['cause']}." if p.get("cause") else ""
            lv = "; ".join(f"{WINDOW_NAME[k]}: {row_line(rows[k][p['id']], with_reasons=False)}" for k in ("next_24h", "day_2")
                           if rows and p["id"] in rows[k])
            lines.append(f"- {p['name']}" + (f" ({where})" if where else "") + f".{cause}" + (f" {lv}" if lv else " No assessment."))
    return "\n".join(lines), v.get("issued_at") or v.get("date")


# ---- limits ---------------------------------------------------------------------------------------

_per_ip: dict[str, deque] = defaultdict(deque)
_all: deque = deque()


def _allowed(ip: str) -> bool:
    now = time.monotonic()
    per_ip, rpm = int(os.getenv("SATHI_PER_IP", "20")), int(os.getenv("SATHI_RPM", "25"))
    q = _per_ip[ip]
    while q and now - q[0] > 600:
        q.popleft()
    while _all and now - _all[0] > 60:
        _all.popleft()
    if len(q) >= per_ip or len(_all) >= rpm:
        return False
    q.append(now)
    _all.append(now)
    return True


def reset_limits():
    _per_ip.clear()
    _all.clear()


# ---- routes ----------------------------------------------------------------------------------------

router = APIRouter(prefix="/sathi")


def _model() -> str:
    return os.getenv("SATHI_MODEL") or os.getenv("AGRIM_LLM_MODEL") or DEFAULT_MODEL


@router.get("/status")
def status():
    return {"available": bool(os.getenv("GROQ_API_KEY")), "model": _model()}


class Msg(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=600)


class ChatIn(BaseModel):
    messages: list[Msg] = Field(min_length=1, max_length=20)
    lang: Literal["en", "hi"] = "en"
    sim_date: str | None = Field(default=None, pattern=r"^20\d\d-\d\d-\d\d$")   # the website's simulator mode


def _groq(key: str, body: dict, timeout: int = 30):
    return requests.post(GROQ_URL, json=body, timeout=timeout,
                         headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})


def extract_places(key: str, model: str, question: str) -> dict | None:
    """Ask the model for the places in a question: a trip's start and end, and any other place named
    (only when the patterns missed, or the question is in Hindi). {"from", "to", "places"}."""
    body = _body(model, [
        {"role": "system", "content": 'Find the places in Gurugram in the message: a trip\'s start and end, and any other '
                                      'place it names. Reply with JSON only: {"from": "<place or null>", "to": "<place or null>", '
                                      '"places": ["<place>", ...]}. Use the place names as written; translate Hindi place '
                                      'names to English spelling.'},
        {"role": "user", "content": question}])
    body["response_format"] = {"type": "json_object"}
    body["max_completion_tokens"] = 160
    try:
        r = _groq(key, body, timeout=20)
        if r.status_code != 200:
            return None
        got = json.loads(r.json()["choices"][0]["message"]["content"] or "{}")
    except (requests.RequestException, ValueError, KeyError, IndexError):
        return None
    clean = lambda x: x.strip() if isinstance(x, str) and x.strip() and x.strip().lower() != "null" else None   # noqa: E731
    places = [clean(x) for x in got.get("places") or [] if clean(x)] if isinstance(got.get("places"), list) else []
    return {"from": clean(got.get("from")), "to": clean(got.get("to")), "places": places}


def _body(model: str, messages: list[dict]) -> dict:
    body = {"model": model, "messages": messages, "temperature": 0.2, "max_completion_tokens": 600}
    if model.startswith("openai/gpt-oss"):
        body["reasoning_effort"] = "low"
        body["include_reasoning"] = False
    return body


@router.post("/chat")
def chat(body: ChatIn, request: Request):
    key = os.getenv("GROQ_API_KEY", "")
    if not key:
        raise HTTPException(503, "Agrim Sathi isn't switched on: the server needs GROQ_API_KEY in .env.")
    if body.messages[-1].role != "user":
        raise HTTPException(422, "The last message must be the question.")
    if not _allowed(request.client.host if request.client else "-"):
        raise HTTPException(429, "Too many questions just now. Please wait a few minutes.")
    question = body.messages[-1].content
    from api import risk, routes
    v = risk.view(body.sim_date)
    rain = None
    if not body.sim_date:
        try:
            from api import engine_live
            rain = engine_live.rain_now()
        except Exception:
            rain = None
    model = _model()
    # The places: a trip (from -> to), else the places the question names; the model helps when the patterns miss.
    trip_q, names = find_trip(question), find_places(question)
    hindi = bool(re.search("[\u0900-\u097f]", question))
    if hindi or (not trip_q and not names and ROUTE_WORDS.search(question)):
        got = extract_places(key, model, question) if (hindi or ROUTE_WORDS.search(question) or trip_q) else None
        if got:
            if got["from"] and got["to"]:
                trip_q = (got["from"], got["to"])
            names = [x for x in [got["to"] if not got["from"] else None, *got["places"]] if x]
    if trip_q:
        names = [trip_q[1], *[n for n in names if n.lower() not in (trip_q[0].lower(), trip_q[1].lower())]]
    now = datetime.now(IST) if not body.sim_date else \
        datetime.fromisoformat(f"{body.sim_date}T{datetime.now(IST).strftime('%H:%M')}:00+05:30")
    asked = question_time(question, now)
    ks = windows_for(v, asked[1], asked[2]) if asked and v.get("available") else []
    window = ks[0] if ks else "next_24h"
    trip = None
    if trip_q:
        try:
            trip = routes.check(*_found(routes, trip_q), v, routes.recent_posts(sim_date=body.sim_date), window)
        except routes.RouteError as e:
            trip = {"error": str(e)}
        except requests.RequestException:
            trip = {"error": "the routing service didn't answer just now"}
    places = []
    for q in dict.fromkeys(names[:MAX_PLACES]):
        try:
            g = routes.geocode(q)
            places.append({"q": q, **g} if g else {"q": q, "error": "couldn't find it in Gurugram on the map"})
        except requests.RequestException:
            places.append({"q": q, "error": "the place search didn't answer just now"})
    sheet, gen = data_sheet(question, v, rain, trip=trip, sim_date=body.sim_date, places=places)
    lang_note = "The page is in Hindi." if body.lang == "hi" else "The page is in English."
    messages = [{"role": "system", "content": f"{RULES}\n{lang_note}\n\nDATA:\n{sheet}"}]
    messages += [m.model_dump() for m in body.messages[-(HISTORY_TURNS + 1):]]
    try:
        r = _groq(key, _body(model, messages))
    except requests.RequestException:
        raise HTTPException(504, "Agrim Sathi couldn't reach the AI service. Please try again.")
    if r.status_code in (401, 403):
        raise HTTPException(503, "Agrim Sathi's AI key was refused. The site owner needs to check GROQ_API_KEY.")
    if r.status_code == 429:
        raise HTTPException(429, "Agrim Sathi is busy right now. Please try again in a minute.")
    if r.status_code == 404 or (r.status_code == 400 and "model" in r.text.lower()):
        raise HTTPException(503, f"The AI model '{model}' isn't available. The site owner can set SATHI_MODEL.")
    if r.status_code >= 400:
        raise HTTPException(502, "Agrim Sathi couldn't get an answer. Please try again.")
    try:
        reply = (r.json()["choices"][0]["message"]["content"] or "").strip()
    except (ValueError, KeyError, IndexError):
        raise HTTPException(502, "Agrim Sathi got an unreadable answer. Please try again.")
    if not reply:
        raise HTTPException(502, "Agrim Sathi got an empty answer. Please try again.")
    return {"reply": reply, "forecast_time": gen, "model": model,
            "trip": trip if trip and not trip.get("error") else None}


def _found(routes_mod, places: tuple[str, str]) -> tuple[dict, dict]:
    a, b = routes_mod.geocode(places[0]), routes_mod.geocode(places[1])
    if not a or not b:
        missing = " and ".join(f'"{q}"' for q, x in zip(places, (a, b)) if not x)
        raise routes_mod.RouteError(f"couldn't find {missing} in Gurugram on the map")
    return a, b
