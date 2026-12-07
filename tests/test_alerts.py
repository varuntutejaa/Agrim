"""Citizen alerts from the MCG risk engine: plain-language timing, exercise labels, safe sending, logging."""
from datetime import datetime

from api import alerts, engine, notify, risk

IST = alerts.IST


def test_when_phrase_from_the_engines_onset_and_peak():
    now = datetime(2026, 7, 31, 9, 0, tzinfo=IST)
    row = {"onset_at": "2026-07-31T13:00:00+05:30", "peak_at": "2026-07-31T19:00:00+05:30"}
    en, hi = alerts.when_phrase(row, now)
    assert en == "from 1 pm today, worst around 7 pm today" and hi.startswith("आज")
    en, _ = alerts.when_phrase({"onset_at": None, "peak_at": "2026-08-01T06:00:00+05:30"}, now)
    assert en == "around 6 am tomorrow"
    en_x, _ = alerts.when_phrase(row, now, exercise=True)
    assert en_x == "from 1 pm Fri 31 Jul, worst around 7 pm Fri 31 Jul"        # a drill gives dates, not "today"


def test_only_high_and_severe_spots_become_citizen_items():
    v = engine.at("2026-08-23")
    items = alerts.citizen_items(v, "day_2", exercise=True)
    assert len(items) == v["windows"]["day_2"]["counts"]["ORANGE"] + v["windows"]["day_2"]["counts"]["RED"]
    assert {i["level"] for i in items} <= {"RED", "ORANGE"}
    one = items[0]
    assert one["label_en"] == "High risk" and one["advice_en"].startswith("High risk of waterlogging")
    assert one["lat"] and one["lon"]                                            # placed on the MCG point
    assert alerts.citizen_items(v, "next_24h") == []                            # a dry window: no alerts


def test_exercise_alerts_are_marked_and_never_claim_to_be_mcg():
    item = {"hotspot_id": "17", "name": "Sector 23 near Ansal Plaza", "level": "RED", "label_en": "Severe risk",
            "label_hi": "गंभीर जोखिम", "when_en": "around 7 pm Sat 24 Aug", "when_hi": "24/8 शाम 7 बजे के आसपास"}
    a = alerts.alert_for(item, exercise=True)
    assert a["sms_en"].startswith("EXERCISE: Agrim pilot: Severe risk of waterlogging at Sector 23 near Ansal Plaza")
    assert a["sms_hi"].startswith("अभ्यास") and "<Response>" in a["ivr"]
    assert "MCG" not in a["sms_en"] and "probab" not in a["sms_en"].lower() and "%" not in a["sms_en"]
    live = alerts.alert_for(item)
    assert live["sms_en"].startswith("Agrim pilot:")


def test_no_alerts_without_an_assessment():
    grey = risk._empty(None, "No forecast newer than 14 h could be loaded")
    assert alerts.citizen_items(grey) == [] and alerts.underpasses_near(grey) == []


def test_twilio_refuses_without_test_numbers(monkeypatch):
    monkeypatch.setenv("ALERT_CHANNEL", "twilio")
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "ACtest")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "x")
    monkeypatch.setenv("TWILIO_FROM", "+10000000000")
    monkeypatch.setenv("ALERT_TEST_NUMBERS", "")
    assert notify.send("hello")[0]["status"] == "refused"


def test_console_is_default_and_masks(monkeypatch):
    monkeypatch.delenv("ALERT_CHANNEL", raising=False)
    assert notify.send("hello")[0]["status"] == "logged"
    assert notify.mask("+91 98765 43210") == "•••• 3210"


def test_alert_log(ops_db):
    ops_db.log_alerts("Asha", True, [{"hotspot_id": "17", "level": "RED", "channel": "console", "to": "server log",
                                      "status": "logged", "detail": None, "sms_en": "x", "sms_hi": "y"}])
    got = ops_db.alert_log()[0]
    assert got["officer"] == "Asha" and got["level"] == "RED" and got["is_exercise"] is True


def test_all_clear_template_hindi_then_english():
    c = alerts.all_clear_for("Hero Honda Chowk")
    assert "Hero Honda Chowk" in c["sms_hi"] and "Hero Honda Chowk" in c["sms_en"]
    assert c["sms_en"].startswith("Agrim pilot: All clear") and "MCG" not in c["sms_en"]   # never claims to be MCG
    ex = alerts.all_clear_for("Hero Honda Chowk", exercise=True)
    assert ex["sms_en"].startswith("EXERCISE:") and ex["sms_hi"].startswith("अभ्यास:")


def test_underpasses_listed_only_near_severe_spots():
    v = engine.at("2026-08-23")
    assert alerts.underpasses_near(v, "day_2") == []                             # no Severe spot that day
    rows = v["windows"]["day_2"]["hotspots"]
    severe = {**v, "windows": {"day_2": {"hotspots": [{**r, "level": "RED"} for r in rows if r["level"] != "UNAVAILABLE"]}}}
    near = alerts.underpasses_near(severe, "day_2")
    assert near and all(u["km"] <= 1.5 and u["source"] == "OpenStreetMap" for u in near)
    assert len({u["name"] for u in near}) == len(near)                          # each underpass once
