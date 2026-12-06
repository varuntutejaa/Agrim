"""Simulator mode (model/simulate.py as_of): the site as it was on a past day, from the
rain IMD's rain gauges recorded (data/model/imd_rain.json): the 24 h from 08:30 IST that
day, and the 24 h after."""
import json

import pytest
from fastapi import HTTPException

from model import rules
from model import simulate as sim

TABLE = json.loads(sim.IMD_RAIN_JSON.read_text())


def test_as_of_has_the_live_forecast_shape_with_both_windows():
    r = sim.as_of("2026-08-23")
    assert r["meta"]["simulated_date"] == "2026-08-23" and r["meta"]["is_simulation"] is True
    assert r["meta"]["rain_source"] == "imd_gauge" and r["meta"]["is_synthetic"] is False
    assert set(r["meta"]["counts"]) == {"next_24h", "day_2"}
    assert r["meta"]["windows"]["day_2"] == {"start": "2026-08-24T08:30:00+05:30", "end": "2026-08-25T08:30:00+05:30"}
    scored = [h for h in r["hotspots"] if h["scored"]]
    assert scored and all(set(h["windows"]) == {"next_24h", "day_2"} for h in scored)


def test_as_of_uses_imd_gauge_rain_for_the_hotspot_cell():
    """Next 24 h = IMD rain day D+1 (08:30 D to 08:30 D+1), day 2 = D+2; past 72 h = D-2..D."""
    _, _, _, where, _ = sim._static()
    r = sim.as_of("2026-08-23")
    for h in [h for h in r["hotspots"] if h["scored"]][:5]:
        c = sim.imd_cell(*where[h["id"]])
        day = lambda d: (TABLE["days"].get(d) or [0.0] * len(TABLE["cells"]))[c]
        nxt, d2 = h["windows"]["next_24h"]["rain"], h["windows"]["day_2"]["rain"]
        assert nxt["rain_24h"] == day("2026-08-24") and d2["rain_24h"] == day("2026-08-25")
        assert nxt["rain_past_72h"] == round(day("2026-08-21") + day("2026-08-22") + day("2026-08-23"), 1)
        assert nxt["peak1h"] is None                                   # gauges give daily totals only


def test_the_gauge_storm_of_24_25_aug_2026_shows_on_day_2():
    """IMD's Gurugram cell had 80.8 mm in the 24 h to 08:30 on 25 Aug (district bulletin: 80 mm)."""
    r = sim.as_of("2026-08-23")
    h = next(h for h in r["hotspots"] if h["id"] == "H002")
    assert h["windows"]["day_2"]["rain"]["rain_24h"] == 80.8
    assert h["windows"]["day_2"]["level"] != "green" and h["windows"]["next_24h"]["level"] == "green"


def test_dates_outside_the_record_are_refused():
    for bad in ("2030-08-23", "2026-03-01", "2026-05-30", "not-a-date"):
        with pytest.raises(ValueError):
            sim.as_of(bad)


def test_daily_totals_give_the_hourly_points_to_the_day():
    """No heaviest hour: rain points stay out of 75, all from the day's total."""
    clim = TABLE["climatology"][sim.imd_cell(77.01, 28.44)]
    t = {"max_drained_km2_150m": 0.0}
    pts, e = rules.rain_points({"rain_24h": 500.0, "peak1h": None, "upstream_rain_24h": 0.0, "rain_past_72h": 0.0}, t, clim, 1.0)
    assert "peak1h" not in pts and "peak1h" not in e
    assert pts["rain_24h"] == rules.WEIGHTS["rain_24h"] + rules.WEIGHTS["peak1h"]


def test_imd_grid_endpoint():
    from api.main import rain_imd
    j = rain_imd("2026-08-23")
    assert [w["imd_day"] for w in j["windows"]] == ["2026-08-23", "2026-08-24", "2026-08-25", "2026-08-26"]
    assert j["windows"][2]["mm"][TABLE["cells"].index([28.5, 77.0])] == 80.8
    assert all(len(w["mm"]) == len(j["cells"]) for w in j["windows"])
    with pytest.raises(HTTPException) as e:
        rain_imd("2031-01-01")
    assert e.value.status_code == 422
