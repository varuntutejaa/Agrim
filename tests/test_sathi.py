"""Agrim Sathi chat (api/sathi.py). The forecast, rain and Groq replies here are
SYNTHETIC test stand-ins; no network call is made and no real key is used."""
from datetime import datetime

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from api import sathi

TEST_KEY = "test-key-not-real"


def win(level, rain=0.0):
    return {"level": level, "rain": {"rain_24h": rain, "peak1h": rain, "wet_window": None}, "drivers": [], "action": ""}


RESULT = {
    "meta": {"generated_at": "2026-07-31T08:00:00+05:30"},
    "hotspots": [
        {"id": "H005", "name": "Sohna Road", "scored": True, "windows": {"next_24h": win("red", 60), "day_2": win("amber", 20)}},
        {"id": "H002", "name": "Hero Honda Chowk", "scored": True, "windows": {"next_24h": win("green"), "day_2": win("green")}},
    ],
}
MCG = [
    {"name": "Sector 15 part II along citizen park", "landmark": "", "ward": "13", "zone": "3", "cause": "Low laying area"},
    {"name": "Rosewood City C Block", "landmark": "", "ward": "15", "zone": "1", "cause": "Low Lying area"},
    {"name": "Sector 57", "landmark": "Near Tigra Village", "ward": "14", "zone": "1", "cause": "Low Lying area"},
]


class FakeResponse:
    def __init__(self, status=200, content="Avoid Sohna Road tonight."):
        self.status_code, self._content, self.text = status, content, "error"

    def json(self):
        return {"choices": [{"message": {"content": self._content}}]}


@pytest.fixture
def env(monkeypatch):
    from api import field, scheduler
    monkeypatch.setenv("GROQ_API_KEY", TEST_KEY)
    monkeypatch.setattr(scheduler, "ensure_forecast", lambda: RESULT)
    monkeypatch.setattr(field, "rain_status", lambda: {"rain_active": True, "max_mm_per_h": 12.0, "at_time": "2026-07-31T07:00:00+05:30"})
    monkeypatch.setattr(sathi, "mcg_points", lambda: MCG)
    sathi.reset_limits()
    sent = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        sent.update(url=url, body=json, headers=headers)
        return sent.get("response", FakeResponse())
    monkeypatch.setattr(sathi.requests, "post", fake_post)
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


def test_answer_is_grounded_in_the_forecast_and_the_mcg_list(env):
    out = ask("Is Sector 15 safe? Which roads to avoid?")
    assert out["reply"] == "Avoid Sohna Road tonight." and out["forecast_time"] == RESULT["meta"]["generated_at"]
    system = env["body"]["messages"][0]["content"]
    assert "Red (High): Sohna Road" in system and "Amber (Medium): Sohna Road" in system
    assert "Sector 15 part II along citizen park" in system and "Rosewood" not in system   # only matching MCG points
    assert "RAIN NOW: yes" in system
    assert "Never invent places" in system and "If DATA has ROUTES" in system
    assert env["headers"]["Authorization"] == f"Bearer {TEST_KEY}"
    assert TEST_KEY not in str(out)                                                        # the key never comes back


def test_old_forecast_is_flagged():
    sheet, _ = sathi.data_sheet("roads", RESULT, None, now=datetime.fromisoformat("2026-08-01T20:00:00+05:30"))
    assert "OLD (36 hours)" in sheet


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
    trip = {"from": {"label": "Rajiv Chowk"}, "to": {"label": "Sohna Road"}, "note": "OSRM; not live traffic",
            "routes": [{"id": 1, "recommended": True, "summary": "Sohna Road", "distance_km": 5.1, "eta_min": 11,
                        "flagged": [], "geometry": [[77.03, 28.44], [77.04, 28.42]]}]}
    monkeypatch.setattr(routes, "geocode", lambda q: {"name": q, "label": q, "lat": 28.44, "lon": 77.03})
    monkeypatch.setattr(routes, "check", lambda a, b, f, p: trip)
    monkeypatch.setattr(routes, "recent_posts", lambda hours=24, sim_date=None: [])
    out = ask("Any complications from Rajiv Chowk to Sohna Road?")
    assert out["trip"] is trip
    assert "Route 1 RECOMMENDED: via Sohna Road, 5.1 km, about 11 min." in env["body"]["messages"][0]["content"]


def test_simulator_mode_answers_as_of_that_day(env, monkeypatch):
    from api import routes
    seen = {}
    monkeypatch.setattr(routes, "forecast_for", lambda d: seen.setdefault("date", d) and RESULT)
    out = sathi.chat(sathi.ChatIn(messages=[{"role": "user", "content": "Which roads to avoid?"}], sim_date="2026-08-23"), req())
    assert seen["date"] == "2026-08-23" and out["reply"]
    system = env["body"]["messages"][0]["content"]
    assert system.split("DATA:\n", 1)[1].startswith("SIMULATOR ON: treat today as 23 Aug 2026")
    data = system.split("DATA:\n", 1)[1]
    assert "RAIN (IMD rain gauges" in data and "RAIN NOW" not in data and "OLD" not in data
    assert "up to 60 mm in the 24 h from 08:30 on 23 Aug 2026, up to 20 mm in the 24 h after" in data
    assert "Red (High): Sohna Road" in data                                   # the day's places to avoid are there
    with pytest.raises(Exception):
        sathi.ChatIn(messages=[{"role": "user", "content": "x"}], sim_date="23-08-2026")
