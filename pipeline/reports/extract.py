"""Extract waterlogging events from an article: Groq LLM, or a rule-based fallback.

LLM: Groq's OpenAI-compatible chat API, model from AGRIM_LLM_MODEL (default
openai/gpt-oss-120b: production on Groq and supports strict JSON schemas; the
older llama-3.3-70b-versatile was shut down for free/developer keys on
16 Aug 2026). Temperature 0, strict JSON schema, validated with pydantic; one
retry on invalid output, then "extract_failed", never a guess.

Every event must carry a quote that is found verbatim in the article text
(after normalising whitespace and quote marks). Events whose quote isn't
found are dropped: that is how a hallucinated place, date or depth is caught.

Cost control: only the title, date and paragraphs that mention Gurugram or a
gazetteer place are sent; responses are cached by (url, model, prompt
version), so a re-run costs nothing; requests and tokens per minute are
throttled (AGRIM_LLM_RPM, AGRIM_LLM_TPM) with backoff on HTTP 429.

Without GROQ_API_KEY: keywords + gazetteer + date rules (extractor="rules"),
which score lower in score.py.
"""
import hashlib
import json
import os
import re
import time
import unicodedata
from datetime import date, timedelta
from typing import Literal

import requests
from pydantic import BaseModel, Field, ValidationError

from pipeline.config import CACHE_DIR
from pipeline.reports import gazetteer

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = "openai/gpt-oss-120b"
PROMPT_VERSION = "v1"
LLM_CACHE = CACHE_DIR / "reports" / "llm"
MAX_QUOTE = 300
MAX_CHARS = 8000

CITY = re.compile(r"gurugram|gurgaon|गुरुग्राम|गुड़गांव|गुडगांव|गुड़गाँव", re.I)


# ---- schema ---------------------------------------------------------------------
class Event(BaseModel):
    place_text: str = Field(min_length=1)
    event_date: str
    date_basis: Literal["explicit", "relative_to_publish", "publish_date"]
    flooded: Literal["yes", "no"]
    depth_class: Literal["none", "ankle", "knee", "waist", "vehicles_stuck", "unknown"]
    duration_hours: float | None
    firsthand: bool
    is_at_place: bool
    quote: str = Field(min_length=1)


class Extraction(BaseModel):
    events: list[Event]


JSON_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["events"],
    "properties": {"events": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["place_text", "event_date", "date_basis", "flooded", "depth_class", "duration_hours",
                     "firsthand", "is_at_place", "quote"],
        "properties": {
            "place_text": {"type": "string"}, "event_date": {"type": "string"},
            "date_basis": {"type": "string", "enum": ["explicit", "relative_to_publish", "publish_date"]},
            "flooded": {"type": "string", "enum": ["yes", "no"]},
            "depth_class": {"type": "string", "enum": ["none", "ankle", "knee", "waist", "vehicles_stuck", "unknown"]},
            "duration_hours": {"type": ["number", "null"]}, "firsthand": {"type": "boolean"},
            "is_at_place": {"type": "boolean"}, "quote": {"type": "string"},
        }}}},
}

SYSTEM = """You extract waterlogging events in Gurugram (Gurgaon), Haryana, India, from one news article or post. Reply with JSON only.

Rules:
1. Only events in Gurugram/Gurgaon. Ignore Delhi, Noida, Faridabad and anywhere else.
2. One event per place per date. place_text is the place name as written in the text (road, chowk, underpass, sector, colony).
3. quote: copy, character for character, a sentence or phrase from the text (at most 300 characters) that states what happened at that place. Never paraphrase, translate, shorten words or fix spelling. If you cannot quote it exactly, leave the event out.
4. flooded = "yes" if the text says water collected at the place (waterlogged, submerged, inundated, knee-deep water, an underpass shut because of water). flooded = "no" if the text explicitly says there was no waterlogging at the place, or that water was cleared within minutes with no disruption; include these dry cases.
5. is_at_place = true only if the text says the water was AT this place. "Traffic jams at X due to waterlogging" is NOT is_at_place unless water at X itself is stated. An underpass "shut due to water" or "closed due to waterlogging" counts as true.
6. event_date (YYYY-MM-DD) is the day the water was there. A date written in the text: date_basis "explicit". A weekday, "yesterday", "Sunday night" and so on: resolve it to the most recent such day on or before the publish date, date_basis "relative_to_publish". No day stated: the publish date, date_basis "publish_date".
7. depth_class: "none" when flooded is "no"; otherwise "ankle", "knee", "waist", "vehicles_stuck" or "unknown", only from what the text says about this place.
8. duration_hours: a number only if the text states how long the water stayed; otherwise null.
9. firsthand: true if the text reports direct observation at the place (reporter on site, photo or video of the place, residents describing wading); otherwise false.
10. If nothing qualifies, return {"events": []}."""


# ---- text helpers -------------------------------------------------------------------
def norm_text(s: str) -> str:
    s = unicodedata.normalize("NFC", s or "")
    s = s.translate(str.maketrans({"‘": "'", "’": "'", "‚": "'", "“": '"', "”": '"', "„": '"',
                                   "–": "-", "—": "-", " ": " "}))
    return re.sub(r"\s+", " ", s).strip()


def quote_found(quote: str, source: str) -> bool:
    q = norm_text(quote)
    return bool(q) and q in norm_text(source)


def relevant_paragraphs(title: str, text: str) -> str:
    """Only paragraphs that mention the city or a gazetteer place (saves tokens)."""
    aliases = [a for a in gazetteer._index() if len(a) >= 5]
    keep = []
    for para in re.split(r"\n+", text or ""):
        n = gazetteer.normalise(para)
        if CITY.search(para) or any(a in n for a in aliases):
            keep.append(para.strip())
    body = "\n".join(keep)
    return body[:MAX_CHARS]


def check_event(ev: Event, source: str, published: date) -> tuple[Event | None, str]:
    """Keep the event only if its quote is verbatim in the source and its date is sane."""
    if not quote_found(ev.quote, source):
        return None, "quote_not_found"
    try:
        d = date.fromisoformat(ev.event_date)
    except ValueError:
        return None, "bad_date"
    if d > published + timedelta(days=1):
        return None, "date_after_publish"
    if ev.date_basis == "relative_to_publish" and d < published - timedelta(days=10):
        return None, "relative_date_too_far"
    if len(ev.quote) > MAX_QUOTE:
        ev = ev.model_copy(update={"quote": ev.quote[:MAX_QUOTE].rstrip() + "…"})
    return ev, "ok"


# ---- relative dates (used by the rules, and to test the LLM) --------------------------------
WEEKDAYS = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6,
            "सोमवार": 0, "मंगलवार": 1, "बुधवार": 2, "गुरुवार": 3, "शुक्रवार": 4, "शनिवार": 5, "रविवार": 6}
MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], 1)}
MONTHS.update({m[:3]: i for m, i in list(MONTHS.items())})


def resolve_date(sentence: str, published: date) -> tuple[date, str]:
    s = sentence.lower()
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(" + "|".join(MONTHS) + r")\b", s) or \
        re.search(r"\b(" + "|".join(MONTHS) + r")\s+(\d{1,2})\b", s)
    if m:
        a, b = m.groups()
        day, mon = (int(a), MONTHS[b]) if a.isdigit() else (int(b), MONTHS[a])
        try:
            d = date(published.year, mon, day)
            if d > published + timedelta(days=1):
                d = date(published.year - 1, mon, day)
            return d, "explicit"
        except ValueError:
            pass
    if re.search(r"\byesterday\b|कल रात|बीती रात", s):
        return published - timedelta(days=1), "relative_to_publish"
    for name, wd in WEEKDAYS.items():
        if re.search(rf"(?<!\w){name}(?!\w)", s):
            back = (published.weekday() - wd) % 7
            return published - timedelta(days=back), "relative_to_publish"
    return published, "publish_date"


# ---- rule-based fallback ----------------------------------------------------------------
WATER = re.compile(r"waterlog|water-log|submerged|inundat|knee[- ]deep|waist[- ]deep|ankle[- ]deep|flooded|"
                   r"water accumulat|accumulated water|जलभराव|पानी भर|डूब", re.I)
NEGATIVE = re.compile(r"\bno waterlogging\b|\bnot waterlogged\b|\bwithout waterlogging\b|cleared within|"
                      r"जलभराव नहीं", re.I)
JAM_ONLY = re.compile(r"(jam|traffic|snarl)[^.]{0,80}\b(due to|because of|owing to)\b[^.]{0,30}waterlog", re.I)
AT_PLACE = re.compile(r"waterlogged|submerged|inundat|knee[- ]deep|waist[- ]deep|ankle[- ]deep|"
                      r"(shut|closed)[^.]{0,40}(water|waterlog)|water (had )?(accumulated|collected)|जलभराव|पानी भर", re.I)
FIRSTHAND = re.compile(r"\bwaded\b|\bwading\b|residents (said|told)|video (shows|of)|photo|our (correspondent|reporter)|"
                       r"commuters (were )?stranded", re.I)


def depth_of(s: str) -> str:
    s = s.lower()
    if re.search(r"waist[- ]deep|कमर", s):
        return "waist"
    if re.search(r"knee[- ]deep|घुटने", s):
        return "knee"
    if re.search(r"ankle[- ]deep|टखने", s):
        return "ankle"
    if re.search(r"(vehicles|cars|buses)[^.]{0,30}(stuck|stranded|submerged)", s):
        return "vehicles_stuck"
    return "unknown"


def extract_rules(title: str, text: str, published: date) -> list[dict]:
    body = (title or "") + "\n" + (text or "")
    sentences = [x.strip() for x in re.split(r"(?<=[.!?।])\s+|\n+", body) if x.strip()]
    events = []
    for sent in sentences:
        if not (WATER.search(sent) or NEGATIVE.search(sent)):
            continue
        n = gazetteer.normalise(sent)
        places = []
        for alias, r in gazetteer._index().items():
            if len(alias) >= 5 and re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", n):
                places.append(r["alias"])
        for place in places:
            neg = bool(NEGATIVE.search(sent))
            d, basis = resolve_date(sent, published)
            events.append({"place_text": place, "event_date": d.isoformat(), "date_basis": basis,
                           "flooded": "no" if neg else "yes", "depth_class": "none" if neg else depth_of(sent),
                           "duration_hours": None, "firsthand": bool(FIRSTHAND.search(sent)),
                           "is_at_place": bool(AT_PLACE.search(sent)) and not (JAM_ONLY.search(sent) and not
                                                                               re.search(r"waterlogged|submerged|knee", sent, re.I)),
                           "quote": sent[:MAX_QUOTE]})
    return events


# ---- Groq -----------------------------------------------------------------------------------
class Groq:
    """A throttled, cached Groq client. Counts tokens used in this run."""

    def __init__(self, model: str | None = None, post=None):
        self.key = os.getenv("GROQ_API_KEY", "")
        self.model = model or os.getenv("AGRIM_LLM_MODEL", DEFAULT_MODEL)
        self.rpm = int(os.getenv("AGRIM_LLM_RPM", "25"))
        self.tpm = int(os.getenv("AGRIM_LLM_TPM", "8000"))
        self.reasoning = os.getenv("AGRIM_LLM_REASONING", "low")
        self.calls: list[tuple[float, int]] = []
        self.tokens = {"prompt": 0, "completion": 0, "total": 0, "requests": 0, "cache_hits": 0}
        self._post = post or requests.post
        self.schema_mode = "json_schema"

    @property
    def available(self) -> bool:
        return bool(self.key)

    def _throttle(self, est_tokens: int):
        while True:
            now = time.monotonic()
            self.calls = [(t, n) for t, n in self.calls if now - t < 60]
            if len(self.calls) < self.rpm and sum(n for _, n in self.calls) + est_tokens <= self.tpm:
                break
            time.sleep(max(1.0, 60 - (now - self.calls[0][0]) if self.calls else 1.0))
        self.calls.append((time.monotonic(), est_tokens))

    def _body(self, messages):
        body = {"model": self.model, "messages": messages, "temperature": 0, "max_completion_tokens": 2048}
        if self.schema_mode == "json_schema":
            body["response_format"] = {"type": "json_schema",
                                       "json_schema": {"name": "flood_events", "strict": True, "schema": JSON_SCHEMA}}
        else:
            body["response_format"] = {"type": "json_object"}
        if self.model.startswith("openai/gpt-oss"):
            body["reasoning_effort"] = self.reasoning
            body["include_reasoning"] = False
        return body

    def chat(self, messages) -> str:
        est = sum(len(m["content"]) for m in messages) // 3 + 800
        for attempt in range(6):
            self._throttle(est)
            r = self._post(GROQ_URL, json=self._body(messages), timeout=120,
                           headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"})
            if r.status_code == 429:
                wait = float(r.headers.get("retry-after", 2 ** attempt * 2))
                time.sleep(min(wait, 90))
                continue
            if r.status_code == 400 and self.schema_mode == "json_schema" and "response_format" in r.text:
                self.schema_mode = "json_object"          # this model has no strict schemas: plain JSON mode
                continue
            if r.status_code >= 500:
                time.sleep(2 ** attempt)
                continue
            r.raise_for_status()
            data = r.json()
            u = data.get("usage", {})
            self.tokens["prompt"] += u.get("prompt_tokens", 0)
            self.tokens["completion"] += u.get("completion_tokens", 0)
            self.tokens["total"] += u.get("total_tokens", 0)
            self.tokens["requests"] += 1
            return data["choices"][0]["message"]["content"] or ""
        raise RuntimeError("Groq: gave up after retries")


def _cache_path(url: str, model: str) -> "os.PathLike":
    return LLM_CACHE / (hashlib.sha1(f"{url}|{model}|{PROMPT_VERSION}".encode()).hexdigest() + ".json")


def extract(item: dict, article: dict, client: Groq | None) -> dict:
    """{'extractor', 'model', 'status', 'events': [...], 'dropped': [...]} for one article."""
    published = date.fromisoformat((item.get("published_at") or article.get("date") or "1970-01-01")[:10])
    title = item.get("title") or article.get("title") or ""
    text = article.get("text") or item.get("text_or_snippet") or ""
    source = f"{title}\n{text}"
    if client is None or not client.available:
        raw = extract_rules(title, text, published)
        out = {"extractor": "rules", "model": None, "status": "ok", "events": [], "dropped": []}
    else:
        cp = _cache_path(item["url"], client.model)
        if cp.exists():
            client.tokens["cache_hits"] += 1
            return json.loads(cp.read_text())
        body = relevant_paragraphs(title, text)
        user = f"Publish date: {published.isoformat()}\nOutlet: {item.get('outlet', '')}\nTitle: {title}\n\nText:\n{body}"
        messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]
        raw, status = None, "extract_failed"
        for _ in range(2):                                   # one retry on invalid output
            try:
                parsed = Extraction.model_validate_json(client.chat(messages))
                raw, status = [e.model_dump() for e in parsed.events], "ok"
                break
            except (ValidationError, ValueError):
                continue
        out = {"extractor": "llm", "model": client.model, "prompt_version": PROMPT_VERSION, "status": status,
               "events": [], "dropped": []}
        if raw is None:
            LLM_CACHE.mkdir(parents=True, exist_ok=True)
            cp.write_text(json.dumps(out))
            return out
    for e in raw:
        try:
            ev = Event.model_validate(e)
        except ValidationError:
            out["dropped"].append({"reason": "invalid", "event": e})
            continue
        kept, why = check_event(ev, source, published)
        if kept is None:
            out["dropped"].append({"reason": why, "place_text": ev.place_text, "quote": ev.quote[:120]})
        else:
            out["events"].append(kept.model_dump())
    if out["extractor"] == "llm":
        LLM_CACHE.mkdir(parents=True, exist_ok=True)
        _cache_path(item["url"], client.model).write_text(json.dumps(out, ensure_ascii=False))
    return out
