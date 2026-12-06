"""Simulator mode (model/simulate.py as_of): the site as it was on a past day, from the
rain recorded that day (data/model/replay_days.csv) and the next."""
import csv

import pytest

from model import simulate as sim


def test_as_of_has_the_live_forecast_shape_with_both_windows():
    r = sim.as_of("2026-08-23")
    assert r["meta"]["simulated_date"] == "2026-08-23" and r["meta"]["is_simulation"] is True
    assert set(r["meta"]["counts"]) == {"next_24h", "day_2"}
    scored = [h for h in r["hotspots"] if h["scored"]]
    assert scored and all(set(h["windows"]) == {"next_24h", "day_2"} for h in scored)


def test_as_of_uses_the_recorded_rain_of_that_day_and_the_next():
    rec = {(row["date"], row["id"]): float(row["rain_24h"]) for row in csv.DictReader(open(sim.REPLAY_DAYS_CSV))}
    r = sim.as_of("2026-08-23")
    for h in [h for h in r["hotspots"] if h["scored"]][:5]:
        assert h["windows"]["next_24h"]["rain"]["rain_24h"] == rec.get(("2026-08-23", h["id"]), 0.0)
        assert h["windows"]["day_2"]["rain"]["rain_24h"] == rec.get(("2026-08-24", h["id"]), 0.0)


def test_dates_outside_the_record_are_refused():
    with pytest.raises(ValueError):
        sim.as_of("2030-08-23")
    with pytest.raises(ValueError):
        sim.as_of("not-a-date")
