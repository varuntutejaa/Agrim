"""Agrim Sathi: a chat helper for the public ("which roads should I avoid?").

POST /sathi/chat   {messages: [{role, content}], lang}  ->  {reply, forecast_time, model}
GET  /sathi/status ->  {available, model}

The answer is written by a language model on Groq (GROQ_API_KEY from .env; the key
never leaves the server). The model is told to answer only from a data sheet built
here for each question:
  - Agrim's latest forecast: Red and Amber places for the next 24 h and day 2, with
    times and tips (model/alerts.py), and every scored hotspot's level;
  - mapped underpasses near a Red place (OpenStreetMap);
  - whether it is raining in Gurugram now (api/field.py rain trigger);
  - MCG's monsoon list of waterlogging-prone points whose names match the question
    (known problem spots, not today's forecast).
Agrim doesn't plan routes; the model says so and lists flagged places on the way.

Privacy: questions go to Groq to write the answer. Nothing typed is stored or logged
here, and the page asks people not to type names or phone numbers.
Limits: SATHI_PER_IP questions per address per 10 minutes, SATHI_RPM in all per minute.
"""
import json
import os
import re
import time
from collections import defaultdict, deque
from datetime import datetime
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
STALE_H = 12

LEVEL = {"red": "Red (High)", "amber": "Amber (Medium)", "green": "Green (Low)"}

RULES = """You are Agrim Sathi, the help assistant of Agrim, a waterlogging early-warning pilot for Gurugram built for SustainX 2026. Agrim is not an official MCG or Government of India service.

Answer only from the DATA below.
- Places and roads to avoid: name only places that DATA lists as Red or Amber, or underpasses DATA lists near a Red place, with the time DATA gives. If nothing is Red or Amber, say Agrim's forecast expects no waterlogging, and still ask people to take care in heavy rain.
- MCG's list in DATA gives places known to waterlog in past monsoons; it is not today's forecast. Use it to say whether a place is a known problem spot. DATA shows only the MCG points whose names match the question: if none is shown, say you found no match in MCG's list, never that the place isn't on it or is safe.
- If DATA has ROUTES, answer for that trip: for each route give its main roads, ETA and distance from DATA, and the flagged places on it (Agrim Red/Amber, MCG known points, resident reports). Recommend the route DATA marks RECOMMENDED and say why (fewer flagged places), and give the ETA of the riskier route too. Say that the times use typical road speeds, not live traffic, and include no waterlogging delay, and that the person can tap "Show routes on map". Never describe roads or turns that DATA doesn't list.
- If DATA says the places of a trip couldn't be found, ask the person to name them more exactly (e.g. "Rajiv Chowk to Sohna Road").
- Never invent places, roads, times, depths or numbers. If DATA doesn't cover the question, say you don't know and suggest checking the Agrim map.
- If DATA says the forecast is OLD, start the answer by saying when it was made (e.g. "Agrim's latest forecast is from 5 Dec, 14:19").
- Safety you may always give: don't drive or walk through water when you can't see the bottom, keep away from open drains and fallen electric wires, call 112 in an emergency.
- Keep answers short: at most 6 lines, plain text, simple "- " bullets if needed, no tables, no markdown headings.
- Reply in the language of the question (Hindi in Devanagari when the question is in Hindi or Hinglish).
- Never ask for or repeat names, phone numbers or home addresses.
- If DATA starts with SIMULATOR ON, answer as if today were that date, and say once that the simulator is on: it replays the rain that was recorded that day and after, so it is not a forecast anyone had at the time, and not today's forecast. Never say a replay predicted or warned of anything in advance.
- MCG RISK ENGINE lines are a second, independent model for MCG's listed spots. Use them alongside Agrim's forecast, name which model says what, and never present their levels as a percentage or probability. On live forecasts it is unvalidated: say so if you use it."""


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


def _fmt_time(iso: str | None) -> str:
    if not iso:
        return "unknown time"
    try:
        return datetime.fromisoformat(iso).astimezone(IST).strftime("%d %b %Y, %H:%M IST")
    except ValueError:
        return iso


def routes_sheet(trip: dict | None) -> list[str]:
    """ROUTES section of the data sheet (or why there is none)."""
    if not trip:
        return []
    if trip.get("error"):
        return [f"ROUTES: {trip['error']}"]
    lines = [f"ROUTES from {trip['from']['label']} to {trip['to']['label']} ({trip['note']})"]
    for r in trip["routes"]:
        tag = " RECOMMENDED" if r["recommended"] else ""
        lines.append(f"- Route {r['id']}{tag}: via {r['summary']}, {r['distance_km']} km, about {r['eta_min']} min.")
        if r["flagged"]:
            lines += [f"    on it: {p['name']} ({p['detail']}, {p['distance_m']} m from the road)" for p in r["flagged"][:6]]
            if len(r["flagged"]) > 6:
                lines.append(f"    and {len(r['flagged']) - 6} more flagged places")
        else:
            lines.append("    on it: no flagged place")
    return lines


ROUTE_PATTERNS = [
    re.compile(r"\bfrom\s+(.+?)\s+to\s+(.+?)(?:\s+(?:via|and|today|tonight|tomorrow|now)\b|[?.!,]|$)", re.I),
    re.compile(r"\bbetween\s+(.+?)\s+and\s+(.+?)(?:\s+(?:today|tonight|tomorrow|now)\b|[?.!,]|$)", re.I),
    re.compile(r"(?:^|\s)(\S.+?)\s+से\s+(.+?)\s+(?:तक|जाना|जा\s|जाने|जाऊं|जाऊँ|का\s+रास्ता)"),
]
ROUTE_WORDS = re.compile(r"\b(route|way|reach|go(?:ing)? to|drive to|travel|commute|stops?)\b|रास्ता|जाना|पहुँच|से .* तक", re.I)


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


def data_sheet(question: str, result: dict | None, rain: dict | None, now: datetime | None = None,
               trip: dict | None = None, sim_date: str | None = None) -> tuple[str, str | None]:
    """The facts the model may use, as plain text. Returns (sheet, forecast time)."""
    from model.alerts import citizen_items, underpasses_near_red
    lines: list[str] = []
    gen = None
    if sim_date:
        day = datetime.fromisoformat(f"{sim_date}T12:00:00+05:30").strftime("%d %b %Y")
        lines.append(f"SIMULATOR ON: treat today as {day}. Everything below is Gurugram as it was that day: the rain IMD's "
                     f"rain gauges recorded, run through Agrim's rules (a replay, not a forecast made in advance).")
    if not result:
        lines.append("FORECAST: not available right now.")
    else:
        gen = result.get("meta", {}).get("generated_at")
        if sim_date:
            lines.append(f"FORECAST: Agrim's rules on IMD rain-gauge totals for the 24 h from 08:30 on {day} (next 24 h) "
                         f"and the 24 h after (day 2).")
        else:
            now = now or datetime.now(IST)
            age_h = (now - datetime.fromisoformat(gen)).total_seconds() / 3600 if gen else None
            old = f" This forecast is OLD ({age_h:.0f} hours)." if age_h is not None and age_h > STALE_H else ""
            lines.append(f"FORECAST: Agrim pilot, made {_fmt_time(gen)}.{old}")
        for window, label in (("next_24h", "Next 24 hours"), ("day_2", "Day 2 (24 to 48 hours)")):
            items = citizen_items(result, window)
            if items:
                lines.append(f"{label}, places likely to waterlog:")
                lines += [f"- {LEVEL[i['level']]}: {i['name']}, {i['when_en']}. Tip: {i['tip_en']}" for i in items]
            else:
                lines.append(f"{label}: no place is Red or Amber.")
        levels = [f"{h['name']} {h['windows']['next_24h']['level']}/{h['windows']['day_2']['level']}"
                  for h in result.get("hotspots", []) if h.get("scored")]
        if levels:
            lines.append("All Agrim hotspots (next 24 h / day 2): " + "; ".join(levels) + ".")
        try:
            from api import data
            coords = {f["properties"]["id"]: f["geometry"]["coordinates"] for f in data.hotspots_geojson()["features"]}
            under = underpasses_near_red(result, "next_24h", coords)
        except Exception:                              # optional layer; the sheet works without it
            under = []
        if under:
            lines.append("Underpasses near a Red place (OpenStreetMap):")
            lines += [f"- {u['name']}, {u['km']} km from {u['near']}" for u in under[:8]]
    if sim_date and result:
        hs = [h for h in result.get("hotspots", []) if h.get("scored")]
        if hs:
            mm = {k: max(h["windows"][k]["rain"]["rain_24h"] for h in hs) for k in ("next_24h", "day_2")}
            lines.append(f"RAIN (IMD rain gauges, daily totals; hourly figures not available): up to {mm['next_24h']} mm "
                         f"in the 24 h from 08:30 on {day}, up to {mm['day_2']} mm in the 24 h after.")
        lines += engine_sheet(sim_date)
    if not sim_date:
        lines += live_engine_sheet()
    if not sim_date and rain:
        if rain.get("rain_active"):
            lines.append(f"RAIN NOW: yes, up to {rain.get('max_mm_per_h')} mm/h around {_fmt_time(rain.get('at_time'))}.")
        else:
            lines.append("RAIN NOW: no heavy rain in Gurugram in the model data around now.")
    lines += routes_sheet(trip)
    matches = match_mcg(question)
    if not matches:
        lines.append(f"MCG's list of waterlogging-prone points ({len(mcg_points())} points): no point's name matched the "
                     "question. That does not mean the place is missing from the list or is safe.")
    if matches:
        lines.append("MCG's list of waterlogging-prone points (past monsoons; not today's forecast), matching the question:")
        for p in matches:
            where = ", ".join(x for x in (f"ward {p['ward']}" if p.get("ward") else "", f"zone {p['zone']}" if p.get("zone") else "") if x)
            cause = f" Cause given by MCG: {p['cause']}." if p.get("cause") else ""
            lines.append(f"- {p['name']}" + (f" ({where})" if where else "") + f".{cause}")
    return "\n".join(lines), gen


def engine_sheet(sim_date: str) -> list[str]:
    """Simulator only: the MCG flood-risk engine's warnings for MCG's listed hotspots (api/engine.py)."""
    try:
        from api import engine
        e = engine.at(sim_date)
    except Exception:
        return []
    out = ["MCG RISK ENGINE, REPLAY (a second, independent model on the IMERG satellite rain recorded then, x each MCG "
           "hotspot's vulnerability; relative severity GREEN < YELLOW < ORANGE < RED, not a probability):"]
    for key, label in (("next_24h", "next 24 h"), ("day_2", "day 2")):
        w = e["windows"][key]
        c = w["counts"]
        worst = [h for h in w["hotspots"] if h["level"] in ("RED", "ORANGE")][:8]
        out.append(f"- {label}: RED {c['RED']}, ORANGE {c['ORANGE']}, YELLOW {c['YELLOW']}, GREEN {c['GREEN']} of "
                   f"{sum(c.values())} scored hotspots" + (": " + "; ".join(f"{h['name']} {h['level']}" for h in worst) if worst else "."))
    return out


def live_engine_sheet() -> list[str]:
    """Live: the engine on forecast rain, only if it has already run this hour (never waits for a fetch)."""
    try:
        from api import engine_live
        hit = engine_live._cache.get("live")
    except Exception:
        return []
    if not hit:
        return []
    e = hit["body"]
    out = [f"MCG RISK ENGINE, FORECAST (a second, independent model on forecast rain from ECMWF, GFS and ICON, run "
           f"{_fmt_time(e['issued_at'])}; unvalidated on forecasts; relative severity, not a probability):"]
    for key, label in (("next_24h", "next 24 h"), ("day_2", "day 2")):
        c = e["windows"][key]["counts"]
        worst = [h for h in e["windows"][key]["hotspots"] if h["level"] in ("RED", "ORANGE")][:8]
        out.append(f"- {label}: RED {c['RED']}, ORANGE {c['ORANGE']}, YELLOW {c['YELLOW']}, GREEN {c['GREEN']}"
                   + (": " + "; ".join(f"{h['name']} {h['level']}" for h in worst) if worst else "."))
    return out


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


def extract_trip(key: str, model: str, question: str) -> tuple[str, str] | None:
    """Ask the model for the two places of a trip question (only when the pattern missed)."""
    body = _body(model, [
        {"role": "system", "content": 'Find the start and end places of a trip in Gurugram in the message. Reply with JSON only: '
                                      '{"from": "<place or null>", "to": "<place or null>"}. Use the place names as written; '
                                      'translate Hindi place names to English spelling.'},
        {"role": "user", "content": question}])
    body["response_format"] = {"type": "json_object"}
    body["max_completion_tokens"] = 120
    try:
        r = _groq(key, body, timeout=20)
        if r.status_code != 200:
            return None
        got = json.loads(r.json()["choices"][0]["message"]["content"] or "{}")
    except (requests.RequestException, ValueError, KeyError, IndexError):
        return None
    a, b = got.get("from"), got.get("to")
    return (a.strip(), b.strip()) if isinstance(a, str) and isinstance(b, str) and a.strip() and b.strip() else None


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
    from api import field, routes
    result = routes.forecast_for(body.sim_date)
    rain = None
    if not body.sim_date:
        try:
            rain = field.rain_status()
        except Exception:
            rain = None
    model = _model()
    trip = None
    if re.search("[\u0900-\u097f]", question):         # Hindi: the model gives English place names for the search
        places = (extract_trip(key, model, question) or find_trip(question)) if (find_trip(question) or ROUTE_WORDS.search(question)) else None
    else:
        places = find_trip(question) or (extract_trip(key, model, question) if ROUTE_WORDS.search(question) else None)
    if places:
        try:
            trip = routes.check(*_found(routes, places), result, routes.recent_posts(sim_date=body.sim_date))
        except routes.RouteError as e:
            trip = {"error": str(e)}
        except requests.RequestException:
            trip = {"error": "the routing service didn't answer just now"}
    sheet, gen = data_sheet(question, result, rain, trip=trip, sim_date=body.sim_date)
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
