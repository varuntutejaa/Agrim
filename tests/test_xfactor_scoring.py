"""The X-factor scoring (rules-v1 vs xfactor-v1 in model/rules.py)."""
from model import rules
from model.run_forecast import load_static


def _one():
    terrain, clim, hotspots = load_static()
    hid = next(h for h in terrain if terrain[h].get("x_factor") is not None and h in clim)
    return terrain[hid], clim[hid], hotspots[hid]


DRY = {"rain_24h": 0.0, "peak1h": 0.0, "upstream_rain_24h": 0.0, "rain_past_72h": 0.0}


def test_nothing_floods_without_rain():
    t, c, h = _one()
    a = rules.assess(DRY, t, c, h, scoring="xfactor-v1")
    assert a["scoring"] == "xfactor-v1"
    assert a["score"] == 0 and a["level"] == "green"


def test_more_prone_ground_never_lowers_the_score():
    t, c, h = _one()
    wet = {"rain_24h": 120.0, "peak1h": 40.0, "upstream_rain_24h": 120.0, "rain_past_72h": 60.0}
    low = rules.assess(wet, {**t, "x_factor": 10.0}, c, h, scoring="xfactor-v1")["score"]
    high = rules.assess(wet, {**t, "x_factor": 90.0}, c, h, scoring="xfactor-v1")["score"]
    assert high > low


def test_points_add_up_to_the_score():
    t, c, h = _one()
    wet = {"rain_24h": 90.0, "peak1h": 30.0, "upstream_rain_24h": 90.0, "rain_past_72h": 40.0}
    a = rules.assess(wet, t, c, h, scoring="xfactor-v1")
    assert abs(sum(a["points"].values()) - a["score"]) < 0.6


def test_no_x_factor_falls_back_to_rules_v1():
    t, c, h = _one()
    t = {k: v for k, v in t.items() if k != "x_factor"}
    assert rules.assess(DRY, t, c, h, scoring="xfactor-v1")["scoring"] == "rules-v1"
