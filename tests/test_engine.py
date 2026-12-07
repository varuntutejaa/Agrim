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
    assert links[78] == ["MCG-078"] and 79 not in links                # rows 78-79: one merged cell, one point
    assert links[95] == ["MCG-095"] and links[96] == ["MCG-096"]      # rows 95-96: one GPS, two named entries


def test_mapping_audit_checks_pass():
    import importlib.util
    spec = importlib.util.spec_from_file_location("audit", engine.ROOT / "scripts" / "engine_mapping_audit.py")
    audit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(audit)
    pts, rows, recs, _ = audit.audit()
    assert all(ok for _, ok in audit.checks(pts, rows, recs))
    assert [r["map_id"] for r in rows if r["verdict"] != "OK"] == []


def test_simulator_windows_are_the_sites_08_30_windows():
    a = engine.at("2026-08-23")
    assert a["mode"] == "replay" and a["available"] is True and a["issued_at"] is None
    nxt, d2 = a["windows"]["next_24h"], a["windows"]["day_2"]
    assert (nxt["start"], nxt["end"]) == ("2026-08-23T08:30:00+05:30", "2026-08-24T08:30:00+05:30")
    assert d2["start"] == "2026-08-24T08:30:00+05:30"
    for w in (nxt, d2):
        assert sum(w["counts"].values()) == len(w["hotspots"]) == 155 and w["counts"]["UNAVAILABLE"] == 24
        for h in w["hotspots"]:
            if h["level"] in ("YELLOW", "ORANGE", "RED"):
                assert w["start"] <= h["onset_at"] <= h["peak_at"] < w["end"]
            else:
                assert h["peak_at"] is None and h["onset_at"] is None
        assert w["provisional"] is True                                # 2026 IMERG is the early run
    # The 24-25 Aug storm (IMD gauges: 80.8 mm in Gurugram) shows on day 2, not before it.
    assert nxt["counts"]["GREEN"] == 131
    assert d2["counts"] == {"GREEN": 17, "YELLOW": 55, "ORANGE": 59, "RED": 0, "UNAVAILABLE": 24}
    assert set(a["actions"]) == {"GREEN", "YELLOW", "ORANGE", "RED"} and a["assessable"] == 131
    assert "not a probability" in a["disclaimer"] and any("not a forecast" in c for c in a["caveats"])


def test_unscored_hotspots_are_grey_with_the_reason_never_green():
    a = engine.at("2026-08-23")
    for w in a["windows"].values():
        grey = [h for h in w["hotspots"] if h["details"].get("V") is None]
        assert len(grey) == 24 and all(h["level"] == "UNAVAILABLE" for h in grey)
        assert {h["details"]["unavailable"] for h in grey} == {"not_scored_unverified_coordinates", "not_scored_missing_coordinates"}
        assert all(h["reasons"] and h["rain"] is None for h in grey)


def test_every_row_has_the_card_fields():
    """Name, level, rain, peak time, reasons in English and Hindi; the numbers only under details."""
    a = engine.at("2026-08-23")
    row = next(h for h in a["windows"]["day_2"]["hotspots"] if h["level"] == "ORANGE")
    assert set(row) == {"hotspot_id", "name", "mcg_ids", "ward", "zone", "level", "onset_at", "peak_at", "rain", "reasons", "details"}
    assert row["rain"]["basis"] == "recorded" and row["rain"]["max_mm"] > 0
    assert all(r["en"] and r["hi"] for r in row["reasons"])
    assert {"hazard", "hazard_band", "risk", "V", "tier", "components", "inputs", "profile", "flags"} <= set(row["details"])
    meta = a["levels"]["ORANGE"]
    assert meta["label"]["en"] == "High risk" and meta["advice"]["en"] and meta["action"].startswith("Prepare")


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


def test_route_checks_weigh_mcg_points_by_the_engine_level():
    a = engine.at("2026-08-23")
    pts = {p["id"]: p for p in routes.risk_points(a, "day_2")}
    rows = {i: h for h in a["windows"]["day_2"]["hotspots"] for i in h["mcg_ids"]}
    for pid, p in pts.items():
        assert p["level"] == rows.get(pid, {"level": "UNAVAILABLE"})["level"]
        assert p["weight"] == {"RED": 5, "ORANGE": 3, "YELLOW": 1, "UNAVAILABLE": 0}[p["level"]]
    assert not any(p["level"] == "GREEN" for p in pts.values())              # low risk isn't flagged on a route
    orange = next(p for p in pts.values() if p["level"] == "ORANGE")
    assert orange["detail"].startswith("MCG risk engine: High risk")
    assert all(p["level"] == "UNAVAILABLE" for p in routes.risk_points(a, "next_24h"))   # a dry day: nothing flagged


def test_sathi_gets_the_engine_in_simulator_mode():
    lines = sathi.risk_sheet(engine.at("2026-08-23"), "2026-08-23")
    assert lines[0].startswith("RISK: MCG flood-risk engine, HISTORICAL REPLAY of 23 Aug 2026") and "not a forecast" in lines[0]
    assert "Severe 0, High 0, Moderate 0, Low 131, no assessment 24" in lines[1]
    assert any("Severe 0, High 59, Moderate 55, Low 17, no assessment 24" in x for x in lines)
    from api import risk
    gone = risk.view("2026-12-01")                                         # outside the record: grey, no error
    assert gone["available"] is False and sathi.risk_sheet(gone, "2026-12-01")[0].startswith("RISK ASSESSMENT UNAVAILABLE")


def test_risk_is_hazard_times_floored_vulnerability_not_hazard_times_v():
    """risk = H x (0.4 + 0.6 x V/100) (flood_ml_engine/config/risk_engine_config.json), not H x V/100."""
    a = engine.at("2026-08-23")
    f = a["vuln_floor"]
    assert f == 0.4
    rows = [h["details"] for w in a["windows"].values() for h in w["hotspots"] if h["level"] != "UNAVAILABLE"]
    assert any(h["hazard"] > 10 for h in rows)
    for h in rows:                                    # hazard, V, risk are each rounded to 0.1 for the site
        assert abs(h["risk"] - h["hazard"] * (f + (1 - f) * h["V"] / 100)) < 0.15
    worst = max(rows, key=lambda h: abs(h["hazard"] * h["V"] / 100 - h["risk"]))
    assert abs(worst["hazard"] * worst["V"] / 100 - worst["risk"]) > 1   # the wrong formula really is different


def test_simulator_reproduces_the_engines_own_stored_results():
    """scripts/engine_replay_check.py runs every day of the record; here a sample, plus every stored hour of hazard."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("replay", engine.ROOT / "scripts" / "engine_replay_check.py")
    check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check)
    hz = check.check_hazard()
    assert hz["ok"] and hz["band_bad"] == 0 and hz["max_diff"] <= 0.01
    wn = check.check_windows(days=6)
    assert wn["ok"] and wn["windows"] >= 6, wn["examples"]


def test_method_page_engine_figures_match_the_engines_stored_results():
    import importlib.util
    spec = importlib.util.spec_from_file_location("metrics", engine.ROOT / "scripts" / "engine_metrics.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    shown = json.loads(m.OUT.read_text())
    assert m.compute() == shown
    assert (shown["probable"]["imerg"], shown["probable"]["n"], shown["probable"]["imerg_pct"]) == (11, 12, 91.7)
    assert shown["probable"]["era5_pct"] == 50.0                 # not the write-up's 58.3% (its table adds to 13)
    assert (shown["top10_2026"]["imerg"], shown["top10_2026"]["n"]) == (6, 7)
    assert (shown["high_severe"]["imerg"], shown["high_severe"]["n"]) == (12, 16)
