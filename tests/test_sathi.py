"""Agrim Sathi chat (api/sathi.py). The engine results, rain and Groq replies here are
SYNTHETIC test stand-ins; no network call is made and no real key is used."""
from datetime import datetime

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from api import sathi

TEST_KEY = "test-key-not-real"


def row(mcg_id, name, level, peak=None, onset=None, rain=None):
    return {"hotspot_id": int(mcg_id[-3:]), "name": name, "mcg_ids": [mcg_id], "ward": 13, "zone": 3, "level": level,
            "onset_at": onset, "peak_at": peak,
            "rain": None if rain is None else {"min_mm": rain[0], "max_mm": rain[1], "peak_1h_mm": 20.0, "peak_hour": peak,
                                               "basis": "forecast", "source": "test"},
            "reasons": [{"code": "long_rain", "en": "A lot of rain over the day", "hi": "दिन भर में भारी बारिश"}],
            "details": {"risk": 40.0, "V": 70.0, "flags": []}}


def counts(rows):
    return {k: sum(1 for r in rows if r["level"] == k) for k in ("GREEN", "YELLOW", "ORANGE", "RED", "UNAVAILABLE")}


def window(start, end, rows):
    return {"start": start, "end": end, "counts": counts(rows), "rain_max_mm": 60.0, "hotspots": rows}


# A SYNTHETIC engine result in the shape of api/engine_view.py (live forecast).
N24 = [row("MCG-001", "Sector 15 part II along citizen park", "RED", "2026-07-31T19:00:00+05:30", "2026-07-31T16:00:00+05:30", (40, 60)),
       row("MCG-002", "Rosewood City C Block", "GREEN", rain=(5, 8)), row("MCG-003", "Sector 57", "UNAVAILABLE")]
D2 = [row("MCG-001", "Sector 15 part II along citizen park", "ORANGE", "2026-08-01T14:00:00+05:30", "2026-08-01T12:00:00+05:30", (20, 30)),
      row("MCG-002", "Rosewood City C Block", "GREEN", rain=(2, 3)), row("MCG-003", "Sector 57", "UNAVAILABLE")]
VIEW = {"mode": "forecast", "date": "2026-07-31", "issued_at": "2026-07-31T08:00:00+05:30", "available": True, "stale": False,
        "windows": {"next_24h": window("2026-07-31T09:00:00+05:30", "2026-08-01T09:00:00+05:30", N24),
                    "day_2": window("2026-08-01T09:00:00+05:30", "2026-08-02T09:00:00+05:30", D2)}}
GREY = {**VIEW, "available": False, "stale": True, "unavailable_reason": "No forecast newer than 14 h could be loaded."}
MCG = [
    {"id": "MCG-001", "name": "Sector 15 part II along citizen park", "landmark": "", "ward": "13", "zone": "3", "cause": "Low laying area"},
    {"id": "MCG-002", "name": "Rosewood City C Block", "landmark": "", "ward": "15", "zone": "1", "cause": "Low Lying area"},
    {"id": "MCG-003", "name": "Sector 57", "landmark": "Near Tigra Village", "ward": "14", "zone": "1", "cause": "Low Lying area"},
]


class FakeResponse:
    def __init__(self, status=200, content="Avoid Sohna Road tonight."):
        self.status_code, self._content, self.text = status, content, "error"

    def json(self):
        return {"choices": [{"message": {"content": self._content}}]}


@pytest.fixture
def env(monkeypatch):
    from api import engine_live, risk, routes
    monkeypatch.setenv("GROQ_API_KEY", TEST_KEY)
    seen = {}
    monkeypatch.setattr(risk, "view", lambda sim_date=None: seen.setdefault("views", []).append(sim_date) or VIEW)
    monkeypatch.setattr(engine_live, "rain_now", lambda *a, **k: {"max_mm_per_h": 12.0, "at_time": "2026-07-31T07:00:00+05:30",
                                                                  "model": "ECMWF IFS"})
    monkeypatch.setattr(routes, "geocode", lambda q: {"name": q, "label": f"{q}, Gurugram", "lat": 28.4886, "lon": 77.1020})
    monkeypatch.setattr(sathi, "mcg_points", lambda: MCG)
    sathi.reset_limits()
    sent = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        sent.update(url=url, body=json, headers=headers)
        return sent.get("response", FakeResponse())
    monkeypatch.setattr(sathi.requests, "post", fake_post)
    sent["seen"] = seen
    return sent


def req(ip="10.0.0.9"):
    return Request({"type": "http", "client": (ip, 1), "headers": []})


def ask(text, history=(), lang="en"):
    msgs = [*history, {"role": "user", "content": text}]
    return sathi.chat(sathi.ChatIn(messages=msgs, lang=lang), req())


def test_needs_a_key(env, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY")
    with pytest.raises(HTTPException) as e:
        ask("Which roads should I avoid?")
    assert e.value.status_code == 503
    assert sathi.status()["available"] is False


def test_answer_is_grounded_in_the_engine_and_the_mcg_list(env):
    out = ask("Is Sector 15 safe? Which roads to avoid?")
    assert out["reply"] == "Avoid Sohna Road tonight." and out["forecast_time"] == VIEW["issued_at"]
    system = env["body"]["messages"][0]["content"]
    assert "LIVE FORECAST" in system and "Experimental" in system and "not probabilities" in system
    assert "Severe 1, High 0, Moderate 0, Low 1, no assessment 1" in system
    assert "Sector 15 part II along citizen park (ward 13): Severe risk, from Fri 31 Jul 16:00, worst around Fri 31 Jul 19:00" in system
    assert "Sector 15 part II along citizen park (ward 13, zone 3). Cause given by MCG: Low laying area." in system
    assert "- Rosewood City C Block (ward 15" not in system                # the MCG list section: only matching points
    assert "RAIN NOW: yes" in system
    assert "Never invent places" in system and "If DATA has ROUTES" in system
    assert env["headers"]["Authorization"] == f"Bearer {TEST_KEY}"
    assert TEST_KEY not in str(out)                                                        # the key never comes back


def test_no_assessment_is_never_called_safe():
    sheet, _ = sathi.data_sheet("roads", GREY, None, now=datetime.fromisoformat("2026-08-01T20:00:00+05:30"))
    assert "RISK ASSESSMENT UNAVAILABLE" in sheet and "does not mean safe" in sheet
    assert "Low risk" not in sheet


def test_a_place_and_a_time_get_the_engine_for_that_place_and_window():
    """"Subhash Chowk tomorrow": the place is found on the map, then the nearest MCG spots and their levels
    for the windows that cover tomorrow."""
    place = {"q": "Subhash Chowk", "name": "Subhash Chowk", "label": "Subhash Chowk, Gurugram", "lat": 28.4890, "lon": 77.1025}
    sheet, _ = sathi.data_sheet("Will Subhash Chowk be waterlogged tomorrow?", VIEW, None,
                                now=datetime.fromisoformat("2026-07-31T10:00:00+05:30"), places=[place])
    assert "QUESTION TIME: Sat 01 Aug (the whole day) falls in NEXT 24 H and THE 24 H AFTER (24-48 h)." in sheet
    assert '- "Subhash Chowk" (Subhash Chowk, Gurugram):' in sheet
    assert "NEXT 24 H: Sector 15 part II along citizen park (ward 13): Severe risk" in sheet
    assert "THE 24 H AFTER (24-48 h): Sector 15 part II along citizen park (ward 13): High risk" in sheet
    assert "km away]. Advice: High risk of waterlogging around the peak time" in sheet


def test_mcg_matching_uses_words_and_sector_numbers():
    names = [p["name"] for p in sathi.match_mcg("waterlogging near sec-57 or tigra?", MCG)]
    assert names == ["Sector 57"]
    assert sathi.match_mcg("which road should I avoid today", MCG) == []                 # no place named


def test_only_recent_history_is_sent(env):
    history = []
    for i in range(10):
        history += [{"role": "user", "content": f"q{i}"}, {"role": "assistant", "content": f"a{i}"}]
    ask("last question", history[-19:])
    sent = env["body"]["messages"]
    assert sent[-1]["content"] == "last question" and len(sent) == 1 + sathi.HISTORY_TURNS + 1


def test_input_limits_and_rate_limit(env, monkeypatch):
    with pytest.raises(Exception):
        sathi.ChatIn(messages=[{"role": "user", "content": "x" * 601}])
    with pytest.raises(HTTPException) as e:
        sathi.chat(sathi.ChatIn(messages=[{"role": "assistant", "content": "hi"}]), req())
    assert e.value.status_code == 422
    monkeypatch.setenv("SATHI_PER_IP", "2")
    ask("one"); ask("two")
    with pytest.raises(HTTPException) as e:
        ask("three")
    assert e.value.status_code == 429


def test_service_errors_become_plain_messages(env):
    for status, code in [(401, 503), (429, 429), (500, 502)]:
        sathi.reset_limits()
        env["response"] = FakeResponse(status)
        with pytest.raises(HTTPException) as e:
            ask("roads?")
        assert e.value.status_code == code and TEST_KEY not in e.value.detail
    sathi.reset_limits()
    env["response"] = FakeResponse(200, "   ")
    with pytest.raises(HTTPException):
        ask("roads?")


def test_gpt_oss_models_hide_their_reasoning():
    assert sathi._body("openai/gpt-oss-120b", [])["include_reasoning"] is False
    assert "reasoning_effort" not in sathi._body("llama-3.3-70b-versatile", [])


def test_hindi_questions_find_mcg_points_and_no_match_is_said_plainly(env):
    names = [p["name"] for p in sathi.match_mcg("क्या सेक्टर 15 में पानी भरता है?", MCG)]
    assert names == ["Sector 15 part II along citizen park"]
    ask("मुझे सोहना रोड से जाना है")                        # no MCG point is named after Sohna Road here
    system = env["body"]["messages"][0]["content"]
    assert "no point's name matched" in system and "does not mean the place is missing" in system
    assert "never that the place isn't on it or is safe" in system


def test_trip_question_brings_routes_for_the_map(env, monkeypatch):
    from api import routes
    trip = {"from": {"label": "Rajiv Chowk"}, "to": {"label": "Sohna Road"}, "note": "OSRM; not live traffic", "window": "next_24h",
            "routes": [{"id": 1, "recommended": True, "summary": "Sohna Road", "distance_km": 5.1, "eta_min": 11,
                        "flagged": [], "geometry": [[77.03, 28.44], [77.04, 28.42]]}]}
    got = {}
    monkeypatch.setattr(routes, "check", lambda a, b, v, posts, window="next_24h": got.update(v=v, window=window) or trip)
    monkeypatch.setattr(routes, "recent_posts", lambda hours=24, sim_date=None: [])
    out = ask("Any complications from Rajiv Chowk to Sohna Road?")
    assert out["trip"] is trip and got["v"] is VIEW and got["window"] == "next_24h"
    assert "Route 1 RECOMMENDED: via Sohna Road, 5.1 km, about 11 min." in env["body"]["messages"][0]["content"]


def test_simulator_mode_answers_as_of_that_day(env, monkeypatch):
    from api import risk
    replay = {**VIEW, "mode": "replay", "date": "2026-08-23", "issued_at": None}
    seen = []
    monkeypatch.setattr(risk, "view", lambda sim_date=None: seen.append(sim_date) or replay)
    out = sathi.chat(sathi.ChatIn(messages=[{"role": "user", "content": "Which roads to avoid?"}], sim_date="2026-08-23"), req())
    assert seen == ["2026-08-23"] and out["reply"] and out["forecast_time"] == "2026-08-23"
    data = env["body"]["messages"][0]["content"].split("DATA:\n", 1)[1]
    assert data.startswith("SIMULATOR ON: treat today as 23 Aug 2026")
    assert "HISTORICAL REPLAY of 23 Aug 2026" in data and "not a forecast anyone had at the time" in data
    assert "WEATHER (IMD rain gauges" in data and "weather information only" in data
    assert "RAIN NOW" not in data and "LIVE FORECAST" not in data
    with pytest.raises(Exception):
        sathi.ChatIn(messages=[{"role": "user", "content": "x"}], sim_date="23-08-2026")
