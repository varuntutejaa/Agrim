"""The MCG flood-risk engine served by the API (api/engine.py, flood_ml_engine/)."""
import json

import pytest
from fastapi import HTTPException

from api import engine, routes, sathi

POINTS = json.loads(engine.MCG_POINTS.read_text())["points"]


def test_every_map_point_is_joined_to_one_engine_hotspot():
    links = engine.mcg_links()
    joined = [i for ids in links.values() for i in ids]
    assert sorted(joined) == sorted(p["id"] for p in POINTS)          # all of them, none twice
    assert links[48] == ["MCG-048a", "MCG-048b", "MCG-048c"]          # one listed entry, three map points
    assert links[154] == ["MCG-117b"] and links[117] == ["MCG-117a"]  # detached lines kept apart
    assert links[141] == ["MCG-141"] and links[125] == ["MCG-125"]    # MCG's duplicate entries stay separate


def test_simulator_windows_are_the_sites_08_30_windows():
    a = engine.at("2026-08-23")
    nxt, d2 = a["windows"]["next_24h"], a["windows"]["day_2"]
    assert (nxt["start"], nxt["end"]) == ("2026-08-23T08:30:00+05:30", "2026-08-24T08:30:00+05:30")
    assert d2["start"] == "2026-08-24T08:30:00+05:30"
    for w in (nxt, d2):
        assert sum(w["counts"].values()) == len(w["hotspots"]) == 131
        assert all(w["start"] <= h["peak_at"] < w["end"] for h in w["hotspots"])
        assert w["provisional"] is True                                # 2026 IMERG is the early run
    # The 24-25 Aug storm (IMD gauges: 80.8 mm in Gurugram) shows on day 2, not before it.
    assert nxt["counts"]["GREEN"] == 131
    assert d2["counts"]["ORANGE"] + d2["counts"]["RED"] > 0
    assert len(a["not_assessable"]) == 24 and set(a["actions"]) == {"GREEN", "YELLOW", "ORANGE", "RED"}
    assert "not a probability" in a["disclaimer"]


def test_static_vulnerability_for_every_listed_hotspot():
    h = engine.hotspots()
    assert len(h["hotspots"]) == 155 and h["scored"] == 131
    one = next(x for x in h["hotspots"] if x["hotspot_id"] == 1)
    assert one["mcg_ids"] == ["MCG-001"] and 0 <= one["V"] <= 100 and one["tier"] in ("Q1", "Q2", "Q3", "Q4")


def test_outside_the_stored_record_is_a_422():
    with pytest.raises(HTTPException) as e:
        engine.engine_at("2026-12-01")
    assert e.value.status_code == 422
    with pytest.raises(HTTPException) as e:
        engine.engine_at("not-a-date")
    assert e.value.status_code == 422


def test_route_checks_weigh_mcg_points_by_the_engine_in_simulator_mode(monkeypatch):
    fake = {"windows": {"next_24h": {"hotspots": [{"mcg_ids": ["MCG-001"], "level": "RED"},
                                                  {"mcg_ids": ["MCG-002"], "level": "GREEN"}]}}}
    monkeypatch.setattr(engine, "at", lambda d: fake)
    pts = {p["name"]: p for p in routes.risk_points({"meta": {"simulated_date": "2026-08-23"}, "hotspots": []}, [])
           if p["kind"] == "mcg"}
    first = next(p for p in POINTS if p["id"] == "MCG-001")
    assert pts[first["name"]]["weight"] == 5 and "MCG risk engine: Red" in pts[first["name"]]["detail"]
    live = {p["name"]: p for p in routes.risk_points({"meta": {}, "hotspots": []}, []) if p["kind"] == "mcg"}
    assert "weight" not in live[first["name"]]                       # live mode: plain list entries


def test_sathi_gets_the_engine_in_simulator_mode():
    lines = sathi.engine_sheet("2026-08-23")
    assert lines[0].startswith("MCG RISK ENGINE") and "not a probability" in lines[0]
    assert lines[1].startswith("- next 24 h: RED 0") and lines[2].startswith("- day 2:")
    assert sathi.engine_sheet("2026-12-01") == []                     # outside the record: nothing, no error
