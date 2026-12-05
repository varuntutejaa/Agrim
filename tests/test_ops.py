"""MCG desk checks.

Orders need no database. The override/feedback/checklist tests run against
the Neon database in DATABASE_URL, inside a throwaway schema that is dropped
afterwards, so the real tables are never touched. They are skipped if
DATABASE_URL is not set.
"""
import pytest

from model.orders import build_orders
from model.simulate import run_storm

KNOWN = {"H002", "H003"}


def test_orders_dry_day_says_no_action():
    o = build_orders(run_storm(0, 0, 0), exercise=True)
    assert o["items"] == [] and "No pump moves needed" in o["text"]


def test_orders_storm_lists_red_first_with_deadlines():
    o = build_orders(run_storm(120, 30, 40), exercise=True)
    assert o["text"].startswith("[EXERCISE]")
    assert o["items"] and all(i["t12"] < i["t3"] < i["onset"] < i["t24"] for i in o["items"])
    assert all(len(s["text"]) <= 160 for s in o["sms"])


def test_orders_filter_by_zone():
    o = build_orders(run_storm(120, 30, 40), zone="Nowhere", exercise=True)
    assert o["items"] == []


def test_override_applies_and_revokes(ops_db):
    ops = ops_db
    result = run_storm(0, 0, 0)          # all green
    o = ops.create_override("Asha", "H002", "red", "Drain blocked, seen on site", 24, True, "green", "exercise", KNOWN)
    applied = ops.apply_overrides(run_storm(0, 0, 0), is_exercise=True)
    h = next(x for x in applied["hotspots"] if x["id"] == "H002")
    assert h["windows"]["next_24h"]["level"] == "red" and h["windows"]["next_24h"]["model_level"] == "green"
    assert applied["meta"]["counts"]["next_24h"]["red"] == result["meta"]["counts"]["next_24h"]["red"] + 1
    # Exercise overrides never touch live results.
    live = ops.apply_overrides(run_storm(0, 0, 0), is_exercise=False)
    assert next(x for x in live["hotspots"] if x["id"] == "H002")["windows"]["next_24h"]["level"] == "green"
    ops.revoke_override(o["id"], "Asha")
    again = ops.apply_overrides(run_storm(0, 0, 0), is_exercise=True)
    assert next(x for x in again["hotspots"] if x["id"] == "H002")["windows"]["next_24h"]["level"] == "green"


def test_override_needs_name_and_reason(ops_db):
    with pytest.raises(ops_db.OpsError):
        ops_db.create_override("A", "H002", "red", "short", 24, True, None, None, KNOWN)


def test_feedback_and_checklist(ops_db):
    f = ops_db.create_feedback("Asha", "H003", "2025-07-31", True, "knee", 3, "Pump arrived late", KNOWN)
    assert f["flooded"] is True and f["depth"] == "knee"
    with pytest.raises(ops_db.OpsError):
        ops_db.create_feedback("Asha", "H003", "2999-01-01", False, None, None, None, KNOWN)
    ops_db.set_check("exercise", "Unassigned", "H003", "pump_moved", True, "Asha")
    ops_db.set_check("exercise", "Unassigned", "H003", "pump_moved", False, "Ravi")   # upsert, not duplicate
    ticks = ops_db.checklist("exercise")
    assert len(ticks) == 1 and ticks[0]["done"] is False and ticks[0]["officer"] == "Ravi"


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


def test_red_to_green_needs_a_second_officer(ops_db):
    ops = ops_db
    o = ops.create_override("Asha", "H002", "green", "Drain cleared and checked on site", 24, True, "red", "exercise",
                            KNOWN, requested_by="resident or RWA")
    assert o["needs_approval"] is True and o["requested_by"] == "resident or RWA"
    assert "H002" not in ops.active_overrides(True)            # not applied until signed off
    with pytest.raises(ops.OpsError):
        ops.approve_override(o["id"], " asha ")                # the same officer can't sign it off
    ops.approve_override(o["id"], "Ravi")
    assert ops.active_overrides(True)["H002"]["approved_by"] == "Ravi"
    amber = ops.create_override("Asha", "H003", "amber", "Pump already on site, checked", 24, True, "red", "exercise", KNOWN)
    assert amber["needs_approval"] is False                    # only Red to Green needs a second officer
    with pytest.raises(ops.OpsError):
        ops.create_override("Asha", "H003", "green", "Some long enough reason", 24, True, "amber", "exercise", KNOWN,
                            requested_by="the mayor")          # unknown requester
