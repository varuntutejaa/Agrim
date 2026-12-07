"""MCG desk checks: orders from the MCG risk engine, and the checklist.

Orders need no database. The checklist tests run against the Neon database in DATABASE_URL, inside a
throwaway schema that is dropped afterwards, so the real tables are never touched. They are skipped if
DATABASE_URL is not set.
"""
from datetime import datetime

import pytest

from api import engine, risk
from api.orders import build_orders


def replay():
    return engine.at("2026-08-23")


def test_orders_on_a_dry_window_say_no_action_and_name_the_unassessed():
    o = build_orders(replay(), window="next_24h", exercise=True)
    assert o["items"] == [] and o["sms"] == [] and o["available"] is True
    assert o["text"].startswith("[EXERCISE: simulator replay] AGRIM ORDERS (MCG flood-risk engine)")
    assert "No rain-driven action needed. All 131 assessed spots here are low risk." in o["text"]
    assert "24 listed spots here can't be assessed" in o["text"]


def test_orders_follow_the_engines_levels_and_actions():
    v = replay()
    o = build_orders(v, window="day_2", exercise=True)
    counts = v["windows"]["day_2"]["counts"]
    assert o["counts"] == counts
    assert sum(1 for i in o["items"] if i["level"] == "ORANGE") == counts["ORANGE"] == 59
    assert sum(1 for i in o["items"] if i["level"] == "YELLOW") == counts["YELLOW"] == 55
    assert all(i["action"] == v["actions"][i["level"]] for i in o["items"])        # the engine's own MCG action
    assert all(i["t12"] < i["t3"] < i["onset"] < i["t24"] for i in o["items"])
    assert all(len(s["text"]) <= 160 and s["text"].startswith("EXERCISE AGRIM") for s in o["sms"])
    text = o["text"]
    assert text.index("HIGH (Orange), 59 spots") < text.index("MODERATE (Yellow), 55 spots")
    assert "GREEN" not in {i["level"] for i in o["items"]}


def test_orders_filter_by_zone():
    v = replay()
    o = build_orders(v, zone="Nowhere", window="day_2", exercise=True)
    assert o["items"] == [] and "No spots in this zone." in o["text"]
    z = o["zones"][0]
    one = build_orders(v, zone=z, window="day_2", exercise=True)
    assert one["items"] and all(i["zone"] == z for i in one["items"])


def test_orders_without_an_assessment_are_not_an_all_clear():
    grey = risk._empty(None, "No forecast newer than 14 h could be loaded")
    o = build_orders(grey, window="next_24h")
    assert o["available"] is False and o["items"] == []
    assert "NO RISK ASSESSMENT right now" in o["text"] and "not an all-clear" in o["text"]
    assert "low risk" not in o["text"].lower()


def test_checklist_ticks_upsert(ops_db):
    ops_db.set_check("exercise", "3", "17", "pump_moved", True, "Asha")
    ops_db.set_check("exercise", "3", "17", "pump_moved", False, "Ravi")      # upsert, not duplicate
    ticks = ops_db.checklist("exercise")
    assert len(ticks) == 1 and ticks[0]["done"] is False and ticks[0]["officer"] == "Ravi"
    with pytest.raises(ops_db.OpsError):
        ops_db.set_check("exercise", "3", "17", "made_up_item", True, "Asha")
    key = f"live:{datetime.now().date().isoformat()}"
    ops_db.set_check(key, "3", "", "list_issued", True, "Asha")
    assert ops_db.checklist(key)[0]["item"] == "list_issued"
    ops_db.reset_exercise()
    assert ops_db.checklist("exercise") == [] and ops_db.checklist(key)                # drills reset, live kept


def test_live_writes_need_an_officer_drills_need_a_dashboard_role(monkeypatch):
    """Live desk writes need 'ops:write'; drills need only 'dashboard:view'; the officer
    recorded is the signed-in username. (SYNTHETIC test accounts.)"""
    from fastapi import HTTPException
    from api import auth, main
    monkeypatch.setattr(main.db, "configured", lambda: True)
    viewer = auth.public_user({"username": "t-viewer", "role": "viewer", "zone": None})
    officer = auth.public_user({"username": "t-officer", "role": "officer", "zone": "III"})
    crew = auth.public_user({"username": "t-crew", "role": "crew", "zone": "III"})
    assert main._desk_guard(viewer, live=False) == "t-viewer"
    assert main._desk_guard(officer, live=True) == "t-officer"
    for who, live, code in [(None, False, 401), (viewer, True, 403), (crew, False, 403)]:
        with pytest.raises(HTTPException) as e:
            main._desk_guard(who, live=live)
        assert e.value.status_code == code
